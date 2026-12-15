"""Small pooled demand model. Fit from completed history, score from calendar inputs."""
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from statistics import mean, median

from .baselines import DemandHistory
from .contracts import Contract


class WeekForecast(Contract):
    ordinary: Decimal | None
    weekday: Decimal | None
    pooled: Decimal | None
    weekday_count: int
    recent: Decimal | None = None
    recent_supported: bool = False


class ResponseModel(Contract):
    training_events: int
    training_series: int
    start_dates: int
    minimum_depth: Decimal | None
    maximum_depth: Decimal | None
    slope: Decimal | None

    def predict(self, baseline, depth):
        if self.slope is None:
            return None, "insufficient_training_events"
        if not self.minimum_depth <= depth <= self.maximum_depth:
            return None, "unsupported_depth"
        return baseline * (1 + self.slope * depth), None


def fit_response(samples):
    """One vote per complete event, regressing fractional excess on approved depth."""
    series = {key for key, _, _, _ in samples}
    dates = {day for _, day, _, _ in samples}
    depths = [depth for _, _, depth, _ in samples]
    slope = None
    if len(series) >= 2 and len(dates) >= 2 and len(set(depths)) >= 2:
        slope = sum(depth * excess for _, _, depth, excess in samples) / sum(d * d for d in depths)
        # A linear response must not yield negative volume in the supported range.
        if 1 + slope * max(depths) < 0:
            slope = None
    return ResponseModel(training_events=len(samples), training_series=len(series),
                         start_dates=len(dates), minimum_depth=min(depths, default=None),
                         maximum_depth=max(depths, default=None), slope=slope)


def _recent_factor(samples, cutoff, scale):
    """Blend the local level with the latest three weeks, weighting weekdays equally."""
    buckets = [[] for _ in range(7)]
    for day, volume in samples:
        if (cutoff - day).days <= 21:
            buckets[day.weekday()].append(volume)
    if any(len(bucket) < 2 for bucket in buckets):
        return None
    recent = mean(median(bucket) for bucket in buckets)
    return (1 + recent / scale) / 2


def fit_weeks(training, cutoff: date, settings):
    """Pool normalized weekly shapes. Keep volume levels local to each retailer and SKU."""
    histories = {}
    shapes = defaultdict(list)
    scales, factors = {}, {}
    for key, days in training.items():
        history = DemandHistory(settings.lookback_days, settings.min_ordinary_days,
                                settings.min_weekdays)
        for day in days:
            if day.day >= cutoff:
                raise ValueError("training observations must precede cutoff")
            if "standard_pack_change" in day.issues:
                history.reset()
            if day.ordinary_eligible:
                history.add(day.day, day.volume)
        week = {}
        for offset in range(7):
            target = cutoff + timedelta(days=offset)
            week[target.weekday()] = history.estimate(target, cutoff)
        histories[key] = week
        values = [v.weekday_median for v in week.values()]
        if None in values or not sum(values) or week[0].ordinary_median is None:
            continue
        scale = mean(values)
        scales[key] = scale
        factors[key] = _recent_factor(history.samples, cutoff, scale)
        for weekday, estimate in week.items():
            shapes[weekday].append(estimate.weekday_median / scale)

    forecasts = {}
    for key, week in histories.items():
        forecasts[key] = {}
        factor = factors.get(key)
        for weekday, estimate in week.items():
            pooled = None
            if key in scales and len(scales) >= 2:
                n = estimate.same_weekday_days
                prior = scales[key] * median(shapes[weekday])
                weight = settings.min_weekdays
                pooled = (estimate.weekday_median * n + prior * weight) / (n + weight)
            forecasts[key][weekday] = WeekForecast(
                ordinary=estimate.ordinary_median, weekday=estimate.weekday_median,
                pooled=pooled, weekday_count=estimate.same_weekday_days,
                recent=pooled * factor if pooled is not None and factor is not None else pooled,
                recent_supported=pooled is not None and factor is not None,
            )
    return forecasts
