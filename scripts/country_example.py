"""Isolate a policy change using identical synthetic sales in two example countries."""
import json


def country_cases(volume_demo):
    for country, objective, caps in [
        ("Demo A", "maximize_volume", (9000, None)),
        ("Demo B", "maximize_contribution", (9000, 2500)),
    ]:
        for category, budget in zip(("diapers", "tissues"), caps, strict=True):
            source = volume_demo(category)
            fields = {key: getattr(source, key).replace("DEMO", country) for key in
                      ("simulation", "sales", "plans")}
            for key in ("sales_mapping", "plan_mapping"):
                fields[key] = getattr(source, key).model_copy(update={"country": country})
            case = json.loads(fields["simulation"])
            diapers = category == "diapers"
            terms = {key: case[key] for key in ("country", "category", "volume_unit", "currency", "as_of",
                                               "start", "end")}
            terms["policy"] = dict(objective=objective, candidates=[c["name"] for c in case["calendars"]],
                                   budget=budget)
            terms["units"] = [dict(retailer_id=m["retailer_id"], sku_id=m["sku_id"],
                                   receipt_before_funding=9 if diapers else 310,
                                   variable_cost=5 if diapers else 190) for m in case["members"]]
            terms["offers"] = []
            for calendar in case["calendars"]:
                for offer in calendar["offers"]:
                    depth = 100 - 100 * offer["company_promo_price"] // offer["list_price"]
                    rates = {10: "0.25", 15: "0.55", 20: "0.85"} if diapers else {10: 9, 15: 20, 20: 30}
                    terms["offers"].append(dict(calendar=calendar["name"], retailer_id=offer["retailer_id"],
                                                sku_id=offer["sku_id"], campaign_id=offer["campaign_id"],
                                                funding_per_unit=rates[depth], fixed_fee=100))
            yield source.model_copy(update=fields | dict(economics=json.dumps(terms)))
