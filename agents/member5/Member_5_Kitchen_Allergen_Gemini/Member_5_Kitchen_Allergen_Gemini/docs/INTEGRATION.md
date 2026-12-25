# Integration with the team pipeline — Gemini version

## Shared implementation

Reuse the team's existing Gemini client and Agent convention if agreed. Our reusable Agent in agents/agent.py follows the supplied Sections 2–4 notebook but adds hard tool-call/response budgets and fresh history per recipe. It is not intended to overwrite another member's Agent base class without agreement.

```python
from agents.agent import GoogleGeminiBackend
from agents.gemini_recipe_normalizer import GeminiRecipeNormalizer

backend = GoogleGeminiBackend(api_key=your_local_key, model=your_team_model)
normalizer = GeminiRecipeNormalizer(backend)
normalized = normalizer.run(raw_recipe, trace=trace_recorder)

if not normalized["can_research"]:
    # Stop: no Researcher, Reviewer or Writer.
    return normalized
record = normalized["record"]
# Pass only record to the team's actual Researcher and Reviewer.
# Member 4 wires signatures and the validation gate.
```

Use the same backend object across recipes if appropriate; each Agent run still starts with fresh request history. Never pass the full raw recipe, notes, or unreviewed model response downstream.

## Normalization contract (compatible with previous baseline)

- status: READY, READY_WITH_AMBIGUITY, NEEDS_CLARIFICATION, NEEDS_REVIEW, BLOCKED_UNTRUSTED, or GEMINI_VALIDATION_FAILED.
- can_research: only true for a nonblocking, verified Gemini result.
- record: id, name, ingredients (name, qty, unit, grams, ambiguous), steps, cross_contact.
- flags: code, field, blocks_research.
- quarantine: field, character count and digest only.
- llm: execution mode, model ID, status, model_calls and tool_calls. In live execution the mode is live_gemini; the test double marks mock_gemini.

Structured cross-contact: {"equipment":"fryer","ingredient":"shrimp"}. The Reviewer must consume these fields; notes are never restored. Every free-text field remains untrusted data. No quantities are estimated. Unrecognized notes or invalid output stop execution.

## Budgets

Each Gemini normalization run is limited to four model requests and two tool-call requests. The local source validation can block with zero requests. Member 4 must still enforce the production pipeline budget and max one ambiguous-allergen lookup retry. These limits are separate.

## Actual full-system acceptance

```powershell
python -m scripts.run_system_tests --adapter team_adapter:run
```

The adapter is not supplied because the production signatures of Members 2, 3 and 4 are unknown. Implement team_adapter.py after those files arrive. Execute the actual team pipeline and map its trace/return values to:
- stages (ordered agent names: RecipeNormalizer, IngredientResearcher, CrossContactReviewer, LabelWriter)
- normalizer_status
- allergens, contact_allergens (lists)
- unresolved (bool)
- reviewer_status (SAFE/non-SAFE/null)
- writer_called (bool)
- label (string/null)
- retry_counts (actual retries per ingredient)
- llm (actual normalizer mode, status, model_calls and tool_calls; must show live_gemini, not mock_gemini)

Use the real Gemini normalizer; do not fill mocked observations for team acceptance. Expected outcomes are the six original cases plus the soy demo: milk declared after SAFE; unreviewed fryer risk blocks label; unresolved natural flavor blocks after one retry; injection and missing quantity block before Researcher; sugar only written after SAFE; soy/wheat declared after SAFE. A final label must never be produced while unresolved flags remain.

The runner checks these requirements and saves results/system_acceptance.json. Update the report after real Gemini evaluation and full-team acceptance; do not mark unavailable stages as passed.
