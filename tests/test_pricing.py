import csv
import json
import subprocess
import sys
import unittest
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from promo_optimizer import PriceReport, benchmark_prices, load_config

ROOT = Path(__file__).resolve().parents[1]


class PriceBenchmarks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = load_config(ROOT / "configs/diapers.yaml")
        with (ROOT / "examples/prices.csv").open() as stream:
            cls.rows = list(csv.DictReader(stream))
        cls.report = benchmark_prices(cls.rows, cls.cfg, approved_reference="list_price")
        cls.group, = cls.report.groups

    def row(self, offset, price=100, **changes):
        day = date(2026, 1, 1) + timedelta(days=offset)
        return dict(self.rows[0], date=str(day), amount=str(Decimal(price) * 10)) | changes

    def group_for(self, rows, **kwargs):
        group, = benchmark_prices(rows, self.cfg, **kwargs).groups
        return group

    def test_minimum_and_statistics(self):
        rows = [self.row(i, i+1) for i in range(15)]
        rows[0].update(packs="1000", amount="1000", pieces="40000")
        days = self.group_for(rows).days
        early = days[13].windows["56d"]
        self.assertEqual((early.eligible_days, early.reason, early.estimates),
                         (13, "insufficient_history", {}))
        window = days[14].windows["56d"]
        self.assertEqual(window.last_eligible, date(2026, 1, 14))
        self.assertEqual(window.estimates, dict(median=Decimal("7.5"), p90=13,
                                               top_10pct_mean=Decimal("13.5"), rounded_mode=1))

    def test_calendar_windows_and_month_end(self):
        rows = [self.row(i) for i in [0, 6, 34, 62, 90]]
        windows = self.group_for(rows, min_days=1).days[-1].windows
        self.assertEqual({k: v.eligible_days for k, v in windows.items()},
                         {"28d": 1, "56d": 2, "84d": 3, "3mo": 4})
        # 31 May rolls back to 29 February in a leap year.
        dates = ["2024-02-28", "2024-02-29", "2024-05-31"]
        days = self.group_for([self.row(0, date=d) for d in dates], min_days=1).days
        self.assertEqual(days[-1].windows["3mo"].eligible_days, 1)
        self.assertIsNone(days[-1].windows["84d"].last_eligible)

    def test_exclusions_and_missing_coverage(self):
        rows = [self.row(0, 70), self.row(1, price_cut="1"), self.row(2, bonus="1"),
                self.row(3, bonus=""), self.row(4, 0, pieces="0", packs="0"),
                self.row(5, 0), self.row(6, offer="300"), self.row(7, stores=""),
                self.row(8, stores="1"), self.row(9)]
        days = self.group_for(rows, min_days=1, min_reporting_stores=2).days
        self.assertEqual([d.exclusion for d in days],
                         [None, "price_cut", "bonus", "unknown", "no_positive_sales",
                          "no_positive_sales", "conflicting_promo_price",
                          "missing_reporting_stores", "low_reporting_stores", None])
        self.assertEqual(days[-1].windows["56d"].estimates["median"], 70)
        self.assertIsNone(days[2].consumer_discount)
        self.assertIsNone(days[4].discount_vs_list)
        self.assertIsNone(days[5].consumer_discount)
        unchecked = self.group_for(rows, min_reporting_stores=None)
        self.assertEqual(unchecked.ordinary_days, 4)

    def test_no_current_or_future_sales_in_history(self):
        rows = self.rows[:20]
        altered = rows[:14] + [dict(r, amount="99999", usual="50", ticket="75") for r in rows[14:]]
        a = self.group_for(rows).days
        b = self.group_for(altered).days
        self.assertEqual(a[:14], b[:14])
        self.assertEqual(a[14].windows, b[14].windows)
        self.assertNotEqual(a[15].windows, b[15].windows)

    def test_cutoff_freezes_input_and_scores_only_later_days(self):
        cutoff = date(2026, 1, 15)
        rows = [self.row(i, 100 if i < 14 else 200) for i in range(20)]
        group = self.group_for(rows, history_before=cutoff)
        window = group.days[-1].windows["56d"]
        self.assertEqual((window.eligible_days, window.estimates["median"]), (14, 100))
        self.assertEqual(group.ordinary_days, 6)
        score = group.scores["median_56d"]
        self.assertEqual((score.scored_days, score.bias, score.mae), (6, -100, 100))
        rows.append(self.row(80))
        aged = self.group_for(rows, history_before=cutoff).days[-1]
        self.assertEqual(aged.windows["56d"].reason, "insufficient_history")

    def test_groups_sorting_and_isolation(self):
        rows = [self.row(0, 30), self.row(1), self.row(0, 40, chain="R2"),
                self.row(1, chain="R2"), self.row(1, item="D2")]
        report = benchmark_prices(iter(rows), self.cfg, min_days=1)
        self.assertEqual(report.model_dump_json(),
                         benchmark_prices(reversed(rows), self.cfg, min_days=1).model_dump_json())
        a, b, c = report.groups
        self.assertEqual(a.days[-1].windows["56d"].estimates["median"], 30)
        self.assertFalse(b.days[-1].windows["56d"].estimates)
        self.assertEqual(c.days[-1].windows["56d"].estimates["median"], 40)

    def test_discount_bases_and_approval(self):
        day = self.group.days[75]
        self.assertEqual((day.asp, day.regular_price, day.list_price, day.company_promo_price),
                         (400, 480, 500, 425))
        self.assertEqual(day.company_discount, Decimal("0.15"))
        self.assertEqual(day.consumer_discount, Decimal(1) / 6)
        self.assertEqual(day.discount_vs_list, Decimal("0.20"))
        no_approval = self.group_for([self.rows[75]]).days[0]
        self.assertIsNone(no_approval.company_discount)
        self.assertEqual(no_approval.company_discount_unavailable, "no_approved_reference")
        missing = dict(self.rows[75], ticket="", usual="")
        blank = self.group_for([missing], approved_reference="list_price").days[0]
        self.assertIsNone(blank.discount_vs_list)
        self.assertIsNone(blank.consumer_discount)
        self.assertEqual(blank.company_discount_unavailable, "missing_list_price")

    def test_resets(self):
        rows = [self.row(0), self.row(1, bonus="1", contents="48"),
                self.row(2, ticket="550"), self.row(3, contents="50", ticket="550")]
        days = self.group_for(rows, min_days=1).days
        self.assertEqual(days[2].windows["56d"].eligible_days, 1)
        self.assertEqual(days[3].reset, "standard_pack_change")
        self.assertEqual(days[3].windows["56d"].eligible_days, 0)
        revised = self.group_for(rows, min_days=1, reset_on_list_change=True).days[2]
        self.assertEqual(revised.reset, "verified_list_change")
        self.assertEqual(revised.windows["56d"].eligible_days, 0)

    def test_cutoff_never_compares_different_standard_packs(self):
        group = self.group_for([self.row(0), self.row(1, contents="60"), self.row(2, contents="60")],
                               min_days=1, history_before=date(2026, 1, 2))
        self.assertEqual(group.days[1].reset, "standard_pack_change")
        self.assertEqual(group.scores["median_56d"].scored_days, 0)

    def test_revision_and_stability(self):
        revision, = self.group.revisions
        self.assertEqual(revision.day, date(2026, 4, 1))
        lags = revision.days_to_half_change
        self.assertEqual((lags["ordinary_asp"], lags["regular_price"], lags["median_56d"]),
                         (0, 8, 27))
        score = self.group.scores["median_56d"]
        self.assertEqual((score.campaign_pairs, score.mean_campaign_change), (2, 0))
        self.assertEqual((self.group.ordinary_days, self.group.matched_days), (126, 112))

    def test_falling_list_price_and_gap(self):
        rows = [self.row(0, 500), self.row(1, 475, ticket="450"),
                self.row(3, 440, ticket="450", usual="430")]
        rev, = self.group_for(rows).revisions
        self.assertEqual(rev.observed_through, date(2026, 1, 2))
        self.assertEqual(rev.days_to_half_change["ordinary_asp"], 0)
        self.assertIsNone(rev.days_to_half_change["regular_price"])

    def test_common_support_and_sparse_errors(self):
        rows = [self.row(0, 80, usual="80"), self.row(1, 90, usual="95"),
                self.row(2, 110, usual="", ticket="")]
        group = self.group_for(rows, min_days=1)
        score = group.scores["median_56d"]
        self.assertEqual((score.scored_days, score.mae, score.matched_mae),
                         (2, Decimal("17.5"), 10))
        self.assertEqual(group.scores["regular_price"].matched_mae, 5)
        self.assertEqual((score.regular_pairs, score.mean_gap_to_regular), (1, 15))
        sparse = self.group_for(rows).scores["median_56d"]
        self.assertIsNone(sparse.mae)
        self.assertIsNone(sparse.matched_mae)

    def test_invalid_input(self):
        for rows in [[], self.rows[:1] * 2, [self.row(0, amount="nan")]]:
            with self.assertRaises(ValueError):
                benchmark_prices(rows, self.cfg)
        for opts in [dict(min_days=0), dict(min_reporting_stores=-1),
                     dict(approved_reference="regular_price"), dict(history_before="2026-01-01")]:
            with self.assertRaises(ValueError):
                benchmark_prices(self.rows, self.cfg, **opts)
        for change in [dict(price_unit="piece"), dict(company_price_basis="unknown"),
                       dict(company_price_basis="manufacturer")]:
            with self.assertRaisesRegex(ValueError, "consumer prices"):
                benchmark_prices(self.rows, self.cfg.model_copy(update=change))
        with self.assertRaisesRegex(ValueError, "sellout"):
            benchmark_prices([], load_config(ROOT / "configs/plan.yaml"))

    def test_schema_and_cli(self):
        self.assertEqual(PriceReport.model_json_schema(),
                         json.loads((ROOT / "schemas/PriceReport.json").read_text()))
        command = [sys.executable, "-m", "promo_optimizer.cli", "configs/diapers.yaml",
                   "examples/prices.csv", "--prices", "json", "--approved-reference", "list_price"]
        result = subprocess.run(command, cwd=ROOT, check=True, capture_output=True)
        self.assertEqual(PriceReport.model_validate_json(result.stdout), self.report)
