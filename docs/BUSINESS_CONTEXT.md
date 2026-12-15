# Promotion optimization | Project brief and first Codex task

Version 0.4 · 14 December 2026 · Business context supplied by the project owner. Source mappings remain unverified.

## Decision to support

An FMCG manufacturer sets promotions and calendars for tissues and baby diapers. Retailers can apply additional discounts. Identify which products to promote, at which retailers, on which days, for how long and at what depth. Measure the incremental volume first. Add manufacturer contribution profit once finance definitions reconcile.

The first comparison is the company's planned promotion versus removing that promotion while allowing the retailer to respond naturally in either case. A retailer can discount even when the manufacturer does nothing. Estimate the total impact of the company plan, including typical retailer response. Separating retailer funding requires additional evidence.

## Planning decisions confirmed by the owner

- The owner wants both diapers and tissues modeled. The producer supplies a combined daily series with sales, promotions and features. The examples keep categories separate because their volume units differ. Request additional features only when a specific modeling need emerges.
- The owner confirms historical company promotion start and end dates, approved prices and booking dates are available. Verify archived versions, timing, execution and identifier consistency in the authorized environment.
- Company decisions are made for each SKU and retailer. Include country in the context and validate key uniqueness across countries. Brand and retailer totals support evaluation.
- Prices typically change monthly or by campaign. Planning usually extends through next quarter. Daily observations support scoring the days within each candidate plan.
- Most offers are straight price discounts. Some are bonus packs. A bonus pack flag is available. Verify its meaning, grain and coverage.

## Scope for this phase

Focus on historical incremental volume from manufacturer promotions. Check which comparisons the data supports across SKUs, retailers, campaign start days and discount depths. A Friday–Sunday event represents three active days and one start decision. Count both separately.

- Market-share optimization is deferred. Countries may have different objectives. Do not substitute a profit objective for a country targeting share. Nielsen price indexes remain optional demand inputs.
- Plan with separate diaper and tissue budgets. The owner will check whether the team has approved allocations and how they are set. Leave missing budgets unset. No assumption about spending limits is needed to measure historical uplift.
- Profit analysis remains a later step once manufacturer margins, funding and costs reconcile. Neither finance nor budget confirmation blocks the initial pilot.

Pilot straight discounts first. Use the bonus pack flag and verify it against SKU mappings and effective pack contents. An unchanged pack price with extra pieces changes price per piece. Map to comparable units and check incremental cost. Flag ambiguous events separately. Avoid using them as clean baseline days.

## Owner clarification on available history

The owner confirmed that sellout quantity, amount, volume and company promo price are available. The promotion flag comes from a calculated discount. Verify the formula and its inputs before using it to identify manufacturer offers. The source units, timing and records have yet to be checked.

The owner has two discount measures and primarily uses `1 - sellout_price / regular_price` in uplift analysis. This measures realized consumer discount depth. To estimate volume uplift, compare sales under the company plan with estimated sales without that plan, allowing retailers to discount in either case. Confirm which discount drives the promotion flag and how the regular price is calculated.

The owner recalls that regular price may average the highest prices over roughly three months. The exact calculation is unverified. The owner confirmed that historical list prices are available and sometimes used. Keep the supplied regular price and list price separate. Verify whether the list varies by retailer and when revisions became available to planners.

Billed stores count distinct stores selling at least one unit of that SKU that day. Promotions can increase this count. Keep it as an observed outcome and exclude it from same-day planning inputs. For example, if sales grow from 100 to 150 packs and selling stores grow from 10 to 15, both days average 10 packs per selling store. That ratio alone misses the 50-pack increase.

## Data contract to map

These names describe business concepts. For the first task, skip finance and external data if unavailable. Map to existing dbt models, semantic metrics and source fields. Preserve source units and document conversions.

| Concept | Known context and checks |
|---|---|
| date, retailer_id, sku_id | Target unique daily key. About 2–3 years of history reported. Stores submit daily sellout. Verify whether store IDs or reporting counts survive aggregation. |
| category, brand, segment, pack_size | Validate product hierarchy and effective dates. Check changes in pack contents or relaunches. |
| sales_amount, sold_quantity, volume, volume_unit | Diapers use quantity. Verify packs vs individual diapers. Tissues use total weight. Verify unit and whether weight is already extended by quantity. Keep pack counts separately where available. |
| list_price, company_promo_price | Verify consumer vs manufacturer basis, currency, tax, unit, validity dates and scope. Find evidence of scheduled versus executed offers. |
| bonus_pack_flag | Check nulls, dedicated bonus SKUs, mixed retailer days and overlap with price cuts. Preserve separate flags for each mechanic. |
| regular_price, sellout_price | Trace the existing regular price method and ASP calculation. Confirm which quantity divides sales amount. Identify retrospective or future inputs. |
| margin, margin_pct, cogs, gross_price | Trace calculations, finance grain and margin denominator. Mark observed versus derived costs. Verify promotional funding and whether it is already deducted. |
| price_index, macro indicators | Document Nielsen benchmark, price basis, source frequency, publication lag and historical availability. |
| campaign_id, start, end, decision_date | Check the confirmed date fields and campaign keys. Identify how the company groups SKUs and retailers and whether discounts can change mid-event. |

### Unit example

If 10 packs of 40 diapers sell for 4,000 currency units, that is 400 per pack and 10 per diaper. Compare a per-pack promo price with the per-pack ASP. For tissue, 10 packs of 0.5 kg represent 5 kg. Skip conversion when the source already provides total weight. Calculate retailer ASP from summed amount divided by summed corresponding quantity, handling zero denominators explicitly.

## Responsibilities

| Module | Responsibility |
|---|---|
| contracts and validation | Validate keys, price bases, units, coverage and missingness |
| features | Share calendar, prior demand, campaign history and related SKU features across training and simulation |
| models and evaluation | Benchmark baselines, train category demand models, assess uplift assumptions and backtest by time and event |
| simulation | Recompute affected SKU and day features under complete alternative plans |
| financials and optimization | Apply approved manufacturer economics, budgets and calendar constraints |
| api | Serve the frontend, scheduled jobs and optional LLM using the same calculations |

Keep actual company mappings in the work environment. Reuse the dashboard semantic layer for KPI definitions and reconciliation. The LLM can query, orchestrate and explain. Core computations must run independently.

## First task for work Codex

Read this brief and inspect the authorized project, dbt definitions, semantic layer and available source metadata. Perform read-only aggregate profiling where access permits. Leave production data and pipelines unchanged. Produce a local data readiness report before implementing models.

1. Map each concept above to its source, formula, grain, unit and availability at planning time. Mark confirmed, derived, missing or ambiguous. Cite internal definitions in the internal report. Identify any joins that duplicate sales.
2. Check key uniqueness, date coverage, late or missing store submissions, returns, zero-sales days, stockouts and active distribution where possible. Compare reporting coverage in promo and ordinary periods. Distinguish missing records from true zeros.
3. Reconcile one period per category against the dashboard with the same filters. Verify volume, amount and ASP. Explain discrepancies and show one anonymized unit conversion per category.
4. Determine how to identify a company promo and a confirmed no-promo day. Check null, zero and sentinel values. Do not infer retailer funding from ASP. Verify the approved reference price before calculating company discount depth.
5. Count distinct campaigns and active days separately by category, retailer, discount band and weekday. Include campaign start weekdays and duration. Check whether different SKUs and retailers vary independently and if the same SKU has concurrent comparison retailers. Flag overlapping events. If IDs are absent, label any inferred event boundaries provisional.
6. Recommend one pilot category and retailer group based on coverage, price consistency and independent promo variation. Identify which questions cannot yet be answered and who could resolve them.

### Regular price investigation for the pilot

Trace and document the current logic before proposing changes. Identify whether it measures a manufacturer reference price, a shelf price or typical realized ASP. Check pack units, tax, scope, effective dates and look-ahead. Keep the existing production definition intact.

1. Prefer a verified retailer regular shelf price history if available. When only sales data exist, estimate a typical price paid outside company campaigns. Retailer discounts and changing store mix can remain in this proxy. Where store data allow, compare matched stores and aggregate with fixed historical weights.
2. Calculate daily ASP in the same selling unit as the reference. Use only prior days available by the decision cutoff. For an initial benchmark take the median of daily ASPs over the previous 56 calendar days with confirmed no company promotion, confirmed standard pack, valid positive sales and adequate reporting. Give each eligible day one vote. Exclude known temporary retailer offers when targeting a shelf-price proxy. Do not classify events from the price estimate being tested.
3. Test at least 14 eligible days as an initial sufficiency rule. For insufficient history, return missing with a reason and report coverage. Track last eligible date. Flag sustained shifts and confirmed base price changes. Reset history at verified price or pack changes. Avoid silent list-price fallback.
4. Compare with the existing method, a 90th percentile and the most frequent rounded price band. Test 28, 56 and 84 days. Use held-out verified ordinary prices where available. Otherwise report typical paid price errors as proxy checks only. Report bias, absolute error, coverage, stability during campaigns and delay after permanent changes. Treat thresholds as pilot choices.
5. For bonus-only SKUs seek a verified standard-pack mapping. Use total actual contents for effective price per piece or weight. Avoid adding bonus contents twice. Keep bonus-only and mixed offers separate from the initial straight discount evaluation.

### Return format

Produce DATA_READINESS.md and a mapping table in the work environment. Include a short shareable summary with generic names, no raw records, confidential prices or internal identifiers. For inaccessible data, document what was inspected and which checks remain unverified.

| Readiness item | Result to provide |
|---|---|
| Measurement | Diaper quantity basis, tissue weight unit, ASP divisor, reporting coverage |
| Promotion | Decision grain, price basis, regular price method, no-promo rule |
| Variation | Independent campaigns, start weekdays, feasible comparisons |
| Pilot | Recommended scope, limitations, top three unresolved questions |

## Next milestone after discovery

For a supported pilot, compare a simple baseline with a pooled category demand model. Backtest from prior planning dates through the corresponding next quarter, holding out complete future events. Exclude current realized ASP and post-promotion measurements from planning inputs. Assess net volume across related packs and a post-event window. Compare against credible controls or an experiment where feasible. Forecast accuracy alone cannot establish causality. Report category volume separately and combine across categories only in an agreed common measure such as contribution profit.
