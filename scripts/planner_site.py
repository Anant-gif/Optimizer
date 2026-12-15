"""Build a self-contained static site from the three synthetic planning demos."""
import argparse
from pathlib import Path

import planner
from business_app import WEB, build_categories, build_workspace, html_bytes
from scripts.country_example import country_cases

PAGES = {
    "index.html": "Offers",
    "countries.html": "Countries",
    "curves.html": "Discounts",
}


def _pages():
    yield "index.html", build_workspace(planner.demo(), synthetic=True)
    yield "countries.html", build_categories(country_cases(planner.volume_demo), illustrative=True)
    cases = (planner.volume_demo(category, extended=True) for category in ("diapers", "tissues"))
    yield "curves.html", build_categories(cases, illustrative=True, response_method="catboost")


def _navigation(active):
    links = []
    for filename, label in PAGES.items():
        current = ' aria-current="page"' if filename == active else ""
        links.append(f'<a href="./{filename}"{current}>{label}</a>')
    return '<nav class="wrap demos" aria-label="Planning demos">' + "".join(links) + "</nav>"


def build_site(folder):
    """Only demo generators are accepted. Never mix a deployment with an existing folder."""
    pages = {}
    for name, data in _pages():
        if not (data.get("synthetic") or data.get("illustrative")):
            raise ValueError("Only synthetic demos can be included in the planner site.")
        pages[name] = html_bytes(data, navigation=_navigation(name), external_assets=True,
                                 title=PAGES[name] + " · Promo Optimizer")
    folder.mkdir(parents=True, exist_ok=False)
    for name, page in pages.items():
        (folder / name).write_bytes(page)
    for name in ("business.css", "budget.js", "business.js"):
        (folder / name).write_bytes((WEB / name).read_bytes())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="New output directory")
    build_site(parser.parse_args().folder)
