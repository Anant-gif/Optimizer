# Roadmap and resume point

## M0 · Complete in the package

Version 0.1.0 includes configuration, historical and planned daily contracts, validation, CLI, schemas, synthetic fixtures and tests. Real inputs and company rules remain unverified.

## M1 · Complete on synthetic data

Version 0.2.0 adds `profile_sellout(records, config)` and `promo-check --profile text` or `--profile json`. The [weekend example](../examples/weekend.profile.json) covers a Friday–Sunday campaign with one verified start, overlapping retailers, an unverified start, an inferred streak, zero sales, a gap, a store count shift and missing flags. See [how to reproduce it](../README.md#profile-observed-sales) and the [counting rules](DATA_CONTRACT.md#sellout-profiles).

The profiler rejects invalid batches and reports sales totals, ratio-of-sums ASP, weekday counts, event mechanics and depth support by retailer and SKU. The original validation examples are unchanged. Company data, pricing approval and campaign definitions remain unverified.

## M2 · Pricing and campaign checks implemented on synthetic data

Version 0.3.0 adds [daily pricing diagnostics](PRICING.md), three discount measures, rolling benchmarks and list revision lags. The [129-day fixture](../examples/prices.csv) and [summary](../examples/prices.summary.txt) exercise a campaign and a list increase. Tests cover sparse support, fixed cutoffs, pack changes and future sales isolation. No production pricing formula has been selected.

Version 0.4.0 checks campaign starts and ends, interrupted IDs, reporting shifts and price and pack changes. The [campaign fixture](../examples/campaigns.csv) includes an unresolved bonus-only SKU with inconsistent volume. Source checks remain open.

In the authorized work environment, follow [WORK_CODEX.md](WORK_CODEX.md) to trace the existing pricing formula, check campaign boundaries and verify pack conversions. If the formula is unavailable, compare candidate averages of high prices over the preceding three months with the supplied regular price by retailer and SKU. Check dates when list and regular prices differ. Agreement helps identify the current rule. Evaluate benchmark quality separately on held-out ordinary days. Record only sanitized findings here.

## M3 · Synthetic quarterly evaluation implemented, causal validation open

Version 0.4.0 adds daily and fixed-cutoff [ordinary volume benchmarks](CAMPAIGNS.md) and event-level observed differences. The weekday and all-day medians are pilot settings. No causal effect or performance on company data has been established.

Version 0.5.0 adds [rolling quarterly backtests](BACKTEST.md), a pooled weekday model, a campaign response based on dated plans, placebo weekends and [sensitivity checks](../examples/sensitivity.csv). Forecasts use earlier history. Campaign eligibility uses observed evidence. Verify decision timing, coverage, controls and treatment definitions in the authorized work environment before relying on estimates.

## M4 · Paired forecast accounting implemented

Version 0.6.0 adds a [portfolio comparison](PORTFOLIO.md). It reconciles direct, related SKU, retailer and post-event changes from supplied scenario forecasts. Overlapping campaign windows use each daily key once. Substitution, cross-retailer reactions and post-period effects still need estimation and validation.

## M5 · Calendar simulation implemented on synthetic data

Version 0.7.0 adds [calendar replay](SIMULATION.md) from a shared cutoff. The [example](../examples/simulation.summary.txt) compares starts, durations, depths, assumed losses and overlaps. Each calendar uses the same member dates and demand fit. The direct response can remain available when other effects are unknown. Training lacks variation in timing in this example. Real spillover evidence and feasible scheduling rules remain open.

## M6 · Contribution and constrained comparison implemented on synthetic data

Version 0.8.0 adds [manufacturer economics](ECONOMICS.md) for complete M5 calendars. The [example](../examples/economics.summary.txt) compares explicit costs, fees and funding. Tests reconcile a three-day offer by hand and cover missing inputs, ties, overlaps and exact policy limits. Selection requires a stated objective, candidates and forecast budget. Production use still needs finance confirmation of cost basis, sellout conversion, eligible volume, settlement and budget rules. Calendar generation and larger constrained searches remain open.

## M7 · Commercial planning interface

Version 0.13.0 makes the [business planner](BUSINESS_PLANNER.md) the default. Compare timing, spend, volume and incremental contribution under a budget and active day cap. The demo includes no promotion, two assumptions about lost sales and a single-offer break-even funding rate. The [analyst workbench](PREPARATION.md) runs separately and includes mapping drafts, validated projections, baseline coverage and campaign counts at a chosen cutoff.

## M8 · Shared budget pilot

Version 0.14.0 adds bounded independent offer combinations, shared spending and day caps, a weekend sales sensitivity and an [executive walkthrough](demo/README.md). The pilot compares 256 joint calendars. Synthetic terms and loss assumptions require commercial review.

## M9 · Reference plan review and producer handoff

Version 0.15.0 compares each selected calendar with a named reference, summarizes volume, spend and contribution changes, and exports actions by retailer, SKU and campaign. The [producer handoff](PRODUCER_HANDOFF.md) includes a runnable synthetic import with historical sales and archived offers ending at the decision cutoff.

Version 0.15.1 adds a [single historical offer check](PRODUCER_HANDOFF.md#first-check-with-one-completed-offer). It compares historical sales with supplied dashboard totals and optional archived terms. The synthetic check is reproducible without a budget, a future calendar or Finance.

## M10 · Category volume forecasts

Version 0.16.0 adds a [two-category planner](BUSINESS_PLANNER.md#diapers-and-tissues) with independent model fits and full-period uplift percentages. The synthetic example uses pieces and kg. No company data or real-world model performance has been verified.

## M11 · Compare discount responses

Version 0.17.0 adds [CatBoost and linear model comparisons](MODEL_COMPARISON.md), a quarterly scorecard, historical error bands and a breakdown of volume differences across products, retailers and later dates. The business planner compares supplied discounts under the same conditions. The demo uses synthetic histories for both categories. Keep CatBoost optional until real campaigns have been evaluated.

## M12 · Country objectives and separate budgets

Version 0.18.0 adds a [country planner](BUSINESS_PLANNER.md#country-objectives-and-category-budgets). The owner confirmed producer availability for both histories. The planner keeps category budgets separate and supports a volume or contribution objective per country. The demo includes an unknown cap. No company budgets, objective assignments or campaign records have been supplied here.

## M13 · Historical validation runner

Version 0.19.0 adds a [local pilot](HISTORICAL_PILOT.md) for the two producer histories. The default run checks the sample, boundaries, physical units and archive. The optional benchmark reuses the expanding-quarter models independently for each reconciled category. The synthetic run is reproducible. The producer exports and independent dashboard checks are still outstanding here.

### Remaining work

1. Reconcile one completed offer in each producer series using the confirmed dates and prices. Verify units, store coverage, offer revisions, company price basis and which information was known at booking.
2. Run the existing quarterly holdouts on each category. Report campaign coverage, volume bias and forecast error against ordinary-day benchmarks. Use the matched CatBoost and linear comparison on authorized data before choosing a production model. Request additional producer features only for demonstrated gaps.
3. Validate causal uplift with credible controls or experiments. Quantify switching between SKUs and retailers, sales pulled forward and uncertainty. Timing, duration and bonus mechanics need separate support.
4. Obtain the objective for each pilot country and confirm availability and rules for the separate category allocations. Reconcile Finance terms and budget policy against actual settlement. Confirm feasible starts, durations, gaps, price locks and retailer constraints, then compare the optimized plan with the current calendar on an authorized example.

Market-share optimization stays in the backlog.
