import argparse
import csv
import sys
import yaml

from . import load_config, validate_csv


def main():
    parser = argparse.ArgumentParser(description="Check one daily batch against a promotion contract")
    parser.add_argument("config")
    parser.add_argument("csv")
    args = parser.parse_args()
    try:
        result = validate_csv(args.csv, load_config(args.config))
    except (ValueError, OSError, csv.Error, yaml.YAMLError) as error:
        print(error, file=sys.stderr)
        return 2
    print(result.model_dump_json(indent=2))
    return int(bool(result.errors))


if __name__ == "__main__":
    sys.exit(main())
