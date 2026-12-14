import csv
import json
import subprocess
import sys
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from promo_optimizer import CampaignReport, DemandSettings, assess_campaigns, load_config

ROOT = Path(__file__).resolve().parents[1]


def records(name):
    with (ROOT / f"examples/{name}.csv").open() as stream:
        return list(csv.DictReader(stream))


class CampaignTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = load_config(ROOT / "configs/diapers.yaml")
        cls.rows = records("campaigns")
        cls.report = assess_campaigns(cls.rows, cls.cfg)
        cls.group, cls.bonus_only = cls.report.groups

    def first(self, rows, **options):
        return assess_campaigns(rows, self.cfg, settings=DemandSettings(**options)).groups[0]

    def test_whole_event_uses_sum_of_weekday_estimates(self):
        event = self.group.events[0]
        self.assertEqual((event.start_status, event.end_status, event.issues),
                         ("verified", "verified", []))
        self.assertEqual([d.estimate.weekday_median for d in self.group.days[46:49]], [400, 480, 320])
        self.assertEqual((event.observed_volume, event.baseline_volume, event.observed_excess,
                          event.relative_excess), (1800, 1200, 600, Decimal("0.5")))

    def test_bonus_and_conversion(self):
        bonus = self.group.days[58]
        self.assertEqual((bonus.prior_standard_content, bonus.pack_content), (40, 48))
        self.assertEqual(bonus.expected_volume, bonus.volume)
        self.assertEqual(bonus.price_per_volume_unit, 10)
        self.assertEqual(bonus.extra_content_fraction, Decimal("0.2"))
        self.assertIsNone(self.group.events[1].observed_excess)
        self.assertEqual(self.group.days[60].prior_standard_content, 40)
        unresolved = self.bonus_only.days[0]
        self.assertEqual((unresolved.volume, unresolved.expected_volume), (400, 480))
        self.assertIn("volume_mismatch", unresolved.issues)
        self.assertIn("no_standard_pack_reference", unresolved.issues)
        self.assertIsNone(unresolved.extra_content_fraction)
        self.assertIsNone(unresolved.price_per_volume_unit)

    def test_no_extra_contents_or_unverified_pack(self):
        rows = [self.rows[0], dict(self.rows[1], bonus="1"), dict(self.rows[2], contents="")]
        group = self.first(rows)
        self.assertIn("no_extra_content", group.days[1].issues)
        self.assertIn("missing_pack_content", group.days[2].issues)
        self.assertFalse(group.days[2].ordinary_eligible)

    def test_pack_volume_and_tissue_weights(self):
        cfg = self.cfg.model_copy(update={"volume_unit": "pack"})
        rows = [dict(row, pieces=row["packs"]) for row in self.rows[:60]]
        day = assess_campaigns(rows, cfg).groups[0].days[58]
        self.assertIsNone(day.expected_volume)
        self.assertIsNone(day.price_per_volume_unit)
        self.assertIn("bonus_conversion_unavailable", day.issues)
        tissues = assess_campaigns(records("tissues"), load_config(ROOT / "configs/tissues.yaml"))
        ordinary, promo = tissues.groups[0].days
        self.assertEqual((ordinary.expected_volume, promo.expected_volume), (5, Decimal("7.5")))
        self.assertEqual(ordinary.price_per_volume_unit, 190)

    def test_interrupted_and_truncated_campaign(self):
        interrupted = self.first(self.rows[:47] + self.rows[48:51]).events[0]
        self.assertEqual(interrupted.active_days, 2)
        self.assertIn("interrupted_id", interrupted.issues)
        self.assertIsNone(interrupted.observed_excess)
        truncated = self.first(self.rows[:49]).events[0]
        self.assertEqual(truncated.end_status, "last_in_window")
        self.assertIsNone(truncated.baseline_volume)
        missing = self.first(self.rows[:49] + self.rows[50:52]).events[0]
        self.assertEqual(missing.end_status, "before_gap")

    def test_unverified_boundaries_and_inferred_streaks(self):
        rows = self.rows[:50]
        rows[49] = dict(rows[49], bonus="")
        self.assertEqual(self.first(rows).events[0].end_status, "uncertain")
        for i in range(46, 49):
            rows[i] = dict(rows[i], event="")
        event, = self.first(rows).events
        self.assertEqual((event.start_status, event.end_status), ("inferred", "inferred"))
        self.assertIsNone(event.baseline_volume)

    def test_inconsistent_ordinary_boundary(self):
        for i in (45, 49):
            rows = self.rows[:50]
            rows[i] = dict(rows[i], offer="400")
            event, = self.first(rows).events
            self.assertIn("conflicting_boundary", event.issues)
            self.assertIsNone(event.observed_excess)

    def test_revision_and_conflicting_evidence(self):
        self.assertIn("list_price_change", self.group.events[2].issues)
        for opts, issue in [
            (dict(offer="380"), "promo_price_change"),
            (dict(offer=""), "missing_promo_price"),
            (dict(bonus="1"), "outside_straight_discount_pilot"),
            (dict(price_cut=""), "id_without_confirmed_offer"),
            (dict(stores="7"), "reporting_store_change"),
            (dict(stores=""), "missing_reporting_stores"),
            (dict(contents="50", pieces="900"), "standard_pack_change"),
            (dict(pieces="719"), "volume_mismatch"),
        ]:
            with self.subTest(issue=issue):
                rows = self.rows[:50]
                rows[47] = dict(rows[47], **opts)
                event = self.first(rows).events[0]
                self.assertIn(issue, event.issues)
                self.assertIsNone(event.observed_excess)

    def test_current_and_future_outcomes_do_not_train_the_baseline(self):
        rows = self.rows[:50]
        rows[46] = dict(rows[46], packs="150", pieces="6000", amount="60000")
        rows[47] = dict(rows[47], amount="1")
        rows[49] = dict(rows[49], amount="15000")
        group = self.first(rows)
        self.assertEqual(group.events[0].baseline_volume, 1200)
        self.assertEqual(group.events[0].observed_volume, 7200)
        self.assertEqual(group.days[46].estimate, self.group.days[46].estimate)
        self.assertEqual(group.days[48].estimate.last_ordinary, date(2026, 2, 19))

    def test_fixed_history_and_cutoff_inside_event(self):
        cutoff = date(2026, 2, 16)
        rows = self.rows[:50]
        rows[43] = dict(rows[43], packs="100", pieces="4000", amount="45000")
        group = self.first(rows, history_before=cutoff)
        self.assertEqual(group.ordinary_test_days, 4)
        self.assertEqual(group.days[48].estimate.last_ordinary, date(2026, 2, 15))
        self.assertEqual(group.events[0].baseline_volume, 1200)
        partial = self.first(rows, history_before=date(2026, 2, 21)).events[0]
        self.assertIn("starts_before_cutoff", partial.issues)
        self.assertIsNone(partial.baseline_volume)

    def test_post_offer_exclusion_and_recent_campaign(self):
        self.assertTrue(all("post_offer_window" in d.issues for d in self.group.days[49:56]))
        self.assertTrue(self.group.days[56].ordinary_eligible)
        rows = self.rows[:55]
        rows[52] = dict(rows[52], event="new", price_cut="1", offer="410")
        self.assertIn("recent_offer", self.first(rows).events[1].issues)
        self.assertFalse(self.first(rows, post_days=0).events[1].issues)

    def test_unknown_flags_and_zero_sales(self):
        rows = [dict(row, packs="0", pieces="0", amount="0") for row in self.rows[:46]]
        rows[2] = dict(rows[2], price_cut="")
        group = self.first(rows + self.rows[46:50])
        self.assertFalse(group.days[2].ordinary_eligible)
        self.assertTrue(group.days[0].ordinary_eligible)
        self.assertEqual(group.weekday_score.mae, 0)
        self.assertIsNone(group.weekday_score.wape)
        event, = group.events
        self.assertEqual((event.baseline_volume, event.observed_excess), (0, 1800))
        self.assertIsNone(event.relative_excess)

    def test_optional_reporting_and_sparse_support(self):
        rows = [dict(row, stores="") for row in self.rows[:50]]
        self.assertIsNone(self.first(rows).events[0].baseline_volume)
        group = self.first(rows, min_reporting_stores=None)
        self.assertEqual(group.events[0].baseline_volume, 1200)
        rows[47] = dict(rows[47], stores="0", amount="0", packs="0", pieces="0")
        self.assertIn("no_reporting_stores", self.first(rows, min_reporting_stores=None).events[0].issues)
        short = self.first(self.rows[23:50]).events[0]
        self.assertIn("insufficient_weekday_history", short.issues)

    def test_calendar_age_and_pack_reset(self):
        days = self.first(self.rows[:2] + self.rows[59:61], post_days=0).days
        self.assertEqual(days[2].estimate.ordinary_days, 0)
        rows = self.rows[:40]
        rows[-1] = dict(rows[-1], contents="50", pieces=str(int(rows[-1]["packs"]) * 50))
        self.assertEqual(self.first(rows).days[-1].estimate.ordinary_days, 0)

    def test_score_units_and_sign(self):
        group = self.group
        self.assertEqual(group.matched_days, 21)
        self.assertEqual(group.weekday_score.mae, Decimal(40) / 21)
        self.assertEqual(group.weekday_score.bias, -group.weekday_score.mae)
        self.assertEqual(group.ordinary_score.matched_mae, Decimal(760) / 21)
        total = sum(d.volume for d in group.days if d.ordinary_eligible
                    and d.estimate.weekday_median is not None)
        self.assertEqual(group.weekday_score.wape, Decimal(40) / total)

    def test_failures_and_scope(self):
        for settings in [dict(post_days=-1), dict(min_weekdays=True), dict(lookback_days=0)]:
            with self.assertRaises(ValueError):
                DemandSettings(**settings)
        for bad in [[], self.rows * 2, [dict(self.rows[0], amount="-1")]]:
            with self.assertRaises(ValueError):
                assess_campaigns(bad, self.cfg)
        with self.assertRaises(ValueError):
            assess_campaigns([], load_config(ROOT / "configs/plan.yaml"))
        rows = self.rows[:50] + [dict(row, chain="R2") for row in self.rows[46:49]]
        a, b = assess_campaigns(rows, self.cfg).groups
        self.assertEqual(a.events[0].baseline_volume, 1200)
        self.assertIsNone(b.events[0].baseline_volume)

    def test_determinism_cli_and_schema(self):
        self.assertEqual(assess_campaigns(reversed(self.rows), self.cfg).model_dump_json(),
                         self.report.model_dump_json())
        self.assertEqual(CampaignReport.model_json_schema(),
                         json.loads((ROOT / "schemas/CampaignReport.json").read_text()))
        command = [sys.executable, "-m", "promo_optimizer.cli", "configs/diapers.yaml",
                   "examples/campaigns.csv", "--campaigns", "json"]
        result = subprocess.run(command, cwd=ROOT, check=True, capture_output=True)
        self.assertEqual(CampaignReport.model_validate_json(result.stdout), self.report)
