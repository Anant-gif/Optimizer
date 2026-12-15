"""Compare event-level response models with expanding quarterly training windows."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from math import ceil, isfinite

from .backtest import BacktestReport, _errors, backtest_quarters
from .shifts import historical_shifts


@dataclass(frozen=True)
class Campaign:
    retailer: str
    sku: str
    start: date
    duration: int
    depth: Decimal

    def features(self):
        return [self.retailer, self.sku, self.start.weekday(), self.duration,
                self.start.month, float(self.depth)]


def observations(quarter):
    """Use only events with a matched pre-quarter decision and a positive frozen baseline."""
    for series in quarter.series:
        for event in series.events:
            if event.depth and event.baseline:
                yield Campaign(series.retailer_id, series.sku_id, event.start,
                               (event.end - event.start).days + 1, event.depth), event


def _backend():
    try:
        from catboost import CatBoostRegressor
    except ImportError as exc:
        raise ValueError("Install the optional model dependency with pip install -e '.[ml]'") from exc
    return CatBoostRegressor


class BoostedResponse:
    """Predict excess / baseline for one booked offer. No sale outcomes in features."""
    def __init__(self, history):
        regressor = _backend()
        self.model = None
        self.depths = Counter(c.depth for c, _ in history)
        self.cache = {}
        if (len(self.depths) < 2 or len({c.start for c, _ in history}) < 2 or
                len({(c.retailer, c.sku) for c, _ in history}) < 2):
            return
        targets = [float(e.observed_excess / e.baseline) for _, e in history]
        if any(not isfinite(x) for x in targets):
            raise ValueError("Non-finite campaign response.")
        self.model = regressor(iterations=80, depth=4, learning_rate=0.07, loss_function="RMSE",
                               random_seed=17, thread_count=1, verbose=False, allow_writing_files=False,
                               allow_const_label=True, one_hot_max_size=16, bootstrap_type="No",
                               random_strength=0)
        self.model.fit([c.features() for c, _ in history], targets, cat_features=[0, 1])

    def predict(self, campaign):
        if self.model is None:
            return None, "insufficient_training_events"
        if not min(self.depths) <= campaign.depth <= max(self.depths):
            return None, "unsupported_depth"
        if campaign not in self.cache:
            value = self.model.predict([campaign.features()], thread_count=1)[0]
            if not isfinite(value) or value < -1:
                return None, "invalid_response"
            self.cache[campaign] = Decimal(str(float(value)))
        return self.cache[campaign], None


def _metrics(rows):
    return {method: _errors((row[method], row["actual"]) for row in rows).model_dump()
            for method in ("baseline", "linear", "catboost")}


def _radius(errors):
    """Historical 90% absolute error rank in baseline units, using earlier holdouts only."""
    rank = ceil((len(errors) + 1) * 9 / 10)
    return sorted(errors)[rank - 1] if rank <= len(errors) else None


def benchmark(report: BacktestReport):
    """Compare the same campaign totals under all three forecasts. Retain exclusions."""
    history, scored, quarters = [], [], []
    past_errors = []
    for q in report.quarters:
        model = BoostedResponse(history)
        radius = _radius(past_errors)
        held = []
        skipped = Counter()
        for series in q.series:
            for e in series.events:
                if not e.depth or not e.baseline:
                    skipped.update(e.issues or ["missing_baseline_or_depth"])
        examples = list(observations(q))
        for campaign, e in examples:
            response, reason = model.predict(campaign)
            if reason or e.predicted_plan is None:
                skipped.update([reason] if reason else e.issues)
                continue
            prediction = e.baseline * (1 + response)
            half_width = e.baseline * radius if radius is not None else None
            held.append(dict(retailer=campaign.retailer, sku=campaign.sku, start=e.start, end=e.end,
                             campaign=e.campaign_id, depth=e.depth, baseline=e.baseline, actual=e.actual,
                             linear=e.predicted_plan, catboost=prediction,
                             lower=max(Decimal(0), prediction - half_width) if half_width is not None else None,
                             upper=prediction + half_width if half_width is not None else None,
                             post_change=e.post_actual - e.post_baseline if e.post_actual is not None else None,
                             comparison_retailers=len(e.comparison_retailers)))
        quarters.append(dict(start=q.start, end=q.end, training_events=len(history),
                             observed_events=sum(len(s.events) for s in q.series),
                             unmatched_plan_days=sum(s.unmatched_plan_days for s in q.series),
                             excluded_reasons=dict(sorted(skipped.items())), scores=_metrics(held),
                             prior_errors=len(past_errors), events=held))
        # Append only after every prediction for this quarter has been frozen.
        history.extend(examples)
        scored.extend(held)
        past_errors.extend(abs(r["catboost"] - r["actual"]) / r["baseline"] for r in held)
    covered = [r for r in scored if r["lower"] is not None]
    by_retailer = defaultdict(list)
    for row in scored:
        by_retailer[row["retailer"]].append(row)
    return dict(country=report.validation.country, category=report.validation.category,
                unit=report.validation.volume_unit, approved_reference=report.approved_reference,
                coverage_checked=report.settings.min_reporting_stores is not None,
                observed_events=sum(q["observed_events"] for q in quarters), shared_events=len(scored),
                scores=_metrics(scored), quarters=quarters, band_events=len(covered),
                retailer_scores={key: _metrics(items) for key, items in sorted(by_retailer.items())},
                inside_band=sum(r["lower"] <= r["actual"] <= r["upper"] for r in covered))


def benchmark_records(records, config, **options):
    """Run the matched forecast benchmark and descriptive shifts on the same source."""
    rows = list(records)
    report = backtest_quarters(rows, config, **options)
    result = benchmark(report)
    if config.volume_unit != "pack":
        result["shifts"] = historical_shifts(rows, config, report)
    return result


def summary(result):
    lines = [f'{result["country"]} {result["category"]} | {result["unit"]} | '
             f'{result["shared_events"]} of {result["observed_events"]} campaign records scored',
             "Errors compare forecast and actual promoted volume. Causal uplift is unverified."]
    if not result["coverage_checked"]:
        lines.append("Store reporting coverage unchecked.")
    if not result["approved_reference"]:
        lines.append("No approved price reference.")
    for q in result["quarters"]:
        lines.append(f'{q["start"]} | trained on {q["training_events"]} | scored {len(q["events"])}'
                     f' | unmatched plan days {q["unmatched_plan_days"]}')
        if q["excluded_reasons"]:
            lines.append("  " + ", ".join(f"{k} ({n})" for k, n in q["excluded_reasons"].items()))
    for name, score in result["scores"].items():
        if score["count"]:
            wape = f'{score["wape"]:.2%}' if score["wape"] is not None else "undefined"
            lines.append(f'{name:10} | MAE {score["mae"]:.2f} | bias {score["bias"]:+.2f} | WAPE {wape}')
    lines.append(f'Historical error band | {result["inside_band"]} inside of {result["band_events"]} evaluated'
                 if result["band_events"] else "Historical error band unavailable for these holdouts.")
    if result.get("shifts"):
        lines.append("Observed differences by exposure, including training quarters. Attribution is unknown.")
        for q in result["shifts"]:
            net = "withheld" if q["total"] is None else f'{q["total"]:+.2f}'
            lines.append(f'{q["start"]} | {q["overlapping_days"]} overlapping dates'
                         f' | {sum(q["excluded"].values())} excluded member days | total {net}')
    return "\n".join(lines)
