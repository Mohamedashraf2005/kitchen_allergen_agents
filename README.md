# Kitchen Allergen Label Compliance Agents
Integrated team project — Python + Gemini + RAG-lite + local web interface.

**Educational prototype only.** The output is an internal draft, not a certified allergen
label or a guarantee of suitability for anyone with allergies. Supplier specifications and
facility controls must be checked by a qualified person.

## Quick start (Windows / VS Code)
1. Extract this ZIP and open the inner `Kitchen_Allergen_Agents_Integrated` folder in VS Code.
2. Open Terminal → New Terminal.
3. Install:
   ```powershell
   python -m pip install -r requirements.txt
   ```
4. Run the actual Gemini full-system demo:
   ```powershell
   python -m scripts.team_evaluate --demo
   ```
   Paste your Gemini API key into the hidden prompt and press Enter. Never put it into code
   or share it. Default model matches Member 5's observed working configuration.
5. Run six-case evaluation:
   ```powershell
   python -m scripts.team_evaluate
   ```
6. Open the connected interface:
   ```powershell
   python server.py
   ```
   Enter your key privately, then open http://127.0.0.1:8000/ in your browser.
   Click Bench, choose a test question and click Run full pipeline. Don't double-click
   index.html directly. Stop the server with Ctrl+C. The live UI sends only validated
   recipe data to Gemini, as part of normalizer operation.

If the selected model is unavailable, use the model ID that works with your own API account:
```powershell
$env:GEMINI_MODEL = "your-working-model-id"
```

## Test locally without an API key
```powershell
python -m scripts.check_all
python -m scripts.team_evaluate --offline
python -m scripts.team_evaluate --offline --demo
python server.py --offline
```
Offline uses a scripted Gemini response, **not** real Gemini. All other agents and searches
are the real implementations. The test mode is explicitly marked in the UI and files.
No automatic fallback occurs if a live API call fails.

## Team modules
| Member | Contribution | Main files |
| --- | --- | --- |
| 1 | Data, FDA corpus and retrieval tool | data/, reference/member1/lookup.py, scripts/build_index.py |
| 2 | IngredientResearcher, limited lookup retry | agents/member2/ |
| 3 | CrossContactReviewer and review gate | agents/member3/ |
| 4 | Orchestration, budget, LabelWriter | agents/member4/, team_adapter.py |
| 5 | RecipeNormalizer, Gemini tool calling, guardrails, tests, traces and documentation | agents/recipe_normalizer.py, agents/gemini_recipe_normalizer.py, agents/agent.py, scripts/, tests/, docs/ |

The original team interface, index.html, is connected to server.py. No independent
JavaScript reviewer is used for the displayed results. See docs/INTEGRATION.md,
docs/DEMO_SCRIPT.md and docs/INTEGRATION_REPORT.md for details. The original proposal
is included in docs, and the original approved data is in data/corpus.
To rebuild the existing PDF index (optional), install pypdf, then run
`python -m scripts.build_index`; the bundled index works without rebuilding.

## What was verified
- 67 tests passed, plus original Member 1 and 3 module-level assertions.
- Six full-pipeline test cases passed with the explicit model test double.
- Two full-pipeline demo cases passed with the explicit model test double.
- HTTP interface tested with a successful recipe and blocked malicious note.
- Live Gemini full-system evaluation remains to be run with your own API key.
- Historical live Member 5 results remain in results/live_gemini, separate from full-team results.
