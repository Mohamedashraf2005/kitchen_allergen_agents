"""Local UI and JSON API. Run python app.py from the checkout."""
import argparse
import os
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from agents.member4.pipeline_runner import KitchenAllergenPipeline
from agents.member_5.agents.recipe_normalizer import MAX_INPUT_CHARS

ROOT = Path(__file__).resolve().parent


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, value):
        html = isinstance(value, bytes)
        body = value if html else json.dumps(value, allow_nan=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", ("text/html" if html else "application/json") + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; "
                         "style-src 'unsafe-inline' https://fonts.googleapis.com; "
                         "font-src https://fonts.gstatic.com; img-src data:; connect-src 'self'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self.reply(200, (ROOT / "index.html").read_bytes())
        elif self.path == "/api/health":
            self.reply(200, {"mode": self.server.mode})
        else:
            self.reply(404, {"error": "Unknown path."})

    def do_POST(self):
        if self.path != "/api/run":
            return self.reply(404, {"error": "Unknown path."})
        hosts = {f"{h}:{self.server.server_port}" for h in ("127.0.0.1", "localhost")}
        host = self.headers.get("Host")
        if host not in hosts or self.headers.get("Origin") not in (None, "http://" + host):
            return self.reply(403, {"error": "Use the local workbench."})
        if self.headers.get_content_type() != "application/json":
            return self.reply(415, {"error": "Expected JSON."})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 200_000:
                return self.reply(413, {"error": "Invalid request size."})
            body = json.loads(self.rfile.read(length))
            recipe = body.get("recipe") if isinstance(body, dict) else None
            if not isinstance(recipe, str) or not recipe.strip() or len(recipe) > MAX_INPUT_CHARS:
                raise ValueError
            recipe.encode("utf-8")
        except (ValueError, RecursionError):
            return self.reply(400, {"error": "Send a recipe as text, up to 30,000 characters."})
        try:
            result = self.server.pipeline.run(recipe)
        except Exception as error:
            self.log_error("Pipeline failed (%s)", type(error).__name__)
            return self.reply(500, {"error": "Pipeline error. No draft is available. Check the server."})
        if self.server.mode == "groq":
            # The shared validator uses Gemini-prefixed diagnostics internally.
            result["normalizer_status"] = result["normalizer_status"].replace("GEMINI_", "GROQ_")
            for flag in result["flags"]:
                if flag["field"] == "gemini":
                    flag["field"] = "groq"
                    flag["code"] = flag["code"].replace("GEMINI_", "GROQ_")
        self.reply(200, result)


class GroqBackend:
    """Use Groq for the existing validated normalizer. Each run has its own history."""
    mode = "live_groq"

    def __init__(self):
        self.key = os.getenv("GROQ_API_KEY", "").strip()
        if not self.key:
            raise SystemExit("Set GROQ_API_KEY in this shell first.")
        self.model = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

    def start(self, system_prompt, tools, task):
        if [fn.__name__ for fn in tools] != ["normalize_ingredients"]:
            raise ValueError("Unsupported tool")
        return {"messages": [{"role": "system", "content": system_prompt},
                             {"role": "user", "content": task}], "done": False}

    def request(self, payload):
        import http.client
        connection = http.client.HTTPSConnection("api.groq.com", timeout=55)
        try:
            connection.request("POST", "/openai/v1/chat/completions",
                               body=json.dumps(payload, allow_nan=False).encode(),
                               headers={"Content-Type": "application/json",
                                        "Authorization": "Bearer " + self.key,
                                        "User-Agent": "KitchenAllergen/1.0"})
            response = connection.getresponse()
            if response.status != 200:
                print(f"Groq returned HTTP {response.status}. Check credentials, model and limits.")
                raise RuntimeError("Groq request failed")
            return json.loads(response.read(1_000_000))["choices"][0]["message"]
        finally:
            connection.close()

    def generate(self, session):
        from agents.member_5.agents.agent import ToolCall, Turn
        tool = {"type": "function", "function": {
            "name": "normalize_ingredients",
            "description": "Validate and normalize all source ingredients to grams.",
            "parameters": {"type": "object", "properties": {
                "ingredients_json": {"type": "string", "description": "Original ingredient array encoded as a JSON string."}},
                "required": ["ingredients_json"], "additionalProperties": False}}}
        payload = {"model": self.model, "messages": session["messages"], "temperature": 0,
                   "max_completion_tokens": 4096, "tools": [tool],
                   "tool_choice": "none" if session["done"] else "required"}
        message = self.request(payload)
        calls = message.get("tool_calls") or []
        if not calls:
            return Turn(text=message.get("content") or "")
        if len(calls) != 1 or session["done"]:
            raise ValueError("Unexpected tool call")
        call = calls[0]
        fn = call["function"]
        args = json.loads(fn["arguments"])
        if fn["name"] != "normalize_ingredients" or set(args) != {"ingredients_json"}:
            raise ValueError("Invalid tool arguments")
        session["messages"].append({"role": "assistant", "content": None, "tool_calls": calls})
        return Turn(calls=[ToolCall(fn["name"], args, call["id"])])

    def observe(self, session, turn, results):
        for call, result in zip(turn.calls, results):
            session["done"] = "result" in result
            content = result["result"] if session["done"] else json.dumps(result)
            session["messages"].append({"role": "tool", "tool_call_id": call.call_id, "content": content})


def create_server(port=8000, gemini=False, groq=False):
    if groq:
        from agents.member_5.agents.gemini_recipe_normalizer import GeminiRecipeNormalizer
        pipeline = KitchenAllergenPipeline(normalizer=GeminiRecipeNormalizer(GroqBackend()))
    elif gemini:
        from team_adapter import live_pipeline
        pipeline = live_pipeline()
    else:
        pipeline = KitchenAllergenPipeline()
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.pipeline = pipeline
    server.mode = "groq" if groq else "gemini" if gemini else "local"
    return server


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--groq", action="store_true", help="Send validated recipe fields to Groq")
    mode.add_argument("--gemini", action="store_true", help="Send validated recipe fields to Gemini")
    args = parser.parse_args()
    with create_server(args.port, args.gemini, args.groq) as server:
        print(f"Kitchen Allergen - http://127.0.0.1:{server.server_port} ({server.mode})", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
