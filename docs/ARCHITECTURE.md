# Architecture and ownership

The reusable library accepts one country, category, currency and dataset per batch. Each work integration owns its dbt views and configuration. The dashboard semantic layer remains the reference for business metric definitions and filters.

| Boundary | Owns | Returns |
|---|---|---|
| Work data project | BigQuery source ingestion, store coverage, product history, joins, returns, units, price bases | Daily sellout projection and dated plan snapshots |
| Library today | Config, canonical records, validation, sellout profiling and price benchmarks | Typed rows, validation JSON, profiles and price reports in text and JSON |
| Library today | Campaign boundaries, pack checks, prior volume medians and forecast errors | Campaign report with daily support and observed excess |
| Library today | Quarterly cutoffs, placebo checks and pooled demand | Held-out forecasts, error metrics and modeled differences |
| Library today | Reconciliation of paired portfolio forecasts | Cross-pack and post-event totals |
| Library today | [Calendar replay](SIMULATION.md) from a common cutoff | Daily forecasts, assumptions and changes against a named reference |
| Library today | [Manufacturer economics](ECONOMICS.md) and enumeration of supplied calendars | Contribution, spend, eligibility and tied choices under an explicit policy |
| Research | Shared feature logic, demand models, evaluation | Versioned predictions, baselines, uncertainty and limitations |
| Planning | Scenario generation, approved financial integrations, larger constrained search | Comparable campaign plans and outcomes |
| Local planner | [Business view](BUSINESS_PLANNER.md) and separate analyst workbench | Precomputed decisions, printable brief, CSV and local run bundles |
| Application | API, batch jobs, frontend, optional LLM | Consistent results for the same inputs and versions |

## Data flow

Historical observations enter Sellout. Proposed schedules enter Plan. A future feature builder will join only information available at the planning cutoff. Keep actual ASP, subsequent funding settlements and observed demand in evaluation outputs. Save the cutoff, plan revision, source snapshot, configuration, contract and model version with each run. Contract v1 does not enforce snapshot history.

Keep training and scenario feature definitions shared. Rebuild features for all affected packs, retailers and days after changing a plan. Evaluate joint calendar effects before selecting a plan. Daily predictions can be summed into campaign and brand results within compatible units. Price and ROI ratios require recomputing from their components.

## Deployment options for later

Start with the Python interface. A future FastAPI service could expose profiling, baseline, uplift, simulation, comparison and optimization to a planning UI and scheduled jobs. Cloud Run and batch jobs are candidates in the existing GCP environment. Leave infrastructure decisions open.

An optional LLM can query approved semantic metrics, retrieve dashboard filters, investigate anomalies, propose scenarios or experiments, explain trade-offs and retrieve decision history. Enforce user permissions in services. Use read-only aggregate access by default. Keep the calculations, pricing decisions and deployments under application control. No direct production writes are needed for investigation.
