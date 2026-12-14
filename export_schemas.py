import json
from pathlib import Path

from promo_optimizer import Config, Plan, Report, Sellout

if __name__ == "__main__":
    directory = Path(__file__).resolve().parent / "schemas"
    directory.mkdir(exist_ok=True)
    for model in (Config, Plan, Report, Sellout):
        schema = model.model_json_schema()
        (directory / f"{model.__name__}.json").write_text(json.dumps(schema, indent=2) + "\n")
