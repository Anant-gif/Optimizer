# Campaign checks and ordinary demand

Version 0.4.0 adds `assess_campaigns`, `DemandSettings` and the [campaign report](../schemas/CampaignReport.json). The existing sellout contract and validation reports are unchanged. The campaign report checks a bounded historical batch. It never writes corrected quantities back to the source.

## Read the synthetic example

The [fixture](../examples/campaigns.csv) contains four events at one retailer. See the [text summary](../examples/campaigns.summary.txt). Only W1 passes the pilot checks.

| Day of W1 | Observed pieces | Median for this weekday | Observed excess |
|---|---:|---:|---:|
| Friday | 600 | 400 | 200 |
| Saturday | 720 | 480 | 240 |
| Sunday | 480 | 320 | 160 |
| Total | 1,800 | 1,200 | 600 |

The observed difference is 50% of the estimated baseline. Demand could also have changed because of stock availability, retailer discounts, holidays, selection of campaign dates or forecast error. The report cannot identify how much the manufacturer caused.

- B1 has 48 pieces per pack after a 40-piece standard pack. That gives 20% extra content. Bonus comparisons need a verified standard mapping.
- W2 spans a list revision from 500 to 550. Review the pricing history before combining the days.
- B2 is a bonus-only SKU. Ten packs of 48 imply 480 pieces, while the source says 400. The report retains both numbers and leaves the effective unit price unresolved.

## Pack and event evidence

Compare pack quantity times actual pack content with extended volume only when quantity is packs and volume is pieces, grams or kilograms. Use exact decimal equality. Correct unit conversions and rounding upstream. A missing pack size or mismatch excludes that observation from ordinary history. Observed price per physical unit divides amount by positive, consistent volume. The extra content fraction compares current bonus size to the most recent known standard size within the same country, category, retailer and SKU. A prior observation is only a candidate reference. The library never infers a relationship between different SKUs.

Use the [campaign grouping and start rules](DATA_CONTRACT.md#offers-and-starts). Verify the end from the next calendar day with confirmed ordinary flags or a different known active ID. Keep incomplete boundaries, inactive days carrying IDs, conflicting prices on ordinary boundaries and inferred streaks visible. A repeated ID with gaps or intervening rows is one interrupted event. Observed volume sums active rows only.

Only contiguous straight discounts with verified boundaries qualify for a comparison. Withhold the entire comparison for any event issue, including a changed or missing promo price, an observed list revision, a standard pack change, incomplete weekday support or an offer in the protected period immediately before the start. Known reporting counts must stay constant from the preceding observation through the event. A missing list value cannot establish stability. No list reference is required to compare volumes. Volumes in withheld events remain available for review.

## Pilot settings

| Python setting | Default | Meaning |
|---|---:|---|
| lookback_days | 56 | Calendar days before the target or frozen cutoff |
| min_ordinary_days | 14 | Minimum observations for the ordinary median |
| min_weekdays | 4 | Minimum prior occurrences of the target weekday for its median |
| post_days | 7 | Calendar days reserved after each observed offer |
| min_reporting_stores | 1 | Require reporting evidence, including on zero-sales days |
| history_before | None | Advance daily unless a fixed cutoff is provided |

Each observation contributes once, in its declared volume unit. Admit only confirmed ordinary rows without issues. Keep observed zeros. Skip missing dates, unknown flags, conflicting promo prices, invalid pack extensions and protected post-offer days. A standard pack content change clears volume history. A list revision flags the day without clearing demand history. Neither control establishes comparable distribution over the full window.

If only billed counts exist, leave the reporting-store mapping out. Use `--allow-unknown-coverage` or `min_reporting_stores=None` for an explicitly unchecked analysis. A known zero reporting count still excludes a day. Sales per billed store can conceal part of the observed change.

## Scoring and cutoffs

The two medians use only earlier eligible volumes. Each prediction precedes adding that day's observation. The weekday baseline sums daily medians for the full event. A missing daily estimate withholds the comparison. Observed excess equals observed minus baseline volume. Relative excess divides by total baseline volume and stays null for a zero baseline. A null comparison is different from a zero difference.

Use `--history-before 2026-02-16` to freeze the training window just before 16 February. The demand benchmark keeps this window fixed for later target weekdays. Only ordinary targets on or after the cutoff count toward scores. An event starting before the cutoff is never scored in part. The report retains earlier observations for audit. Observed pack changes can invalidate comparisons after the cutoff. Source publication timestamps and planning snapshots still require upstream verification.

Scores use eligible ordinary days with forecasts. Bias averages forecast minus observed volume. MAE averages absolute errors. WAPE divides summed absolute errors by summed observed volume and stays null when that sum is zero. JSON uses fractions and the summary prints percentages. Shared MAE compares both benchmarks on identical dates. Missing scores and comparisons remain null.

Next, evaluate rolling planning cutoffs and placebo events, then compare a pooled model with these baselines. Use credible controls or experimental evidence to evaluate incremental effects. A synthetic example cannot select a production model.
