"""Compare pilot settings on the bundled synthetic calendar. Run from the project root."""
import csv
import sys

from promo_optimizer import DemandSettings, backtest_quarters, load_config
from quarterly_example import example


def weighted_mae(errors):
    valid = [e for e in errors if e.count]
    if not valid:
        return None
    return round(sum(e.mae * e.count for e in valid) / sum(e.count for e in valid), 2)


def compare():
    sales, plans = example()
    cfg, plan_cfg = load_config("configs/diapers.yaml"), load_config("configs/plan.yaml")
    for lookback, post in [(28, 7), (56, 7), (84, 7), (56, 3), (56, 14)]:
        report = backtest_quarters(
            sales, cfg, plans=plans, plan_config=plan_cfg, approved_reference="list_price",
            settings=DemandSettings(lookback_days=lookback, post_days=post),
        )
        groups = [s for q in report.quarters for s in q.series]
        matched = [s.ordinary_errors["pooled"] for s in groups]
        campaigns = [s.campaign_errors["predicted_plan"] for s in groups]
        yield dict(lookback_days=lookback, post_days=post,
                   ordinary_days=sum(s.ordinary_days for s in groups),
                   shared_days=sum(e.count for e in matched),
                   weekday_mae=weighted_mae(s.ordinary_errors["weekday"] for s in groups),
                   pooled_mae=weighted_mae(matched),
                   recent_mae=weighted_mae(s.ordinary_errors["recent"] for s in groups),
                   recent_supported_days=sum(q.recent_supported_days for q in report.quarters),
                   placebos=sum(len(s.placebos) for s in groups),
                   placebo_mae=weighted_mae(s.placebo_errors for s in groups),
                   scored_events=sum(e.count for e in campaigns),
                   plan_mae=weighted_mae(campaigns))


if __name__ == "__main__":
    rows = list(compare())
    writer = csv.DictWriter(sys.stdout, fieldnames=rows[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
