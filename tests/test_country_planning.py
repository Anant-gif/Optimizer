import json
import unittest
from decimal import Decimal

import planner
from business_app import build_categories, html_bytes
from promo_optimizer import EconomicsCase, evaluate_economics, simulate_calendars
from promo_optimizer.business import business_options
from scripts.country_example import country_cases


def with_terms(data, change):
    terms = json.loads(data.economics)
    change(terms)
    return data.model_copy(update={"economics": json.dumps(terms)})


class CountryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = list(country_cases(planner.volume_demo))
        cls.bundle = build_categories(cls.cases, illustrative=True)
        rows, cfg, case, opts = cls.cases[0].model_inputs()
        cls.sim = simulate_calendars(rows, cfg, case, **opts)

    def setUp(self):
        self.terms = json.loads(self.cases[0].economics)
        self.policy = self.terms["policy"]

    def evaluate(self):
        return evaluate_economics(self.sim, EconomicsCase.model_validate(self.terms))

    def test_preview_shows_both_countries_and_preserves_unconfirmed_budget(self):
        preview = html_bytes(self.bundle).decode().split("<main ", 1)[0]
        self.assertEqual(preview.count("Budget unconfirmed"), 1)
        self.assertEqual(preview.count("Best fit"), 3)
        self.assertIn("Demo A · Tissues", preview)
        self.assertIn("Demo B · Diapers", preview)
        self.assertIn("Extra kg", preview)
        self.assertIn("Extra pieces", preview)

    def test_country_goals_and_category_caps(self):
        countries = self.bundle["countries"]
        self.assertEqual(list(countries), ["Demo A", "Demo B"])
        for market, expected in zip(countries.values(), [(9000, None), (9000, 2500)], strict=True):
            self.assertEqual([v["views"][0]["budget"] for v in market.values()], list(expected))
        for data, expected in zip(self.cases, [20, None, 15, 10], strict=True):
            report = planner.calculate(data)["economics"]
            case = report["case"]
            view, = countries[case["country"]][case["category"]]["views"]
            self.assertEqual(view["objective"], case["policy"]["objective"])
            rows = [row for row in view["options"] if row["candidate"] and view["budget"] is not None
                    and row["minimum_budget"] <= view["budget"]]
            self.assertEqual([r["name"] for r in rows if r["rank"] == rows[0]["rank"]], report["best_calendars"])
            self.assertEqual(report["best_calendars"], [f"Both products at {expected}%"] if expected else [])
            if expected is None:
                self.assertEqual(report["selection"], "budget_unknown")

    def test_equal_volume_first_shows_least_spend_without_breaking_ties(self):
        # Same two offers with a higher fixed fee on the first calendar.
        case = json.loads(self.cases[0].simulation)
        template = case["calendars"][0]
        case["calendars"].append(dict(template, name="Lower fees"))
        self.policy.update(candidates=[template["name"], "Lower fees"], budget=9000)
        self.terms["offers"].extend([dict(r, calendar="Lower fees", fixed_fee=0)
                                    for r in self.terms["offers"] if r["calendar"] == template["name"]])
        data = self.cases[0].model_copy(update=dict(simulation=json.dumps(case), economics=json.dumps(self.terms)))
        view, = build_categories([data])["categories"]["diapers"]["views"]
        first, second = [r for r in view["options"] if r["candidate"]]
        self.assertEqual(first["name"], "Lower fees")
        self.assertLess(first["spend"], second["spend"])
        self.assertEqual(first["rank"], second["rank"])
        self.assertCountEqual(planner.calculate(data)["economics"]["best_calendars"], self.policy["candidates"])

    def test_unknown_objective_does_not_inherit_from_another_category(self):
        other = with_terms(self.cases[1], lambda t: t.pop("policy"))
        view, = build_categories([self.cases[0], other])["categories"]["tissues"]["views"]
        self.assertIsNone(view["objective"])
        self.assertFalse(view["selection"])
        self.assertTrue(all(r["rank"] is None for r in view["options"]))

    def test_conflicting_objective_and_wrong_country(self):
        other = with_terms(self.cases[1], lambda t: t["policy"].update(objective="maximize_contribution"))
        with self.assertRaisesRegex(ValueError, "one planning objective"):
            build_categories([self.cases[0], other])
        finance = self.evaluate()
        foreign = finance.case.model_copy(update={"country": "Demo B"})
        with self.assertRaisesRegex(ValueError, "this simulation"):
            business_options(self.sim, finance.model_copy(update={"case": foreign}))

    def test_volume_with_no_margins(self):
        complete = self.evaluate()
        self.terms["units"] = []
        report = self.evaluate()
        self.assertEqual(report.best_calendars, complete.best_calendars)
        self.assertIn("Highest feasible volume", report.summary())
        for row, prior in zip(report.results, complete.results, strict=True):
            self.assertIsNone(row.totals)
            self.assertIsNone(row.vs_no_offers)
            self.assertEqual(row.forecast_spend, prior.totals.spend)
            self.assertEqual(row.forecast_volume, prior.totals.volume)
        first = business_options(self.sim, report)["options"][0]
        self.assertEqual(first["name"], report.best_calendars[0])
        self.assertIsNone(first["contribution"])
        self.assertTrue(first["spend"])
        self.assertEqual(first["rank"], 1)
        self.policy["objective"] = "maximize_contribution"
        self.assertEqual(self.evaluate().selection, "incomplete_candidates")

    def test_unknown_spend_and_budget(self):
        self.terms["offers"][0].pop("fixed_fee")
        report = self.evaluate()
        self.assertIsNone(report.results[0].forecast_spend)
        self.assertIsNotNone(report.results[0].forecast_volume)
        self.assertEqual(report.selection, "incomplete_candidates")
        self.assertFalse(report.best_calendars)
        self.policy.pop("budget")
        self.assertEqual(self.evaluate().selection, "budget_unknown")

    def test_thresholds_day_limits_and_ties(self):
        row = self.evaluate().results[2]
        self.policy["budget"] = str(row.forecast_spend)
        self.assertEqual(self.evaluate().best_calendars, [row.name])
        self.policy["budget"] = str(row.forecast_spend - Decimal("0.001"))
        self.assertEqual(self.evaluate().best_calendars, ["Both products at 15%"])
        self.policy.update(max_active_member_days=5)
        self.assertEqual(self.evaluate().best_calendars, ["No promotion"])
        self.policy.update(max_active_member_days=6, budget=0)
        self.assertEqual(self.evaluate().best_calendars, ["No promotion"])
        case = json.loads(self.cases[0].simulation)
        case["calendars"].append(dict(case["calendars"][-1], name="Hold"))
        self.policy["candidates"].append("Hold")
        other = self.cases[0].model_copy(update={"simulation": json.dumps(case), "economics": json.dumps(self.terms)})
        self.assertEqual(planner.calculate(other)["economics"]["best_calendars"], ["Hold", "No promotion"])
