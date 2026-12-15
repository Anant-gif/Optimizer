# Contract v1

This page describes the existing internal model records. Finalize the external data contract and validation rules after reviewing an authorized sample. The [combined series](PRODUCER_HANDOFF.md) carries observed sales and optional archived decisions on one row. The reader passes them to the models as separate records, each unique by country, retailer_id, sku_id and day. One batch covers one country, category and currency. Use a separate [simulation case](SIMULATION.md) for named alternative calendars. The [producer handoff](PRODUCER_HANDOFF.md) defines the CSV names and series.json declaration. Legacy YAML aliases remain supported. Field names below are the internal contract names.

The optional [economics case](ECONOMICS.md) supplies separate manufacturer terms per physical unit and fees per offer window. Keep these fields outside the sellout and daily plan contracts.

## Required fields shared by both internal records

| Field | Interpretation |
|---|---|
| country, currency, category | Match config exactly. Currency is a three-letter uppercase code. Supported categories are diapers and tissues. |
| day | Local business date in YYYY-MM-DD form. |
| retailer_id, sku_id | Nonempty strings. Preserve leading zeros. |
| company_price_promo | Manufacturer straight price cut. Use 1, 0 or blank for unknown in history. |
| bonus_pack_flag | Additional pack content. Use 1, 0 or blank for unknown in history. |

Optional shared fields are list_price and company_promo_price (positive in configured price_unit) and campaign_id (identifier). Use blanks for unavailable prices. Verify sentinel values upstream. A plan also requires decision_date on or before day, known flags and a company_promo_price exactly when a price cut is planned. Plan columns are strictly limited to mapped inputs.

## History only

| Field | Required | Meaning |
|---|---|---|
| brand | Yes | Brand identifier or label |
| sold_quantity | Yes | Denominator in quantity_unit for consumer ASP |
| sales_amount | Yes | Retail sellout value in the batch currency |
| volume | Yes | Already extended daily target in volume_unit |
| segment | No | Product segment |
| pack_content | No | Actual amount per pack in volume_unit, including bonus contents |
| regular_price | No | Existing regular price, in price_unit. Verify its source before use. |
| reporting_stores | No | Distinct stores reporting for this observation |

Reporting stores can include stores that reported zero sales. Billed stores only count stores with sales. If only billed counts are available, omit the optional `reporting_stores` mapping. Billed counts can travel as unused features. A missing reporting count leaves coverage unknown.

For a discount-derived promotion flag, verify the reference, compared price, threshold and missing-value rules before mapping it to `company_price_promo`. A discount based on realized sellout price alone cannot establish a manufacturer offer. Keep unresolved history flags blank.

Aggregate amount and quantity over stores before division. Ten packs sold for 950 with total weight 5 kg yield ASP 95 per pack and a target of 5 kg. Do not multiply the total by pack size again. Diaper volume can represent packs or pieces. Tissues allow g or kg. Unit conversion belongs upstream. If quantity and volume have the same unit, expose them under two aliases with equal values. Split incompatible batches. Confirm comparable currency, tax treatment, price basis and units before calculating discounts. The package never infers who funded a price gap.

Use complete, nonnegative sales observations. Separate returns upstream and reconcile exclusions. Missing observations stay missing. Zero quantity with zero amount and volume is a valid observed row with undefined ASP. Mandatory numeric blanks are rejected. Optional price fields may be omitted. Legacy YAML mappings require every mapped header. Historical extra columns are ignored.

## Interpretation

| Price cut | Bonus | Label |
|---|---|---|
| 0 | 0 | no_company_offer |
| 1 | 0 | price_cut |
| 0 | 1 | bonus |
| 1 | 1 | combined |
| Unknown | 1 | bonus_price_unknown |
| Other incomplete pair | | unknown |

Only confirmed ordinary packs with no company offer are candidates for baseline analysis. Retailer discounts, stockouts, coverage changes and post-promo effects can still affect them. An accepted row only passes structural checks. Keep mixed store-day offers unresolved unless an approved upstream rule distinguishes them.

## Output

The report counts input rows, accepted and rejected records, offer labels among accepted rows, warning occurrences and first error per rejected record. Up to ten examples identify one-based record positions. The first valid occurrence of a repeated key is counted once. Reject the whole batch if errors exist. The checker does not impute missing days, calculate uplift or write to the source.

The [campaign report](CAMPAIGNS.md) adds pack reconciliation and demand diagnostics. Review its issues even when every row passes structural validation.

The [quarterly report](BACKTEST.md) accepts separate sellout and plan batches under these contracts. Supply one unambiguous dated decision per planned day. The response analysis requires a decision before the test quarter.

[Portfolio comparisons](PORTFOLIO.md) use a separate paired forecast contract with an explicit member list, cutoff, active plan rows and post-period length.

## Offers and starts

Either flag set to true establishes an active day. An incomplete pair also counts toward unknown flags. With neither flag true, an incomplete pair provides no evidence of activity or an ordinary day. Daily labels retain the distinctions in the interpretation table above.

Count each campaign ID once per group, even if active observations are separated by gaps. First and last dates describe observed activity only. Active days exclude gaps. An event with any incomplete active pair is unknown. Different fully known mechanics within one event give mixed. A combined day has both flags true.

| Start status | Evidence at the first active observation |
|---|---|
| verified | Yesterday was a confirmed ordinary day or an active day with a different known campaign ID. |
| first_in_window | The first observation for this retailer and SKU is already active. |
| after_gap | Yesterday is missing within the observed range. |
| uncertain | Yesterday's flags or campaign identity leave the boundary unresolved. |
| inferred | No campaign ID. Consecutive active days without IDs form a provisional streak. |

The producer assigns campaign IDs. The model checks observed starts and ends against neighboring days and withholds ambiguous campaigns. Keep the original decision date and execution evidence separate.

## Price depth

For a confirmed straight discount, set `approved_reference="list_price"` only after checking price basis, unit, currency, tax, scope and dates. Simulation computes 1 − planned company price / list price for the scenario. Realized shopper prices and discounts stay outside the model inputs. The producer owns regular-price calculation.
