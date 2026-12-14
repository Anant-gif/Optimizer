import json
from pathlib import Path

from promo_optimizer import (BacktestReport, CampaignReport, Config, Plan, PortfolioCase,
                             PortfolioReport, PriceReport, Profile, Report, Sellout,
                             EconomicsCase, EconomicsReport, SimulationCase, SimulationReport, MappingRecipe, ReadinessReport)

if __name__ == "__main__":
    directory = Path(__file__).resolve().parent / "schemas"
    directory.mkdir(exist_ok=True)
    for model in (BacktestReport, CampaignReport, Config, Plan, PortfolioCase,
                  PortfolioReport, PriceReport, Profile, Report, Sellout,
                  EconomicsCase, EconomicsReport, SimulationCase, SimulationReport, MappingRecipe, ReadinessReport):
        schema = model.model_json_schema()
        (directory / f"{model.__name__}.json").write_text(json.dumps(schema, indent=2) + "\n")
