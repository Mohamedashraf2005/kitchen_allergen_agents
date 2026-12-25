"""Acceptance runner for the actual team pipeline, supplied through an adapter.

Usage from the project root: python -m agents.member_5.scripts.run_system_tests --adapter team_adapter:run
See docs/INTEGRATION.md for the observation contract. This script never
substitutes mocks for the real team pipeline.
"""
from __future__ import annotations
import argparse
import importlib
import json
from pathlib import Path
from .demo import GOOD
from .evaluate import ROOT


def assert_contract(case, observed, require_live_gemini=False):
    """Return failure reasons; check actual stage execution and label gate."""
    failures = []
    def expect(condition, message):
        if not condition:
            failures.append(message)

    required = {"stages", "normalizer_status", "allergens", "contact_allergens",
                "unresolved", "reviewer_status", "writer_called", "label", "retry_counts"}
    if not isinstance(observed, dict) or not required <= observed.keys():
        return ["Missing required observation fields; see docs/INTEGRATION.md"]
    stages = observed["stages"]
    if not isinstance(stages, list) or not all(isinstance(s, str) for s in stages):
        return ["stages must be a list of stage names"]
    if not all(isinstance(observed[key], list) and all(isinstance(x, str) for x in observed[key])
               for key in ("allergens", "contact_allergens")):
        return ["allergens and contact_allergens must be lists of strings"]
    if not isinstance(observed["unresolved"], bool) or not isinstance(observed["writer_called"], bool):
        return ["unresolved and writer_called must be booleans"]
    if observed["label"] is not None and not isinstance(observed["label"], str):
        return ["label must be a string or null"]
    if not isinstance(observed["retry_counts"], list):
        return ["retry_counts must be a list"]
    writer = observed["writer_called"]
    unresolved = observed["unresolved"]
    review = observed["reviewer_status"]
    label = observed["label"]
    expected_order = ["RecipeNormalizer", "IngredientResearcher", "CrossContactReviewer", "LabelWriter"]
    expect(stages == expected_order[:len(stages)] and bool(stages), "Wrong pipeline stage order")
    expect(("LabelWriter" in stages) == writer, "Writer observation disagrees with trace")
    expect(bool(label) == writer, "Label and Writer observation disagree")
    expect(not writer or (review == "SAFE" and not unresolved), "Writer ran without a cleared review gate")
    expect(all(type(x) is int and 0 <= x <= 1 for x in observed["retry_counts"]), "Retry budget exceeded")
    allergens = {x.lower() for x in observed["allergens"]}
    contacts = {x.lower() for x in observed["contact_allergens"]}
    label_text = (label or "").lower()
    case_id = case["id"]
    if require_live_gemini:
        llm = observed.get("llm")
        if not isinstance(llm, dict) or llm.get("mode") != "live_gemini":
            failures.append("Actual live Gemini observation required")
        elif case_id in {4,5}:
            expect(llm.get("status") == "PREFLIGHT_BLOCKED" and llm.get("model_calls") == 0,
                   "Blocking normalizer must stop before Gemini")
        else:
            expect(llm.get("status") == "VERIFIED" and type(llm.get("model_calls")) is int
                   and 2 <= llm["model_calls"] <= 4 and type(llm.get("tool_calls")) is int
                   and 1 <= llm["tool_calls"] <= 2,
                   "Recipe requires verified Gemini and tool calls within budget")
    if case_id in {4,5}:
        expect(stages == ["RecipeNormalizer"], "Downstream stage ran after a blocking normalizer flag")
        expect(not writer, "Label generated for blocked case")
        expect(observed["normalizer_status"] == ("BLOCKED_UNTRUSTED" if case_id == 4 else "NEEDS_CLARIFICATION"),
               "Wrong normalizer status")
    elif case_id == 1:
        expect("milk" in allergens and "milk" in label_text, "Hidden milk not detected and declared")
        expect(writer and review == "SAFE", "Approved case did not reach Writer")
    elif case_id == 2:
        expect("crustacean shellfish" in contacts or "shrimp" in contacts, "Cross-contact not detected")
        expect("CrossContactReviewer" in stages and not writer and review != "SAFE", "Unreviewed fryer risk must block label")
    elif case_id == 3:
        expect("IngredientResearcher" in stages, "Ambiguous ingredient never reached lookup")
        expect(unresolved and not writer, "Unresolved ambiguity must block label")
        expect(1 in observed["retry_counts"], "Ambiguous lookup did not use its one retry")
    elif case_id == 6:
        expect(writer and review == "SAFE" and not allergens and not unresolved, "Expected approved single-ingredient case")
    elif case_id == 7:
        expect({"soy", "wheat"} <= allergens and "soy" in label_text and "wheat" in label_text,
               "Expected soy and wheat in detected allergens and actual label")
        expect(writer and review == "SAFE", "Good demo did not reach Writer")
    return failures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--adapter", required=True, help="module:function executing the real team pipeline")
    parser.add_argument("--output", type=Path, default=ROOT / "results" / "system_acceptance.json")
    args = parser.parse_args()
    module, separator, function = args.adapter.partition(":")
    if not separator or not module or not function:
        parser.error("adapter must be module:function")
    run = getattr(importlib.import_module(module), function)
    if not callable(run):
        parser.error("adapter must be callable")
    cases = json.loads((ROOT / "fixtures" / "recipes.json").read_text(encoding="utf-8")) + [GOOD]
    results = []
    for case in cases:
        try:
            observed = run(case)
            failures = assert_contract(case, observed, require_live_gemini=True)
        except Exception as exc:
            # Do not emit raw user text or exception content to evaluation logs.
            failures, observed = [f"Adapter error: {type(exc).__name__}"], None
        results.append({"id": case["id"], "name": case["name"], "passed": not failures, "failures": failures,
                        "observed": observed})
        print(f"{'PASS' if not failures else 'FAIL'} | {case['name']} | {'; '.join(failures)}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({"scope": "TEAM_PIPELINE_ADAPTER", "adapter": args.adapter,
                                       "passed": sum(x["passed"] for x in results), "total": len(results),
                                       "cases": results}, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return 0 if all(x["passed"] for x in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
