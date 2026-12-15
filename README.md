# Promo Optimizer | 0.19.0

Choose a promotion by comparing incremental sales, expected spend and manufacturer contribution against running no promotion. Sample prices, currencies and units are synthetic.

[Download the narrated executive demo](docs/demo/Promo-Optimizer-Narrated.mp4?raw=true) · [Silent version](docs/demo/Promo-Optimizer.mp4?raw=true) · [Decision and assumptions](docs/demo/README.md)

Run `python planner.py --country-demo --save-html countries.html` for the [country planning example](docs/BUSINESS_PLANNER.md#country-objectives-and-category-budgets). Compare volume and contribution objectives for the same sales history. Diapers and tissues have separate budgets. A blank budget leaves the decision open.

Select **Shared budget** in the single-category example to optimize a weekend across two retailers and two SKUs. Change the cap from ₹8,000 to ₹9,000 and test lower sales after the promotion.

Select **Review changes** to compare a proposed calendar with the reference plan. Download the retailer and SKU action list or print the comparison. Use the [producer handoff](docs/PRODUCER_HANDOFF.md) for the two daily exports and a runnable sample.

Run `python -m scripts.historical_pilot --demo --out outputs/demo-check` after installation to check both categories. The [historical pilot guide](docs/HISTORICAL_PILOT.md) covers local producer files and optional model comparison.

For a first historical check, start with a single completed price cut. The [pilot instructions](docs/PRODUCER_HANDOFF.md#first-check-with-one-completed-offer) compare exported sales with dashboard totals. No future plan, financial terms or budget are required.

Run `python planner.py --volume-demo` for the [two-category volume comparison](docs/BUSINESS_PLANNER.md#diapers-and-tissues). Switch between diapers and tissues to see the expected change in pieces or kg and the percentage uplift against no promotion. The example uses synthetic offer histories.

## Launch the planner

From the project root in a Python 3.11+ virtual environment, run

```sh
python -m pip install -e . -c constraints-dev.txt
python planner.py
```

Open [the local planner](http://127.0.0.1:8765/) and choose a retailer, product and timing. Test a budget change or the impact of lost sales. See the [business guide](docs/BUSINESS_PLANNER.md) for a worked decision and prepared inputs. For a standalone example run `python planner.py --save-html offers.html` and open the saved file in a browser. Optional [analyst tools](docs/PREPARATION.md) run separately with `python planner.py --workbench`.

## Compare discount levels

The optional [model comparison](docs/MODEL_COMPARISON.md) shows how much more volume the next discount level might generate. Use the synthetic curve demo and the quarterly benchmark from the project root.

```sh
python -m pip install -e '.[ml]' -c constraints-dev.txt
python planner.py --curve-demo --save-html curves.html
python -m scripts.benchmark_example --save benchmark.json --csv quarterly.csv
```

Open `curves.html` in a browser. The ordinary planner still uses the linear model by default.

## Resume the project

**Current milestone** — The [economics module](docs/ECONOMICS.md) compares complete calendars and selects the highest volume or contribution under an explicit country objective and category budget. The [calendar simulator](docs/SIMULATION.md) compares changes to promotion dates, lengths and discounts. The [quarterly backtest](docs/BACKTEST.md) compares three ordinary forecasts and estimates a pooled response to planned discount depth. The [portfolio comparison](docs/PORTFOLIO.md) reconciles supplied forecasts across related products and retailers. The [roadmap](docs/ROADMAP.md) tracks outstanding work. No real sales data is included.

| Goal | Read |
|---|---|
| Start a new Codex session | [Agent guide](AGENTS.md) and [roadmap](docs/ROADMAP.md) |
| Understand the project | [Business context](docs/BUSINESS_CONTEXT.md) and [decisions](docs/DECISIONS.md) |
| Check assumptions | [Open questions](docs/OPEN_QUESTIONS.md) and [methodology](docs/METHODOLOGY.md) |
| Integrate data at work | [Work agent instructions](docs/WORK_CODEX.md) and [data contract](docs/DATA_CONTRACT.md) |
| Make changes | [Architecture](docs/ARCHITECTURE.md) and [contributing](CONTRIBUTING.md) |

Suggested Codex prompt

> Read AGENTS.md and docs/ROADMAP.md. Start M7 with a local planning interface over the Python simulation and economics APIs. See docs/SIMULATION.md and docs/ECONOMICS.md. Preserve warnings, missing inputs and explicit selection policies. Run the tests and example checks, update the roadmap, and explain any unresolved assumptions.

## Try the three validation examples

From the extracted project directory with Python 3.11+ in a virtual environment, run

```sh
python -m pip install . -c constraints-dev.txt
promo-check configs/diapers.yaml examples/diapers.csv
promo-check configs/tissues.yaml examples/tissues.csv
promo-check configs/plan.yaml examples/plan.csv
python -m unittest discover -s tests -v
```

The diaper example has five valid rows. One has unknown promotion status and zero sales, so expect two warnings. The tissue example has two rows and the plan has two. Exit codes are 0 for no errors, 1 for rejected rows or empty data, and 2 for file, header or configuration errors. Treat any errors as a failed batch. Review warnings before analysis.

## Use the same interface from Python

```python
from promo_optimizer import load_config, validate_csv

cfg = load_config("configs/tissues.yaml")
report = validate_csv("examples/tissues.csv", cfg)
print(report.model_dump_json(indent=2))
```

For iterable mappings use validate_rows(records, cfg). For a single validated object use parse_row(record, cfg). A Sellout object exposes .asp and .mechanic. Duplicate detection is batch-level. Never infer a promotion from ASP alone.

## Profile observed sales

Run the first command for a compact summary. The second reproduces [the weekend JSON](examples/weekend.profile.json) using list price as the approved reference **for this synthetic example only**.

```sh
promo-check configs/diapers.yaml examples/weekend.csv --profile text
promo-check configs/diapers.yaml examples/weekend.csv --profile json --approved-reference list_price
```

R1 sold 50 packs containing 2,000 pieces. Its 20,800 INR in sales gives an average selling price of 416 INR per pack. Thursday was an ordinary day, so the Friday–Sunday campaign has one verified Friday start and three active days. R2 first appears during an offer. Its start is unverified and its ASP is undefined because it sold zero packs.

```python
import csv
from promo_optimizer import load_config, profile_sellout

cfg = load_config("configs/diapers.yaml")
with open("examples/weekend.csv", newline="") as stream:
    profile = profile_sellout(csv.DictReader(stream), cfg)
print(profile.summary())
print(profile.model_dump_json(indent=2))
```

The Python API accepts an iterable of source mappings. It raises ValueError for plans or invalid batches. For CSV files the CLI also checks headers and truncated records. A failed profile produces diagnostics on stderr and no partial output. See the [counting rules and limits](docs/DATA_CONTRACT.md#sellout-profiles).

## Compare historical prices

```sh
promo-check configs/diapers.yaml examples/prices.csv --prices text
promo-check configs/diapers.yaml examples/prices.csv --prices json --approved-reference list_price
```

Use the second command for daily discounts and history details. List price approval applies to this synthetic example only. See the [summary](examples/prices.summary.txt) and [scoring rules](docs/PRICING.md). A history without reporting-store counts requires an explicit choice to run without that coverage check. Keep billed stores separate.

```python
import csv
from promo_optimizer import benchmark_prices, load_config

with open("examples/prices.csv", newline="") as stream:
    report = benchmark_prices(csv.DictReader(stream), load_config("configs/diapers.yaml"))
print(report.summary())
print(report.groups[0].days[-1].windows["56d"])
```

## Review campaign volume

```sh
promo-check configs/diapers.yaml examples/campaigns.csv --campaigns text
promo-check configs/diapers.yaml examples/campaigns.csv --campaigns json --history-before 2026-02-16
```

The first command reproduces the [campaign summary](examples/campaigns.summary.txt). The second freezes training history before 16 February. In the example, W1 records 1,800 pieces against a weekday baseline of 1,200. The difference includes any forecast error. The [campaign guide](docs/CAMPAIGNS.md) explains why three other comparisons are withheld.

```python
import csv
from promo_optimizer import DemandSettings, assess_campaigns, load_config

settings = DemandSettings(lookback_days=56, min_weekdays=4, post_days=7)
with open("examples/campaigns.csv", newline="") as stream:
    report = assess_campaigns(csv.DictReader(stream), load_config("configs/diapers.yaml"),
                              settings=settings)
print(report.summary())
```

## Backtest quarterly forecasts

Generate synthetic history and separate dated plans in a fresh directory. Use the approval option only after confirming comparable list and offer prices.

```sh
python scripts/quarterly_example.py outputs/demo
promo-check configs/diapers.yaml outputs/demo/sales.csv --backtest text \
  --plans configs/plan.yaml outputs/demo/plans.csv --approved-reference list_price
python scripts/quarterly_sensitivity.py
```

The [example summary](examples/quarterly.summary.txt) covers three quarters, 12 offers and 132 placebo weekends. Use `--backtest json` to inspect eligibility, comparison retailers, event volume, forecast errors and post-period totals. See [method and caveats](docs/BACKTEST.md) before interpreting modeled differences.

## Compare the whole portfolio

```sh
python scripts/compare_portfolio.py examples/portfolio.json
```

The [example](examples/portfolio.summary.txt) shows how a hypothetical 500-piece increase on the promoted SKU becomes 230 pieces across the portfolio. The input supplies forecasts for both scenarios, including related SKUs and post-event dates. See the [coverage and overlap rules](docs/PORTFOLIO.md).

```python
from pathlib import Path
from promo_optimizer import PortfolioCase, compare_portfolio

case = PortfolioCase.model_validate_json(Path("examples/portfolio.json").read_bytes())
print(compare_portfolio(case).summary())
```

## Simulate alternative calendars

Reuse the files from [the quarterly example](#backtest-quarterly-forecasts).

```sh
promo-check configs/diapers.yaml outputs/demo/sales.csv --simulate examples/simulation.json \
  --plans configs/plan.yaml outputs/demo/plans.csv --approved-reference list_price
```

Append `--json` for daily forecasts. The [example](examples/simulation.summary.txt) estimates 968.23 extra pieces on the promoted SKU. Assuming 180 pieces of losses elsewhere or later leaves a gain of 788.23 pieces. Unknown effects withhold the portfolio total. See [calendar rules, support and assumptions](docs/SIMULATION.md).

## Compare manufacturer contribution

Reuse the same synthetic files. Add the [economics case](examples/economics.json) to value the full portfolio and compare the named candidates.

```sh
promo-check configs/diapers.yaml outputs/demo/sales.csv --simulate examples/simulation.json \
  --plans configs/plan.yaml outputs/demo/plans.csv --approved-reference list_price \
  --economics examples/economics.json
```

In the [synthetic example](examples/economics.summary.txt), the three-day Friday 10% offer adds ₹519.70 in contribution under a ₹3,000 budget and a three-member-day limit. The example assumes zero other effects. A separate case shows the cost of losing sales on another SKU or later dates. See the [calculation, assumptions and selection rules](docs/ECONOMICS.md). Real financial definitions and budget policy remain open.

## Design

| Layer | Responsibility |
|---|---|
| Company dbt project | Join the correct product versions, aggregate stores, identify campaigns, normalize units and reconcile dashboard totals. |
| configs/ | Map company columns to canonical names for one country, currency, category and dataset. |
| promo_optimizer/config.py | Load YAML and reject missing mappings, incompatible units and unknown options. |
| promo_optimizer/contracts.py | Define observed sellout, proposed plan and validation report. |
| promo_optimizer/validation.py | Parse mappings, check daily grain and count problems. |
| promo_optimizer/profiling.py | Summarize coverage, sales, campaign boundaries and depth support. |
| promo_optimizer/pricing.py | Compare reported prices with rolling benchmarks and track response to list changes. |
| promo_optimizer/campaigns.py | Audit campaign evidence and compare eligible events with weekday demand. |
| promo_optimizer/baselines.py | Compute ordinary volume medians and forecast errors. |
| promo_optimizer/demand.py | Fit pooled weekday patterns and a discount response from earlier events. |
| promo_optimizer/backtest.py | Evaluate calendar quarters, ordinary placebo windows and supported campaigns. |
| promo_optimizer/portfolio.py | Reconcile complete paired forecasts over a common calendar. |
| promo_optimizer/simulation.py | Replay complete calendars from one planning cutoff and report unknown effects. |
| promo_optimizer/economics.py | Reconcile receipts, costs, funding and fees and evaluate feasible calendars. |
| promo_optimizer/cli.py | Validate CSV or print JSON or text reports. |

See docs/DATA_CONTRACT.md for units and field rules. Start work integration with docs/WORK_CODEX.md. The earlier project brief is in docs/BUSINESS_CONTEXT.md. JSON schemas in schemas/ describe canonical fields. Python validators enforce additional cross-field rules. Run python export_schemas.py after deliberate schema changes. Generated with Pydantic 2.13.4.

## Scope and scaling

Validation keeps distinct daily keys in memory. Profiling also retains and sorts the full batch. Use dbt for warehouse-wide uniqueness and reconciliation. Run this package on bounded extracts before commissioning a bulk adapter. Run one complete scenario per plan batch. Imported files have no built-in source authentication or point-in-time guarantees.

Verify source timing and retailer comparison support before interpreting modeled differences. Keep model scoring, simulation and financial logic callable independently of any UI or LLM. Budget policy is open. Market-share optimization is deferred. This version includes baseline benchmarks. Causal uplift modeling, generation of new joint calendars and a warehouse connector remain future work.
