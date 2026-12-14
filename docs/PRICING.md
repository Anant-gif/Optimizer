# Comparing daily price references

Version 0.3.0 adds `benchmark_prices` and the [PriceReport schema](../schemas/PriceReport.json). The input contract stays at v1. Use a bounded sellout extract with comparable consumer prices, consistent tax treatment and the same unit for prices and selling quantity. Reject a failed validation batch. Group by country, category, retailer and SKU. The whole batch has one country, category and currency.

## Read the synthetic example

[The fixture](../examples/prices.csv) spans 129 days. [The summary](../examples/prices.summary.txt) scores 126 ordinary days. All methods have a value on 112 of those days. The remaining three observations in the full history belong to a straight discount campaign.

On 25 March, sellout was 400 INR per pack, the supplied regular price was 480, the approved company offer was 425 and the list price was 500.

| Daily measure | Formula | Example |
|---|---|---|
| Company discount | 1 − company promo price / list price | 15% |
| Consumer discount | 1 − ASP / supplied regular price | 16.67% |
| Discount versus list | 1 − ASP / list price | 20% |

Keep the three measures separate. ASP is sales amount divided by selling quantity. The two ASP comparisons require positive ASP, a confirmed standard pack and the relevant reference. Negative values indicate ASP above the reference. An unknown company flag does not become a known offer from this calculation. The company discount uses the [M1 approval rules](DATA_CONTRACT.md#price-depth), including explicit list approval. No estimate fills an absent list or regular price. JSON records fractions as decimal strings and missing values as null.

On 1 April, list rose from 500 to 550. Ordinary ASP rose by 50 that day. The supplied regular price took eight days and the 56-day median took 27 days to move by at least 25. This example shows how a slow reference changes apparent discount depth. It provides no evidence of which method performs best for actual retailers.

## Source checks

Supply the list price effective on each sale date at the correct retailer scope. Resolve overlapping revisions upstream. Leave missing prices blank. Check currency, pack basis, source timing and price comparability before interpreting differences. A manufacturer or unknown price basis, or a price unit different from the selling unit, fails this comparison.

The history must identify company cuts and ordinary days independently of the benchmark being tested. An ordinary observation has both offer flags false, no conflicting company promo price, positive quantity and amount, and enough reporting stores. Each eligible day has one vote. Day-level exclusions explain omissions. The ordinary ASP can include retailer discounts and store mix changes.

By default, require at least one reporting store. This pilot check only confirms a positive count. Set a justified threshold with `min_reporting_stores` in Python. If only billed stores are available, omit the reporting-store mapping. The default then gives no eligible days. For an explicitly unchecked comparison pass `--allow-unknown-coverage` or `min_reporting_stores=None`. Billed stores count only stores with sales.

## History and estimates

Each window includes its lower bound and excludes the target date. The 28, 56 and 84 day windows use calendar days, including gaps. The three-month window starts on the same day of the month three months earlier, clamped to the earlier month end if necessary. Each window returns the eligible count and most recent eligible date. Fewer than 14 eligible observations by default gives an empty estimates mapping and `insufficient_history`. The Python argument `min_days` changes this pilot threshold.

| Method | Daily calculation |
|---|---|
| Median | Middle ASP or mean of the two middle values |
| P90 | Sorted ASP at one-based rank ⌈0.9 × count⌉ |
| Upper-tail mean | Average of the highest ⌈count / 10⌉ ASPs, counting repeated prices |
| Rounded mode | Most frequent ASP rounded half up to 0.01 currency units, choosing the lower band on ties |

The upper-tail rule is an experiment. The existing formula still needs verification. Confirm that the two-decimal band suits the currency. A change between observed standard pack contents clears history. Temporary bonus contents do not reset it. Ensure stable identifiers upstream when pack metadata is absent. List changes alone leave history intact. Only enable `reset_on_list_change=True` or `--reset-on-list-change` if changes between known list values identify verified base price changes.

By default the comparison advances one day at a time. For a fixed cutoff, `history_before=date(2026, 4, 1)` or `--history-before 2026-04-01` excludes April onward from rolling history and starts error scoring on 1 April. Older observations still expire. A pack change stops comparison with the old pack even after the cutoff. The optional list reset uses only pre-cutoff lists. The report retains observed outcomes, supplied references and revision diagnostics for the full extract. Keep them out of planning inputs. Contract v1 lacks publication and revision timestamps. Backtests need upstream snapshots containing only information available at the decision date.

## Scores by retailer and SKU

- **Days** counts eligible ordinary dates with a reference. Divide by the group's ordinary day count for coverage if the denominator is positive.
- **Bias** averages reference minus ordinary ASP. **MAE** averages the absolute differences. **Shared MAE** uses only ordinary dates with every reference available. Missing support gives null, shown as a dash.
- **Regular gap** averages the absolute difference from supplied regular price on paired ordinary dates. JSON includes the pair count. Agreement helps investigate the existing formula. Evaluate price quality separately.
- **Campaign stability** measures mean absolute reference movement over adjacent price-cut days with the same known campaign ID and comparable pack. JSON includes the pair count.
- **List revision lag** uses consecutive dates with different known lists. For each method and ordinary ASP, count calendar days to the first value that moves at least half the signed list change from its own prior-day value. Stop at a gap, missing list, new revision, standard pack change or extract end. JSON includes the observation end. Null means the baseline was missing or the threshold was never observed. The half-change threshold is a pilot diagnostic.

These errors use ordinary daily ASP as a proxy. Supplied references may incorporate the target day itself. Verify with independent ordinary prices where available before choosing a method. Neither the discounts nor the error measures estimate incremental volume.
