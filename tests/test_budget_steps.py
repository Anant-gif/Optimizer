"""Compare the offline planner's budget choices with exhaustive enumeration."""
import json
import shutil
import subprocess
import unittest
from decimal import Decimal
from pathlib import Path

import planner
from business_app import build_categories, build_workspace
from scripts.country_example import country_cases

ROOT = Path(__file__).resolve().parents[1]


def steps(cases):
    source = (ROOT / "web/budget.js").read_text()
    script = source + """
const cases=JSON.parse(require("node:fs").readFileSync(0,"utf8"));
console.log(JSON.stringify(cases.map(([rows,cap])=>budgetSteps(rows,cap).map(r=>r.name))));
"""
    result = subprocess.run(["node", "-e", script], input=json.dumps(cases, default=str),
                            capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


@unittest.skipUnless(shutil.which("node"), "Node.js runs the offline budget comparison")
class BudgetTests(unittest.TestCase):
    def test_all_thresholds_and_one_cent_below(self):
        workspace = build_workspace(planner.demo(), synthetic=True)
        countries = build_categories(country_cases(planner.volume_demo))["countries"]
        views = [*workspace["shared"], *workspace["views"],
                 *(case["views"][0] for country in countries.values() for case in country.values())]
        tests = [(view, cap) for view in views for cap in (None, 0, 3, 6, 9, 12)]
        observed = steps([(v["options"], cap) for v, cap in tests])
        for (view, cap), names in zip(tests, observed, strict=True):
            with self.subTest(category=view["category"], objective=view["objective"], cap=cap):
                metric = "volume" if view["objective"] == "maximize_volume" else "contribution"
                rows = [r for r in view["options"] if r["candidate"] and (cap is None or r["days"] <= cap)]
                amounts = sorted({r["minimum_budget"] for r in rows})

                def winner(amount):
                    eligible = [r for r in rows if r["spend"] <= amount]
                    if not eligible:
                        return None
                    best = max(r[metric] for r in eligible)
                    return min((r for r in eligible if r[metric] == best), key=lambda r: (r["spend"], r["name"]))

                expected = []
                for amount in amounts:
                    row = winner(amount)
                    previous = winner(amount - Decimal("0.01"))
                    if previous is None or row[metric] > previous[metric]:
                        expected.append(row["name"])
                self.assertEqual(names, expected)

    def test_incomplete_ignored_and_tied_candidates(self):
        def option(name, rank, minimum, days=2, candidate=True):
            return dict(name=name, rank=rank, minimum_budget=minimum, days=days, candidate=candidate)

        rows = [option("compare", 1, 1, candidate=False), option("first", 2, 5),
                option("tie", 2, 7), option("costly", 3, 8), option("same price", 4, 5),
                option("entry", 5, 3), option("missing", None, None, 4)]
        self.assertEqual(steps([(rows, 2), (rows, 4), (rows, 0), (rows, None)]),
                         [["entry", "first"], [], [], []])
