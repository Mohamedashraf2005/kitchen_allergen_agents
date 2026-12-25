"""Explicit offline test double. Never makes network requests or claims live Gemini evidence."""
from __future__ import annotations
import json
if (__package__ or "").startswith("agents.member_5."):
    from ..agents.agent import Turn, ToolCall
else:
    from agents.agent import Turn, ToolCall


class ScriptedBackend:
    mode = "mock_gemini"
    model = "SCRIPTED_TEST_DOUBLE"

    def __init__(self, scenario="valid"):
        self.scenario = scenario
        self.sessions = []
        self.requests = 0

    def start(self, system_prompt, tools, task):
        session = {"prompt": system_prompt, "source": json.loads(task),
                   "tool_names": [f.__name__ for f in tools], "observations": [], "turns": 0}
        self.sessions.append(session)
        return session

    def observe(self, session, turn, results):
        session["observations"].extend(results)

    def generate(self, session):
        self.requests += 1
        session["turns"] += 1
        step = session["turns"]
        source = session["source"]
        data = source["ingredients"]
        scenario = self.scenario
        if scenario == "api_error":
            raise RuntimeError("synthetic server error")
        if scenario == "empty":
            return Turn()
        if scenario == "no_tool":
            return Turn(text="{}")
        if scenario == "unknown_tool":
            return Turn(calls=[ToolCall("not_allowed", {})]) if step == 1 else Turn(text="{}")
        if scenario == "too_many_calls":
            return Turn(calls=[ToolCall("normalize_ingredients", {"ingredients_json": json.dumps(data)})] * 4)
        if scenario == "loop":
            return Turn(calls=[ToolCall("normalize_ingredients", {"ingredients_json": json.dumps(data)})])
        if step == 1 or (scenario == "retry" and step == 2):
            proposed = data
            if scenario == "bad_tool_args" or (scenario == "retry" and step == 1):
                proposed = data[:-1]
            return Turn(calls=[ToolCall("normalize_ingredients", {"ingredients_json": json.dumps(proposed)})])
        successful = [x["result"] for x in session["observations"] if "result" in x]
        if not successful:
            return Turn(text="{}")
        if scenario == "malformed":
            return Turn(text="not JSON")
        if scenario == "duplicate_keys":
            return Turn(text='{"name":"x","name":"y"}')
        normalized = json.loads(successful[-1])
        answer = {"name": source["name"], "ingredients": normalized, "steps": source["steps"]}
        if scenario == "changed_qty":
            answer["ingredients"][0]["grams"] = 100000
        if scenario == "deleted_ingredient":
            answer["ingredients"].pop()
        if scenario == "changed_steps":
            answer["steps"] = ["Invented step"]
        if scenario == "extra_field":
            answer["label"] = "SAFE"
        if scenario == "bool_qty":
            answer["ingredients"][0]["qty"] = True
        if scenario == "fenced":
            return Turn(text="```json\n" + json.dumps(answer) + "\n```")
        return Turn(text=json.dumps(answer))
