"""Experimental single-offer volume forecasts over a fixed physical portfolio."""
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from itertools import groupby

from .backtest import DAY, _fit_quarters, _planned_days, _plans, _targets
from .benchmark import Campaign, _radius, observations
from .campaigns import DemandSettings, _days
from .demand import fit_response
from .events import _active
from .portfolio import _role
from .simulation import Adjustment, simulate_calendars
from .validation import _validated_sellout


@dataclass(frozen=True)
class Estimate:
    direct: Decimal
    changes: dict[str, Decimal]
    lower: Decimal | None
    upper: Decimal | None
    training_events: int
    calibration_events: int

    @property
    def net(self):
        return self.direct + sum(self.changes.values())

    @property
    def risk(self):
        if self.lower is None:
            return "insufficient_history"
        if self.upper <= 0:
            return "no_gain_in_range"
        return "downside_possible" if self.lower <= 0 else "positive_range"


@dataclass(frozen=True)
class Holdout:
    campaign: Campaign
    observed_excess: Decimal
    estimate: Estimate | None


def _cells(campaign, members, post_days):
    """Partition every affected member-day except the direct sale itself."""
    source = campaign.retailer, campaign.sku
    for offset in range(campaign.duration + post_days):
        day = campaign.start + offset * DAY
        lag = offset - campaign.duration + 1
        for key in members:
            if lag > 0:
                role = f"post_{lag}" if key == source else "peer_post"
            elif key != source:
                role = _role(key, {source}, 1)
            else:
                continue
            yield key, day, role


def _sample(campaign, members, post_days, indexes, weeks, protected):
    baseline, delta = defaultdict(Decimal), defaultdict(Decimal)
    for key, day, role in _cells(campaign, members, post_days):
        record = indexes[key].get(day)
        if record is None:
            return None
        _, check = record
        if role.startswith("post_"):
            # The backtest has already checked the promoted member's own follow-up.
            if check.mechanic != "no_company_offer" or set(check.issues) - {"post_offer_window"}:
                return None
        elif day in protected[key] or not check.ordinary_eligible:
            return None
        value = weeks[key][day.weekday()].pooled
        if not value:
            return None
        baseline[role] += value
        delta[role] += check.volume - value
    return baseline, delta


def _fit(history):
    if len(history) < 6:
        return {}
    # Give a campaign one vote per role regardless of how many peers it has.
    samples = defaultdict(list)
    for c, changes in history:
        for role, change in changes.items():
            samples[role].append(((c.retailer, c.sku), c.start, c.depth, change))
    return {role: fit_response(items) for role, items in samples.items() if len(items) >= 6}


def _predict(models, campaign, direct_base, direct, bases, errors):
    if direct is None or not direct_base or not bases or not bases.keys() <= models.keys():
        return None
    changes = {}
    for role, base in bases.items():
        predicted, reason = models[role].predict(base, campaign.depth)
        if reason:
            return None
        changes[role] = predicted - base
    net = direct + sum(changes.values())
    radius = _radius(errors)
    lower = upper = None
    if radius is not None:
        lower = max(-direct_base - sum(bases.values()), net - direct_base * radius)
        upper = net + direct_base * radius
    return Estimate(direct, changes, lower, upper, min(models[r].training_events for r in bases), len(errors))


def _rolling(rows, archive, config, settings, reference, members):
    quarters, _ = _fit_quarters(rows, archive, config, settings, reference)
    groups = {k: list(g) for k, g in groupby(rows, key=lambda r: (r.retailer_id, r.sku_id))}
    checks = {k: list(_days(g, config, settings)) for k, g in groups.items()}
    history, errors, tests = defaultdict(list), defaultdict(list), []
    for quarter in quarters:
        weeks = {(s.retailer_id, s.sku_id): s.forecast_by_weekday for s in quarter.series}
        if not set(members) <= weeks.keys():
            continue
        indexes = {k: _targets(groups[k], checks[k], quarter.start, quarter.end) for k in members}
        protected = {k: _planned_days(archive.get(k, {}), quarter.start, settings.post_days)
                     for k in members}
        models = {duration: _fit(items) for duration, items in history.items()}
        new_errors = defaultdict(list)
        for campaign, event in observations(quarter):
            key = campaign.retailer, campaign.sku
            if any(quarter.start > plan.decision_date and _active(plan)
                   and event.start - settings.post_days * DAY <= day < event.start
                   for day, plan in archive.get(key, {}).items()):
                continue
            sample = _sample(campaign, members, settings.post_days, indexes, weeks, protected)
            if sample is None:
                continue
            bases, delta = sample
            duration = campaign.duration
            estimate = _predict(models.get(duration, {}), campaign, event.baseline,
                                event.modeled_uplift, bases, errors[duration])
            actual = event.observed_excess + sum(delta.values())
            tests.append(Holdout(campaign, actual, estimate))
            if estimate:
                new_errors[duration].append(abs(actual - estimate.net) / event.baseline)
            history[duration].append((campaign, {role: value / bases[role] for role, value in delta.items()}))
        # No event can use another outcome from its own quarter.
        for duration, residuals in new_errors.items():
            errors[duration].extend(residuals)
    return tests, {duration: _fit(items) for duration, items in history.items()}, errors


def forecast_effects(records, config, case, *, plans, plan_config, approved_reference,
                     settings=None):
    """Return clean historical trials, supported estimates by calendar and a replay with adjustments.

    Each alternative may contain at most one offer. Unscored
    alternatives retain unknown secondary effects in the returned simulation.
    """
    settings = settings or DemandSettings()
    if not settings.post_days or len(case.members) < 2 or config.volume_unit == "pack":
        raise ValueError("Provide physical volumes, peers and a follow-up period.")
    if any(c.adjustments or len(c.offers) > 1 for c in case.calendars):
        raise ValueError("Supply single offers without manual adjustments.")
    records, plans = list(records), list(plans)
    _, rows = _validated_sellout(records, config)
    rows = [r for r in rows if r.day <= case.as_of]
    _, archive = _plans(plans, plan_config, config)
    archive = {k: {d: p for d, p in entries.items() if d <= case.as_of}
               for k, entries in archive.items()}
    members = sorted(m.key for m in case.members)
    if set(members) != {(r.retailer_id, r.sku_id) for r in rows} or any(
            entries and k not in members for k, entries in archive.items()):
        raise ValueError("Use the same complete portfolio in history and simulation.")
    options = dict(plans=plans, plan_config=plan_config, settings=settings,
                   approved_reference=approved_reference)
    calendars = [c.model_copy(update=dict(assume_zero_remaining=False)) for c in case.calendars]
    case = case.model_copy(update=dict(calendars=calendars))
    initial = simulate_calendars(records, config, case, **options)
    trials, models, errors = _rolling(rows, archive, config, settings, approved_reference, members)
    estimates = {}
    for i, result in enumerate(initial.results):
        calendar = calendars[i]
        if not calendar.offers or result.direct_change is None or initial.baseline is None:
            continue
        offer = calendar.offers[0]
        active = [d for d in result.days if d.campaign_id]
        campaign = Campaign(offer.retailer_id, offer.sku_id, offer.day, len(active), active[0].depth)
        grid = {(d.key, d.day): d.baseline for d in result.days}
        cells = list(_cells(campaign, members, settings.post_days))
        bases = defaultdict(Decimal)
        for key, day, role in cells:
            bases[role] += grid[key, day]
        if not all(bases.values()):
            continue
        estimate = _predict(models.get(campaign.duration, {}), campaign, sum(d.baseline for d in active),
                            result.direct_change, bases, errors[campaign.duration])
        if estimate:
            estimates[result.name] = estimate
            adjustments = [Adjustment(retailer_id=k[0], sku_id=k[1], day=d,
                                      change=grid[k, d] * (estimate.changes[r] / bases[r]))
                           for k, d, r in cells]
            calendars[i] = calendar.model_copy(update=dict(adjustments=adjustments))
    updated = case.model_copy(update=dict(calendars=calendars))
    return trials, estimates, simulate_calendars(records, config, updated, **options)
