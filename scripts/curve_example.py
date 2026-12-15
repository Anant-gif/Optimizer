"""Generate two synthetic histories with staggered, pre-booked campaigns."""
from datetime import date, timedelta
from decimal import Decimal
from random import Random

from .volume_example import volume_case

DEPTHS = (5, 10, 15, 20, 25)
DAY = timedelta(days=1)


def curve_case(category):
    _, _, case = volume_case(category)
    first, last = date(2023, 11, 1), date.fromisoformat(case["as_of"])
    tissues = category == "tissues"
    sales, plans = [], []
    prices = {o["sku_id"]: o["list_price"] for o in case["calendars"][0]["offers"]}
    rng = Random(122 if tissues else 43)
    for i, member in enumerate(case["members"]):
        sku, chain = member["sku_id"], member["retailer_id"]
        pack = Decimal(member["pack_content"])
        listing = prices[sku]
        schedule = {}
        for q in range(9):
            quarter = date(2024 + q // 4, 1 + 3 * (q % 4), 1)
            for j in range(2):
                earliest = quarter + (4 + i * 7 + j * 43) * DAY
                weekday = 4 if (q + i + j) % 3 else 0
                start = earliest + (weekday - earliest.weekday()) % 7 * DAY
                duration = 3 if weekday == 4 else 2
                depth = DEPTHS[(2 * q + i + j) % len(DEPTHS)]
                for k in range(duration):
                    schedule[start + k * DAY] = (f"Q{q+1}-{i+1}-{j+1}", depth, quarter - 14 * DAY)
        for n in range((last - first).days + 1):
            day = first + n * DAY
            campaign, depth, booked = schedule.get(day, ("", 0, None))
            price = listing * (100 - depth) // 100 if depth else ""
            row = dict(market="DEMO", ccy="INR", family=category, date=day.isoformat(), chain=chain,
                       item=sku, price_cut=int(bool(depth)), bonus=0, ticket=listing, offer=price, event=campaign)
            if booked:
                plans.append(dict(row, planned_on=booked.isoformat()))
            base = [32, 31, 30, 33, 38, 42, 36][day.weekday()] + i * 4
            # Synthetic saturation, different store response and random daily noise.
            response = (min(depth, 15) * 0.023 + max(0, depth - 15) * 0.004 if tissues
                        else min(depth, 20) * 0.028 + max(0, depth - 20) * 0.009)
            packs = round(base * (1 + response * (1.2 if chain == "R2" else 1))) + rng.randint(-2, 2)
            if not depth and any(day - k * DAY in schedule for k in (1, 2)):
                packs -= 2
            row["total_kg" if tissues else "pieces"] = packs * pack
            sales.append(dict(row, packs=packs, amount=packs * ((price or listing) - 3),
                              contents=pack, label="Birch" if tissues else "Pine", segment="standard",
                              usual=listing - 3, stores=8))
    template = case["calendars"][0]
    no_offer = case["calendars"][-1]
    case["calendars"] = [dict(template, name=f"Both products at {d}%",
                              offers=[dict(o, company_promo_price=o["list_price"] * (100-d) // 100)
                                      for o in template["offers"]]) for d in (15, 5, 10, 20, 25)] + [no_offer]
    return sales, plans, case
