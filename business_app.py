"""Business-only page served locally or saved for offline use."""
import base64
import hashlib
import json
from html import escape
from http.server import BaseHTTPRequestHandler
from pathlib import Path

from planner_snapshot import snapshot
from promo_optimizer import EconomicsCase, evaluate_economics, simulate_calendars
from promo_optimizer.allocation import combine_offers, weekend_review
from promo_optimizer.business import business_options, demo_choices, discount_curves

WEB = Path(__file__).resolve().parent / "web"


def build_workspace(data, *, synthetic=False, combine=False, response_method="linear"):
    sales, cfg, case, options = data.model_inputs()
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
        workspace["defaults"] = dict(retailer="R1", sku="D1", start="2026-04-17", duration="3")
        shared = []
        for losses in (False, True):
            joint, prices = weekend_review(case, terms, losses=losses)
            sim = simulate_calendars(sales, cfg, joint, response_method=response_method, **options)
            shared.append(business_options(sim, evaluate_economics(sim, prices)))
        workspace["shared"] = shared
    return workspace


def build_categories(inputs, *, combine=False, illustrative=False, response_method="linear"):
    """Fit each category separately, preserving its units, history, terms and policy."""
    countries = {}
    objectives = {}
    for data in inputs:
        workspace = build_workspace(data, combine=combine, response_method=response_method)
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


def html_bytes(workspace, *, navigation="", external_assets=False, title="Promotion planner · Promo Optimizer"):
    def text(name):
        return (WEB / name).read_text(encoding="utf-8")
    payload = json.dumps(workspace, default=str, ensure_ascii=True, separators=(",", ":"))
    payload = payload.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    template = text("business.html").replace("<!--TITLE-->", escape(title))
    template = template.replace("<!--NAV-->", navigation)
    if external_assets:
        style = '<link rel="stylesheet" href="./business.css">'
        scripts = '<script src="./budget.js"></script><script src="./business.js"></script>'
    else:
        style = "<style>" + text("business.css") + "</style>"
        scripts = '<script id="planner-code">' + text("budget.js") + "\n" + text("business.js") + "</script>"
    before, after = template.replace("<!--STYLES-->", style).split("<!--SNAPSHOT-->")
    after = after.replace("<!--CODE-->", scripts)
    return (before + snapshot(workspace) + after.replace("/*DATA*/", payload)).encode()


def business_handler(page):
    script = page.split(b'<script id="planner-code">', 1)[1].split(b'</script>', 1)[0]
    digest = base64.b64encode(hashlib.sha256(script).digest()).decode()

    class BusinessHandler(BaseHTTPRequestHandler):
        page_policy = (f"default-src 'none'; img-src data:; script-src 'sha256-{digest}'; "
                       "style-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")

        timeout = 30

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
            if self.path != "/":
                return self.reply({"error": "Unknown resource."}, code=404)
            self.reply(page, "text/html; charset=utf-8")

        def do_POST(self):
            self.reply({"error": "Prepared plan only."}, code=405)

    return BusinessHandler
