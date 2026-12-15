# Decision log | 15 December 2026

| Status | Decision | Reason and implications |
|---|---|---|
| Confirmed | Manufacturer offer is the intervention | Retailers can change consumer prices independently. ASP alone cannot attribute funding. |
| Confirmed | SKU × retailer decisions, usually monthly or campaign-based, planned through next quarter | Score daily demand while comparing feasible campaign calendars. |
| Confirmed | Separate straight discounts and bonus packs | A bonus can change price per diaper without changing pack price. |
| Implemented | Independent Python library, Pydantic, YAML and JSON Schema | Work agent can map actual fields privately. Python validation covers constraints beyond JSON Schema. |
| Implemented | One batch per country/category/currency and plan alternative | Avoid adding incompatible units or duplicating daily keys. |
| Implemented | Separate Sellout and Plan | Observations cannot be supplied as extra plan columns. Source timing still needs checks. |
| Implemented for M1 | Count an identified start only with an observed preceding boundary | First observations and ID-free streaks can overstate start support. See the [campaign rules](DATA_CONTRACT.md#offers-and-starts). |
| M3 pilot | Compare pooled weekday patterns with local medians and fit a common linear response on earlier campaigns | Use dated plans with explicit list approval. [Support and error checks](BACKTEST.md) describe associations and leave causal attribution open. |
| M3 pilot | Use the same-weekday median for descriptive comparisons with straight discounts | Require four eligible weekdays in 56 prior days and protect seven calendar days after offers. Test sensitivity before selecting a baseline. |
| M4 accounting | Compare one joint plan with one supplied alternative over identical member dates | Aggregate each paired prediction once. Leave overlapping attribution unresolved and document assumed spillovers. |
| M5 pilot | Freeze one demand fit across complete calendars | Compare identical dates and members. Withhold totals for unknown secondary effects unless the scenario supplies an explicit assumption. |
| M6 pilot | Compare complete synthetic calendars with explicit unit rates, funding and fixed fees | Select only under an explicit contribution objective and forecast budget. Real margin definitions and budget policy remain open. |
| Business planner | Precompute financial comparisons in Python and serve the business view by default | Keep preparation separate. Show a maximum funding rate only when a single offer has known positive funded volume. |
| M8 shared budget | Combine one option per retailer and SKU only for an explicitly independent menu | Replay complete calendars and charge funding and fees once. Use prepared joint cases when effects interact. |
| M9 plan review | Compare the selected alternative with the explicit reference, including when it falls outside filters or the budget | Preserve the no-promotion benchmark for the headline and the commercial reference for proposed changes. Match by retailer, SKU and campaign ID. |
| First historical check | Allow a sales-only check of a confirmed company campaign before requesting Finance inputs | Show archive discrepancies and dashboard differences separately. The observed weekday comparison cannot validate a prior planning decision or establish causal uplift. |
| Confirmed scope | Include diapers and tissues and rely on producer-prepared series | Start with existing fields. Historical offer dates, approved prices and booking dates are available according to the owner. Verify their meaning and version history on authorized data. |
| M10 volume comparison | Fit each category independently and preserve its declared physical unit | Report percentage change against that category’s own no-promotion volume over identical member dates. Do not add pieces to kilograms. |
| M11 pilot | Keep linear as the default and compare optional CatBoost on the same held-out campaigns | The synthetic response flattens by design. Choose a model only after checking real coverage, bias and errors by quarter and retailer. |
| M11 pilot | Treat changes for other products, retailers and later dates as descriptive | Count each member-date once. Require explicit scenario assumptions for secondary effects until causal evidence is available. |
| M12 owner guidance | Objectives vary by country. Keep diaper and tissue budgets separate. | Confirm each country’s goal, budget availability and allocation rules. Do not borrow unused budget or infer the cap from historical spend. |
| M12 pilot | Support volume and manufacturer contribution as alternative objectives | Volume selection needs complete forecast spend. Missing receipts or costs withhold contribution. No country has been assigned a real objective. |
| M12 data | Producer can supply both historical series | Reconcile the authorized records before reporting accuracy or business results. |
| M13 pilot | Keep historical reconciliation independent of finance and future calendars | The default run checks both producer histories without model training. An explicit benchmark request compares eligible categories independently after sample reconciliation and price approval. |
| M14 initial design, superseded by M15 | The producer prepares the two daily series and declares scope and units once | Use the standard headers in the [handoff](PRODUCER_HANDOFF.md). Keep prior YAML mappings for compatibility. The business UI only presents planning decisions. |
| M14 model inputs | Keep time, unit, coverage and offer checks | Derive scenario depth from approved planned prices. The producer owns regular prices and realized discounts. Never infer company funding or complete coverage from shopper outcomes. |
| M15 owner guidance | Consume one producer series with sales, promotions and other features | Keep archived booking terms distinct from observed outcomes in memory. Review the real sample before agreeing on a producer contract or adding business checks. |
| M15 model comparison | Keep the pooled weekday model for planning | Compare the recent adjustment on matched ordinary days. Results varied across synthetic quarters. |
| M16 budget scenarios | Show each minimum budget that strictly improves the chosen objective | Filter by country, category, scope and day cap. For equal outcomes show the cheapest example first and preserve every tied winner. A missing budget still leaves selection open. |
| M17 mobile access | Render the initial results in the document and reveal interactive controls after startup | A restricted viewer can still display prepared results. Reuse the existing objective ranks, eligibility rules and minimum budgets. Keep source histories out of both views. |
| M18 mobile delivery | Provide one private site for the three synthetic demos | A workspace preview can stop between sessions. Keep the static examples separate from company workflows and retain the single-file export. |
| M19 portfolio pilot | Fit secondary responses on isolated offers and use earlier quarterly errors for ranges. Optimize disjoint groups under explicit independence. | Keep these estimates experimental. Validate switching, follow-up length, coverage and budget rules before changing planner defaults. |
| Deferred by owner | Market-share optimization | Retain country objectives. No share denominator or market model is required for discovery. |

The examples use DEMO, INR, packs, diaper pieces and tissue kilograms for illustration. No real mapping or causal estimate has been verified.
