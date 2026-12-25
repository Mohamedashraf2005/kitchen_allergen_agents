"""Local UI and JSON API. Run python app.py from the checkout."""
import argparse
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
                         "style-src 'unsafe-inline'; img-src data:; connect-src 'self'; frame-ancestors 'none'")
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
        self.reply(200, result)


def create_server(port=8000, gemini=False):
    if gemini:
        from team_adapter import live_pipeline
        pipeline = live_pipeline()
    else:
        pipeline = KitchenAllergenPipeline()
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.pipeline = pipeline
    server.mode = "gemini" if gemini else "local"
    return server


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--gemini", action="store_true", help="Send validated recipe fields to Gemini")
    args = parser.parse_args()
    with create_server(args.port, args.gemini) as server:
        print(f"Kitchen Allergen - http://127.0.0.1:{server.server_port} ({server.mode})", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
