# Kitchen Allergen & Label Compliance

A four-stage classroom demo that turns a recipe into an evidence record and, if the review passes, a draft allergen statement. The local mode uses deterministic rules. Gemini is optional for normalization.

## Run locally

From the extracted project root, use Python 3.10 or newer.

```powershell
python app.py
```

Open [the workbench](http://127.0.0.1:8000). The default server uses only Python's standard library and the included corpus. If the port is busy, run `python app.py --port 8080` and open the URL it prints. Stop with Ctrl+C.

Select an example, inspect a stage, expand ingredient evidence or download a JSON run. Editing the input clears the previous draft. Use **Run pipeline** or Ctrl+Enter after changes. Opening the HTML directly replays ten saved runs. Custom input requires the server.

```text
Recipe: Soy sauce rice
Ingredients:
0.25 kg rice
20 g soy sauce
Steps:
Cook rice
Mix with soy sauce
```

Use one ingredient per line, with the quantity first. Supported mass units include g, kg, mg, oz and lb. A missing quantity or a volume unit stops normalization. To try the contact gate, append a new line with `Notes: Same fryer as shrimp.` A free-form note outside the recognized grammar needs human review.

## Integration

The browser sends one request to `POST /api/run` with a JSON object containing a single `recipe` text field. The server owns the execution order. A halted run returns HTTP 200 with `status="HALTED"`, a reason, the executed stages, and a null label. Transport errors and unexpected exceptions never authorize a draft.

| Stage | Input and handoff | When execution stops |
| --- | --- | --- |
| RecipeNormalizer | Member 5 accepts raw text or a Python recipe dictionary. Only the validated record goes downstream. | Missing or unsupported quantities, instruction-like text, unreviewed notes or failed model validation |
| IngredientResearcher | Member 2 uses Member 1's lookup and returns one ordered result per ingredient with category, declaration, evidence and retry count. | Unknown or unresolved ingredient, missing evidence or exhausted budget |
| CrossContactReviewer | Member 3 reads those same results, steps and structured equipment contacts. It returns both verdict and status. | Any unresolved contact, inconsistent result, conflicting claim or unlisted allergen detected in a step |
| LabelWriter | Member 4 formats the declaration names and preparation warning only after an explicit SAFE verdict. | An incomplete or inconsistent gate prevents writing |

Use `KitchenAllergenPipeline` in `agents/member4/pipeline_runner.py` as the single entry point. Do not feed the normalizer envelope or raw notes to later stages. The legacy Member 2 stub is isolated to component examples. The production lookup reads `data/terms.json` and `data/corpus/corpus_index.json`. The archived Member 5 reference copy is used only in its component evaluation.

The default budget is eight research lookups per recipe, including at most one retry per ambiguous ingredient. The retry repeats the same query when no trusted clarification is available. A deterministic lookup usually returns the same answer, so correct the source ingredient and run again. The other local stages each execute once. Ingredient categories remain separate from specific label names and cross-contact risks.

## Verify

```powershell
python -m unittest discover -v
python -m agents.member4.demo_member4
```

| Example | Last stage | Expected outcome |
| --- | --- | --- |
| Mashed potato | Writer | Milk from butter |
| French fries | Reviewer | Shared shrimp fryer, no label |
| Vanilla syrup | Researcher | Natural flavor remains ambiguous after one retry |
| Peanut noodles | Normalizer | Instruction-like note blocked |
| Garlic rice | Normalizer | Missing garlic weight |
| Sugar sachet | Writer | No listed match in the dictionary |
| Soy sauce rice | Writer | Soy and wheat |

If Node.js 18+ is available, run `node tests/ui-check.js` for client logic checks with a minimal DOM test double. The integration tests check stage order and actual writer calls, along with the HTTP API and standalone examples. Run `python -m tools.build_examples` after changing rules or fixtures. Rebuilding the PDF index is optional and uses `python -m pip install -r requirements.txt` followed by `python -m tools.build_index`.

## Optional Gemini normalization

Install the Member 5 SDK dependency and set `GEMINI_API_KEY` in your shell or secret manager. Set `GEMINI_MODEL` if you need a different supported model. Keep credentials out of the HTML and version control. Only enable this mode if the recipe name, ingredient data and steps may be sent to Google. Raw notes stay local.

```powershell
python -m pip install -r agents/member_5/requirements.txt
python app.py --gemini
```

For a live seven-case evaluation, run the following from the root with those credentials configured. The harness requires verified live responses. The local tests use a scripted backend for the optional model path.

```powershell
python -m agents.member_5.scripts.run_system_tests --adapter team_adapter:run
```

## Limits

SAFE means the project's checks passed. The dictionary is finite and text matching can miss hazards or produce false positives. A note claiming an advisory cannot clear the gate. A qualified person must verify ingredients, supplier records, equipment controls and applicable rules before any real use.
