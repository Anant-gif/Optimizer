"""Transparent ordinary-volume benchmarks and held-out errors."""
from collections import deque
from datetime import date
from decimal import Decimal
from statistics import mean, median

from .contracts import Contract


class DemandEstimate(Contract):
    ordinary_days: int
    same_weekday_days: int
    last_ordinary: date | None
    ordinary_median: Decimal | None
    weekday_median: Decimal | None


class DemandHistory:
    """One retailer and SKU. Only admitted observations enter the rolling window."""

    def __init__(self, lookback_days, min_ordinary_days, min_weekdays):
        self.lookback_days = lookback_days
        self.min_ordinary_days = min_ordinary_days
        self.min_weekdays = min_weekdays
        self.samples = deque()

    def add(self, day: date, volume: Decimal):
        self.samples.append((day, volume))

    def reset(self):
        self.samples.clear()

    def estimate(self, target: date, cutoff: date) -> DemandEstimate:
        start = cutoff.toordinal() - self.lookback_days
        while self.samples and self.samples[0][0].toordinal() < start:
            self.samples.popleft()
        ordinary = [value for _, value in self.samples]
        same = [value for day, value in self.samples if day.weekday() == target.weekday()]
        return DemandEstimate(
            ordinary_days=len(ordinary), same_weekday_days=len(same),
            last_ordinary=self.samples[-1][0] if self.samples else None,
            ordinary_median=median(ordinary) if len(ordinary) >= self.min_ordinary_days else None,
            weekday_median=median(same) if len(same) >= self.min_weekdays else None,
        )


class DemandScore(Contract):
    scored_days: int
    bias: Decimal | None
    mae: Decimal | None
    matched_mae: Decimal | None
    wape: Decimal | None


def score(days, matched, method) -> DemandScore:
    """Score all supported days and compare the two methods on shared dates."""
    errors = []
    total = Decimal(0)
    for day in days:
        forecast = getattr(day.estimate, method)
        if forecast is not None:
            errors.append(forecast - day.volume)
            total += day.volume
    shared = [abs(getattr(d.estimate, method) - d.volume) for d in matched]
    absolute = [abs(error) for error in errors]
    return DemandScore(scored_days=len(errors), bias=mean(errors) if errors else None,
                       mae=mean(absolute) if errors else None,
                       matched_mae=mean(shared) if shared else None,
                       wape=sum(absolute) / total if total else None)
