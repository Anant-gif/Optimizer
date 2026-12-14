"""Adapters and bounded diagnostics. Report indices start at one, excluding headers."""
import csv
import re
from collections import Counter
from pathlib import Path

from pydantic import ValidationError

from .config import MODELS, Config
from .contracts import Report, Sellout


def parse_row(source, cfg: Config):
    """Map one row. Only explicitly mapped source fields enter the contract."""
    if cfg.dataset == "plan" and set(source) != set(cfg.columns.values()):
        raise ValueError("plan input must contain exactly mapped fields")
    data = {}
    for key, alias in cfg.columns.items():
        if alias not in source:
            raise ValueError(f"missing mapped column {key}")
        value = source[alias]
        if isinstance(value, str):
            value = value.strip() or None
        if key in ("day", "decision_date") and isinstance(value, str):
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
                raise ValueError(f"{key} requires YYYY-MM-DD")
        data[key] = value
    row = MODELS[cfg.dataset].model_validate(data)
    for key in ("country", "category", "currency"):
        if getattr(row, key) != getattr(cfg, key):
            raise ValueError(f"{key} differs from config")
    if isinstance(row, Sellout):
        if cfg.volume_unit == cfg.quantity_unit and row.volume != row.sold_quantity:
            raise ValueError("same-unit volume and quantity disagree")
        for unit, value in [(cfg.volume_unit, row.volume), (cfg.quantity_unit, row.sold_quantity)]:
            if unit in ("piece", "pack") and value != value.to_integral_value():
                raise ValueError("fractional pieces or packs")
    return row


def validate_rows(rows, cfg: Config) -> Report:
    return _validate_rows(rows, cfg)


def _validate_rows(rows, cfg: Config, accepted=None) -> Report:
    """Optionally retain parsed rows for analysis after the whole batch passes."""
    seen = set()
    mechanics, errors, warnings = Counter(), Counter(), Counter()
    examples = []
    total = rejected = 0
    for total, source in enumerate(rows, 1):
        try:
            if None in source:
                raise ValueError("too many CSV fields")
            row = parse_row(source, cfg)
            if row.key in seen:
                raise ValueError("duplicate daily key")
        except (ValidationError, ValueError) as exc:
            if isinstance(exc, ValidationError):
                error = exc.errors(include_input=False)[0]
                reason = ".".join(map(str, error["loc"])) + " " + error["msg"]
            else:
                reason = str(exc)
            errors[reason] += 1
            rejected += 1
            if len(examples) < 10:
                examples.append(f"record {total}: {reason}")
            continue
        seen.add(row.key)
        if accepted is not None:
            accepted.append(row)
        mechanics[row.mechanic] += 1
        if None in (row.company_price_promo, row.bonus_pack_flag):
            warnings["unknown_offer_status"] += 1
        if row.company_price_promo and row.company_promo_price is None:
            warnings["missing_promo_price"] += 1
        if row.company_price_promo is False and row.company_promo_price is not None:
            warnings["price_without_promo_flag"] += 1
        if isinstance(row, Sellout) and row.asp is None:
            warnings["undefined_asp"] += 1
    if total == 0:
        errors["empty input"] += 1
    return Report(contract_version=cfg.contract_version, dataset=cfg.dataset,
                  country=cfg.country, category=cfg.category, currency=cfg.currency,
                  volume_unit=cfg.volume_unit, rows=total, accepted=total-rejected,
                  rejected=rejected, mechanics=mechanics, warnings=warnings,
                  errors=errors, examples=examples)


def validate_csv(path: str | Path, cfg: Config) -> Report:
    return validate_rows(_csv_records(path, cfg), cfg)


def _csv_records(path: str | Path, cfg: Config):
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        yield from csv_records(stream, cfg)


def csv_records(stream, cfg: Config):
    """Read a text stream with the same header and shape checks as validate_csv."""
    reader = csv.DictReader(stream, strict=True)
    names = reader.fieldnames or []
    if len(names) != len(set(names)):
        raise ValueError("duplicate CSV headers")
    missing = set(cfg.columns.values()) - set(names)
    if missing:
        raise ValueError(f"missing CSV headers {sorted(missing)}")
    if cfg.dataset == "plan" and set(names) != set(cfg.columns.values()):
        raise ValueError("plan CSV must contain only mapped plan fields")
    for record in reader:
        if None in record.values():
            raise ValueError(f"truncated CSV record ending at line {reader.line_num}")
        yield record


class InvalidBatch(ValueError):
    def __init__(self, report: Report):
        self.report = report
        detail = report.examples[0] if report.examples else next(iter(report.errors))
        super().__init__(f"Invalid {report.dataset} batch ({detail})")


def _validated_sellout(records, config: Config) -> tuple[Report, list[Sellout]]:
    if config.dataset != "sellout":
        raise ValueError("analysis requires a sellout config")
    rows = []
    report = _validate_rows(records, config, rows)
    if report.errors:
        raise InvalidBatch(report)
    # Preserve identical JSON for any permutation of a valid batch.
    report = report.model_copy(update={
        "mechanics": dict(sorted(report.mechanics.items())),
        "warnings": dict(sorted(report.warnings.items())),
    })
    rows.sort(key=lambda row: row.key)
    return report, rows
