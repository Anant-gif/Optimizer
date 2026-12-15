"""Local planning workspace. Run from the extracted project with python planner.py."""
import argparse
import csv
import io
import json
import tomllib
from http.server import ThreadingHTTPServer
from pathlib import Path

import yaml
from pydantic import ValidationError

from business_app import build_categories, build_workspace, business_handler, html_bytes
from promo_optimizer import EconomicsCase, evaluate_economics, simulate_calendars
from promo_optimizer.inputs import Inputs, prepared
from promo_optimizer.config import load_config
from promo_optimizer.validation import InvalidBatch
from scripts.quarterly_example import example

ROOT = Path(__file__).resolve().parent
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]


def _csv(rows):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue()


def demo():
    sales, plans = example()
    return Inputs(sales=_csv(sales), plans=_csv(plans), approve_list=True,
                  sales_mapping=load_config(ROOT / "configs/diapers.yaml"),
                  plan_mapping=load_config(ROOT / "configs/plan.yaml"),
                  simulation=(ROOT / "examples/simulation.json").read_text(encoding="utf-8"),
                  economics=(ROOT / "examples/economics.json").read_text(encoding="utf-8"))


def volume_demo(category, *, extended=False):
    from scripts.volume_example import volume_case

    if extended:
        from scripts.curve_example import curve_case
        sales, plans, case = curve_case(category)
    else:
        sales, plans, case = volume_case(category)
    configs = ROOT / "configs"
    return Inputs(sales=_csv(sales), plans=_csv(plans), approve_list=True,
                  sales_mapping=load_config(configs / f"{category}.yaml"),
                  plan_mapping=load_config(configs / "plan.yaml").model_copy(
                      update=dict(category=category, volume_unit=case["volume_unit"])),
                  simulation=json.dumps(case))


def calculate(data: Inputs):
    sales, cfg, case, options = data.model_inputs()
    sim = simulate_calendars(sales, cfg, case, **options)
    finance = None
    if data.economics is not None:
        terms = EconomicsCase.model_validate_json(data.economics)
        finance = evaluate_economics(sim, terms)
    return {
        "version": VERSION, "simulation": sim.model_dump(mode="json"),
        "economics": finance.model_dump(mode="json") if finance else None,
    }


def error_message(exc):
    if isinstance(exc, ValidationError):
        errors = exc.errors(include_input=False, include_url=False)
        return " · ".join(".".join(map(str, e["loc"])) + " " + e["msg"] for e in errors[:4])
    if isinstance(exc, InvalidBatch):
        return f"{exc.report.dataset} rejected {exc.report.rejected} rows. " + " · ".join(
            exc.report.examples[:3] or list(exc.report.errors))
    if isinstance(exc, yaml.YAMLError):
        return "Check the YAML syntax and indentation."
    return str(exc)[:500]


def main():
    parser = argparse.ArgumentParser(description="Run the local Promo Optimizer workspace")
    parser.add_argument("--port", type=int, default=8765)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--inputs", type=Path, action="append", help="Prepared folder. Repeat per country and category")
    mode.add_argument("--volume-demo", action="store_true", help="Compare diaper and tissue volume forecasts")
    mode.add_argument("--country-demo", action="store_true", help="Compare country objectives and separate budgets")
    mode.add_argument("--curve-demo", action="store_true", help="Compare CatBoost and linear discount response")
    parser.add_argument("--response", choices=("linear", "catboost"),
                        help="Use an experimental CatBoost response for prepared plans or the volume demo")
    parser.add_argument("--save-html", type=Path, help="Create a standalone business planner and exit")
    parser.add_argument("--combine-independent-offers", action="store_true",
                        help="Generate joint calendars from an approved independent menu in --inputs")
    args = parser.parse_args()
    if args.response and not (args.inputs or args.volume_demo):
        parser.error("--response requires --inputs or --volume-demo")
    if args.combine_independent_offers and not args.inputs:
        parser.error("--combine-independent-offers requires --inputs")
    try:
        if args.country_demo:
            from scripts.country_example import country_cases
            payload = build_categories(country_cases(volume_demo), illustrative=True)
        elif args.volume_demo or args.curve_demo:
            datasets = [volume_demo(c, extended=args.curve_demo) for c in ("diapers", "tissues")]
            payload = build_categories(datasets, illustrative=True,
                                       response_method="catboost" if args.curve_demo else (args.response or "linear"))
        elif args.inputs:
            payload = build_categories([prepared(folder) for folder in args.inputs],
                                       combine=args.combine_independent_offers,
                                       response_method=args.response or "linear")
        else:
            payload = build_workspace(demo(), synthetic=True)
        page = html_bytes(payload)
        if args.save_html:
            with args.save_html.open("xb") as stream:
                stream.write(page)
            print(f"Saved {args.save_html}")
            return
        handler = business_handler(page)
    except (ValueError, OSError, csv.Error, yaml.YAMLError, ArithmeticError) as exc:
        parser.error(error_message(exc))
    with ThreadingHTTPServer(("127.0.0.1", args.port), handler) as server:
        print(f"Promo Optimizer {VERSION} at http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
