# Working example for the producer

The optimizer consumes **one daily series** with sales, promotions and available features together. Use the existing producer pipeline. The sample layout illustrates what the model can read today. Review the actual columns, timing, units and data quality together before agreeing on a final contract or additional validation rules. Keep company data in the authorized work environment.

## Standard producer folder

The [synthetic example](../examples/producer) uses one country, currency and category per folder. There is one observation per retailer, SKU and local date in **sales.csv**. The producer handles joins, overlapping channels, returns, aggregation, unit conversions, campaign identifiers, calculated regular prices and shopper discounts. The optimizer leaves source files unchanged.

| In the same row | How the optimizer uses it |
|---|---|
| Date, retailer, SKU, country, currency, category | Identify the day and product. Preserve text IDs and leading zeros. |
| Sales, brand, segment, pack content, reporting stores | Model volume and check evidence for ordinary days. Supply quantity, amount and total physical volume. |
| Company offer flags, list price, promo price and campaign ID | Describe the executed company offer. A discount observed at checkout alone cannot establish company funding. |
| Optional planned fields and decision_date | Describe the offer as booked, even where execution differs. Share only the daily key with sales. Leave the entire block blank if the original decision is unknown. |
| Other features | Channel, billed stores, sellout price, discounts, margin, gross price, indexes and macro indicators can travel in this file. Unused columns stay out of forecasts and the business page. Confirm timing before modeling with any added field. |

For example, a three-day booking appears on three daily rows. An approved price of 450, executed price of 445 and average shopper price of 440 have different meanings. Keep the first two values in planned_company_promo_price and company_promo_price respectively. Shopper price is amount divided by quantity on positive sales. A mismatch remains visible and can disqualify a campaign from training.

The [example header](../examples/producer/sales.csv) uses these names.

```csv
country,currency,category,date,retailer,sku,company_price_promo,bonus_pack_flag,list_price,company_promo_price,campaign_id,brand,segment,sellout_quantity,sellout_amount,sellout_volume,regular_price,pack_content,reporting_stores,planned_company_price_promo,planned_bonus_pack_flag,planned_list_price,planned_company_promo_price,planned_campaign_id,decision_date
```

**series.json** holds the optimizer settings for scope and units. Here is a synthetic example.

```json
{
  "country": "DEMO",
  "currency": "INR",
  "category": "diapers",
  "volume_unit": "piece",
  "quantity_unit": "pack",
  "price_unit": "pack",
  "company_price_basis": "consumer"
}
```

Use the actual country and three-letter currency. For tissues use `tissues` with extended `kg` or `g`. The company price basis can be `consumer`, `manufacturer` or `unknown`. See the [schema](../schemas/SeriesSpec.json). Leave uncertain prices and flags blank. Optional historical fields such as segment and regular_price may be absent. Only explicitly named booking fields and the daily key enter the archived decision.

The standard headers correspond to [contract fields](DATA_CONTRACT.md). In particular, date means day, retailer and sku preserve text IDs, and the three sellout columns supply sold_quantity, sales_amount and volume respectively. Earlier folders with separate plans.csv and either series.json or YAML mappings remain supported. Use only one source of archived decisions.

## First check with one completed offer

For the first check, one retailer and SKU are enough. Pick a completed straight discount with a reliable company campaign ID, no bonus and stable pack size. Include the preceding 56 calendar days and at least the following day to check boundaries. Keep actual missing days missing. Supply the independent dashboard totals for the same retailer, SKU and active dates in this order — quantity, amount and physical volume.

Start with sales.csv and series.json. Include any available booking terms on their corresponding rows. Without an archive the analyst can check executed sales, but cannot verify what was planned. A calculated retail discount alone does not identify a company offer. No future calendar, Finance inputs or budget are needed for this step.

From the project root, run this example against the synthetic folder generated below.

```sh
python -m scripts.check_pilot outputs/pilot R1 D1 C01 --dashboard 77 33880 3080
```

Replace the folder, retailer, SKU, campaign and optional dashboard totals locally. The sample dashboard values are illustrative. A match means the supplied totals agree exactly. The report shows any export minus dashboard differences, archived discrepancies, pack conversions and store evidence. Review every discrepancy before using the comparison. Output stays local and can contain sensitive identifiers.

For C01 the observed 3,080 pieces exceed the historical weekday baseline of 2,480 by 600 pieces. That difference includes other influences. Retail discount is 1 − 440 / 490, or 10.20%. Company offer and list prices are 450 and 500 per pack. Verify the comparability of these price bases separately. If reporting counts are unknown or pack conversions conflict, the default check withholds the baseline comparison.

## Reading the example

- Use YYYY-MM-DD dates and text IDs with leading zeros intact. Reconcile overlapping channels before totaling. Use consistent units, currency and tax basis. Report observed zero sales as zero. Leave unobserved days out unless a booking exists. For a booking with missing sales leave all three sellout measures blank. A zero in each of those fields represents an observed zero. Leave unknown optional fields blank.
- Use 1 for a confirmed company price cut or bonus and 0 for a confirmed absence in their respective columns. Unknown history flags stay blank. Archived decisions require known flags, the price for a planned cut, and a decision date on or before the offer. For model training use decisions recorded before the forecast quarter. Flag missing archives separately.
- Keep **company** offers separate from the retail discount. The observed discount uses 1 − sellout price / regular price. Sellout price comes from total amount / total quantity when quantity is positive. Keep the calculated regular price separate from the historical list price. Do not use a retail discount flag as evidence of company funding.
- Reporting stores include stores reporting zero sales. Billed stores count only stores that sold this SKU. If only billed counts exist, leave reporting_stores blank and tell the analyst. No extra feature engineering is required for this pilot.

## What the planner and Finance supply

The producer can supply historical sales and offers for both categories. Start the historical check independently of budget discussions. The [budget checklist](ECONOMICS.md#budget-checklist-for-the-team) belongs with Planning and Finance.

Planning supplies the current calendar, alternatives, an explicit no-promotion option, eligible products, dates and decision cutoff in simulation.json. Reuse a campaign ID for the same offer across alternatives. Finance supplies receipts before funding and variable cost per physical unit, funding per promoted unit, one fee per offer, budget and active day limit in economics.json. Confirm settlement covers all promoted units. Leave unconfirmed costs unknown. Omit economics.json for a volume-only review.

Planning checks the declared scope and units. Start with approve_list and unchecked_coverage both false in manifest.json. Confirm list and company prices are comparable before approving list price for planned discounts. Resolve missing store coverage or explicitly document any exception. Never copy sample approvals or rates to a live case.

## Synthetic example only

The sample contains 604 daily rows, including 12 with archived decisions, through 31 March 2026. All terms, list-price approval and assumptions about other sales are illustrative. From the Optimizer project root generate a fresh folder and run the example with

```sh
python -m scripts.producer_example outputs/pilot
python planner.py --inputs outputs/pilot
```

At ₹9,000 choose **Review changes**. The three 10% offers replace two 15% offers, adding one retailer and SKU combination. Estimated spend increases by ₹614.44 and contribution by ₹327.98. At ₹8,000 the two original offers remain. These numbers check the file setup only.
