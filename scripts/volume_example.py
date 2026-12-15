"""Two independent synthetic category histories for the business planner."""
from datetime import date
from decimal import Decimal

import yaml

from scripts.quarterly_example import example


def volume_case(category):
    """Use the same planning horizon but distinct products, units and demand responses."""
    if category == "diapers":
        products = {"D1": ("D1", 500, 40), "D2": ("D2", 700, 60)}
        unit = "piece"
    elif category == "tissues":
        products = {"D1": ("T1", 120, Decimal("0.25")), "D2": ("T2", 200, Decimal("0.50"))}
        unit = "kg"
    else:
        raise ValueError("Choose diapers or tissues.")
    sales, plans = example()
    if category == "tissues":
        # Reuse the fixture's dates and bookings. Give tissues their own price and sales pattern.
        for row in sales + plans:
            sku, listing, weight = products[row["item"]]
            depth = 100 - row["offer"] * 100 // row["ticket"] if row["offer"] else 0
            offer = listing * (100 - depth) // 100 if depth else ""
            row.update(family=category, item=sku, ticket=listing, offer=offer)
            if "packs" in row:
                weekday = date.fromisoformat(row["date"]).weekday()
                ordinary = [25, 23, 20, 24, 28, 32, 29][weekday] + (4 if sku == "T2" else 0)
                packs = ordinary + (3 if row["chain"] == "R2" else 0) + depth // 2
                row.pop("pieces")
                row.update(packs=packs, total_kg=packs * weight, contents=weight, label="Birch",
                           segment="facial", usual=listing - 4, amount=packs * ((offer or listing) - 4))
    scope = dict(country="DEMO", category=category, currency="INR")
    members = [dict(retailer_id=r, sku_id=sku, pack_content=str(size))
               for r in ("R1", "R2") for sku, _, size in products.values()]
    calendars = []
    for depth in (15, 10, 20):
        offers = []
        for (sku, listing, _) in products.values():
            offers.append(dict(**scope, retailer_id="R1", sku_id=sku, campaign_id="Weekend",
                               day="2026-04-17", end="2026-04-19", decision_date="2026-03-31",
                               company_price_promo=True, bonus_pack_flag=False, list_price=listing,
                               company_promo_price=listing * (100 - depth) // 100))
        calendars.append(dict(name=f"Both products at {depth}%", offers=offers, assume_zero_remaining=True))
    calendars.append(dict(name="No promotion", offers=[]))
    case = dict(**scope, volume_unit=unit, price_unit="pack", members=members,
                as_of="2026-03-31", start="2026-04-13", end="2026-04-27",
                calendars=calendars, reference=calendars[0]["name"])
    return ([r for r in sales if r["date"] <= case["as_of"]],
            [r for r in plans if r["date"] <= case["as_of"]], case)


def category_mapping(mapping, case):
    cfg = yaml.safe_load(mapping)
    cfg.update(category=case["category"], volume_unit=case["volume_unit"])
    return yaml.safe_dump(cfg, sort_keys=False)
