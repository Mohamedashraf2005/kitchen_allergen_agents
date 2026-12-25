# Member 4 — Orchestrator and LabelWriter

The integrated runner in pipeline_runner.py connects all four actual agent implementations.
Run from the project root: `python -m scripts.team_evaluate --demo` (live) or
`python -m scripts.team_evaluate --offline --demo` (test double).

The runner fails closed on invalid normalization, unresolved searches, contact review or agent errors.
It calls LabelWriter only after Reviewer returns SAFE and all flags are resolved.
SAFE is an internal gate value, not a medical or regulatory safety guarantee.
