"""Generate bounded joint calendars for mutually exclusive retailer/SKU offers."""
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal
from itertools import product
from math import prod

from .business import demo_choices
from .economics import EconomicsCase
from .simulation import Adjustment, Calendar, SimulationCase


def combine_offers(case: SimulationCase, terms: EconomicsCase, *, assume_independent: bool):
    """Expand an explicitly approved menu under one policy, one choice per member.

    Each nonempty candidate must be an independent single offer. No external effects
    are inferred. For interacting offers supply complete joint calendars directly.
    """
    if assume_independent is not True or not terms.policy:
        raise ValueError("Combining offers requires independent effects and a selection policy.")
    menu = {c.name: c for c in case.calendars}
    candidates = terms.policy.candidates
    if (len(menu) != len(case.calendars) or len(set(candidates)) != len(candidates)
            or set(candidates) - menu.keys()):
        raise ValueError("Use unique calendar names and known policy candidates.")
    groups = defaultdict(list)
    empty = []
    indexed = defaultdict(list)
    for rate in terms.offers:
        indexed[rate.calendar].append(rate)
    for name in candidates:
        calendar = menu[name]
        if calendar.adjustments or len(calendar.offers) > 1:
            raise ValueError("Use only single offers without adjustments, plus a no-offer option.")
        if not calendar.offers:
            if indexed[name]:
                raise ValueError("The no-offer option cannot include promotional funding.")
            empty.append(name)
            continue
        if not calendar.assume_zero_remaining:
            raise ValueError("Do not replace unknown secondary effects with zero.")
        offer = calendar.offers[0]
        key = (offer.retailer_id, offer.sku_id)
        rates = indexed[name]
        if len(rates) != 1 or rates[0].key != key or rates[0].campaign_id != offer.campaign_id:
            raise ValueError("Provide exactly one matching funding record per candidate offer.")
        groups[key].append((name, offer, rates[0]))
    if len(empty) != 1:
        raise ValueError("Include one no-offer candidate to permit skipping promotions.")
    days = (case.end - case.start).days + 1
    count = prod(1 + len(group) for group in groups.values())
    if days < 1 or count * days * len(case.members) > 100_000:
        raise ValueError("Reduce the menu to at most 100,000 daily member forecasts.")
    calendars, costs = [], []
    for selection in product(*[[None, *group] for group in groups.values()]):
        active = [item for item in selection if item]
        name = " + ".join(item[0] for item in active) or empty[0]
        calendars.append(Calendar(name=name, offers=[item[1] for item in active],
                                  assume_zero_remaining=bool(active)))
        costs.extend(item[2].model_copy(update={"calendar": name}) for item in active)
    names = [c.name for c in calendars]
    if len(set(names)) != len(names):
        raise ValueError("Use unambiguous offer names.")
    policy = terms.policy.model_copy(update={"candidates": names})
    return (case.model_copy(update={"calendars": calendars, "reference": empty[0]}),
            terms.model_copy(update={"offers": costs, "policy": policy}))


def weekend_demo(case, terms, *, losses=False):
    """Synthetic weekend menu. All rates are the same as in the individual demo."""
    menu, rates = demo_choices(case, terms)
    start = case.start + timedelta(days=4)
    candidates = [c.name for c in menu.calendars if not c.offers or
                  (c.offers[0].day == start and (c.offers[0].end - start).days == 2)]
    policy = rates.policy.model_copy(update={"candidates": candidates, "budget": Decimal("8000"),
                                             "max_active_member_days": 12})
    joint, finance = combine_offers(menu, rates.model_copy(update={"policy": policy}),
                                     assume_independent=True)
    if losses:
        calendars = []
        for calendar in joint.calendars:
            adjustments = [Adjustment(retailer_id=o.retailer_id, sku_id=o.sku_id,
                                      day=o.end + timedelta(days=i), change=-30)
                           for o in calendar.offers for i in (1, 2)]
            calendars.append(calendar.model_copy(update={"adjustments": adjustments}))
        joint = joint.model_copy(update={"calendars": calendars})
    return joint, finance


def weekend_review(case, terms, *, losses=False):
    """Use both 15% D1 offers as the reference for the synthetic executive review."""
    joint, prices = weekend_demo(case, terms, losses=losses)
    reference = next(c.name for c in joint.calendars if len(c.offers) == 2 and all(
        o.sku_id == "D1" and o.company_promo_price * 100 == o.list_price * 85 for o in c.offers))
    return joint.model_copy(update={"reference": reference}), prices
