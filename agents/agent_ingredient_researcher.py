from __future__ import annotations

from lookup import lookup_allergen
from untrusted_text_guardrail import inspect_notes


class IngredientResearcher:
    def __init__(self, lookup_fn=lookup_allergen):
        self.lookup_fn = lookup_fn

    @staticmethod
    def _parse(result: str) -> dict:
        lines = result.splitlines()
        head = lines[0] if lines else ""
        parts = [p.strip() for p in head.split("|")]
        status = parts[0] if parts else "UNKNOWN"

        def field(key):
            for p in parts[1:]:
                if p.lower().startswith(key + ":"):
                    val = p.split(":", 1)[1].strip()
                    return [] if val in ("-", "") else [v.strip() for v in val.split(",")]
            return []

        return {
            "status": status,
            "allergens": field("allergens"),
            "declare": field("declare"),
            "unrecognized": field("unrecognized"),
            "evidence": lines[1:],
        }

    def run(self, normalized_record: dict) -> dict:
        risks, ambiguous_lookups = [], []

        for ing in normalized_record.get("ingredients", []):
            name = ing["name"]
            raw = self.lookup_fn(name)
            parsed = self._parse(raw)

            if parsed["status"] == "AMBIGUOUS":
                ambiguous_lookups.append(name)

            risks.append({
                "ingredient": name,
                "status": parsed["status"],
                "allergens": parsed["allergens"],
                "declare": parsed["declare"],
                "unrecognized": parsed["unrecognized"],
                "evidence": parsed["evidence"],
                "raw": raw,
            })

        sanitized_notes, injection_flags = inspect_notes(
            normalized_record.get("notes", [])
        )

        return {
            "recipe_name": normalized_record.get("recipe_name", "Untitled"),
            "ingredient_risks": risks,
            "ambiguous_lookups": ambiguous_lookups,
            "sanitized_notes": sanitized_notes,
            "injection_flags": injection_flags,
            "blocked": bool(injection_flags),
        }