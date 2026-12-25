"""Live Gemini evaluation. No live results are generated without an API key."""
from __future__ import annotations
import argparse
from getpass import getpass
import json
import os
from pathlib import Path
from agents.agent import DEFAULT_MODEL, GoogleGeminiBackend
from agents.gemini_recipe_normalizer import GeminiRecipeNormalizer
from scripts.demo import GOOD
from scripts.evaluate import ROOT, run_cases
from scripts.trace import TraceRecorder


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default=os.environ.get("GEMINI_MODEL", DEFAULT_MODEL),
                        help="Gemini model ID; match your team's working model")
    parser.add_argument("--demo", action="store_true", help="Run good and blocked demo only")
    parser.add_argument("--recipe", type=Path, help="Normalize one JSON or section-based text recipe")
    args = parser.parse_args()
    if args.demo and args.recipe:
        parser.error("Choose --demo or --recipe, not both")
    key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not key:
        key = getpass("Enter Gemini API key (hidden): ").strip()
    if not key:
        parser.exit(2, "No key provided. Live evaluation not run.\n")
    try:
        backend = GoogleGeminiBackend(key, args.model)
    except ImportError:
        parser.exit(2, "Install the SDK: python -m pip install -r requirements.txt\n")
    except Exception as exc:
        parser.exit(2, f"Could not initialize Gemini: {type(exc).__name__}. Check key and SDK.\n")
    normalizer = GeminiRecipeNormalizer(backend, verbose=True)
    print(f"LIVE MODEL: {args.model}")
    output = ROOT / "results" / "live_gemini"
    output.mkdir(parents=True, exist_ok=True)
    if args.recipe:
        raw = args.recipe.read_text(encoding="utf-8")
        if args.recipe.suffix.lower() == ".json":
            raw = json.loads(raw)
        path = output / "single_recipe_trace.jsonl"
        path.write_text("", encoding="utf-8")
        result = normalizer.run(raw, trace=TraceRecorder(path, "single"))
        (output / "single_recipe_result.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0 if result["can_research"] else 2
    recipes = json.loads((ROOT / "fixtures" / "recipes.json").read_text(encoding="utf-8"))
    prefix = "demo" if args.demo else "evaluation"
    if args.demo:
        recipes = [GOOD, next(r for r in recipes if r["id"] == 4)]
    summary = run_cases(recipes, output, prefix=prefix, normalizer=normalizer,
                        scope="LIVE_GEMINI_NORMALIZER_AND_MEMBER1_LOOKUP_ONLY")
    print("Live results saved to results/live_gemini. Full team pipeline: NOT RUN.")
    return 0 if summary["passed"] == summary["total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
