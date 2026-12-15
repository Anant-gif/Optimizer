"""Write a self-contained synthetic handoff. Run with python -m scripts.producer_example FOLDER."""
import csv
import io
import json
import sys
from pathlib import Path

import yaml

import planner
from promo_optimizer import EconomicsCase, SimulationCase
from promo_optimizer.allocation import weekend_review

HEADERS = dict(day="date", retailer_id="retailer", sku_id="sku", sold_quantity="sellout_quantity",
               sales_amount="sellout_amount", volume="sellout_volume")


def _history(folder, name, mapping_name, mapping, source, cutoff):
    config = yaml.safe_load(mapping)
    old = config["columns"]
    headers = {field: HEADERS.get(field, field) for field in old}
    config["columns"] = headers
    (folder / mapping_name).write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    with (folder / name).open("x", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(headers.values())
        for row in csv.DictReader(io.StringIO(source)):
            if row[old["day"]] <= cutoff:
                writer.writerow(row[key] for key in old.values())


def write_example(folder):
    data = planner.demo()
    case, terms = weekend_review(SimulationCase.model_validate_json(data.simulation),
                               EconomicsCase.model_validate_json(data.economics))
    # Use just three complete alternatives from the weekend demo.
    reference = "Demo - two 15% offers"
    names = {(): "Demo - no promotion",
             (("R1", "D1", 425), ("R2", "D1", 425)): reference,
             (("R1", "D1", 450), ("R1", "D2", 630), ("R2", "D1", 450)): "Demo - three 10% offers"}
    selected = {}
    for calendar in case.calendars:
        key = tuple(sorted((o.retailer_id, o.sku_id, o.company_promo_price) for o in calendar.offers))
        if key in names:
            selected[calendar.name] = names[key]
    if len(selected) != len(names):
        raise ValueError("The weekend menu must include all example calendars.")
    sim = case.model_dump(mode="json", exclude_none=True)
    sim["reference"] = selected[case.reference]
    sim["calendars"] = [dict(c, name=selected[c["name"]]) for c in sim["calendars"] if c["name"] in selected]
    finance = terms.model_dump(mode="json", exclude_none=True)
    finance["offers"] = [dict(o, calendar=selected[o["calendar"]]) for o in finance["offers"]
                         if o["calendar"] in selected]
    finance["policy"].update(candidates=list(selected.values()), budget=9000)
    folder.mkdir(parents=True, exist_ok=False)
    _history(folder, "sales.csv", "sellout.yaml", data.sales_mapping, data.sales, sim["as_of"])
    _history(folder, "plans.csv", "plan.yaml", data.plan_mapping, data.plans, sim["as_of"])
    manifest = dict(version=planner.VERSION, approve_list=True, unchecked_coverage=False)
    for name, payload in [("simulation", sim), ("economics", finance), ("manifest", manifest)]:
        (folder / f"{name}.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    guide = Path(__file__).resolve().parents[1] / "docs" / "PRODUCER_HANDOFF.md"
    (folder / "README.md").write_bytes(guide.read_bytes())


if __name__ == "__main__":
    write_example(Path(sys.argv[1]))
