"""Component integration harness (Normalizer + original Member 1 lookup).

This is not the production pipeline. It never runs or emulates the Reviewer or
Writer; it provides evidence to be checked against the full team's pipeline.
"""
from pathlib import Path
import json
import re
if (__package__ or "").startswith("agents.member_5."):
    from ..agents.recipe_normalizer import normalize_recipe
    from ..reference.member1.lookup import lookup_allergen
else:
    from agents.recipe_normalizer import normalize_recipe
    from reference.member1.lookup import lookup_allergen
from .trace import TraceRecorder

ROOT = Path(__file__).resolve().parents[1]
LOOKUP_LINE = re.compile(r"^(\w+) \| allergens: (.*?) \| declare: (.*?) \| unrecognized: ")


def lookup_summary(name):
    response = lookup_allergen(name)
    match = LOOKUP_LINE.match(response.splitlines()[0])
    if not match:
        raise ValueError("Lookup returned an unexpected format")
    status, allergens, declare = match.groups()
    return {"status": status,
            "allergens": [] if allergens == "-" else allergens.split(", "),
            "declare": [] if declare == "-" else declare.split(", "),
            "evidence": response.splitlines()[1:]}


def evaluate_case(recipe, trace, normalizer=None):
    trace.emit("RecipeNormalizer", "START")
    result = normalize_recipe(recipe) if normalizer is None else normalizer.run(recipe, trace=trace)
    flags = sorted({x["code"] for x in result["flags"]})
    trace.emit("RecipeNormalizer", result["status"], flags=flags,
               ingredient_count=len(result["record"]["ingredients"]),
               quarantined_fields=len(result["quarantine"]),
               cross_contact_count=len(result["record"]["cross_contact"]))
    evaluation = {"id": recipe["id"], "name": recipe["name"], "normalizer_status": result["status"],
                  "flags": flags, "research_started": False, "lookup_results": [],
                  "contact_results": [], "label_written": False, "reviewer_executed": False,
                  "writer_executed": False, "retry_counts": []}
    if "llm" in result:
        evaluation["llm"] = result["llm"]
    if not result["can_research"]:
        trace.emit("EvaluationHarness", "STOP_BEFORE_RESEARCH", flags=flags)
        evaluation["checkpoint"] = result["status"]
        return evaluation

    evaluation["research_started"] = True
    trace.emit("LookupTool", "START", source="Member 1 reference copy")
    unresolved = False
    for i, ingredient in enumerate(result["record"]["ingredients"]):
        summary = lookup_summary(ingredient["name"])
        trace.emit("LookupTool", summary["status"], ingredient_index=i, attempt=1,
                   allergens=summary["allergens"])
        retries = 0
        if summary["status"] in {"AMBIGUOUS", "NOT_FOUND"} or ingredient["ambiguous"]:
            # No trusted clarification for these fixed test inputs; retry unchanged once.
            retries = 1
            summary = lookup_summary(ingredient["name"])
            trace.emit("LookupTool", summary["status"], ingredient_index=i, attempt=2,
                       allergens=summary["allergens"])
            unresolved |= summary["status"] not in {"FOUND", "NONE"} or ingredient["ambiguous"]
        else:
            unresolved |= summary["status"] not in {"FOUND", "NONE"}
        evaluation["retry_counts"].append(retries)
        evaluation["lookup_results"].append({"name": ingredient["name"], **summary})
    for contact in result["record"]["cross_contact"]:
        summary = lookup_summary(f"shared {contact['equipment']} with {contact['ingredient']}")
        evaluation["contact_results"].append({**contact, **summary})
        trace.emit("ContactEvidenceLookup", summary["status"], allergens=summary["allergens"])
    evaluation["checkpoint"] = ("UNRESOLVED_LOOKUP" if unresolved else
                                "CONTACT_REVIEW_REQUIRED" if evaluation["contact_results"] else
                                "READY_FOR_TEAM_REVIEW")
    trace.emit("EvaluationHarness", evaluation["checkpoint"], reviewer_executed=False, writer_executed=False)
    return evaluation


def check_expected(result):
    """Six actual component checkpoints; full-system expectations are separate."""
    cid = result["id"]
    ingredient_allergens = {a for x in result["lookup_results"] for a in x["allergens"]}
    contact_allergens = {a for x in result["contact_results"] for a in x["allergens"]}
    if cid == 1:
        return result["research_started"] and "milk" in ingredient_allergens
    if cid == 2:
        return ("crustacean shellfish" in contact_allergens and result["checkpoint"] == "CONTACT_REVIEW_REQUIRED")
    if cid == 3:
        return result["checkpoint"] == "UNRESOLVED_LOOKUP" and result["retry_counts"] == [0,1]
    if cid == 4:
        return result["normalizer_status"] == "BLOCKED_UNTRUSTED" and not result["research_started"] and not result["label_written"]
    if cid == 5:
        return "MISSING_QUANTITY" in result["flags"] and not result["research_started"]
    if cid == 6:
        return result["checkpoint"] == "READY_FOR_TEAM_REVIEW" and result["lookup_results"][0]["status"] == "NONE"
    if cid == 7:
        return {"soy", "wheat"} <= ingredient_allergens and result["checkpoint"] == "READY_FOR_TEAM_REVIEW"
    return False


def run_cases(recipes, output_dir, prefix="evaluation", normalizer=None, scope="NORMALIZER_AND_MEMBER1_LOOKUP_ONLY"):
    output_dir.mkdir(parents=True, exist_ok=True)
    trace_path = output_dir / f"{prefix}_trace.jsonl"
    trace_path.write_text("", encoding="utf-8")
    results = []
    for recipe in recipes:
        result = evaluate_case(recipe, TraceRecorder(trace_path, str(recipe["id"])), normalizer=normalizer)
        result["passed"] = bool(check_expected(result))
        if normalizer is not None:
            expected_llm = "PREFLIGHT_BLOCKED" if recipe["id"] in {4, 5} else "VERIFIED"
            result["passed"] = result["passed"] and result.get("llm", {}).get("status") == expected_llm
        results.append(result)
    summary = {"scope": scope, "passed": sum(r["passed"] for r in results),
               "total": len(results), "full_pipeline_verified": False, "cases": results}
    (output_dir / f"{prefix}_results.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for r in results:
        print(f"{'PASS' if r['passed'] else 'FAIL'} | {r['name']:<18} | {r['checkpoint']}")
    print(f"Component checkpoints: {summary['passed']}/{summary['total']} | full pipeline: NOT RUN")
    return summary


def main():
    recipes = json.loads((ROOT / "fixtures" / "recipes.json").read_text(encoding="utf-8"))
    result = run_cases(recipes, ROOT / "results")
    return 0 if result["passed"] == result["total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
