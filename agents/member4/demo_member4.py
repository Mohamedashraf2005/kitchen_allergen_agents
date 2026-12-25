"""Run the six project fixtures with the production pipeline."""
from pathlib import Path
import json
from .pipeline_runner import KitchenAllergenPipeline

if __name__ == "__main__":
    pipeline = KitchenAllergenPipeline()
    for recipe in json.loads((Path(__file__).resolve().parents[2] / "data/recipes.json").read_text()):
        result = pipeline.run(recipe)
        print(recipe["name"], result["status"], result["stages"][-1],
              result["label"]["allergen_statement"] if result["label"] else result["halt_reason"])
