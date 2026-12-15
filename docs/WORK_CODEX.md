# First integration task

Use this package as a local pilot in the authorized work environment. Follow the repository conventions. Keep any real mappings, data and credentials inside that environment.

1. Run the tests and examples in CONTRIBUTING.md. Inspect the existing dbt models, dashboard semantic layer and regular-price logic. Record source, formula, grain, units, effective dates and availability at planning time. Report inaccessible evidence explicitly.
2. Choose a small historical period with confirmed campaign and ordinary days. Create a read-only projection for each category. Sum amount and selling quantity before computing ASP. Check store reporting changes, returns, missing days and join duplication. Confirm whether diaper quantity counts packs or pieces and whether tissue weight is already extended. Use separate aliases for equal quantities.
3. Use the standard headers and series.json in the [producer handoff](PRODUCER_HANDOFF.md). Verify price basis, pack unit, country, currency and tax. Unknown company status must stay null. Inspect bonus flag semantics and overlap with price cuts. Never label rows using price declines alone.
4. Run the validator and the [historical pilot](HISTORICAL_PILOT.md) in the work environment. Use the default reconciliation run for discovery. Reconcile one period per category against dashboard volume, amount and ASP. Resolve discrepancies or report their magnitudes. Count independent campaigns by start weekday and depth separately from active days. Identify whether campaigns span retailers. Follow docs/BUSINESS_CONTEXT.md for the regular-price comparison if the available data supports it.
5. Return a sanitized readiness summary covering mappings, checks, unresolved assumptions and one recommended pilot. Include test outcomes and aggregate warning/error counts. Keep all proprietary examples internal. No production changes or model training in this task.

The budget is unconfirmed and market-share optimization is deferred. Neither blocks this work.
