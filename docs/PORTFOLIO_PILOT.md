# Sales shifts, forecast ranges and independent budgets

Version 0.25.0 adds an optional research run. The interactive planner still uses its existing assumptions. All figures here come from invented histories, prices and fees.

```sh
python -m scripts.portfolio_pilot --out outputs/portfolio-pilot
```

Choose a new output directory. The script uses the existing internal records. It requires no producer changes. Each category has two retailers and two products, nine complete quarters, five staggered three-day offers per quarter and seven days of follow-up. The generator plants a direct gain, lower sales of related products and a declining dip after the offer. Demand contains weekday effects and random noise from fixed seeds.

## Reading the four files

- **offers.csv** compares three discounts for one product at one retailer. The direct gain, other SKU at that retailer, same SKU at other retailers, remaining combinations, promoted product after the offer and all peers after the offer sum to net change. The seven daily post columns also appear as one promoted post total. Count that total only once.
- **holdouts.csv** gives earlier-quarter sample counts, forecasts and observed sales minus frozen baseline for each scored historical campaign. Depth is a fraction. Blank range endpoints mean insufficient earlier errors.
- **summary.csv** shows the number of clean events and forecasts. Both mean absolute errors compare against the same observed portfolio excess. The direct-only benchmark assumes no secondary changes. The last columns summarize a separate budget exercise.
- **selected.csv** lists the selected offer, assumed fixed fee and projected net volume for each chosen market. Unselected markets keep the no-offer plan. Values in all files are displayed to four decimal places.

For example, in the simulated 15% diaper offer the promoted pack gains about 3,844 pieces. The portfolio gains about 1,246 pieces over the ten days. The illustrative range runs from a loss of 306 to a gain of 2,799. A positive point estimate can still leave downside risk.

## Modeling and limits

`promo_optimizer.effects.forecast_effects` takes the same historical inputs and simulation case as the linear simulator. Supply every member of one physical portfolio and individual price-cut alternatives without manual adjustments. The function returns eligible historical trials, supported estimates by calendar name and a replay containing daily adjustments. A no-offer alternative is allowed. Missing estimates leave secondary effects unknown even if the original menu assumed zero.

The existing quarterly model supplies frozen weekday baselines and direct response to the approved company discount relative to list price. The consumer discount relative to regular price remains a separate measure. Matched bookings must predate the quarter. Campaign eligibility also depends on observed execution. Require complete ordinary peer records through follow-up, positive baselines, and no conflicting known plans or protected peer dates. A reported zero is data. A missing record or unknown offer status can exclude the event.

For each duration and role, regress fractional sales change against discount depth through the origin. Each event has equal weight. Require at least six examples for each requested role, at least two promoted series, dates and depths, and support for the proposed discount. The promoted member has a separate coefficient for each follow-up day. Peer follow-up uses one pooled coefficient. Allocate each predicted role change in proportion to daily baseline volume. The pooled coefficients can capture gains as well as losses. Differences in product mix, consumer demand, holidays or distribution can resemble switching. The model cannot establish causality.

For each complete quarter, fit and calibrate using earlier quarters only. Divide absolute net forecast errors by the promoted member's active baseline. For the same duration, take the sorted error at rank ceil(0.9 × (n + 1)), counting from one, and multiply by the new active baseline. Withhold the range until nine errors are available. Bound the lower end by a total loss of baseline demand. A range spanning zero flags potential downside. The 90% rank is a target. Coverage may change with demand, assortment, timing or selection. There is no joint portfolio interval or guaranteed coverage.

## Large menus

`promo_optimizer.independent.optimize_independent` takes pre-scored options for a single scope and an explicit selection policy. Supply a complete set of affected retailer and SKU pairs on every option. Equal sets are mutually exclusive. Partial overlap is rejected. Confirm that disjoint sets have independent effects and additive costs. Use joint calendars for interacting offers.

The optimizer retains feasible partial plans by spend and, when capped, active member-days. A cheaper plan with at least the same gain and no more constrained days dominates a more expensive one. This gives one exact solution for the supplied decimal scores. Ties favor lower spend then fewer days. There is no spend rounding. A missing budget returns no decision. A zero budget still permits free offers. The number of retained states can grow quickly with many distinct costs or constraints.

The exercise scales the three forecast gains across 100 hypothetical independent markets per category, each with two retailers and two products. Demand scales range from 80% to 120%. Each market has three offers or no promotion. Fixed fees are INR 500, 850 and 1,300 for 10%, 15% and 20%. The separate illustrative caps are INR 60,000 for diapers and INR 45,000 for tissues. The objective maximizes expected volume even if the downside range crosses zero. Finance approval, actual country objectives, independence and allocation rules remain open.

## Next evidence

Use an authorized combined series to check decision timestamps, scope, coverage, units and eligible campaigns. Verify which products can substitute, how long demand shifts persist and how often the ranges cover later observations. Compare against controls before interpreting changes as incremental sales. Keep production planning and budget decisions separate until those checks are complete.
