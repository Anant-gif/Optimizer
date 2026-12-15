import csv
import unittest
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.check_pilot import check_pilot
from scripts.producer_example import write_example


class PilotTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "sample"
        write_example(self.folder)

    def change(self, filename, **updates):
        path = self.folder / filename
        with path.open(newline="") as stream:
            rows = list(csv.DictReader(stream))
        row = next(r for r in rows if r["campaign_id"] == "C01")
        row.update(updates)
        with path.open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)

    def review(self, *totals):
        return check_pilot(self.folder, "R1", "D1", "C01", list(map(Decimal, totals)) or None)

    def test_reconciles_actuals_and_compares_dashboard(self):
        report = self.review(77, 33880, 3080)
        self.assertIn("Archive matches", report)
        self.assertEqual(report.count("| match"), 3)
        self.assertIn("Sellout price (INR/pack) | 440.00", report)
        self.assertEqual(report.count("10.20%"), 3)
        self.assertIn("500.00 | 450.00 | 490.00 | 440.00", report)
        self.assertIn("2025-12-18", report)
        self.assertIn("Observed excess (piece) | 600.00 (24.19%)", report)
        self.assertIn("difference -40", self.review(77, 33880, 3120))
        with self.assertRaisesRegex(ValueError, "nonnegative"):
            self.review(77, "NaN", 3080)

    def test_execution_only_and_weighted_price(self):
        for path in list(self.folder.iterdir()):
            if path.name not in ("sales.csv", "series.json"):
                path.unlink()
        path = self.folder / "sales.csv"
        with path.open(newline="") as stream:
            rows = list(csv.DictReader(stream))
        with path.open("w", newline="") as stream:
            columns = [k for k in rows[0] if not k.startswith("planned_") and k != "decision_date"]
            writer = csv.DictWriter(stream, fieldnames=columns, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
        self.change("sales.csv", sellout_amount=11770, regular_price="")
        report = self.review()
        self.assertIn("Archive unavailable", report)
        self.assertIn("Dashboard totals not supplied", report)
        self.assertIn("Sellout price (INR/pack) | 450.00", report)
        self.assertIn("1000 | 1000 | 8 | unavailable", report)

    def test_unknown_reporting_and_conversion_prevent_excess(self):
        self.change("sales.csv", reporting_stores="", sellout_volume=999)
        report = self.review()
        self.assertIn("1000 | 999 | unknown", report)
        self.assertIn("missing_reporting_stores", report)
        self.assertIn("volume_mismatch", report)
        self.assertNotIn("Observed excess", report)

    def test_detached_or_late_archive(self):
        self.change("sales.csv", decision_date="2026-01-01", planned_company_promo_price=445)
        report = self.review()
        self.assertIn("company_promo_price differs", report)
        self.assertIn("quarterly cutoff", report)
        self.assertNotIn("Archive matches", report)
        self.change("sales.csv", planned_campaign_id="X")
        self.assertIn("1 observed only", self.review())
        (self.folder / "plan.yaml").write_text("unexpected: mapping")
        with self.assertRaisesRegex(ValueError, "legacy YAML"):
            self.review()

    def test_unknown_company_flags_cannot_be_replaced_by_retail_discount(self):
        with self.assertRaisesRegex(ValueError, "No confirmed"):
            check_pilot(self.folder, "R2", "D1", "C01")
        self.change("sales.csv", company_price_promo="")
        self.assertIn("Weekday comparison withheld", self.review())
