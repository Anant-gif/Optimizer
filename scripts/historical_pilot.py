"""Check producer histories locally, with optional expanding-quarter model comparisons."""
import argparse
import csv
import json
from collections import Counter
from decimal import Decimal, localcontext
from itertools import groupby
from pathlib import Path
from tempfile import TemporaryDirectory

import yaml
from pydantic import StrictBool, field_validator

from promo_optimizer import BacktestReport, DemandSettings
from promo_optimizer.backtest import _fit_quarters
from promo_optimizer.benchmark import benchmark
from promo_optimizer.campaigns import _days, _events
from promo_optimizer.contracts import Contract, Id, Quantity
from promo_optimizer.events import _active
from promo_optimizer.validation import InvalidBatch
from scripts.benchmark_example import write_scorecard
from scripts.check_pilot import archive_check, load_history, sales_totals

CATEGORIES = ("diapers", "tissues")
MEASURES = ("quantity", "amount", "volume")


class Sample(Contract):
    retailer: Id
    sku: Id
    campaign: Id
    dashboard: tuple[Quantity, Quantity, Quantity] | None = None

    @field_validator("dashboard", mode="before")
    @classmethod
    def numeric_totals(cls, values):
        if isinstance(values, (list, tuple)) and any(isinstance(x, bool) for x in values):
            raise ValueError("Dashboard totals must be numbers.")
        return values


class Settings(Contract):
    approve_list: StrictBool = False
    sample: Sample | None = None


def _audit(rows, cfg, archive, sample):
    settings = DemandSettings()
    issues, member_days, series, events, usable = Counter(), 0, 0, 0, 0
    chosen = None
    best = -1
    for pair, records in groupby(rows, key=lambda r: (r.retailer_id, r.sku_id)):
        items = list(records)
        series += 1
        member_days += (items[-1].day - items[0].day).days + 1
        days = list(_days(items, cfg, settings))
        for day in days:
            issues.update(day.issues)
        for event in _events(items, days, settings):
            events += 1
            usable += int(not event.issues)
            if not event.campaign_id:
                continue
            if sample and (*pair, event.campaign_id) != (sample.retailer, sample.sku, sample.campaign):
                continue
            if not sample and (best == 3 or event.mechanic != "price_cut"):
                continue
            active = [r for r in items if r.campaign_id == event.campaign_id and _active(r)]
            status, notes = archive_check(archive, pair, event.campaign_id, active)
            priority = 2 * int(not event.issues) + int(status == "match")
            if priority <= best:
                continue
            best = priority
            totals = sales_totals(active)
            dashboard = sample.dashboard if sample else None
            with localcontext() as ctx:
                ctx.prec = max(60, ctx.prec)
                delta = [a-b for a, b in zip(totals, dashboard, strict=True)] if dashboard else None
            chosen = dict(retailer=pair[0], sku=pair[1], campaign=event.campaign_id,
                          start=event.first_observed, end=event.last_observed, issues=event.issues,
                          archive=status, archive_details=notes, totals=dict(zip(MEASURES, totals)),
                          sellout_price=totals[1] / totals[0] if totals[0] else None,
                          weekday_baseline=event.baseline_volume, observed_excess=event.observed_excess,
                          dashboard="pending" if delta is None else "difference" if any(delta) else "match",
                          differences=dict(zip(MEASURES, delta)) if delta else None)
    return dict(series=series, missing_days_within_series=member_days-len(rows),
                observed_zero_days=sum(r.sold_quantity == 0 for r in rows),
                events=events, eligible_weekday_events=usable,
                day_issues=dict(sorted(issues.items())), sample=chosen)


def inspect(folder, category, compare=False):
    cfg, sales, rows, plans, calendar = load_history(folder, category)
    path = folder / "pilot.json"
    options = Settings.model_validate(json.loads(path.read_bytes(), parse_float=Decimal)) if path.exists() else Settings()
    audit = _audit(rows, cfg, calendar, options.sample)
    result = dict(country=cfg.country, currency=cfg.currency, unit=cfg.volume_unit,
                  quantity_unit=cfg.quantity_unit, start=min(r.day for r in rows), end=max(r.day for r in rows),
                  rows=len(rows), plan_rows=plans.rows if plans else None, warnings=sales.warnings,
                  approved_list=options.approve_list, **audit)
    pending = []
    check = audit["sample"]
    if not check:
        pending.append("Named campaign missing" if options.sample else "No identified straight discount")
    else:
        if check["issues"]:
            pending.append("Review sample eligibility")
        if check["dashboard"] != "match":
            pending.append("Dashboard totals " + check["dashboard"])
        if check["archive"] != "match":
            pending.append("Archive " + check["archive"])
    if cfg.volume_unit == "pack":
        pending.append("Confirm physical volume")
    if cfg.company_price_basis == "unknown":
        pending.append("Confirm company price basis")
    if not options.approve_list:
        pending.append("List price approval pending")
    result["pending"] = pending
    if not compare:
        result["comparison"] = "not requested"
    elif pending:
        result["comparison"] = "awaiting reconciliation"
    else:
        settings = DemandSettings()
        quarters, _ = _fit_quarters(rows, calendar, cfg, settings, "list_price")
        report = BacktestReport(validation=sales, plan_validation=plans, settings=settings,
                                approved_reference="list_price", quarters=quarters)
        try:
            scores = benchmark(report)
        except ValueError as exc:
            result["comparison"] = "unavailable"
            pending.append(str(exc))
            return result
        result["benchmark"] = scores
        result["ordinary_days"] = [
            dict(start=q.start, end=q.end, recent_supported_days=q.recent_supported_days,
                 scores={k: v.model_dump() for k, v in q.ordinary_errors.items()}, series=[
                dict(retailer=s.retailer_id, sku=s.sku_id, eligible=s.ordinary_days,
                     scores={k: v.model_dump() for k, v in s.ordinary_errors.items()},
                     placebo=s.placebo_errors.model_dump()) for s in q.series])
            for q in quarters
        ]
        result["comparison"] = "scored" if scores["shared_events"] else "no shared holdouts"
        if not scores["shared_events"]:
            pending.append("Review support and exclusions" if quarters else "Need a full quarter after earlier history")
        if any(q["unmatched_plan_days"] for q in scores["quarters"]):
            pending.append("Review unmatched archived days")
    return result


def run(root, compare=False):
    results = {}
    for category in CATEGORIES:
        folder = root / category
        try:
            results[category] = inspect(folder, category, compare)
        except InvalidBatch as exc:
            results[category] = dict(pending=[f"Invalid {exc.report.dataset} batch"],
                                     errors=exc.report.errors, examples=exc.report.examples)
        except (OSError, ValueError, TypeError, csv.Error, yaml.YAMLError, ArithmeticError) as exc:
            results[category] = dict(pending=["Check files and settings"], error=str(exc))
    if len({r["country"] for r in results.values() if "country" in r}) > 1:
        for r in results.values():
            r["pending"].append("Different countries supplied. Review each country separately.")
    return results


def summary(source, results):
    lines = [f"Historical pilot | {source}", "Use within the authorized workspace. Forecast errors do not establish causal uplift."]
    for category, r in results.items():
        lines.extend(["", category.title()])
        if "rows" in r:
            lines.append(f'{r["start"]} to {r["end"]} | {r["rows"]} rows | {r["series"]} retailer–SKU pairs')
            lines.append(f'Quantity in {r["quantity_unit"]} | amount in {r["currency"]} | volume in {r["unit"]}')
            lines.append(f'{r["missing_days_within_series"]} missing days within series | {r["observed_zero_days"]} zero-sales days')
            lines.append(f'{r["eligible_weekday_events"]} of {r["events"]} campaign records eligible for a weekday comparison')
            if r["sample"]:
                s = r["sample"]
                lines.append(f'Sample {s["start"]} to {s["end"]} | dashboard {s["dashboard"]} | archive {s["archive"]}')
                lines.append("Export totals | " + " | ".join(f"{k} {v}" for k, v in s["totals"].items()))
                if s["issues"]:
                    lines.append("Sample issues | " + ", ".join(s["issues"]))
                if s["differences"]:
                    lines.append("Export minus dashboard | " + " | ".join(f"{k} {v:+f}" for k, v in s["differences"].items()))
            lines.append("Model comparison | " + r["comparison"])
            scores = r.get("benchmark")
            if scores:
                lines.append(f'{scores["shared_events"]} of {scores["observed_events"]} quarterly campaign records scored')
                for model, metrics in scores["scores"].items():
                    if metrics["count"]:
                        wape = "undefined" if metrics["wape"] is None else f'{metrics["wape"]:.2%}'
                        lines.append(f'{model} | WAPE {wape} | mean bias {metrics["bias"]:+.2f} {r["unit"]}')
        if "errors" in r:
            lines.append(f'Input errors | see report.json for {sum(r["errors"].values())} reported errors')
        if "error" in r:
            lines.append("See report.json for the input error.")
        if r["pending"]:
            lines.append("Follow up | " + " | ".join(r["pending"]))
    return "\n".join(lines)


def save(folder, source, results):
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    with (folder / "report.json").open("x", encoding="utf-8") as stream:
        json.dump(dict(source=source, results=results), stream, indent=2, default=str)
    (folder / "summary.txt").write_text(summary(source, results) + "\n", encoding="utf-8")
    reports = {k: r["benchmark"] for k, r in results.items() if "benchmark" in r}
    if reports:
        with (folder / "quarterly.csv").open("x", encoding="utf-8-sig", newline="") as stream:
            write_scorecard(stream, reports, source=source)
        with (folder / "baselines.csv").open("x", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["Source", "Category", "Unit", "Quarter", "Shared days", "Recent fallback days",
                             "Method", "Mean bias", "Mean absolute error", "WAPE (%)"])
            for category, report in reports.items():
                for q in results[category]["ordinary_days"]:
                    for method in ("pooled", "recent"):
                        score = q["scores"][method]
                        fallback = score["count"] - q["recent_supported_days"] if method == "recent" else None
                        writer.writerow([source, category, report["unit"], q["start"], score["count"], fallback,
                                         method, *[round(score[k], 3) if score[k] is not None else None
                                                   for k in ("bias", "mae")],
                                         round(100 * score["wape"], 4) if score["wape"] is not None else None])


def demo_files(root):
    import planner
    from scripts.producer_example import write_history
    for category, sku, totals in [("diapers", "D1", [71, 33512, 2840]), ("tissues", "T1", [70, 7770, "17.50"])]:
        data = planner.volume_demo(category, extended=True)
        folder = root / category
        folder.mkdir(parents=True)
        cutoff = json.loads(data.simulation)["as_of"]
        write_history(folder, data, cutoff)
        sample = dict(retailer="R1", sku=sku, campaign="Q1-1-1", dashboard=totals)
        (folder / "pilot.json").write_text(json.dumps(dict(approve_list=True, sample=sample)), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--inputs", type=Path, help="Parent folder of diapers and tissues")
    mode.add_argument("--demo", action="store_true", help="Use generated synthetic histories only")
    parser.add_argument("--out", required=True, type=Path, help="New local report folder")
    parser.add_argument("--benchmark", action="store_true", help="Fit and compare models for reconciled categories")
    args = parser.parse_args()
    if args.inputs and args.out.resolve().is_relative_to(args.inputs.resolve()):
        parser.error("Choose a report folder outside the input directory.")
    if args.out.exists() or args.out.is_symlink():
        parser.error("Choose a new output folder.")
    source = "Synthetic" if args.demo else "Local files"
    try:
        if args.demo:
            with TemporaryDirectory() as tmp:
                demo_files(Path(tmp))
                results = run(Path(tmp), args.benchmark)
        else:
            results = run(args.inputs, args.benchmark)
        save(args.out, source, results)
    except OSError as exc:
        parser.error(str(exc))
    print(summary(source, results))
    return int(any(r["pending"] for r in results.values()))


if __name__ == "__main__":
    raise SystemExit(main())
