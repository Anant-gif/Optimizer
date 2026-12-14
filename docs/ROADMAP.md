# Roadmap and resume point

## M0 · Complete in the package

Version 0.1.0 includes configuration, historical and planned daily contracts, validation, CLI, schemas, synthetic fixtures and tests. Real inputs and company rules remain unverified.

## M1 · Next development task

Build a deterministic profiling report with synthetic data. Keep the public API small. A suggested entry point is profile_sellout(records, config). No warehouse or LLM is needed.

- Reuse parsing and validation. Fail clearly on malformed batches. Separate observed zero sales, gaps within observed date ranges, changes in reporting stores and unknown offer flags. Do not fill gaps automatically.
- Group by country, category, retailer and SKU. Report amount, sold quantity, standardized volume and ratio-of-sums ASP. Aggregate across packs only for compatible units.
- Show active offer days and distinct campaign starts by weekday. Key campaigns by SKU, retailer, country and event ID. Separate observed first dates from verified starts when truncated. Label inferred streaks separately if IDs are absent.
- Report straight, bonus, combined and unknown events separately. Calculate depth buckets only with an explicit approved reference. Report missing support instead of extrapolating.
- Return JSON and a compact human-readable summary. Add synthetic fixtures and tests covering a Friday–Sunday event (three active days and one start with a known boundary), store coverage shifts, overlapping retailer dates, all-zero groups and missing flags. Preserve all existing tests and example outputs.

In parallel, the authorized work agent can follow WORK_CODEX.md to inspect the company data. Record only sanitized findings here.

## Later milestones

| Milestone | Completion evidence |
|---|---|
| M2 · Pricing and campaigns | Existing formula traced, benchmarks compared, dates and pack conversions checked |
| M3 · Baseline and uplift | Time-based backtests, support checks, event-level results and causal limitations |
| M4 · Portfolio effects | Cross-pack and retailer changes plus post-event windows reconciled |
| M5 · Simulation | Replay complete calendars, consistent features and reproducible scenario comparisons |
| M6 · Economics and optimization | Finance sign-off on formulas, feasible choices and tested constraints |
| M7 · Interfaces | Reusable services, frontend and optional LLM orchestration using shared calculations |

Market-share optimization stays in the backlog. Update this document when a milestone changes.
