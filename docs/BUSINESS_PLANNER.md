# Promotion planner

Run `python planner.py` from the extracted project after [installation](../README.md#launch-the-planner). Open the local address it prints. To use the planner offline, run `python planner.py --save-html offers.html` with a new filename and open the file in a browser with JavaScript enabled.

## Phone and file previews

Open the web link in Safari or Chrome. On small screens the initial results appear above the filters. Choose **Shared budget** in the single-offer demo, then try a suggested budget or type an amount. The recommendation updates as you change the budget. The local address on a computer is only available on that computer.

If you see **Read-only preview**, the file viewer may have disabled scripts or the planner could not finish loading. The saved results remain visible. Expand **Compare other plans** to inspect alternatives where supported. Use the original web link in a browser to edit limits, switch scenarios or export CSV.

The preview covers the first scenario at its initial settings, with up to six plans per case. The single-offer example also includes the shared budget. Each country and category has its own results. An unconfirmed budget or incomplete estimates leave the decision open. Treat downloaded files as confidential whenever they contain company information.

## Three connected demos

Use the top navigation on the demo site to switch examples. Each page starts with its own demo settings. Changes stay in the current page. The example forecasts use synthetic histories and illustrative commercial terms.

| Page | Try this |
|---|---|
| Offers | Select **Shared budget**. Compare the current ₹8,000 limit with the next improvement at ₹8,112.24. Open **Review changes** for the retailer and SKU actions. |
| Countries | Compare the two objectives at the same diaper budget. Switch to tissues in Demo A and enter a what-if budget to see a recommendation. |
| Discounts | Choose diapers or tissues and inspect how volume changes at each of five discounts. The chart compares CatBoost with the linear estimate. |

Keep the three HTML files, two scripts and stylesheet together. The default single-file exports remain self-contained. The site generator uses only the bundled demos and accepts no company input folders.

## Country objectives and category budgets

Run `python planner.py --country-demo --save-html countries.html` and open the saved file. The two synthetic countries share identical sales history, prices and commercial terms. Their diaper budgets are both ₹9,000.

| Country | Objective | Selected diaper offer | Extra pieces | Spend | Extra contribution |
|---|---|---|---:|---:|---:|
| Demo A | Volume | 20% off | 3,527.39 | ₹8,907.58 | ₹5,202.00 |
| Demo B | Contribution | 15% off | 2,645.55 | ₹5,349.30 | ₹5,232.88 |

Switch to tissues in Demo A. The budget is unconfirmed, so the planner compares alternatives without selecting a winner. Type 2500 to test a scenario. The 15% offer adds about 16.49 kg while reducing contribution by ₹4.67. Switch to Demo B. Its own ₹2,500 tissue cap applies and the contribution objective selects 10%. Switching countries or categories restores that case’s supplied limits. CSV exports label edited limits as what-if scenarios.

For company cases, repeat `--inputs` once per country and category. A country can have just one prepared category. Each folder has its own dates, currency, history and terms. Use the same confirmed objective across policies for a country. Omit the policy when the objective is unknown. The planner never carries a budget or policy to another case. The existing **Shared budget** example pools offers within diapers only.

## Diapers and tissues

Use `python planner.py --volume-demo` or add `--save-html volume.html`. For prepared cases, repeat the existing input option once per category, for example `python planner.py --inputs outputs/diapers --inputs outputs/tissues`. A single folder still works. Both folders must be authorized for everyone who receives the HTML, because the file contains both sets of prepared alternatives.

Choose a category and select a row to compare volume against no promotion. The category switch resets filters, limits and the inspected row. Export CSV includes the active category, dates, physical unit, baseline and percentage. Each category uses its own historical weekdays, discount response and planning terms. There is no shared budget between categories. A volume-only case does not rank offers by profit.

In the example both SKUs at R1 receive a 15% discount from 17 to 19 April. The forecast includes both retailers and both SKUs from 13 to 27 April. Estimated additional pieces for diapers and additional kg for tissues are shown separately. Each percentage equals 100 times extra volume divided by the full-period no-promotion forecast. Missing forecasts and zero or missing denominators give a dash. The named reference for reviewing calendar changes can be different from no promotion.

## Compare discount levels

After [installing the optional model](MODEL_COMPARISON.md), run `python planner.py --curve-demo`. Select a category, then a discount from 5% to 25%. The chart compares the two forecasts for the same products and dates. The detail beside it shows the additional volume over the previous supplied discount. For example, moving from 20% to 25% adds about 1.54 kg to the synthetic tissue forecast. Whether the increase pays for the discount depends on funding and costs.

For authorized prepared cases use `python planner.py --inputs outputs/diapers --inputs outputs/tissues --response catboost`. The planner needs comparable, explicitly supplied alternatives to draw the curve. Lines connect the available discounts. The forecast can flatten or decrease. A missing curve can mean there is only one comparable price or insufficient campaign history.

## Compare the example offers

1. With retailer R1, product D1, Friday 17 April 2026, three days and ₹3,000, the 10% offer adds about 645 pieces and ₹519.70 of contribution. Expected spend is ₹2,062.24.
2. Try the suggested ₹3,283.83 budget. The 15% offer now fits and adds ₹589.08. Inspect the 20% offer to see how funding on all promoted units can consume the gain from extra sales.
3. Under **Other sales**, choose **Assume lost sales**. No promotion wins. The 15% offer now loses ₹70.92 after allowing for 40 fewer pieces of the other product per active day and 30 fewer pieces of the promoted product on each of the next two days at that retailer.
4. Choose **Any date** or **Any duration** to compare timing. The cap counts each active retailer and product on each date. Two simultaneous offers on distinct products for three days use six days.
5. Inspect a row to see pricing, funding, timing, volume and the contribution calculation. The recommendation stays in place while you inspect alternatives. **Print brief** includes the selected details and current comparison page. **Export CSV** includes all pages in the active view. Multiple offers within a calendar are listed in matching order.

These values are synthetic. The demo compares one offer at a time across two retailers, two SKUs, five start dates, three lengths and three discounts, plus no promotion. It assumes ₹0.60, ₹0.90 and ₹1.40 per promoted piece at 10%, 15% and 20% off list respectively, plus ₹200 per offer. Other effects default to zero. Company funding, regular price methodology and demand accuracy remain unconfirmed.

## Funding negotiations

For one offer with positive funded volume, the maximum break-even rate equals (incremental contribution + current funding expense) / funded volume. The fixed fee is already included. This holds volume, fees and other sales effects constant. The displayed ceiling rounds down to two decimals. For example the 10% offer has an illustrative ceiling of ₹0.76 per piece against an assumed ₹0.60. The budget may impose a tighter limit. A negative ceiling means even zero funding would leave a loss. Plans with incomplete terms, no offers or multiple offers have no single rate.

## Review the proposed calendar

Select **Review changes** for the highlighted row. The headline compares the highest-ranked eligible plan with no promotion. The review compares the selected row with the named reference, even if the reference is outside the filters or over budget. Check the selected status before acting. Differences use unrounded portfolio totals. A dash means a required estimate or term is missing.

At ₹9,000 in **Shared budget**, the example reduces D1 from 15% to 10% at R1 and R2 and adds 10% on D2 at R1. Against the two 15% offers, this adds 375.38 pieces, ₹614.44 of spend and ₹327.98 of contribution. Losing 60 pieces per offer reduces the contribution advantage to ₹117.98. These are illustrative forecasts.

**Download action list** gives one row per retailer, SKU and campaign, including both sets of terms. Retain campaign IDs when revising an offer. Changing an ID produces a removal and an addition. Keep means the offer terms match, even if the forecast changes. **Export CSV** includes whole-plan totals and differences for all rows in the current comparison. **Print brief** prints the action list when expanded and the comparison table and offer details when collapsed.

For prepared calendars set the reference in simulation.json. The [producer handoff](PRODUCER_HANDOFF.md) gives a complete sample. The independent combination command uses no promotion as the reference. Supply complete calendars directly to review against an existing joint plan.

## Use prepared inputs

Run `python planner.py --inputs FOLDER` or add `--save-html offers.html`. Keep private files in an authorized environment. Use the [producer example](PRODUCER_HANDOFF.md#synthetic-example-only) as a working folder.

- Include sales.csv, series.json and simulation.json. Optional manifest.json accepts the booleans approve_list and unchecked_coverage. Both default to false.
- Keep archived terms and decision_date on the corresponding sales.csv row for learning historical offer response. Earlier folders can still supply plans.csv separately and use YAML mappings.
- Include economics.json for financial comparison. Without it the planner compares volume only. Selection requires a volume or contribution policy, named candidates, forecast spend and a budget. Contribution also requires unit receipts and costs. Changing a limit explores a scenario and leaves source files unchanged.

Input checks, [forecasts](SIMULATION.md) and [economics](ECONOMICS.md) run in Python at startup. Only supplied calendars and rates are used for a prepared case. Include an empty calendar as a policy candidate to make no promotion selectable. Filters identify calendars containing a matching offer. Forecasts and costs cover the entire calendar. Missing estimates for a candidate within the active day cap prevent a recommendation. Minimum sufficient budgets round up to cover unrounded forecast spend.

The HTML contains all prepared alternatives and commercial terms, including filtered plans. Treat it, exported comparisons and printed briefs as confidential when using company data. Raw sales and archived plan histories stay outside the page. The local business server serves only the prepared page on loopback.

## Compare budgets

Choose **Compare budgets** to see how the preferred calendar changes as spending limits rise. The first row shows the lowest feasible budget. Subsequent rows show the smallest increase that improves the country's objective under the current filters and active day cap. Select an amount to try it. **Reset** restores the supplied settings.

In the synthetic **Shared budget** example, ₹8,000 selects two 15% offers with forecast spend of ₹7,497.79. The next improvement requires a budget of ₹8,112.24. The difference between that threshold and the current cap is ₹112.24. Forecast spend rises by ₹614.44 because the initial plan leaves part of its budget unused. The new plan adds 375.38 pieces and ₹327.98 of contribution compared with the current winner. Forecast spend displays as ₹8,112.23, while the minimum sufficient budget rounds up to the next cent.

- The next improvement compares with the current best plan. Table gains compare with no promotion. **Review changes** uses the named reference plan.
- The comparison shows one representative per improvement, using the least spend to display ties. The offer comparison still identifies all eligible tied winners. **Within limits** filters the offer list only. The budget comparison includes higher limits for exploration.
- A blank cap leaves the recommendation open. Possible budgets remain visible until a limit is chosen. Incomplete candidates within the day cap block the comparison. No objective means no budget ranking.
- **Download budgets** exports the thresholds, forecast results, assumptions and current limits. **Print brief** includes the table when expanded. All scenarios stay within the active country and category.

## Shared budget

In the example choose **Shared budget**. Each of the four retailer and SKU pairs has four choices for 17–19 April. The planner evaluates all 256 calendars, including no promotion. At ₹8,000 with a 12-day cap it selects two 15% offers. Use **Compare ₹9,000 budget** to see three 10% offers. Each three-day offer consumes three days of the cap. Select **Lose 60 pieces per offer** to test lower sales at the same retailer after the weekend. The single-offer mode has a separate scenario for losses on other packs. See the [executive walkthrough](demo/README.md).

For prepared inputs the normal command still evaluates only supplied calendars. To combine independent choices explicitly, use `python planner.py --inputs FOLDER --combine-independent-offers`. This is appropriate only if the combinations are commercially permitted, settlement terms are additive, and cross-product and cross-retailer effects can be set to zero. Confirm those assumptions with the business first.

The policy must name exactly one empty alternative and a menu of single-offer alternatives. Each proposed offer must have its own matching funding record and assume_zero_remaining enabled. The generator chooses zero or one alternative per retailer and SKU, uses the empty alternative for comparison, and retains the policy budget and active day cap. It rejects adjustments and menus exceeding 100,000 daily member forecasts. For joint fees, linked decisions or interactions, supply complete joint calendars and omit the flag. The filters on imported calendars locate complete plans containing the selected offer. Their totals include all offers.
