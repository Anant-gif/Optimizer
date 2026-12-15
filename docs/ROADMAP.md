# Roadmap and resume point

## M0 · Complete in the package

Version 0.1.0 includes configuration, historical and planned daily contracts, validation, CLI, schemas, synthetic fixtures and tests. Real inputs and company rules remain unverified.

## M1 and M2 · Campaign eligibility

Earlier releases included standalone profiling and rolling price diagnostics. The producer now owns those tasks. The model retains the [campaign boundary rules](DATA_CONTRACT.md#offers-and-starts).

Version 0.4.0 checks campaign starts and ends, interrupted IDs, reporting shifts and price and pack changes. The [campaign fixture](../examples/campaigns.csv) includes an unresolved bonus-only SKU with inconsistent volume. Source checks remain open.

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

Version 0.13.0 makes the [business planner](BUSINESS_PLANNER.md) the default. Compare timing, spend, volume and incremental contribution under a budget and active day cap. The demo includes no promotion, two assumptions about lost sales and a single-offer break-even funding rate.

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

## M14 · Producer-prepared inputs

Version 0.20.0 uses standard CSV headers and a shared series.json for each country and category. Existing YAML folders remain supported. The mapping wizard, analyst workbench, standalone profiling and price reconstruction were removed. The active product covers modeling, backtesting, optimization and the business planner. See the [handoff](PRODUCER_HANDOFF.md).

## M15 · Combined daily series and baseline comparison

Version 0.21.0 consumes one daily series with sales, promotions and features. The [example](PRODUCER_HANDOFF.md) is provisional. The historical pilot also compares recent and pooled demand on matched ordinary days. Both categories have synthetic tests. The planning model is unchanged.

## M16 · Budget scenarios

Version 0.22.0 adds [budget comparisons](BUSINESS_PLANNER.md#compare-budgets), an export and the next affordable improvement under the selected objective. The planner uses the existing calendar forecasts and commercial terms. Synthetic tests compare the thresholds with complete enumeration. Actual limits, eligible spend and country objectives remain open.

## M17 · Mobile planner

Version 0.23.0 shows prepared results in [phone and file previews](BUSINESS_PLANNER.md#phone-and-file-previews) even when scripts cannot run. Interactive controls appear after startup. Tests cover touch interactions and restricted previews in Chromium mobile emulation. Physical devices and individual attachment viewers still need field verification.

## M18 · Connected demos

Version 0.24.0 builds a [three-page site](BUSINESS_PLANNER.md#three-connected-demos) from the synthetic examples. The standalone business planner still runs locally with prepared inputs. The site has no data upload or storage service. Each demo starts with its own settings.

## M19 · Portfolio effects and larger menus

Version 0.25.0 adds a [synthetic study](PORTFOLIO_PILOT.md) of cross-product changes, retailer shifts, post-offer demand and historical error ranges. An exact optimizer selects among independent groups under budget and optional active-day limits. Pause feature development until authorized histories arrive.

### Remaining work

1. Once an authorized sample arrives, compare the combined columns and their timing with the model's existing checks. Agree on a minimal producer contract and fill any validation gaps. Reconcile one completed offer in each producer series using the confirmed dates and prices. Verify units, store coverage, offer revisions, company price basis and which information was known at booking.
2. Run the existing quarterly holdouts on each category. Report campaign coverage, volume bias and forecast error against ordinary-day benchmarks. Use the matched CatBoost and linear comparison on authorized data before choosing a production model. Request additional producer features only for demonstrated gaps.
3. Validate causal uplift with credible controls or experiments. Quantify switching between SKUs and retailers, sales pulled forward and uncertainty. Timing, duration and bonus mechanics need separate support.
4. Obtain the objective for each pilot country and confirm availability and rules for the separate category allocations. Reconcile Finance terms and budget policy against actual settlement. Confirm feasible starts, durations, gaps, price locks and retailer constraints, then compare the optimized plan with the current calendar on an authorized example.

Market-share optimization stays in the backlog.
