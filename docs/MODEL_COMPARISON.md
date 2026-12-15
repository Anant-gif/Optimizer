# Comparing discount response models

Use this pilot to check two questions. How close were forecasts to actual campaign volume? At the same retailer, products and dates, how much volume might the next discount level add? Forecast accuracy alone cannot establish how much of the observed change was caused by the promotion.

## Run the synthetic example

Use Python 3.11 or later in a virtual environment from the project root. Choose unused output filenames.

```sh
python -m pip install -e '.[ml]' -c constraints-dev.txt
python -m scripts.benchmark_example --save benchmark.json --csv quarterly.csv
python planner.py --curve-demo --save-html curves.html
```

Open the HTML locally and select a discount. The [planner guide](BUSINESS_PLANNER.md#compare-discount-levels) covers prepared alternatives. The CSV has one row per category, quarter and model. The JSON includes retailer scores, campaign predictions, exclusions and volume differences. Keep reports containing company data in the authorized environment.

## Reading the example

Each category has two SKUs and two retailers. Nine synthetic quarters contain 72 campaign records from January 2024 through March 2026. The first eight records supply history. All three methods score the same remaining 64 records in each category.

| Category | No-offer baseline WAPE | Linear WAPE | CatBoost WAPE | Linear mean bias | CatBoost mean bias |
|---|---:|---:|---:|---:|---:|
| Diapers | 31.35% | 3.08% | 2.29% | −8.65 pieces | +91.45 pieces |
| Tissues | 24.42% | 4.16% | 2.40% | −0.57 kg | +0.39 kg |

The generator deliberately makes sales response flatten at deeper discounts. CatBoost reduces absolute errors in this example while overpredicting diapers on average. These numbers describe the synthetic fixture only. Check real campaigns across quarters and retailers before selecting a model.

WAPE is the sum of absolute errors divided by total actual promoted volume, expressed as a percentage in the CSV and a fraction in JSON. It is missing when the denominator is zero. Mean absolute error measures typical error in the category unit. Bias is average forecast minus actual. Positive bias means overprediction. Blank scores mean there is no usable comparison. A campaign can have multiple exclusion reasons.

## How the forecasts are made

1. Run the [quarterly backtest](BACKTEST.md) separately for each country and category. Freeze the ordinary weekday forecasts at the quarter boundary. Require a matched, complete, pre-booked company price cut, comparable approved prices and a positive baseline. Keep the configured post-offer window intact.
2. Use only earlier quarters to train each response model. The model target is actual campaign volume divided by its frozen no-offer baseline, minus one. The existing linear model fits a common discount response. CatBoost gives each campaign one observation and uses retailer, SKU, start weekday, month, duration and planned company discount. The pilot uses 80 trees of depth four, learning rate 0.07, RMSE loss and seed 17.
3. The pilot uses approved company discount depth of `1 − company_promo_price / list_price`. The realized shopper discount `1 − sellout_price / regular_price` remains available for historical analysis. Realized sellout prices, contemporaneous billed stores and actual promoted volume are unavailable to the planning model at booking. Billed stores count stores recording sales and cannot establish reporting coverage.
4. CatBoost requires at least two distinct discount depths, two start dates and two retailer–SKU pairs. It withholds forecasts outside the pooled training depth range or when the predicted volume would be negative. These checks do not establish support for every specific SKU or timing. The comparison scores only events with all three forecasts available. Eligible events enter the training pool after their quarter closes.
5. For each scored campaign, multiply the baseline by one plus the estimated response. Simulations apply that same response to each active day's baseline. The model can learn associations with timing and duration. It cannot verify the causal effect of rescheduling a campaign.

### Error bands and changes elsewhere

For CatBoost, use earlier held-out absolute volume errors divided by each event's baseline. With at least nine errors, take the value at one-based rank `ceil(0.90 × (n + 1))` in ascending order. Multiply it by the new baseline and add and subtract that amount from the forecast, with a floor of zero. The report counts how often the resulting band contained actual sales. A change in the sales mix or time dependence can change coverage. The historical band carries no guarantee for future campaigns.

For physical volume, the shift report includes matched campaigns even during initial training. It compares actual volume with the frozen baseline over the union of active and follow-up days within each quarter. The default follow-up is seven days. Each retailer–SKU–date counts once. Promoted members take priority. Other eligible members are grouped by same retailer, same SKU at another retailer, other series, follow-up or overlapping windows. Missing observations, ineligible days and unclear offer status can withhold the total. A decline elsewhere can reflect switching, stockouts or unrelated changes in demand. The simulator never inserts these differences automatically.

## Evaluate a producer series

First reconcile one [completed promotion](PRODUCER_HANDOFF.md#first-check-with-one-completed-offer) per category. The comparison reuses the two existing daily exports. Confirm the physical units, price basis, plan revisions, complete reporting and information available on the booking date. For a reproducible command using synthetic files, run

```sh
python scripts/quarterly_example.py outputs/q
promo-check configs/diapers.yaml outputs/q/sales.csv --plans configs/plan.yaml outputs/q/plans.csv --approved-reference list_price --benchmark text
```

Use `--benchmark json` for details. For approved data use the authorized mapping and files. Specify list price only after Pricing confirms comparability. Run the same check for tissues independently. Investigate unmatched days, excluded campaigns, persistent bias, errors by retailer and ordinary-day forecast quality before requesting new producer features.

The ordinary planner defaults to linear. For calendar replay add `--response catboost` to `promo-check --simulate`, including when using `--economics`. The simulation and economics reports identify the active method in `response_method`. The simulation's `response` field retains the linear fit for reference. Physical volumes remain separate. Joint ranking requires an approved business objective and budget policy.
