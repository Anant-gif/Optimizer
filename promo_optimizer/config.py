from pathlib import Path
from typing import Literal

import yaml
from pydantic import model_validator

from .contracts import Category, Contract, Currency, Id, Plan, Sellout, VolumeUnit

MODELS = {"sellout": Sellout, "plan": Plan}


class Config(Contract):
    contract_version: Literal["1"]
    dataset: Literal["sellout", "plan"]
    country: Id
    currency: Currency
    category: Category
    volume_unit: VolumeUnit
    quantity_unit: VolumeUnit
    price_unit: VolumeUnit
    company_price_basis: Literal["consumer", "manufacturer", "unknown"]
    columns: dict[Id, Id]

    @model_validator(mode="after")
    def check(self):
        allowed = {"diapers": {"pack", "piece"}, "tissues": {"kg", "g"}}
        if self.volume_unit not in allowed[self.category]:
            raise ValueError("volume unit incompatible with category")
        for unit in (self.quantity_unit, self.price_unit):
            if unit not in allowed[self.category] | {"pack"}:
                raise ValueError("incompatible quantity or price unit")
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
