"""Canonical daily records. Monetary values and quantities use Decimal."""
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Id = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Positive = Annotated[Decimal, Field(gt=0, allow_inf_nan=False)]
Quantity = Annotated[Decimal, Field(ge=0, allow_inf_nan=False)]
Category = Literal["diapers", "tissues"]
VolumeUnit = Literal["piece", "pack", "kg", "g"]
Currency = Annotated[str, Field(pattern=r"^[A-Z]{3}$")]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class DailyKey(Contract):
    country: Id
    category: Category
    currency: Currency
    retailer_id: Id
    sku_id: Id
    day: date

    @property
    def key(self):
        return self.country, self.retailer_id, self.sku_id, self.day


class Offer(DailyKey):
    """Both flags must be supplied. Null explicitly means unknown."""
    company_price_promo: bool | None
    bonus_pack_flag: bool | None
    list_price: Positive | None = None
    company_promo_price: Positive | None = None
    campaign_id: Id | None = None

    @property
    def mechanic(self) -> str:
        if self.bonus_pack_flag is True:
            return "combined" if self.company_price_promo else (
                "bonus" if self.company_price_promo is False else "bonus_price_unknown"
            )
        if self.company_price_promo is None or self.bonus_pack_flag is None:
            return "unknown"
        return "price_cut" if self.company_price_promo else "no_company_offer"


class Plan(Offer):
    """One proposed calendar per batch. No outcome columns permitted."""
    decision_date: date

    @model_validator(mode="after")
    def validate_plan(self):
        if self.decision_date > self.day:
            raise ValueError("decision_date must precede or equal day")
        if self.mechanic == "unknown" or self.company_price_promo is None:
            raise ValueError("plans require two known flags")
        if self.company_price_promo != (self.company_promo_price is not None):
            raise ValueError("supply a promo price exactly when planning a price cut")
        return self


class Sellout(Offer):
    brand: Id
    segment: Id | None = None
    sales_amount: Quantity
    sold_quantity: Quantity
    volume: Quantity
    regular_price: Positive | None = None
    pack_content: Positive | None = None
    reporting_stores: int | None = Field(default=None, ge=0)

    @property
    def asp(self) -> Decimal | None:
        return self.sales_amount / self.sold_quantity if self.sold_quantity else None

    @model_validator(mode="after")
    def validate_sales(self):
        if self.sold_quantity == 0 and self.sales_amount != 0:
            raise ValueError("nonzero amount with zero quantity")
        if (self.sold_quantity == 0) != (self.volume == 0):
            raise ValueError("quantity and volume disagree on zero sales")
        if self.reporting_stores == 0 and self.sold_quantity > 0:
            raise ValueError("positive sales with zero reporting stores")
        return self


class Report(Contract):
    contract_version: Literal["1"]
    dataset: Literal["sellout", "plan"]
    currency: Currency
    category: Category
    country: Id
    volume_unit: VolumeUnit
    rows: int
    accepted: int
    rejected: int
    mechanics: dict[str, int]
    warnings: dict[str, int]
    errors: dict[str, int]
    examples: list[str]
