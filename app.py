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
        if self.server.mode == "groq" and result["status"] == "HALTED":
            if any(f["field"] == "groq" for f in result["flags"]):
                result["halt_reason"] = "Groq normalization could not be verified. No downstream agents ran."
        self.reply(200, result)


DEFAULT_GROQ_MODEL = "openai/gpt-oss-120b"


class GroqBackend:
    """One instance per normalization. Only allowlisted diagnostics leave this adapter."""
    mode = "live_groq"

    def __init__(self, model):
        self.key = os.environ["GROQ_API_KEY"].strip()
        self.model = model
        self.error = None

    def fail(self, code, hint, http_status=None):
        self.error = {"code": "GROQ_" + code, "hint": hint}
        if http_status is not None:
            self.error["http_status"] = http_status
        raise RuntimeError(code) from None

    def http_failure(self, status, body, retry):
        # Never print or forward a provider message, failed generation or raw response.
        try:
            code = json.loads(body)["error"]["code"]
        except (ValueError, KeyError, TypeError):
            code = None
        if code in ("model_decommissioned", "model_not_found", "model_not_available") or status == 404:
            self.fail("MODEL_UNAVAILABLE", "Check model access. Set GROQ_MODEL to openai/gpt-oss-120b or openai/gpt-oss-20b and restart.", status)
        if status == 401:
            self.fail("AUTH", "Check GROQ_API_KEY in the shell that starts Python, then restart the server.", status)
        if status == 403:
            self.fail("ACCESS", "Check the Groq project permissions and access to this model.", status)
        if status == 429:
            hint = "Check your Groq rate limits and quota. Wait before retrying."
            if retry and retry.isdecimal() and len(retry) <= 7:
                hint = f"Wait at least {retry} seconds before retrying. Check your Groq quota."
            self.fail("RATE_LIMIT", hint, status)
        if code == "tool_use_failed":
            self.fail("TOOL_FAILED", "Groq rejected the generated function call. Retry with a short example or another tool-capable model.", status)
        if status == 413:
            self.fail("SIZE", "Try fewer ingredients or a shorter recipe.", status)
        if status >= 500:
            self.fail("SERVICE", "The provider is temporarily unavailable. Try again later.", status)
        self.fail("REQUEST", "Groq rejected the request. Check the model and its support for tool calling.", status)

    def start(self, system_prompt, tools, task):
        if [fn.__name__ for fn in tools] != ["normalize_ingredients"]:
            self.fail("TOOL_CONFIG", "Expected the normalize_ingredients tool.")
        # The wire format is a typed array. Only the local Python tool needs a JSON string.
        prompt = system_prompt.replace("ingredients_json containing a JSON array",
                                       "ingredients containing a JSON array")
        prompt += "\nCopy qty as a string in tool arguments. In the final JSON, copy the tool's numeric qty and grams exactly."
        return {"messages": [{"role": "system", "content": prompt},
                             {"role": "user", "content": task}], "done": False}

    def request(self, payload):
        import http.client
        import socket
        import ssl
        connection = http.client.HTTPSConnection("api.groq.com", timeout=55)
        try:
            connection.request("POST", "/openai/v1/chat/completions",
                               body=json.dumps(payload, allow_nan=False).encode(),
                               headers={"Content-Type": "application/json",
                                        "Authorization": "Bearer " + self.key,
                                        "User-Agent": "KitchenAllergen/1.1"})
            response = connection.getresponse()
            body = response.read(1_000_000)
            if response.status != 200:
                self.http_failure(response.status, body, response.getheader("Retry-After"))
            choice = json.loads(body)["choices"][0]
            if choice.get("finish_reason") == "length":
                self.fail("TRUNCATED", "The model response was cut short. Try a shorter recipe.")
            return choice["message"]
        except ssl.SSLError:
            self.fail("TLS", "Check the system clock, certificate trust and network connection.")
        except socket.gaierror:
            self.fail("DNS", "Could not resolve api.groq.com. Check DNS and connectivity.")
        except TimeoutError:
            self.fail("TIMEOUT", "Groq timed out. Check connectivity and retry later.")
        except (OSError, http.client.HTTPException):
            self.fail("NETWORK", "Could not connect to api.groq.com. Check network or proxy settings.")
        except (ValueError, IndexError, KeyError, TypeError, AttributeError):
            self.fail("RESPONSE", "The provider returned an unexpected response.")
        finally:
            connection.close()

    def generate(self, session):
        from agents.member_5.agents.agent import ToolCall, Turn
        item = {"type": "object", "additionalProperties": False,
                "properties": {k: {"type": "string"} for k in ("name", "qty", "unit")},
                "required": ["name", "qty", "unit"]}
        tool = {"type": "function", "function": {
            "name": "normalize_ingredients",
            "description": "Convert the complete original ingredient list to grams.",
            "parameters": {"type": "object", "properties": {
                "ingredients": {"type": "array", "items": item}},
                "required": ["ingredients"], "additionalProperties": False}}}
        payload = {"model": self.model, "messages": session["messages"], "temperature": 0,
                   "max_completion_tokens": 4096, "tools": [tool],
                   "tool_choice": "none" if session["done"] else "required"}
        if self.model in ("openai/gpt-oss-120b", "openai/gpt-oss-20b"):
            payload["reasoning_effort"] = "low"
        message = self.request(payload)
        try:
            calls = message.get("tool_calls") or []
            if not calls:
                return Turn(text=message.get("content") or "")
            if len(calls) != 1 or session["done"]:
                raise ValueError
            call = calls[0]
            fn = call["function"]
            args = json.loads(fn["arguments"])
            if (fn["name"] != "normalize_ingredients" or set(args) != {"ingredients"}
                    or not isinstance(args["ingredients"], list) or not call["id"]):
                raise ValueError
            encoded = json.dumps(args["ingredients"], ensure_ascii=False, allow_nan=False)
            session["messages"].append({"role": "assistant", "content": None, "tool_calls": calls})
            return Turn(calls=[ToolCall(fn["name"], {"ingredients_json": encoded}, call["id"])])
        except (ValueError, IndexError, TypeError, KeyError, AttributeError):
            self.fail("TOOL_FORMAT", "Invalid function arguments. Try a short example or another tool-capable model.")

    def observe(self, session, turn, results):
        for call, result in zip(turn.calls, results):
            session["done"] = "result" in result
            content = result["result"] if session["done"] else json.dumps(result)
            session["messages"].append({"role": "tool", "tool_call_id": call.call_id, "content": content})


class GroqNormalizer:
    """Keep the original preflight, tool budgets and independent result checks."""
    def __init__(self):
        key = os.getenv("GROQ_API_KEY", "").strip()
        if not key or not key.isascii() or not key.isprintable() or " " in key or key.startswith(("'", '"')):
            raise SystemExit("Set GROQ_API_KEY to the unquoted key in this PowerShell session.")
        self.model = os.getenv("GROQ_MODEL", "").strip() or DEFAULT_GROQ_MODEL
        if self.model.startswith("gsk_") or key in self.model:
            raise SystemExit("GROQ_MODEL must be a model ID. Keep credentials in GROQ_API_KEY only.")

    def run(self, raw):
        from agents.member_5.agents.gemini_recipe_normalizer import GeminiRecipeNormalizer
        backend = GroqBackend(self.model)
        result = GeminiRecipeNormalizer(backend).run(raw)
        result["status"] = result["status"].replace("GEMINI_", "GROQ_")
        meta = result["llm"]
        for flag in result["flags"]:
            if flag["field"] != "gemini":
                continue
            flag["field"] = "groq"
            flag["code"] = flag["code"].replace("GEMINI_", "GROQ_")
            if backend.error:
                flag.update(backend.error)
            else:
                flag["hint"] = "The model output could not be verified. Check the run log and retry with a short example."
            meta["status"] = flag["code"]
            if "http_status" in flag:
                meta["http_status"] = flag["http_status"]
            print(diagnostic(flag), flush=True)
        return result


def diagnostic(flag):
    http = f" (HTTP {flag['http_status']})" if flag.get("http_status") else ""
    return f"{flag['code']}{http} - {flag['hint']}"


def check_groq():
    normalizer = GroqNormalizer()
    print("Checking Groq with a built-in rice and soy sauce sample:", normalizer.model)
    result = KitchenAllergenPipeline(normalizer=normalizer).run(
        "Recipe: Soy rice\nIngredients:\n0.25 kg rice\n20 g soy sauce\nSteps:\nMix with soy sauce")
    print(json.dumps(result["llm"], indent=2))
    if result["llm"]["status"] != "VERIFIED" or not result["writer_called"]:
        return 1
    print(result["label"]["allergen_statement"])
    return 0


def create_server(port=8000, gemini=False, groq=False):
    if groq:
        pipeline = KitchenAllergenPipeline(normalizer=GroqNormalizer())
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
    mode.add_argument("--check-groq", action="store_true", help="Run a live, built-in sample and exit")
    args = parser.parse_args()
    if args.check_groq:
        raise SystemExit(check_groq())
    with create_server(args.port, args.gemini, args.groq) as server:
        print(f"Kitchen Allergen - http://127.0.0.1:{server.server_port} ({server.mode})", flush=True)
        if args.groq:
            print("Groq model:", server.pipeline.normalizer.model, flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
