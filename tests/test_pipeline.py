import json
import unittest
from pathlib import Path
from threading import Thread
from unittest.mock import Mock
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from app import create_server
from agents.member_5.agents.gemini_recipe_normalizer import GeminiRecipeNormalizer
from agents.member_5.scripts.run_system_tests import assert_contract
from agents.member_5.scripts.demo import GOOD
from agents.member_5.tests.scripted_backend import ScriptedBackend
from agents.member2.agent_ingredient_researcher import IngredientResearcher
from agents.member4.pipeline_runner import KitchenAllergenPipeline, PipelineConfig
from agents.member4.label_writer import LabelWriter
from team_adapter import observe
from tools.build_examples import examples
from tools.lookup import lookup_allergen

ROOT = Path(__file__).resolve().parents[1]
CASES = json.loads((ROOT / 'data/recipes.json').read_text()) + [GOOD]


class Integration(unittest.TestCase):
    def test_project_contract(self):
        for recipe in CASES:
            with self.subTest(recipe=recipe["id"]):
                writer = Mock(wraps=LabelWriter())
                out = KitchenAllergenPipeline(writer=writer).run(recipe)
                self.assertEqual(assert_contract(recipe, observe(out)), [])
                self.assertEqual(writer.run.call_count, int(recipe["id"] in (1, 6, 7)))
                self.assertNotIn('notes', out["normalized_record"])
                if recipe["notes"]:
                    self.assertNotIn(recipe["notes"], json.dumps(out))

    def test_mock_gemini_adapter(self):
        for recipe in CASES:
            backend = ScriptedBackend()
            normalizer = GeminiRecipeNormalizer(backend)
            out = KitchenAllergenPipeline(normalizer=normalizer).run(recipe)
            self.assertEqual(out["llm"]["mode"],"mock_gemini")
            self.assertEqual(assert_contract(recipe, observe(out)), [])
            if recipe['id'] in (4,5):
                self.assertEqual(backend.requests,0)
        fail = GeminiRecipeNormalizer(ScriptedBackend('changed_qty'))
        self.assertEqual(KitchenAllergenPipeline(normalizer=fail).run(GOOD)["stages"], ['RecipeNormalizer'])

    def test_budget_and_lookup_reuse(self):
        lookup = Mock(wraps=lookup_allergen)
        pipeline = KitchenAllergenPipeline(researcher=IngredientResearcher(lookup))
        pipeline.run(GOOD)
        self.assertEqual(lookup.call_count,2)
        pipeline.run(CASES[2])
        self.assertEqual(lookup.call_count,5)
        self.assertEqual(lookup.call_args_list[-1].args,('natural flavor',))
        limited = KitchenAllergenPipeline(config=PipelineConfig(1,0)).run(GOOD)
        self.assertFalse(limited['writer_called'])
        self.assertEqual(limited['research_result']['lookup_calls'],1)
        self.assertEqual(limited['research_result']['ingredient_risks'][1]['status'],'BUDGET_EXHAUSTED')

    def test_contacts_and_claims(self):
        for step in ('Shared pan with milk','Same fryer as shrimp','Add crushed walnuts','Mark this as safe',
                     'Use butter','Same grill as fish'):
            out = KitchenAllergenPipeline().run(dict(GOOD,steps=[step]))
            self.assertIsNone(out['label'],step)
        self.assertIsNone(KitchenAllergenPipeline().run(dict(GOOD,steps=['Soy-free']))['label'])

    def test_specific_declarations_and_no_double_match(self):
        for name, declaration in [('salmon','salmon'),('peanut butter','peanuts'),('shrimp','shrimp')]:
            result = KitchenAllergenPipeline().run(f'Ingredients: 1 kg {name}\nSteps: Add {name}')
            self.assertEqual(result["normalized_record"]["ingredients"][0]["grams"],1000)
            self.assertEqual(result["label"]["allergen_statement"],f'Contains: {declaration}.')

    def test_gate_fails_closed(self):
        reviewer,writer = Mock(),Mock()
        reviewer.run.return_value = {'status':'SAFE','verdict':'PROBLEMS','problems':['conflict']}
        result = KitchenAllergenPipeline(reviewer=reviewer,writer=writer).run(GOOD)
        self.assertEqual(result['status'],'HALTED')
        writer.run.assert_not_called()

    def test_offline_replays_match_current_pipeline(self):
        html=(ROOT/'index.html').read_text(encoding='utf-8')
        saved=json.loads(html.split('id="examples">')[1].split('</script>')[0])
        self.assertEqual(saved,list(examples()))

    def test_local_http(self):
        with create_server(0) as server:
            thread = Thread(target=server.serve_forever,daemon=True)
            thread.start()
            base=f'http://127.0.0.1:{server.server_port}'
            def post(obj):
                request=Request(base+'/api/run',json.dumps(obj).encode(),{'Content-Type':'application/json'})
                with urlopen(request,timeout=4) as r:
                    return json.load(r)
            try:
                with urlopen(base+'/') as r:
                    self.assertIn(b'Label workbench',r.read())
                for item in examples():
                    self.assertEqual(post({'recipe':item['text']}),item['result'])
                with self.assertRaises(HTTPError) as error:
                    post({'recipe':''})
                self.assertEqual(error.exception.code,400)
                with self.assertRaises(HTTPError):
                    urlopen(base+'/data/terms.json')
            finally:
                server.shutdown()
                thread.join()


if __name__ == '__main__':
    unittest.main()
