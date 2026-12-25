import json
from pathlib import Path
if __package__:
    from .lookup import lookup_allergen, CHUNKS, INDEX
else:
    from lookup import lookup_allergen, CHUNKS, INDEX

CASES = {
    "butter": ("FOUND", "milk", "milk"),
    "soy sauce": ("FOUND", "soy, wheat", "soy, wheat"),
    "peanut butter": ("FOUND", "peanuts", "peanuts"),
    "walnuts": ("FOUND", "tree nuts", "walnut"),
    "salmon": ("FOUND", "fish", "salmon"),
    "fish sauce": ("AMBIGUOUS", "fish", "-"),
    "coconut milk": ("NONE", "-", "-"),
    "oysters": ("NONE", "-", "-"),
    "natural butter flavor": ("AMBIGUOUS", "milk", "milk"),
    "shared fryer with shrimp": ("CROSS_CONTACT", "crustacean shellfish", "shrimp"),
    "xanthan gum": ("NOT_FOUND", "-", "-"),
}

for name, (status, allergens, declare) in CASES.items():
    result = lookup_allergen(name)
    assert result.startswith(f"{status} | allergens: {allergens} | declare: {declare} |"), (name, result)

for f in json.loads(Path(__file__).with_name("ambiguous_fixtures.json").read_text()):
    assert lookup_allergen(f["input"]).startswith("AMBIGUOUS"), f
    assert lookup_allergen(f["retry"]).startswith(f["expected_after_retry"]), f

assert all(g["section"] in CHUNKS for groups in INDEX.values() for g in groups)
print("All tests passed")
