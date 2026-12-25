"""Member 4: fixed pipeline runner.

Order: Normalizer -> Researcher -> Reviewer -> LabelWriter.
Only the normalized record is passed downstream. The raw recipe is passed
only to RecipeNormalizer.
"""
from dataclasses import dataclass

from budget_guardrail import BudgetGuardrail
from label_writer import LabelWriter


@dataclass
class PipelineConfig:
    max_steps_per_agent: int = 8
    max_ambiguous_lookup_retries: int = 1


class KitchenAllergenPipeline:
    def __init__(self, normalizer, researcher, reviewer, writer=None, config=None):
        self.normalizer = normalizer
        self.researcher = researcher
        self.reviewer = reviewer
        self.writer = writer or LabelWriter()
        self.config = config or PipelineConfig()
        self.budget = BudgetGuardrail(
            self.config.max_steps_per_agent,
            self.config.max_ambiguous_lookup_retries,
        )

    @staticmethod
    def _dict(result, agent_name):
        if not isinstance(result, dict):
            raise TypeError(f"{agent_name}.run() must return a dictionary.")
        return result

    @staticmethod
    def _unresolved(*results):
        for result in results:
            if result.get("unresolved_allergen_flags"):
                return True
            if result.get("has_unresolved_allergen_flags") is True:
                return True
        return False

    def run(self, raw_recipe):
        log = []

        # 1. Normalize: raw user input is exposed only to this agent.
        normalized = self._dict(
            self.normalizer.run(raw_recipe, **self.budget.agent_kwargs()),
            "RecipeNormalizer",
        )
        log.append("RecipeNormalizer: completed")

        missing = normalized.get("missing_quantity_flags", []) or []
        if missing:
            return {
                "status": "HALTED",
                "halt_reason": "Missing ingredient quantities require human clarification.",
                "missing_quantity_flags": missing,
                "execution_log": log,
                "label": None,
            }

        # 2. Research: only normalized record is passed.
        research = self._dict(
            self.researcher.run(normalized, **self.budget.researcher_kwargs()),
            "IngredientResearcher",
        )
        log.append("IngredientResearcher: completed")

        if self._unresolved(normalized, research):
            return {
                "status": "HALTED",
                "halt_reason": "Unresolved allergen flags remain after ingredient research.",
                "execution_log": log,
                "label": None,
            }

        # 3. Review: only normalized record and research findings are passed.
        review = self._dict(
            self.reviewer.run(
                normalized, research, **self.budget.agent_kwargs()
            ),
            "CrossContactReviewer",
        )
        log.append("CrossContactReviewer: completed")

        # Validation gate: LabelWriter must not run unless status is SAFE.
        if str(review.get("status", "")).upper() != "SAFE":
            return {
                "status": "HALTED",
                "halt_reason": "Validation gate blocked LabelWriter: reviewer did not return SAFE.",
                "review_result": review,
                "execution_log": log,
                "label": None,
            }

        if self._unresolved(normalized, research, review):
            return {
                "status": "HALTED",
                "halt_reason": "Validation gate blocked LabelWriter: unresolved allergen flags remain.",
                "execution_log": log,
                "label": None,
            }

        # 4. Writer: invoked only after validation succeeds.
        label = self._dict(
            self.writer.run(normalized, research, review,
                            max_steps=self.config.max_steps_per_agent),
            "LabelWriter",
        )
        log.append("LabelWriter: completed")

        return {
            "status": "COMPLETED",
            "normalized_record": normalized,
            "research_result": research,
            "review_result": review,
            "label": label,
            "execution_log": log,
        }
