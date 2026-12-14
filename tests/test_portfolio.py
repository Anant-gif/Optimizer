import json
import unittest
from decimal import Decimal
from pathlib import Path

from promo_optimizer import PortfolioCase, PortfolioReport, compare_portfolio

ROOT = Path(__file__).resolve().parents[1]


class PortfolioTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((ROOT / "examples/portfolio.json").read_text())

    def report(self):
        return compare_portfolio(PortfolioCase.model_validate(self.data))

    def test_example_and_reconciliation(self):
        report = self.report()
        self.assertEqual((report.total.with_plan, report.total.without_plan), (6230, 6000))
        self.assertEqual(report.total.relative_difference, Decimal(230) / 6000)
        self.assertEqual({k: v.difference for k, v in report.by_role.items()},
                         dict(direct=500, other_sku=-100, other_retailer=-50, post=-120))
        self.assertEqual(sum(m.volume.difference for m in report.by_member), 230)
        self.assertEqual(sum(d.difference for d in report.days), 230)
        self.assertEqual(report.total.rows, 12)

    def test_overlap_and_order(self):
        self.data["offers"].append(dict(self.data["offers"][1], sku_id="D2", campaign_id="P02"))
        report = self.report()
        self.assertEqual((report.campaigns, report.overlapping_dates), (2, 3))
        self.assertEqual(report.total.difference, 230)
        self.assertEqual(report.by_role["direct"].rows, 3)
        self.assertEqual(report.by_role["overlap"].rows, 1)
        self.assertEqual(report.by_role["post"].rows, 6)
        self.assertEqual(sum(d.rows for d in report.by_role.values()), 12)
        for name in ("members", "offers", "forecasts"):
            self.data[name].reverse()
        self.assertEqual(report.model_dump_json(), self.report().model_dump_json())

    def test_zero_baseline(self):
        for row in self.data["forecasts"]:
            row["without_plan"] = 0
        report = self.report()
        self.assertIsNone(report.total.relative_difference)
        self.assertEqual(report.total.difference, 6230)

    def test_reject_scope_errors(self):
        for field in ("members", "forecasts", "offers"):
            duplicate = self.data[field][0]
            self.data[field].append(duplicate)
            with self.assertRaisesRegex(ValueError, "duplicate"):
                self.report()
            self.data[field].pop()
        self.data["forecasts"].pop()
        with self.assertRaisesRegex(ValueError, "missing portfolio"):
            self.report()

    def test_invalid_forecasts(self):
        for change in [dict(volume_unit="kg"), dict(day="2026-04-21"),
                       dict(retailer_id="outside"), dict(with_plan="-1"),
                       dict(without_plan=None), dict(actual_volume=50)]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                rows = self.data["forecasts"]
                invalid = self.data | {"forecasts": rows[:-1] + [rows[-1] | change]}
                compare_portfolio(PortfolioCase.model_validate(invalid))
        for row in self.data["forecasts"]:
            row["volume_unit"] = "pack"
        with self.assertRaisesRegex(ValueError, "physical unit"):
            self.report()

    def test_offer_ambiguity(self):
        for change in [dict(currency="USD"), dict(day="2026-04-19"), dict(campaign_id=None),
                       dict(decision_date="2026-04-01"), dict(retailer_id="R3"),
                       dict(company_price_promo=False, company_promo_price=None)]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                a, b = self.data["offers"]
                invalid = self.data | {"offers": [a, b | change]}
                compare_portfolio(PortfolioCase.model_validate(invalid))

    def test_decimal_tissue_volume_and_no_post_period(self):
        for offer in self.data["offers"]:
            offer["category"] = "tissues"
        self.data["post_days"] = 0
        self.data["forecasts"] = self.data["forecasts"][:6]
        for row in self.data["forecasts"]:
            row.update(volume_unit="kg", with_plan="1.25", without_plan="1.10")
        report = self.report()
        self.assertNotIn("post", report.by_role)
        self.assertEqual(report.total.difference, Decimal("0.90"))

    def test_schemas(self):
        report = self.report()
        self.assertEqual(PortfolioReport.model_validate_json(report.model_dump_json()), report)
        for model in (PortfolioCase, PortfolioReport):
            path = ROOT / "schemas" / f"{model.__name__}.json"
            self.assertEqual(model.model_json_schema(), json.loads(path.read_text()))
