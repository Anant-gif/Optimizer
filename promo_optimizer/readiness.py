"""Evidence available at a planning cutoff, independent of future outcomes."""
from datetime import date
from decimal import Decimal

from .contracts import Contract
from .simulation import Calendar, _simulate


class SeriesEvidence(Contract):
    retailer: str
    sku: str
    available_days: int
    total_days: int
    weekday_counts: list[int]
    campaigns: int
    response: str
    issues: list[str]


class ReadinessReport(Contract):
    as_of: date
    min_depth: Decimal | None
    max_depth: Decimal | None
    training_events: int
    series: list[SeriesEvidence]


def evidence(sim, weeks, counts, base):
    model = sim.response
    series = []
    support = {}
    for (pair, _), (_, reason) in base.items():
        support.setdefault(pair, []).append(reason)
    for pair, reasons in sorted(support.items()):
        week = weeks.get(pair)
        response = "unavailable" if model.slope is None else ("pooled only" if not counts[pair] else "local + pooled")
        issues = sorted(set(filter(None, reasons)))
        if sim.settings.min_reporting_stores is None:
            issues.append("reporting_coverage_unchecked")
        series.append(SeriesEvidence(retailer=pair[0], sku=pair[1], available_days=reasons.count(None),
                                     total_days=len(reasons), campaigns=counts[pair], response=response,
                                     weekday_counts=[week[i].weekday_count if week else 0 for i in range(7)],
                                     issues=issues))
    return ReadinessReport(as_of=sim.case.as_of, min_depth=model.minimum_depth, max_depth=model.maximum_depth,
                           training_events=model.training_events, series=series)


def preview_readiness(sales, cfg, case, as_of, **options):
    preview = case.model_copy(update=dict(as_of=as_of, reference="Baseline", calendars=[
        Calendar(name="Baseline", offers=[])]))
    return evidence(*_simulate(sales, cfg, preview, **options))
