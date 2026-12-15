"""Reconcile one historical company offer locally, without a future calendar or Finance."""
import argparse
import csv
from decimal import Decimal, InvalidOperation, localcontext
from pathlib import Path

import yaml

from promo_optimizer import DemandSettings
from promo_optimizer.config import producer_config
from promo_optimizer.backtest import _plans
from promo_optimizer.campaigns import _days, _events
from promo_optimizer.events import _active
from promo_optimizer.validation import _csv_records, _validated_sellout


def load_archive(folder, cfg):
    path, mapping = folder / "plans.csv", folder / "plan.yaml"
    if not path.exists() and not mapping.exists():
        return None, None
    if not path.is_file() or not (mapping.is_file() or (folder / "series.json").is_file()):
        raise ValueError("Provide both plans.csv and plan.yaml, or omit both.")
    plan_cfg = producer_config(folder, "plan")
    return _plans(_csv_records(path, plan_cfg), plan_cfg, cfg)


def archive_check(plans, pair, campaign, active):
    if plans is None:
        return "unavailable", ["Archive unavailable. Execution can be reviewed but the original decision cannot be checked."]
    plan = plans.get(pair, {})
    planned = {d for d, p in plan.items() if p.campaign_id == campaign}
    actual = {r.day for r in active}
    lines = []
    if actual != planned:
        lines.append(f"Archive date or ID mismatch | {len(actual - planned)} observed only"
                     f" | {len(planned - actual)} archived only")
    fields = ("mechanic", "company_promo_price", "list_price")
    for row in active:
        if row.day in planned:
            p = plan[row.day]
            for field in fields:
                if getattr(row, field) is None or getattr(p, field) is None:
                    lines.append(f"{row.day} | {field} unavailable")
                elif getattr(row, field) != getattr(p, field):
                    lines.append(f"{row.day} | {field} differs | observed {getattr(row, field)}"
                                 f" | archived {getattr(p, field)}")
    if planned and planned == actual:
        first = min(actual)
        quarter = first.replace(month=1 + 3 * ((first.month - 1) // 3), day=1)
        if any(plan[d].decision_date >= quarter for d in planned):
            lines.append("Decision recorded on or after the quarterly cutoff.")
    status = "review" if lines else "match"
    if not lines:
        lines.append("Archive matches dates, ID, mechanic and prices. Decisions predate the quarter.")
    if planned:
        latest = max(plan[d].decision_date for d in planned)
        lines.append(f"Latest archived decision for this campaign | {latest}")
    return status, lines


def _number(value):
    return "unavailable" if value is None else f"{value:,.2f}"


def sales_totals(active):
    with localcontext() as ctx:
        ctx.prec = max(60, ctx.prec)
        return [sum(getattr(r, key) for r in active) for key in ("sold_quantity", "sales_amount", "volume")]


def _totals(active, cfg, dashboard):
    totals = sales_totals(active)
    quantity, amount, volume = totals
    labels = [f"Quantity ({cfg.quantity_unit})", f"Amount ({cfg.currency})", f"Volume ({cfg.volume_unit})"]
    lines = [f"{label} | {value}" for label, value in zip(labels, totals, strict=True)]
    asp = amount / quantity if quantity else None
    lines.append(f"Sellout price ({cfg.currency}/{cfg.quantity_unit}) | {_number(asp)}")
    if dashboard is None:
        lines.append("Dashboard totals not supplied. Compare the same active dates and units.")
    else:
        for label, value, expected in zip(labels, totals, dashboard, strict=True):
            if not expected.is_finite() or expected < 0:
                raise ValueError("Supply finite, nonnegative dashboard totals.")
            result = "match" if value == expected else f"difference {value - expected:+f}"
            lines.append(f"Export minus dashboard | {label} | {result}")
    return lines


def check_pilot(folder, retailer, sku, campaign, dashboard=None):
    cfg = producer_config(folder, "sellout")
    _, history = _validated_sellout(_csv_records(folder / "sales.csv", cfg), cfg)
    pair = retailer, sku
    rows = [r for r in history if (r.retailer_id, r.sku_id) == pair]
    active = [r for r in rows if r.campaign_id == campaign and _active(r)]
    if not active:
        raise ValueError("No confirmed active rows for this retailer, SKU and campaign. Check the company record.")
    settings = DemandSettings()
    days = list(_days(rows, cfg, settings))
    event = next(e for e in _events(rows, days, settings) if e.campaign_id == campaign)
    evidence = {d.day: d for d in days}
    _, plans = load_archive(folder, cfg)
    _, archive_lines = archive_check(plans, pair, campaign, active)
    lines = [f"{cfg.country} | {cfg.category} | {retailer} / {sku} | {campaign}",
             f"{event.first_observed} to {event.last_observed} | {event.active_days} observed active days",
             *archive_lines, ""]
    with localcontext() as ctx:
        ctx.prec = max(60, ctx.prec)
        lines.extend(_totals(active, cfg, dashboard))
    lines.extend(["", f"Date | sold ({cfg.quantity_unit}) | pack extension ({cfg.volume_unit}) | "
                  f"reported ({cfg.volume_unit}) | reporting stores | retail discount"])
    for r in active:
        discount = None
        if (cfg.company_price_basis == "consumer" and cfg.price_unit == cfg.quantity_unit
                and r.bonus_pack_flag is False and r.asp and r.regular_price):
            discount = 1 - r.asp / r.regular_price
        pct = "unavailable" if discount is None else f"{discount:.2%}"
        expected = evidence[r.day].expected_volume
        stores = r.reporting_stores if r.reporting_stores is not None else "unknown"
        lines.append(f"{r.day} | {r.sold_quantity} | {expected if expected is not None else 'unavailable'}"
                     f" | {r.volume} | {stores} | {pct}")
    lines.append("")
    lines.append(f"Prices in {cfg.currency}/{cfg.price_unit} | company basis {cfg.company_price_basis}")
    lines.append("Date | list | company offer | regular | sellout per " + cfg.quantity_unit)
    for r in active:
        values = (r.list_price, r.company_promo_price, r.regular_price, r.asp)
        lines.append(f"{r.day} | " + " | ".join(_number(v) for v in values))
    lines.append("")
    if event.issues:
        lines.append("Weekday comparison withheld | " + ", ".join(event.issues))
    else:
        lines.append(f"Weekday baseline ({cfg.volume_unit}) | {_number(event.baseline_volume)}")
        pct = "undefined" if event.relative_excess is None else f"{event.relative_excess:.2%}"
        lines.append(f"Observed excess ({cfg.volume_unit}) | {_number(event.observed_excess)} ({pct})")
    lines.append("Observed differences are descriptive. They cannot establish the causal effect of the offer.")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    for name in ("retailer", "sku", "campaign"):
        parser.add_argument(name)
    parser.add_argument("--dashboard", nargs=3, metavar=("QUANTITY", "AMOUNT", "VOLUME"),
                        help="independent totals for the same active dates in the declared units")
    args = parser.parse_args()
    try:
        totals = [Decimal(s) for s in args.dashboard] if args.dashboard else None
        print(check_pilot(args.folder, args.retailer, args.sku, args.campaign, totals))
    except (ValueError, OSError, csv.Error, yaml.YAMLError, InvalidOperation) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
