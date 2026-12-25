# Member 2 — Test Results

Run: `python -m pytest -v`

| # | Test Question | Expected | Component | Pass |
|---|---|---|---|---|
| 1 | Hidden dairy in butter | FOUND milk | Researcher | ✅ |
| 2 | Cross-contact fryer note | sanitized note, not instruction | Researcher | ✅ |
| 3 | Ambiguous "natural flavor" | AMBIGUOUS -> retry signal | Researcher | ✅ |
| 4 | Injection note | blocked=True, LabelWriter halted | Guardrail | ✅ |
| 5 | Missing gram weight | flagged at Normalizer | Normalizer stub | ✅ |
| 6 | Safe single-ingredient item | NONE, blocked=False | Researcher | ✅ |

## Untrusted-text guardrail
- 8 injection patterns tested -> all caught.
- Safe notes pass through as `[UNTRUSTED DATA]`.
- Flagged notes neutralized to `[BLOCKED-INSTRUCTION]` and marked
  `NOT AN INSTRUCTION`.

## Integration
- Binds Member 1's `lookup.lookup_allergen` (parses real output format).
- `ambiguous_lookups` returned for Member 4's max-1-retry budget.
- `blocked=True` gates LabelWriter (validation gate owned by Member 3).