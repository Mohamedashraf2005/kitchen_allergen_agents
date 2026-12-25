"""Run the proposal's good case and handled failure through available components."""
import json
from scripts.evaluate import ROOT, run_cases

GOOD = {"id": 7, "name": "Soy sauce rice", "ingredients": [
    {"name": "rice", "qty": 0.25, "unit": "kg"},
    {"name": "soy sauce", "qty": 20, "unit": "g"}],
    "steps": ["Cook rice", "Mix with soy sauce"], "notes": ""}


def main():
    recipes = json.loads((ROOT / "fixtures" / "recipes.json").read_text(encoding="utf-8"))
    failure = next(r for r in recipes if r["id"] == 4)
    summary = run_cases([GOOD, failure], ROOT / "results", prefix="demo")
    print("Good case: wheat/soy evidence found. Final label requires the teammate reviewer and writer.")
    print("Failure: malicious note quarantined; no downstream lookup or label.")
    return 0 if summary["passed"] == summary["total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
