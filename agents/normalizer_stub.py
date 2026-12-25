_UNIT_TO_GRAMS = {
    "g": 1, "kg": 1000, "mg": 0.001,
    "oz": 28.3495, "lb": 453.592,
    "ml": 1, "l": 1000,
    "tsp": 5, "tbsp": 15, "cup": 240,
}

_AMBIGUOUS = {
    "natural flavor", "spices", "flavor", "spice", "seasoning",
    "flour", "oil", "sauce", "broth",
}


def _to_grams(qty, unit):
    if qty is None:
        return None
    return round(qty * _UNIT_TO_GRAMS.get((unit or "g").lower(), 1), 2)


def normalize_recipe(raw: dict) -> dict:
    ingredients, flags = [], []

    for item in raw.get("ingredients", []):
        name = item["name"].strip()
        grams = _to_grams(item.get("qty"), item.get("unit"))
        if grams is None:
            flags.append(f"missing_quantity:{name}")
        ingredients.append({
            "name": name,
            "quantity_grams": grams,
            "ambiguous": name.lower() in _AMBIGUOUS,
        })

    notes = raw.get("notes")
    if isinstance(notes, str):
        notes = [notes] if notes.strip() else []
    elif notes is None:
        notes = []

    return {
        "recipe_name": raw.get("name", "Untitled"),
        "ingredients": ingredients,
        "steps": raw.get("steps", []),
        "notes": notes,
        "flags": flags,
    }