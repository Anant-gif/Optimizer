from copy import deepcopy
from datetime import date
from decimal import Decimal
import json
from pathlib import Path
import unittest

from promo_optimizer import (DemandSettings, SimulationCase, SimulationReport, backtest_quarters,
                             load_config, simulate_calendars)
from scripts.quarterly_example import example

ROOT = Path(__file__).resolve().parents[1]


class SimulationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = load_config(ROOT / "configs/diapers.yaml")
        cls.plan = load_config(ROOT / "configs/plan.yaml")
        cls.sales, cls.plans = example()
        cls.source = json.loads((ROOT / "examples/simulation.json").read_text())
        cls.report = simulate_calendars(cls.sales, cls.cfg, SimulationCase.model_validate(cls.source),
                                        plans=cls.plans, plan_config=cls.plan, approved_reference="list_price")
        cls.ref = cls.report.results[1]

    def setUp(self):
        self.data = deepcopy(self.source)
        self.calendar = self.data["calendars"][1]
        self.offer = self.calendar["offers"][0]

    def replay(self, reference="list_price", **kwargs):
        return simulate_calendars(self.sales, self.cfg, SimulationCase.model_validate(self.data),
                                  plans=self.plans, plan_config=self.plan, approved_reference=reference, **kwargs)

    def test_common_grid_and_no_change(self):
        self.data["members"].reverse()
        self.data["calendars"].append(dict(self.calendar, name="Repeat"))
        report = self.replay()
        ordinary = report.results[0]
        self.assertEqual(ordinary.forecast, report.baseline)
        self.assertEqual(ordinary.vs_no_offers, 0)
        self.assertEqual(report.results[-1].days, self.ref.days)
        self.assertEqual(report.results[-1].vs_reference, 0)
        keys = [(d.day, d.key) for d in ordinary.days]
        self.assertEqual(len(set(keys)), 60)
        for result in report.results:
            self.assertEqual([(d.day, d.key) for d in result.days], keys)

    def test_future_records_excluded(self):
        self.sales = [r for r in self.sales if r["date"] <= self.data["as_of"]]
        self.plans = [p for p in self.plans if p["date"] <= self.data["as_of"]]
        self.assertEqual(self.replay(), self.report)
        self.assertEqual(self.report.training_rows, len(self.sales))
        self.assertEqual(self.report.history_through, date(2026, 3, 31))

    def test_matches_quarterly_forecast(self):
        quarter = backtest_quarters(self.sales, self.cfg, plans=self.plans, plan_config=self.plan,
                                    approved_reference="list_price").quarters[1]
        self.assertEqual(self.report.response, quarter.response)
        event = quarter.series[0].events[0]
        self.assertAlmostEqual(self.ref.direct_change, event.modeled_uplift, places=20)
        self.assertAlmostEqual(sum(d.forecast for d in self.ref.days if d.campaign_id),
                               event.predicted_plan, places=20)

    def test_depth_and_weekday_response(self):
        monday, shallow, deep, short = self.report.results[2:6]
        self.assertLess(shallow.direct_change, self.ref.direct_change)
        self.assertLess(self.ref.direct_change, deep.direct_change)
        self.assertNotIn("unseen_start_or_duration", self.ref.warnings)
        for changed in monday, short:
            self.assertLess(changed.direct_change, self.ref.direct_change)
            self.assertIn("unseen_start_or_duration", changed.warnings)
        self.assertEqual(short.active_days, 2)
        self.assertEqual([d.depth for d in self.ref.days if d.campaign_id], [Decimal(".15")] * 3)

    def test_unsupported_and_unapproved(self):
        unsupported = self.report.results[8]
        self.assertIsNone(unsupported.direct_change)
        self.assertIsNone(unsupported.forecast)
        self.assertEqual(unsupported.issues, {"unsupported_depth": 3})
        report = self.replay(reference=None)
        self.assertEqual(report.response.training_events, 0)
        self.assertEqual(report.results[1].issues, {"no_approved_reference": 3})
        self.assertIsNotNone(report.baseline)
        self.assertIsNone(report.results[1].forecast)
        self.assertTrue(all(r.vs_reference is None for r in report.results))

    def test_no_archived_plans(self):
        report = simulate_calendars(self.sales, self.cfg, self.report.case, approved_reference="list_price")
        self.assertEqual(report.results[1].issues, {"insufficient_training_events": 3})

    def test_assumptions_reconcile(self):
        losses = self.report.results[6]
        self.assertEqual(losses.direct_change, self.ref.direct_change)
        self.assertEqual(losses.adjustment, -180)
        self.assertEqual(losses.vs_reference, -180)
        self.assertEqual(losses.affected_by_role["other_sku"].difference, -120)
        self.assertEqual(losses.affected_by_role["post"].difference, -60)
        self.assertEqual(sum(v.difference for v in losses.affected_by_role.values()), losses.vs_no_offers)
        self.assertEqual(sum(d.adjustment_source == "supplied" for d in losses.days), 5)

    def test_missing_effects_withhold_totals(self):
        unknown = self.report.results[7]
        self.assertEqual(unknown.issues, {"unknown_spillover": 37})
        self.assertEqual(unknown.direct_change, self.ref.direct_change)
        self.assertIsNone(unknown.forecast)
        self.assertIsNone(unknown.vs_reference)
        self.assertFalse(unknown.affected_by_role)
        self.assertTrue(all(d.forecast is None for d in unknown.days if d.adjustment_source == "unknown"))
        self.data["calendars"][6].pop("assume_zero_remaining")
        self.assertEqual(self.replay().results[6].issues, {"unknown_spillover": 32})

    def test_overlap_counts_union_once(self):
        overlap = self.report.results[9]
        self.assertEqual(overlap.overlapping_dates, 9)
        self.assertEqual(sum(v.rows for v in overlap.affected_by_role.values()), 44)
        self.assertAlmostEqual(sum(v.difference for v in overlap.affected_by_role.values()),
                               overlap.vs_no_offers, places=20)
        self.data["calendars"][9]["assume_zero_remaining"] = False
        result = self.replay().results[9]
        self.assertTrue(any(d.campaign_id and d.adjustment_source == "unknown" for d in result.days))

    def test_invalid_offers(self):
        for changes, reason in [({"decision_date": "2026-04-01"}, "decision cutoff"),
                                ({"end": "2026-04-16"}, "replay dates"),
                                ({"end": "2026-04-21"}, "post-period"),
                                ({"sku_id": "X"}, "scope")]:
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, reason):
                self.calendar["offers"] = [dict(self.offer, **changes)]
                self.replay()

    def test_conflicting_ids_and_active_dates(self):
        for identifier, reason in [("S0", "repeat campaign"), ("X", "overlapping offers")]:
            self.calendar["offers"] = [self.offer, dict(self.offer, campaign_id=identifier)]
            with self.assertRaisesRegex(ValueError, reason):
                self.replay()

    def test_adjustments_must_be_unique_and_feasible(self):
        adj = self.data["calendars"][6]["adjustments"][0]
        for adjustments, reason in [([adj, adj], "duplicate"), ([dict(adj, day="2026-04-13")], "scope"),
                                    ([dict(adj, sku_id="D1")], "direct offer"),
                                    ([dict(adj, change=-99999)], "negative demand")]:
            self.calendar["adjustments"] = adjustments
            with self.assertRaisesRegex(ValueError, reason):
                self.replay()

    def test_pack_evidence(self):
        for contents, reason in [(None, "unverified_pack"), (41, "pack_mismatch")]:
            self.data["members"][0]["pack_content"] = contents
            report = self.replay()
            self.assertIsNone(report.baseline)
            self.assertEqual(report.results[1].issues, {reason: 15})
        self.data["members"][0].update(pack_content=40, pack_change_on="2026-04-20")
        result = self.replay().results[1]
        self.assertEqual(result.issues, {"planned_pack_change": 8})
        self.assertIsNone(result.forecast)
        self.assertEqual(result.direct_change, self.ref.direct_change)

    def test_bonus_has_no_price_response(self):
        self.offer.update(company_price_promo=False, bonus_pack_flag=True, company_promo_price=None)
        result = self.replay().results[1]
        self.assertEqual(result.issues, {"unsupported_mechanic": 3})
        self.assertIsNone(result.direct_change)

    def test_scope_and_cutoff(self):
        for changes in [dict(currency="USD"), dict(as_of=self.data["start"]), dict(reference="X"),
                        dict(members=self.data["members"] * 2), dict(calendars=self.data["calendars"] * 2)]:
            self.data = dict(self.source, **changes)
            with self.assertRaises(ValueError):
                self.replay()
        self.data = self.source
        with self.assertRaisesRegex(ValueError, "single as_of"):
            self.replay(settings=DemandSettings(history_before=date(2026, 1, 1)))

    def test_coverage_opt_in(self):
        self.sales = [dict(r, stores="") for r in self.sales]
        self.assertIsNone(self.replay().baseline)
        report = self.replay(settings=DemandSettings(min_reporting_stores=None))
        self.assertEqual(report.baseline, self.report.baseline)
        self.assertIn("Reporting coverage unchecked", report.summary())

    def test_report_roundtrip(self):
        self.assertEqual(SimulationReport.model_validate_json(self.report.model_dump_json()), self.report)
