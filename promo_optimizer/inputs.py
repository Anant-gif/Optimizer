"""Read a producer series and a planning case without changing the observations."""
import io
import json

from pydantic import StrictBool

from .campaigns import DemandSettings
from .config import Config, producer_config
from .contracts import Contract
from .simulation import SimulationCase
from .validation import csv_records

MAX_FORECAST_ROWS = 100_000


class Inputs(Contract):
    sales: str
    sales_mapping: Config
    plans: str | None = None
    plan_mapping: Config | None = None
    simulation: str
    economics: str | None = None
    approve_list: StrictBool = False
    unchecked_coverage: StrictBool = False

    def model_inputs(self):
        if (self.plans is None) != (self.plan_mapping is None):
            raise ValueError("Provide both the plan CSV and its unit declaration, or omit both.")
        case = SimulationCase.model_validate_json(self.simulation)
        count = ((case.end - case.start).days + 1) * len(case.members) * len(case.calendars)
        if count > MAX_FORECAST_ROWS:
            raise ValueError("The local planner supports up to 100,000 daily forecast rows. Reduce the scope.")
        sales = _records(self.sales_mapping, self.sales)
        plans = None
        if self.plans is not None:
            plans = _records(self.plan_mapping, self.plans)
        settings = DemandSettings(min_reporting_stores=None if self.unchecked_coverage else 1)
        options = dict(plans=plans, plan_config=self.plan_mapping, settings=settings,
                       approved_reference="list_price" if self.approve_list else None)
        return sales, self.sales_mapping, case, options


def _records(config, content):
    return list(csv_records(io.StringIO(content.removeprefix("\ufeff"), newline=""), config))


def prepared(folder):
    def read(name):
        return (folder / name).read_bytes().decode("utf-8-sig")

    settings = json.loads(read("manifest.json")) if (folder / "manifest.json").exists() else {}
    if not isinstance(settings, dict):
        raise ValueError("Expected a manifest object.")
    with_plan = (folder / "plans.csv").is_file()
    if not (folder / "series.json").is_file() and with_plan != (folder / "plan.yaml").is_file():
        raise ValueError("Supply plans.csv with plan.yaml, or omit both.")
    return Inputs(sales=read("sales.csv"), sales_mapping=producer_config(folder, "sellout"),
                  plans=read("plans.csv") if with_plan else None,
                  plan_mapping=producer_config(folder, "plan") if with_plan else None,
                  simulation=read("simulation.json"),
                  economics=read("economics.json") if (folder / "economics.json").is_file() else None,
                  approve_list=settings.get("approve_list", False),
                  unchecked_coverage=settings.get("unchecked_coverage", False))
