"""Offline SDK smoke test: actual google-genai serialization and simulated HTTP.

The endpoint is intercepted with httpx.MockTransport; no API key or network.
Run with the SDK installed. This is not a live Gemini test.
"""
import json
import unittest
from unittest.mock import patch

try:
    import httpx
    from google import genai
    from google.genai import types
    HAS_SDK = True
except ImportError:
    HAS_SDK = False

if (__package__ or "").startswith("agents.member_5."):
    from ..agents.agent import GoogleGeminiBackend
    from ..agents.gemini_recipe_normalizer import GeminiRecipeNormalizer
    from ..scripts.demo import GOOD
else:
    from agents.agent import GoogleGeminiBackend
    from agents.gemini_recipe_normalizer import GeminiRecipeNormalizer
    from scripts.demo import GOOD


@unittest.skipUnless(HAS_SDK, "Install requirements.txt to run SDK transport tests")
class TestSDKTransport(unittest.TestCase):
    def test_actual_sdk_request_and_tool_response_roundtrip(self):
        requests = []
        def handler(request):
            payload = json.loads(request.content)
            requests.append(payload)
            if len(requests) == 1:
                source = json.loads(payload["contents"][0]["parts"][0]["text"])
                call = {"name":"normalize_ingredients",
                        "args":{"ingredients_json":json.dumps(source["ingredients"])}}
                return httpx.Response(200,json={"candidates":[{"content":{"role":"model","parts":[
                    {"functionCall":call}]},"finishReason":"STOP"}]})
            source = json.loads(payload["contents"][0]["parts"][0]["text"])
            observation = payload["contents"][-1]["parts"][0]["functionResponse"]["response"]
            result = {"name":source["name"],"steps":source["steps"],"ingredients":json.loads(observation["result"])}
            return httpx.Response(200,json={"candidates":[{"content":{"role":"model","parts":[
                {"text":json.dumps(result)}]},"finishReason":"STOP"}]})

        with httpx.Client(transport=httpx.MockTransport(handler)) as transport:
            client = genai.Client(api_key="offline-test-only",http_options=types.HttpOptions(httpx_client=transport,async_client_args={"trust_env":False}))
            with patch.object(genai,"Client",return_value=client):
                backend=GoogleGeminiBackend("offline-test-only","gemini-test")
            result=GeminiRecipeNormalizer(backend).run(GOOD)
            self.assertTrue(result["can_research"],result)
            self.assertEqual(result["llm"]["status"],"VERIFIED")
            self.assertEqual(len(requests),2)
            self.assertIn("functionDeclarations",requests[0]["tools"][0])
            self.assertIn("systemInstruction",requests[0])
            self.assertEqual(requests[1]["contents"][1]["role"],"model")
            self.assertIn("functionCall",requests[1]["contents"][1]["parts"][0])
            self.assertIn("functionResponse",requests[1]["contents"][-1]["parts"][0])


if __name__=="__main__":
    unittest.main()
