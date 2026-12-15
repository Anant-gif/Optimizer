# Quarterly demand backtests

Version 0.5.0 adds `backtest_quarters` and the [BacktestReport schema](../schemas/BacktestReport.json). The v1 daily contracts are unchanged. This is a retrospective diagnostic for one country, category and currency. Source snapshots, the company's actual promotion rule and causal identification still require independent verification.

## Combined series

For the [combined example](PRODUCER_HANDOFF.md#synthetic-example-only), run the following after generating the folder. The synthetic prices are explicitly comparable. Confirm the price basis before approving list price on a company series. Use a longer history for multiple complete quarters.

```sh
promo-check outputs/pilot/series.json outputs/pilot/sales.csv --backtest text --approved-reference list_price
```

## Reproduce the example

After installing the package, run these commands from the project root. Use a fresh output directory each time to preserve existing files.

```sh
python scripts/quarterly_example.py outputs/demo
promo-check configs/diapers.yaml outputs/demo/sales.csv --backtest text \
  --plans configs/plan.yaml outputs/demo/plans.csv --approved-reference list_price
python scripts/quarterly_sensitivity.py
```

The example uses synthetic, explicitly comparable prices and a separate file of planned offer dates. Substitute `--backtest json` for the full report. The [expected summary](../examples/quarterly.summary.txt) and [sensitivity results](../examples/sensitivity.csv) are reproducible. To run from Python with the same generated files, use

```python
import csv
from promo_optimizer import DemandSettings, backtest_quarters, load_config

with open("outputs/demo/sales.csv", newline="") as sales, open("outputs/demo/plans.csv", newline="") as plans:
    report = backtest_quarters(
        csv.DictReader(sales), load_config("configs/diapers.yaml"),
        plans=csv.DictReader(plans), plan_config=load_config("configs/plan.yaml"),
        approved_reference="list_price", settings=DemandSettings(lookback_days=56, post_days=7),
    )
print(report.summary())
```

Omit both plan arguments for ordinary demand and placebo checks alone. Missing plans do not imply ordinary days. Only verified historical flags establish ordinary status. Never substitute billed stores for reporting counts. If counts are unavailable, the explicitly unchecked option from [campaign settings](CAMPAIGNS.md) is available.

## Calendar and data boundaries

Each test spans a full calendar quarter within the batch's observed range, starting strictly after its first date. The first day of the quarter is an exclusive training cutoff. Partial quarters are omitted. Missing dates within a series are counted, never imputed. Each model is refit once per quarter. Date, SKU and retailer select a frozen forecast. Held-out volume, ASP, calculated regular price and store counts are excluded from model features.

Before scoring, review executed campaigns using the [campaign checks](CAMPAIGNS.md). Require a complete event and its entire protected post-period inside the quarter. Post-period dates must be present with ordinary flags, usable coverage and no conflicting offer. A campaign crossing a boundary can appear in both quarters as a withheld diagnostic. Never sum withheld fragments. After a standard pack change inside a test quarter, stop comparing that series until the next fit. The JSON retains the frozen forecasts for audit.

A plan must match the batch context, units and price basis. Use a single plan snapshot per day and series. Only approved list-based price cuts with a matching ID, active dates, mechanic, offer and list prices can enter the response analysis. Every decision must precede the quarter. Missing, late or conflicting evidence withholds a response. The unmatched day count checks planned offer days against observations. The current commercial plan or final realized prices cannot stand in for dated snapshots. The contracts cannot prove when historical sellout or corrections arrived. This evaluation is conditional on executed offers matching the plan, so it omits the impact of nonexecution.

## Four ordinary-demand forecasts

1. Calculate the local median of eligible daily volume in the preceding 56 calendar days. Require 14 days.
2. Calculate each local weekday median. Require four occurrences per weekday. Observed zeros count. Keep prior offers and their seven-day post-periods outside the ordinary sample. Also exclude known planned offers and their protected dates.
3. Pool weekday patterns within the category. For each supported series, divide each weekday median by the mean of its seven medians. Take the median normalized value across series for each weekday. Multiply it by the local mean to restore local units. Blend that estimate with the local weekday median, weighting the local median by its observation count and the pooled estimate by the weekday minimum. Require two series with complete supported weeks and positive means.

4. Test a recent sales adjustment. Within the same eligible history take the last 21 calendar days before the cutoff. Require two observations for each weekday. Average the seven recent weekday medians and divide by the longer-window average of weekday medians. Multiply the pooled forecast by the midpoint between this ratio and 1. A 20% recent increase raises the comparison forecast by 10%. Sparse recent history falls back to pooled. A missing pooled forecast remains missing.

The planner and campaign models continue to use pooled forecasts. The recent adjustment is for backtesting only. The quarterly JSON includes ordinary_errors across the matched retailer, SKU and day observations, plus recent_supported_days to distinguish fallback coverage. With the [synthetic historical pilot](HISTORICAL_PILOT.md), the adjustment lowered WAPE in four of nine quarters per category. This does not establish a benefit on company data.

The thresholds are pilot settings. Pooling shares relative patterns and preserves each retailer and SKU's scale. Monday is index zero. The report records method-specific support, then scores all methods on dates where the pooled baseline is available. Signed bias averages forecast minus actual. MAE is the mean absolute error. WAPE divides the total absolute error by total actual volume. A zero denominator or missing support yields null.

For placebo checks, apply the pooled baseline to every complete ordinary Friday–Sunday window within the quarter. No day selection depends on the size of forecast errors. The placebo error describes how much apparent excess could occur on ordinary weekends. It cannot establish an untreated counterfactual for a particular promotion.

## Promotion response

For each qualifying campaign in an earlier completed test quarter, sum its frozen pooled forecasts to get baseline B. Let y be (observed volume − B) / B and d be 1 − planned promo price / approved list price. Use each complete campaign once. Estimate a common slope as Σ(d × y) / Σ(d²). Require positive baselines, at least two distinct retailer–SKU series, two start dates and two observed depths. Suppress fits implying negative demand over the supported range. Use the expanding sample of completed quarters. The initial partial history only supplies ordinary observations.

For the new quarter, a plan at a supported depth has forecast B × (1 + slope × d). Withhold predictions outside the previous depth range. A valid held-out observation can enter a later fit even if its depth was previously unsupported. A campaign with no comparison retailers has no same-SKU concurrent comparison in this batch. The diagnostic lists other retailers with ordinary observations for all active dates. It does not adjust for retailer differences, availability or spillovers.

| Result | Calculation |
|---|---|
| Modeled difference | Plan forecast − B |
| Observed excess | Actual − B |
| Residual | Actual − plan forecast |
| Relative modeled difference | Modeled difference / B |
| Post-period diagnostics | Observed and pooled baseline totals over the protected dates, reported separately |

Campaign error metrics compare plan and baseline forecasts on identical scored event totals per series. The baseline difference measures a model association. Promotion timing, stockouts, post-event effects and retailer decisions can bias it.

## Read the example

The first four campaigns provide response history. The next seven supported predictions are evaluated on later quarters. One additional event at 25% is withheld because the prior range ends at 20%. The April C05 event has a 2,458.25-piece baseline, 3,426.48-piece plan forecast and 3,280 actual pieces. The modeled difference is 968.23 pieces. The observed excess is 821.75 pieces. The residual is −146.48 pieces.

The sensitivity script changes the history length or post-period one at a time. Its errors are weighted by scored dates or events. Counts vary across settings. Compare methods within each row and check coverage before comparing rows. A smaller error on fewer dates cannot establish a better pilot setting. Synthetic results do not establish forecast performance or causal uplift on company data.
