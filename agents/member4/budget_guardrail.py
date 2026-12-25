"""Member 4: execution and retry budget guardrails."""

MAX_STEPS_PER_AGENT = 8
MAX_AMBIGUOUS_LOOKUP_RETRIES = 1


class BudgetGuardrail:
    def __init__(self, max_steps_per_agent=MAX_STEPS_PER_AGENT,
                 max_ambiguous_retries=MAX_AMBIGUOUS_LOOKUP_RETRIES):
        if max_steps_per_agent < 1:
            raise ValueError("max_steps_per_agent must be at least 1.")
        if not 0 <= max_ambiguous_retries <= 1:
            raise ValueError("Project policy permits at most one ambiguous-lookup retry.")
        self.max_steps_per_agent = max_steps_per_agent
        self.max_ambiguous_retries = max_ambiguous_retries

    def agent_kwargs(self):
        """Standard limits passed to each agent."""
        return {"max_steps": self.max_steps_per_agent}

    def researcher_kwargs(self):
        """Limits passed specifically to IngredientResearcher."""
        return {
            "max_steps": self.max_steps_per_agent,
            "retry_budget": self.max_ambiguous_retries,
        }
