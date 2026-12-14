# Promo Optimizer | 0.1.0

A Python foundation for checking manufacturer promotion data before estimating incremental sellout. Start with one retailer and one product category. All sample names, prices, currencies and units are synthetic.

## Resume the project

**Current milestone** — The input validator works on synthetic data. Next, build the [M1 profiling report](docs/ROADMAP.md). No real sales data is included.

| Goal | Read |
|---|---|
| Start a new Codex session | [Agent guide](AGENTS.md) and [roadmap](docs/ROADMAP.md) |
| Understand the project | [Business context](docs/BUSINESS_CONTEXT.md) and [decisions](docs/DECISIONS.md) |
| Check assumptions | [Open questions](docs/OPEN_QUESTIONS.md) and [methodology](docs/METHODOLOGY.md) |
| Integrate data at work | [Work agent instructions](docs/WORK_CODEX.md) and [data contract](docs/DATA_CONTRACT.md) |
| Make changes | [Architecture](docs/ARCHITECTURE.md) and [contributing](CONTRIBUTING.md) |

Suggested Codex prompt

> Read AGENTS.md and docs/ROADMAP.md. Implement M1 with synthetic fixtures. Run the tests and example checks, update the roadmap, and explain any unresolved assumptions.

## Try the three examples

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

## Design

| Layer | Responsibility |
|---|---|
| Company dbt project | Join the correct product versions, aggregate stores, identify campaigns, normalize units and reconcile dashboard totals. |
| configs/ | Map company columns to canonical names for one country, currency, category and dataset. |
| promo_optimizer/config.py | Load YAML and reject missing mappings, incompatible units and unknown options. |
| promo_optimizer/contracts.py | Define observed sellout, proposed plan and validation report. |
| promo_optimizer/validation.py | Parse mappings, check daily grain and count problems. |
| promo_optimizer/cli.py | Run the same checks locally on CSV and print JSON. |

See docs/DATA_CONTRACT.md for units and field rules. Start work integration with docs/WORK_CODEX.md. The earlier project brief is in docs/BUSINESS_CONTEXT.md. JSON schemas in schemas/ describe canonical fields. Python validators enforce additional cross-field rules. Run python export_schemas.py after deliberate schema changes. Generated with Pydantic 2.13.4.

## Scope and scaling

This is a pilot validator. Memory grows with distinct daily keys. Use dbt for warehouse-wide uniqueness and reconciliation. Run this package on bounded extracts before commissioning a bulk adapter. Run one complete scenario per plan batch. Imported files have no built-in source authentication or point-in-time guarantees.

Next, compare existing regular prices with historical benchmarks, then evaluate campaign coverage and baseline accuracy. Later model incremental units across packs and post-event days. Keep model scoring, simulation and financial logic callable independently of any UI or LLM. Budget policy is open. Market-share optimization is deferred. This version includes no model, optimizer or warehouse connector.
