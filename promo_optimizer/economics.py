"""Value complete M5 calendars under explicit manufacturer terms."""
from datetime import date, timedelta
from decimal import Decimal, localcontext
from typing import Literal

from pydantic import Field

from .contracts import Category, Contract, Currency, Id, Quantity
from .portfolio import Member
from .simulation import SimulationReport


class UnitTerms(Member):
    receipt_before_funding: Quantity | None = None
    variable_cost: Quantity | None = None


class OfferTerms(Member):
    calendar: Id
    campaign_id: Id
    funding_per_unit: Quantity | None = None
    fixed_fee: Quantity | None = None


class SelectionPolicy(Contract):
    objective: Literal["maximize_contribution", "maximize_volume"]
    candidates: list[Id] = Field(min_length=1)
    budget: Quantity | None = None
    max_active_member_days: int | None = Field(default=None, ge=0, strict=True)


class EconomicsCase(Contract):
    country: Id
    category: Category
    currency: Currency
    volume_unit: Literal["piece", "g", "kg"]
    as_of: date
    start: date
    end: date
    units: list[UnitTerms]
    offers: list[OfferTerms]
    policy: SelectionPolicy | None = None


class Contribution(Contract):
    volume: Quantity
    receipts_before_funding: Quantity
    variable_cost: Quantity
    funding: Quantity
    fixed_fees: Quantity
    spend: Quantity
    contribution: Decimal


class CampaignSpend(Member):
    campaign_id: Id
    funded_volume: Quantity
    funding: Quantity
    fixed_fee: Quantity


class EconomicsResult(Contract):
    name: Id
    active_member_days: int
    forecast_volume: Quantity | None = None
    forecast_spend: Quantity | None = None
    totals: Contribution | None
    campaigns: list[CampaignSpend]
    vs_no_offers: Decimal | None
    vs_reference: Decimal | None
    issues: list[str]
    warnings: list[str]
    status: Literal["comparison_only", "incomplete", "budget_unknown", "over_budget",
                    "over_day_limit", "feasible"]


class EconomicsReport(Contract):
    case: EconomicsCase
    reference: Id
    response_method: Literal["linear", "catboost"] = "linear"
    reporting_coverage_checked: bool
    no_offers: Contribution | None
    results: list[EconomicsResult]
    selection: Literal["no_policy", "budget_unknown", "incomplete_candidates", "no_feasible_calendar", "selected"]
    best_calendars: list[str]

    def summary(self):
        def fmt(value):
            return "–" if value is None else f"{value:,.2f}"

        c = self.case
        volume = c.policy and c.policy.objective == "maximize_volume"
        lines = [
            f"{c.country} {c.category} | amounts in {c.currency} | volume in {c.volume_unit} | {c.start} through {c.end}",
            f"Contribution without offers {fmt(self.no_offers.contribution if self.no_offers else None)}"
            f" | reference {self.reference}",
            "Spend includes funding on all active volume and one fee per offer window.",
            f"{'Calendar':<21} {'Spend':>11} {'Contribution':>14} {'vs no offers':>13} {'vs reference':>13}  Status",
        ]
        if volume:
            lines[-1] += f"  Volume ({c.volume_unit})"
        if self.response_method == "catboost":
            lines.insert(1, "Experimental CatBoost response.")
        if not self.reporting_coverage_checked:
            lines.insert(1, "Reporting coverage unchecked.")
        for r in self.results:
            t = r.totals
            lines.append(f"{r.name:<21} {fmt(r.forecast_spend if not t else t.spend):>11} "
                         f"{fmt(t.contribution if t else None):>14} {fmt(r.vs_no_offers):>13} "
                         f"{fmt(r.vs_reference):>13}  {r.status}" + (f"  {fmt(r.forecast_volume)}" if volume else ""))
            if r.issues or r.warnings:
                lines.append("  " + ", ".join(r.issues + r.warnings))
        if c.policy:
            lines.append(f"Forecast spend limit {fmt(c.policy.budget)} {c.currency}")
            if c.policy.max_active_member_days is not None:
                lines.append(f"Active member-day limit {c.policy.max_active_member_days}")
        metric = "volume" if volume else "contribution"
        lines.append(f"Highest feasible {metric} | " + ", ".join(self.best_calendars)
                     if self.best_calendars else f"No selection | {self.selection}")
        return "\n".join(lines)


def _index(items, key, allowed, label):
    indexed = {key(item): item for item in items}
    if len(indexed) != len(items) or not indexed.keys() <= allowed:
        raise ValueError(f"duplicate or out-of-scope {label}")
    return indexed


def _inputs(report, case):
    scope = report.case
    for field in ("country", "category", "currency", "volume_unit", "as_of", "start", "end"):
        if getattr(scope, field) != getattr(case, field):
            raise ValueError(f"economics and simulation disagree on {field}")
    members = {m.key for m in scope.members}
    calendars = {c.name: c for c in scope.calendars}
    if len(calendars) != len(scope.calendars) or scope.reference not in calendars:
        raise ValueError("invalid simulation calendar names or reference")
    if len(members) != len(scope.members) or not case.as_of < case.start <= case.end:
        raise ValueError("invalid simulation members or dates")
    results = _index(report.results, lambda r: r.name, calendars.keys(), "simulation results")
    if results.keys() != calendars.keys():
        raise ValueError("missing simulation results")
    units = _index(case.units, lambda u: u.key, members, "unit terms")
    windows = {(c.name, (o.retailer_id, o.sku_id), o.campaign_id)
               for c in scope.calendars for o in c.offers}
    if len(windows) != sum(len(c.offers) for c in scope.calendars):
        raise ValueError("duplicate simulation offer ID within a member and calendar")
    offers = _index(case.offers, lambda o: (o.calendar, o.key, o.campaign_id), windows, "offer terms")
    if case.policy:
        names = case.policy.candidates
        if len(set(names)) != len(names) or not set(names) <= calendars.keys():
            raise ValueError("duplicate or unknown candidate")
    return members, calendars, units, offers


def _check_days(result, calendar, case, members, baseline):
    """Check the common grid and campaign identity before attaching rates."""
    active = {}
    for offer in calendar.offers:
        if not case.start <= offer.day <= offer.end <= case.end:
            raise ValueError("invalid simulation offer dates")
        for offset in range((offer.end - offer.day).days + 1):
            key = (offer.retailer_id, offer.sku_id), offer.day + timedelta(days=offset)
            if key in active or offer.campaign_id is None:
                raise ValueError("invalid simulation offer window")
            active[key] = offer.campaign_id
    expected = len(members) * ((case.end - case.start).days + 1)
    seen = set()
    for d in result.days:
        key = d.key, d.day
        if key in seen or d.key not in members or not case.start <= d.day <= case.end:
            raise ValueError("invalid simulation daily grid")
        seen.add(key)
        if d.campaign_id != active.get(key) or d.baseline != baseline.get(key):
            raise ValueError("inconsistent simulation campaign or baseline")
        if d.forecast is not None and (d.forecast < 0 or d.issues):
            raise ValueError("invalid daily forecast")
    if len(seen) != expected or not active.keys() <= seen or len(active) != result.active_days:
        raise ValueError("incomplete simulation daily grid")
    if (result.forecast is None) != any(d.forecast is None for d in result.days):
        raise ValueError("inconsistent forecast coverage")
    if result.forecast is not None and sum(d.forecast for d in result.days) != result.forecast:
        raise ValueError("inconsistent forecast total")


def _value(volumes, units, campaigns):
    receipts = sum(q * units[key].receipt_before_funding for key, q in volumes.items())
    cost = sum(q * units[key].variable_cost for key, q in volumes.items())
    funding = sum(c.funding for c in campaigns)
    fees = sum(c.fixed_fee for c in campaigns)
    return Contribution(volume=sum(volumes.values()), receipts_before_funding=receipts,
                        variable_cost=cost, funding=funding, fixed_fees=fees, spend=funding + fees,
                        contribution=receipts - cost - funding - fees)


def _status(policy, name, days, totals, spend):
    if not policy or name not in policy.candidates:
        return "comparison_only"
    if policy.max_active_member_days is not None and days > policy.max_active_member_days:
        return "over_day_limit"
    if spend is None or (policy.objective == "maximize_contribution" and totals is None):
        return "incomplete"
    if policy.budget is None:
        return "budget_unknown"
    return "feasible" if spend <= policy.budget else "over_budget"


def _select(policy, results):
    if not policy:
        return "no_policy", []
    if policy.budget is None:
        return "budget_unknown", []
    if any(r.status == "incomplete" for r in results):
        return "incomplete_candidates", []
    feasible = [r for r in results if r.status == "feasible"]
    if not feasible:
        return "no_feasible_calendar", []

    def score(result):
        if policy.objective == "maximize_volume":
            return result.forecast_volume
        return result.totals.contribution

    best = max(map(score, feasible))
    return "selected", sorted(r.name for r in feasible if score(r) == best)


def evaluate_economics(report: SimulationReport, case: EconomicsCase) -> EconomicsReport:
    """Compare supplied joint calendars. A selection requires an explicit policy and budget."""
    with localcontext() as context:
        context.prec = max(context.prec, 60)
        return _evaluate(report, case)


def _evaluate(report, case):
    members, calendars, units, offers = _inputs(report, case)
    baseline = {(d.key, d.day): d.baseline for d in report.results[0].days}
    if any(v is not None and v < 0 for v in baseline.values()):
        raise ValueError("negative baseline")
    base_volume = dict.fromkeys(members, Decimal(0))
    common = []
    if any(v is None for v in baseline.values()):
        common.append("missing_baseline")
    else:
        for (key, _), volume in baseline.items():
            base_volume[key] += volume
        if sum(base_volume.values()) != report.baseline:
            raise ValueError("inconsistent simulation baseline total")
    missing_rates = []
    for key in sorted(members):
        rate = units.get(key)
        if not rate or rate.receipt_before_funding is None or rate.variable_cost is None:
            missing_rates.append(f"missing_unit_terms {key[0]}/{key[1]}")
    ordinary = None if common or missing_rates else _value(base_volume, units, [])
    results = []
    for r in report.results:
        calendar = calendars[r.name]
        _check_days(r, calendar, case, members, baseline)
        issues = common + sorted(r.issues)
        if r.forecast is None:
            issues.append("missing_forecast")
        terms = {}
        for window in calendar.offers:
            pair = window.retailer_id, window.sku_id
            term = offers.get((r.name, pair, window.campaign_id))
            if not term or term.funding_per_unit is None or term.fixed_fee is None:
                issues.append(f"missing_offer_terms {pair[0]}/{pair[1]}/{window.campaign_id}")
            else:
                terms[pair, window.campaign_id] = term
        campaigns = []
        totals = spend = None
        if not issues:
            volumes = dict.fromkeys(members, Decimal(0))
            funded = dict.fromkeys(terms, Decimal(0))
            for d in r.days:
                volumes[d.key] += d.forecast
                if d.campaign_id is not None:
                    funded[d.key, d.campaign_id] += d.forecast
            for key, term in terms.items():
                campaigns.append(CampaignSpend(
                    retailer_id=term.retailer_id, sku_id=term.sku_id, campaign_id=term.campaign_id,
                    funded_volume=funded[key], funding=funded[key] * term.funding_per_unit,
                    fixed_fee=term.fixed_fee))
            if missing_rates:
                spend = sum((c.funding for c in campaigns), Decimal(0)) + sum(c.fixed_fee for c in campaigns)
            else:
                totals = _value(volumes, units, campaigns)
                spend = totals.spend
        results.append(EconomicsResult(
            name=r.name, active_member_days=r.active_days, totals=totals, campaigns=campaigns,
            forecast_volume=r.forecast, forecast_spend=spend,
            vs_no_offers=totals.contribution - ordinary.contribution if totals else None,
            vs_reference=None, issues=issues + missing_rates, warnings=r.warnings,
            status=_status(case.policy, r.name, r.active_days, totals, spend)))
    reference = next(r.totals for r in results if r.name == report.case.reference)
    if reference:
        results = [r.model_copy(update={"vs_reference": r.totals.contribution - reference.contribution})
                   if r.totals else r for r in results]
    selection, best = _select(case.policy, results)
    return EconomicsReport(case=case, reference=report.case.reference, response_method=report.response_method, no_offers=ordinary,
                           reporting_coverage_checked=report.settings.min_reporting_stores is not None,
                           results=results, selection=selection, best_calendars=best)
