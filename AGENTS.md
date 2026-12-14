# Working on Promo Optimizer

Start with README.md and docs/ROADMAP.md. Read docs/BUSINESS_CONTEXT.md, docs/DECISIONS.md and docs/OPEN_QUESTIONS.md before changing assumptions. See docs/DATA_CONTRACT.md and docs/METHODOLOGY.md before changing calculations. Treat the roadmap as a checkpoint. Follow the user's current task.

## Current checkpoint

The foundation is implemented. The next development task is M1, a synthetic-data profiling report. The parallel work-environment discovery task is docs/WORK_CODEX.md. Warehouse access is unnecessary for M1.

## Working rules

- Keep real mappings, credentials, private extracts, financial data and internal identifiers in the authorized work environment. Commit synthetic fixtures only. Company-specific transformations belong upstream.
- Preserve unknown offer status, observed zeros and missing days as distinct states. Keep physical units, sales denominators and price bases explicit. Keep planned inputs separate from outcomes.
- Keep Python computations independent of the frontend, warehouse and any LLM. Avoid new dependencies without a concrete use.
- Record changed decisions, unresolved questions and milestone progress in docs. Distinguish verified behavior from assumptions. Use short plain-language explanations and small examples.
- Add deterministic tests for changes. Run python -m unittest discover -s tests -v and python scripts/check_examples.py from the root. For a contract change, update docs, versioning and fixtures, run python export_schemas.py and review the schema diff. Check git diff --check.
- Report what changed, how it was verified, limitations and the next unfinished step. Do not claim model performance from synthetic data.
