# Compare complete calendars

Version 0.7.0 compares proposed schedules from one planning date. The output is standardized physical volume. A calendar with higher volume may have lower manufacturer profit. Use the separate [economics module](ECONOMICS.md) for contribution and constrained selection.

## Reproduce the example

Run from the project root after installation. Use a fresh directory for the first command, or reuse the quarterly example files.

```sh
python scripts/quarterly_example.py outputs/demo
promo-check configs/diapers.yaml outputs/demo/sales.csv --simulate examples/simulation.json \
  --plans configs/plan.yaml outputs/demo/plans.csv --approved-reference list_price
```

Append `--json` for all daily rows. The [case](../examples/simulation.json) and [summary](../examples/simulation.summary.txt) use synthetic prices and approve list price for this example only. The Python equivalent is

```python
import csv
from pathlib import Path
from promo_optimizer import SimulationCase, load_config, simulate_calendars

case = SimulationCase.model_validate_json(Path("examples/simulation.json").read_bytes())
with open("outputs/demo/sales.csv", newline="") as sales, open("outputs/demo/plans.csv", newline="") as plans:
    report = simulate_calendars(
        csv.DictReader(sales), load_config("configs/diapers.yaml"), case,
        plans=csv.DictReader(plans), plan_config=load_config("configs/plan.yaml"),
        approved_reference="list_price",
    )
print(report.summary())
```

## How to read the comparison

The planning cutoff is March 31. Every calendar covers April 13–27, including all four retailer and SKU combinations. The same 60 daily keys give a no-offer forecast of 68,028.11 pieces. The reference offers D1 at R1 for 425 per pack against a list of 500 on April 17–19. It assumes zero other effects.

| Scenario | Direct change | Other effects | Change vs no offers | Change vs reference |
|---|---:|---:|---:|---:|
| Friday, 15%, three days | +968.23 | 0 | +968.23 | 0 |
| Monday, 15%, three days | +743.11 | 0 | +743.11 | −225.12 |
| Friday with assumed losses | +968.23 | −180 | +788.23 | −180 |
| Friday with unknown effects | +968.23 | Unknown | Unknown | Unknown |

The loss scenario assumes 40 fewer D2 pieces at R1 on each active day and 30 fewer D1 pieces at R1 on each of the next two days. The remaining changes are explicitly zero. The Monday difference comes from the weekday baseline. All four earlier campaigns started on Friday and lasted three days. No causal timing effect has been estimated.

## Build a case

- Match the sellout country, category, currency, price unit and physical volume unit. Declare unique retailer and SKU pairs. When quantity is in packs, provide the expected standard `pack_content` in the configured content unit. A missing or mismatched standard pack blocks the baseline. A known `pack_change_on` invalidates forecasts from that date.
- Set an inclusive `as_of` date before the first replay date. Use one common inclusive `start` and `end`. Include the full post-period after every offer, seven days by default. Use a horizon without carryover from earlier campaigns. The simulator assumes no effects outside the specified active and post periods.
- Give each calendar a unique name and identify one as `reference`. Each is a complete replacement schedule. List every active offer, including commitments shared across scenarios. An empty list means no offers. Archived plans provide training evidence only.
- An offer uses Plan fields, with `day` as the first day and `end` as the last. Keep price and flags fixed for the window. Set `decision_date` on or before the cutoff. A member cannot have overlapping active offers or reuse an ID within a calendar. Separate members may run simultaneous offers.
- A signed `adjustments` entry specifies the net secondary change for one member on one date, in physical units. Supply at most one per key. Eligible keys include other members on active dates and every member on post dates. An active member can take an adjustment only when another campaign window also covers that date. A negative final demand is invalid.
- Missing adjustments on eligible keys remain unknown unless the calendar explicitly sets `assume_zero_remaining` to true. Unaffected keys have zero adjustment. Daily `adjustment_source` distinguishes these cases. No substitution, cross-retailer effect or post-event dip is estimated.

## Evidence and limits

Both input batches must pass validation. Only observations and archived target dates through the cutoff enter fitting. Verify snapshot availability, including later corrections, upstream. Save the source snapshots, mappings and package version with the report. A partial quarter can supply ordinary history. Response training uses only eligible events in completed [quarterly folds](BACKTEST.md).

The [weekday model](BACKTEST.md) is frozen at the cutoff. Every calendar uses the same pooled baseline. On a supported straight price cut, direct change equals baseline times the fitted slope times approved planned depth. The model neither updates on its own forecasts nor estimates a separate duration effect. A weekday and duration combination absent from training triggers `unseen_start_or_duration`. This check pools all series. A combination seen once can still be unreliable.

Use `1 − company_promo_price / list_price` only with verified comparable prices and explicit approval. Keep the historical shopper discount `1 − sellout_price / regular_price` in [price diagnostics](PRICING.md). Future sellout price is unavailable at decision time. Unapproved depth, bonuses, insufficient support and discounts outside the observed range leave the direct response unknown. Billed stores count selling stores. They cannot validate reporting coverage. The optional `--allow-unknown-coverage` explicitly relaxes that check.

Daily forecast equals baseline plus direct change plus adjustment. Each aggregate requires all its inputs. An incomplete calendar has no portfolio forecast or role totals. An incomplete reference withholds all differences against it. The [portfolio comparison](PORTFOLIO.md) reconciles completed forecasts against no offers over the union of affected dates. Each member date counts once. A role groups rows by exposure, so an active row in an overlap can include both direct and secondary changes. Full calendar totals include unchanged dates as well. Compare unrounded values before rounding for display.

The [case schema](../schemas/SimulationCase.json) and [report schema](../schemas/SimulationReport.json) describe structure. The Python API enforces cross-row rules. A successful run can contain unsupported scenarios. Check issues and warnings before using totals.
