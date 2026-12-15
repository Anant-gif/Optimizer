"""Reproduce both category benchmarks with synthetic data only."""
import argparse
import csv
import json
from pathlib import Path

import planner
from promo_optimizer.benchmark import benchmark_records, summary


def write_scorecard(stream, results, *, source="Synthetic"):
    writer = csv.writer(stream)
    writer.writerow(["Source", "Category", "Unit", "Start", "End", "Training events",
                     "Observed events", "Scored events", "Exclusion reasons", "Unmatched plan days",
                     "Model", "Mean bias", "Mean absolute error", "WAPE (%)"])
    for name, report in results.items():
        for quarter in report["quarters"]:
            reasons = ", ".join(f"{reason} ({n})" for reason, n in quarter["excluded_reasons"].items())
            for model, score in quarter["scores"].items():
                writer.writerow([source, name, report["unit"], quarter["start"], quarter["end"],
                                 quarter["training_events"], quarter["observed_events"], score["count"],
                                 reasons, quarter["unmatched_plan_days"], model,
                                 *[round(score[k], 3) if score[k] is not None else None for k in ("bias", "mae")],
                                 round(100 * score["wape"], 3) if score["wape"] is not None else None])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", type=Path, help="New JSON file for both category reports")
    parser.add_argument("--csv", type=Path, help="New quarterly scorecard for both categories")
    args = parser.parse_args()
    results = {}
    for category in ("diapers", "tissues"):
        source = planner.volume_demo(category, extended=True)
        rows, cfg, _, options, *_ = planner._prepare_run(source)
        result = benchmark_records(rows, cfg, **options)
        results[category] = result
        print("Synthetic example only")
        print(summary(result))
        print()
    if args.save:
        with args.save.open("x", encoding="utf-8") as file:
            json.dump(dict(synthetic=True, version=planner.VERSION, results=results),
                      file, default=str, indent=2)
            file.write("\n")
    if args.csv:
        with args.csv.open("x", encoding="utf-8-sig", newline="") as file:
            write_scorecard(file, results)


if __name__ == "__main__":
    main()
