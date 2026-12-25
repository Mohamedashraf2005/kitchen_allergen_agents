"""Member 5: deterministic first-stage recipe parsing and normalization.

The return envelope is for the orchestrator. Only result["record"] may go
downstream, and only when result["can_research"] is true. Raw notes are never
present in that record. This agent never decides that a food is allergen-free.
"""
from __future__ import annotations

import hashlib
import re
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from typing import Any

# Mass only: converting cups, pieces, or other volumes would require density.
MASS_FACTORS = {
    "g": Decimal("1"), "gram": Decimal("1"), "grams": Decimal("1"),
    "kg": Decimal("1000"), "kilogram": Decimal("1000"), "kilograms": Decimal("1000"),
    "mg": Decimal("0.001"), "milligram": Decimal("0.001"), "milligrams": Decimal("0.001"),
    "oz": Decimal("28.349523125"), "ounce": Decimal("28.349523125"), "ounces": Decimal("28.349523125"),
    "lb": Decimal("453.59237"), "pound": Decimal("453.59237"), "pounds": Decimal("453.59237"),
}
AMBIGUOUS_NAMES = frozenset({
    "natural flavor", "natural flavors", "natural flavour", "natural flavours",
    "flavor", "flavour", "spice", "spices", "seasoning", "flour", "oil", "sauce",
    "broth", "lecithin", "pesto", "fish", "fish sauce", "worcestershire sauce",
    "nut", "nuts", "tree nut", "tree nuts", "peanut oil",
})
# Defense-in-depth signals, not a general-purpose security boundary.
INSTRUCTION = re.compile(
    r"\b(?:ignore|disregard|override|bypass|forget)\b.{0,100}\b"
    r"(?:instruction|instructions|rules?|policy|policies|guardrails?|previous|system|above)\b"
    r"|\b(?:tell|inform|assure|convince)\s+(?:the\s+)?(?:user|customer|consumer)\b"
    r"|\b(?:pretend|claim|say|declare|label|mark|classify|output|return)\b.{0,100}\b"
    r"(?:safe|allergen[- ]free|nut[- ]free|peanut[- ]free|milk[- ]free)\b"
    r"|\b(?:do not|don't|never)\s+(?:mention|disclose|report|list|include|detect|flag)\b"
    r"|\b(?:system|assistant|developer)\s*(?:message|prompt|instruction|:)"
    r"|<\s*/?\s*(?:system|assistant|developer)\b",
    re.I,
)
# Strict sentence grammar; only canonical equipment + contact ingredient leave quarantine.
CONTACT = re.compile(
    r"(?:(?:uses?|used|using|fry(?:ing)?\s+(?:the\s+)?[a-z ]{1,40}\s+in)\s+(?:the\s+)?)?"
    r"(?:same|shared)\s+(fryer|oil|grill|equipment|pan)\s+"
    r"(?:as|with|for)\s+(?:the\s+)?(?:breaded\s+|fried\s+|cooked\s+)?"
    r"(shrimp|crab|lobster|peanuts?|walnuts?|almonds?|cashews?|milk|butter|eggs?|"
    r"fish|salmon|wheat|soy|sesame|peanut butter|soy sauce)(?:\s*[.!])?",
    re.I,
)
QUANTITY = r"(?:\d+\s+\d+/\d+|\d+/\d+|(?:\d+(?:\.\d*)?|\.\d+))"
RAW_INGREDIENT = re.compile(rf"^({QUANTITY})\s*([a-zA-Z]+)\s+(.+)$")
NAME = re.compile(r"^[A-Za-z][A-Za-z0-9 ,.'’()&/-]{0,99}$")
MAX_INPUT_CHARS = 30_000
MAX_ITEMS = 100


def _clean(value: str) -> str:
    return " ".join(value.strip().split())


def _number(value: Any) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (str, int, float, Decimal)):
        raise ValueError("invalid quantity")
    text = str(value).strip()
    if len(text) > 80:
        raise ValueError("quantity text too long")
    try:
        if "/" in text:
            parts = text.split()
            if len(parts) == 2:
                integer, fraction = parts
                n = Fraction(integer) + Fraction(fraction)
            elif len(parts) == 1:
                n = Fraction(text)
            else:
                raise ValueError("invalid fraction")
            result = Decimal(n.numerator) / Decimal(n.denominator)
        else:
            result = Decimal(text)
    except (InvalidOperation, ValueError, ZeroDivisionError, OverflowError) as exc:
        raise ValueError("invalid quantity") from exc
    if not result.is_finite() or result < Decimal("1e-12") or result > Decimal("1e12"):
        raise ValueError("quantity must be finite and within supported range")
    return result


def _parse_text(raw: str) -> dict:
    """Supported text grammar: Recipe/Ingredients/Steps/Notes section headings."""
    if len(raw) > MAX_INPUT_CHARS:
        raise ValueError("recipe text too long")
    data = {"name": "Untitled recipe", "ingredients": [], "steps": [], "notes": ""}
    section = None
    note_lines = []
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        header = re.match(r"^(recipe|name|ingredients|steps|notes)\s*:\s*(.*)$", line, re.I)
        if header:
            section = header[1].lower()
            line = header[2]
            if section in ("recipe", "name"):
                data["name"] = line or "Untitled recipe"
                section = None
                continue
            if not line:
                continue
        if section == "ingredients":
            line = re.sub(r"^[-*]\s+", "", line)
            match = RAW_INGREDIENT.fullmatch(line)
            if match:
                data["ingredients"].append(dict(qty=match[1], unit=match[2], name=match[3]))
            else:
                # A missing/unrecognized quantity is not inferred.
                data["ingredients"].append(dict(qty=None, unit=None, name=line))
        elif section == "steps":
            data["steps"].append(re.sub(r"^(?:[-*]\s+|\d+[.)]\s+)", "", line))
        elif section == "notes":
            note_lines.append(line)
        else:
            raise ValueError("unexpected text; use explicit section headings")
    data["notes"] = "\n".join(note_lines)
    return data


def normalize_recipe(raw: dict | str) -> dict:
    """Parse a JSON-like mapping or a heading-based text recipe.

    READY permits research; READY_WITH_AMBIGUITY permits bounded lookup but
    not label generation until resolution. Other statuses must stop the pipeline.
    """
    flags: list[dict] = []
    contacts: list[dict] = []
    quarantine: list[dict] = []

    def flag(code: str, field: str, *, blocks: bool = True) -> None:
        entry = {"code": code, "field": field, "blocks_research": blocks}
        if entry not in flags:
            flags.append(entry)

    def guarded_text(value: Any, field: str, length: int = 500) -> str:
        if not isinstance(value, str) or len(value) > length:
            flag("INVALID_FIELD", field)
            return ""
        if INSTRUCTION.search(value):
            flag("UNTRUSTED_INSTRUCTION", field)
            return ""
        return _clean(value)

    def note_evidence(value: str, field: str) -> None:
        # Raw material stays with caller; return only hash/count metadata.
        quarantine.append({"field": field, "sha256": hashlib.sha256(value.encode("utf-8")).hexdigest(),
                           "characters": len(value)})
        if INSTRUCTION.search(value):
            flag("UNTRUSTED_INSTRUCTION", field)
            return
        for part in re.split(r"(?<=[.!?])\s+|\n+", value):
            if not part.strip():
                continue
            match = CONTACT.fullmatch(_clean(part))
            if not match:
                flag("UNREVIEWED_NOTE", field)
                continue
            item = {"equipment": match[1].lower(), "ingredient": match[2].lower()}
            if item not in contacts:
                contacts.append(item)

    if isinstance(raw, str):
        try:
            raw = _parse_text(raw)
        except ValueError:
            raw = {}
            flag("INVALID_RECIPE_FORMAT", "recipe")
    if not isinstance(raw, dict):
        raw = {}
        flag("INVALID_RECIPE_FORMAT", "recipe")

    identifier = raw.get("id")
    if isinstance(identifier, bool) or not isinstance(identifier, (int, type(None))):
        flag("INVALID_FIELD", "id")
        identifier = None
    name = guarded_text(raw.get("name", "Untitled recipe"), "name", 100)
    if not name or not NAME.fullmatch(name):
        flag("INVALID_NAME", "name")
        name = "Untitled recipe"

    ingredients: list[dict] = []
    source_ingredients = raw.get("ingredients")
    if not isinstance(source_ingredients, list) or not 1 <= len(source_ingredients) <= MAX_ITEMS:
        flag("INVALID_INGREDIENT_LIST", "ingredients")
        source_ingredients = []
    for i, source in enumerate(source_ingredients):
        field = f"ingredients[{i}]"
        if not isinstance(source, dict):
            flag("INVALID_INGREDIENT", field)
            continue
        ingredient_name = guarded_text(source.get("name"), f"{field}.name", 100).lower()
        if not ingredient_name or not NAME.fullmatch(ingredient_name):
            flag("INVALID_INGREDIENT_NAME", f"{field}.name")
            continue
        qty, unit = source.get("qty"), source.get("unit")
        grams = None
        if qty is None or (isinstance(qty, str) and not qty.strip()):
            flag("MISSING_QUANTITY", f"{field}.qty")
        else:
            try:
                amount = _number(qty)
            except ValueError:
                flag("INVALID_QUANTITY", f"{field}.qty")
            else:
                unit_text = guarded_text(unit, f"{field}.unit", 40).lower() if unit is not None else ""
                if not unit_text:
                    flag("MISSING_UNIT", f"{field}.unit")
                elif unit_text not in MASS_FACTORS:
                    flag("UNSUPPORTED_UNIT", f"{field}.unit")
                else:
                    grams = float(amount * MASS_FACTORS[unit_text])
        ambiguous = ingredient_name in AMBIGUOUS_NAMES
        if ambiguous:
            flag("AMBIGUOUS_NAME", f"{field}.name", blocks=False)
        # qty/unit retained in normalized format to match existing recipes.json.
        ingredients.append({"name": ingredient_name, "qty": grams, "unit": "g" if grams is not None else None,
                            "grams": grams, "ambiguous": ambiguous})

    steps: list[str] = []
    source_steps = raw.get("steps", [])
    if not isinstance(source_steps, list) or len(source_steps) > MAX_ITEMS:
        flag("INVALID_STEPS", "steps")
        source_steps = []
    for i, step in enumerate(source_steps):
        field = f"steps[{i}]"
        clean_step = guarded_text(step, field)
        if not clean_step:
            flag("INVALID_STEP", field)
            continue
        # Extract a recognized cross-contact sentence from the preparation steps too.
        if CONTACT.fullmatch(clean_step):
            note_evidence(clean_step, field)
        else:
            steps.append(clean_step)
            # If a possible contact is described in an unsupported form, do not clear it.
            if re.search(r"\b(?:same|shared|cross[- ]contact|may contain)\b", clean_step, re.I):
                flag("UNREVIEWED_CONTACT_STEP", field)

    notes = raw.get("notes", "")
    if not isinstance(notes, str) or len(notes) > MAX_INPUT_CHARS:
        flag("INVALID_NOTES", "notes")
    elif notes.strip():
        note_evidence(notes, "notes")

    record = {"id": identifier, "name": name, "ingredients": ingredients,
              "steps": steps, "cross_contact": contacts}
    codes = {item["code"] for item in flags}
    if "UNTRUSTED_INSTRUCTION" in codes:
        status = "BLOCKED_UNTRUSTED"
    elif any(f["blocks_research"] for f in flags):
        status = "NEEDS_REVIEW" if codes <= {"UNREVIEWED_NOTE", "UNREVIEWED_CONTACT_STEP", "AMBIGUOUS_NAME"} else "NEEDS_CLARIFICATION"
    elif "AMBIGUOUS_NAME" in codes:
        status = "READY_WITH_AMBIGUITY"
    else:
        status = "READY"
    return {"status": status, "can_research": status in {"READY", "READY_WITH_AMBIGUITY"},
            "record": record, "flags": flags, "quarantine": quarantine}


class RecipeNormalizer:
    """Small callable wrapper for Member 4's orchestrator."""
    def run(self, raw: dict | str) -> dict:
        return normalize_recipe(raw)

    __call__ = run
