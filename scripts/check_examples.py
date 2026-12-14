"""Verify installed CLI results against all bundled synthetic examples."""
import json
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
for name in ("diapers", "tissues", "plan"):
    result = subprocess.run(
        [sys.executable, "-m", "promo_optimizer.cli",
         f"configs/{name}.yaml", f"examples/{name}.csv"],
        cwd=root, check=True, capture_output=True, text=True
    )
    expected = json.loads((root / f"examples/{name}.report.json").read_text())
    if json.loads(result.stdout) != expected:
        raise SystemExit(f"{name} report differs from expected output")
    print(f"{name} passed")
