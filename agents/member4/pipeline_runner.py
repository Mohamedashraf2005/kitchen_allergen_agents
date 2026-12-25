"""The only production route from a raw recipe to a draft label."""
from dataclasses import dataclass

from agents.member_5.agents.recipe_normalizer import RecipeNormalizer
from agents.member2.agent_ingredient_researcher import IngredientResearcher
from agents.member3.cross_contact_reviewer import CrossContactReviewer
from .budget_guardrail import BudgetGuardrail
from .label_writer import LabelWriter


@dataclass(frozen=True)
class PipelineConfig:
    max_steps_per_agent: int = 8
    max_ambiguous_lookup_retries: int = 1


def unresolved(*records):
    return any(r.get("unresolved_allergen_flags") or r.get("has_unresolved_allergen_flags")
               or r.get("blocked") or r.get("injection_flags") for r in records)


class KitchenAllergenPipeline:
    def __init__(self, normalizer=None, researcher=None, reviewer=None, writer=None, config=None):
        self.normalizer = normalizer or RecipeNormalizer()
        self.researcher = researcher or IngredientResearcher()
        self.reviewer = reviewer or CrossContactReviewer()
        self.writer = writer or LabelWriter()
        self.config = config or PipelineConfig()
        self.budget = BudgetGuardrail(self.config.max_steps_per_agent,
                                      self.config.max_ambiguous_lookup_retries)

    def run(self, raw_recipe):
        stages = []
        result = dict(status="HALTED", stages=stages, writer_called=False, label=None,
                      unresolved=True, research_result=None, review_result=None,
                      budget=self.budget.researcher_kwargs())

        def halt(reason):
            result["halt_reason"] = reason
            return result

        stages.append("RecipeNormalizer")
        envelope = self.normalizer.run(raw_recipe)
        record = envelope["record"]
        result.update(normalized_record=record, normalizer_status=envelope["status"],
                      flags=envelope["flags"], quarantined_fields=len(envelope["quarantine"]),
                      llm=envelope.get("llm"))
        if (envelope.get("can_research") is not True
                or envelope["status"] not in {"READY", "READY_WITH_AMBIGUITY"}
                or any(f.get("blocks_research", True) for f in envelope["flags"])
                or not record.get("ingredients") or "notes" in record
                or any(not ing.get("grams") for ing in record["ingredients"])
                or unresolved(envelope, record)):
            return halt("Resolve the input flags before ingredient research.")

        stages.append("IngredientResearcher")
        research = self.researcher.run(record, **self.budget.researcher_kwargs())
        result["research_result"] = research
        rows = research["ingredient_risks"]
        if (unresolved(research) or research.get("ambiguous_lookups")
                or len(rows) != len(record["ingredients"])
                or any(row["status"] not in {"FOUND", "NONE"} for row in rows)
                or any(ing["ambiguous"] for ing in record["ingredients"])
                or envelope["status"] == "READY_WITH_AMBIGUITY"):
            if any(row["status"] == "BUDGET_EXHAUSTED" for row in rows):
                return halt("The lookup limit was reached before all ingredients could be checked.")
            return halt("Check the flagged ingredient names against the supplier specification.")

        stages.append("CrossContactReviewer")
        review = self.reviewer.run(record, research, **self.budget.agent_kwargs())
        result["review_result"] = review
        expected = sorted({a for row in rows for a in row["allergens"]})
        declarations = sorted({d for row in rows for d in row["declare"]})
        if (review.get("status") != "SAFE" or review.get("verdict") != "SAFE"
                or review.get("problems") != [] or review.get("warnings") != []
                or review.get("contains") != expected or review.get("advisory") != []
                or review.get("cross_contact") != [] or record.get("cross_contact")
                or research.get("confirmed_allergens") != declarations
                or bool(expected) != bool(declarations) or unresolved(record, research, review)):
            return halt("The review gate is closed. Resolve the findings before drafting a label.")

        stages.append("LabelWriter")
        label = self.writer.run(record, research, review, **self.budget.agent_kwargs())
        if label.get("status") != "LABEL_GENERATED" or not label.get("allergen_statement"):
            raise ValueError("Invalid writer result")
        result.update(status="COMPLETED", writer_called=True, label=label, unresolved=False)
        return result
