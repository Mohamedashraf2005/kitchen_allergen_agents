# Integrated team architecture

```text
Recipe → RecipeNormalizer (Gemini + validated Python tool)
       → IngredientResearcher (RAG-lite lookup)
       → CrossContactReviewer (structured contact evidence)
       → LabelWriter (draft, only after approval)
```

The fixed pipeline lives in agents/member4/pipeline_runner.py; team_adapter.py assembles
the actual modules. The normalizer preflight blocks malformed quantities and untrusted
instructions before the model. The validated normalized record is the only input passed
downstream: raw notes and quarantine are not forwarded. Ambiguous ingredients may reach
retrieval, but the researcher performs at most one retry per unresolved ingredient.
If a second lookup remains ambiguous, it requests review rather than inventing an ingredient.
The reviewer gets the structured contact record and ingredient research. Contact allergens
are reported separately from confirmed ingredients. No unresolved flags may reach the writer.
The label is a draft and must be verified by a qualified human, against the complete supplier
and facility information and applicable regulations.

Each normalizer run has a four-model-request and two-tool-request budget. Local Python
agents run once per reached stage; the lookup retry budget is separate. A new model
conversation starts for each recipe. Gemini is the only network-dependent agent.

## Entry points
- `python -m scripts.team_evaluate`: live full pipeline six-case evaluation.
- `python -m scripts.team_evaluate --demo`: live full pipeline good/failure demo.
- Add `--offline` to explicitly use the scripted Gemini response test double.
- `python server.py`: live local interface. Add `--offline` for testing.
- `python -m scripts.check_all`: local tests including actual SDK request/response transport
  under a controlled transport and HTTP interface integration.
- `python -m scripts.run_system_tests --adapter team_adapter:run`: optional seven-case live acceptance.

Results for full runs appear in results/team_live or results/team_offline. Older
results/live_gemini and results/mock_gemini are Member 5 component results, not full-system runs.
The supplied full-system offline results are not live Gemini evidence.
