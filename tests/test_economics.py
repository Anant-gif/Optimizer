from copy import deepcopy
from decimal import Decimal, localcontext
import json
from pathlib import Path
import unittest

from promo_optimizer import (EconomicsCase, EconomicsReport, SimulationCase, SimulationReport,
                             evaluate_economics, load_config, simulate_calendars)
from scripts.quarterly_example import example

ROOT = Path(__file__).resolve().parents[1]


class EconomicsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        simulation = SimulationCase.model_validate_json((ROOT / "examples/simulation.json").read_bytes())
        sales, plans = example()
        cls.sim = simulate_calendars(sales, load_config(ROOT / "configs/diapers.yaml"), simulation,
                                     plans=plans, plan_config=load_config(ROOT / "configs/plan.yaml"),
                                     approved_reference="list_price")
        cls.source = json.loads((ROOT / "examples/economics.json").read_text())
        cls.report = evaluate_economics(cls.sim, EconomicsCase.model_validate(cls.source))

    def setUp(self):
        self.data = deepcopy(self.source)
        self.policy = self.data["policy"]

    def evaluate(self, report=None):
        return evaluate_economics(report or self.sim, EconomicsCase.model_validate(self.data))

    def test_three_day_hand_calculation(self):
        # One retailer and SKU, 100 pieces/day without a promotion, 130/day with it.
        source = self.sim.model_dump(mode="json")
        case = source["case"]
        case.update(start="2026-04-17", end="2026-04-19", members=case["members"][:1],
                    calendars=case["calendars"][1:2])
        source["settings"]["post_days"] = 0
        result = source["results"][1]
        result.update(days=[dict(day, baseline=100, direct_change=30, forecast=130)
                            for day in result["days"] if day["campaign_id"]],
                      direct_change=90, forecast=390, vs_no_offers=90, affected_by_role={})
        source.update(baseline=300, results=[result])
        self.data.update(start=case["start"], end=case["end"],
                         units=self.data["units"][:1], offers=self.data["offers"][:1])
        self.data["offers"][0].update(funding_per_unit="0.50", fixed_fee=50)
        self.policy.update(candidates=[result["name"]], budget=245)
        report = self.evaluate(SimulationReport.model_validate(source))
        r = report.results[0]
        self.assertEqual(report.no_offers.contribution, 1200)
        self.assertEqual(r.totals.receipts_before_funding, 3510)
        self.assertEqual(r.totals.variable_cost, 1950)
        self.assertEqual(r.totals.funding, 195)
        self.assertEqual(r.totals.fixed_fees, 50)
        self.assertEqual(r.totals.spend, 245)
        self.assertEqual(r.totals.contribution, 1315)
        self.assertEqual(r.vs_no_offers, 115)
        self.assertEqual(r.status, "feasible")

    def test_baseline_and_reference(self):
        ordinary, reference = self.report.results[:2]
        self.assertEqual(ordinary.totals, self.report.no_offers)
        self.assertEqual(ordinary.totals.spend, 0)
        self.assertEqual(ordinary.vs_no_offers, 0)
        self.assertEqual(reference.vs_reference, 0)
        self.assertAlmostEqual(reference.vs_no_offers, -ordinary.vs_reference, places=20)
        with localcontext() as ctx:
            ctx.prec = 60
            for r in self.report.results:
                if r.totals:
                    t = r.totals
                    self.assertEqual(t.spend, t.fixed_fees + t.funding)
                    self.assertEqual(t.contribution, t.receipts_before_funding - t.variable_cost - t.spend)

    def test_volume_is_not_the_objective(self):
        self.assertEqual(self.report.best_calendars, ["Fri 10% / 3 days"])
        self.assertEqual(self.report.results[1].status, "over_budget")
        self.assertGreater(self.report.results[4].totals.volume, self.report.results[3].totals.volume)
        self.assertLess(self.report.results[4].vs_no_offers, 0)
        self.assertEqual(round(self.report.results[3].vs_no_offers, 2), Decimal("519.70"))

    def test_exact_spend_boundary(self):
        spend = self.report.results[1].totals.spend
        self.policy["budget"] = str(spend)
        self.assertEqual(self.evaluate().best_calendars, ["Fri 15% / 3 days"])
        self.policy["budget"] = str(spend - Decimal("0.00001"))
        self.assertEqual(self.evaluate().best_calendars, ["Fri 10% / 3 days"])

    def test_no_policy_and_unknown_budget(self):
        self.policy.pop("budget")
        report = self.evaluate()
        self.assertEqual(report.selection, "budget_unknown")
        self.assertFalse(report.best_calendars)
        self.assertIsNotNone(report.results[1].totals)
        self.data.pop("policy")
        report = self.evaluate()
        self.assertEqual(report.selection, "no_policy")
        self.assertTrue(all(r.status == "comparison_only" for r in report.results))

    def test_zero_budget_and_no_feasible_choice(self):
        self.policy["budget"] = 0
        self.assertEqual(self.evaluate().best_calendars, ["No offers"])
        self.policy["candidates"].remove("No offers")
        report = self.evaluate()
        self.assertEqual(report.selection, "no_feasible_calendar")
        self.assertFalse(report.best_calendars)

    def test_joint_calendar_limit_and_fees(self):
        self.policy["budget"] = 7000
        report = self.evaluate()
        overlap = report.results[-1]
        self.assertEqual(overlap.active_member_days, 6)
        self.assertEqual(overlap.status, "over_day_limit")
        self.assertEqual(len(overlap.campaigns), 2)
        self.assertEqual(overlap.totals.fixed_fees, 400)
        with localcontext() as ctx:
            ctx.prec = 60
            self.assertEqual(overlap.totals.funding, sum(c.funding for c in overlap.campaigns))
        self.assertEqual(report.best_calendars, ["Fri 15% / 3 days"])
        self.policy["max_active_member_days"] = 6
        self.assertEqual(self.evaluate().best_calendars, [overlap.name])

    def test_loss_rates_depend_on_affected_member(self):
        losses = self.report.results[6]
        self.assertEqual(losses.status, "comparison_only")
        self.assertEqual(losses.vs_reference, -(120 * Decimal("3.5") + 60 * 4))
        self.assertEqual(losses.totals.spend, self.report.results[1].totals.spend)
        self.assertIn("supplied_adjustments", losses.warnings)

    def test_missing_forecasts_withhold_selection_only_for_candidates(self):
        for r in self.report.results[7:9]:
            self.assertIsNone(r.totals)
            self.assertIn("missing_forecast", r.issues)
        self.policy["candidates"].append("Unknown spillovers")
        report = self.evaluate()
        self.assertEqual(report.selection, "incomplete_candidates")
        self.assertFalse(report.best_calendars)
        self.assertIn("unknown_spillover", report.results[7].issues)

    def test_missing_unit_or_offer_terms(self):
        self.data["offers"][0].pop("fixed_fee")
        report = self.evaluate()
        self.assertEqual(report.selection, "incomplete_candidates")
        self.assertIsNone(report.results[1].totals)
        self.assertIsNotNone(report.results[3].totals)
        self.assertTrue(all(r.vs_reference is None for r in report.results))
        self.data["units"].pop()
        report = self.evaluate()
        self.assertIsNone(report.no_offers)
        self.assertTrue(all(r.totals is None for r in report.results))

    def test_explicit_zeros_and_ties(self):
        for term in self.data["offers"]:
            term.update(funding_per_unit=0, fixed_fee=0)
        for term in self.data["units"]:
            term.update(receipt_before_funding=5, variable_cost=5)
        self.policy.update(budget=0, candidates=["No offers", "Fri 10% / 3 days"])
        report = self.evaluate()
        self.assertEqual(report.best_calendars, ["Fri 10% / 3 days", "No offers"])

    def test_invalid_or_duplicate_terms_and_candidates(self):
        for field in ("units", "offers"):
            self.data[field].append(self.data[field][0])
            with self.assertRaisesRegex(ValueError, "duplicate"):
                self.evaluate()
            self.data[field].pop()
        for key in ("No offers", "Not in case"):
            self.policy["candidates"].append(key)
            with self.assertRaisesRegex(ValueError, "candidate"):
                self.evaluate()
            self.policy["candidates"].pop()
        self.data["offers"][0]["campaign_id"] = "WRONG"
        with self.assertRaisesRegex(ValueError, "out-of-scope"):
            self.evaluate()

    def test_units_dates_and_currency_must_match(self):
        for field, value in [("volume_unit", "kg"), ("country", "OTHER"), ("currency", "USD"),
                             ("as_of", "2026-03-01"), ("end", "2026-04-30")]:
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, field):
                self.data = dict(self.source, **{field: value})
                self.evaluate()

    def test_invalid_money_and_ambiguous_receipts_rejected(self):
        for value in ("NaN", "Infinity", -1):
            self.policy["budget"] = value
            with self.assertRaises(ValueError):
                self.evaluate()
        self.policy["budget"] = 0
        self.data["units"][0]["net_after_funding"] = 6
        with self.assertRaises(ValueError):
            self.evaluate()

    def test_grid_and_totals_revalidated(self):
        for field, value in [("campaign_id", "X"), ("baseline", 0), ("forecast", 5)]:
            report = self.sim.model_copy(deep=True)
            days = report.results[1].days
            days[0] = days[0].model_copy(update={field: value})
            with self.assertRaises(ValueError):
                self.evaluate(report)
        report = self.sim.model_copy(deep=True)
        report.results[1].days.pop()
        with self.assertRaisesRegex(ValueError, "grid"):
            self.evaluate(report)

    def test_unchecked_coverage_and_roundtrip(self):
        report = self.evaluate(self.sim.model_copy(update={
            "settings": self.sim.settings.model_copy(update={"min_reporting_stores": None})}))
        self.assertIn("Reporting coverage unchecked", report.summary())
        self.assertEqual(EconomicsReport.model_validate_json(report.model_dump_json()), report)
