"""Root adapter for Member 5's acceptance harness."""
import os
from functools import lru_cache
from agents.member4.pipeline_runner import KitchenAllergenPipeline


def observe(result):
    research = result["research_result"] or {}
    review = result["review_result"] or {}
    return {
        "stages": result["stages"],
        "normalizer_status": result["normalizer_status"],
        "allergens": sorted({a for row in research.get("ingredient_risks", []) for a in row["allergens"]}),
        "contact_allergens": review.get("advisory", []),
        "unresolved": result["unresolved"],
        "reviewer_status": review.get("status"),
        "writer_called": result["writer_called"],
        "label": result["label"]["allergen_statement"] if result["label"] else None,
        "retry_counts": research.get("retry_counts", []),
        "llm": result["llm"],
    }


@lru_cache(maxsize=1)
def live_pipeline():
    from agents.member_5.agents.agent import GoogleGeminiBackend, DEFAULT_MODEL
    from agents.member_5.agents.gemini_recipe_normalizer import GeminiRecipeNormalizer
    backend = GoogleGeminiBackend(os.environ["GEMINI_API_KEY"], os.getenv("GEMINI_MODEL", DEFAULT_MODEL))
    return KitchenAllergenPipeline(normalizer=GeminiRecipeNormalizer(backend))


def run(case):
    return observe(live_pipeline().run(case))
