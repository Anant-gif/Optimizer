# Promotion planning pilot · data request

Please prepare two UTF-8 CSV files using the existing reporting pipeline. Start with one country, currency and category, two retailers and two SKUs. Use the sample headers. Supply several months of history including ordinary weeks and completed promotions at different discounts, ending at the agreed planning cutoff. Keep company data in the authorized work environment.

## Files for the data producer

| File | One row per retailer, SKU and local date | What to include |
|---|---|---|
| sales.csv | Observed day | Total sellout quantity in packs, retail sales amount, total volume in pieces for diapers or kg for tissues, actual pack contents, brand and segment. Include historical list price, calculated regular price and company offer terms where known. |
| plans.csv | Archived offer day | Offer terms as recorded at the time, including the decision date and campaign ID. For a three-day offer supply three rows with the same ID. Exclude realized sales, consumer prices and calculated discounts. |

- Use YYYY-MM-DD dates and text IDs with leading zeros intact. Reconcile overlapping channels before totaling. Use consistent units, currency and tax basis. Report observed zero sales as zero. Leave unobserved days out and unknown optional fields blank.
- Use 1 for a confirmed company price cut or bonus and 0 for a confirmed absence in their respective columns. Unknown history flags stay blank. Archived decisions require known flags, the price for a planned cut, and a decision date on or before the offer. For model training use decisions recorded before the forecast quarter. Flag missing archives separately.
- Keep **company** offers separate from the retail discount. The observed discount uses 1 − sellout price / regular price. Sellout price comes from total amount / total quantity when quantity is positive. Keep the calculated regular price separate from the historical list price. Do not use a retail discount flag as evidence of company funding.
- Reporting stores include stores reporting zero sales. Billed stores count only stores that sold this SKU. If only billed counts exist, leave reporting_stores blank and tell the analyst. Keep billed counts, indexes and macro data upstream for this pilot.

## What the planner and Finance supply

Planning supplies the current calendar, alternatives, an explicit no-promotion option, eligible products, dates and decision cutoff in simulation.json. Reuse a campaign ID for the same offer across alternatives. Finance supplies receipts before funding and variable cost per physical unit, funding per promoted unit, one fee per offer, budget and active day limit in economics.json. Confirm settlement covers all promoted units. Leave unconfirmed costs unknown. Omit economics.json for a volume-only review.

The analyst checks the YAML header and unit mappings. Start with approve_list and unchecked_coverage both false in manifest.json. Confirm list and company prices are comparable before approving list price for planned discounts. Resolve missing store coverage or explicitly document any exception. Never copy sample approvals or rates to a live case.

## Synthetic example only

The sample contains 604 sales rows and 12 archived offer days through 31 March 2026. All terms, list-price approval and assumptions about other sales are illustrative. From the Optimizer project root generate a fresh folder and run the example with

```sh
python -m scripts.producer_example outputs/pilot
python planner.py --inputs outputs/pilot
```

At ₹9,000 choose **Review changes**. The three 10% offers replace two 15% offers, adding one retailer and SKU combination. Estimated spend increases by ₹614.44 and contribution by ₹327.98. At ₹8,000 the two original offers remain. These numbers check the file setup only.
