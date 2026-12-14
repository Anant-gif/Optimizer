# Optional analyst workbench

Launch `python planner.py --workbench` in the project after [installation](../README.md#launch-the-planner). Keep private source files and downloaded projections within your authorized environment. The default [business planner](BUSINESS_PLANNER.md) serves prepared decisions separately.

## Map columns

1. Choose **Map columns** and select sellout or archived decisions. Try the synthetic sample or upload UTF-8 CSV. You can start with [headers only](../examples/mapping-headers.csv) and save a draft. The [draft example](../examples/mapping-recipe.json) deliberately leaves scope, unit settings and offer status unconfirmed.
2. Review suggested columns and set country, category, three-letter currency, physical volume unit, selling quantity unit, price unit and company price basis. Use the [data contract](DATA_CONTRACT.md). A draft contains column names and settings. Select the source before loading a draft.
3. Confirm offer flags independently. The calculated shopper discount and promo flag do not establish a company offer. Billed stores count only stores selling that product. Reporting counts need independent evidence. Keep channel, margin, price indexes and macro variables upstream. Confirm that rows are unique by country, retailer, SKU and day before projecting.
4. **Prepare files** checks all rows, projects mapped columns and adds explicitly supplied scope constants when absent. Correct any failures upstream. Download the prepared CSV and corresponding YAML together. For sellout, the starter calendar lists pairs and the next 15 days with no promotion. Verify future pack content and add proposed offers before using it. No funding or coverage is inferred.
5. Import the files in the workbench with simulation.json and optional economics.json. Archived decisions use a separate CSV and mapping. Uploads are local to this process with a 16 MiB request limit. Treat CSV downloads as data and import columns as text when using a spreadsheet.

## Forecast evidence

**Readiness** lists available baseline days, the eligible history count for each weekday, complete campaigns by pair and the model's pooled price range. Local campaigns contribute to the same pooled model. These counts describe available evidence. Accuracy assessment uses [held-out quarters](BACKTEST.md).

Previewing a different cutoff refits the baseline and response on history available through that date. It leaves the saved case, recommendation and export unchanged. **Export run** includes readiness.csv and results.json for the original cutoff. It omits raw histories. See the [synthetic example](../examples/readiness.summary.csv).
