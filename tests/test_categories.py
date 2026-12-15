import csv
import io
import json
import unittest
from datetime import date
from decimal import Decimal, localcontext

import planner
from business_app import build_categories, build_workspace, html_bytes


def change_units(data, factor):
    """Express the same tissue sales in grams instead of kilograms."""
    sales = list(csv.DictReader(io.StringIO(data.sales)))
    for row in sales:
        for key in ("total_kg", "contents"):
            row[key] = str(Decimal(row[key]) * factor)
    case = json.loads(data.simulation)
    case["volume_unit"] = "g"
    for m in case["members"]:
        m["pack_content"] = str(Decimal(m["pack_content"]) * factor)
    return data.model_copy(update=dict(sales=planner._csv(sales), simulation=json.dumps(case),
                                       sales_mapping=data.sales_mapping.replace("volume_unit: kg", "volume_unit: g"),
                                       plan_mapping=data.plan_mapping.replace("volume_unit: kg", "volume_unit: g")))


class CategoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.diapers = planner.volume_demo("diapers")
        cls.tissues = planner.volume_demo("tissues")
        cls.bundle = build_categories([cls.diapers, cls.tissues], planner._prepare_run, illustrative=True)
        cls.groups = cls.bundle["categories"]

    def test_independent_fits_and_denominators(self):
        self.assertEqual(set(self.groups), {"diapers", "tissues"})
        for name, unit, pct in [("diapers", "piece", "3.89"), ("tissues", "kg", "2.45")]:
            view, = self.groups[name]["views"]
            self.assertEqual(view["unit"], unit)
            self.assertFalse(view["financial"])
            self.assertFalse(view["selection"])
            reference, _, _, empty = view["options"]
            self.assertEqual(empty["volume"], view["baseline"])
            self.assertEqual(empty["uplift_pct"], 0)
            self.assertEqual(round(reference["uplift_pct"], 2), Decimal(pct))
            self.assertEqual(reference["review"]["volume"], 0)
            with localcontext() as ctx:
                ctx.prec = 60
                for row in view["options"]:
                    self.assertEqual(row["uplift_pct"], (row["volume"] - view["baseline"]) * 100 / view["baseline"])
        payload = html_bytes(self.bundle)
        self.assertNotIn(self.tissues.sales.splitlines()[0].encode(), payload)
        self.assertNotIn(self.diapers.plans.splitlines()[0].encode(), payload)

    def test_weight_conversion_preserves_relative_uplift(self):
        kg, = self.groups["tissues"]["views"]
        grams, = build_workspace(change_units(self.tissues, 1000), planner._prepare_run)["views"]
        self.assertEqual(grams["unit"], "g")
        for before, after in zip(kg["options"], grams["options"], strict=True):
            self.assertEqual(round(before["volume"] * 1000, 8), round(after["volume"], 8))
            self.assertEqual(round(before["lift"] * 1000, 8), round(after["lift"], 8))
            self.assertEqual(round(before["uplift_pct"], 8), round(after["uplift_pct"], 8))

    def test_missing_history_does_not_borrow_from_other_category(self):
        missing = self.tissues.model_copy(update={"plans": None, "plan_mapping": None})
        groups = build_categories([missing, self.diapers], planner._prepare_run)["categories"]
        self.assertEqual(groups["diapers"], self.groups["diapers"])
        view, = groups["tissues"]["views"]
        self.assertIsNone(view["options"][0]["uplift_pct"])
        self.assertIsNone(view["options"][0]["volume"])
        self.assertIsNotNone(view["baseline"])

    def test_invalid_pair_or_duplicate_cannot_replace_a_fit(self):
        with self.assertRaisesRegex(ValueError, "one prepared folder"):
            build_categories([self.tissues, self.tissues], planner._prepare_run)
        mixed = self.diapers.model_copy(update={"simulation": self.tissues.simulation})
        with self.assertRaisesRegex(ValueError, "disagree on category"):
            build_categories([mixed], planner._prepare_run)

    def test_unavailable_and_zero_baselines_have_no_percentage(self):
        sales = list(csv.DictReader(io.StringIO(self.tissues.sales)))
        # A zero Monday is forecastable if the rest of the week has a positive scale.
        # An entirely zero week has no usable normalized weekday profile.
        sim = json.loads(self.tissues.simulation)
        sim.update(end=sim["start"], calendars=[sim["calendars"][-1]], reference="No promotion")
        for all_zero in (False, True):
            for r in sales:
                if all_zero or date.fromisoformat(r["date"]).weekday() == 0:
                    r.update(packs=0, total_kg=0, amount=0)
            case = self.tissues.model_copy(update={"sales": planner._csv(sales), "simulation": json.dumps(sim)})
            view, = build_workspace(case, planner._prepare_run)["views"]
            self.assertEqual(view["baseline"], None if all_zero else 0)
            self.assertIsNone(view["options"][0]["uplift_pct"])
