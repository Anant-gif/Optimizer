from datetime import date
from decimal import Decimal
import json
from pathlib import Path
import unittest

from promo_optimizer import BacktestReport, DemandSettings, backtest_quarters, load_config
from promo_optimizer.demand import fit_response
from scripts.quarterly_example import example

ROOT = Path(__file__).resolve().parents[1]


class QuarterlyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = load_config(ROOT / "configs/diapers.yaml")
        cls.plan = load_config(ROOT / "configs/plan.yaml")
        cls.sales, cls.plans = example()
        cls.report = backtest_quarters(cls.sales, cls.cfg, plan_config=cls.plan,
                                       plans=cls.plans, approved_reference="list_price")
        cls.first, cls.second, cls.third = cls.report.quarters

    def run_demo(self, sales=None, plans=None, **kwargs):
        return backtest_quarters(self.sales if sales is None else sales, self.cfg,
                                 plans=self.plans if plans is None else plans,
                                 plan_config=self.plan, approved_reference="list_price", **kwargs)

    def test_rolling_folds_and_prequarter_support(self):
        self.assertEqual([q.start for q in self.report.quarters],
                         [date(2026, 1, 1), date(2026, 4, 1), date(2026, 7, 1)])
        self.assertEqual(self.third.end, date(2026, 9, 30))
        self.assertEqual([q.response.training_events for q in self.report.quarters], [0, 4, 8])
        self.assertTrue(all(s.events[0].issues == ["insufficient_training_events"]
                            for s in self.first.series))
        self.assertEqual(self.second.response.training_series, 4)
        self.assertIsNone(self.first.response.slope)
        self.assertEqual(self.second.response.minimum_depth, Decimal("0.10"))
        self.assertEqual(self.second.response.maximum_depth, Decimal("0.20"))
        self.assertFalse(backtest_quarters(self.sales[:65], self.cfg).quarters)

    def test_future_outcomes_are_held_out(self):
        altered = [dict(r, amount=1, usual=123, packs=100, pieces=100 * r["contents"])
                   if r["date"] >= "2026-04-01" else r for r in self.sales]
        a, b, c = self.run_demo(sales=altered).quarters
        self.assertEqual(a, self.first)
        self.assertEqual(b.response, self.second.response)
        for current, expected in zip(b.series, self.second.series):
            self.assertEqual(current.forecast_by_weekday, expected.forecast_by_weekday)
            self.assertEqual(current.events[0].predicted_plan, expected.events[0].predicted_plan)
            self.assertNotEqual(current.events[0].actual, expected.events[0].actual)
        self.assertNotEqual(c.response, self.third.response)

    def test_response_model_and_event_accounting(self):
        result = self.second.series[0].events[0]
        self.assertEqual(result.actual, 3280)
        self.assertEqual(result.depth, Decimal("0.15"))
        self.assertEqual(result.comparison_retailers, ["R2"])
        self.assertEqual(result.baseline.quantize(Decimal(".01")), Decimal("2458.25"))
        self.assertEqual(result.predicted_plan.quantize(Decimal(".01")), Decimal("3426.48"))
        self.assertEqual(result.observed_excess, result.modeled_uplift + result.residual)
        self.assertEqual(result.relative_uplift, result.modeled_uplift / result.baseline)
        self.assertGreater(result.post_actual, 0)
        self.assertGreater(result.post_baseline, 0)
        stats = self.second.series[0].campaign_errors["predicted_plan"]
        self.assertEqual(stats.bias, -result.residual)
        self.assertEqual(stats.wape, abs(result.residual) / result.actual)

    def test_unsupported_depth_and_synchronized_offers(self):
        a = self.third.series[0].events[0]
        self.assertEqual(a.issues, ["unsupported_depth"])
        self.assertIsNone(a.predicted_plan)
        self.assertIsNotNone(a.observed_excess)
        self.assertFalse(a.comparison_retailers)
        self.assertFalse(self.third.series[2].events[0].comparison_retailers)

    def test_plan_timing_and_disagreement(self):
        for changes, reason in [(dict(planned_on="2026-04-01"), "late_plan"),
                                (dict(offer=350), "plan_mismatch"),
                                (dict(event="Q"), "plan_mismatch")]:
            plans = [dict(p, **changes) if p["event"] == "C05" else p for p in self.plans]
            report = self.run_demo(plans=plans)
            group = report.quarters[1].series[0]
            self.assertIn(reason, group.events[0].issues)
            self.assertEqual(group.unmatched_plan_days, 3)
            self.assertEqual(report.quarters[2].response.training_events, 7)
        missing = [p for p in self.plans if p["event"] != "C05"]
        event = self.run_demo(plans=missing).quarters[1].series[0].events[0]
        self.assertEqual(event.issues, ["missing_plan"])

    def test_no_implicit_approval(self):
        result = backtest_quarters(self.sales, self.cfg, plan_config=self.plan, plans=self.plans)
        self.assertEqual(result.quarters[2].response.training_events, 0)
        event = result.quarters[1].series[0].events[0]
        self.assertIn("no_approved_reference", event.issues)
        self.assertIsNone(event.modeled_uplift)
        self.assertIsNone(event.depth)
        self.assertIsNotNone(event.baseline)

    def test_placebo_windows_and_shared_dates(self):
        group = self.second.series[0]
        self.assertEqual(group.ordinary_days, 81)
        self.assertEqual({s.count for s in group.ordinary_errors.values()}, {81})
        self.assertEqual(group.ordinary_errors["weekday"].mae, Decimal(4400) / 81)
        self.assertEqual(group.placebo_errors.count, len(group.placebos))
        self.assertEqual(len(group.placebos), 11)
        for p in group.placebos:
            self.assertEqual(p.start.weekday(), 4)
            self.assertEqual(p.actual - p.baseline, p.observed_excess)
            self.assertNotIn(p.start, (date(2026, 4, 17), date(2026, 4, 24)))
        self.assertEqual(group.placebo_errors.mae,
                         sum(abs(p.observed_excess) for p in group.placebos) / len(group.placebos))

    def test_planned_but_unexecuted_dates_excluded_from_placebos(self):
        plans = self.plans + [dict(self.plans[0], date="2026-04-03", planned_on="2026-03-01",
                                   event="C99")]
        group = self.run_demo(plans=plans).quarters[1].series[0]
        self.assertEqual(group.unmatched_plan_days, 1)
        self.assertNotIn(date(2026, 4, 3), [p.start for p in group.placebos])

    def test_incomplete_post_window_withheld(self):
        rows = [r for r in self.sales if (r["chain"], r["item"], r["date"]) !=
                ("R1", "D1", "2026-04-21")]
        report = self.run_demo(sales=rows)
        group = report.quarters[1].series[0]
        self.assertEqual(group.missing_days, 1)
        self.assertIn("incomplete_post_window", group.events[0].issues)
        self.assertIsNone(group.events[0].predicted_plan)
        self.assertEqual(report.quarters[2].response.training_events, 7)

    def test_cross_quarter_boundaries(self):
        rows = [dict(r, event="X", price_cut=1, offer=400)
                if (r["chain"], r["item"]) == ("R1", "D1") and
                "2026-03-30" <= r["date"] <= "2026-04-02" else r for r in self.sales]
        q1, q2, _ = self.run_demo(sales=rows).quarters
        self.assertIn("post_window_crosses_quarter", q1.series[0].events[-1].issues)
        self.assertIn("starts_before_cutoff", q2.series[0].events[0].issues)
        self.assertIsNone(q2.series[0].events[0].modeled_uplift)
        self.assertEqual(q2.response.training_events, 4)

    def test_pooled_model_needs_multiple_supported_series(self):
        rows = [r for r in self.sales if (r["chain"], r["item"]) == ("R1", "D1")]
        report = backtest_quarters(rows, self.cfg)
        group = report.quarters[0].series[0]
        self.assertEqual(group.supported_days["pooled"], 0)
        self.assertGreater(group.supported_days["weekday"], 0)
        self.assertIsNone(group.ordinary_errors["pooled"].mae)
        self.assertFalse(group.placebos)
        self.assertIn("insufficient_pooled_history", group.events[0].issues)

    def test_recent_level_on_identical_ordinary_days(self):
        # Two equal series, constant demand, with a persistent change 21 days before January.
        for level in (0, 10, 16):
            sales = []
            for r in self.sales:
                if r["date"] > "2026-03-31" or r["item"] != "D1":
                    continue
                packs = 10 if r["date"] < "2025-12-11" else level
                sales.append(dict(r, packs=packs, pieces=40*packs, amount=490*packs,
                                  price_cut=0, offer="", event=""))
            q, = backtest_quarters(sales, self.cfg).quarters
            self.assertEqual(q.recent_supported_days, 180)
            self.assertEqual({score.count for score in q.ordinary_errors.values()}, {180})
            current, recent = (q.ordinary_errors[k] for k in ("pooled", "recent"))
            self.assertEqual(current.bias, (10-level)*40)
            self.assertEqual(recent.bias, (10-level)*20)
            self.assertEqual(recent.mae, current.mae/2)
            self.assertEqual(recent.wape, recent.mae/(level*40) if level else None)

    def test_recent_uses_only_eligible_history_and_falls_back(self):
        # An unexecuted planned cut and its protected week remove two recent Fridays.
        booking = dict(self.plans[0], date="2025-12-19", planned_on="2025-12-01", event="EARLY")
        q = self.run_demo(plans=self.plans + [booking]).quarters[0]
        series = q.series[0]
        for forecast in series.forecast_by_weekday.values():
            self.assertIsNotNone(forecast.pooled)
            self.assertEqual(forecast.recent, forecast.pooled)
            self.assertFalse(forecast.recent_supported)
        self.assertEqual(q.ordinary_errors["recent"].count - q.recent_supported_days, series.ordinary_days)
        self.assertEqual(series.ordinary_errors["pooled"], series.ordinary_errors["recent"])

    def test_fit_and_extrapolation_guard(self):
        a, b = Decimal(".1"), Decimal(".2")
        one = ("R1", date(2025, 2, 1), a, a * 2)
        two = ("R2", date(2025, 3, 1), b, b * 2)
        self.assertIsNone(fit_response([one, one]).slope)
        model = fit_response([one, two])
        self.assertEqual(model.slope, 2)
        self.assertEqual(model.predict(Decimal(100), Decimal(".15")), (130, None))
        self.assertEqual(model.predict(100, Decimal(".01")), (None, "unsupported_depth"))

    def test_rejected_inputs(self):
        for plans in ([], self.plans * 2, [dict(self.plans[0], packs=10)]):
            with self.assertRaises(ValueError):
                self.run_demo(plans=plans)
        with self.assertRaisesRegex(ValueError, "disagree"):
            backtest_quarters(self.sales, self.cfg, plans=self.plans,
                              plan_config=self.plan.model_copy(update={"currency": "USD"}))
        with self.assertRaisesRegex(ValueError, "cutoffs"):
            self.run_demo(settings=DemandSettings(history_before=date(2026, 1, 1)))
        with self.assertRaises(ValueError):
            self.run_demo(sales=self.sales * 2)

    def test_order_and_schema(self):
        result = self.run_demo(sales=reversed(self.sales), plans=reversed(self.plans))
        self.assertEqual(result.model_dump_json(), self.report.model_dump_json())
        self.assertEqual(BacktestReport.model_validate_json(result.model_dump_json()), result)
        self.assertEqual(BacktestReport.model_json_schema(),
                         json.loads((ROOT / "schemas/BacktestReport.json").read_text()))
