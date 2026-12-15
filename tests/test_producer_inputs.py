import csv
import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import planner
from business_app import build_workspace, html_bytes
from promo_optimizer import SeriesSpec, producer_config
from promo_optimizer.inputs import prepared
from promo_optimizer.validation import InvalidBatch
from scripts.producer_example import write_example


class ProducerInputs(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name) / "case"
        write_example(self.root)
        self.scope = self.root / "series.json"

    def test_one_scope_for_both_inputs_and_cli(self):
        self.assertFalse(list(self.root.glob("*.yaml")))
        schema = Path(__file__).resolve().parents[1] / "schemas/SeriesSpec.json"
        self.assertEqual(SeriesSpec.model_json_schema(), json.loads(schema.read_text()))
        templates = schema.parents[1] / "examples/producer"
        self.assertEqual(json.loads((templates / "series.json").read_text()), json.loads(self.scope.read_text()))
        for name in ("sales.csv", "plans.csv"):
            self.assertEqual((templates / name).read_text().splitlines(),
                             (self.root / name).read_text().splitlines()[:1])
        case = prepared(self.root)
        self.assertEqual(case.sales_mapping.columns["volume"], "sellout_volume")
        self.assertEqual(case.plan_mapping.columns["day"], "date")
        report = subprocess.run([sys.executable, "-m", "promo_optimizer.cli", self.scope, self.root / "sales.csv",
                                 "--simulate", self.root / "simulation.json", "--plans", self.scope,
                                 self.root / "plans.csv", "--approved-reference", "list_price",
                                 "--economics", self.root / "economics.json", "--json"],
                                capture_output=True, check=True)
        self.assertEqual(json.loads(report.stdout), planner.calculate(case)["economics"])

    def test_outcomes_forbidden_in_archived_plans(self):
        path = self.root / "plans.csv"
        path.write_text("\n".join(line + ",sellout_quantity" for line in path.read_text().splitlines()))
        with self.assertRaisesRegex(ValueError, "only mapped plan"):
            prepared(self.root).model_inputs()

    def test_billed_stores_never_substitute_for_reporting(self):
        path = self.root / "sales.csv"
        path.write_text(path.read_text().replace("reporting_stores", "billed_stores"))
        data = prepared(self.root)
        self.assertNotIn("reporting_stores", data.sales_mapping.columns)
        self.assertIsNone(planner.calculate(data)["simulation"]["baseline"])

    def test_private_extras_are_ignored_and_source_is_unchanged(self):
        expected = html_bytes(build_workspace(prepared(self.root)))
        path = self.root / "sales.csv"
        lines = path.read_text().splitlines()
        lines[0] += ",consumer_discount,comments"
        lines[1:] = [line + ",0.99,PRIVATE_EXTRA" for line in lines[1:]]
        path.write_text("\n".join(lines))
        original = path.read_bytes()
        page = html_bytes(build_workspace(prepared(self.root)))
        self.assertEqual(page, expected)
        self.assertEqual(path.read_bytes(), original)
        self.assertNotIn(b"PRIVATE_EXTRA", page)

    def test_bad_scope_or_substituted_flag_fails(self):
        spec = json.loads(self.scope.read_text())
        self.scope.write_text(json.dumps(dict(spec, volume_unit="kg")))
        with self.assertRaisesRegex(ValueError, "volume unit incompatible"):
            producer_config(self.root, "sellout")
        self.scope.write_text(json.dumps(spec))
        path = self.root / "sales.csv"
        path.write_text(path.read_text().replace("company_price_promo", "promo_flag"))
        with self.assertRaisesRegex(ValueError, "company_price_promo"):
            prepared(self.root).model_inputs()

    def test_no_planner_settings_means_no_price_approval(self):
        (self.root / "manifest.json").unlink()
        data = prepared(self.root)
        self.assertFalse(data.approve_list)
        self.assertFalse(data.unchecked_coverage)
        self.assertEqual(planner.calculate(data)["economics"]["best_calendars"], [])

    def test_duplicate_keys_still_rejected(self):
        path = self.root / "sales.csv"
        with path.open(newline="") as f:
            rows = list(csv.reader(f))
        with path.open("a", newline="") as f:
            csv.writer(f).writerow(rows[1])
        with self.assertRaises(InvalidBatch):
            build_workspace(prepared(self.root))
