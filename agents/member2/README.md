# Member 2 — IngredientResearcher + Untrusted-Text Guardrail

## Run
Put Member 1's files in this same folder:
  lookup.py, terms.json, corpus_index.json, recipes.json, ambiguous_fixtures.json

Then:
    pip install -r requirements.txt
    python -m pytest -v
    python demo_researcher.py

## Files
- agent_ingredient_researcher.py — Agent 1 (IngredientResearcher)
- untrusted_text_guardrail.py    — untrusted-text guardrail
- normalizer_stub.py             — stand-in for Member 5's normalizer
- test_ingredient_researcher.py  — the 6 test questions
- test_injection_resistance.py   — injection resistance tests
- demo_researcher.py             — good case + failure handled demo
- RESULTS.md                     — test results table
## Integrated version
Launch from the root with `python -m scripts.team_evaluate`. The real researcher now uses
the shared corpus at data/corpus, receives the verified normalizer record, and performs up
to one real retry per ambiguous/unresolved ingredient. The standalone stub is kept only
for original component tests; it is not used in the integrated pipeline.
