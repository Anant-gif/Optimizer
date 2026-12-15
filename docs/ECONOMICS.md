# Manufacturer contribution and calendar selection

Version 0.8.0 values complete [simulation calendars](SIMULATION.md) using separately supplied manufacturer economics. The example assumes sellout volume converts one for one into manufacturer volume during the same period. Inventory changes, timing of sell-in, returns, taxes, eligibility for reimbursement and actual settlements require reconciliation before business use.

## Reproduce the comparison

After installation, generate the synthetic sellout and plan files once in a fresh directory. Skip the first command if the quarterly example files already exist.

```sh
python scripts/quarterly_example.py outputs/demo
promo-check configs/diapers.yaml outputs/demo/sales.csv --simulate examples/simulation.json \
  --plans configs/plan.yaml outputs/demo/plans.csv --approved-reference list_price \
  --economics examples/economics.json
```

Add `--json` to inspect the [report contract](../schemas/EconomicsReport.json), including costs, funded volumes, fees, forecast warnings and selection status. Omit `--economics` to save the daily simulation separately. The Python interface takes an existing M5 report.

```python
from pathlib import Path
from promo_optimizer import EconomicsCase, evaluate_economics

terms = EconomicsCase.model_validate_json(Path("examples/economics.json").read_bytes())
economics = evaluate_economics(report, terms)  # report from simulate_calendars
print(economics.summary())
```

## Interpreting the synthetic example

The [terms](../examples/economics.json) and [summary](../examples/economics.summary.txt) illustrate a forecast spend limit of ₹3,000 and up to three active retailer–SKU days. They do not represent an approved business policy. The following three alternatives all start on Friday and last three days.

| Discount | Extra pieces | Forecast spend | Extra contribution vs no offers | Within budget |
|---|---:|---:|---:|---|
| 10% | 645.48 | ₹2,062.24 | +₹519.70 | Yes |
| 15% | 968.23 | ₹3,283.83 | +₹589.08 | No |
| 20% | 1,290.97 | ₹5,448.90 | −₹285.03 | No |

At the example limit, 10% yields the highest contribution across the seven named choices. With ₹3,300 and the same day limit, 15% wins. These calendars assume zero effects on other sales. In a separate sensitivity check the 15% offer displaces 120 pieces of D2 at ₹3.50 contribution each and 60 later D1 pieces at ₹4.00 each. Losing ₹660 turns the modeled gain into a ₹70.92 loss. The sensitivity case is excluded from selection. Changing spillover assumptions for a decision requires rerunning all candidates consistently.

## Financial inputs

Use the [case schema](../schemas/EconomicsCase.json). Match the simulation country, category, currency, physical volume unit, cutoff and inclusive horizon. Maintain matching versions of each calendar and its commercial terms. Use only terms available at the cutoff. The library checks the declared keys and dates. It cannot verify source revisions, terms approval or how net prices were calculated.

- Supply one `units` row per retailer and SKU. `receipt_before_funding` is the manufacturer's receipt per physical unit after ordinary deductions and before this promotion's funding or fees. `variable_cost` excludes those same promotional costs. Both rates are constant over the horizon. Convert per-pack amounts to the forecast unit upstream. For example, ₹360 per 40-piece pack equals ₹9 per piece.
- Supply one `offers` row per calendar, retailer, SKU and campaign ID. `funding_per_unit` is a manufacturer payment on every forecast unit sold on active days, including units that would have sold anyway. `fixed_fee` applies once per offer window even if several days are active. Allocate a shared fee once upstream. Funding must be supplied independently of consumer price and list discount.
- Supply zero explicitly for a known zero rate or fee. Missing rows or null amounts withhold affected calendar totals. Unknown member rates also withhold the ordinary comparison. Never deduct amounts already included in the receipt or variable cost. Reconstruct the before-funding basis upstream or leave the input unknown.
- Duplicate or unrelated terms and invalid financial amounts are errors. Use nonnegative decimal values, preferably decimal strings for precise rates. A calendar with incomplete demand has no financial totals. The report keeps simulation warnings, including unseen timing and assumed effects.

## Reconcile by hand

For each member, multiply forecast volume by its receipt and variable cost rates. Subtract variable costs from receipts across the whole portfolio. Deduct per-unit funding on active member dates and each fixed fee once. Spend equals funding plus fees. The change against no offers uses the same member rates and daily baseline with zero spend. The change against the named reference compares two complete contribution totals. Round only for display.

For a three-day offer with 100 ordinary pieces per day and 130 promoted pieces per day, assume ₹9 receipts, ₹5 cost, ₹0.50 funding per promoted piece and a ₹50 fee.

| Item | Calculation | INR |
|---|---|---:|
| Ordinary contribution | 300 × (9 − 5) | 1,200 |
| Receipts before funding | 390 × 9 | 3,510 |
| Variable costs | 390 × 5 | 1,950 |
| Funding | 390 × 0.50 | 195 |
| Spend | 195 + 50 | 245 |
| Promoted contribution | 3,510 − 1,950 − 245 | 1,315 |
| Incremental contribution | 1,315 − 1,200 | **115** |

The [test](../tests/test_economics.py) checks these amounts and the exact budget boundary. This is a contribution measure before general overhead and other unmodeled costs.

## Selection rules

1. Without `policy`, the report compares only. To select, explicitly set `objective` to `maximize_contribution` or `maximize_volume`, list comparable calendar names in `candidates`, and supply a `budget` in the batch currency. Missing or null budget leaves the choice open. Zero is a binding budget. Include a no-offer calendar when doing nothing is feasible. Otherwise the best listed choice may still lose money.
2. The optional `max_active_member_days` counts each active retailer, SKU and day once. Two three-day offers use six member-days even on identical dates. The day limit excludes a calendar before the financial check.
3. Every remaining candidate needs a complete volume forecast and forecast spend. Contribution also requires manufacturer receipts and variable costs for all members. An incomplete candidate blocks selection. Incomplete comparison-only scenarios do not compete. An incomplete reference withholds differences against that reference.
4. Compare unrounded forecast spend with the inclusive budget for the entire horizon. Return every feasible calendar tied for the highest value of the chosen objective. Return no choice if none is feasible. The budget constrains forecast spend. Actual spending may differ.
5. Enumeration compares only the supplied joint calendars. It neither constructs combinations nor adds stand-alone profits. Model overlapping offers jointly in M5. Check business feasibility, cost basis, timing support, retailer commitments and spillover assumptions before including alternatives. No actual company budget, profit objective or financial formula has been confirmed.

## Country and category policy

Each economics case belongs to one country, category and forecast horizon. Use separate files for diapers and tissues. The [country example](BUSINESS_PLANNER.md#country-objectives-and-category-budgets) shows the effect of changing objectives. The sales and plan inputs are unchanged.

For a volume country with a pending category budget, an example policy is

```json
{
  "objective": "maximize_volume",
  "candidates": ["No promotion", "Both products at 15%"],
  "budget": null
}
```

The volume objective ranks total physical volume over the common dates and members. Subtracting the same no-offer baseline gives the same ordering. It can select an offer that reduces contribution. No minimum contribution is assumed. The model never combines kg and pieces or transfers unused category funds.

The result fields `forecast_volume` and `forecast_spend` can be available when `totals` and contribution changes are null. If receipts and variable costs are unavailable, supply an empty `units` list. The volume policy still requires known funding and fees, including explicit zeros. Without those costs, keep the volume comparison and defer selection. The contribution policy requires all unit terms.

## Budget checklist for the team

- Which objective applies to the pilot country? Does it have any mandatory minimum margin or volume commitments?
- Is each category allocation recorded? Who approves it and which version was available at the planning cutoff?
- What currency, dates, retailers and channels does it cover? Which costs count, and which units receive funding?
- What amount remains available after any commitments outside the calendars? Include commitments modeled inside the alternatives exactly once.
- Is this a binding cap, a target or a retrospective report? Are there monthly sublimits or separate retailer limits?

Use a single cap only if it covers exactly the modeled spend and dates. Leave the budget unknown when the amount, coverage or allocation method is uncertain. The current pilot cannot enforce sublimits or a minimum contribution alongside a volume objective. Historical checks and forecast comparisons can proceed independently.
