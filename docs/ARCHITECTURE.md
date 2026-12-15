# Architecture and ownership

| Owner | Responsibility |
|---|---|
| Producer | Join sources, resolve duplicates and returns, standardize quantities, calculate regular prices and shopper discounts, identify manufacturer offers and preserve decision snapshots. Deliver the [daily series](PRODUCER_HANDOFF.md). |
| Planning and Finance | Supply candidate calendars, price approvals, commercial terms, country objectives and separate category limits. |
| Demand models | Check scope, units, coverage, campaign boundaries and timing. Fit weekday demand and linear or optional CatBoost responses. Measure held-out errors. |
| Optimization | Replay supplied calendars under the same cutoff, account for portfolio changes and select feasible plans under the declared objective. |
| Business UI | Show prepared choices, comparisons, scenario limits and action lists. Serve a read-only local page or export standalone HTML. |

## Code path

1. `promo_optimizer/config.py` reads the shared unit declaration. `promo_optimizer/inputs.py` reads one combined sales series and scenario settings. Only the daily key and archived booking columns enter the plan record. Other producer features stay outside the model until their timing and value are established. Legacy YAML aliases remain available.
2. `validation.py` checks the daily contract as part of modeling. `events.py` groups producer IDs and checks price depth. `campaigns.py` excludes ambiguous evidence. The engine never fills missing sales dates or repairs source records.
3. `backtest.py`, `demand.py` and `benchmark.py` evaluate earlier-quarter fits. `simulation.py` applies a common fit to the candidate calendars. Observed shopper prices and contemporaneous billed stores are excluded from forward planning.
4. `portfolio.py`, `economics.py` and `allocation.py` account for changes, value offers and compare feasible combinations. Preserve unknown secondary effects and financial terms.
5. `business.py` and `review.py` prepare decisions and changes. `planner.py` launches `business_app.py` and `web/business.*`. The browser never receives the raw series.

The optional [historical pilot](HISTORICAL_PILOT.md) reconciles a completed offer and can run backtests without a future calendar or budget. Keep source snapshots, identifiers and financial details in the authorized environment.
