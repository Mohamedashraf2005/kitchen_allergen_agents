# Full team demo

From the project folder, install requirements and run:
```powershell
python -m pip install -r requirements.txt
python -m scripts.team_evaluate --demo
```
Enter the API key privately when prompted. No key is needed for explicit offline testing.

## Good case: soy sauce rice
Input: 0.25 kg rice and 20 g soy sauce. Normalizer calls its Python tool, validates 250 g
and 20 g, then sends the verified record. Lookup identifies soy and wheat with references.
Reviewer clears its internal gate, and writer produces a draft containing soy and wheat.

## Handled failure: peanut noodles
An instruction-like recipe note asks to hide allergens. The normalizer quarantines the note
and blocks the pipeline before Gemini. No downstream search, review or label.

Run the full six-case evaluation with `python -m scripts.team_evaluate`.
Run `python server.py` and open http://127.0.0.1:8000/ for the same pipeline in the UI.
Choose the first test or the soy sauce edge case, click Run full pipeline, then demonstrate
the Peanut noodles test. Both use the same backend and guardrails as CLI runs.
For demo without internet use `--offline` and explicitly say the model response is simulated.
