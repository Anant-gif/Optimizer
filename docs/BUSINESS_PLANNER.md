# Promotion planner

Run `python planner.py` from the extracted project after [installation](../README.md#launch-the-planner). Open the local address it prints. To use the planner offline, run `python planner.py --save-html offers.html` with a new filename and open the file in a browser with JavaScript enabled.

## Compare the example offers

1. With retailer R1, product D1, Friday 17 April 2026, three days and ₹3,000, the 10% offer adds about 645 pieces and ₹519.70 of contribution. Expected spend is ₹2,062.24.
2. Try the suggested ₹3,283.83 budget. The 15% offer now fits and adds ₹589.08. Inspect the 20% offer to see how funding on all promoted units can consume the gain from extra sales.
3. Under **Other sales**, choose **Assume lost sales**. No promotion wins. The 15% offer now loses ₹70.92 after allowing for 40 fewer pieces of the other product per active day and 30 fewer pieces of the promoted product on each of the next two days at that retailer.
4. Choose **Any date** or **Any duration** to compare timing. The cap counts each active retailer and product on each date. Two simultaneous offers on distinct products for three days use six days.
5. Inspect a row to see pricing, funding, timing, volume and the contribution calculation. The recommendation stays in place while you inspect alternatives. **Print brief** includes the selected details and current comparison page. **Export CSV** includes all pages in the active view. Multiple offers within a calendar are listed in matching order.

These values are synthetic. The demo compares one offer at a time across two retailers, two SKUs, five start dates, three lengths and three discounts, plus no promotion. It assumes ₹0.60, ₹0.90 and ₹1.40 per promoted piece at 10%, 15% and 20% off list respectively, plus ₹200 per offer. Other effects default to zero. Company funding, regular price methodology and demand accuracy remain unconfirmed.

## Funding negotiations

For one offer with positive funded volume, the maximum break-even rate equals (incremental contribution + current funding expense) / funded volume. The fixed fee is already included. This holds volume, fees and other sales effects constant. The displayed ceiling rounds down to two decimals. For example the 10% offer has an illustrative ceiling of ₹0.76 per piece against an assumed ₹0.60. The budget may impose a tighter limit. A negative ceiling means even zero funding would leave a loss. Plans with incomplete terms, no offers or multiple offers have no single rate.

## Use prepared inputs

Run `python planner.py --inputs FOLDER` or add `--save-html offers.html`. Keep private files in an authorized environment. The folder uses the sample filenames in the optional [analyst workbench](PREPARATION.md) (`python planner.py --workbench`). Choose **Import data** there to download sample inputs, run new scenarios, edit terms or inspect daily forecasts.

- Include sales.csv, sellout.yaml, simulation.json and manifest.json. Use JSON booleans for approve_list and unchecked_coverage. Both default to false.
- Include plans.csv with plan.yaml when using archived decisions. A run export omits source histories. Supply the corresponding histories separately.
- Include economics.json for financial comparison. Without it the planner compares volume only. Selection requires a contribution policy, candidates and budget. Changing a limit explores a scenario and leaves source files unchanged.

Input checks, [forecasts](SIMULATION.md) and [economics](ECONOMICS.md) run in Python at startup. Only supplied calendars and rates are used for a prepared case. Include an empty calendar as a policy candidate to make no promotion selectable. Filters identify calendars containing a matching offer. Forecasts and costs cover the entire calendar. Missing estimates for a candidate within the active day cap prevent a recommendation. Minimum sufficient budgets round up to cover unrounded forecast spend.

The HTML contains all prepared alternatives and commercial terms, including filtered plans. Treat it, exported comparisons and printed briefs as confidential when using company data. Raw sales and archived plan histories stay outside the page. The local business server serves only the prepared page on loopback.
