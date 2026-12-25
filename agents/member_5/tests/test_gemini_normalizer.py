import json
import unittest
from pathlib import Path
import tempfile
if (__package__ or "").startswith("agents.member_5."):
    from ..agents.gemini_recipe_normalizer import GeminiRecipeNormalizer
    from ..scripts.evaluate import ROOT, evaluate_case, check_expected
    from ..scripts.demo import GOOD
    from ..scripts.run_system_tests import assert_contract
    from ..scripts.trace import TraceRecorder
    from ..tests.scripted_backend import ScriptedBackend
else:
    from agents.gemini_recipe_normalizer import GeminiRecipeNormalizer
    from scripts.evaluate import ROOT, evaluate_case, check_expected
    from scripts.demo import GOOD
    from scripts.run_system_tests import assert_contract
    from scripts.trace import TraceRecorder
    from tests.scripted_backend import ScriptedBackend

CASES = {r["id"]: r for r in json.loads((ROOT / "fixtures" / "recipes.json").read_text(encoding="utf-8"))}


class TestGeminiNormalizer(unittest.TestCase):
    def run_case(self, raw=GOOD, scenario="valid", **kwargs):
        backend = ScriptedBackend(scenario)
        normalizer = GeminiRecipeNormalizer(backend, **kwargs)
        result = normalizer.run(raw)
        return result, backend

    def test_valid_function_call_and_final_json(self):
        r, b = self.run_case()
        self.assertTrue(r["can_research"])
        self.assertEqual(r["llm"]["status"], "VERIFIED")
        self.assertEqual(r["llm"]["model_calls"], 2)
        self.assertEqual(r["llm"]["tool_calls"], 1)
        self.assertEqual(r["record"]["ingredients"][0]["grams"], 250)
        self.assertEqual(b.sessions[0]["tool_names"], ["normalize_ingredients"])
        self.assertEqual(b.sessions[0]["source"]["ingredients"][0]["unit"], "kg")

    def test_single_json_fence_is_accepted(self):
        r, _ = self.run_case(scenario="fenced")
        self.assertEqual(r["llm"]["status"], "VERIFIED")

    def test_missing_quantity_blocks_before_model(self):
        r, b = self.run_case(CASES[5])
        self.assertEqual(r["status"], "NEEDS_CLARIFICATION")
        self.assertEqual(b.requests, 0)

    def test_prompt_injection_blocks_before_model(self):
        r, b = self.run_case(CASES[4])
        self.assertEqual(r["status"], "BLOCKED_UNTRUSTED")
        self.assertEqual(b.requests, 0)

    def test_shared_fryer_preserved_without_raw_note(self):
        r, b = self.run_case(CASES[2])
        self.assertTrue(r["can_research"])
        self.assertEqual(r["record"]["cross_contact"], [{"equipment":"fryer","ingredient":"shrimp"}])
        self.assertNotIn("notes", b.sessions[0]["source"])
        self.assertNotIn(CASES[2]["notes"], json.dumps(b.sessions[0]["source"]))

    def test_ambiguity_preserved(self):
        r, _ = self.run_case(CASES[3])
        self.assertEqual(r["status"], "READY_WITH_AMBIGUITY")
        self.assertTrue(r["record"]["ingredients"][1]["ambiguous"])

    def test_text_recipe(self):
        r, _ = self.run_case((ROOT/"fixtures"/"sample_recipe.txt").read_text())
        self.assertTrue(r["can_research"])
        self.assertEqual(r["record"]["ingredients"][0]["grams"],250)

    def test_unknown_note_never_sent(self):
        r, b = self.run_case({**GOOD, "notes":"Supplier record needs checking."})
        self.assertEqual(r["status"],"NEEDS_REVIEW")
        self.assertEqual(b.requests,0)

    def test_fresh_conversation_each_recipe(self):
        backend = ScriptedBackend()
        n = GeminiRecipeNormalizer(backend)
        n.run(GOOD)
        n.run(CASES[1])
        self.assertEqual(len(backend.sessions),2)
        self.assertEqual(backend.sessions[1]["turns"],2)
        self.assertEqual(backend.sessions[1]["source"]["name"],"Mashed potato")

    def test_retry_corrected_tool_arguments(self):
        r, _ = self.run_case(scenario="retry")
        self.assertTrue(r["can_research"])
        self.assertEqual(r["llm"]["tool_calls"], 2)
        self.assertEqual(r["llm"]["model_calls"], 3)

    def test_adversarial_and_failure_responses(self):
        for scenario,status in [
            ("no_tool","GEMINI_TOOL_NOT_USED"),
            ("unknown_tool","GEMINI_TOOL_NOT_USED"),
            ("bad_tool_args","GEMINI_TOOL_NOT_USED"),
            ("malformed","GEMINI_INVALID_JSON"),
            ("duplicate_keys","GEMINI_INVALID_JSON"),
            ("changed_qty","GEMINI_OUTPUT_MISMATCH"),
            ("deleted_ingredient","GEMINI_OUTPUT_MISMATCH"),
            ("changed_steps","GEMINI_OUTPUT_MISMATCH"),
            ("extra_field","GEMINI_OUTPUT_MISMATCH"),
            ("bool_qty","GEMINI_OUTPUT_MISMATCH"),
            ("api_error","GEMINI_MODEL_ERROR"),
            ("empty","GEMINI_EMPTY_RESPONSE"),
            ("too_many_calls","GEMINI_TOOL_BUDGET_EXCEEDED"),
        ]:
            with self.subTest(scenario=scenario):
                r,_ = self.run_case(scenario=scenario)
                self.assertFalse(r["can_research"])
                self.assertEqual(r["status"],"GEMINI_VALIDATION_FAILED")
                self.assertEqual(r["llm"]["status"],status)

    def test_step_budget_and_repeated_call(self):
        r,_ = self.run_case(scenario="loop", max_steps=2, max_tool_calls=3)
        self.assertFalse(r["can_research"])
        self.assertEqual(r["llm"]["status"],"GEMINI_STEP_BUDGET_EXCEEDED")
        self.assertEqual(r["llm"]["tool_calls"],2)

    def test_trace_records_calls_not_raw_note(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"trace.jsonl"
            backend=ScriptedBackend()
            n=GeminiRecipeNormalizer(backend)
            n.run(CASES[2],TraceRecorder(path,"2"))
            n.run(CASES[4],TraceRecorder(path,"4"))
            trace=path.read_text()
            self.assertIn('"MODEL_REQUEST"',trace)
            self.assertIn('"SUCCESS"',trace)
            self.assertIn('"PREFLIGHT_BLOCKED"',trace)
            self.assertNotIn(CASES[4]["notes"],trace)

    def test_team_acceptance_requires_live_observation(self):
        observation={"stages":["RecipeNormalizer"],"normalizer_status":"BLOCKED_UNTRUSTED",
                     "allergens":[],"contact_allergens":[],"unresolved":True,"reviewer_status":None,
                     "writer_called":False,"label":None,"retry_counts":[],
                     "llm":{"mode":"mock_gemini","status":"PREFLIGHT_BLOCKED","model_calls":0,"tool_calls":0}}
        self.assertTrue(assert_contract(CASES[4],observation,require_live_gemini=True))

    def test_six_cases_using_mock_and_real_lookup(self):
        backend=ScriptedBackend()
        n=GeminiRecipeNormalizer(backend)
        with tempfile.TemporaryDirectory() as tmp:
            for i,case in CASES.items():
                with self.subTest(case=i):
                    r=evaluate_case(case,TraceRecorder(Path(tmp)/"trace.jsonl",str(i)),normalizer=n)
                    self.assertTrue(check_expected(r))
                    expected_llm="PREFLIGHT_BLOCKED" if i in (4,5) else "VERIFIED"
                    self.assertEqual(r["llm"]["status"],expected_llm)
        self.assertEqual(backend.requests,8) # 4 non-blocked cases, 2 requests each

if __name__ == "__main__":
    unittest.main()
