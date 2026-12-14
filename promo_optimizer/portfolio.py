"""Reconcile supplied scenario forecasts over one explicit, complete portfolio."""
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

from pydantic import Field

from .contracts import Category, Contract, Currency, Id, Plan, Quantity, VolumeUnit


class Member(Contract):
    retailer_id: Id
    sku_id: Id

    @property
    def key(self):
        return self.retailer_id, self.sku_id


class ForecastPair(Member):
    day: date
    volume_unit: VolumeUnit
    with_plan: Quantity
    without_plan: Quantity


class PortfolioCase(Contract):
    as_of: date
    post_days: int = Field(default=7, ge=0, strict=True)
    members: list[Member] = Field(min_length=1)
    offers: list[Plan] = Field(min_length=1)
    forecasts: list[ForecastPair] = Field(min_length=1)


class VolumeDelta(Contract):
    rows: int
    with_plan: Decimal
    without_plan: Decimal
    difference: Decimal
    relative_difference: Decimal | None


Role = Literal["direct", "other_sku", "other_retailer", "other_series", "overlap", "post"]


class PortfolioDay(ForecastPair):
    role: Role
    difference: Decimal
    covering_events: int


class MemberTotal(Member):
    volume: VolumeDelta


class PortfolioReport(Contract):
    country: Id
    category: Category
    currency: Currency
    volume_unit: VolumeUnit
    as_of: date
    post_days: int
    campaigns: int
    overlapping_dates: int
    total: VolumeDelta
    by_role: dict[Role, VolumeDelta]
    by_member: list[MemberTotal]
    days: list[PortfolioDay]

    def summary(self):
        lines = [f"{self.country} {self.category} | volume unit {self.volume_unit} | as of {self.as_of}",
                 f"{self.campaigns} campaigns | {self.overlapping_dates} overlapping dates",
                 "Scenario forecasts supplied by the caller. No causal attribution.",
                 f"{'Scope':<17} {'Rows':>5} {'With':>12} {'Without':>12} {'Difference':>12}"]
        for role, delta in [*self.by_role.items(), ("Portfolio", self.total)]:
            lines.append(f"{role:<17} {delta.rows:>5} {delta.with_plan:>12.2f} "
                         f"{delta.without_plan:>12.2f} {delta.difference:>+12.2f}")
        return "\n".join(lines)


def _total(rows):
    planned = sum(row.with_plan for row in rows)
    baseline = sum(row.without_plan for row in rows)
    difference = planned - baseline
    return VolumeDelta(rows=len(rows), with_plan=planned, without_plan=baseline,
                       difference=difference, relative_difference=difference / baseline if baseline else None)


def _calendar(case, members):
    first = case.offers[0]
    campaigns = defaultdict(list)
    seen = set()
    for offer in case.offers:
        if (offer.country, offer.category, offer.currency) != (first.country, first.category, first.currency):
            raise ValueError("portfolio requires one country, category and currency")
        if offer.key in seen:
            raise ValueError("duplicate planned daily key")
        seen.add(offer.key)
        pair = offer.retailer_id, offer.sku_id
        if pair not in members:
            raise ValueError("planned series outside portfolio")
        if offer.campaign_id is None or offer.mechanic == "no_company_offer":
            raise ValueError("supply only active offers with campaign IDs")
        if not offer.decision_date <= case.as_of < offer.day:
            raise ValueError("each decision must be known as of a date before the offer")
        campaigns[pair, offer.campaign_id].append(offer.day)

    active = defaultdict(set)
    coverage = defaultdict(int)
    for (pair, _), dates in campaigns.items():
        first_day, last_day = min(dates), max(dates)
        if (last_day - first_day).days + 1 != len(dates):
            raise ValueError("interrupted campaign ID")
        if case.post_days > (date.max - last_day).days or case.post_days >= len(case.forecasts):
            raise ValueError("post window exceeds available forecast dates")
        for day in dates:
            active[day].add(pair)
            coverage[day] += 1
        for offset in range(1, case.post_days + 1):
            coverage[last_day + timedelta(days=offset)] += 1
    return active, coverage, len(campaigns)


def _role(pair, active, events):
    if pair in active:
        return "direct"
    if not active:
        return "post"
    if events > 1:
        return "overlap"
    retailer, sku = next(iter(active))
    if pair[0] == retailer:
        return "other_sku"
    if pair[1] == sku:
        return "other_retailer"
    return "other_series"


def compare_portfolio(case: PortfolioCase) -> PortfolioReport:
    """Measure a joint plan against removing all listed offers on identical daily keys."""
    members = {member.key for member in case.members}
    if len(members) != len(case.members):
        raise ValueError("duplicate portfolio member")
    active, coverage, campaigns = _calendar(case, members)
    first = case.offers[0]
    unit = case.forecasts[0].volume_unit
    physical = {"diapers": {"piece"}, "tissues": {"kg", "g"}}
    if unit not in physical[first.category]:
        raise ValueError("portfolio requires a common physical unit for this category")
    seen = set()
    by_member, by_role = defaultdict(list), defaultdict(list)
    days = []
    for row in sorted(case.forecasts, key=lambda r: (r.day, r.key)):
        if row.volume_unit != unit:
            raise ValueError("mixed portfolio units")
        if row.key not in members or row.day not in coverage:
            raise ValueError("forecast outside declared portfolio or dates")
        if (row.key, row.day) in seen:
            raise ValueError("duplicate forecast daily key")
        seen.add((row.key, row.day))
        role = _role(row.key, active.get(row.day, set()), coverage[row.day])
        day = PortfolioDay(**row.model_dump(), role=role, difference=row.with_plan - row.without_plan,
                           covering_events=coverage[row.day])
        days.append(day)
        by_member[row.key].append(day)
        by_role[role].append(day)
    if len(days) != len(members) * len(coverage):
        raise ValueError("missing portfolio forecasts for one or more member dates")
    totals = [MemberTotal(retailer_id=r, sku_id=s, volume=_total(by_member[r, s]))
              for r, s in sorted(members)]
    return PortfolioReport(
        country=first.country, category=first.category, currency=first.currency, volume_unit=unit,
        as_of=case.as_of, post_days=case.post_days, campaigns=campaigns,
        overlapping_dates=sum(count > 1 for count in coverage.values()), total=_total(days),
        by_role={name: _total(rows) for name, rows in sorted(by_role.items())},
        by_member=totals, days=days,
    )
