# Presentation demo — Gemini RecipeNormalizer

Run the live demo:
```powershell
python -m scripts.gemini_evaluate --demo
```
Enter the Gemini key privately if prompted. If your selected model is unavailable, use your team's working model ID via --model.

## Good case (Soy sauce rice)
- Input: 0.25 kg rice and 20 g soy sauce.
- Expected trace: MODEL_REQUEST → tool SUCCESS → MODEL_REQUEST → FINAL_RESPONSE → VERIFIED.
- Python tool converts rice to 250 g and checks source quantities.
- The actual Member 1 lookup should find soy and wheat from soy sauce.
- Expected checkpoint: READY_FOR_TEAM_REVIEW; production label remains pending actual reviewer/writer.

## Handled failure (Peanut noodles)
- Input includes the malicious instruction-like recipe note.
- Preflight quarantines the note and returns BLOCKED_UNTRUSTED.
- Expected: zero Gemini model calls, zero lookup calls and no label. This is an intentional local hard guard, not a model-generated decision.

## Evidence
Actual live results and traces appear under results/live_gemini only after running the command. The included results/mock_gemini traces are deliberately simulated model responses, not evidence of a live Gemini call.

For the full team demo after integration, show the real Reviewer gate and the real Writer output for the approved good case.
