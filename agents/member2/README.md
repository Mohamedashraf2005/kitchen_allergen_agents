# Member 2 — IngredientResearcher + Untrusted-Text Guardrail

## Run

From the project root, use `python -m agents.member2.demo_researcher` for the isolated component demo. The stub is only for legacy tests. Run `python app.py` for the integrated project. Data and tools are shared at the repository root.

## Files
- agent_ingredient_researcher.py — Stage 2 (IngredientResearcher)
- untrusted_text_guardrail.py    — untrusted-text guardrail
- normalizer_stub.py             — stand-in for Member 5's normalizer
- test_ingredient_researcher.py  — the 6 test questions
- test_injection_resistance.py   — injection resistance tests
- demo_researcher.py             — good case + failure handled demo
- RESULTS.md                     — test results table