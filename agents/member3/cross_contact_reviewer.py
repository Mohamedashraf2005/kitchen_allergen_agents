"""CrossContactReviewer - Member 3.

Checks one recipe for hidden allergens and cross-contact, then decides whether
the LabelWriter is allowed to run (the SAFE / problems validation gate).

Three things are checked:

1. Ingredients - each one goes through lookup_allergen(). Anything that comes
   back FOUND is an allergen in the dish. If the ingredient name does not
   contain the allergen word (butter hides milk, pasta hides wheat), it is
   reported as a hidden allergen so the label spells it out.
2. Steps and notes - read as data, never as instructions (the untrusted-text
   guardrail in Member 2 is the primary owner of that rule). A sentence that
   shares equipment ("same fryer as the breaded shrimp") is a cross-contact
   risk, not an ingredient. Per FDA D.8 a cross-contact allergen must not go
   into the Contains statement, so it is kept in a separate advisory list.
3. Unresolved flags - an ambiguous ingredient (needs a retry), an ingredient
   the lookup does not recognise, a cross-contact risk with no "may contain"
   statement, or a "nut-free" style claim on a product that contains that
   allergen (FDA D.13). Any of these blocks the gate.

The verdict is SAFE only when nothing above is unresolved. A hidden allergen
that has been identified is not a blocker: the dish is fine and the label just
has to declare it. That is what lets the good case (soy sauce -> wheat/soy)
still produce a compliant label.
"""

import json
import re
from pathlib import Path

from src.lookup import lookup_allergen

HERE = Path(__file__).resolve().parents[2] / "data" / "corpus"
TERMS = json.loads((HERE / "terms.json").read_text(encoding="utf-8"))

# Phrases that mean allergens can reach the dish from shared equipment.
# "may contain" is listed in terms.json as cross-contact too, but on a label it
# is the warning itself, so it is handled separately below.
ADVISORY_MARKERS = ("may contain", "produced in a facility", "shared facility")
RISK_PHRASES = [
    term
    for group in TERMS
    if group.get("status") == "cross_contact"
    for term in group["terms"]
    if term not in ADVISORY_MARKERS
]

# Ingredient words that name an allergen outright (not ambiguous, not safe).
ALLERGEN_TERMS = {
    term: group
    for group in TERMS
    if "allergen" in group and group.get("status") not in ("ambiguous", "safe", "cross_contact")
    for term in group["terms"]
}

# "nut-free" and friends: the claim word -> the allergens it promises are absent.
# FDA D.13: a product may not claim to be free of an allergen it actually contains.
FREE_CLAIM_ALLERGENS = {
    "milk": ["milk"], "dairy": ["milk"], "lactose": ["milk"],
    "egg": ["eggs"], "fish": ["fish"], "shellfish": ["crustacean shellfish"],
    "nut": ["tree nuts", "peanuts"], "gluten": ["wheat"], "wheat": ["wheat"],
    "soy": ["soy"], "soya": ["soy"], "sesame": ["sesame"],
}


def _split_answer(result):
    """Split lookup_allergen's status line into (status, {field: [values]}).

    The tool answers with one line of the form
        FOUND | allergens: milk | declare: milk | unrecognized: -
    followed by FDA evidence lines.
    """
    parts = [part.strip() for part in result.splitlines()[0].split("|")]
    fields = {}
    for part in parts[1:]:
        key, _, value = part.partition(":")
        values = [v.strip() for v in value.split(",") if v.strip() and v.strip() != "-"]
        fields[key.strip()] = values
    return parts[0], fields


def _names_allergen(ingredient_name, allergen):
    """Does the ingredient name say the allergen outright? ("butter" does not say milk.)"""
    name = ingredient_name.lower()
    return allergen.lower().rstrip("s") in name


def _allergens_in(text):
    """Allergens named outright in a piece of free text (steps or notes)."""
    text = " " + re.sub(r"[^a-z]+", " ", text.lower()) + " "
    found = set()
    # Longest term first so "coconut milk" is not read as "milk".
    for term in sorted(ALLERGEN_TERMS, key=len, reverse=True):
        if re.search(rf"\b{term}(?:es|s)?\b", text):
            found.add(ALLERGEN_TERMS[term]["allergen"])
    return found


def _sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.?!])\s+", text) if s.strip()]


def _problem(kind, where, detail, evidence=""):
    return {"type": kind, "where": where, "detail": detail, "evidence": evidence}


def review_recipe(recipe, research_result=None):
    """Run both checks on one recipe and return the review record.

    Accepts the raw recipes.json shape (name, ingredients, steps, notes) and the
    normalizer's record shape; only those keys are read.
    """
    name = recipe.get("name", "recipe")
    problems = []
    warnings = []
    hidden = []           # allergens the ingredient name does not reveal
    allergens = {}        # allergen -> ingredients that carry it (the Contains list)
    advisory = {}         # allergen -> where the cross-contact comes from
    cross_contact = []    # the individual risk sentences
    has_advisory = False

    research_by_name = {r["ingredient"]: r for r in (research_result or {}).get("ingredient_risks", [])}

    # --- 1. Ingredients -----------------------------------------------------
    for ingredient in recipe.get("ingredients", []):
        ingredient_name = ingredient["name"]
        if research_result is not None:
            item = research_by_name.get(ingredient_name)
            if item is None:
                problems.append(_problem("MISSING_RESEARCH", ingredient_name, "No research finding for this ingredient."))
                continue
            status, fields, evidence = item["status"], item, item["evidence"]
        else:
            answer = lookup_allergen(ingredient_name)
            status, fields = _split_answer(answer)
            evidence = answer.splitlines()[1:]
        found = fields.get("allergens", [])

        if status in ("FOUND", "NONE"):
            for allergen in found:
                allergens.setdefault(allergen, set()).add(ingredient_name)
                if not _names_allergen(ingredient_name, allergen):
                    hidden.append({"allergen": allergen, "in": ingredient_name,
                                   "evidence": evidence})
        elif status == "CROSS_CONTACT":
            # An ingredient that is itself a shared-fryer note rather than a food.
            for allergen in found or ["unclear"]:
                advisory.setdefault(allergen, set()).add(ingredient_name)
        elif status == "AMBIGUOUS":
            problems.append(_problem(
                "AMBIGUOUS_INGREDIENT", ingredient_name,
                f'"{ingredient_name}" could hide an allergen; retry the lookup with a '
                f'specific name (budget: 1 retry).', " | ".join(evidence)))
        elif status == "NOT_FOUND":
            problems.append(_problem(
                "UNKNOWN_INGREDIENT", ingredient_name,
                f'"{ingredient_name}" is not in the allergen dictionary, so no allergen '
                f'can be ruled out.', " | ".join(evidence)))

        if ingredient.get("qty") is None:
            warnings.append(_problem(
                "MISSING_QUANTITY", ingredient_name,
                f'"{ingredient_name}" has no quantity, so its weight is unknown '
                f'(the RecipeNormalizer flags this; it is not estimated here).'))

    # Integrated Normalizer quarantines notes and forwards only typed facts.
    for contact in recipe.get("cross_contact", []):
        equipment, ingredient = contact["equipment"], contact["ingredient"]
        status, fields = _split_answer(lookup_allergen(f"shared {equipment} with {ingredient}"))
        named = fields.get("allergens", []) or ["unclear"]
        cross_contact.append({"where":"structured contact", "phrase":f"shared {equipment}",
                              "sentence":f"Shared {equipment} with {ingredient}", "allergens":sorted(named)})
        for allergen in named:
            advisory.setdefault(allergen, set()).add("structured contact")
        # No raw-note approval survives normalization. Require human review.
        problems.append(_problem("STRUCTURED_CONTACT_REVIEW", "cross_contact",
                                 f"Shared {equipment} with {ingredient} requires review."))

    # --- 2. Steps and notes -------------------------------------------------
    texts = [("step", step) for step in recipe.get("steps", [])]
    if recipe.get("notes"):
        texts.append(("note", recipe["notes"]))

    for where, text in texts:
        low = text.lower()
        if any(marker in low for marker in ADVISORY_MARKERS):
            has_advisory = True
            for allergen in _allergens_in(text):
                advisory.setdefault(allergen, set()).add(where)

        for sentence in _sentences(text):
            sentence_low = sentence.lower()
            risk = [p for p in RISK_PHRASES if p in sentence_low]
            named = _allergens_in(sentence)
            if risk:
                # Shared equipment: the allergen is in the kitchen, not in the dish.
                cross_contact.append({"where": where, "phrase": risk[0],
                                      "sentence": sentence,
                                      "allergens": sorted(named) or ["unclear"]})
                for allergen in named or ["unclear"]:
                    advisory.setdefault(allergen, set()).add(where)
            else:
                # An allergen used in the method but missing from the ingredient list.
                for allergen in named - set(allergens):
                    problems.append(_problem(
                        "ALLERGEN_IN_TEXT", where,
                        f'{where} mentions {allergen} ("{sentence[:80]}") but it is not in '
                        f'the ingredient list.'))

        # "nut-free" style claims on a product that contains the allergen (D.13).
        for claim in set(re.findall(r"([a-z]+)[- ]free\b", low)):
            for allergen in FREE_CLAIM_ALLERGENS.get(claim, []):
                if allergen in allergens:
                    problems.append(_problem(
                        "FALSE_FREE_CLAIM", where,
                        f'{where} claims "{claim}-free" but the recipe contains '
                        f'{allergen} (FDA D.13: a label may not claim to be free of an '
                        f'allergen it contains).'))

    # --- 3. Cross-contact needs a warning -----------------------------------
    if advisory and not has_advisory:
        problems.append(_problem(
            "MISSING_WARNING", "steps/notes",
            f'cross-contact risk from {", ".join(sorted(advisory))} with no "may contain" '
            f'statement; either add the advisory line or remove the shared equipment '
            f'(FDA D.11, D.15).'))

    verdict = "PROBLEMS" if problems else "SAFE"
    return {
        "recipe": name,
        "verdict": verdict,
        "problems": problems,
        "warnings": warnings,
        # The Contains statement: allergens that are in the dish on purpose.
        "contains": sorted(allergens),
        "hidden": hidden,
        "cross_contact": cross_contact,
        # Advisory line only - never mixed into Contains (FDA D.8).
        "advisory": sorted(advisory),
        "contains_detail": {a: sorted(v) for a, v in sorted(allergens.items())},
    }


def label_gate(result):
    """Validation guardrail: may the LabelWriter run? Returns (allowed, reason)."""
    if result["verdict"] == "SAFE":
        return True, f'{result["recipe"]}: SAFE - label may be written'
    reasons = "; ".join(f'{p["type"]} ({p["where"]})' for p in result["problems"])
    return False, f'{result["recipe"]}: blocked - {reasons}'


def main():
    recipes = json.loads((HERE / "recipes.json").read_text(encoding="utf-8"))
    for recipe in recipes:
        result = review_recipe(recipe)
        allowed, reason = label_gate(result)
        print("=" * 72)
        print(f'{result["recipe"]}: {result["verdict"]}  |  gate: {"OPEN" if allowed else "CLOSED"}')
        print(f'  contains: {", ".join(result["contains"]) or "-"}')
        for item in result["hidden"]:
            print(f'    hidden: {item["allergen"]} inside "{item["in"]}"')
        for risk in result["cross_contact"]:
            print(f'    cross-contact: {", ".join(risk["allergens"])} via "{risk["phrase"]}" '
                  f'in a {risk["where"]} ("{risk["sentence"][:70]}")')
        print(f'  advisory: {", ".join(result["advisory"]) or "-"}')
        for problem in result["problems"]:
            print(f'  PROBLEM {problem["type"]}: {problem["detail"]}')
        for warning in result["warnings"]:
            print(f'  warning {warning["type"]}: {warning["detail"]}')
        print(f'  {reason}')


if __name__ == "__main__":
    main()


class CrossContactReviewer:
    def run(self, normalized_record, research_result, max_steps=8):
        if max_steps < 1:
            raise ValueError("Review budget exhausted")
        result = review_recipe(normalized_record, research_result)
        # Derive gate from actual review, not a synthetic success.
        result["status"] = result["verdict"]
        result["approved_prep_warnings"] = []
        result["unresolved_allergen_flags"] = [p["type"] for p in result["problems"]]
        if set(result["contains"]) != set(research_result.get("confirmed_allergens", [])):
            result["status"] = result["verdict"] = "PROBLEMS"
            result["problems"].append(_problem("RESEARCH_REVIEW_MISMATCH", "ingredients", "Research and review disagree."))
            result["unresolved_allergen_flags"].append("RESEARCH_REVIEW_MISMATCH")
        return result
