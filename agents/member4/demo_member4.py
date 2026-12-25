"""Small integration demo for Member 4.

Replace the three Demo agents with the real modules from Members 2 and 3
(and the real RecipeNormalizer from Member 5) when the team merges files.
"""
from pipeline_runner import KitchenAllergenPipeline


class DemoNormalizer:
    def run(self, raw_recipe, max_steps=8):
        # Real normalizer must quarantine raw notes/instructions.
        # Do not copy recipe comments into the downstream normalized record.
        return {
            "recipe_name": "Soy sauce sample",
            "ingredients": [{"name": "soy sauce", "quantity_g": 20}],
            "steps": ["Mix in a cleaned preparation area."],
            "missing_quantity_flags": [],
            "unresolved_allergen_flags": [],
        }


class DemoResearcher:
    def run(self, normalized_record, retry_budget=1, max_steps=8):
        return {
            "confirmed_allergens": ["Soy", "Wheat"],
            "approved_label_notes": ["Supplier ingredient information identifies soy and wheat."],
            "unresolved_allergen_flags": [],
            "retry_count": 0,
        }


class DemoReviewer:
    def run(self, normalized_record, research_result, max_steps=8):
        return {
            "status": "SAFE",
            "approved_prep_warnings": [
                "Use clean utensils and prevent contact with other allergen-containing foods."
            ],
            "unresolved_allergen_flags": [],
        }


if __name__ == "__main__":
    app = KitchenAllergenPipeline(
        normalizer=DemoNormalizer(),
        researcher=DemoResearcher(),
        reviewer=DemoReviewer(),
    )
    result = app.run({
        "recipe_name": "Soy sauce sample",
        "ingredients": [{"name": "soy sauce", "quantity": "20 g"}],
        "notes": "Raw notes are handled by the normalizer only.",
    })
    print("Pipeline status:", result["status"])
    print("Label:", result.get("label"))
