"""Campaign boundaries and approved company discount depth used by demand models."""
from datetime import date
from typing import Literal

from .config import Config
from .contracts import Contract, Id, Offer, Sellout

Reference = Literal["list_price"]


class Event(Contract):
    campaign_id: Id | None
    first_observed: date
    last_observed: date
    active_days: int
    mechanic: Literal["price_cut", "bonus", "combined", "unknown", "mixed"]
    start_status: Literal["verified", "first_in_window", "after_gap", "uncertain", "inferred"]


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
