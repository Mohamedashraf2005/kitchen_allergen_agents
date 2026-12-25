"""Offline test-double evaluation. Does NOT call Gemini."""
import json
from agents.gemini_recipe_normalizer import GeminiRecipeNormalizer
from tests.scripted_backend import ScriptedBackend
from scripts.evaluate import ROOT, run_cases
from scripts.demo import GOOD


def main():
    recipes=json.loads((ROOT/"fixtures"/"recipes.json").read_text(encoding="utf-8"))
    normalizer=GeminiRecipeNormalizer(ScriptedBackend())
    output=ROOT/"results"/"mock_gemini"
    print("OFFLINE MOCK — no Google Gemini API requests.")
    s1=run_cases(recipes,output,normalizer=normalizer,scope="MOCK_GEMINI_AND_REAL_MEMBER1_LOOKUP")
    s2=run_cases([GOOD, next(r for r in recipes if r["id"]==4)],output,prefix="demo",
                 normalizer=normalizer,scope="MOCK_GEMINI_AND_REAL_MEMBER1_LOOKUP")
    return int(s1["passed"]!=s1["total"] or s2["passed"]!=s2["total"])


if __name__ == "__main__":
    raise SystemExit(main())
