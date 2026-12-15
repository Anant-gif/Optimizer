"""Business-only page served locally or saved for offline use."""
import base64
import hashlib
import json
from pathlib import Path

from promo_optimizer import EconomicsCase, evaluate_economics, simulate_calendars
from promo_optimizer.allocation import combine_offers, weekend_review
from promo_optimizer.business import business_options, demo_choices, discount_curves

WEB = Path(__file__).resolve().parent / "web"


def prepared(folder, input_type):
    def read(name):
        return (folder / name).read_bytes().decode("utf-8-sig")

    settings = json.loads(read("manifest.json"))
    if not isinstance(settings, dict):
        raise ValueError("Expected a manifest object.")
    with_plan = (folder / "plans.csv").is_file()
    if with_plan != (folder / "plan.yaml").is_file():
        raise ValueError("Supply plans.csv with plan.yaml, or omit both.")
    return input_type(sales=read("sales.csv"), sales_mapping=read("sellout.yaml"),
                      plans=read("plans.csv") if with_plan else None,
                      plan_mapping=read("plan.yaml") if with_plan else None,
                      simulation=read("simulation.json"),
                      economics=read("economics.json") if (folder / "economics.json").is_file() else None,
                      approve_list=settings.get("approve_list", False),
                      unchecked_coverage=settings.get("unchecked_coverage", False))


def build_workspace(data, prepare, synthetic=False, *, combine=False, response_method="linear"):
    sales, cfg, case, options, _, _ = prepare(data)
    terms = EconomicsCase.model_validate_json(data.economics) if data.economics is not None else None
    if combine:
        if synthetic or terms is None:
            raise ValueError("Provide a prepared offer menu and economics for independent combinations.")
        case, terms = combine_offers(case, terms, assume_independent=True)
    views = []
    for losses in ([False, True] if synthetic else [False]):
        proposed, rates = demo_choices(case, terms, losses) if synthetic else (case, terms)
        sim = simulate_calendars(sales, cfg, proposed, response_method=response_method, **options)
        finance = evaluate_economics(sim, rates) if rates else None
        view = business_options(sim, finance)
        if response_method == "catboost":
            linear = simulate_calendars(sales, cfg, proposed, **options)
            view["curves"] = discount_curves(sim, linear)
        views.append(view)
    workspace = dict(synthetic=synthetic, views=views)
    if synthetic:
        shared = []
        for losses in (False, True):
            joint, prices = weekend_review(case, terms, losses=losses)
            sim = simulate_calendars(sales, cfg, joint, response_method=response_method, **options)
            shared.append(business_options(sim, evaluate_economics(sim, prices)))
        workspace["shared"] = shared
    return workspace


def build_categories(inputs, prepare, *, combine=False, illustrative=False, response_method="linear"):
    """Fit each category separately, preserving its units, history, terms and policy."""
    countries = {}
    objectives = {}
    for data in inputs:
        workspace = build_workspace(data, prepare, combine=combine, response_method=response_method)
        view = workspace["views"][0]
        country, category = view["country"], view["category"]
        categories = countries.setdefault(country, {})
        objective = view["objective"]
        if objective and objectives.setdefault(country, objective) != objective:
            raise ValueError("Use one planning objective per country. Omit the policy when unconfirmed.")
        if category in categories:
            raise ValueError("Supply only one prepared folder per country and category.")
        categories[category] = workspace
    if not countries:
        raise ValueError("Supply a prepared category.")
    if len(countries) == 1:
        return dict(categories=next(iter(countries.values())), illustrative=illustrative)
    return dict(countries=countries, illustrative=illustrative)


def html_bytes(workspace):
    def text(name):
        return (WEB / name).read_text(encoding="utf-8")
    payload = json.dumps(workspace, default=str, ensure_ascii=True, separators=(",", ":"))
    payload = payload.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return (text("business.html").replace("/*STYLES*/", text("business.css"))
            .replace("/*CODE*/", text("business.js")).replace("/*DATA*/", payload)).encode()


def business_handler(base, page):
    script = page.split(b'<script id="planner-code">', 1)[1].split(b'</script>', 1)[0]
    digest = base64.b64encode(hashlib.sha256(script).digest()).decode()

    class BusinessHandler(base):
        page_policy = (f"default-src 'none'; img-src data:; script-src 'sha256-{digest}'; "
                       "style-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")

        def do_GET(self):
            if not self.trusted():
                return self.reply({"error": "Use the local planner address."}, code=403)
            if self.path != "/":
                return self.reply({"error": "Unknown resource."}, code=404)
            self.reply(page, "text/html; charset=utf-8")

        def do_POST(self):
            self.reply({"error": "Prepared plan only."}, code=405)

    return BusinessHandler
