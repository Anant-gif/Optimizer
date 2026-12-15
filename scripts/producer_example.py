"""Write a self-contained synthetic handoff. Run with python -m scripts.producer_example FOLDER."""
import csv
import io
import json
import sys
from pathlib import Path

import planner
from promo_optimizer import EconomicsCase, SimulationCase
from promo_optimizer.allocation import weekend_review
from promo_optimizer.config import HEADERS, SeriesSpec
from promo_optimizer.inputs import BOOKING, KEYS


def write_history(folder, data, cutoff):
    """Make a combined synthetic source from the demo's independently generated decisions."""
    scope = data.sales_mapping.model_dump(include=set(SeriesSpec.model_fields))
    (folder / "series.json").write_text(json.dumps(scope, indent=2) + "\n", encoding="utf-8")

    def key(row, mapping):
        return tuple(row[mapping[k]] for k in KEYS)

    booked = {}
    mapping = data.plan_mapping.columns
    for row in csv.DictReader(io.StringIO(data.plans)):
        if row[mapping["day"]] <= cutoff:
            booked[key(row, mapping)] = {name: row[mapping[field]] for field, name in BOOKING.items()}
    sales = data.sales_mapping.columns
    headers = {HEADERS.get(k, k): name for k, name in sales.items()}
    with (folder / "sales.csv").open("x", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=[*headers, *BOOKING.values()])
        writer.writeheader()
        for row in csv.DictReader(io.StringIO(data.sales)):
            if row[sales["day"]] <= cutoff:
                observed = {k: row[name] for k, name in headers.items()}
                writer.writerow(observed | booked.pop(key(row, sales), {}))
        for values, decision in booked.items():
            writer.writerow(dict(zip(KEYS.values(), values, strict=True)) | decision)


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
    write_history(folder, data, sim["as_of"])
    manifest = dict(version=planner.VERSION, approve_list=True, unchecked_coverage=False)
    for name, payload in [("simulation", sim), ("economics", finance), ("manifest", manifest)]:
        (folder / f"{name}.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    guide = Path(__file__).resolve().parents[1] / "docs" / "PRODUCER_HANDOFF.md"
    (folder / "README.md").write_bytes(guide.read_bytes())


if __name__ == "__main__":
    write_example(Path(sys.argv[1]))
