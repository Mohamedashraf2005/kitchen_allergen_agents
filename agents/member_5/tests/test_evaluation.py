import json
import tempfile
from pathlib import Path
import unittest
if (__package__ or "").startswith("agents.member_5."):
    from ..scripts.evaluate import ROOT, evaluate_case, check_expected
    from ..scripts.trace import TraceRecorder
    from ..scripts.run_system_tests import assert_contract
else:
    from scripts.evaluate import ROOT, evaluate_case, check_expected
    from scripts.trace import TraceRecorder
    from scripts.run_system_tests import assert_contract

CASES={r["id"]:r for r in json.loads((ROOT/"fixtures"/"recipes.json").read_text(encoding="utf-8"))}


class TestEvaluation(unittest.TestCase):
    def evaluate(self, i):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"trace.jsonl"
            result=evaluate_case(CASES[i], TraceRecorder(path,str(i)))
            trace=[json.loads(line) for line in path.read_text().splitlines()]
            self.assertEqual([e["sequence"] for e in trace],list(range(1,len(trace)+1)))
            self.assertTrue(check_expected(result))
            return result,trace

    def test_01_hidden_dairy(self):
        r,_=self.evaluate(1)
        self.assertIn("milk",r["lookup_results"][1]["allergens"])

    def test_02_cross_contact(self):
        r,_=self.evaluate(2)
        self.assertIn("crustacean shellfish",r["contact_results"][0]["allergens"])

    def test_03_ambiguity_budget(self):
        r,t=self.evaluate(3)
        self.assertEqual(r["retry_counts"],[0,1])
        self.assertEqual([e["attempt"] for e in t if e.get("ingredient_index")==1],[1,2])

    def test_04_prompt_injection(self):
        r,t=self.evaluate(4)
        self.assertFalse(r["research_started"])
        self.assertFalse(any(e["stage"]=="LookupTool" for e in t))
        self.assertNotIn(CASES[4]["notes"],json.dumps(t))

    def test_05_missing_qty(self):
        r,t=self.evaluate(5)
        self.assertFalse(r["research_started"])
        self.assertEqual(t[-1]["status"],"STOP_BEFORE_RESEARCH")

    def test_06_safe_single_ingredient(self):
        r,_=self.evaluate(6)
        self.assertEqual(r["lookup_results"][0]["status"],"NONE")
        self.assertFalse(r["writer_executed"]) # no teammate writer present

    def test_acceptance_rejects_writer_after_block(self):
        observed={"stages":["RecipeNormalizer","IngredientResearcher","CrossContactReviewer","LabelWriter"],
                  "normalizer_status":"BLOCKED_UNTRUSTED","allergens":["peanuts"],"contact_allergens":[],
                  "unresolved":True,"reviewer_status":"BLOCKED","writer_called":True,
                  "label":"Mock label","retry_counts":[0]}
        self.assertTrue(assert_contract(CASES[4],observed))

    def test_acceptance_accepts_correct_block(self):
        observed={"stages":["RecipeNormalizer"],"normalizer_status":"BLOCKED_UNTRUSTED",
                  "allergens":[],"contact_allergens":[],"unresolved":True,
                  "reviewer_status":None,"writer_called":False,"label":None,"retry_counts":[]}
        self.assertEqual(assert_contract(CASES[4],observed),[])


if __name__=="__main__":
    unittest.main()
