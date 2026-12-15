# Promo Optimizer | 0.25.0

Compare promotion calendars by expected volume, spend and manufacturer contribution. Choose a country and category, compare discounts and print the decision or export a retailer and SKU action list.

[Watch the narrated demo](docs/demo/Promo-Optimizer-Narrated.mp4?raw=true) · [Business guide](docs/BUSINESS_PLANNER.md) · [Producer handoff](docs/PRODUCER_HANDOFF.md)

## Launch the planner

Use a Python 3.11+ virtual environment in the project root.

```sh
python -m pip install -e . -c constraints-dev.txt
python planner.py --country-demo
```

Open [the local planner](http://127.0.0.1:8765/). The synthetic countries use the same sales histories. One maximizes volume and the other maximizes contribution. The diaper and tissue budgets remain separate. A blank budget leaves selection open. Add `--save-html countries.html` to create an offline page instead of starting the server.

Choose **Compare budgets** to see the smallest spending limit that improves the current objective. Try a threshold or download the scenarios. For a [shared budget example](docs/BUSINESS_PLANNER.md#compare-budgets), run `python planner.py` and select **Shared budget**.

## On a phone

Open the hosted planner link in Safari or Chrome to use the controls. Some file viewers block scripts. In that case a saved HTML file shows a [read-only preview](docs/BUSINESS_PLANNER.md#phone-and-file-previews) with the initial forecasts and alternative plans.

## Three connected demos

The [demo site](docs/BUSINESS_PLANNER.md#three-connected-demos) brings Offers, Countries and Discounts together. Build the static files with the optional ML package installed.

```sh
python -m scripts.planner_site outputs/demo-site
```

Use a new folder and open its index.html in a browser. This command generates synthetic examples only. For private company planning use the separate local workflow below.

## Synthetic portfolio study

Run `python -m scripts.portfolio_pilot --out outputs/portfolio-pilot` in a new folder to compare direct gains with [portfolio changes and forecast ranges](docs/PORTFOLIO_PILOT.md). The study also allocates separate example budgets across 100 independent markets per category. These experimental estimates are separate from the interactive planner.

## Use producer data

Use **one combined daily series** per country and category. The [working example](examples/producer/sales.csv) puts sales, executed promotions, dated bookings and other features on the same retailer–SKU–day row in **sales.csv**. The optimizer reads only the fields it uses. A small **series.json** setting declares scope and units. The [handoff](docs/PRODUCER_HANDOFF.md) is provisional until the first real sample. Existing split files and YAML folders still work.

Planning supplies **simulation.json** with the forecast horizon, reference calendar and alternatives. Supply **manifest.json** to record list-price approval and **economics.json** for budgets, funding, fees and any contribution calculations. The [producer example](docs/PRODUCER_HANDOFF.md#synthetic-example-only) generates a complete synthetic folder.

```sh
python -m scripts.producer_example outputs/demo
python planner.py --inputs outputs/demo --save-html offers.html
```

Repeat `--inputs` for additional folders. Keep company files, outputs and offline pages in the authorized environment. The browser receives prepared alternatives, prices, terms and forecasts. The historical sales and archived decisions stay outside the page.

## Model and optimize

| Task | Entry point |
|---|---|
| Check one completed offer per category | [Historical pilot](docs/HISTORICAL_PILOT.md) with `python -m scripts.historical_pilot --inputs data --out outputs/check` |
| Estimate ordinary demand and campaign response | [Quarterly backtests](docs/BACKTEST.md) and [campaign eligibility](docs/CAMPAIGNS.md) |
| Compare linear and CatBoost forecasts | [Model comparison](docs/MODEL_COMPARISON.md) |
| Compare alternative dates, durations and discounts | [Calendar simulation](docs/SIMULATION.md) |
| Check effects across retailers, SKUs and later dates | [Portfolio accounting](docs/PORTFOLIO.md) |
| Optimize by country under a category budget | [Selection rules](docs/ECONOMICS.md#selection-rules) |
| Compare combinations of independent offers within one category | [Shared budget](docs/BUSINESS_PLANNER.md#shared-budget) with `python planner.py` |

To try nonlinear discount curves, install the optional ML dependency.

```sh
python -m pip install -e '.[ml]' -c constraints-dev.txt
python planner.py --curve-demo --save-html curves.html
python -m scripts.benchmark_example --save benchmark.json --csv quarterly.csv
```

Linear response is the default. CatBoost is experimental. All examples use synthetic data. Forecast differences alone cannot establish causal uplift. Secondary sales changes still require explicit assumptions.

## Upgrading from 0.19

The producer owns transformations, regular prices and source profiling. The old workbench, mapping and readiness APIs, price reconstruction and profile commands and their report schemas were retired. The [previous revision](https://github.com/Anant-gif/Optimizer/tree/ace427dd532dde7123e43d53c34f4254ad5a3356) preserves those tools. Model eligibility checks, backtesting, budget optimization and business exports remain available.

[Architecture](docs/ARCHITECTURE.md) · [Development and tests](CONTRIBUTING.md) · [Roadmap](docs/ROADMAP.md) · [Open questions](docs/OPEN_QUESTIONS.md)
