"""Reproducible synthetic price cuts with cross-product and post-offer effects."""
import argparse
import csv
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from random import Random
from statistics import mean

from promo_optimizer import SimulationCase, load_config
from promo_optimizer.config import SeriesSpec
from promo_optimizer.economics import SelectionPolicy
from promo_optimizer.effects import forecast_effects
from promo_optimizer.independent import Option, Scope, optimize_independent
from .volume_example import volume_case

DAY = timedelta(days=1)
CONFIG = Path(__file__).resolve().parents[1] / "configs"


def example(category):
    _, _, case = volume_case(category)
    calendars = case["calendars"]
    prices = {o["sku_id"]: o["list_price"] for o in calendars[0]["offers"]}
    for calendar in calendars[:-1]:
        calendar["offers"] = calendar["offers"][:1]
        calendar["name"] = calendar["name"].split()[-1]
        calendar["assume_zero_remaining"] = False
    case["reference"] = calendars[-1]["name"]
    case = SimulationCase.model_validate(case)
    rng = Random(415 if category == "diapers" else 212)
    start = date(2023, 11, 1)
    schedule = {}
    for q in range(9):
        quarter = date(2024 + q // 4, 1 + 3 * (q % 4), 1)
        friday = quarter + (7 + (4 - quarter.weekday()) % 7) * DAY
        for j in range(5):
            member = case.members[(q + j) % len(case.members)]
            depth = (10, 15, 20)[(q + j) % 3]
            for offset in range(10):
                schedule[friday + (14 * j + offset) * DAY] = (
                    member.key, offset, depth, f"Q{q+1}-{j+1}", quarter - 14 * DAY)
    sales, plans = [], []
    for i, member in enumerate(case.members):
        sku, chain = member.sku_id, member.retailer_id
        listing = prices[sku]
        for n in range((case.as_of - start).days + 1):
            day = start + n * DAY
            source, offset, pct, campaign, booked = schedule.get(day, (None, 0, 0, "", None))
            active = member.key == source and offset < 3
            price = listing * (100 - pct) // 100 if active else ""
            row = dict(market="DEMO", ccy="INR", family=category, date=day.isoformat(),
                       item=sku, chain=chain, price_cut=int(active), bonus=0, ticket=listing,
                       offer=price, event=campaign if active else "")
            if active:
                plans.append(dict(row, planned_on=booked.isoformat()))
            # These planted responses are never passed to the estimator.
            response = 0
            if active:
                response = 2.4 if category == "diapers" else 1.9
            elif source and offset < 3:
                response = -0.62 if chain == source[0] else -0.32 if sku == source[1] else 0
            elif source == member.key:
                response = -0.75 * (10 - offset) / 7
            base = (72, 71, 74, 73, 86, 94, 80)[day.weekday()] + i * 2
            packs = round(base * (1 + pct * response / 100)) + rng.randint(-4, 4)
            row["pieces" if category == "diapers" else "total_kg"] = packs * member.pack_content
            sales.append(dict(row, label="Pine", segment="standard", packs=packs, stores=8,
                              contents=member.pack_content, amount=packs * ((price or listing) - 3),
                              usual=listing - 3))
    config = load_config(CONFIG / f"{category}.yaml")
    plan = load_config(CONFIG / "plan.yaml").model_copy(
        update=dict(category=category, volume_unit=case.volume_unit))
    return sales, config, case, dict(plans=plans, plan_config=plan, approved_reference="list_price")


def allocate(scope, estimates, budget):
    # Replicate the response shape in disjoint synthetic markets with different
    # demand scales. All fees are made up and independent of actual sales.
    options = []
    for i in range(100):
        members = frozenset((f"R{i}-{r}", f"S{i}-{s}") for r in range(2) for s in range(2))
        for name, estimate in estimates.items():
            fee = Decimal({"10%": 500, "15%": 850, "20%": 1300}[name])
            gain = estimate.net * Decimal(80 + i % 41) / 100
            options.append(Option(scope, f"Market {i+1} at {name}", members, fee, 3, gain))
    policy = SelectionPolicy(objective="maximize_volume", candidates=[o.name for o in options],
                             budget=budget)
    plan = optimize_independent(options, policy, assume_independent=True)
    chosen = set(plan.choices)
    return plan, [(o.name, o.spend, o.volume_change) for o in options if o.name in chosen]


def run(out):
    out.mkdir(parents=True, exist_ok=False)
    summaries, forecasts, actions, holdouts = [], [], [], []
    for category, budget in (("diapers", 60000), ("tissues", 45000)):
        sales, config, case, options = example(category)
        trials, estimates, report = forecast_effects(sales, config, case, **options)
        if len(estimates) != 3:
            raise ValueError("The synthetic fixture must support all three offers.")
        scope = dict(category=category, unit=case.volume_unit)
        for result in report.results:
            if result.name in estimates:
                e = estimates[result.name]
                post = sum(v for k, v in e.changes.items() if k.startswith("post_"))
                forecasts.append(dict(**scope, depth=result.name, direct=e.direct, **e.changes,
                                      promoted_post_total=post, net=result.vs_no_offers,
                                      lower=e.lower, upper=e.upper, risk=e.risk))
        scored = [t for t in trials if t.estimate]
        covered = [t for t in scored if t.estimate.lower is not None]
        for t in scored:
            e = t.estimate
            holdouts.append(dict(**scope, start=t.campaign.start, retailer=t.campaign.retailer,
                                 sku=t.campaign.sku, depth=t.campaign.depth, training=e.training_events,
                                 calibration=e.calibration_events, direct=e.direct, net=e.net,
                                 lower=e.lower, upper=e.upper, observed_excess=t.observed_excess))
        series = SeriesSpec.model_validate(config.model_dump(include=set(SeriesSpec.model_fields)))
        plan, selected = allocate(Scope(series, case.as_of, case.start, case.end), estimates, budget)
        actions.extend(dict(**scope, offer=name, currency=case.currency, fee=fee, net=gain)
                       for name, fee, gain in selected)
        summaries.append(dict(**scope, clean=len(trials), scored=len(scored),
                              direct_only_mae=mean(abs(t.estimate.direct-t.observed_excess) for t in scored),
                              net_mae=mean(abs(t.estimate.net-t.observed_excess) for t in scored),
                              with_range=len(covered), inside=sum(t.estimate.lower <= t.observed_excess
                                                                 <= t.estimate.upper for t in covered),
                              budget_INR=budget, spend_INR=plan.spend, markets_selected=len(plan.choices),
                              portfolio_net=plan.gain))
    for name, rows in (("summary", summaries), ("offers", forecasts), ("holdouts", holdouts),
                       ("selected", actions)):
        with (out / f"{name}.csv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=rows[0])
            writer.writeheader()
            for row in rows:
                writer.writerow({k: f"{v:.4f}" if isinstance(v, Decimal) else v for k, v in row.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    run(parser.parse_args().out)
