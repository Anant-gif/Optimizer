import unittest
from datetime import date, timedelta
from decimal import Decimal

from promo_optimizer.effects import forecast_effects
from scripts.portfolio_pilot import example


class EffectTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sales, cls.config, cls.case, cls.options = example("diapers")
        cls.trials, cls.estimates, cls.report = forecast_effects(
            cls.sales, cls.config, cls.case, **cls.options)

    def test_learns_signed_effects_and_replays_each_day_once(self):
        for result in self.report.results:
            if result.name == "No promotion":
                self.assertEqual(result.vs_no_offers, 0)
                continue
            e = self.estimates[result.name]
            self.assertEqual((e.training_events, e.calibration_events), (45, 35))
            self.assertLess(e.changes["other_sku"], 0)
            self.assertLess(e.changes["other_retailer"], 0)
            self.assertLess(e.changes["post_1"], e.changes["post_7"])
            self.assertLess(e.changes["post_1"], 0)
            self.assertLess(e.net, e.direct)
            self.assertAlmostEqual(e.net, result.vs_no_offers, places=15)
            self.assertEqual(sum(d.adjustment_source == "supplied" for d in result.days), 37)
            self.assertFalse(result.issues)
        self.assertEqual(self.estimates["15%"].risk, "downside_possible")
        self.assertEqual(self.estimates["20%"].risk, "positive_range")

    def test_only_earlier_quarters_enter_training_and_calibration(self):
        self.assertEqual(sum(t.estimate is None for t in self.trials), 10)
        self.assertEqual(sum(t.estimate is not None and t.estimate.lower is not None
                             for t in self.trials), 25)
        altered = [dict(r, packs=0, amount=0, pieces=0) if r["event"] == "Q9-1" else r
                   for r in self.sales]
        trials, _, _ = forecast_effects(altered, self.config, self.case, **self.options)
        self.assertEqual([t.estimate for t in trials], [t.estimate for t in self.trials])
        self.assertEqual(sum(t.observed_excess != u.observed_excess
                             for t, u in zip(trials, self.trials, strict=True)), 1)
        self.assertTrue(all(t.estimate.calibration_events == 30 for t in trials
                            if t.campaign.start >= date(2026, 1, 1)))

    def test_missing_unknown_and_protected_peer_days_exclude_whole_events(self):
        sales = [row.copy() for row in self.sales]
        plans = list(self.options["plans"])
        # Use a missing peer, unknown peer, overlapping pre-booked cut and a genuine zero.
        for j in range(1, 5):
            source = next(row for row in sales if row["event"] == f"Q9-{j}")
            peer = next(row for row in sales if row["date"] == source["date"]
                        and row["chain"] != source["chain"] and row["item"] == source["item"])
            if j == 1:
                sales.remove(peer)
            elif j == 2:
                peer["price_cut"] = ""
            elif j == 3:
                booked = next(row for row in plans if row["event"] == source["event"])
                plans.append(dict(booked, chain=peer["chain"], event="Unexecuted"))
            else:
                peer.update(packs=0, pieces=0, amount=0)
        trials, _, _ = forecast_effects(sales, self.config, self.case, **(self.options | dict(plans=plans)))
        self.assertEqual(len(trials), 42)
        self.assertEqual(sum(t.campaign.start >= date(2026, 1, 1) for t in trials), 2)

    def test_no_evidence_withholds_forecast_even_when_menu_assumes_zero(self):
        calendars = [c.model_copy(update=dict(assume_zero_remaining=True)) for c in self.case.calendars]
        case = self.case.model_copy(update=dict(calendars=calendars))
        trials, estimates, report = forecast_effects(
            self.sales, self.config, case, **(self.options | dict(approved_reference=None)))
        self.assertFalse(trials)
        self.assertFalse(estimates)
        self.assertIsNone(report.results[0].forecast)
        self.assertIn("unknown_spillover", report.results[0].issues)

    def test_tissues_and_unseen_duration(self):
        sales, config, case, options = example("tissues")
        regular = case.calendars[0]
        offer = regular.offers[0]
        shortened = offer.model_copy(update=dict(end=offer.end - timedelta(days=1)))
        short = regular.model_copy(update=dict(offers=[shortened], name="Short"))
        case = case.model_copy(update=dict(calendars=[regular, short, case.calendars[-1]]))
        _, estimates, report = forecast_effects(sales, config, case, **options)
        self.assertEqual(report.case.volume_unit, "kg")
        self.assertEqual(set(estimates), {"15%"})
        self.assertLess(estimates["15%"].changes["other_sku"], 0)
        self.assertIsNone(report.results[1].forecast)

    def test_extrapolation_and_joint_offers(self):
        calendar = self.case.calendars[0]
        other = self.case.calendars[-1]
        offer = calendar.offers[0].model_copy(update=dict(company_promo_price=Decimal(350)))
        case = self.case.model_copy(update=dict(calendars=[calendar.model_copy(update=dict(offers=[offer])),
                                                           other]))
        _, forecasts, report = forecast_effects(self.sales, self.config, case, **self.options)
        self.assertFalse(forecasts)
        self.assertIsNone(report.results[0].forecast)
        joint = calendar.model_copy(update=dict(offers=[offer, *calendar.offers]))
        with self.assertRaisesRegex(ValueError, "single offers"):
            forecast_effects(self.sales, self.config, self.case.model_copy(update=dict(calendars=[joint])),
                             **self.options)
