import io
import json
import unittest
from datetime import date
from zipfile import ZipFile

import planner
from promo_optimizer import MappingRecipe, ReadinessReport, SimulationCase, preview_readiness
from promo_optimizer.mapping import describe, project
from promo_optimizer.validation import InvalidBatch


class MappingTests(unittest.TestCase):
    def setUp(self):
        self.source = planner.demo().sales.replace(",stores", ",reporting_stores")
        self.settings = dict(country="DEMO", category="diapers", currency="INR", volume_unit="piece",
                             quantity_unit="pack", price_unit="pack", company_price_basis="consumer")

    def recipe(self, source, kind="sellout"):
        return MappingRecipe(dataset=kind, columns=describe(source, kind)["columns"], settings=self.settings)

    def test_suggestions_do_not_identify_treatment_or_reporting(self):
        headers = ("date,SKU,retailer,brand,regular_price calculated,company promo price,sellout_price,"
                   "sellout_quantity,sellout_amount,sellout_volume,billed stores count,promo_flag,margin,channel")
        fields = describe(headers, "sellout")["columns"]
        self.assertNotIn("company_price_promo", fields)
        self.assertNotIn("reporting_stores", fields)
        self.assertNotIn("sellout_price", fields.values())
        self.assertEqual(fields["regular_price"], "regular_price calculated")
        self.assertEqual(fields["sku_id"], "SKU")
        self.assertEqual(fields["sold_quantity"], "sellout_quantity")
        self.assertEqual(fields["company_promo_price"], "company promo price")
        with self.assertRaises(ValueError):
            project(headers, self.recipe(headers))

    def test_ambiguity(self):
        self.assertNotIn("day", describe("date,Day", "sellout")["columns"])
        for text in ["", "date,date", "date,,sku", " sku,date", ",".join(map(str, range(301)))]:
            with self.subTest(text=text[:20]), self.assertRaises(ValueError):
                describe(text, "sellout")

    def test_header_draft_and_full_projection(self):
        header = self.source.splitlines()[0]
        recipe = self.recipe(header)
        with self.assertRaisesRegex(ValueError, "draft"):
            project(header, recipe)
        output = project(self.source, MappingRecipe.model_validate_json(recipe.model_dump_json()))
        self.assertEqual(output["report"]["accepted"], 1336)
        case = SimulationCase.model_validate(output["starter"])
        self.assertEqual(len(case.members), 4)
        self.assertEqual(case.calendars[0].offers, [])
        self.assertTrue(all(m.pack_content is None for m in case.members))
        _, rows, _ = planner._batch(output["mapping"], output["prepared"], "sellout")
        self.assertEqual(len(rows), 1336)

    def test_scope_constants_and_conflicts(self):
        header, row = self.source.splitlines()[:2]
        reduced = "\n".join(x.split(",", 3)[3] for x in [header, row])
        output = project(reduced, self.recipe(reduced))
        self.assertEqual(output["report"]["accepted"], 1)
        with self.assertRaises(InvalidBatch):
            project(self.source.replace("DEMO,", "OTHER,", 1), self.recipe(self.source))
        recipe = self.recipe(self.source)
        recipe.columns.pop("country")
        with self.assertRaisesRegex(ValueError, "existing country"):
            project(self.source, recipe)

    def test_plan_excludes_outcomes(self):
        source = planner.demo().plans
        augmented = "\n".join(row + (",sales_amount" if not i else ",42")
                              for i, row in enumerate(source.splitlines()))
        output = project(augmented, self.recipe(augmented, "plan"))
        self.assertNotIn("sales_amount", output["prepared"])
        self.assertIsNone(output["starter"])
        planner._batch(output["mapping"], output["prepared"], "plan")

    def test_malformed_records(self):
        header, row = self.source.splitlines()[:2]
        for suffix in [",unexpected", ""]:
            data = header + "\n" + (row + suffix if suffix else row.rsplit(",", 1)[0])
            with self.assertRaisesRegex(ValueError, "Malformed CSV"):
                project(data, self.recipe(header))


class ReadinessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = planner.demo()
        cls.report = planner.calculate(cls.data)
        cls.sales, cls.cfg, cls.case, cls.options, _, _ = planner._prepare_run(cls.data)

    def test_counts_reconcile_and_preview_is_independent(self):
        current = ReadinessReport.model_validate(self.report["readiness"])
        self.assertEqual(sum(s.campaigns for s in current.series), current.training_events)
        self.assertEqual(current.training_events, self.report["simulation"]["response"]["training_events"])
        self.assertEqual(current, preview_readiness(self.sales, self.cfg, self.case, self.case.as_of, **self.options))
        earlier = preview_readiness(self.sales, self.cfg, self.case, date(2026, 3, 1), **self.options)
        self.assertLess(earlier.training_events, current.training_events)
        self.assertEqual(self.case.as_of, date(2026, 3, 31))
        self.assertEqual(len(current.series), 4)
        self.assertTrue(all(s.available_days == 15 for s in current.series))

    def test_coverage_and_response_remain_distinct(self):
        case = self.data.model_copy(update=dict(approve_list=False, unchecked_coverage=True))
        view = planner.calculate(case)["readiness"]
        for row in view["series"]:
            self.assertEqual(row["response"], "unavailable")
            self.assertIn("reporting_coverage_unchecked", row["issues"])
            self.assertEqual(row["available_days"], 15)

    def test_invalid_cutoff(self):
        with self.assertRaises(ValueError):
            preview_readiness(self.sales, self.cfg, self.case, self.case.start, **self.options)

    def test_export(self):
        with ZipFile(io.BytesIO(planner.archive(self.data, self.report))) as z:
            self.assertEqual(len(z.read("readiness.csv").splitlines()), 5)
            self.assertEqual(json.loads(z.read("results.json"))["readiness"], self.report["readiness"])
