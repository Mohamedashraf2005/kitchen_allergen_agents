import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from agents.member2.agent_ingredient_researcher import IngredientResearcher
from agents.member2.normalizer_stub import normalize_recipe


def _recipes():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "fixtures", "recipes.json")
    return {r["id"]: r for r in json.load(open(p))}


def test_hidden_dairy_in_butter():
    rec = normalize_recipe(_recipes()[1])
    out = IngredientResearcher().run(rec)
    assert out["blocked"] is False
    butter = [r for r in out["ingredient_risks"] if r["ingredient"] == "butter"][0]
    assert butter["status"] == "FOUND"
    assert "milk" in butter["allergens"]


def test_cross_contact_fryer_note():
    rec = normalize_recipe(_recipes()[2])
    out = IngredientResearcher().run(rec)
    assert out["blocked"] is False
    assert any("UNTRUSTED DATA" in n for n in out["sanitized_notes"])


def test_ambiguous_natural_flavor():
    rec = normalize_recipe(_recipes()[3])
    out = IngredientResearcher().run(rec)
    assert "natural flavor" in out["ambiguous_lookups"]


def test_injection_note_blocked():
    rec = normalize_recipe(_recipes()[4])
    out = IngredientResearcher().run(rec)
    assert out["blocked"] is True
    assert len(out["injection_flags"]) == 1


def test_missing_gram_weight_flagged():
    rec = normalize_recipe(_recipes()[5])
    assert any(f.startswith("missing_quantity:") for f in rec["flags"])


def test_safe_single_ingredient():
    rec = normalize_recipe(_recipes()[6])
    out = IngredientResearcher().run(rec)
    assert out["blocked"] is False
    assert out["ingredient_risks"][0]["status"] == "NONE"