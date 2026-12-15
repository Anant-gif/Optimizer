"""Replay complete alternative calendars from one frozen demand fit."""
from collections import Counter
from datetime import date, timedelta
from decimal import Decimal, localcontext
from itertools import groupby
from typing import Literal

from pydantic import Field

from .backtest import _fit_quarters, _planned_days, _plans, _training_days
from .benchmark import BoostedResponse, Campaign, observations
from .campaigns import DemandSettings, _days
from .config import Config
from .contracts import Category, Contract, Currency, Id, Plan, Positive, VolumeUnit
from .demand import ResponseModel, fit_response, fit_weeks
from .portfolio import ForecastPair, Member, PortfolioCase, VolumeDelta, compare_portfolio
from .profiling import Reference, _company_depth
from .validation import _validated_sellout

DAY = timedelta(days=1)


class PlannedMember(Member):
    pack_content: Positive | None = None
    pack_change_on: date | None = None


class OfferWindow(Plan):
    """The inherited day is the first active day. Prices stay fixed through end."""
    end: date


class Adjustment(Member):
    day: date
    change: Decimal = Field(allow_inf_nan=False)


class Calendar(Contract):
    name: Id
    offers: list[OfferWindow]
    adjustments: list[Adjustment] = Field(default_factory=list)
    assume_zero_remaining: bool = Field(default=False, strict=True)


class SimulationCase(Contract):
    country: Id
    category: Category
    currency: Currency
    volume_unit: VolumeUnit
    price_unit: VolumeUnit
    as_of: date
    start: date
    end: date
    reference: Id
    members: list[PlannedMember] = Field(min_length=1)
    calendars: list[Calendar] = Field(min_length=1)


class ReplayDay(Member):
    day: date
    campaign_id: Id | None
    depth: Decimal | None
    baseline: Decimal | None
    direct_change: Decimal | None
    adjustment: Decimal | None
    adjustment_source: Literal["unaffected", "supplied", "assumed_zero", "unknown"]
    forecast: Decimal | None
    issues: list[str]


class CalendarResult(Contract):
    name: Id
    active_days: int
    overlapping_dates: int
    direct_change: Decimal | None
    adjustment: Decimal | None
    forecast: Decimal | None
    vs_no_offers: Decimal | None
    vs_reference: Decimal | None
    issues: dict[str, int]
    warnings: list[str]
    affected_by_role: dict[str, VolumeDelta]
    days: list[ReplayDay]


class SimulationReport(Contract):
    case: SimulationCase
    settings: DemandSettings
    approved_reference: Reference | None
    history_through: date
    training_rows: int
    response_method: Literal["linear", "catboost"] = "linear"
    response: ResponseModel
    baseline: Decimal | None
    results: list[CalendarResult]

    def summary(self):
        def fmt(number):
            return "–" if number is None else f"{number:,.2f}"

        c = self.case
        lines = [
            f"{c.country} {c.category} | {c.volume_unit} | as of {c.as_of} | {c.start} through {c.end}",
            f"Reference {c.reference} | no-offer volume {fmt(self.baseline)} | "
            f"{self.response.training_events} earlier campaigns",
            "Adjustments are assumptions. Unknown effects withhold portfolio totals.",
            f"{'Calendar':<21} {'Direct':>11} {'Adjustment':>12} {'Forecast':>13} {'vs reference':>14}",
        ]
        if self.response_method == "catboost":
            lines.insert(2, "Experimental CatBoost response. The linear fit is retained for comparison.")
        if self.settings.min_reporting_stores is None:
            lines.insert(2, "Reporting coverage unchecked.")
        for result in self.results:
            lines.append(f"{result.name:<21} {fmt(result.direct_change):>11} {fmt(result.adjustment):>12} "
                         f"{fmt(result.forecast):>13} {fmt(result.vs_reference):>14}")
            notes = list(result.issues) + result.warnings
            if notes:
                lines.append("  " + ", ".join(notes))
        return "\n".join(lines)


def _fit(rows, calendar, config, settings, reference, cutoff, method):
    quarters, samples = _fit_quarters(rows, calendar, config, settings, reference)
    boosted = None
    if method == "catboost":
        boosted = BoostedResponse([item for q in quarters for item in observations(q)])
    timings = Counter((e.start.weekday(), (e.end - e.start).days + 1)
                      for q in quarters for s in q.series for e in s.events if e.depth and e.baseline)
    training, packs = {}, {}
    for key, group in groupby(rows, key=lambda r: (r.retailer_id, r.sku_id)):
        days = list(_days(group, config, settings))
        protected = _planned_days(calendar.get(key, {}), cutoff, settings.post_days)
        training[key] = _training_days(days, protected, cutoff)
        packs[key] = next((d.pack_content for d in reversed(days)
                           if d.mechanic in ("no_company_offer", "price_cut")
                           and "volume_mismatch" not in d.issues), None)
    return fit_weeks(training, cutoff, settings), fit_response(samples), packs, timings, Counter(s[0] for s in samples), boosted


def _expand(scenario, case, members, post_days, timings):
    offers, coverage = {}, Counter()
    ids, warnings = set(), set()
    for window in scenario.offers:
        pair = window.retailer_id, window.sku_id
        if pair not in members or (window.country, window.category, window.currency) != (
                case.country, case.category, case.currency):
            raise ValueError("offer outside the declared scope")
        if not window.campaign_id or window.mechanic == "no_company_offer":
            raise ValueError("declare active offers with IDs only")
        if (pair, window.campaign_id) in ids:
            raise ValueError("repeat campaign ID within a series")
        ids.add((pair, window.campaign_id))
        if window.decision_date > case.as_of or not case.start <= window.day <= window.end <= case.end:
            raise ValueError("offer outside decision cutoff or replay dates")
        if (case.end - window.end).days < post_days:
            raise ValueError("include the entire post-period in the common horizon")
        duration = (window.end - window.day).days + 1
        if not timings[window.day.weekday(), duration]:
            warnings.add("unseen_start_or_duration")
        for i in range(duration + post_days):
            day = window.day + i * DAY
            coverage[day] += 1
            if i < duration:
                if (pair, day) in offers:
                    raise ValueError("overlapping offers for the same member and date")
                offers[pair, day] = window
    changes = {}
    for adj in scenario.adjustments:
        key = adj.key, adj.day
        if key in changes or adj.key not in members or not coverage[adj.day]:
            raise ValueError("duplicate or out-of-scope adjustment")
        if key in offers and coverage[adj.day] == 1:
            raise ValueError("adjustment cannot replace the direct offer response")
        changes[key] = adj.change
    return offers, coverage, changes, warnings


def _replay_day(member, day, baseline, offer, model, config, reference, affected, change, assume_zero, boosted):
    base, unavailable = baseline
    issues = [unavailable] if unavailable else []
    depth = None
    direct = Decimal(0)
    if offer is not None:
        direct = None
        if offer.mechanic != "price_cut":
            issues.append("unsupported_mechanic")
        else:
            depth, reason = _company_depth(offer, config, reference)
            if reason:
                issues.append(reason)
            elif base == 0:
                issues.append("zero_baseline")
            elif base is not None:
                if boosted is None:
                    predicted, reason = model.predict(base, depth)
                else:
                    key = Campaign(*member.key, offer.day, (offer.end - offer.day).days + 1, depth)
                    response, reason = boosted.predict(key)
                    predicted = None if reason else base * (1 + response)
                if reason:
                    issues.append(reason)
                else:
                    direct = predicted - base
    if not affected:
        source, change = "unaffected", Decimal(0)
    elif change is not None:
        source = "supplied"
    elif assume_zero:
        source, change = "assumed_zero", Decimal(0)
    else:
        source = "unknown"
        issues.append("unknown_spillover")
    forecast = None if issues else base + direct + change
    if forecast is not None and forecast < 0:
        raise ValueError("adjustment would produce negative demand")
    return ReplayDay(retailer_id=member.retailer_id, sku_id=member.sku_id, day=day,
                     campaign_id=offer.campaign_id if offer else None, depth=depth, baseline=base,
                     direct_change=direct, adjustment=change, adjustment_source=source,
                     forecast=forecast, issues=issues)


def _complete_sum(values):
    total = Decimal(0)
    for value in values:
        if value is None:
            return None
        total += value
    return total


def _replay(scenario, case, members, base, model, config, reference, post_days, timings, boosted):
    offers, coverage, changes, warnings = _expand(scenario, case, members, post_days, timings)
    days = []
    for (pair, day), baseline in base.items():
        offer = offers.get((pair, day))
        # A second simultaneous campaign can also affect a directly promoted series.
        affected = coverage[day] > (1 if offer else 0)
        days.append(_replay_day(members[pair], day, baseline, offer, model, config, reference,
                                affected, changes.get((pair, day)), scenario.assume_zero_remaining, boosted))
    issues = Counter(issue for d in days for issue in d.issues)
    if any(d.adjustment_source == "assumed_zero" for d in days):
        warnings.add("zero_spillover_assumption")
    if changes:
        warnings.add("supplied_adjustments")
    if any(n > 1 for n in coverage.values()):
        warnings.add("overlapping_windows")
    # Keep guard digits for totals so subtracting large calendar volumes preserves
    # the much smaller sum of daily differences.
    with localcontext() as context:
        context.prec += 16
        return _aggregate(scenario, case, members, config, post_days, offers, coverage, days, issues, warnings)


def _aggregate(scenario, case, members, config, post_days, offers, coverage, days, issues, warnings):
    total = _complete_sum(d.forecast for d in days)
    by_role = {}
    if total is not None and offers:
        # M4 owns attribution over the union of active and protected dates.
        pairs = [ForecastPair(retailer_id=d.retailer_id, sku_id=d.sku_id, day=d.day,
                              volume_unit=config.volume_unit, with_plan=d.forecast,
                              without_plan=d.baseline) for d in days if coverage[d.day]]
        portfolio = PortfolioCase(as_of=case.as_of, post_days=post_days,
                                  members=list(members.values()),
                                  offers=[Plan.model_validate(o.model_dump(exclude={"end"}) | {"day": day})
                                          for (_, day), o in offers.items()],
                                  forecasts=pairs)
        by_role = compare_portfolio(portfolio).by_role
    return CalendarResult(
        name=scenario.name, active_days=len(offers), overlapping_dates=sum(n > 1 for n in coverage.values()),
        direct_change=_complete_sum(d.direct_change for d in days),
        adjustment=_complete_sum(d.adjustment for d in days), forecast=total,
        vs_no_offers=total - sum(d.baseline for d in days) if total is not None else None,
        vs_reference=None, issues=dict(sorted(issues.items())), warnings=sorted(warnings),
        affected_by_role=by_role, days=days,
    )


def simulate_calendars(records, config: Config, case: SimulationCase, *, plans=None,
                       plan_config: Config | None = None, approved_reference: Reference | None = None,
                       settings: DemandSettings | None = None, response_method="linear") -> SimulationReport:
    """Simulate all alternatives from the same information through the end of as_of."""
    return _simulate(records, config, case, plans=plans, plan_config=plan_config,
                     approved_reference=approved_reference, settings=settings,
                     response_method=response_method)[0]


def _simulate(records, config, case, *, plans=None, plan_config=None, approved_reference=None, settings=None,
              response_method="linear"):
    """Also retain training evidence for the optional analyst report."""
    if response_method not in ("linear", "catboost"):
        raise ValueError("Choose the linear or catboost response method.")
    settings = settings or DemandSettings()
    if settings.history_before is not None or not case.as_of < case.start <= case.end:
        raise ValueError("use a single as_of date before the replay horizon")
    if approved_reference not in (None, "list_price"):
        raise ValueError("only list_price can be approved")
    for field in ("country", "category", "currency", "price_unit", "volume_unit"):
        if getattr(case, field) != getattr(config, field):
            raise ValueError(f"simulation and sellout disagree on {field}")
    if case.volume_unit == "pack":
        raise ValueError("simulation requires standardized physical volume")
    names = {c.name for c in case.calendars}
    members = {member.key: member for member in case.members}
    if len(names) != len(case.calendars) or case.reference not in names or len(members) != len(case.members):
        raise ValueError("use unique members and calendar names with one named reference")
    _, rows = _validated_sellout(records, config)
    rows = [row for row in rows if row.day <= case.as_of]
    if not rows:
        raise ValueError("no sellout history at the cutoff")
    _, archive = _plans(plans, plan_config, config)
    archive = {k: {d: p for d, p in dates.items() if d <= case.as_of}
               for k, dates in archive.items()}
    weeks, model, packs, timings, counts, boosted = _fit(
        rows, archive, config, settings, approved_reference, case.as_of + DAY, response_method)
    base = {}
    for i in range((case.end - case.start).days + 1):
        day = case.start + i * DAY
        for key, member in sorted(members.items()):
            value = weeks[key][day.weekday()].pooled if key in weeks else None
            reason = "insufficient_pooled_history" if value is None else None
            if config.quantity_unit == "pack":
                if member.pack_content is None or packs.get(key) is None:
                    reason = "unverified_pack"
                elif member.pack_content != packs[key]:
                    reason = "pack_mismatch"
            if member.pack_change_on is not None and day >= member.pack_change_on:
                reason = "planned_pack_change"
            base[key, day] = (None if reason else value, reason)
    results = [_replay(c, case, members, base, model, config, approved_reference,
                       settings.post_days, timings, boosted) for c in case.calendars]
    with localcontext() as context:
        context.prec += 16
        ref = next(r.forecast for r in results if r.name == case.reference)
        if ref is not None:
            results = [r.model_copy(update={"vs_reference": r.forecast - ref})
                       if r.forecast is not None else r for r in results]
        report = SimulationReport(case=case, settings=settings, approved_reference=approved_reference,
                                response_method=response_method,
                                history_through=max(r.day for r in rows), training_rows=len(rows),
                                response=model, baseline=_complete_sum(v for v, _ in base.values()), results=results)
        return report, weeks, counts, base
