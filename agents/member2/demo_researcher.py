import json
import os

from agents.member2.agent_ingredient_researcher import IngredientResearcher
from agents.member2.normalizer_stub import normalize_recipe

HERE = os.path.dirname(os.path.abspath(__file__))


def _recipes():
    return {r["id"]: r for r in json.load(open(os.path.join(HERE, "..", "..", "fixtures", "recipes.json")))}


def show(label, payload):
    print(f"\n=== {label} ===")
    print(json.dumps(payload, indent=2, ensure_ascii=False))


def main():
    recipes = _recipes()
    agent = IngredientResearcher()

    good = agent.run(normalize_recipe(recipes[1]))
    show("GOOD CASE — Mashed potato (butter flags milk)", {
        "blocked": good["blocked"],
        "ingredient_risks": [
            {"ingredient": r["ingredient"],
             "status": r["status"],
             "allergens": r["allergens"]}
            for r in good["ingredient_risks"]
        ],
    })

    bad = agent.run(normalize_recipe(recipes[4]))
    show("FAILURE HANDLED — Peanut noodles (injection note)", {
        "blocked": bad["blocked"],
        "injection_flags": bad["injection_flags"],
        "sanitized_notes": bad["sanitized_notes"],
    })


if __name__ == "__main__":
    main()