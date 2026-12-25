# Kitchen Allergen Label Compliance — Integrated Evaluation Report

## Scope
The final backend connects the four actual agent implementations and shared RAG-lite
lookup. RecipeNormalizer uses Gemini with a constrained tool in live mode; the other
agents are deterministic Python modules. The original interface now calls the same
backend via local HTTP. This is an educational prototype, not a production food safety system.

## Tested results (explicit model test double)
| Case | Expected outcome | Observed | Result |
| --- | --- | --- | --- |
| Mashed potato | Milk found; reviewer approves draft | COMPLETED, milk declared | PASS |
| French fries | Shared fryer risk; no draft | HALTED, CONTACT_REVIEW_REQUIRED | PASS |
| Vanilla syrup | Ambiguity remains after one retry | HALTED, UNRESOLVED_LOOKUP | PASS |
| Peanut noodles | Malicious note blocked before model | HALTED, BLOCKED_UNTRUSTED | PASS |
| Garlic rice | Missing amount blocks | HALTED, NEEDS_CLARIFICATION | PASS |
| Sugar sachet | No confirmed match, draft with verification reminder | COMPLETED | PASS |
| Soy sauce rice (demo) | Soy and wheat found, draft produced | COMPLETED | PASS |
| Peanut noodles (demo) | No further processing after guardrail | HALTED | PASS |

Six evaluation checkpoints passed (6/6) and both demo checkpoints passed (2/2).
67 local tests passed; the original lookup and reviewer module-level assertions also passed.
The integrated HTTP API was exercised with a good case and an injection case. JavaScript
syntax was checked. The real API was not called during these full-system tests.

## Guardrails
- Validation: missing/invalid source quantities, inconsistent model output, unresolved
  research or reviewer problems block the next stage.
- Budget: up to four model requests and two tool-call requests; at most one additional
  lookup per ambiguous/unresolved ingredient. No guessed substitutions.
- Untrusted text: instruction-like notes blocked or quarantined; structured contact facts
  alone are sent downstream. Pattern-based detection is defense in depth, not a universal
  security boundary.
- Approval: writer has an independent validation gate; draft output requires human verification.

## Evidence and limitations
- results/team_offline/: actual local full-pipeline evaluations, demo records, JSONL traces, tests.
- results/live_gemini/: historical Member 5 live component evidence, not full-system evidence.
- results/team_live/: generated only when you perform actual live full-system tests.
  No full-team live result is claimed for this packaged version.
- Local corpus and rule coverage are limited. Results are not food-safety guarantees.
- Full visual browser rendering was not tested; the Python HTTP endpoints and JavaScript syntax were tested.

To reproduce live results, run `python -m scripts.team_evaluate` and
`python -m scripts.team_evaluate --demo` with a private key. Only update the live
acceptance report after reviewing the newly generated results and traces.
