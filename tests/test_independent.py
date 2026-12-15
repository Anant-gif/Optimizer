import unittest
from dataclasses import replace
from datetime import date
from decimal import Decimal as D
from itertools import product
from random import Random

from promo_optimizer.config import SeriesSpec
from promo_optimizer.economics import SelectionPolicy
from promo_optimizer.independent import Option, Scope, optimize_independent

SERIES = SeriesSpec(country="DEMO", currency="INR", category="diapers", volume_unit="piece",
                    quantity_unit="pack", price_unit="pack", company_price_basis="consumer")
SCOPE = Scope(SERIES, date(2026, 3, 31), date(2026, 4, 1), date(2026, 6, 30))


def solve(options, budget, days=None, objective="maximize_volume", independent=True):
    policy = SelectionPolicy(objective=objective, candidates=[o.name for o in options],
                             budget=budget, max_active_member_days=days)
    return optimize_independent(options, policy, assume_independent=independent)


class IndependentTests(unittest.TestCase):
    option = Option(SCOPE, "a", frozenset({("R", "A")}), D("0.10"), 3, D(10))

    def test_exact_against_enumeration(self):
        rng = Random(318)
        for limit in [None, 0, 3, 7, 12]:
            for objective in ["maximize_volume", "maximize_contribution"]:
                groups = [[Option(SCOPE, f"{i}-{j}", frozenset({("R", str(i))}),
                                  D(rng.randrange(8)) / 10, rng.randint(1, 4),
                                  D(rng.randrange(-5, 12)), D(rng.randrange(-3, 10)))
                           for j in range(3)] for i in range(5)]
                options = sum(groups, [])
                plan = solve(options, "1.1", limit, objective)
                feasible = []
                for selection in product(*[[None, *g] for g in groups]):
                    active = [o for o in selection if o]
                    spend = sum(o.spend for o in active)
                    days = sum(o.days for o in active)
                    if spend <= D("1.1") and (limit is None or days <= limit):
                        gain = sum(o.volume_change if objective == "maximize_volume"
                                   else o.contribution_change for o in active)
                        feasible.append((gain, -spend, -days))
                self.assertEqual((plan.gain, -plan.spend, -plan.days), max(feasible))
                self.assertEqual(plan, solve(options[::-1], "1.1", limit, objective))

    def test_zero_and_unknown_limits_and_funding(self):
        free = replace(self.option, spend=D(0))
        self.assertIsNone(solve([free], None))
        self.assertEqual(solve([free], 0).choices, ("a",))
        self.assertEqual(solve([self.option], 0).choices, ())
        self.assertEqual(solve([self.option], "0.09999999999999999999999999999999").choices, ())
        for invalid in (None, D(-1), D("Infinity")):
            with self.assertRaises(ValueError):
                solve([replace(free, spend=invalid)], 10)
        with self.assertRaises(ValueError):
            solve([free], 0, objective="maximize_contribution")

    def test_keep_related_offers_and_allocations_separate(self):
        with self.assertRaises(ValueError):
            solve([self.option], 5, independent=False)
        other = replace(self.option, name="b", members=frozenset({("R", "A"), ("R", "B")}))
        with self.assertRaises(ValueError):
            solve([self.option, other], 5)
        tissues = SERIES.model_copy(update=dict(category="tissues", volume_unit="kg"))
        with self.assertRaises(ValueError):
            solve([self.option, replace(self.option, name="b", scope=replace(SCOPE, series=tissues))], 10)

    def test_large_menu_and_cheapest_tie(self):
        options = [replace(self.option, name=f"{i}-{j}", members=frozenset({("R", str(i))}),
                           spend=D(j+1)) for i in range(150) for j in range(3)]
        result = solve(options, 200)
        self.assertEqual((len(result.choices), result.spend, result.gain), (150, 150, 1500))
