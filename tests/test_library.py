import csv
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from promo_optimizer import (Config, Plan, Report, Sellout, load_config,
                             parse_row, validate_csv, validate_rows)

ROOT = Path(__file__).resolve().parents[1]


def sample(name):
    cfg = load_config(ROOT / f"configs/{name}.yaml")
    with (ROOT / f"examples/{name}.csv").open() as f:
        return cfg, list(csv.DictReader(f))


class Contracts(unittest.TestCase):
    def setUp(self):
        self.cfg, self.rows = sample("diapers")

    def test_examples(self):
        for name in ["diapers", "tissues", "plan"]:
            cfg, rows = sample(name)
            report = validate_csv(ROOT / f"examples/{name}.csv", cfg)
            self.assertFalse(report.errors)
            self.assertEqual(report.accepted, len(rows))
            self.assertEqual(Report.model_validate_json(report.model_dump_json()), report)

    def test_flags(self):
        self.assertEqual([parse_row(r, self.cfg).mechanic for r in self.rows],
                         ["no_company_offer", "price_cut", "bonus", "combined", "unknown"])

    def test_asp(self):
        cfg, rows = sample("tissues")
        row = parse_row(rows[0], cfg)
        self.assertEqual((row.asp, row.volume), (95, 5))
        self.assertIsNone(parse_row(self.rows[-1], self.cfg).asp)

    def test_errors(self):
        for change in [dict(amount="nan"), dict(packs="0"), dict(pieces="-1"),
                       dict(pieces="0.2"), dict(date="2026-02-30"), dict(chain=" "),
                       dict(market="other"), dict(ccy="EUR"), dict(family="tissues"),
                       dict(bonus="maybe"), dict(stores="0"), dict(ticket="0")]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                parse_row(self.rows[0] | change, self.cfg)

    def test_duplicates(self):
        report = validate_rows(self.rows * 2, self.cfg)
        self.assertEqual((report.accepted, report.rejected), (5, 5))

    def test_grain(self):
        row = self.rows[0]
        self.assertEqual(validate_rows([row, row | {"chain":"R2"}], self.cfg).accepted, 2)

    def test_empty(self):
        self.assertTrue(validate_rows([], self.cfg).errors)

    def test_unknown_is_preserved(self):
        row = parse_row(self.rows[0] | {"bonus":""}, self.cfg)
        self.assertIsNone(row.bonus_pack_flag)
        self.assertEqual(row.mechanic, "unknown")

    def test_plan(self):
        cfg, rows = sample("plan")
        for change in [dict(amount="500"), dict(offer=""), dict(price_cut=""),
                       dict(bonus=""), dict(planned_on="2027-02-01")]:
            with self.assertRaises(ValueError):
                parse_row(rows[0] | change, cfg)

    def test_config(self):
        raw = self.cfg.model_dump()
        for change in [dict(volume_unit="kg"), dict(contract_version="2"),
                       dict(columns={}), dict(typo="bad"),
                       dict(columns=raw["columns"] | {"volume":"packs"})]:
            with self.assertRaises(ValueError):
                Config.model_validate(raw | change)

    def test_bad_headers(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.csv"
            for content in ["bad,bad", "market,ccy", ",".join(self.rows[0])+"\nDEMO"]:
                path.write_text(content)
                with self.assertRaises(ValueError):
                    validate_csv(path, self.cfg)

    def test_yaml_duplicates(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.yaml"
            path.write_text("country: x\ncountry: y")
            with self.assertRaisesRegex(ValueError, "duplicate YAML"):
                load_config(path)

    def test_schema_versions(self):
        for model in [Config, Sellout, Plan, Report]:
            self.assertEqual(model.model_json_schema(),
                             json.loads((ROOT / f"schemas/{model.__name__}.json").read_text()))
