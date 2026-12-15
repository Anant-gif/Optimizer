"""Project complete optimizer results into a commercial offer comparison."""
from datetime import timedelta
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR, localcontext
from itertools import product

from .economics import EconomicsCase
from .review import offer_actions
from .simulation import SimulationCase

CENT = Decimal("0.01")


def demo_choices(case, terms, losses=False):
    """Illustrative alternatives only. Never infer funding on an imported case."""
    calendars = [dict(name="No promotion", offers=[])]
    offers = []
    reference = None
    rates = [(10, "0.60"), (15, "0.90"), (20, "1.40")]
    for member, offset, duration, (discount, rate) in product(case.members, range(5), (2, 3, 4), rates):
        retailer, sku = member.key
        start = case.start + timedelta(days=offset)
        end = start + timedelta(days=duration - 1)
        listing = {"D1": 500, "D2": 700}[sku]
        name = f"{retailer} · {sku} · {discount}% · {start} · {duration} days"
        if (retailer, sku, offset, duration, discount) == ("R1", "D1", 4, 3, 15):
            reference = name
        key = dict(retailer_id=retailer, sku_id=sku, campaign_id="Offer")
        window = dict(**key, country=case.country, currency=case.currency, category=case.category,
                      day=start, end=end, decision_date=case.as_of, company_price_promo=True,
                      bonus_pack_flag=False, list_price=listing, company_promo_price=listing*(100-discount)//100)
        changes = []
        if losses:
            other = "D2" if sku == "D1" else "D1"
            for i in range(duration + 2):
                changes.append(dict(retailer_id=retailer, sku_id=other if i < duration else sku,
                                    day=start + timedelta(days=i), change=-40 if i < duration else -30))
        calendars.append(dict(name=name, offers=[window], adjustments=changes, assume_zero_remaining=True))
        offers.append(dict(**key, calendar=name, funding_per_unit=rate, fixed_fee=200))
    policy = dict(objective="maximize_contribution", candidates=[c["name"] for c in calendars],
                  budget=3000, max_active_member_days=3)
    return (SimulationCase.model_validate(case.model_dump() | dict(calendars=calendars, reference=reference)),
            EconomicsCase.model_validate(terms.model_dump() | dict(offers=offers, policy=policy)))


def _limits(result, value):
    descriptions = {
        "unknown_spillover": "The impact on other sales is unknown.",
        "insufficient_training_events": "Earlier campaigns do not support a discount response yet.",
        "invalid_response": "The model could not produce a valid volume for this offer.",
        "unsupported_depth": "The discount is outside the range of earlier offers.",
        "unsupported_mechanic": "There is no estimate for this type of offer.",
    }
    reasons = [text for key, text in descriptions.items() if key in result.issues]
    if result.forecast is None and not reasons:
        reasons.append("A complete sales forecast is unavailable for these dates.")
    if value and value.totals is None and not reasons:
        reasons.append("Contribution unavailable. Check receipts and costs." if value.forecast_spend is not None
                       else "Commercial terms are incomplete.")
    if "unseen_start_or_duration" in result.warnings:
        reasons.append("This start day or duration was absent from past offers. Treat the forecast with caution.")
    return reasons


def _option(calendar, result, value, ordinary, terms):
    depths = {(d.key, d.campaign_id): d.depth for d in result.days if d.campaign_id}
    windows = []
    for o in calendar.offers:
        key = ((o.retailer_id, o.sku_id), o.campaign_id)
        term = terms.get((calendar.name, *key))
        depth = depths.get(key)
        windows.append(dict(retailer=o.retailer_id, sku=o.sku_id, campaign=o.campaign_id,
                            bonus=o.bonus_pack_flag, start=o.day, end=o.end,
                            duration=(o.end-o.day).days+1, listing=o.list_price, price=o.company_promo_price,
                            discount=depth*100 if depth is not None else None,
                            funding=term.funding_per_unit if term else None, fee=term.fixed_fee if term else None))
    if value and value.forecast_spend is not None:
        spends = {(c.key, c.campaign_id): c.funding + c.fixed_fee for c in value.campaigns}
        for window, offer in zip(windows, calendar.offers):
            window["spend"] = spends[((offer.retailer_id, offer.sku_id), offer.campaign_id)]
    totals = value.totals if value else None
    spend = value.forecast_spend if value else None
    minimum = spend.quantize(CENT, rounding=ROUND_CEILING) if spend is not None else None
    bridge = ceiling = None
    if totals and ordinary:
        bridge = dict(receipts=totals.receipts_before_funding - ordinary.receipts_before_funding,
                      costs=ordinary.variable_cost - totals.variable_cost,
                      funding=-totals.funding, fees=-totals.fixed_fees)
        # A single funding rate is meaningful only for one campaign with positive funded volume.
        if len(windows) == len(value.campaigns) == 1 and value.campaigns[0].funded_volume:
            available = value.vs_no_offers + totals.funding
            ceiling = (available / value.campaigns[0].funded_volume).quantize(CENT, rounding=ROUND_FLOOR)
    return dict(name=calendar.name, offers=windows, days=result.active_days,
                direct=result.direct_change, other=result.adjustment, volume=result.forecast,
                lift=result.vs_no_offers, contribution=value.vs_no_offers if value else None,
                spend=spend, minimum_budget=minimum, bridge=bridge,
                funding_ceiling=ceiling, limits=_limits(result, value),
                assumed_zero="zero_spillover_assumption" in result.warnings,
                adjustments="supplied_adjustments" in result.warnings)


def business_options(sim, finance=None):
    """Keep exact objective ranks and minimum spend for filtering prepared choices."""
    case = sim.case
    policy = finance.case.policy if finance else None
    values = {v.name: v for v in finance.results} if finance else {}
    terms = {(o.calendar, o.key, o.campaign_id): o for o in finance.case.offers} if finance else {}
    results = {r.name: r for r in sim.results}
    scope = ("country", "category", "currency", "volume_unit", "as_of", "start", "end")
    if finance and (any(getattr(finance.case, k) != getattr(case, k) for k in scope)
                    or values.keys() != results.keys() or finance.reference != case.reference
                    or finance.response_method != sim.response_method):
        raise ValueError("Use economics from this simulation.")
    candidates = set(policy.candidates) if policy else set()
    options = []
    with localcontext() as ctx:
        ctx.prec = 60
        for calendar in case.calendars:
            row = _option(calendar, results[calendar.name], values.get(calendar.name),
                          finance.no_offers if finance else None, terms)
            row["uplift_pct"] = (100 * row["lift"] / sim.baseline
                                 if row["lift"] is not None and sim.baseline else None)
            row["candidate"] = calendar.name in candidates
            options.append(row)
    reference = next(row for row in options if row["name"] == case.reference)
    # Use the full-portfolio comparisons calculated by the simulator and Finance.
    with localcontext() as ctx:
        ctx.prec = max(ctx.prec, 60)
        for row in options:
            name = row["name"]
            spend = None
            if row["spend"] is not None and reference["spend"] is not None:
                spend = row["spend"] - reference["spend"]
            row["review"] = dict(volume=results[name].vs_reference, spend=spend,
                                 contribution=values[name].vs_reference if finance else None,
                                 days=row["days"] - reference["days"],
                                 actions=offer_actions(reference, row))
    objective = policy.objective if policy else None
    metric = "volume" if objective == "maximize_volume" else "contribution"
    if policy:
        # Show the least costly representative first without breaking objective ties.
        options.sort(key=lambda r: (r["spend"] is None, r["spend"] or 0, r["name"]))
        options.sort(key=lambda r: (r[metric] is not None, r[metric] or 0), reverse=True)
    ranks = {}
    for row in options:
        value = row[metric] if row["spend"] is not None else None
        row["rank"] = ranks.setdefault(value, len(ranks)+1) if policy and value is not None else None
    return dict(start=case.start, end=case.end, as_of=case.as_of, category=case.category,
                reference=case.reference, country=case.country, baseline=sim.baseline,
                method=sim.response_method, training_events=sim.response.training_events,
                currency=case.currency, unit=case.volume_unit, price_unit=case.price_unit,
                members=[dict(retailer=m.retailer_id, sku=m.sku_id, pack=m.pack_content) for m in case.members],
                financial=finance is not None, selection=bool(policy), objective=objective,
                budget=policy.budget if policy else None,
                day_limit=policy.max_active_member_days if policy else None,
                unchecked=sim.settings.min_reporting_stores is None, options=options)


def discount_curves(boosted, linear):
    """Only compare supplied alternatives differing in price for the same windows."""
    if (boosted.case != linear.case or boosted.baseline != linear.baseline
            or boosted.response_method != "catboost" or linear.response_method != "linear"):
        raise ValueError("Use the same case and baseline for both response models.")
    groups = {}
    for cal, tree, line in zip(boosted.case.calendars, boosted.results, linear.results, strict=True):
        if cal.name != tree.name or tree.name != line.name:
            raise ValueError("Mismatched calendar order.")
        if not cal.offers or tree.forecast is None or line.forecast is None or not boosted.baseline:
            continue
        depths = {d.depth for d in tree.days if d.campaign_id}
        if len(depths) != 1 or None in depths:
            continue
        windows = tuple(sorted((o.retailer_id, o.sku_id, o.day, o.end, o.list_price, o.mechanic)
                               for o in cal.offers))
        adjustments = tuple(sorted((a.key, a.day, a.change) for a in cal.adjustments))
        key = windows, adjustments, cal.assume_zero_remaining
        groups.setdefault(key, []).append(dict(name=cal.name, depth=depths.pop()*100,
                                                catboost=tree.vs_no_offers, linear=line.vs_no_offers))
    return [sorted(points, key=lambda p: p["depth"]) for points in groups.values()
            if len(points) >= 2 and len({p["depth"] for p in points}) == len(points)]
