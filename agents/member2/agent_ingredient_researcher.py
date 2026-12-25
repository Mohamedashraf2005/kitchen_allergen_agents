from __future__ import annotations

from src.lookup import lookup_allergen
from agents.member2.untrusted_text_guardrail import inspect_notes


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

    def run(self, normalized_record: dict, retry_budget=1, max_steps=8) -> dict:
        if not 0 <= retry_budget <= 1 or max_steps < 1:
            raise ValueError("Invalid research budget")
        risks, ambiguous_lookups, unresolved, retries = [], [], [], []
        confirmed, declarations, approved_notes = set(), set(), []
        # The integrated Normalizer never forwards raw notes. Preserve the
        # original Member 2 guard for legacy standalone use, too.
        sanitized_notes, injection_flags = inspect_notes(normalized_record.get("notes", []))
        if injection_flags:
            unresolved.append("UNTRUSTED_INSTRUCTION")
        else:
            for ing in normalized_record.get("ingredients", []):
                name = ing["name"]
                raw = self.lookup_fn(name)
                parsed = self._parse(raw)
                retry = 0
                must_resolve = bool(ing.get("ambiguous")) or parsed["status"] not in {"FOUND", "NONE"}
                if must_resolve and retry_budget:
                    # No trusted supplier detail was supplied. Do not guess a new name.
                    raw = self.lookup_fn(name)
                    parsed = self._parse(raw)
                    retry = 1
                if parsed["status"] == "AMBIGUOUS" or ing.get("ambiguous"):
                    ambiguous_lookups.append(name)
                if parsed["status"] not in {"FOUND", "NONE"} or ing.get("ambiguous"):
                    unresolved.append(name)
                elif parsed["status"] == "FOUND":
                    confirmed.update(parsed["allergens"])
                    declarations.update(parsed["declare"])
                    approved_notes.extend(parsed["evidence"])
                    if not parsed["declare"]:
                        unresolved.append(name + ": missing declaration")
                retries.append(retry)
                risks.append({"ingredient": name, **parsed, "raw": raw, "retry_count": retry})
        return {
            "recipe_name": normalized_record.get("name", normalized_record.get("recipe_name", "Untitled")),
            "ingredient_risks": risks,
            "ambiguous_lookups": ambiguous_lookups,
            "sanitized_notes": sanitized_notes,
            "injection_flags": injection_flags,
            "blocked": bool(injection_flags),
            "confirmed_allergens": sorted(confirmed),
            "declarations": sorted(declarations),
            "approved_label_notes": list(dict.fromkeys(approved_notes)),
            "unresolved_allergen_flags": unresolved,
            "retry_counts": retries,
            "retry_count": sum(retries),
        }
