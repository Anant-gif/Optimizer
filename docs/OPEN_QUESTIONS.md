# Questions to resolve

Record sanitized evidence and update the decision log as answers arrive. These questions do not block synthetic profiling.

| Owner | Question | Why it matters |
|---|---|---|
| Work data team | Are diapers sold as packs or pieces? Is tissue weight already extended? What is the ASP denominator? | Conversion and aggregation |
| Work data team | Do reporting counts include stores with zero sales? Are zero-sales days recorded explicitly? Can we distinguish closures, missing reports, stockouts and returns? | Billed counts alone cannot establish coverage |
| Pricing | Which of the two discounts drives the promo flag? What is the second formula? What threshold, rounding and missing-price rules apply? Were the inputs available when the plan was set? | Distinguish a manufacturer decision from a realized discount |
| Pricing | Are list and promo prices consumer or sell-in prices? Which dates, units, currency and taxes apply? Is list price approved for depth, and which bands are useful? | Defensible discount calculation |
| Pricing | How are the highest prices selected and weighted? Does the window cover three calendar months or a fixed number of days? Does it include the current day or later observations? | Reproduce the existing estimate and check what was knowable at planning time |
| Pricing | Is list price a separate discount reference, a fallback for missing history or an input to regular price? | Identify changes in measured discount caused by switching references |
| Commercial | What confirms a company offer and a genuine non-offer? Start and end dates, approved prices and booking dates are confirmed available. Can archived revisions and execution be matched by campaign ID? | Event definition and historical replay |
| Product | Does the bonus flag mark a SKU, transaction or whole day? Can standard packs and actual contents be matched? | Avoid double counting and mixed days |
| Planning | Which start days, durations, gaps and price locks are feasible? What drives the original decision? | Support and confounding |
| Analytics | Which products and retailers should enter each comparison, and how long can sales shift after a campaign? | Validate portfolio scope and post-period assumptions |
| Analytics | What do Nielsen price indexes cover? When do indexes and macro releases become available? | Point-in-time covariates |
| Finance | What is included in gross price, margin, derived COGS, trade funding and fixed fees? | Manufacturer contribution |
| Finance | Which units receive funding, how are shared fees settled, and when does sellout translate into recognized manufacturer volume? | Check [pilot assumptions](ECONOMICS.md) and avoid duplicate costs |
| Business owner | Which objective applies in each country, incremental physical volume, manufacturer contribution or a trade-off? | Determines how to rank feasible calendars. |
| Business owner | Are diaper and tissue budgets separate? If shared, how should the categories be prioritized? | Combining pieces and kg requires an explicit business rule. |
| Business owner | Is a budget fixed, which costs count, and at which level and period? | The synthetic cap uses forecast spend over the full horizon. Unknown budget withholds selection. |
