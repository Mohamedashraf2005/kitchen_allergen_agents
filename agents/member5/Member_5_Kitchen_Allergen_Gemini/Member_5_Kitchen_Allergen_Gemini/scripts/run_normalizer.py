"""Normalize an individual recipe JSON or heading-based text file."""
import argparse
import json
from pathlib import Path
from agents.recipe_normalizer import normalize_recipe


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recipe", type=Path)
    args = parser.parse_args()
    raw = args.recipe.read_text(encoding="utf-8")
    if args.recipe.suffix.lower() == ".json":
        raw = json.loads(raw)
    result = normalize_recipe(raw)
    print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
    return 0 if result["can_research"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
