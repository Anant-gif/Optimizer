"""Read one daily series. Keep archived decisions independent of observed outcomes."""
import io
import json

from pydantic import StrictBool

from .campaigns import DemandSettings
from .config import HEADERS, Config, SeriesSpec, producer_config
from .contracts import Contract, DailyKey
from .simulation import SimulationCase
from .validation import csv_records

MAX_FORECAST_ROWS = 100_000

KEYS = {k: HEADERS.get(k, k) for k in DailyKey.model_fields}
BOOKING = {k: "planned_" + k for k in ("company_price_promo", "bonus_pack_flag", "list_price",
                                     "company_promo_price", "campaign_id")}
BOOKING["decision_date"] = "decision_date"
MEASURES = ("sellout_quantity", "sellout_amount", "sellout_volume")


def project_series(records, cfg, *, plans=None, plan_config=None):
    """Only the daily key and explicitly archived terms can reach the plan model."""
    sales, booked, missing = [], [], set()
    for row in records:
        if None in row:
            raise ValueError("Too many CSV fields")
        if any(row.get(name, "").strip() for name in BOOKING.values()):
            if plans is not None:
                raise ValueError("Choose embedded bookings or a separate plans.csv.")
            key = {name: row[name] for name in KEYS.values()}
            booked.append(key | {field: row.get(name, "") for field, name in BOOKING.items()})
            # A booking can survive a missing sales report. Explicit zeros are observations.
            if all(not row[name].strip() for name in MEASURES):
                missing.add(tuple(row[name].strip() for name in KEYS.values()))
                continue
        sales.append({name: row[name] for name in cfg.columns.values()})
    if missing and any(tuple(row[name].strip() for name in KEYS.values()) in missing for row in sales):
        raise ValueError("Duplicate daily key across a booking-only row and a sales observation.")
    if booked:
        scope = cfg.model_dump(include=set(SeriesSpec.model_fields))
        plan_config = Config(**scope, contract_version="1", dataset="plan",
                             columns=KEYS | {k: k for k in BOOKING})
        plans = booked
    return sales, plans, plan_config


class History(Contract):
    sales: str
    sales_mapping: Config
    plans: str | None = None
    plan_mapping: Config | None = None
    standard_headers: StrictBool = False

    def records(self):
        if (self.plans is None) != (self.plan_mapping is None):
            raise ValueError("Provide both the plan CSV and its unit declaration, or omit both.")
        sales = _records(self.sales_mapping, self.sales)
        plans = list(_records(self.plan_mapping, self.plans)) if self.plans is not None else None
        if self.standard_headers:
            return project_series(sales, self.sales_mapping, plans=plans, plan_config=self.plan_mapping)
        return list(sales), plans, self.plan_mapping


class Inputs(History):
    simulation: str
    economics: str | None = None
    approve_list: StrictBool = False
    unchecked_coverage: StrictBool = False

    def model_inputs(self):
        case = SimulationCase.model_validate_json(self.simulation)
        count = ((case.end - case.start).days + 1) * len(case.members) * len(case.calendars)
        if count > MAX_FORECAST_ROWS:
            raise ValueError("The local planner supports up to 100,000 daily forecast rows. Reduce the scope.")
        sales, plans, plan_config = self.records()
        settings = DemandSettings(min_reporting_stores=None if self.unchecked_coverage else 1)
        options = dict(plans=plans, plan_config=plan_config, settings=settings,
                       approved_reference="list_price" if self.approve_list else None)
        return sales, self.sales_mapping, case, options


def _records(config, content):
    return csv_records(io.StringIO(content.removeprefix("\ufeff"), newline=""), config)


def read_history(folder):
    standard = (folder / "series.json").is_file()
    with_plan = (folder / "plans.csv").is_file()
    if not standard and with_plan != (folder / "plan.yaml").is_file():
        raise ValueError("Supply plans.csv with plan.yaml, or omit both.")
    return History(sales_mapping=producer_config(folder, "sellout"), standard_headers=standard,
                   sales=(folder / "sales.csv").read_bytes().decode("utf-8-sig"),
                   plans=(folder / "plans.csv").read_bytes().decode("utf-8-sig") if with_plan else None,
                   plan_mapping=producer_config(folder, "plan") if with_plan else None)


def prepared(folder):
    def read(name):
        return (folder / name).read_bytes().decode("utf-8-sig")

    settings = json.loads(read("manifest.json")) if (folder / "manifest.json").exists() else {}
    if not isinstance(settings, dict):
        raise ValueError("Expected a manifest object.")
    return Inputs(**dict(read_history(folder)), simulation=read("simulation.json"),
                  economics=read("economics.json") if (folder / "economics.json").is_file() else None,
                  approve_list=settings.get("approve_list", False),
                  unchecked_coverage=settings.get("unchecked_coverage", False))
