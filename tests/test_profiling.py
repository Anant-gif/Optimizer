import csv
import json
import subprocess
import sys
import unittest
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from promo_optimizer import Profile, load_config, profile_sellout, validate_rows

ROOT = Path(__file__).resolve().parents[1]


def records(name):
    with (ROOT / f"examples/{name}.csv").open() as stream:
        return list(csv.DictReader(stream))


class Profiling(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = load_config(ROOT / "configs/diapers.yaml")
        cls.rows = records("weekend")
        cls.profile = profile_sellout(cls.rows, cls.cfg)

    def test_weekend_support(self):
        first, second = self.profile.groups
        self.assertEqual((first.retailer_id, second.retailer_id), ("R1", "R2"))
        self.assertEqual(first.active_days_by_weekday,
                         dict(Mon=0, Tue=0, Wed=0, Thu=0, Fri=1, Sat=1, Sun=1))
        self.assertEqual(first.verified_starts_by_weekday,
                         dict(Mon=0, Tue=0, Wed=0, Thu=0, Fri=1, Sat=0, Sun=0))
        event, = first.events
        self.assertEqual((event.campaign_id, event.mechanic, event.active_days),
                         ("C1", "price_cut", 3))
        truncated, inferred = second.events
        self.assertEqual((truncated.campaign_id, truncated.mechanic, truncated.start_status),
                         ("C1", "combined", "first_in_window"))
        self.assertEqual((inferred.campaign_id, inferred.mechanic, inferred.active_days,
                          inferred.start_status), (None, "bonus", 2, "inferred"))
        self.assertEqual(sum(second.verified_starts_by_weekday.values()), 0)

    def test_coverage(self):
        first, second = self.profile.groups
        self.assertEqual((first.observed_days, first.zero_sales_days, first.missing_days,
                          first.unknown_flag_days), (5, 1, 1, 1))
        self.assertEqual((first.store_changes, first.store_comparisons), (1, 3))
        self.assertEqual((second.store_changes, second.store_comparisons,
                          second.missing_store_days), (0, 0, 1))
        self.assertEqual(second.zero_sales_days, 3)
        self.assertIsNone(second.asp)
        self.assertIn("ASP undefined", self.profile.summary())

    def test_totals(self):
        first = self.profile.groups[0]
        self.assertEqual((first.sales_amount, first.sold_quantity, first.volume, first.asp),
                         (20800, 50, 2000, 416))
        cfg = load_config(ROOT / "configs/tissues.yaml")
        profile = profile_sellout(records("tissues"), cfg)
        self.assertEqual(profile.standardized_volume, Decimal("12.5"))
        self.assertEqual(profile.groups[0].asp, 86)
        self.assertEqual((profile.quantity_unit, profile.validation.volume_unit), ("pack", "kg"))

    def test_pack_volume_stays_local(self):
        cfg = self.cfg.model_copy(update={"volume_unit": "pack"})
        rows = [dict(row, pieces=row["packs"]) for row in records("diapers")]
        profile = profile_sellout(rows, cfg)
        self.assertEqual([g.volume for g in profile.groups], [25, 21])
        self.assertIsNone(profile.standardized_volume)

    def test_id_scope_and_repeated_observations(self):
        ordinary, friday, saturday, sunday = self.rows[:4]
        rows = [ordinary, friday, dict(sunday, bonus="1"),
                dict(friday, item="D2"), dict(saturday, item="D2", event="C2")]
        first, second = profile_sellout(rows, self.cfg).groups
        event, = first.events
        self.assertEqual((event.active_days, event.mechanic, event.start_status),
                         (2, "mixed", "verified"))
        self.assertEqual([e.start_status for e in second.events], ["first_in_window", "verified"])
        self.assertEqual(second.verified_starts_by_weekday["Sat"], 1)

    def test_ambiguous_and_missing_boundaries(self):
        ordinary, friday, saturday, sunday = self.rows[:4]
        for previous, status in [(ordinary, "after_gap"), (dict(friday, price_cut="", bonus="0"),
                                                          "uncertain"),
                                 (dict(friday, event=""), "uncertain")]:
            with self.subTest(status=status):
                group, = profile_sellout([previous, saturday, sunday], self.cfg).groups
                self.assertEqual(group.events[-1].start_status, status)
                self.assertFalse(sum(group.verified_starts_by_weekday.values()))

    def test_partial_flags_and_inferred_streaks(self):
        ordinary, friday, saturday, sunday = self.rows[:4]
        rows = [ordinary, dict(friday, event="", bonus=""),
                dict(saturday, price_cut="", bonus="", event="", offer=""),
                dict(sunday, price_cut="", bonus="1", event="", offer=""),
                dict(sunday, date="2026-09-08", event="")]
        group, = profile_sellout(rows, self.cfg).groups
        self.assertEqual(group.unknown_flag_days, 3)
        self.assertEqual(group.days_by_mechanic["bonus_price_unknown"], 1)
        self.assertEqual(sum(group.active_days_by_weekday.values()), 3)
        self.assertEqual([e.mechanic for e in group.events], ["unknown", "unknown", "price_cut"])
        self.assertTrue(all(e.start_status == "inferred" for e in group.events))
        self.assertEqual(group.depth_unavailable["unknown_mechanic"], 1)

    def test_depth_approval_and_limits(self):
        self.assertEqual(self.profile.groups[0].depth_unavailable, {"no_approved_reference": 3})
        self.assertEqual(self.profile.groups[0].depth_days_by_mechanic["price_cut"], {})
        with self.assertRaisesRegex(ValueError, "list_price"):
            profile_sellout(self.rows, self.cfg, approved_reference="regular_price")
        rows = self.rows.copy()
        rows[1] = dict(rows[1], offer="451")
        rows[2] = dict(rows[2], offer="450")
        first, second = profile_sellout(rows, self.cfg, approved_reference="list_price").groups
        self.assertEqual(first.depth_days_by_mechanic["price_cut"],
                         {"under_10_pct": 1, "10_to_under_20_pct": 1, "20_pct_or_more": 1})
        self.assertEqual(second.depth_days_by_mechanic["combined"], {"10_to_under_20_pct": 1})

    def test_missing_depth_inputs(self):
        rows = [dict(self.rows[1], ticket=""), dict(self.rows[2], offer=""),
                dict(self.rows[3], offer="501")]
        group, = profile_sellout(rows, self.cfg, approved_reference="list_price").groups
        self.assertEqual(group.depth_unavailable,
                         dict(missing_list_price=1, missing_promo_price=1, non_discount=1))
        cfg = self.cfg.model_copy(update={"company_price_basis": "unknown"})
        group, = profile_sellout(rows, cfg, approved_reference="list_price").groups
        self.assertEqual(group.depth_unavailable, dict(unknown_price_basis=3))

    def test_validation_and_serialization(self):
        self.assertEqual(self.profile.validation, validate_rows(self.rows, self.cfg))
        data = self.profile.model_dump_json()
        self.assertEqual(profile_sellout(reversed(self.rows), self.cfg).model_dump_json(), data)
        self.assertEqual(Profile.model_validate_json(data), self.profile)
        self.assertEqual(Profile.model_json_schema(),
                         json.loads((ROOT / "schemas/Profile.json").read_text()))

    def test_bad_batch_rejected(self):
        with self.assertRaisesRegex(ValueError, "sellout"):
            profile_sellout(records("plan"), load_config(ROOT / "configs/plan.yaml"))
        for rows, error in [([], "empty input"), (self.rows * 2, "duplicate daily key"),
                            (self.rows + [dict(self.rows[0], amount="bad")], "record 9")]:
            with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                profile_sellout(iter(rows), self.cfg)

    def test_cli(self):
        command = [sys.executable, "-m", "promo_optimizer.cli", "configs/diapers.yaml"]

        def run(path):
            return subprocess.run([*command, path, "--profile", "text"], cwd=ROOT,
                                  capture_output=True, text=True)

        result = run("examples/weekend.csv")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), self.profile.summary())
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.csv"
            contents = (ROOT / "examples/weekend.csv").read_text()
            path.write_text(contents + contents.splitlines()[-1])
            result = run(path)
            self.assertEqual((result.returncode, result.stdout), (1, ""))
            self.assertEqual(json.loads(result.stderr)["errors"], {"duplicate daily key": 1})
            path.write_text(contents + "too,short")
            result = run(path)
            self.assertEqual((result.returncode, result.stdout), (2, ""))
            self.assertIn("truncated CSV", result.stderr)
