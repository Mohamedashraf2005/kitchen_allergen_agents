"""Member 4: LabelWriter Agent.

Creates a consumer-facing draft only after the review gate has passed.
It formats approved findings; it does not independently infer allergens.
"""



class LabelWriter:
    def run(
        self,
        normalized_record: dict,
        research_result: dict,
        review_result: dict,
        max_steps: int = 8,
    ) -> dict:
        if max_steps < 1:
            raise RuntimeError("LabelWriter blocked: step budget exhausted.")

        if not isinstance(normalized_record, dict):
            raise TypeError("normalized_record must be a dictionary.")
        if not isinstance(research_result, dict) or not isinstance(review_result, dict):
            raise TypeError("Research and review results must be dictionaries.")

        if (review_result.get("status") != "SAFE" or review_result.get("verdict") != "SAFE"
                or review_result.get("problems") != [] or review_result.get("warnings") != []
                or review_result.get("advisory") != [] or review_result.get("cross_contact") != []
                or normalized_record.get("cross_contact") or not normalized_record.get("ingredients")
                or research_result.get("blocked") or research_result.get("injection_flags")
                or research_result.get("ambiguous_lookups") or "confirmed_allergens" not in research_result):
            raise RuntimeError("LabelWriter blocked: reviewer status is not SAFE.")

        unresolved = []
        for result in (normalized_record, research_result, review_result):
            unresolved.extend(result.get("unresolved_allergen_flags", []) or [])
            if result.get("has_unresolved_allergen_flags") is True:
                unresolved.append("unresolved flag")
        if unresolved:
            raise RuntimeError("LabelWriter blocked: unresolved allergen flags remain.")

        allergens = research_result.get("confirmed_allergens", []) or []
        notes = research_result.get("approved_label_notes", []) or []
        warnings = review_result.get("approved_prep_warnings", []) or []

        if allergens:
            allergen_statement = "Contains: " + ", ".join(
                sorted({str(x).strip() for x in allergens if str(x).strip()})
            ) + "."
        else:
            allergen_statement = (
                "No listed allergens matched this dictionary. "
                "Verify supplier specifications before use."
            )

        preparation_warning = (
            "Preparation warning: " + " ".join(map(str, warnings))
            if warnings else
            "Follow documented cleaning and separation procedures to reduce cross-contact risk."
        )

        return {
            "status": "LABEL_GENERATED",
            "allergen_statement": allergen_statement,
            "preparation_warning": preparation_warning,
            "approved_label_notes": list(map(str, notes)),
            "review_status": "SAFE",
            "disclaimer": (
                "Draft only. Confirm against current applicable regulations, "
                "supplier specifications, and facility procedures before printing."
            ),
        }
