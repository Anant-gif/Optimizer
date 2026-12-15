"""Descriptive differences over non-duplicated historical offer and follow-up dates."""
from collections import Counter, defaultdict
from datetime import timedelta
from decimal import Decimal, localcontext
from itertools import groupby

from .backtest import _targets
from .campaigns import _days
from .profiling import _active
from .validation import _validated_sellout


def _quarter_shift(quarter, indexes, post_days):
    # Count each member-date once across all matched offers, even with overlapping windows.
    active, coverage = defaultdict(set), Counter()
    for series in quarter.series:
        for e in series.events:
            if e.depth is None or not e.baseline:
                continue
            for i in range((e.end - e.start).days + 1 + post_days):
                day = e.start + timedelta(days=i)
                coverage[day] += 1
                if day <= e.end:
                    active[day].add((series.retailer_id, series.sku_id))
    totals, excluded, counts = defaultdict(Decimal), Counter(), Counter()
    if not coverage:
        return dict(start=quarter.start, end=quarter.end, days=0, overlapping_days=0,
                    member_days=0, excluded={}, roles={}, total=None)
    for series in quarter.series:
        key = series.retailer_id, series.sku_id
        for day, windows in coverage.items():
            record = indexes[key].get(day)
            base = series.forecast_by_weekday[day.weekday()].pooled
            if record is None or base is None:
                excluded["missing_day_or_baseline"] += 1
                continue
            row, check = record
            if key in active[day]:
                role = "promoted"
            elif _active(row) or check.mechanic != "no_company_offer":
                excluded["other_offer_or_unknown_status"] += 1
                continue
            elif set(check.issues) - {"post_offer_window"}:
                excluded["ineligible_day"] += 1
                continue
            elif "post_offer_window" in check.issues and not any(
                    key in active.get(day - timedelta(days=k), ()) for k in range(1, post_days + 1)):
                excluded["other_post_window"] += 1
                continue
            elif windows > 1:
                role = "overlap"
            elif not active[day]:
                role = "post"
            else:
                retailer, sku = next(iter(active[day]))
                role = ("other_sku" if key[0] == retailer else
                        "other_retailer" if key[1] == sku else "other_series")
            totals[role] += row.volume - base
            counts[role] += 1
    return dict(start=quarter.start, end=quarter.end, days=len(coverage),
                overlapping_days=sum(n > 1 for n in coverage.values()),
                member_days=len(coverage)*len(quarter.series), excluded=dict(excluded),
                roles={r: dict(member_days=counts[r], difference=totals[r]) for r in sorted(totals)},
                total=sum(totals.values()) if coverage and not excluded else None)


def historical_shifts(records, config, report):
    """Use the same frozen weekday baselines as the quarterly backtest."""
    if config.volume_unit == "pack":
        raise ValueError("Use physical volume to compare products.")
    validation, rows = _validated_sellout(records, config)
    if validation != report.validation:
        raise ValueError("Run the backtest on this sales batch.")
    groups = {key: list(group) for key, group in groupby(rows, key=lambda r: (r.retailer_id, r.sku_id))}
    checks = {key: list(_days(items, config, report.settings)) for key, items in groups.items()}
    results = []
    for q in report.quarters:
        indexes = {k: _targets(items, checks[k], q.start, q.end) for k, items in groups.items()}
        with localcontext() as ctx:
            ctx.prec = max(ctx.prec, 60)
            results.append(_quarter_shift(q, defaultdict(dict, indexes), report.settings.post_days))
    return results
