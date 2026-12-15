import argparse
import csv
import json
import sys
from datetime import date
from pathlib import Path

import yaml

from . import (EconomicsCase, evaluate_economics, DemandSettings, assess_campaigns, backtest_quarters, benchmark_prices, load_config,
               profile_sellout, SimulationCase, simulate_calendars, validate_csv)
from .validation import InvalidBatch, _csv_records


def main():
    parser = argparse.ArgumentParser(description="Check one daily batch against a promotion contract")
    parser.add_argument("config")
    parser.add_argument("csv")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--profile", choices=("json", "text"), help="profile validated sellout")
    mode.add_argument("--prices", choices=("json", "text"), help="compare consumer price benchmarks")
    mode.add_argument("--campaigns", choices=("json", "text"),
                      help="check packs and compare campaigns with ordinary volume")
    mode.add_argument("--benchmark", choices=("json", "text"), help="compare linear and CatBoost responses")
    mode.add_argument("--backtest", choices=("json", "text"), help="run calendar-quarter backtests")
    mode.add_argument("--simulate", type=Path, metavar="CASE", help="replay a JSON calendar case")
    parser.add_argument("--response", choices=("linear", "catboost"), help="response model for calendar replay")
    parser.add_argument("--economics", type=Path, metavar="TERMS",
                        help="value simulated calendars using manufacturer terms and optional selection policy")
    parser.add_argument("--json", action="store_true", help="print simulation or economics JSON")
    parser.add_argument("--plans", nargs=2, metavar=("PLAN_CONFIG", "PLAN_CSV"),
                        help="provide historical plan decisions for quarterly response estimates")
    parser.add_argument("--history-before", type=date.fromisoformat, metavar="YYYY-MM-DD",
                        help="exclude this date and later dates from training history")
    parser.add_argument("--allow-unknown-coverage", action="store_true",
                        help="allow history with missing reporting-store counts")
    parser.add_argument("--reset-on-list-change", action="store_true",
                        help="clear price history when list revisions are verified base changes")
    parser.add_argument("--approved-reference", choices=("list_price",),
                        help="enable company discounts after checking price comparability")
    args = parser.parse_args()
    if args.response and not args.simulate:
        parser.error("--response requires --simulate")
    if args.economics and not args.simulate:
        parser.error("--economics requires --simulate")
    if args.json and not args.simulate:
        parser.error("--json requires --simulate")
    if args.plans and not (args.backtest or args.benchmark or args.simulate):
        parser.error("--plans requires --benchmark, --backtest or --simulate")
    if args.approved_reference and not (args.profile or args.prices or args.plans):
        parser.error("--approved-reference requires --profile, --prices or --plans")
    if args.history_before and not (args.prices or args.campaigns):
        parser.error("--history-before requires --prices or --campaigns")
    if args.allow_unknown_coverage and not (args.prices or args.campaigns or args.backtest or args.benchmark or args.simulate):
        parser.error("--allow-unknown-coverage requires a benchmark or simulation")
    if args.reset_on_list_change and not args.prices:
        parser.error("--reset-on-list-change requires --prices")
    try:
        cfg = load_config(args.config)
        output = args.profile or args.prices or args.campaigns or args.backtest or args.benchmark
        if args.simulate:
            output = "json" if args.json else "text"
        if output:
            rows = _csv_records(args.csv, cfg)
            min_stores = None if args.allow_unknown_coverage else 1
            if args.backtest or args.benchmark or args.simulate:
                plan_cfg = load_config(args.plans[0]) if args.plans else None
                plans = _csv_records(args.plans[1], plan_cfg) if args.plans else None
                options = dict(plans=plans, plan_config=plan_cfg,
                               approved_reference=args.approved_reference,
                               settings=DemandSettings(min_reporting_stores=min_stores))
                if args.simulate:
                    case = SimulationCase.model_validate_json(args.simulate.read_bytes())
                    report = simulate_calendars(rows, cfg, case, response_method=args.response or "linear", **options)
                    if args.economics:
                        terms = EconomicsCase.model_validate_json(args.economics.read_bytes())
                        report = evaluate_economics(report, terms)
                elif args.benchmark:
                    from .benchmark import benchmark_records, summary
                    results = benchmark_records(rows, cfg, **options)
                    print(summary(results) if output == "text" else json.dumps(results, default=str, indent=2))
                    return 0
                else:
                    report = backtest_quarters(rows, cfg, **options)
            elif args.campaigns:
                settings = DemandSettings(history_before=args.history_before,
                                          min_reporting_stores=min_stores)
                report = assess_campaigns(rows, cfg, settings=settings)
            elif args.prices:
                report = benchmark_prices(
                    rows, cfg, approved_reference=args.approved_reference,
                    history_before=args.history_before, reset_on_list_change=args.reset_on_list_change,
                    min_reporting_stores=min_stores,
                )
            else:
                report = profile_sellout(rows, cfg, approved_reference=args.approved_reference)
            print(report.summary() if output == "text" else report.model_dump_json(indent=2))
            return 0
        result = validate_csv(args.csv, cfg)
    except InvalidBatch as error:
        print(error.report.model_dump_json(indent=2), file=sys.stderr)
        return 1
    except (ValueError, OSError, csv.Error, yaml.YAMLError) as error:
        print(error, file=sys.stderr)
        return 2
    print(result.model_dump_json(indent=2))
    return int(bool(result.errors))


if __name__ == "__main__":
    sys.exit(main())
