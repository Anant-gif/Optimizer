import csv
from pathlib import Path
from typing import Literal

import yaml
from pydantic import model_validator

from .contracts import Category, Contract, Currency, Id, Plan, Sellout, VolumeUnit

MODELS = {"sellout": Sellout, "plan": Plan}


# Fixed names in the producer handoff. No inference from nearby column names.
HEADERS = dict(day="date", retailer_id="retailer", sku_id="sku", sold_quantity="sellout_quantity",
               sales_amount="sellout_amount", volume="sellout_volume")


class SeriesSpec(Contract):
    """Scope and units shared by historical sales and archived plans."""
    country: Id
    currency: Currency
    category: Category
    volume_unit: VolumeUnit
    quantity_unit: VolumeUnit
    price_unit: VolumeUnit
    company_price_basis: Literal["consumer", "manufacturer", "unknown"]

    @model_validator(mode="after")
    def check_units(self):
        allowed = {"diapers": {"pack", "piece"}, "tissues": {"kg", "g"}}
        if self.volume_unit not in allowed[self.category]:
            raise ValueError("volume unit incompatible with category")
        for unit in (self.quantity_unit, self.price_unit):
            if unit not in allowed[self.category] | {"pack"}:
                raise ValueError("incompatible quantity or price unit")
        return self


class Config(SeriesSpec):
    contract_version: Literal["1"]
    dataset: Literal["sellout", "plan"]
    columns: dict[Id, Id]

    @model_validator(mode="after")
    def check(self):
        fields = MODELS[self.dataset].model_fields
        missing = {k for k, v in fields.items() if v.is_required()} - self.columns.keys()
        unknown = self.columns.keys() - fields.keys()
        if missing or unknown:
            raise ValueError(f"missing mappings {sorted(missing)}, unknown {sorted(unknown)}")
        if len(set(self.columns.values())) != len(self.columns):
            raise ValueError("source aliases must be distinct")
        return self


def _unique_mapping(loader, node):
    pairs = loader.construct_pairs(node, deep=True)
    if len(dict(pairs)) != len(pairs):
        raise ValueError("duplicate YAML key")
    return dict(pairs)


class Loader(yaml.SafeLoader):
    pass


Loader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _unique_mapping)


def load_config(path: str | Path) -> Config:
    return Config.model_validate(yaml.load(Path(path).read_text(encoding="utf-8"), Loader=Loader))


def producer_config(folder: Path, dataset: Literal["sellout", "plan"], *, csv_path: Path | None = None) -> Config:
    """Consume the fixed producer headers or a pre-existing explicit YAML mapping."""
    spec = folder / "series.json"
    mapping = folder / f"{dataset}.yaml"
    if not spec.exists():
        if not mapping.exists():
            raise ValueError(f"Supply series.json or a legacy {mapping.name} file.")
        return load_config(mapping)
    if (folder / "sellout.yaml").exists() or (folder / "plan.yaml").exists():
        raise ValueError("Choose series.json or the legacy YAML mappings in each folder.")
    scope = SeriesSpec.model_validate_json(spec.read_bytes())
    path = csv_path or folder / ("sales.csv" if dataset == "sellout" else "plans.csv")
    with path.open(encoding="utf-8-sig", newline="") as stream:
        names = next(csv.reader(stream, strict=True), [])
    columns = {key: HEADERS.get(key, key) for key, field in MODELS[dataset].model_fields.items()
               if field.is_required() or HEADERS.get(key, key) in names}
    return Config(contract_version="1", dataset=dataset, columns=columns, **scope.model_dump())
