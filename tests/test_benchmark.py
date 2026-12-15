import csv
import importlib.util
import io
import unittest
from decimal import Decimal, localcontext
from unittest.mock import patch

import planner
from business_app import build_workspace
from promo_optimizer import EconomicsCase, backtest_quarters, evaluate_economics, simulate_calendars
from promo_optimizer.benchmark import _radius, benchmark, benchmark_records
from promo_optimizer.business import discount_curves
from promo_optimizer.shifts import historical_shifts
from scripts.benchmark_example import write_scorecard


class HistoricalTests(unittest.TestCase):
    def test_optional_backend(self):
        with patch.dict("sys.modules", {"catboost": None}):
            data = planner.volume_demo("diapers")
            view, = build_workspace(data, planner._prepare_run)["views"]
            self.assertEqual(view["method"], "linear")
            with self.assertRaisesRegex(ValueError, "optional model"):
                build_workspace(data, planner._prepare_run, response_method="catboost")
            with self.assertRaisesRegex(ValueError, "response method"):
                build_workspace(data, planner._prepare_run, response_method="unknown")

    def test_historical_rank(self):
        self.assertIsNone(_radius(list(range(8))))
        self.assertEqual(_radius(list(range(9))), 8)
        self.assertEqual(_radius(list(range(19))), 17)

    def test_overlap_and_missing_rows(self):
        rows, cfg, _, opts, *_ = planner._prepare_run(planner.demo())
        report = backtest_quarters(rows, cfg, **opts)
        first, second, third = historical_shifts(rows, cfg, report)
        self.assertEqual(first["overlapping_days"], 0)
        self.assertEqual(third["overlapping_days"], 10)
        self.assertIn("overlap", third["roles"])
        self.assertIn("other_sku", first["roles"])
        self.assertIn("other_retailer", first["roles"])
        self.assertEqual(third["member_days"], 120)
        for fold in (first, second, third):
            self.assertEqual(sum(v["member_days"] for v in fold["roles"].values()), fold["member_days"])
            with localcontext() as ctx:
                ctx.prec = 60
                self.assertEqual(sum(v["difference"] for v in fold["roles"].values()), fold["total"])
        subset = [r for r in rows if (r["date"], r["chain"], r["item"]) != ("2026-01-17", "R1", "D2")]
        changed = historical_shifts(subset, cfg, backtest_quarters(subset, cfg, **opts))[0]
        self.assertIsNone(changed["total"])
        self.assertEqual(changed["excluded"], {"missing_day_or_baseline": 1})


@unittest.skipUnless(importlib.util.find_spec("catboost"), "Install the ml extra to run CatBoost tests")
class BenchmarkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows, cls.cfg, cls.case, cls.opts, *_ = planner._prepare_run(planner.demo())
        cls.original = benchmark_records(cls.rows, cls.cfg, **cls.opts)

    def replay(self, **opts):
        return simulate_calendars(self.rows, self.cfg, self.case, response_method="catboost", **(self.opts | opts))

    def test_quarterly_scorecard(self):
        stream = io.StringIO()
        write_scorecard(stream, {"diapers": self.original})
        rows = list(csv.DictReader(stream.getvalue().splitlines()))
        self.assertEqual(len(rows), 9)
        self.assertEqual(rows[0]["WAPE (%)"], "")
        self.assertEqual(rows[0]["Scored events"], "0")
        self.assertIn("unsupported_depth", rows[-1]["Exclusion reasons"])
        score = self.original["quarters"][-1]["scores"]["catboost"]
        self.assertEqual(Decimal(rows[-1]["WAPE (%)"]), round(100 * score["wape"], 3))

    def test_common_sample_no_extrapolation(self):
        result = self.original
        self.assertEqual(result["observed_events"], 12)
        self.assertEqual(result["shared_events"], 7)
        self.assertEqual(result["band_events"], 0)
        first, second, third = result["quarters"]
        self.assertEqual([q["training_events"] for q in (first, second, third)], [0, 4, 8])
        self.assertEqual(first["excluded_reasons"], {"insufficient_training_events": 4})
        self.assertEqual(third["excluded_reasons"], {"unsupported_depth": 1})
        events = second["events"] + third["events"]
        for method, score in result["scores"].items():
            self.assertEqual(score["count"], len(events))
            self.assertEqual(score["wape"], sum(abs(r[method]-r["actual"]) for r in events)
                             / sum(r["actual"] for r in events))
        self.assertEqual(benchmark_records(reversed(self.rows), self.cfg, **self.opts), result)

    def test_no_future_outcomes_in_features_or_curves(self):
        changed = [dict(r, packs="100", pieces="4000", amount="3000", usual="150") if r["event"] == "C05"
                   else r for r in self.rows]
        report = benchmark(backtest_quarters(changed, self.cfg, **self.opts))
        before, after = [r["quarters"][1]["events"] for r in (self.original, report)]
        self.assertEqual([e["catboost"] for e in before], [e["catboost"] for e in after])
        self.assertNotEqual([e["actual"] for e in before], [e["actual"] for e in after])
        self.assertEqual(self.replay(), simulate_calendars(changed, self.cfg, self.case,
                                                          response_method="catboost", **self.opts))

    def test_replay_matches_holdout_and_propagates_to_finance(self):
        sim = self.replay()
        event = next(e for e in self.original["quarters"][1]["events"] if e["campaign"] == "C05")
        active = sum(d.forecast for d in sim.results[1].days if d.campaign_id)
        self.assertAlmostEqual(active, event["catboost"], places=12)
        self.assertEqual(sim.results[0].forecast, sim.baseline)
        self.assertIsNone(next(r for r in sim.results if r.name == "Unsupported depth").forecast)
        self.assertIsNone(next(r for r in sim.results if r.name == "Unknown spillovers").forecast)
        finance = evaluate_economics(sim, EconomicsCase.model_validate_json(planner.demo().economics))
        self.assertEqual(finance.response_method, "catboost")
        self.assertEqual(finance.results[1].totals.volume, sim.results[1].forecast)
        line = simulate_calendars(self.rows, self.cfg, self.case, **self.opts)
        curves = discount_curves(sim, line)
        self.assertEqual(len(curves), 1)
        self.assertEqual([p["depth"] for p in curves[0]], [10, 15, 20])
        self.assertNotIn("Assumed losses", [p["name"] for p in curves[0]])

    def test_unapproved_price_or_missing_history(self):
        for opts in [dict(approved_reference=None), dict(plans=None, plan_config=None)]:
            sim = self.replay(**opts)
            self.assertIsNone(sim.results[1].forecast)
            self.assertEqual(sim.results[0].forecast, sim.baseline)
            self.assertEqual(sim.response.training_events, 0)
        late = [dict(p, planned_on=p["date"]) for p in self.opts["plans"]]
        self.assertIsNone(self.replay(plans=late).results[1].forecast)

    def test_extended_tissue_history_and_error_bands(self):
        data = planner.volume_demo("tissues", extended=True)
        rows, cfg, _, opts, *_ = planner._prepare_run(data)
        result = benchmark_records(rows, cfg, **opts)
        self.assertEqual(result["unit"], "kg")
        self.assertEqual(result["shared_events"], 64)
        self.assertEqual(result["band_events"], 48)
        for fold in result["quarters"]:
            for event in fold["events"]:
                if fold["prior_errors"] < 9:
                    self.assertIsNone(event["lower"])
                else:
                    self.assertLessEqual(0, event["lower"])
                    self.assertLessEqual(event["lower"], event["catboost"])
                    self.assertGreaterEqual(event["upper"], event["catboost"])
        view, = build_workspace(data, planner._prepare_run, response_method="catboost")["views"]
        self.assertEqual(view["training_events"], 72)
        self.assertEqual([p["depth"] for p in view["curves"][0]], [5, 10, 15, 20, 25])
        self.assertFalse(view["selection"])
