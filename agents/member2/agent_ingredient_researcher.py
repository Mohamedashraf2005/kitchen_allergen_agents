from __future__ import annotations

from tools.lookup import lookup_allergen
from .untrusted_text_guardrail import inspect_notes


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

    def run(self, normalized_record: dict, *, max_steps=8, retry_budget=1) -> dict:
        if max_steps < 1 or retry_budget not in (0, 1):
            raise ValueError("Invalid research budget")
        risks, unresolved = [], []
        used = 0
        for ing in normalized_record["ingredients"]:
            name = ing["name"]
            row = dict(ingredient=name, status="BUDGET_EXHAUSTED", allergens=[],
                       declare=[], unrecognized=[], evidence=[], attempts=0, retries=0)
            while used < max_steps:
                used += 1
                row["attempts"] += 1
                row["retries"] = row["attempts"] - 1
                row.update(self._parse(self.lookup_fn(name)))
                if row["status"] != "AMBIGUOUS" or row["retries"] >= retry_budget:
                    break
                # Never invent a more specific ingredient to force a match.
            risks.append(row)
            if (row["status"] not in {"FOUND", "NONE"} or ing.get("ambiguous")
                    or row["unrecognized"] or not row["evidence"]
                    or (row["status"] == "FOUND" and (not row["allergens"] or not row["declare"]))
                    or (row["status"] == "NONE" and (row["allergens"] or row["declare"]))):
                unresolved.append(name)

        notes = normalized_record.get("notes", [])
        sanitized, flags = inspect_notes([notes] if isinstance(notes, str) else notes)
        return {
            "recipe_name": normalized_record.get("name", normalized_record.get("recipe_name", "Untitled")),
            "ingredient_risks": risks,
            "ambiguous_lookups": [r["ingredient"] for r in risks if r["status"] == "AMBIGUOUS"],
            "sanitized_notes": sanitized, "injection_flags": flags, "blocked": bool(flags),
            "unresolved_allergen_flags": unresolved,
            "lookup_calls": used, "retry_counts": [r["retries"] for r in risks],
            "confirmed_allergens": sorted({d for r in risks if r["status"] == "FOUND" for d in r["declare"]}),
        }
