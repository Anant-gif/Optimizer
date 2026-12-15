# Working on Promo Optimizer

Start with README.md and docs/ROADMAP.md. Read docs/BUSINESS_CONTEXT.md, docs/DECISIONS.md and docs/OPEN_QUESTIONS.md before changing assumptions. See docs/DATA_CONTRACT.md and docs/METHODOLOGY.md before changing calculations. Treat the roadmap as a checkpoint. Follow the user's current task.

## Current checkpoint

M0 through M13 have synthetic examples. See docs/HISTORICAL_PILOT.md for two-category historical checks. See docs/MODEL_COMPARISON.md for the optional CatBoost benchmark and discount curves. Use country-specific objectives and separate category limits. Leave unconfirmed limits unknown. See docs/ECONOMICS.md for the team checklist. See docs/PRODUCER_HANDOFF.md for the upstream export request. See docs/SIMULATION.md and docs/ECONOMICS.md. See docs/BUSINESS_PLANNER.md for the default UI. Keep analyst tools separate. Next evaluate the producer series for both categories on authorized historical campaigns. See the remaining work in docs/ROADMAP.md. Keep assumptions explicit and leave company finance definitions and budget policy open. See docs/PORTFOLIO.md. See docs/BACKTEST.md for interpretation and outstanding source checks. See docs/CAMPAIGNS.md for interpretation. See docs/PRICING.md for benchmark settings. See docs/ROADMAP.md for scope. Company data discovery remains separate in docs/WORK_CODEX.md.

## Working rules

- Keep real mappings, credentials, private extracts, financial data and internal identifiers in the authorized work environment. Commit synthetic fixtures only. Company-specific transformations belong upstream.
- Preserve unknown offer status, observed zeros and missing days as distinct states. Keep physical units, sales denominators and price bases explicit. Keep planned inputs separate from outcomes.
- Keep Python computations independent of the frontend, warehouse and any LLM. Avoid new dependencies without a concrete use.
- Record changed decisions, unresolved questions and milestone progress in docs. Distinguish verified behavior from assumptions. Use short plain-language explanations and small examples.
- Add deterministic tests for changes. Run python -m unittest discover -s tests -v and python scripts/check_examples.py from the root. For a contract change, update docs, versioning and fixtures, run python export_schemas.py and review the schema diff. Check git diff --check.
- Report what changed, how it was verified, limitations and the next unfinished step. Do not claim model performance from synthetic data.
