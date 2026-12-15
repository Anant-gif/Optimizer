import json
from pathlib import Path

from promo_optimizer.config import SeriesSpec
from promo_optimizer import (BacktestReport, CampaignReport, Config, Plan, PortfolioCase,
                             PortfolioReport, Report, Sellout,
                             EconomicsCase, EconomicsReport, SimulationCase, SimulationReport)

if __name__ == "__main__":
    directory = Path(__file__).resolve().parent / "schemas"
    directory.mkdir(exist_ok=True)
    for model in (SeriesSpec, BacktestReport, CampaignReport, Config, Plan, PortfolioCase,
                  PortfolioReport, Report, Sellout,
                  EconomicsCase, EconomicsReport, SimulationCase, SimulationReport):
        schema = model.model_json_schema()
        (directory / f"{model.__name__}.json").write_text(json.dumps(schema, indent=2) + "\n")
