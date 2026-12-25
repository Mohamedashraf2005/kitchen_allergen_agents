"""Member 4's fixed pipeline, wired to the real agents and fail-closed gates."""
from dataclasses import dataclass
from agents.member4.budget_guardrail import BudgetGuardrail
from agents.member4.label_writer import LabelWriter

@dataclass
class PipelineConfig:
    # Member 5's actual model/tool limits are preserved separately.
    max_steps_per_agent: int = 4
    max_ambiguous_lookup_retries: int = 1

class KitchenAllergenPipeline:
    def __init__(self, normalizer, researcher, reviewer, writer=None, config=None):
        self.normalizer, self.researcher, self.reviewer = normalizer, researcher, reviewer
        self.writer = writer or LabelWriter()
        self.config = config or PipelineConfig()
        self.budget = BudgetGuardrail(self.config.max_steps_per_agent, self.config.max_ambiguous_lookup_retries)

    def run(self, raw_recipe, trace=None):
        stages = []
        out = {"status":"HALTED", "stages":stages, "normalizer_status":"NOT_RUN",
               "allergens":[], "contact_allergens":[], "unresolved":False,
               "reviewer_status":None, "writer_called":False, "label":None,
               "label_details":None, "retry_counts":[], "flags":[],
               "llm":{}, "normalized_record":None, "research_result":None, "review_result":None}

        def emit(stage, status, **data):
            if trace is not None:
                trace.emit(stage, status, **data)

        def halt(reason):
            out["halt_reason"] = reason
            emit("Pipeline", "HALTED", reason=reason)
            return out

        def start(stage):
            stages.append(stage)
            emit(stage, "START")

        try:
            start("RecipeNormalizer")
            normalized = self.normalizer.run(raw_recipe, trace=trace)
            out.update(normalizer_status=normalized["status"], flags=normalized["flags"],
                       llm=normalized.get("llm", {}))
            emit("RecipeNormalizer", normalized["status"], can_research=normalized["can_research"])
            if not normalized["can_research"]:
                out["unresolved"] = True
                return halt(normalized["status"])
            if out["llm"].get("status") != "VERIFIED":
                out["unresolved"] = True
                return halt("NORMALIZER_NOT_VERIFIED")
            # Never send the raw recipe, quarantined notes, or status envelope downstream.
            record = normalized["record"]
            out["normalized_record"] = record

            start("IngredientResearcher")
            research = self.researcher.run(record, **self.budget.researcher_kwargs())
            out.update(research_result=research, allergens=research["confirmed_allergens"],
                       retry_counts=research["retry_counts"])
            for i, finding in enumerate(research["ingredient_risks"]):
                emit("LookupTool", finding["status"], ingredient_index=i,
                     attempts=1+finding["retry_count"], retry_count=finding["retry_count"],
                     allergens=finding["allergens"])
            if research["blocked"] or research["unresolved_allergen_flags"] or any(
                type(n) is not int or not 0 <= n <= self.budget.max_ambiguous_retries for n in out["retry_counts"]
            ):
                out["unresolved"] = True
                return halt("UNRESOLVED_LOOKUP")
            emit("IngredientResearcher", "COMPLETED")

            start("CrossContactReviewer")
            review = self.reviewer.run(record, research, **self.budget.agent_kwargs())
            out.update(review_result=review, reviewer_status=review["status"],
                       contact_allergens=review["advisory"])
            emit("CrossContactReviewer", review["status"], contact_allergens=review["advisory"])
            if review["status"] != "SAFE" or review["unresolved_allergen_flags"]:
                out["unresolved"] = True
                return halt("CONTACT_REVIEW_REQUIRED" if review["advisory"] else "REVIEW_BLOCKED")
            # The writer has its own independent gate as well.
            start("LabelWriter")
            out["writer_called"] = True
            label = self.writer.run(record, research, review, **self.budget.agent_kwargs())
            if label.get("status") != "LABEL_GENERATED" or not label.get("allergen_statement"):
                out["unresolved"] = True
                return halt("INVALID_WRITER_OUTPUT")
            out.update(status="COMPLETED", label=label["allergen_statement"]+"\n"+label["preparation_warning"],
                       label_details=label)
            emit("LabelWriter", "LABEL_GENERATED")
            emit("Pipeline", "COMPLETED")
            return out
        except Exception as exc:
            # Fail closed on any unexpected error without leaking keys/raw input.
            out["unresolved"] = True
            emit("Pipeline", "ERROR", error_type=type(exc).__name__)
            return halt("PIPELINE_ERROR_" + type(exc).__name__)
