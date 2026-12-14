"""Conservative CSV mapping drafts and validated planner projections."""
import csv
import io
import re
from datetime import timedelta
from typing import Literal

import yaml
from pydantic import Field

from .config import MODELS, Config
from .contracts import Contract
from .simulation import SimulationCase
from .validation import InvalidBatch, _validate_rows


class MappingRecipe(Contract):
    dataset: Literal["sellout", "plan"]
    columns: dict[str, str] = Field(default_factory=dict)
    settings: dict[str, str] = Field(default_factory=dict)


ALIASES = {
    "day": ["date"], "retailer_id": ["retailer", "chain"], "sku_id": ["sku", "item"],
    "currency": ["ccy"], "country": ["market"], "category": ["family"],
    "company_price_promo": ["price_cut"], "bonus_pack_flag": ["bonus"],
    "sold_quantity": ["sellout_quantity", "sellout_qty", "packs"],
    "sales_amount": ["sellout_amount", "amount"], "volume": ["sellout_volume", "pieces", "total_kg"],
    "regular_price": ["regular_price_calculated", "usual"], "list_price": ["ticket"],
    "company_promo_price": ["offer"], "brand": ["label"], "campaign_id": ["event"],
    "pack_content": ["contents"], "decision_date": ["planned_on"],
}


def normalize(value):
    return re.sub(r"[^a-z0-9]", "", value.lower())


def describe(source, kind):
    reader = csv.reader(io.StringIO(source.removeprefix("\ufeff"), newline=""), strict=True)
    headers = next(reader, [])
    if not headers or len(headers) > 300 or any(not h or h.strip() != h for h in headers) or len(set(headers)) != len(headers):
        raise ValueError("Use 1–300 distinct, nonempty headers without surrounding spaces.")
    fields = MODELS[kind].model_fields
    columns = {}
    for key in fields:
        hints = {normalize(v) for v in [key, *ALIASES.get(key, [])]}
        matches = [h for h in headers if normalize(h) in hints]
        if len(matches) == 1:
            columns[key] = matches[0]
    return dict(headers=headers, fields={k: f.is_required() for k, f in fields.items()}, columns=columns)


def project(source, recipe):
    """Only mapped fields survive. Missing scope can come from explicit settings."""
    headers = describe(source, recipe.dataset)["headers"]
    settings = recipe.settings
    columns = recipe.columns.copy()
    if set(columns.values()) - set(headers):
        raise ValueError("Some selected source columns are missing.")
    if any(k not in {"country", "currency", "category", "volume_unit", "quantity_unit",
                     "price_unit", "company_price_basis"} for k in settings):
        raise ValueError("Unknown settings.")
    extras = {}
    for key in ["country", "currency", "category"]:
        if key not in columns and key in settings:
            if any(normalize(h) in {normalize(v) for v in [key, *ALIASES.get(key, [])]} for h in headers):
                raise ValueError(f"Map the existing {key} field to check scope.")
            columns[key] = key
            extras[key] = settings[key]
    cfg = Config(contract_version="1", dataset=recipe.dataset, columns=columns, **settings)
    reader = csv.DictReader(io.StringIO(source.removeprefix("\ufeff"), newline=""), strict=True)
    rows = []
    for row in reader:
        if None in row or None in row.values():
            raise ValueError(f"Malformed CSV row ending at line {reader.line_num}")
        rows.append({col: row[col] for col in recipe.columns.values()} | extras)
    if not rows:
        raise ValueError("Headers are sufficient for a draft. Use a file with rows to prepare data.")
    accepted = []
    report = _validate_rows(rows, cfg, accepted)
    if report.errors:
        raise InvalidBatch(report)
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=list(columns.values()))
    writer.writeheader()
    writer.writerows(rows)
    starter = None
    if recipe.dataset == "sellout" and cfg.volume_unit != "pack":
        cutoff = max(row.day for row in accepted)
        pairs = sorted({(r.retailer_id, r.sku_id) for r in accepted})
        if len(pairs)*15 <= 100_000:
            starter = SimulationCase(country=cfg.country, category=cfg.category, currency=cfg.currency,
                                     volume_unit=cfg.volume_unit, price_unit=cfg.price_unit, as_of=cutoff,
                                     start=cutoff+timedelta(days=1), end=cutoff+timedelta(days=15),
                                     reference="No promotion", calendars=[dict(name="No promotion", offers=[])],
                                     members=[dict(retailer_id=r, sku_id=s) for r, s in pairs]).model_dump(mode="json")
    return dict(mapping=yaml.safe_dump(cfg.model_dump(), sort_keys=False), prepared=stream.getvalue(),
                report=report.model_dump(mode="json"), starter=starter)
