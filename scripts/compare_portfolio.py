"""Print a portfolio comparison from a canonical paired forecast file."""
import argparse
from pathlib import Path

from promo_optimizer import PortfolioCase, compare_portfolio


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        report = compare_portfolio(PortfolioCase.model_validate_json(args.case.read_bytes()))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(report.model_dump_json(indent=2) if args.json else report.summary())


if __name__ == "__main__":
    main()
