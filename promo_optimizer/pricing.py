"""Retrospective price diagnostics with strictly prior daily ASP windows."""
from calendar import monthrange
from collections import Counter, deque
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from itertools import groupby, pairwise
from statistics import mean, median
from typing import Literal

from .config import Config
from .contracts import Contract, Id, Report, Sellout, VolumeUnit
from .profiling import Reference, _company_depth
from .validation import _validated_sellout

WINDOWS = ("28d", "56d", "84d", "3mo")
METHODS = ("median", "p90", "top_10pct_mean", "rounded_mode")


class PriceWindow(Contract):
    eligible_days: int
    last_eligible: date | None
    reason: Literal["insufficient_history"] | None
    estimates: dict[str, Decimal]


class PriceDay(Contract):
    day: date
    mechanic: str
    campaign_id: Id | None
    asp: Decimal | None
    regular_price: Decimal | None
    list_price: Decimal | None
    company_promo_price: Decimal | None
    company_discount: Decimal | None
    company_discount_unavailable: str | None
    consumer_discount: Decimal | None
    discount_vs_list: Decimal | None
    exclusion: str | None
    reset: str | None
    windows: dict[str, PriceWindow]


class PriceScore(Contract):
    scored_days: int
    bias: Decimal | None
    mae: Decimal | None
    matched_mae: Decimal | None
    regular_pairs: int
    mean_gap_to_regular: Decimal | None
    campaign_pairs: int
    mean_campaign_change: Decimal | None


class ListRevision(Contract):
    day: date
    previous_list: Decimal
    new_list: Decimal
    observed_through: date
    days_to_half_change: dict[str, int | None]


class PriceGroup(Contract):
    retailer_id: Id
    sku_id: Id
    ordinary_days: int
    matched_days: int
    scores: dict[str, PriceScore]
    revisions: list[ListRevision]
    days: list[PriceDay]


class PriceReport(Contract):
    validation: Report
    quantity_unit: VolumeUnit
    price_unit: VolumeUnit
    company_price_basis: Literal["consumer", "manufacturer", "unknown"]
    approved_reference: Reference | None
    history_before: date | None
    min_days: int
    min_reporting_stores: int | None
    reset_on_list_change: bool
    groups: list[PriceGroup]

    def summary(self) -> str:
        def fmt(value):
            return "–" if value is None else f"{value:.2f}"

        batch = self.validation
        lines = [
            f"{batch.country} {batch.category} | {batch.currency}/{self.quantity_unit} | "
            f"minimum {self.min_days} prior ordinary days",
            "Proxy errors against ordinary daily ASP. Supplied prices may use same-day data.",
        ]
        if self.min_reporting_stores is None:
            lines.append("Reporting coverage unchecked.")
        if self.history_before:
            lines.append(f"History ends before {self.history_before}. Scoring starts on that date.")
        for group in self.groups:
            lines.append(f"\n{group.retailer_id}/{group.sku_id} | ordinary days {group.ordinary_days}"
                         f" | days shared by all methods {group.matched_days}")
            lines.append(f"{'Reference':<23} {'Days':>5} {'Bias':>9} {'MAE':>9} "
                         f"{'Shared MAE':>12} {'Regular gap':>12}")
            for name, score in group.scores.items():
                lines.append(f"{name:<23} {score.scored_days:>5} {fmt(score.bias):>9} "
                             f"{fmt(score.mae):>9} {fmt(score.matched_mae):>12} "
                             f"{fmt(score.mean_gap_to_regular):>12}")
            for revision in group.revisions:
                lag = revision.days_to_half_change["median_56d"]
                lines.append(f"List {revision.day} | {revision.previous_list} → {revision.new_list}"
                             f" | 56d median half-change lag (days) {lag if lag is not None else '–'}")
        return "\n".join(lines)


def _exclusion(row: Sellout, min_stores: int | None) -> str | None:
    if row.mechanic != "no_company_offer":
        return row.mechanic
    if row.company_promo_price is not None:
        return "conflicting_promo_price"
    if not row.sold_quantity or not row.sales_amount:
        return "no_positive_sales"
    if min_stores is not None:
        if row.reporting_stores is None:
            return "missing_reporting_stores"
        if row.reporting_stores < min_stores:
            return "low_reporting_stores"
    return None


def _three_months_before(day: date) -> int:
    """Ordinal for the same date three months earlier, clamped at month end."""
    year, month = day.year, day.month - 3
    if month <= 0:
        year, month = year - 1, month + 12
    if year == 0:
        return 1
    return date(year, month, min(day.day, monthrange(year, month)[1])).toordinal()


def _window(history, start: int, min_days: int) -> PriceWindow:
    prices = sorted(price for day, price in history if day.toordinal() >= start)
    n = len(prices)
    estimates = {}
    if n >= min_days:
        # Nearest-rank P90. The upper tail takes ceil(n / 10) observations.
        bands = Counter(p.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) for p in prices)
        estimates = dict(
            median=median(prices),
            p90=prices[(9 * n - 1) // 10],
            top_10pct_mean=mean(prices[-((n + 9) // 10):]),
            rounded_mode=min(bands, key=lambda p: (-bands[p], p)),
        )
    return PriceWindow(eligible_days=n, last_eligible=history[-1][0] if n else None,
                       reason=None if estimates else "insufficient_history", estimates=estimates)


def _days(rows, config, *, min_days, min_stores, history_before, reset_on_list_change, reference):
    history = deque()
    last_pack = last_list = None
    for row in rows:
        day = row.day
        before_cutoff = history_before is None or day < history_before
        reset = None
        # Only standard-pack contents can identify a base pack change.
        if before_cutoff and reset_on_list_change and row.list_price is not None:
            if last_list is not None and last_list != row.list_price:
                reset = "verified_list_change"
            last_list = row.list_price
        if row.bonus_pack_flag is False and row.pack_content is not None:
            if last_pack is not None and last_pack != row.pack_content:
                reset = "standard_pack_change"
            last_pack = row.pack_content
        if reset:
            history.clear()
        starts = [day.toordinal() - days for days in (28, 56, 84)] + [_three_months_before(day)]
        earliest = min(starts)
        while history and history[0][0].toordinal() < earliest:
            history.popleft()
        windows = {label: _window(history, start, min_days)
                   for label, start in zip(WINDOWS, starts, strict=True)}
        exclusion = _exclusion(row, min_stores)
        company, reason = _company_depth(row, config, reference)
        asp = row.asp
        comparable = row.bonus_pack_flag is False and asp is not None and asp > 0
        yield PriceDay(
            day=day, mechanic=row.mechanic, campaign_id=row.campaign_id,
            asp=asp, list_price=row.list_price, regular_price=row.regular_price,
            company_promo_price=row.company_promo_price, company_discount=company,
            company_discount_unavailable=reason,
            consumer_discount=1 - asp / row.regular_price if comparable and row.regular_price else None,
            discount_vs_list=1 - asp / row.list_price if comparable and row.list_price else None,
            exclusion=exclusion, reset=reset, windows=windows,
        )
        # A target's own price can only enter a later target's history.
        if before_cutoff and exclusion is None:
            history.append((day, asp))


def _references(day: PriceDay):
    return {
        "regular_price": day.regular_price,
        "list_price": day.list_price,
        **{f"{method}_{label}": window.estimates.get(method)
           for label, window in day.windows.items() for method in METHODS},
    }


def _scores(days, refs, history_before):
    ordinary = [i for i, day in enumerate(days) if day.exclusion is None
                and (history_before is None or day.day >= history_before)]
    matched = [i for i in ordinary if None not in refs[i].values()]
    pairs = [i for i, (a, b) in enumerate(pairwise(days))
             if (history_before is None or a.day >= history_before)
             and a.campaign_id and a.campaign_id == b.campaign_id
             and b.reset != "standard_pack_change"
             and a.mechanic == b.mechanic == "price_cut" and (b.day - a.day).days == 1]
    scores = {}
    for name in refs[0]:
        errors = {i: refs[i][name] - days[i].asp for i in ordinary if refs[i][name] is not None}
        gaps = [abs(refs[i][name] - days[i].regular_price) for i in errors
                if days[i].regular_price is not None]
        shifts = [abs(refs[i + 1][name] - refs[i][name]) for i in pairs
                  if refs[i][name] is not None and refs[i + 1][name] is not None]
        scores[name] = PriceScore(
            scored_days=len(errors),
            bias=mean(errors.values()) if errors else None,
            mae=mean(map(abs, errors.values())) if errors else None,
            matched_mae=mean(abs(errors[i]) for i in matched) if matched else None,
            regular_pairs=len(gaps), mean_gap_to_regular=mean(gaps) if gaps else None,
            campaign_pairs=len(shifts), mean_campaign_change=mean(shifts) if shifts else None,
        )
    return len(ordinary), len(matched), scores


def _revisions(days, refs):
    """Measure response to adjacent list changes, censoring at gaps and further changes."""
    for i, (old, new) in enumerate(pairwise(days), 1):
        if (old.list_price is None or new.list_price is None or old.list_price == new.list_price
                or (new.day - old.day).days != 1 or new.reset == "standard_pack_change"):
            continue
        delta = new.list_price - old.list_price
        baseline = dict(refs[i - 1], ordinary_asp=old.asp if old.exclusion is None else None)
        lag = dict.fromkeys(baseline)
        through = new.day
        for j in range(i, len(days)):
            target = days[j]
            if (target.list_price != new.list_price or target.reset == "standard_pack_change"
                    or (target.day - days[j - 1].day).days != 1):
                break
            through = target.day
            observed = dict(refs[j], ordinary_asp=target.asp if target.exclusion is None else None)
            for name, price in observed.items():
                previous = baseline[name]
                if price is not None and previous is not None and lag[name] is None:
                    if (price - previous) / delta >= Decimal("0.5"):
                        lag[name] = (target.day - new.day).days
        yield ListRevision(day=new.day, previous_list=old.list_price, new_list=new.list_price,
                           observed_through=through, days_to_half_change=lag)


def benchmark_prices(records, config: Config, *, min_days: int = 14,
                     min_reporting_stores: int | None = 1, history_before: date | None = None,
                     reset_on_list_change: bool = False,
                     approved_reference: Reference | None = None) -> PriceReport:
    """Compare observed references with prior ASP estimates on a bounded sellout batch."""
    if config.price_unit != config.quantity_unit or config.company_price_basis != "consumer":
        raise ValueError("price benchmarks require consumer prices in the ASP quantity unit")
    if approved_reference not in (None, "list_price"):
        raise ValueError("only list_price is supported as an approved reference")
    if type(min_days) is not int or min_days < 1:
        raise ValueError("min_days must be a positive integer")
    if min_reporting_stores is not None and (type(min_reporting_stores) is not int
                                             or min_reporting_stores < 1):
        raise ValueError("min_reporting_stores must be positive or None")
    if history_before is not None and type(history_before) is not date:
        raise ValueError("history_before must be a date")
    if type(reset_on_list_change) is not bool:
        raise ValueError("reset_on_list_change must be a boolean")
    report, rows = _validated_sellout(records, config)
    groups = []
    for (retailer, sku), group in groupby(rows, key=lambda r: (r.retailer_id, r.sku_id)):
        days = list(_days(group, config, min_days=min_days, min_stores=min_reporting_stores,
                          history_before=history_before, reset_on_list_change=reset_on_list_change,
                          reference=approved_reference))
        refs = [_references(day) for day in days]
        ordinary, matched, scores = _scores(days, refs, history_before)
        groups.append(PriceGroup(retailer_id=retailer, sku_id=sku, ordinary_days=ordinary,
                                 matched_days=matched, scores=scores, days=days,
                                 revisions=list(_revisions(days, refs))))
    return PriceReport(validation=report, quantity_unit=config.quantity_unit,
                       price_unit=config.price_unit, company_price_basis=config.company_price_basis,
                       approved_reference=approved_reference, history_before=history_before,
                       min_days=min_days, min_reporting_stores=min_reporting_stores,
                       reset_on_list_change=reset_on_list_change, groups=groups)
