# Kitchen Allergen and Label Compliance — Member 5 (Gemini)

Menna Khatab | RecipeNormalizer, testing, tracing, scripts and evaluation

This version follows the supplied Building AI Agents Sections 2–4: a named Agent with a system prompt, a Python tool, a bounded manual function-calling loop, and a fresh conversation history per recipe. The original deterministic normalizer remains the independent validation layer. This project is a classroom prototype, not a validated food-safety product.

## Quick start — Windows VS Code

Open the extracted **Member_5_Kitchen_Allergen_Gemini** folder in VS Code. Open Terminal > New Terminal in that folder. Python 3.10+ is required.

### 1. Install the Gemini SDK

```powershell
python -m pip install -r requirements.txt
```

The SDK version was verified locally using a simulated HTTP endpoint. You do not need an API key for offline tests.

### 2. Run offline tests

```powershell
python -m unittest discover -s tests -v
python -m scripts.gemini_mock_check
```

With the SDK installed: 49 tests (33 existing + 15 Gemini guards + 1 SDK transport test). Without it: 48 run, 1 SDK transport test skipped. The mock check uses a scripted test double and Member 1's real local lookup; its six checkpoints and two demo checkpoints are not live Gemini results.

### 3. Run the LIVE Gemini demo

```powershell
python -m scripts.gemini_evaluate --demo
```

If there is no environment variable, the program privately prompts for `GEMINI_API_KEY`. Get your key from Google AI Studio and paste it in your own terminal; no characters are displayed. Never share a key in chat, commit it, or include it in screenshots.

The default model is the example ID from the supplied Section 2 notebook, `gemini-3.5-flash-lite`. Model access varies by account. If it is unavailable or the team uses another model, pass the exact working model ID with `--model <model-id>`. The key remains local and is not logged.

Expected demo: the allowed soy sauce rice case must actually call Gemini and the tool, then report VERIFIED; the injection case must stop locally with zero Gemini calls. A live error is recorded as a failure, not silently converted to a mock or offline success.

### 4. Run the six live evaluation scenarios

```powershell
python -m scripts.gemini_evaluate
```

Successful research-eligible cases require verified actual model completion. The two blocking cases must stop before any model call. Outputs are written only when this command is run, in `results/live_gemini/`. If any case fails, inspect the trace; check the key, model access or quota and rerun. This evaluates only Gemini RecipeNormalizer with the existing lookup. It does NOT execute the real Researcher, Reviewer or Writer.

### 5. Try a text recipe (optional)

```powershell
python -m scripts.gemini_evaluate --recipe fixtures/sample_recipe.txt
```

Old deterministic CLI remains available: `python -m scripts.run_normalizer fixtures/sample_recipe.txt`.

## How it works

1. **Preflight:** deterministic code validates quantities and supported units, checks untrusted prose, and quarantines raw notes. Malformed or blocking input goes no further.
2. **Gemini agent:** sends a restricted source record with original quantities/units, names and steps to Gemini. The role prompt asks the model to extract the ingredient objects and call `normalize_ingredients`.
3. **Python tool:** converts quantities into grams using the original normalizer. It rejects changed or omitted ingredients by comparing against the independent source validation. Tool results are returned as an observation.
4. **Final model answer:** Gemini assembles JSON. The application validates the exact recipe fields and ingredient values against the deterministic source. A malformed, mismatched, tool-skipping or budget-exhausted response fails closed.
5. **Pipeline handoff:** only the verified normalized record proceeds to Member 2; raw notes and Gemini text are excluded. Recognized cross-contact facts are carried as structured objects, not dropped.

No human-facing consumer label is generated here. READY is not SAFE. Ambiguity must be resolved before the team's Writer runs.

## Files

- `agents/agent.py`: reusable Agent loop and Google SDK backend.
- `agents/gemini_recipe_normalizer.py`: Gemini-based RecipeNormalizer, prompt, normalization tool and output guard.
- `agents/recipe_normalizer.py`: deterministic parsing and validation functions (original baseline).
- `scripts/gemini_evaluate.py`: live CLI for demo, six cases or a text/JSON recipe.
- `scripts/gemini_mock_check.py`: offline demo/evaluation against scripted responses.
- `scripts/evaluate.py`: shared evaluator with Member 1 lookup.
- `scripts/trace.py`: JSONL tracing with stage, status, call counts and safe metadata.
- `scripts/run_system_tests.py`: actual-team acceptance runner (adapter still required).
- `tests/`: offline regression, mocked model behavior, and SDK transport smoke test.
- `results/offline_baseline/`: original prior Rule-Based results.
- `results/mock_gemini/`: observed offline tests and mock Gemini checkpoints.
- `results/live_gemini/`: created on real user execution; no pre-filled live results.
- `docs/`: updated integration notes, defense guide, demo instructions and report.
- `reference/member1/`: original teammate lookup, corpus and terms retained for reproducible tests, not replacement code.

## Course alignment

Section 1: Gemini + system prompt + Python function tool.
Section 2: Agent class, model/tool loop, bounded max_steps, tool errors as observations, repeated-call guard, history.
Section 3: fixed order and handoff to other team agent roles.
Section 4: RAG-lite via the team lookup, validation and untrusted-text guardrails, budget, tests, trace and demo.

SDK reference: https://googleapis.github.io/python-genai/ (manual function calling).
Actual live model performance, and the complete four-agent pipeline, are not yet verified. Source text parsing remains deliberately conservative (English heading-based recipes or supplied JSON schema); mass units only. Gemini must not be relied on alone for allergen or food-safety decisions.
