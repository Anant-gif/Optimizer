"""Local planning workspace. Run from the extracted project with python planner.py."""
import argparse
import csv
import hashlib
import io
import json
import tomllib
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import yaml
from pydantic import StrictBool, ValidationError

from promo_optimizer import (Config, DemandSettings, EconomicsCase, SimulationCase,
                             evaluate_economics, validate_rows)
from promo_optimizer.config import Loader
from promo_optimizer.mapping import MappingRecipe, describe, project
from promo_optimizer.readiness import evidence, preview_readiness
from promo_optimizer.simulation import _simulate
from promo_optimizer.contracts import Contract
from promo_optimizer.validation import InvalidBatch, csv_records
from scripts.quarterly_example import example

ROOT = Path(__file__).resolve().parent
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
MAX_BYTES = 16 * 1024 * 1024
MAX_FORECAST_ROWS = 100_000
ASSETS = {"/icon.svg": ("icon.svg", "image/svg+xml"), "/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/style.css": ("style.css", "text/css")}


class Inputs(Contract):
    sales: str
    sales_mapping: str
    plans: str | None = None
    plan_mapping: str | None = None
    simulation: str
    economics: str | None = None
    approve_list: StrictBool = False
    unchecked_coverage: StrictBool = False


class MappingRequest(Contract):
    source: str
    recipe: MappingRecipe
    prepare: StrictBool = False


class ReadinessRequest(Contract):
    inputs: Inputs
    as_of: date


def _csv(rows):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue()


def demo():
    sales, plans = example()
    return Inputs(sales=_csv(sales), plans=_csv(plans), approve_list=True,
                  sales_mapping=(ROOT / "configs/diapers.yaml").read_text(encoding="utf-8"),
                  plan_mapping=(ROOT / "configs/plan.yaml").read_text(encoding="utf-8"),
                  simulation=(ROOT / "examples/simulation.json").read_text(encoding="utf-8"),
                  economics=(ROOT / "examples/economics.json").read_text(encoding="utf-8"))


def volume_demo(category, *, extended=False):
    from scripts.volume_example import category_mapping, volume_case

    if extended:
        from scripts.curve_example import curve_case
        sales, plans, case = curve_case(category)
    else:
        sales, plans, case = volume_case(category)
    configs = ROOT / "configs"
    return Inputs(sales=_csv(sales), plans=_csv(plans), approve_list=True,
                  sales_mapping=(configs / f"{category}.yaml").read_text(encoding="utf-8"),
                  plan_mapping=category_mapping((configs / "plan.yaml").read_text(encoding="utf-8"), case),
                  simulation=json.dumps(case))


def _batch(mapping, content, kind):
    cfg = Config.model_validate(yaml.load(mapping, Loader=Loader))
    if cfg.dataset != kind:
        raise ValueError(f"Expected a {kind} mapping.")
    rows = list(csv_records(io.StringIO(content.removeprefix("\ufeff"), newline=""), cfg))
    validation = validate_rows(rows, cfg)
    if validation.errors:
        raise InvalidBatch(validation)
    return cfg, rows, validation


def _prepare_run(data: Inputs):
    if (data.plans is None) != (data.plan_mapping is None):
        raise ValueError("Provide both the plan CSV and its YAML mapping, or omit both.")
    case = SimulationCase.model_validate_json(data.simulation)
    count = ((case.end - case.start).days + 1) * len(case.members) * len(case.calendars)
    if count > MAX_FORECAST_ROWS:
        raise ValueError("The local planner supports up to 100,000 daily forecast rows. Reduce the scope.")
    cfg, sales, validation = _batch(data.sales_mapping, data.sales, "sellout")
    plan_cfg = plans = plan_validation = None
    if data.plans is not None:
        plan_cfg, plans, plan_validation = _batch(data.plan_mapping, data.plans, "plan")
    settings = DemandSettings(min_reporting_stores=None if data.unchecked_coverage else 1)
    options = dict(plans=plans, plan_config=plan_cfg, settings=settings,
                   approved_reference="list_price" if data.approve_list else None)
    return sales, cfg, case, options, validation, plan_validation


def calculate(data: Inputs):
    sales, cfg, case, options, validation, plan_validation = _prepare_run(data)
    sim, weeks, counts, base = _simulate(sales, cfg, case, **options)
    readiness = evidence(sim, weeks, counts, base)
    finance = None
    if data.economics is not None:
        terms = EconomicsCase.model_validate_json(data.economics)
        finance = evaluate_economics(sim, terms)
    return {
        "readiness": readiness.model_dump(mode="json"),
        "version": VERSION, "simulation": sim.model_dump(mode="json"),
        "economics": finance.model_dump(mode="json") if finance else None,
        "validation": {"sales": validation.model_dump(mode="json"),
                       "plans": plan_validation.model_dump(mode="json") if plan_validation else None},
    }


def _files(data, sample=False):
    files = {"sellout.yaml": data.sales_mapping, "simulation.json": data.simulation}
    if data.plan_mapping is not None:
        files["plan.yaml"] = data.plan_mapping
    if data.economics is not None:
        files["economics.json"] = data.economics
    if sample:
        files.update({"sales.csv": data.sales, "plans.csv": data.plans})
    return files


def _json(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2) + "\n"


def _safe(value):
    # Quote untrusted labels that could be interpreted as spreadsheet formulas.
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value


def readiness_csv(snapshot):
    return _csv([dict(as_of=snapshot["as_of"], retailer=_safe(r["retailer"]), sku=_safe(r["sku"]),
                      available_days=r["available_days"], total_days=r["total_days"],
                      weekday_counts=" | ".join(map(str, r["weekday_counts"])), campaigns=r["campaigns"],
                      response=r["response"], issues=" | ".join(r["issues"])) for r in snapshot["series"]])


def archive(data, report):
    """A run export omits raw histories. The separate sample includes synthetic CSVs."""
    if report is None and data != demo():
        raise ValueError("Only synthetic sample downloads may include histories.")
    files = _files(data, sample=report is None)
    if report is not None:
        sim, finance = report["simulation"], report["economics"]
        names = finance["best_calendars"] if finance else []
        files["selected.json"] = _json({
            "selection": finance["selection"] if finance else "volume_only",
            "calendars": [c for c in sim["case"]["calendars"] if c["name"] in names],
        })
        files["readiness.csv"] = readiness_csv(report["readiness"])
        files["results.json"] = _json(report)
        files["daily.csv"] = _csv([
            dict(calendar=_safe(r["name"]), day=d["day"], retailer_id=_safe(d["retailer_id"]),
                 sku_id=_safe(d["sku_id"]), campaign_id=_safe(d["campaign_id"] or ""),
                 volume_unit=sim["case"]["volume_unit"], baseline=d["baseline"], depth=d["depth"],
                 direct_change=d["direct_change"], adjustment=d["adjustment"],
                 adjustment_source=d["adjustment_source"], forecast=d["forecast"],
                 issues=" | ".join(d["issues"]), warnings=" | ".join(r["warnings"]))
            for r in sim["results"] for d in r["days"]
        ])
    files["manifest.json"] = _json({
        "version": VERSION, "approve_list": data.approve_list, "unchecked_coverage": data.unchecked_coverage,
        "histories_included": report is None,
        "history_sha256_utf8": {name: hashlib.sha256(text.encode()).hexdigest()
                                for name, text in (("sales", data.sales), ("plans", data.plans))
                                if text is not None},
    })
    stream = io.BytesIO()
    with ZipFile(stream, "w", ZIP_DEFLATED) as bundle:
        for name, text in files.items():
            bundle.writestr(name, text)
    return stream.getvalue()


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


class PlannerHandler(BaseHTTPRequestHandler):
    timeout = 30
    page_policy = "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"

    def log_message(self, *args):
        pass

    def reply(self, content, mime="application/json", code=200):
        if mime == "application/json":
            content = json.dumps(content, ensure_ascii=True).encode()
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", self.page_policy)
        self.end_headers()
        self.wfile.write(content)

    def trusted(self):
        host = self.headers.get("Host", "")
        local = {f"{name}:{self.server.server_port}" for name in ("127.0.0.1", "localhost")}
        return host in local and self.headers.get("Origin", "http://" + host) == "http://" + host

    def do_GET(self):
        if not self.trusted():
            return self.reply({"error": "Use the local planner address."}, code=403)
        if self.path in ASSETS:
            file, mime = ASSETS[self.path]
            return self.reply((ROOT / "web" / file).read_bytes(), mime + "; charset=utf-8")
        if self.path == "/demo":
            return self.reply(demo().model_dump())
        if self.path == "/sample.zip":
            return self.reply(archive(demo(), None), "application/zip")
        return self.reply({"error": "Unknown resource."}, code=404)

    def do_POST(self):
        if not self.trusted():
            return self.reply({"error": "Use the local planner address."}, code=403)
        if self.path not in ("/run", "/export", "/mapping", "/readiness"):
            return self.reply({"error": "Unknown resource."}, code=404)
        if self.headers.get_content_type() != "application/json":
            return self.reply({"error": "Expected a JSON request."}, code=415)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= MAX_BYTES:
                return self.reply({"error": "Expected a request up to 16 MiB."}, code=413)
            raw = self.rfile.read(size)
            if self.path == "/mapping":
                request = MappingRequest.model_validate_json(raw)
                if request.prepare:
                    return self.reply(project(request.source, request.recipe))
                return self.reply(describe(request.source, request.recipe.dataset))
            if self.path == "/readiness":
                request = ReadinessRequest.model_validate_json(raw)
                sales, cfg, case, options, _, _ = _prepare_run(request.inputs)
                preview = preview_readiness(sales, cfg, case, request.as_of, **options)
                return self.reply(preview.model_dump(mode="json"))
            data = Inputs.model_validate_json(raw)
            report = calculate(data)
            if self.path == "/export":
                return self.reply(archive(data, report), "application/zip")
            self.reply(report)
        except (ValueError, csv.Error, yaml.YAMLError, ArithmeticError, RecursionError, TypeError) as exc:
            self.reply({"error": error_message(exc)}, code=422)


def main():
    parser = argparse.ArgumentParser(description="Run the local Promo Optimizer workspace")
    parser.add_argument("--port", type=int, default=8765)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--workbench", action="store_true", help="Run the separate analyst tools")
    mode.add_argument("--inputs", type=Path, action="append", help="Prepared folder. Repeat once per category")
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
    handler = PlannerHandler
    if args.workbench and args.save_html:
        parser.error("--save-html is available for the business planner only")
    if not args.workbench:
        from business_app import build_categories, build_workspace, business_handler, html_bytes, prepared
        try:
            if args.country_demo:
                from scripts.country_example import country_cases
                payload = build_categories(country_cases(volume_demo), _prepare_run, illustrative=True)
            elif args.volume_demo or args.curve_demo:
                datasets = [volume_demo(c, extended=args.curve_demo) for c in ("diapers", "tissues")]
                payload = build_categories(datasets, _prepare_run, illustrative=True,
                                           response_method="catboost" if args.curve_demo else (args.response or "linear"))
            elif args.inputs:
                payload = build_categories([prepared(folder, Inputs) for folder in args.inputs],
                                           _prepare_run, combine=args.combine_independent_offers,
                                           response_method=args.response or "linear")
            else:
                payload = build_workspace(demo(), _prepare_run, synthetic=True)
            page = html_bytes(payload)
            if args.save_html:
                with args.save_html.open("xb") as stream:
                    stream.write(page)
                print(f"Saved {args.save_html}")
                return
            handler = business_handler(PlannerHandler, page)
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
