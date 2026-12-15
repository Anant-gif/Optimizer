"""Rolling calendar-quarter evaluations. No future sellout is passed to a model fit."""
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from itertools import groupby
from statistics import mean

from pydantic import Field

from .campaigns import DemandSettings, _days, _events
from .config import Config
from .contracts import Contract, Id, Report
from .demand import ResponseModel, WeekForecast, fit_response, fit_weeks
from .events import Reference, _active, _company_depth
from .validation import InvalidBatch, _validate_rows, _validated_sellout

DAY = timedelta(days=1)
BASELINES = ("ordinary", "weekday", "pooled", "recent")


class Errors(Contract):
    count: int
    bias: Decimal | None
    mae: Decimal | None
    wape: Decimal | None


class Placebo(Contract):
    start: date
    actual: Decimal
    baseline: Decimal
    observed_excess: Decimal


class EventResult(Contract):
    campaign_id: Id | None
    mechanic: str
    start: date
    end: date
    issues: list[str]
    comparison_retailers: list[str]
    depth: Decimal | None
    actual: Decimal
    baseline: Decimal | None
    observed_excess: Decimal | None
    predicted_plan: Decimal | None
    modeled_uplift: Decimal | None
    relative_uplift: Decimal | None
    residual: Decimal | None
    post_actual: Decimal | None
    post_baseline: Decimal | None


class SeriesResult(Contract):
    retailer_id: Id
    sku_id: Id
    missing_days: int
    ordinary_days: int
    forecast_by_weekday: dict[int, WeekForecast]
    supported_days: dict[str, int]
    ordinary_errors: dict[str, Errors]
    placebo_errors: Errors
    placebos: list[Placebo]
    events: list[EventResult]
    campaign_errors: dict[str, Errors]
    unmatched_plan_days: int


class Quarter(Contract):
    start: date
    end: date
    response: ResponseModel
    series: list[SeriesResult]
    ordinary_errors: dict[str, Errors] = Field(default_factory=dict)
    recent_supported_days: int = 0


class BacktestReport(Contract):
    validation: Report
    plan_validation: Report | None
    approved_reference: Reference | None
    settings: DemandSettings
    quarters: list[Quarter]

    def summary(self):
        def fmt(value):
            return "–" if value is None else f"{value:.2f}"

        batch = self.validation
        lines = [f"{batch.country} {batch.category} | volume unit {batch.volume_unit} | "
                 f"{len(self.quarters)} calendar quarters",
                 "Forecast comparisons on shared dates. Modeled differences are observational."]
        if not self.quarters:
            lines.append("No complete calendar quarter with earlier history.")
        if self.settings.min_reporting_stores is None:
            lines.append("Reporting coverage unchecked.")
        if not self.approved_reference or not self.plan_validation:
            lines.append("Promotion response needs a dated plan and approved list price.")
        for q in self.quarters:
            lines.append(f"\n{q.start} through {q.end} | {q.response.training_events} earlier events"
                         f" | response slope {fmt(q.response.slope)}")
            if q.ordinary_errors:
                lines.append(f"Recent history available on {q.recent_supported_days} of "
                             f"{q.ordinary_errors['pooled'].count} shared ordinary days")
            for s in q.series:
                metrics = s.ordinary_errors
                errors = " / ".join(fmt(score.mae) for score in metrics.values())
                lines.append(f"{s.retailer_id}/{s.sku_id} | shared {metrics['pooled'].count}/{s.ordinary_days}"
                             f" | {' / '.join(metrics)} MAE {errors}"
                             f" | missing dates {s.missing_days}")
                lines.append(f"  {len(s.placebos)} placebo weekends | total-volume MAE "
                             f"{fmt(s.placebo_errors.mae)} | unmatched plan days {s.unmatched_plan_days}")
                for e in s.events:
                    result = (", ".join(e.issues) if e.issues else
                              f"baseline {fmt(e.baseline)} | plan {fmt(e.predicted_plan)}"
                              f" | modeled difference {fmt(e.modeled_uplift)} | actual {fmt(e.actual)}")
                    lines.append(f"  {e.campaign_id or '(inferred)'} {e.start} | {result}"
                                 f" | comparison retailers {len(e.comparison_retailers)}")
        return "\n".join(lines)


def _errors(pairs):
    """Forecast minus actual, with a shared denominator for all methods."""
    errors = []
    total = Decimal(0)
    for prediction, actual in pairs:
        errors.append(prediction - actual)
        total += actual
    absolute = [abs(value) for value in errors]
    return Errors(count=len(errors), bias=mean(errors) if errors else None,
                  mae=mean(absolute) if errors else None, wape=sum(absolute) / total if total else None)


def _quarter_bounds(rows):
    first = min(r.day for r in rows)
    last = max(r.day for r in rows)
    start = date(first.year, 1 + (first.month - 1) // 3 * 3, 1)
    while start.year < 9999 or start.month < 10:
        following = date(start.year + (start.month == 10), 1 if start.month == 10 else start.month + 3, 1)
        if following - DAY > last:
            break
        if start > first:
            yield start, following - DAY
        start = following


def _plans(plans, cfg, sellout):
    if plans is None and cfg is None:
        return None, {}
    if plans is None or cfg is None or cfg.dataset != "plan":
        raise ValueError("provide both plan records and a plan config")
    for field in ("country", "category", "currency", "volume_unit", "quantity_unit",
                  "price_unit", "company_price_basis"):
        if getattr(cfg, field) != getattr(sellout, field):
            raise ValueError(f"plan and sellout disagree on {field}")
    rows = []
    report = _validate_rows(plans, cfg, rows)
    if report.errors:
        raise InvalidBatch(report)
    report = report.model_copy(update={"mechanics": dict(sorted(report.mechanics.items()))})
    by_series = defaultdict(dict)
    for row in rows:
        by_series[row.retailer_id, row.sku_id][row.day] = row
    return report, by_series


def _depth(event, active, plans, cutoff, config, reference):
    """Require the same complete price-cut schedule in the prior plan and event history."""
    if not reference:
        return None, "no_approved_reference"
    depths = set()
    for row in active:
        plan = plans.get(row.day)
        if plan is None:
            return None, "missing_plan"
        if plan.decision_date >= cutoff:
            return None, "late_plan"
        if (plan.campaign_id != event.campaign_id or plan.mechanic != "price_cut"
                or plan.company_promo_price != row.company_promo_price
                or plan.list_price != row.list_price):
            return None, "plan_mismatch"
        depth, reason = _company_depth(plan, config, reference)
        if reason:
            return None, reason
        depths.add(depth)
    scheduled = {day for day, p in plans.items() if p.decision_date < cutoff
                 and p.campaign_id == event.campaign_id}
    if scheduled != {r.day for r in active} or len(depths) != 1:
        return None, "plan_mismatch"
    return depths.pop(), None


def _targets(rows, days, start, end):
    """Exclude dates after a change in standard pack until the next model fit."""
    index = {}
    for row, day in zip(rows, days, strict=True):
        if start <= day.day <= end:
            if "standard_pack_change" in day.issues:
                break
            index[day.day] = (row, day)
    return index


def _planned_days(calendar, cutoff, post_days):
    """Never use a known planned offer or its protected days as a placebo or control."""
    excluded = set()
    for day, plan in calendar.items():
        if plan.decision_date < cutoff and _active(plan):
            excluded.update(day + i * DAY for i in range(post_days + 1))
    return excluded


def _placebos(ordinary, index, week):
    # Fixed Friday–Sunday windows. Never select a placebo based on its sales level.
    for start in sorted(ordinary):
        if start.weekday() != 4:
            continue
        dates = [start + i * DAY for i in range(3)]
        if not ordinary.issuperset(dates) or any(week[d.weekday()].pooled is None for d in dates):
            continue
        actual = sum(index[d][1].volume for d in dates)
        baseline = sum(week[d.weekday()].pooled for d in dates)
        yield Placebo(start=start, actual=actual, baseline=baseline, observed_excess=actual - baseline)


def _evaluate_event(event, rows, index, week, plans, controls, model, config, settings, reference, end):
    start, final = event.first_observed, event.last_observed
    issues = set(event.issues)
    active = [row for row in rows if start <= row.day <= final and
              row.campaign_id == event.campaign_id and row.mechanic == "price_cut"]
    # The frozen forecasts below are independent of the daily rolling history.
    issues.discard("insufficient_weekday_history")
    if event.mechanic == "price_cut" and any(row.day not in index for row in active):
        issues.add("unavailable_target")
    if any(week[row.day.weekday()].pooled is None for row in active):
        issues.add("insufficient_pooled_history")
    if (end - final).days < settings.post_days:
        issues.add("post_window_crosses_quarter")
        post = []
    else:
        post = [final + i * DAY for i in range(1, settings.post_days + 1)]
        if any(d not in index or index[d][1].mechanic != "no_company_offer"
               or (d in plans and plans[d].decision_date < settings.history_before and _active(plans[d]))
               or set(index[d][1].issues) - {"post_offer_window"}
               or week[d.weekday()].pooled is None for d in post):
            issues.add("incomplete_post_window")
    comparisons = sorted(retailer for retailer, dates in controls.items()
                         if active and all(r.day in dates for r in active))
    baseline = predicted = depth = post_actual = post_baseline = None
    actual = event.observed_volume
    if not issues:
        baseline = sum(week[r.day.weekday()].pooled for r in active)
        if post:
            post_actual = sum(index[d][1].volume for d in post)
            post_baseline = sum(week[d.weekday()].pooled for d in post)
        depth, reason = _depth(event, active, plans, settings.history_before, config, reference)
        if reason:
            issues.add(reason)
        elif not baseline:
            issues.add("zero_baseline")
        else:
            predicted, reason = model.predict(baseline, depth)
            if reason:
                issues.add(reason)
    difference = predicted - baseline if predicted is not None else None
    return EventResult(
        campaign_id=event.campaign_id, mechanic=event.mechanic, start=start, end=final,
        issues=sorted(issues), comparison_retailers=comparisons, depth=depth,
        actual=actual, baseline=baseline, predicted_plan=predicted,
        observed_excess=actual - baseline if baseline is not None else None,
        modeled_uplift=difference, relative_uplift=difference / baseline if difference is not None else None,
        residual=actual - predicted if predicted is not None else None,
        post_actual=post_actual, post_baseline=post_baseline,
    )


def _training_days(days, protected, cutoff):
    return [d for d in days if d.day < cutoff
            and (d.day not in protected or "standard_pack_change" in d.issues)]


def _fold(groups, plans, config, settings, reference, start, end, samples):
    model = fit_response(samples)
    settings = settings.model_copy(update={"history_before": start})
    series, ordinary_pairs = [], []
    histories, targets, training = {}, {}, {}
    eligible = {}
    for key in sorted(groups.keys() | plans.keys()):
        rows = [r for r in groups.get(key, []) if r.day <= end]
        if not rows and not any(start <= d <= end for d in plans.get(key, {})):
            continue
        days = list(_days(rows, config, settings))
        histories[key] = rows, days
        targets[key] = _targets(rows, days, start, end)
        protected = _planned_days(plans.get(key, {}), start, settings.post_days)
        training[key] = _training_days(days, protected, start)
        eligible[key] = {d for d, (_, check) in targets[key].items()
                         if check.ordinary_eligible and d not in protected}
    forecasts = fit_weeks(training, start, settings)
    for key, (rows, days) in histories.items():
        retailer, sku = key
        week, index = forecasts[key], targets[key]
        ordinary = eligible[key]
        shared = sorted(d for d in ordinary if week[d.weekday()].pooled is not None)
        pairs = [(week[d.weekday()], index[d][1].volume) for d in shared]
        ordinary_pairs.extend(pairs)
        metrics = _ordinary_errors(pairs)
        supported = {m: sum(getattr(week[d.weekday()], m) is not None for d in ordinary) for m in BASELINES}
        controls = {other: eligible[other, item] for other, item in targets
                    if item == sku and other != retailer}
        calendar = plans.get(key, {})
        events = []
        for event in _events(rows, days, settings):
            if event.last_observed < start:
                continue
            result = _evaluate_event(event, rows, index, week, calendar, controls, model,
                                     config, settings, reference, end)
            events.append(result)
            if result.depth and result.baseline:
                samples.append((key, result.start, result.depth, result.observed_excess / result.baseline))
        scored = [e for e in events if e.predicted_plan is not None]
        unmatched = sum(1 for d, p in calendar.items()
                        if start <= d <= end and _active(p) and
                        (p.decision_date >= start or d not in index
                         or index[d][0].campaign_id != p.campaign_id
                         or index[d][0].mechanic != p.mechanic
                         or index[d][0].company_promo_price != p.company_promo_price
                         or index[d][0].list_price != p.list_price))
        placebos = list(_placebos(ordinary, index, week))
        missing = (end - start).days + 1 - sum(r.day >= start for r in rows)
        series.append(SeriesResult(
            retailer_id=retailer, sku_id=sku, missing_days=missing, ordinary_days=len(ordinary),
            forecast_by_weekday=week, supported_days=supported, ordinary_errors=metrics,
            placebo_errors=_errors((p.baseline, p.actual) for p in placebos),
            placebos=placebos, events=events,
            campaign_errors={name: _errors((getattr(e, name), e.actual) for e in scored)
                             for name in ("baseline", "predicted_plan")},
            unmatched_plan_days=unmatched,
        ))
    return Quarter(start=start, end=end, response=model, series=series,
                   ordinary_errors=_ordinary_errors(ordinary_pairs),
                   recent_supported_days=sum(w.recent_supported for w, _ in ordinary_pairs))


def _ordinary_errors(pairs):
    return {name: _errors((getattr(week, name), actual) for week, actual in pairs)
            for name in BASELINES}


def _fit_quarters(rows, calendar, config, settings, reference):
    groups = {key: list(group) for key, group in groupby(rows, key=lambda r: (r.retailer_id, r.sku_id))}
    samples = []
    quarters = [_fold(groups, calendar, config, settings, reference, start, end, samples)
                for start, end in _quarter_bounds(rows)]
    return quarters, samples


def backtest_quarters(records, config: Config, *, plans=None, plan_config: Config | None = None,
                      approved_reference: Reference | None = None,
                      settings: DemandSettings | None = None) -> BacktestReport:
    """Evaluate expanding calendar quarters using a fresh frozen history at each boundary."""
    settings = settings or DemandSettings()
    if settings.history_before is not None:
        raise ValueError("quarterly tests set their own history cutoffs")
    if approved_reference not in (None, "list_price"):
        raise ValueError("only list_price is supported as an approved reference")
    report, rows = _validated_sellout(records, config)
    plan_report, calendar = _plans(plans, plan_config, config)
    quarters, _ = _fit_quarters(rows, calendar, config, settings, approved_reference)
    return BacktestReport(validation=report, plan_validation=plan_report,
                          approved_reference=approved_reference, settings=settings, quarters=quarters)
