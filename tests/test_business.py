import json
import unittest
from decimal import Decimal, localcontext
from pathlib import Path
from tempfile import TemporaryDirectory

import yaml

import planner
from business_app import build_workspace, html_bytes
from promo_optimizer.inputs import prepared


class BusinessPlannerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = planner.demo()
        cls.workspace = build_workspace(cls.data, synthetic=True)
        cls.normal, cls.losses = cls.workspace["views"]

    def default_options(self, view):
        return [r for r in view["options"] if not r["offers"] or
                (r["name"].startswith("R1 · D1 ·") and r["name"].endswith("2026-04-17 · 3 days"))]

    def test_demo_choices_and_budget(self):
        for view in self.workspace["views"]:
            self.assertEqual(len(view["options"]), 181)
            self.assertEqual(sum(not r["offers"] for r in view["options"]), 1)
            self.assertTrue(all(r["candidate"] and r["rank"] for r in view["options"]))
        rows = self.default_options(self.normal)
        self.assertEqual(len(rows), 4)
        for amount, depth, result in [("2062.23", None, "0"), ("3000", 10, "519.70"),
                                      ("3283.82", 10, "519.70"), ("3283.83", 15, "589.08")]:
            winner = min((r for r in rows if r["minimum_budget"] <= Decimal(amount)),
                         key=lambda r: r["rank"])
            self.assertEqual(winner["offers"][0]["discount"] if winner["offers"] else None, depth)
            self.assertEqual(round(winner["contribution"], 2), Decimal(result))

    def test_minimum_budget_and_funding_ceiling(self):
        with localcontext() as ctx:
            ctx.prec = 60
            for view in self.workspace["views"]:
                for row in view["options"]:
                    self.assertLessEqual(row["spend"], row["minimum_budget"])
                    self.assertLess(row["minimum_budget"] - row["spend"], Decimal(".01"))
                    self.assertEqual(sum(row["bridge"].values()), row["contribution"])
                    self.assertEqual(row["bridge"]["fees"], -200 if row["offers"] else 0)
                    if row["offers"]:
                        rate = row["offers"][0]["funding"]
                        units = -row["bridge"]["funding"] / rate
                        remaining = row["contribution"] + (rate - row["funding_ceiling"]) * units
                        self.assertGreaterEqual(remaining, 0)
                        self.assertLess(remaining, units * Decimal(".01"))
                    else:
                        self.assertIsNone(row["funding_ceiling"])

    def test_losses_reverse_decision(self):
        best, second, *_ = self.default_options(self.losses)
        self.assertFalse(best["offers"])
        self.assertEqual(second["other"], -180)
        self.assertEqual(round(second["contribution"], 2), Decimal("-70.92"))
        self.assertEqual(second["funding_ceiling"], Decimal("0.87"))

    def test_prepared_case_preserves_policy_and_unknowns(self):
        with TemporaryDirectory() as path:
            root = Path(path)
            for name, content in {
                "manifest.json": json.dumps({"approve_list": True}),
                "sellout.yaml": yaml.safe_dump(self.data.sales_mapping.model_dump()),
                "plan.yaml": yaml.safe_dump(self.data.plan_mapping.model_dump()),
                "simulation.json": self.data.simulation, "economics.json": self.data.economics,
                "sales.csv": self.data.sales, "plans.csv": self.data.plans,
            }.items():
                (root / name).write_bytes(content.encode())
            case = prepared(root)
            self.assertEqual(case, self.data)
            (root / "plan.yaml").unlink()
            with self.assertRaisesRegex(ValueError, "plans.csv"):
                prepared(root)
        workspace = build_workspace(case)
        self.assertFalse(workspace["synthetic"])
        view, = workspace["views"]
        rows = {r["name"]: r for r in view["options"]}
        self.assertEqual(set(rows), {c["name"] for c in json.loads(case.simulation)["calendars"]})
        self.assertFalse(rows["Assumed losses"]["candidate"])
        self.assertIsNone(rows["Unknown spillovers"]["contribution"])
        self.assertTrue(rows["Unsupported depth"]["limits"])
        self.assertEqual(len(rows["Overlapping offers"]["offers"]), 2)
        self.assertIsNone(rows["Overlapping offers"]["funding_ceiling"])
        feasible = [r for r in rows.values() if r["candidate"] and r["minimum_budget"] <= view["budget"]
                    and (view["day_limit"] is None or r["days"] <= view["day_limit"])]
        self.assertEqual([r["name"] for r in feasible if r["rank"] == feasible[0]["rank"]],
                         planner.calculate(case)["economics"]["best_calendars"])

    def test_no_economics_no_selection(self):
        case = self.data.model_copy(update={"economics": None})
        view, = build_workspace(case)["views"]
        self.assertFalse(view["selection"])
        self.assertFalse(view["financial"])
        self.assertTrue(all(r["spend"] is None and r["rank"] is None for r in view["options"]))
        self.assertTrue(all(o["funding"] is None for r in view["options"] for o in r["offers"]))

    def test_missing_terms_remain_unknown(self):
        terms = json.loads(self.data.economics)
        terms["offers"][0]["funding_per_unit"] = None
        case = self.data.model_copy(update={"economics": json.dumps(terms)})
        view, = build_workspace(case)["views"]
        row = next(r for r in view["options"] if r["name"] == terms["offers"][0]["calendar"])
        self.assertTrue(row["candidate"])
        self.assertIsNone(row["rank"])
        self.assertIsNone(row["funding_ceiling"])
        self.assertTrue(row["limits"])

    def test_snapshot_before_javascript(self):
        html = html_bytes(self.workspace).decode()
        preview, rest = html.split("<main ", 1)
        self.assertTrue(rest.startswith('class="wrap" hidden>'))
        self.assertIn("Read-only preview", preview)
        self.assertIn("Single offer", preview)
        self.assertIn("Shared budget", preview)
        self.assertIn("+519.70", preview)
        self.assertIn("+1,416.16", preview)
        self.assertIn("Minimum budget INR 3,283.83", preview)
        self.assertNotIn("<script", preview)
        self.assertNotIn("<select", preview)

    def test_snapshot_withholds_selection_and_escapes_text(self):
        unsafe = "<img src=x onerror=alert(1)>/*DATA*/"
        row = dict(self.default_options(self.normal)[0], name=unsafe, rank=None)
        for updates, status in [({}, "Incomplete estimates"), ({"budget": None}, "Budget unconfirmed"),
                                ({"selection": False}, "Plan comparison")]:
            view = dict(self.normal, options=[row], **updates)
            preview = html_bytes(dict(views=[view], synthetic=False)).decode().split("<main ", 1)[0]
            self.assertIn(status, preview)
            self.assertNotIn("Best fit", preview)
            self.assertIn("&lt;img src=x onerror=alert(1)&gt;/*DATA*/", preview)
            self.assertNotIn("<img", preview)

    def test_html_has_no_history_or_analyst_controls(self):
        page = html_bytes(self.workspace).decode()
        for token in ["sellout.yaml", "sales_mapping", "Map columns", "Readiness",
                      self.data.sales.splitlines()[0], self.data.plans.splitlines()[0]]:
            self.assertNotIn(token, page)
        self.assertIn("Compare offers", page)
        unsafe = "</script><script>alert(1)</script>"
        html = html_bytes({"value": unsafe}).decode()
        self.assertNotIn(unsafe, html)
        payload = html.split('<script id="prepared" type="application/json">')[1].split("</script>")[0]
        self.assertEqual(json.loads(payload)["value"], unsafe)
