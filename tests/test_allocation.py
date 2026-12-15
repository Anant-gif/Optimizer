import unittest
from decimal import Decimal, localcontext

import planner
from business_app import build_workspace
from promo_optimizer import EconomicsCase, SimulationCase
from promo_optimizer.allocation import combine_offers, weekend_demo
from promo_optimizer.business import demo_choices


class SharedBudgetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = planner.demo()
        cls.case = SimulationCase.model_validate_json(cls.data.simulation)
        cls.terms = EconomicsCase.model_validate_json(cls.data.economics)
        cls.normal, cls.stress = build_workspace(cls.data, planner._prepare_run, synthetic=True)["shared"]

    def best(self, view, budget, days=12):
        return next(row for row in view["options"]
                    if row["candidate"] and row["days"] <= days and row["minimum_budget"] <= budget)

    def test_exhaustive_independent_menu(self):
        for view in (self.normal, self.stress):
            self.assertEqual(len(view["options"]), 256)
            unique = set()
            with localcontext() as ctx:
                ctx.prec = 60
                for row in view["options"]:
                    keys = {(o["retailer"], o["sku"]) for o in row["offers"]}
                    self.assertEqual(len(keys), len(row["offers"]))
                    unique.add(tuple((o["retailer"], o["sku"], o["discount"]) for o in row["offers"]))
                    self.assertEqual(row["days"], 3 * len(keys))
                    self.assertEqual(sum(o["spend"] for o in row["offers"]), row["spend"])
                    self.assertEqual(row["bridge"]["fees"], -200 * len(keys))
            self.assertEqual(len(unique), 256)

    def test_budget_scenarios(self):
        for budget, depths, spend, net, lift in [
            (8000, [15, 15], "7497.79", "1416.16", "2228.49"),
            (9000, [10, 10, 10], "8112.23", "1744.15", "2603.87"),
        ]:
            plan = self.best(self.normal, budget)
            self.assertEqual([o["discount"] for o in plan["offers"]], depths)
            self.assertEqual(round(plan["spend"], 2), Decimal(spend))
            self.assertEqual(round(plan["contribution"], 2), Decimal(net))
            self.assertEqual(round(plan["lift"], 2), Decimal(lift))
        self.assertEqual(self.best(self.normal, 9000)["minimum_budget"], Decimal("8112.24"))
        self.assertEqual(self.best(self.normal, 9000, 6), self.best(self.normal, 8000))
        self.assertFalse(self.best(self.normal, 0)["offers"])

    def test_post_weekend_stress(self):
        plan = self.best(self.stress, 9000)
        self.assertEqual(plan["offers"], self.best(self.normal, 9000)["offers"])
        self.assertEqual(plan["other"], -180)
        self.assertEqual(round(plan["contribution"], 2), Decimal("1054.15"))
        self.assertEqual(round(plan["lift"], 2), Decimal("2423.87"))

    def test_review_uses_same_reference_under_stress(self):
        for view, volume, net in [(self.normal, "375.38", "327.98"), (self.stress, "315.38", "117.98")]:
            self.assertEqual(view["reference"], self.best(view, 8000)["name"])
            delta = self.best(view, 9000)["review"]
            self.assertEqual(round(delta["volume"], 2), Decimal(volume))
            self.assertEqual(round(delta["contribution"], 2), Decimal(net))
            self.assertEqual(round(delta["spend"], 2), Decimal("614.44"))

    def test_menu_guards(self):
        with self.assertRaisesRegex(ValueError, "independent"):
            combine_offers(self.case, self.terms, assume_independent=False)
        with self.assertRaisesRegex(ValueError, "single offers"):
            combine_offers(self.case, self.terms, assume_independent=True)
        case, rates = demo_choices(self.case, self.terms)
        with self.assertRaisesRegex(ValueError, "Reduce"):
            combine_offers(case, rates, assume_independent=True)
        self.assertEqual(len(case.calendars), 181)

    def test_only_approved_candidates_are_combined(self):
        case, rates = demo_choices(self.case, self.terms)
        candidates = [case.calendars[i].name for i in (0, 1, 2, 46)]
        policy = rates.policy.model_copy(update={"candidates": candidates})
        rates = rates.model_copy(update={"policy": policy})
        combined, prices = combine_offers(case, rates, assume_independent=True)
        self.assertEqual(len(combined.calendars), 6)
        self.assertEqual(len(prices.policy.candidates), 6)
        self.assertEqual(len(prices.offers), 7)
        broken = rates.model_copy(update={"offers": rates.offers[1:]})
        with self.assertRaisesRegex(ValueError, "funding"):
            combine_offers(case, broken, assume_independent=True)
        with self.assertRaisesRegex(ValueError, "no-offer"):
            combine_offers(case, rates.model_copy(update={
                "policy": policy.model_copy(update={"candidates": candidates[1:]})}), assume_independent=True)

    def test_weekend_policies_keep_common_reference(self):
        case, prices = weekend_demo(self.case, self.terms)
        self.assertEqual(case.reference, "No promotion")
        self.assertEqual(prices.policy.budget, 8000)
        self.assertEqual(prices.policy.max_active_member_days, 12)
        self.assertEqual(case.members, self.case.members)
