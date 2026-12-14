"""Verify installed CLI results against all bundled synthetic examples."""
import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from quarterly_example import write_example

root = Path(__file__).resolve().parents[1]


def check(name, config, report="report", *options):
    result = subprocess.run(
        [sys.executable, "-m", "promo_optimizer.cli",
         f"configs/{config}.yaml", f"examples/{name}.csv", *options],
        cwd=root, check=True, capture_output=True, text=True
    )
    expected = json.loads((root / f"examples/{name}.{report}.json").read_text())
    if json.loads(result.stdout) != expected:
        raise SystemExit(f"{name} {report} differs from expected output")
    print(f"{name} passed")


for name in ("diapers", "tissues", "plan"):
    check(name, name)
check("weekend", "diapers", "profile", "--profile", "json", "--approved-reference", "list_price")

for name, options in [("prices", ["--approved-reference", "list_price"]), ("campaigns", [])]:
    result = subprocess.run(
        [sys.executable, "-m", "promo_optimizer.cli", "configs/diapers.yaml",
         f"examples/{name}.csv", f"--{name}", "text", *options],
        cwd=root, check=True, capture_output=True, text=True,
    )
    if result.stdout != (root / f"examples/{name}.summary.txt").read_text(encoding="utf-8"):
        raise SystemExit(f"{name} summary differs from expected output")
    print(f"{name} passed")

with TemporaryDirectory() as tmp:
    folder = Path(tmp)
    write_example(folder)
    result = subprocess.run(
        [sys.executable, "-m", "promo_optimizer.cli", "configs/diapers.yaml",
         folder / "sales.csv", "--backtest", "text", "--plans", "configs/plan.yaml",
         folder / "plans.csv", "--approved-reference", "list_price"],
        cwd=root, check=True, capture_output=True, text=True,
    )
    if result.stdout != (root / "examples/quarterly.summary.txt").read_text(encoding="utf-8"):
        raise SystemExit("quarterly summary differs from expected output")
    print("quarterly passed")

    for name, options in [("simulation", []), ("economics", ["--economics", "examples/economics.json"])]:
        result = subprocess.run(
            [sys.executable, "-m", "promo_optimizer.cli", "configs/diapers.yaml",
             folder / "sales.csv", "--simulate", "examples/simulation.json", "--plans",
             "configs/plan.yaml", folder / "plans.csv", "--approved-reference", "list_price", *options],
            cwd=root, check=True, capture_output=True, text=True,
        )
        if result.stdout != (root / f"examples/{name}.summary.txt").read_text(encoding="utf-8"):
            raise SystemExit(f"{name} summary differs from expected output")
        print(f"{name} passed")

result = subprocess.run(
    [sys.executable, "scripts/compare_portfolio.py", "examples/portfolio.json"],
    cwd=root, check=True, capture_output=True, text=True,
    env={**os.environ, "PYTHONPATH": str(root)},
)
if result.stdout != (root / "examples/portfolio.summary.txt").read_text(encoding="utf-8"):
    raise SystemExit("portfolio summary differs from expected output")
print("portfolio passed")
