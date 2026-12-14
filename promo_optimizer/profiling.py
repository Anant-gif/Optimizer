"""Descriptive support in one validated sellout batch. No imputation or modeling."""
from collections import Counter
from datetime import date
from decimal import Decimal
from itertools import groupby, pairwise
from typing import Literal

from .config import Config
from .contracts import Contract, Id, Offer, Report, Sellout, VolumeUnit
from .validation import _validated_sellout

WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
Reference = Literal["list_price"]


class Event(Contract):
    campaign_id: Id | None
    first_observed: date
    last_observed: date
    active_days: int
    mechanic: Literal["price_cut", "bonus", "combined", "unknown", "mixed"]
    start_status: Literal["verified", "first_in_window", "after_gap", "uncertain", "inferred"]


class GroupProfile(Contract):
    retailer_id: Id
    sku_id: Id
    first_day: date
    last_day: date
    observed_days: int
    missing_days: int
    zero_sales_days: int
    unknown_flag_days: int
    missing_store_days: int
    store_comparisons: int
    store_changes: int
    sales_amount: Decimal
    sold_quantity: Decimal
    volume: Decimal
    asp: Decimal | None
    days_by_mechanic: dict[str, int]
    active_days_by_weekday: dict[str, int]
    verified_starts_by_weekday: dict[str, int]
    events: list[Event]
    depth_days_by_mechanic: dict[str, dict[str, int]]
    depth_unavailable: dict[str, int]


class Profile(Contract):
    validation: Report
    quantity_unit: VolumeUnit
    price_unit: VolumeUnit
    company_price_basis: Literal["consumer", "manufacturer", "unknown"]
    approved_reference: Reference | None
    standardized_volume: Decimal | None
    groups: list[GroupProfile]

    def summary(self) -> str:
        batch = self.validation
        lines = [
            f"{batch.country} {batch.category} | {batch.rows} observations | "
            f"volume unit {batch.volume_unit} | ASP in {batch.currency}/{self.quantity_unit}",
            f"Depth reference = {self.approved_reference or 'none approved'}",
        ]
        for group in self.groups:
            asp = f"{group.asp:.2f}" if group.asp is not None else "undefined"
            active = sum(group.active_days_by_weekday.values())
            starts = sum(group.verified_starts_by_weekday.values())
            inferred = sum(e.campaign_id is None for e in group.events)
            unverified = len(group.events) - inferred - starts
            stores = (f"{group.store_changes}/{group.store_comparisons}"
                      if group.store_comparisons else "no comparable days")
            lines.extend([
                f"{group.retailer_id}/{group.sku_id} | volume {group.volume} | ASP {asp} | "
                f"zero sales {group.zero_sales_days} | gaps (days) {group.missing_days} | "
                f"unknown flags (days) {group.unknown_flag_days} | store changes {stores}",
                f"  Active days {active} | verified starts {starts} | "
                f"unverified starts {unverified} | inferred streaks {inferred}",
            ])
            if self.approved_reference:
                supported = sum(sum(bands.values()) for bands in group.depth_days_by_mechanic.values())
                lines.append(f"  Price cut days with depth {supported} | "
                             f"unavailable {sum(group.depth_unavailable.values())}")
        return "\n".join(lines)


def _active(row: Sellout) -> bool:
    return row.company_price_promo is True or row.bonus_pack_flag is True


def _start_status(row: Sellout, previous: Sellout | None) -> str:
    if previous is None:
        return "first_in_window"
    if (row.day - previous.day).days > 1:
        return "after_gap"
    if previous.mechanic == "no_company_offer":
        return "verified"
    if _active(previous) and previous.campaign_id and previous.campaign_id != row.campaign_id:
        return "verified"
    return "uncertain"


def _event_rows(rows: list[Sellout]):
    # Within one SKU and retailer an ID counts once, even across gaps.
    campaigns: dict[str, list[Sellout]] = {}
    ordered = []
    streak = []
    for index, row in enumerate(rows):
        if not _active(row):
            continue
        if row.campaign_id is None:
            # Any intervening day, observed or missing, breaks an ID-free run.
            if not streak or (row.day - streak[-1].day).days > 1:
                streak = []
                ordered.append((streak, "inferred"))
            streak.append(row)
        else:
            if row.campaign_id not in campaigns:
                previous = rows[index - 1] if index else None
                campaigns[row.campaign_id] = []
                ordered.append((campaigns[row.campaign_id], _start_status(row, previous)))
            campaigns[row.campaign_id].append(row)

    for days, status in ordered:
        mechanics = {day.mechanic for day in days}
        if mechanics & {"unknown", "bonus_price_unknown"}:
            mechanic = "unknown"
        else:
            mechanic = days[0].mechanic if len(mechanics) == 1 else "mixed"
        event = Event(campaign_id=days[0].campaign_id, first_observed=days[0].day,
                      last_observed=days[-1].day, active_days=len(days),
                      mechanic=mechanic, start_status=status)
        yield event, days


def _company_depth(row: Offer, config: Config, reference: Reference | None):
    """Return a supported company price cut or the first unavailable reason."""
    if not row.company_price_promo:
        return None, "no_confirmed_price_cut"
    if row.bonus_pack_flag is None:
        return None, "unknown_mechanic"
    if reference is None:
        return None, "no_approved_reference"
    if config.company_price_basis == "unknown":
        return None, "unknown_price_basis"
    if row.list_price is None:
        return None, "missing_list_price"
    if row.company_promo_price is None:
        return None, "missing_promo_price"
    if row.company_promo_price >= row.list_price:
        return None, "non_discount"
    return 1 - row.company_promo_price / row.list_price, None


def _depth_support(rows: list[Sellout], config: Config, reference: Reference | None):
    buckets = {"price_cut": Counter(), "combined": Counter()}
    unavailable = Counter()
    for row in rows:
        if not row.company_price_promo:
            continue
        depth, reason = _company_depth(row, config, reference)
        if reason:
            unavailable[reason] += 1
        else:
            band = ("under_10_pct" if depth < Decimal("0.10") else
                    "10_to_under_20_pct" if depth < Decimal("0.20") else "20_pct_or_more")
            buckets[row.mechanic][band] += 1
    return buckets, unavailable


def _weekday_counts(dates):
    counts = Counter(day.weekday() for day in dates)
    return {name: counts[index] for index, name in enumerate(WEEKDAYS)}


def _profile_group(rows: list[Sellout], config: Config, reference: Reference | None):
    first, last = rows[0], rows[-1]
    amount = sum(row.sales_amount for row in rows)
    quantity = sum(row.sold_quantity for row in rows)
    comparisons = changes = 0
    for left, right in pairwise(rows):
        if ((right.day - left.day).days == 1
                and None not in (left.reporting_stores, right.reporting_stores)):
            comparisons += 1
            changes += left.reporting_stores != right.reporting_stores
    events = [event for event, _ in _event_rows(rows)]
    buckets, unavailable = _depth_support(rows, config, reference)
    return GroupProfile(
        retailer_id=first.retailer_id, sku_id=first.sku_id,
        first_day=first.day, last_day=last.day, observed_days=len(rows),
        missing_days=(last.day - first.day).days + 1 - len(rows),
        zero_sales_days=sum(row.sold_quantity == 0 for row in rows),
        unknown_flag_days=sum(None in (row.company_price_promo, row.bonus_pack_flag) for row in rows),
        missing_store_days=sum(row.reporting_stores is None for row in rows),
        store_comparisons=comparisons, store_changes=changes,
        sales_amount=amount, sold_quantity=quantity, volume=sum(row.volume for row in rows),
        asp=amount / quantity if quantity else None,
        days_by_mechanic=Counter(row.mechanic for row in rows),
        active_days_by_weekday=_weekday_counts(row.day for row in rows if _active(row)),
        verified_starts_by_weekday=_weekday_counts(
            event.first_observed for event in events if event.start_status == "verified"
        ),
        events=events, depth_days_by_mechanic=buckets, depth_unavailable=unavailable,
    )


def profile_sellout(records, config: Config, *, approved_reference: Reference | None = None) -> Profile:
    """Profile source mappings. Approve list price only after verifying price comparability."""
    if approved_reference not in (None, "list_price"):
        raise ValueError("only list_price is supported as an approved reference")
    report, rows = _validated_sellout(records, config)
    # Country and category are already fixed by the batch contract.
    groups = [_profile_group(list(group), config, approved_reference)
              for _, group in groupby(rows, key=lambda row: (row.retailer_id, row.sku_id))]
    return Profile(
        validation=report, quantity_unit=config.quantity_unit, price_unit=config.price_unit,
        company_price_basis=config.company_price_basis, approved_reference=approved_reference,
        standardized_volume=None if config.volume_unit == "pack" else sum(g.volume for g in groups),
        groups=groups,
    )
