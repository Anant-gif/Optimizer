"""Exact budget allocation across independent, pre-scored sets of alternatives."""
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, Inexact, localcontext

from .config import SeriesSpec
from .economics import SelectionPolicy

ZERO = Decimal(0)


@dataclass(frozen=True)
class Scope:
    series: SeriesSpec
    as_of: date
    start: date
    end: date


@dataclass(frozen=True)
class Option:
    scope: Scope
    name: str
    members: frozenset[tuple[str, str]]
    spend: Decimal | None
    days: int
    volume_change: Decimal | None
    contribution_change: Decimal | None = None


@dataclass(frozen=True)
class Allocation:
    gain: Decimal
    spend: Decimal
    days: int
    choices: tuple[str, ...]


def _prune(states, limited):
    # Scan from cheapest to most expensive. A cheaper partial plan with at
    # least as much gain and no more constrained days can replace this plan.
    best = {}
    for key in sorted(states):
        plan = states[key]
        days = plan.days if limited else 0
        if any(d <= days and gain >= plan.gain for d, gain in best.items()):
            continue
        best[days] = plan.gain
        yield plan


def optimize_independent(options, policy: SelectionPolicy, *, assume_independent: bool):
    """Choose one optimum for one country, category, unit, currency and period.

    Include every affected retailer/SKU in the member set. Identical sets
    are exclusive alternatives. Each group also permits skipping for free.
    """
    if assume_independent is not True:
        raise ValueError("Confirm independence between groups before allocation.")
    options = list(options)
    names = {o.name for o in options}
    if (len(names) != len(options) or len(names) != len(policy.candidates)
            or names != set(policy.candidates)):
        raise ValueError("Provide exactly one option per policy candidate.")
    scope = options[0].scope
    if (scope.series.volume_unit == "pack" or not scope.as_of < scope.start <= scope.end
            or any(o.scope != scope for o in options)):
        raise ValueError("Use a single country, category, physical unit, currency and planning horizon.")
    groups, owner = defaultdict(list), {}
    volume = policy.objective == "maximize_volume"
    for option in sorted(options, key=lambda o: o.name):
        if not option.members or type(option.days) is not int or option.days < 0:
            raise ValueError("Declare affected members and nonnegative active member-days.")
        for member in option.members:
            if owner.setdefault(member, option.members) != option.members:
                raise ValueError("Overlapping groups require complete joint calendars.")
        score = option.volume_change if volume else option.contribution_change
        if (not isinstance(option.spend, Decimal) or not option.spend.is_finite() or option.spend < 0
                or not isinstance(score, Decimal) or not score.is_finite()):
            raise ValueError("Supply nonnegative spend and a finite objective change as decimals.")
        if score > 0:
            groups[option.members].append((option, score))
    if policy.budget is None:
        return None
    cap = policy.max_active_member_days
    frontier = [Allocation(ZERO, ZERO, 0, ())]
    with localcontext() as ctx:
        ctx.prec = max(ctx.prec, 80)
        ctx.traps[Inexact] = True
        for alternatives in groups.values():
            states = {}
            for plan in frontier:
                for item in [None, *alternatives]:
                    candidate = plan
                    if item:
                        option, score = item
                        days = plan.days + option.days
                        spend = plan.spend + option.spend
                        if spend > policy.budget or (cap is not None and days > cap):
                            continue
                        candidate = Allocation(plan.gain + score, spend, days, plan.choices + (option.name,))
                    key = candidate.spend, candidate.days if cap is not None else 0
                    current = states.get(key)
                    if current is None or (candidate.gain, -candidate.days) > (current.gain, -current.days):
                        states[key] = candidate
            frontier = list(_prune(states, cap is not None))
    return max(frontier, key=lambda p: (p.gain, p.spend.copy_negate(), -p.days))
