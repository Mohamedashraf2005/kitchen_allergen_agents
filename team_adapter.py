"""Assemble the actual four agents. No silent mock fallback."""
import os
from getpass import getpass
from agents.agent import DEFAULT_MODEL, GoogleGeminiBackend
from agents.gemini_recipe_normalizer import GeminiRecipeNormalizer
from agents.member2.agent_ingredient_researcher import IngredientResearcher
from agents.member3.cross_contact_reviewer import CrossContactReviewer
from agents.member4.label_writer import LabelWriter
from agents.member4.pipeline_runner import KitchenAllergenPipeline

def create_pipeline(backend, verbose=False):
    return KitchenAllergenPipeline(
        GeminiRecipeNormalizer(backend, max_steps=4, max_tool_calls=2, verbose=verbose),
        IngredientResearcher(), CrossContactReviewer(), LabelWriter()
    )

def live_pipeline(verbose=False):
    key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or getpass("Enter Gemini API key (hidden): ").strip()
    if not key:
        raise RuntimeError("No API key supplied")
    return create_pipeline(GoogleGeminiBackend(key, os.getenv("GEMINI_MODEL", DEFAULT_MODEL)), verbose)

_pipeline = None
def run(recipe):
    global _pipeline
    if _pipeline is None:
        _pipeline = live_pipeline()
    return _pipeline.run(recipe)
