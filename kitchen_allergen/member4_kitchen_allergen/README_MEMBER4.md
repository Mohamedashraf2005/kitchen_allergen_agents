# Member 4 — LabelWriter, Pipeline Runner, Budget Guardrail

## Files in this package

- `label_writer.py`: LabelWriter agent. Produces the consumer-facing allergen statement and preparation warning.
- `pipeline_runner.py`: Fixed pipeline orchestration: Normalizer → Researcher → Reviewer → Writer.
- `budget_guardrail.py`: Maximum steps per agent and maximum one ambiguous-lookup retry.
- `demo_member4.py`: Standalone integration demo using mock agents.

## Run the demo

Use Python 3.9+:

```bash
python demo_member4.py
```

Expected result: `Pipeline status: COMPLETED`, with a draft label mentioning Soy and Wheat.

## Integration contract for teammates

The runner expects these interfaces:

```python
RecipeNormalizer.run(raw_recipe, max_steps=8) -> dict

IngredientResearcher.run(
    normalized_record, retry_budget=1, max_steps=8
) -> dict

CrossContactReviewer.run(
    normalized_record, research_result, max_steps=8
) -> dict

LabelWriter.run(
    normalized_record, research_result, review_result, max_steps=8
) -> dict
```

Recommended result fields:

- Normalizer: `missing_quantity_flags`, `unresolved_allergen_flags`, structured ingredients and steps.
- Researcher: `confirmed_allergens`, `approved_label_notes`, `unresolved_allergen_flags`, optional `retry_count`.
- Reviewer: `status` (`SAFE` or `PROBLEMS`), `approved_prep_warnings`, `unresolved_allergen_flags`.

## Safety behavior

1. Raw recipe input is passed only to RecipeNormalizer.
2. Missing quantities stop the pipeline and require clarification; quantities are never guessed.
3. Unresolved allergen flags stop the pipeline.
4. LabelWriter is not called unless CrossContactReviewer returns exactly `SAFE`.
5. LabelWriter independently checks the SAFE gate and unresolved flags.
6. Researcher receives a retry budget of one. The Researcher implementation must enforce this budget internally.

## Important limitations

This package is Member 4's integration component, not a complete food-label compliance certification system. The demo agents are mocks and must be replaced by teammates' implementations. The final label is a draft and must be checked against current official requirements, supplier specifications, and the facility's approved procedures before use.
