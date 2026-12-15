# Historical validation for diapers and tissues

Use one country per run. A budget, commercial terms and a future calendar are unnecessary. The producer supplies one combined daily series per category. Declare units in series.json. An analyst supplies the dashboard comparison and any approval to use list price. No new upstream transformations are required.

## Run locally

Use Python 3.11 or later in a virtual environment. From the extracted folder or repository root, install the core package and run the synthetic check.

```sh
python -m pip install -e . -c constraints-dev.txt
python -m scripts.historical_pilot --demo --out outputs/demo-check
```

Keep company files and reports in the authorized workspace. The script reads input files locally. Use different input and output directories and choose a new output path for every run.

```text
data/
  diapers/
    sales.csv
    series.json
    pilot.json
  tissues/
    sales.csv
    series.json
    pilot.json
```

Start with sales.csv and series.json. Use the [producer guide](PRODUCER_HANDOFF.md) for the row definitions, zero-sales days and store counts. Declare scope and units once per folder. Billed stores count stores with a sale and cannot establish reporting coverage. Leave the booking fields blank when the archive is unavailable. Earlier folders with separate plans and YAML mappings remain supported. The first run works without pilot.json.

```sh
python -m scripts.historical_pilot --inputs data --out outputs/first-check
```

Open report.json locally. For each category the script suggests a straight price cut with an ID, preferring usable weekday history and a matching archive. Use the retailer, SKU, campaign ID and dates to look up independent dashboard totals. Alternatively, choose a specific completed offer. The sample is for reconciliation only. It does not determine which other offers qualify for a backtest.

## Reconcile one offer per category

In each category folder, create pilot.json. The following example uses synthetic values for diapers. Enter IDs as text and preserve leading zeros. Supply dashboard totals for the exact same active dates in order of selling quantity, sales amount and physical volume. Use decimal strings for exact amounts. Leave the dashboard field out until the totals are available.

```json
{
  "approve_list": false,
  "sample": {
    "retailer": "R1",
    "sku": "D1",
    "campaign": "Q1-1-1",
    "dashboard": ["71", "33512", "2840"]
  }
}
```

The comparison subtracts dashboard totals from the export. Resolve all differences, including rounding and pack conversion. Check the archive against the observed company offer dates, ID, mechanic and prices. Verify that the recorded decision preceded the quarter and was available to the planner then. Confirm that list price and approved company price share the same unit, tax and price basis before setting approve_list to true. The script ignores planner demo approvals.

For detailed daily evidence, use the [single-offer check](PRODUCER_HANDOFF.md#first-check-with-one-completed-offer). The shopper discount uses sellout price divided by calculated regular price, subtracted from one. The forward-looking model uses approved company prices. Do not supply same-day sales outcomes as planning inputs.

## Compare forecasts when authorized

The first check runs without fitting a response model. For the optional comparison, install the ML dependency and explicitly request the benchmark.

```sh
python -m pip install -e '.[ml]' -c constraints-dev.txt
python -m scripts.historical_pilot --inputs data --benchmark --out outputs/quarterly-check
```

To reproduce the included synthetic benchmark, replace `--inputs data` with `--demo` and choose a fresh output directory. Each category should score 64 of 72 quarterly campaign records. The first eight provide training history.

The combined runner compares models only for a category with a complete sample check, matching dashboard totals and archive, physical volume, known price basis and approved list price. Missing or invalid inputs in one folder leave the other folder usable. The [benchmark](MODEL_COMPARISON.md) trains on earlier complete quarters only and reports shared holdouts. Individual events still require their own eligibility checks. A successful sample check does not verify every record.

## Interpret the output

| File | Contents |
|---|---|
| summary.txt | Coverage, sample status, aggregate differences and any pending checks. Keep this local because totals can be sensitive. |
| report.json | Detailed diagnostics, IDs, dates, archive discrepancies, dashboard differences, day issues and, when available, event forecasts, retailer errors and ordinary-day scores. |
| baselines.csv | Quarterly errors on shared ordinary days for the pooled and recent forecasts. Fallback days use the pooled forecast because recent history was sparse. |
| quarterly.csv | One row per category, quarter and method when a benchmark runs. Read WAPE as a percentage and bias as forecast minus actual in the category unit. |

Exit code 1 signals pending work. Check the follow-up messages and the affected category in report.json. Exit code 2 signals a command or output path problem. Exit code 0 means the requested checks completed without pending items. Review warnings and exclusions even after a successful run.

Missing days are counted inside each retailer–SKU history, from its first through last recorded date. Recorded zero sales remain separate. The protected post-offer window is an expected day exclusion. Quarterly campaign counts can include withheld fragments at a quarter boundary. Avoid adding those counts as unique promotions. Keep pieces and kilograms separate. Review ordinary-day and placebo errors, unmatched plan days, eligibility and bias before deciding whether to change the model. Forecast accuracy cannot establish causal promotional uplift.
