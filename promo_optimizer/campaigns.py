"""Campaign integrity, pack reconciliation and descriptive excess volume."""
from datetime import date
from decimal import Decimal
from itertools import groupby
from typing import Literal

from pydantic import Field

from .baselines import DemandEstimate, DemandHistory, DemandScore, score
from .config import Config
from .contracts import Contract, Id, Report, Sellout, VolumeUnit
from .profiling import Event, _active, _event_rows
from .validation import _validated_sellout


class DemandSettings(Contract):
    history_before: date | None = None
    lookback_days: int = Field(default=56, gt=0, strict=True)
    min_ordinary_days: int = Field(default=14, gt=0, strict=True)
    min_weekdays: int = Field(default=4, gt=0, strict=True)
    post_days: int = Field(default=7, ge=0, strict=True)
    min_reporting_stores: int | None = Field(default=1, gt=0, strict=True)


class DayCheck(Contract):
    day: date
    campaign_id: Id | None
    mechanic: str
    volume: Decimal
    pack_content: Decimal | None
    prior_standard_content: Decimal | None
    expected_volume: Decimal | None
    price_per_volume_unit: Decimal | None
    extra_content_fraction: Decimal | None
    issues: list[str]
    ordinary_eligible: bool
    estimate: DemandEstimate


class CampaignCheck(Event):
    end_status: Literal["verified", "last_in_window", "before_gap", "uncertain", "inferred"]
    issues: list[str]
    observed_volume: Decimal
    baseline_volume: Decimal | None
    observed_excess: Decimal | None
    relative_excess: Decimal | None


class CampaignGroup(Contract):
    retailer_id: Id
    sku_id: Id
    ordinary_test_days: int
    matched_days: int
    ordinary_score: DemandScore
    weekday_score: DemandScore
    events: list[CampaignCheck]
    days: list[DayCheck]


class CampaignReport(Contract):
    validation: Report
    quantity_unit: VolumeUnit
    settings: DemandSettings
    groups: list[CampaignGroup]

    def summary(self) -> str:
        def fmt(value):
            return "–" if value is None else f"{value:.2f}"

        cfg, batch = self.settings, self.validation
        lines = [
            f"{batch.country} {batch.category} | volume unit {batch.volume_unit} | "
            f"{cfg.lookback_days} prior days | {cfg.post_days} days excluded after offers",
            "Observed excess = actual volume minus weekday baseline. Causal effect unknown.",
        ]
        if cfg.history_before:
            lines.append(f"History ends before {cfg.history_before}.")
        if cfg.min_reporting_stores is None:
            lines.append("Reporting coverage unchecked.")
        for group in self.groups:
            lines.append(f"\n{group.retailer_id}/{group.sku_id} | ordinary test days {group.ordinary_test_days}"
                         f" | shared dates {group.matched_days}")
            for name, metric in (("Ordinary", group.ordinary_score), ("Weekday", group.weekday_score)):
                wape = "–" if metric.wape is None else f"{metric.wape:.1%}"
                lines.append(f"{name} median | scored {metric.scored_days} | MAE {fmt(metric.mae)}"
                             f" | shared MAE {fmt(metric.matched_mae)} | bias {fmt(metric.bias)} | WAPE {wape}")
            for event in group.events:
                label = f"{event.first_observed} {event.campaign_id or '(inferred)'} {event.mechanic}"
                if event.issues:
                    lines.append(f"{label} | withheld | {', '.join(event.issues)}")
                else:
                    pct = "undefined" if event.relative_excess is None else f"{event.relative_excess:.1%}"
                    lines.append(f"{label} | actual {event.observed_volume}"
                                 f" | baseline {fmt(event.baseline_volume)}"
                                 f" | excess {fmt(event.observed_excess)} ({pct})")
        return "\n".join(lines)


def _days(rows, config: Config, settings: DemandSettings):
    history = DemandHistory(settings.lookback_days, settings.min_ordinary_days, settings.min_weekdays)
    physical = config.volume_unit != "pack"
    can_extend = config.quantity_unit == "pack" and physical
    standard = last_offer = last_list = None
    for row in rows:
        issues = []
        expected = extra = None
        previous = standard
        if can_extend:
            if row.pack_content is None:
                issues.append("missing_pack_content")
            else:
                expected = row.pack_content * row.sold_quantity
                if expected != row.volume:
                    issues.append("volume_mismatch")
        if row.bonus_pack_flag is True:
            if not can_extend:
                issues.append("bonus_conversion_unavailable")
            elif previous is None:
                issues.append("no_standard_pack_reference")
            elif row.pack_content is not None and expected == row.volume:
                extra = row.pack_content / previous - 1
                if extra <= 0:
                    issues.append("no_extra_content")
        elif row.bonus_pack_flag is False and physical and row.pack_content is not None:
            if previous is not None and row.pack_content != previous:
                issues.append("standard_pack_change")
                history.reset()
            # Never use a contradictory pack record as a bonus reference.
            if "volume_mismatch" not in issues:
                standard = row.pack_content

        if row.list_price is not None:
            if last_list is not None and row.list_price != last_list:
                issues.append("list_price_change")
            last_list = row.list_price
        if row.company_price_promo and row.company_promo_price is None:
            issues.append("missing_promo_price")
        if row.company_price_promo is False and row.company_promo_price is not None:
            issues.append("conflicting_promo_price")
        if not _active(row) and row.campaign_id:
            issues.append("id_without_confirmed_offer")
        if None in (row.company_price_promo, row.bonus_pack_flag):
            issues.append("unknown_flags")
        if row.reporting_stores == 0:
            issues.append("no_reporting_stores")
        elif settings.min_reporting_stores is not None:
            if row.reporting_stores is None:
                issues.append("missing_reporting_stores")
            elif row.reporting_stores < settings.min_reporting_stores:
                issues.append("low_reporting_stores")
        if _active(row):
            last_offer = row.day
        elif last_offer and (row.day - last_offer).days <= settings.post_days:
            issues.append("post_offer_window")

        unit_price = None
        if physical and row.volume and "volume_mismatch" not in issues:
            unit_price = row.sales_amount / row.volume

        # The current day can enter history only after its prediction is recorded.
        cutoff = min(row.day, settings.history_before) if settings.history_before else row.day
        estimate = history.estimate(row.day, cutoff)
        eligible = row.mechanic == "no_company_offer" and not issues
        yield DayCheck(
            day=row.day, campaign_id=row.campaign_id, mechanic=row.mechanic,
            volume=row.volume, pack_content=row.pack_content, prior_standard_content=previous,
            expected_volume=expected, extra_content_fraction=extra,
            price_per_volume_unit=unit_price,
            issues=issues, ordinary_eligible=eligible, estimate=estimate,
        )
        if eligible and (settings.history_before is None or row.day < settings.history_before):
            history.add(row.day, row.volume)


def _end_status(event, following):
    if event.campaign_id is None:
        return "inferred"
    if following is None:
        return "last_in_window"
    if (following.day - event.last_observed).days != 1:
        return "before_gap"
    if following.mechanic == "no_company_offer":
        return "verified"
    if _active(following) and following.campaign_id and following.campaign_id != event.campaign_id:
        return "verified"
    return "uncertain"


def _events(rows: list[Sellout], days: list[DayCheck], settings: DemandSettings):
    positions = {row.day: i for i, row in enumerate(rows)}
    conflicting = {row.campaign_id for row in rows if row.campaign_id and not _active(row)}
    for event, active in _event_rows(rows):
        start = positions[event.first_observed]
        end = positions[event.last_observed]
        following = rows[end + 1] if end + 1 < len(rows) else None
        end_status = _end_status(event, following)
        issues = set()
        if event.start_status != "verified":
            issues.add("unverified_start")
        if end_status != "verified":
            issues.add("unverified_end")
        if event.campaign_id in conflicting:
            issues.add("id_without_confirmed_offer")
        neighbors = rows[max(0, start - 1):start] + rows[end + 1:end + 2]
        if any(r.mechanic == "no_company_offer" and
               (r.campaign_id or r.company_promo_price is not None) for r in neighbors):
            issues.add("conflicting_boundary")
        if event.active_days != (event.last_observed - event.first_observed).days + 1:
            issues.add("interrupted_id")
        if event.mechanic != "price_cut":
            issues.add("outside_straight_discount_pilot")
        if len({r.company_promo_price for r in active if r.company_promo_price is not None}) > 1:
            issues.add("promo_price_change")
        if settings.history_before and event.first_observed < settings.history_before:
            issues.add("starts_before_cutoff")
        if any(_active(r) and (event.first_observed - r.day).days <= settings.post_days
               for r in rows[max(0, start - settings.post_days):start]):
            issues.add("recent_offer")
        counts = {r.reporting_stores for r in active}
        if start:
            counts.add(rows[start - 1].reporting_stores)
        if len(counts - {None}) > 1:
            issues.add("reporting_store_change")
        checks = [days[positions[r.day]] for r in active]
        for check in checks:
            issues.update(check.issues)
        if any(d.estimate.weekday_median is None for d in checks):
            issues.add("insufficient_weekday_history")
        observed = sum(r.volume for r in active)
        baseline = None if issues else sum(d.estimate.weekday_median for d in checks)
        excess = observed - baseline if baseline is not None else None
        yield CampaignCheck(**event.model_dump(), end_status=end_status, issues=sorted(issues),
                            observed_volume=observed, baseline_volume=baseline, observed_excess=excess,
                            relative_excess=excess / baseline if baseline else None)


def assess_campaigns(records, config: Config, *, settings: DemandSettings | None = None) -> CampaignReport:
    """Audit pack and campaign evidence, then compare supported events with ordinary demand."""
    if settings is None:
        settings = DemandSettings()
    report, rows = _validated_sellout(records, config)
    groups = []
    for (retailer, sku), group in groupby(rows, key=lambda r: (r.retailer_id, r.sku_id)):
        items = list(group)
        days = list(_days(items, config, settings))
        test = [d for d in days if d.ordinary_eligible
                and (settings.history_before is None or d.day >= settings.history_before)]
        matched = [d for d in test if d.estimate.ordinary_median is not None
                   and d.estimate.weekday_median is not None]
        groups.append(CampaignGroup(
            retailer_id=retailer, sku_id=sku, ordinary_test_days=len(test), matched_days=len(matched),
            ordinary_score=score(test, matched, "ordinary_median"),
            weekday_score=score(test, matched, "weekday_median"),
            events=list(_events(items, days, settings)), days=days,
        ))
    return CampaignReport(validation=report, quantity_unit=config.quantity_unit,
                          settings=settings, groups=groups)
