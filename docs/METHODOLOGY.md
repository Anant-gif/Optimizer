# Measurement and modeling plan

The current release checks inputs, evaluates [ordinary demand benchmarks](CAMPAIGNS.md) and runs [quarterly backtests](BACKTEST.md) with a pooled discount response. The example estimates associations. Causal validation remains open.

## First question

How much additional volume did the manufacturer's planned promotion generate compared with removing that plan and allowing retailers to respond naturally? Keep the same eligible products and evaluation dates in both scenarios. A zero company discount can coexist with retailer discounts.

For a campaign, sum predicted units under the plan and under the counterfactual separately. Subtract baseline from plan and divide the difference by total baseline for relative uplift. Leave percentages undefined when baseline is zero. Report observed minus baseline separately because it includes prediction error.

Example in diaper pieces. Actual sales are 1,800, fitted plan sales 1,750 and predicted baseline 1,200. Modeled uplift is 550 pieces, observed excess is 600, and the prediction residual is 50. If another pack loses 100 pieces and the following week loses another 80, net modeled gain is 370 across that window, assuming those losses are estimated relative to the same counterfactual and counted once.

## Prices and treatment

- Preserve list, approved promo price, existing regular price and sellout ASP. Compare only matching currency, unit, tax and price bases. ASP equals summed amount divided by summed selling quantity. Shifting store mix can move ASP without any shelf-price change.
- If list is the approved reference, planned depth is 1 − promo / list. Consumer discount relative to ordinary selling price is 1 − ASP / regular. A gap between planned and realized prices does not identify party funding. Never infer company treatment from realized ASP.
- A 50-piece pack upgraded to 60 at the same price lowers price per piece by 16.67%. Keep bonus mechanics separate. Exclude mixed and ambiguous days from clean comparisons.
- Have the producer verify the regular price definition upstream. Use only historical data available at each cutoff. Flag persistent shifts and sparse support. The 56-day window and 14 eligible days are test settings.

## Modeling sequence

The current [model comparison](MODEL_COMPARISON.md) uses an ordinary weekday baseline and compares two campaign-level response models. The all-days model and additional covariates below remain research options. Start with the producer's existing series and request more features only when the backtest identifies a gap.

1. Establish simple weekday and historical non-offer demand benchmarks. A baseline trained only on ordinary days can fail when all festivals are promoted.
2. Compare a pooled category model such as CatBoost on all eligible days. Include product, brand, segment, pack size, retailer, planned depth, calendar, seasonality, prior campaign history, available distribution and dated macro or competitor signals. Capture the planning team's pre-decision forecast when available. Never feed same-day actual ASP or realized volume into the company plan model.
3. Score the same dates with and without the company offer. Recompute dependent prices, displays if applicable, promo streaks, lagged discounts and related product exposures. For multiperiod sales lags, freeze history at the cutoff or simulate each scenario recursively. Never carry actual promoted sales into a no-offer baseline.
4. Compare SKU–retailer and SKU–date fixed effects when cross-retailer timing varies. For difference-in-differences, inspect pre-trends and spillovers. If campaigns are synchronized, report what can be identified at brand level. Double machine learning, causal forests and hierarchical pooling are later candidates. None resolves unmeasured selection or missing discount variation by itself.
5. Consider a separate retailer response model only if data quality warrants it. Propagate execution uncertainty when simulating demand. Measure standalone retailer effects only with credible independent variation.

## Evaluation and planning

Use rolling cutoffs matching next-quarter planning. Keep whole campaigns together and protect the post-event window. Report MAE, signed bias and WAPE where observed totals are positive by retailer, offer type and event. Check pseudo-events in ordinary periods, sensitivity to the baseline, and held-out controls or randomized tests where feasible. Forecast scores alone cannot verify incremental impact.

Evaluate substitution across sizes and brands, retailer switching, complementary products, purchase deferral and post-event dips. Aggregate only compatible units. Show historical campaign support alongside any weekday response curve. Compare start dates on the same full calendar horizon.

The [calendar simulator](SIMULATION.md) applies the pooled discount response to each supported active day. It keeps secondary changes as scenario inputs and reports timing combinations absent from training.

The separate [portfolio study](PORTFOLIO_PILOT.md) fits secondary responses and historical error ranges for isolated offers. Its larger budget exercise requires explicitly independent groups.

The [economics pilot](ECONOMICS.md) values every complete calendar using explicit manufacturer receipts before promotion funding, variable costs, per-unit funding and fixed fees. It compares joint outcomes by enumeration under a supplied objective, forecast spend limit and optional active day limit. Confirm actual settlement, eligibility and cost definitions before using business data. No company budget or profit formula has been approved.
