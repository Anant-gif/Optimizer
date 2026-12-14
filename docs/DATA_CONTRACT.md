# Contract v1

One batch covers one country, category, currency and dataset. A history row or a plan row is unique by country, retailer_id, sku_id and day. A plan is a separate proposed calendar. Submit alternative scenarios separately. Keep the YAML alongside the data as its unit declaration.

## Required fields shared by both inputs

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

Aggregate amount and quantity over stores before division. Ten packs sold for 950 with total weight 5 kg yield ASP 95 per pack and a target of 5 kg. Do not multiply the total by pack size again. Diaper volume can represent packs or pieces. Tissues allow g or kg. Unit conversion belongs upstream. If quantity and volume have the same unit, expose them under two aliases with equal values. Split incompatible batches. Confirm comparable currency, tax treatment, price basis and units before calculating discounts. The package never infers who funded a price gap.

Use complete, nonnegative sales observations. Separate returns upstream and reconcile exclusions. Missing observations stay missing. Zero quantity with zero amount and volume is a valid observed row with undefined ASP. Mandatory numeric blanks are rejected. A regular-price or list-price field can be omitted by removing its YAML mapping. Every mapped header must exist. Historical extra columns are ignored.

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
