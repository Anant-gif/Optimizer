import csv
import importlib.util
import json
import unittest
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scripts.historical_pilot import Settings, demo_files, inspect, run, save, summary
from scripts.producer_example import write_example


class HistoryPilotTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.folder = self.root / "diapers"
        write_example(self.folder)
        self.settings = self.folder / "pilot.json"
        self.sample = dict(retailer="R1", sku="D1", campaign="C01", dashboard=[77, 33880, 3080])
        self.configure()

    def configure(self, approve=True):
        self.settings.write_text(json.dumps(dict(approve_list=approve, sample=self.sample)))

    def change(self, filename, update):
        path = self.folder / filename
        with path.open(newline="") as stream:
            rows = list(csv.DictReader(stream))
        update(rows)
        with path.open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)

    def test_no_training_by_default_and_missing_category(self):
        with patch("scripts.historical_pilot._fit_quarters", side_effect=AssertionError):
            results = run(self.root)
        r = results["diapers"]
        self.assertEqual(r["pending"], [])
        self.assertTrue(results["tissues"]["pending"])
        self.assertEqual(r["comparison"], "not requested")
        self.assertEqual(r["sample"]["dashboard"], "match")
        self.assertEqual(r["sample"]["sellout_price"], 440)
        self.assertEqual(r["sample"]["observed_excess"], 600)
        self.assertEqual(r["sample"]["archive"], "match")
        self.assertNotIn("C01", summary("Local files", results))
        output = self.root / "report"
        save(output, "Local files", results)
        self.assertFalse((output / "quarterly.csv").exists())
        with self.assertRaises(FileExistsError):
            save(output, "Local files", results)

    def test_missing_settings_ignore_planner_approval(self):
        self.settings.unlink()
        r = inspect(self.folder, "diapers", True)
        self.assertFalse(r["approved_list"])
        self.assertEqual(r["sample"]["campaign"], "C01")
        self.assertIn("Dashboard totals pending", r["pending"])
        self.assertNotIn("benchmark", r)
        self.assertEqual(r["comparison"], "awaiting reconciliation")

    def test_mismatch_or_late_archive_withholds_fit(self):
        self.sample["dashboard"][2] = "3080.0001"
        self.configure()
        r = inspect(self.folder, "diapers", True)
        self.assertEqual(r["sample"]["differences"]["volume"], Decimal("-0.0001"))
        self.assertIn("Dashboard totals difference", r["pending"])
        self.assertNotIn("benchmark", r)
        self.sample["dashboard"][2] = 3080
        self.configure()
        self.change("sales.csv", lambda rows: next(r for r in rows if r["campaign_id"] == "C01")
                    .update(decision_date="2026-01-01"))
        r = inspect(self.folder, "diapers", True)
        self.assertEqual(r["sample"]["archive"], "review")
        self.assertIn("Archive review", r["pending"])
        self.assertNotIn("benchmark", r)

    def test_duplicate_rows_and_bad_settings(self):
        self.change("sales.csv", lambda rows: rows.append(rows[0]))
        result = run(self.root)["diapers"]
        self.assertEqual(result["errors"], {"duplicate daily key": 1})
        with self.assertRaisesRegex(ValueError, "category"):
            inspect(self.folder, "tissues")
        for settings in [dict(approve_list="true"), dict(sample=dict(self.sample, dashboard=[1, 2])),
                         dict(sample=dict(self.sample, dashboard=[True, 1, 2])),
                         dict(sample=dict(self.sample, dashboard=["NaN", 1, 2]))]:
            with self.assertRaises(ValueError):
                Settings.model_validate(settings)

    def test_missing_and_zero_days_remain_distinct(self):
        def change(rows):
            rows.pop(5)
            rows[6].update(sellout_quantity=0, sellout_volume=0, sellout_amount=0)
            next(r for r in rows if r["campaign_id"] == "C01").update(reporting_stores="")
        self.change("sales.csv", change)
        r = inspect(self.folder, "diapers", True)
        self.assertEqual(r["missing_days_within_series"], 1)
        self.assertEqual(r["observed_zero_days"], 1)
        self.assertIn("missing_reporting_stores", r["sample"]["issues"])
        self.assertNotIn("benchmark", r)

    def test_missing_backend_keeps_reconciliation(self):
        with patch.dict("sys.modules", {"catboost": None}):
            result = inspect(self.folder, "diapers", True)
        self.assertEqual(result["sample"]["archive"], "match")
        self.assertEqual(result["comparison"], "unavailable")
        self.assertIn("optional model", result["pending"][0])

    @unittest.skipUnless(importlib.util.find_spec("catboost"), "Install the optional ml dependency")
    def test_independent_comparisons(self):
        root = self.root / "pair"
        demo_files(root)
        (root / "diapers" / "pilot.json").unlink()
        results = run(root, True)
        self.assertNotIn("benchmark", results["diapers"])
        r = results["tissues"]
        self.assertEqual(r["pending"], [])
        self.assertEqual(r["benchmark"]["shared_events"], 64)
        self.assertEqual(r["sample"]["totals"]["volume"], Decimal("17.50"))
        self.assertEqual(len(r["ordinary_days"]), 9)
        self.assertEqual(r["benchmark"]["quarters"][0]["training_events"], 0)
        save(self.root / "out", "Local files", results)
        with (self.root / "out" / "quarterly.csv").open(encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 27)
        with (self.root / "out" / "baselines.csv").open(encoding="utf-8-sig") as f:
            scores = list(csv.DictReader(f))
        self.assertEqual(len(scores), 18)
        self.assertEqual({s["Method"] for s in scores}, {"pooled", "recent"})
        for pooled, recent in zip(scores[::2], scores[1::2], strict=True):
            self.assertEqual(pooled["Shared days"], recent["Shared days"])
            self.assertLessEqual(int(recent["Recent fallback days"]), int(recent["Shared days"]))
        self.assertEqual({(r["Category"], r["Source"]) for r in rows}, {("tissues", "Local files")})
