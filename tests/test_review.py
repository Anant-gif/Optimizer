import csv
import io
import json
import unittest
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

import planner
from business_app import build_workspace, prepared
from promo_optimizer.review import offer_actions
from scripts.producer_example import write_example


class PlanReviewTests(unittest.TestCase):
    def test_window_identity_and_terms(self):
        base = dict(retailer="01", sku="002", campaign="A", start="2026-04-17", end="2026-04-19",
                    price=450, listing=500, bonus=False, funding=1, fee=200, spend=3000)
        ref = dict(offers=[base])

        def actions(**changes):
            return [r["action"] for r in offer_actions(ref, dict(offers=[base | changes]))]

        self.assertEqual(actions(spend=4000), ["Keep"])
        for field, value in dict(start="2026-04-16", end="2026-04-20", listing=501, price=425,
                                 bonus=True, funding=None, fee=0).items():
            with self.subTest(field=field):
                self.assertEqual(actions(**{field: value}), ["Change"])
        for field in ["sku", "retailer", "campaign"]:
            self.assertEqual(actions(**{field: "Z"}), ["Remove", "Add"])
        with self.assertRaisesRegex(ValueError, "unique"):
            offer_actions(ref, dict(offers=[base, base]))

    def test_synthetic_handoff_through_normal_input_path(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp) / "pilot"
            write_example(folder)
            data = prepared(folder, planner.Inputs)
            with self.assertRaises(FileExistsError):
                write_example(folder)
        sales = list(csv.DictReader(io.StringIO(data.sales)))
        plans = list(csv.DictReader(io.StringIO(data.plans)))
        self.assertEqual((len(sales), len(plans)), (604, 12))
        self.assertTrue(all(r["date"] <= "2026-03-31" for r in sales + plans))
        self.assertTrue(all(r["decision_date"] < r["date"] for r in plans))
        self.assertIn("sellout_quantity", sales[0])
        self.assertNotIn("sellout_quantity", plans[0])
        view, = build_workspace(data, planner._prepare_run)["views"]
        run = planner.calculate(data)
        self.assertEqual(len(view["options"]), 3)
        self.assertEqual(view["budget"], 9000)
        winner, ref, empty = view["options"]
        self.assertEqual(run["economics"]["best_calendars"], [winner["name"]])
        self.assertEqual(view["reference"], ref["name"])
        self.assertLessEqual(ref["minimum_budget"], 8000)
        self.assertGreater(winner["minimum_budget"], 8000)
        for section, metric in [("simulation", "volume"), ("economics", "contribution")]:
            actual = {r["name"]: r["review"][metric] for r in view["options"]}
            self.assertEqual(actual, {r["name"]: Decimal(r["vs_reference"]) for r in run[section]["results"]})
        diff = winner["review"]
        self.assertEqual([round(diff[k], 2) for k in ("volume", "spend", "contribution")],
                         [Decimal("375.38"), Decimal("614.44"), Decimal("327.98")])
        self.assertEqual(diff["days"], 3)
        self.assertEqual([a["action"] for a in diff["actions"]], ["Change", "Add", "Change"])
        self.assertEqual([a["action"] for a in ref["review"]["actions"]], ["Keep", "Keep"])
        self.assertEqual([a["action"] for a in empty["review"]["actions"]], ["Remove", "Remove"])
        self.assertEqual(empty["review"]["spend"], ref["spend"].copy_negate())

    def test_missing_reference_terms_do_not_erase_volume(self):
        data = planner.demo()
        terms = json.loads(data.economics)
        ref = json.loads(data.simulation)["reference"]
        next(o for o in terms["offers"] if o["calendar"] == ref)["fixed_fee"] = None
        for rates in (None, json.dumps(terms)):
            case = data.model_copy(update={"economics": rates})
            view, = build_workspace(case, planner._prepare_run)["views"]
            rows = {r["name"]: r["review"] for r in view["options"]}
            self.assertLess(rows["No offers"]["volume"], 0)
            self.assertIsNone(rows["Unknown spillovers"]["volume"])
            self.assertTrue(all(r["spend"] is None and r["contribution"] is None for r in rows.values()))
