# Comparing two portfolio forecasts

Version 0.6.0 adds [PortfolioCase](../schemas/PortfolioCase.json) and [PortfolioReport](../schemas/PortfolioReport.json). The purpose is to reconcile two sets of forecasts over identical retailer, SKU and date combinations. Provide predictions for the joint manufacturer plan and for removing all listed offers. Keep all other scenario assumptions consistent. The routine calculates differences from these supplied predictions. It does not learn substitution, retailer reactions or post-promotion effects.

## Synthetic example

```sh
python scripts/compare_portfolio.py examples/portfolio.json
python scripts/compare_portfolio.py examples/portfolio.json --json
```

The [input](../examples/portfolio.json) describes one two-day price cut, two subsequent days and three retailer–SKU combinations. The twelve rows are hypothetical forecast pairs. This example is independent of the quarterly backtest.

| Scope | With plan | Without plan | Change in pieces |
|---|---:|---:|---:|
| Promoted SKU at the focal retailer | 1,700 | 1,200 | +500 |
| Other SKU at that retailer | 900 | 1,000 | −100 |
| Same SKU at the other retailer | 750 | 800 | −50 |
| Two days following the offer, all members | 2,880 | 3,000 | −120 |
| Portfolio | 6,230 | 6,000 | +230 |

The net change is 230 / 6,000 or about 3.83%. Relative differences are always recalculated from the corresponding totals. A zero baseline leaves the ratio undefined.

## Input rules

- Declare the relevant retailer–SKU combinations in `members`. Include every related product and retailer to be evaluated. The code can check only the declared scope.
- Supply the active `Plan` dates being changed in `offers`. Each campaign ID must be contiguous within its retailer and SKU. Keep one country, category and currency. Every decision must be known by the common `as_of` date, which precedes all offer dates.
- The evaluation dates are the union of active campaign dates and the next `post_days` calendar days after each campaign. The default is seven. Disjoint windows leave intervening dates outside scope.
- Provide exactly one paired forecast for every member on every evaluation date. Both scenarios share one physical unit. Use pieces for diapers or one consistent tissue weight unit. Convert units upstream. Duplicates, missing combinations, extra rows and mixed units fail the comparison.
- `PortfolioCase.model_validate_json` checks input shape. Call `compare_portfolio` for the calendar, unit and coverage checks. Use forecast snapshots from a common cutoff. Historical realized outcomes belong in a separate evaluation.

## Overlap policy

Each member date contributes once. Active targets are direct. Dates with only post-period exposure go to post. For other rows on dates covered by multiple campaign windows, use overlap to avoid assigning an interaction to an individual offer. With a single active campaign, distinguish the same retailer's other SKUs, the same SKU at other retailers and the remaining series. The report records the number of covering events per row.

Role totals and member totals are two views of the same daily rows. Each view reconciles independently to the portfolio total. Adding both views would double the result. If a second promotion overlaps the first, supply predictions for the joint schedule. The arithmetic cannot establish why sales move across products or dates.
