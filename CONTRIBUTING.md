# Development

Use Python 3.11 or newer. From a clean checkout, create and activate a virtual environment and run the following commands.

```sh
python -m pip install -e . -c constraints-dev.txt
python -m unittest discover -s tests -v
python scripts/check_examples.py
git diff --check
```

The offline budget tests also use Node.js when available. They compare the browser's suggested thresholds against exhaustive selection from the prepared plans.

The constraints reproduce the schema generator versions used here. The library itself accepts the ranges in pyproject.toml. Test dependency changes against all schema snapshots.

To check touch interactions and file previews, generate a fresh demo with `python planner.py --save-html outputs/mobile.html` in an existing output directory. With Node.js, Playwright and Chromium available, run `node tests/mobile_planner.cjs outputs/mobile.html`. Set `CHROMIUM_PATH` for a system Chromium executable. The checks simulate disabled scripts, a restrictive content policy, a broken payload and normal interaction.

Use focused changes and synthetic regression tests. In a pull request, describe the business question, changed assumptions, commands run and remaining limitations. Update the decision log if a contract or business interpretation changes. For breaking changes, preserve a versioned migration path and update the schema exports and example reports together.

Keep real datasets and mappings outside this repository. Use the authorized work checkout for data discovery. A private GitHub repository still needs a review of staged files before pushing.
