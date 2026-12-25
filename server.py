"""Local-only HTTP interface for the real pipeline; offline mode is explicit."""
import argparse
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from uuid import uuid4
from scripts.trace import TraceRecorder
from team_adapter import create_pipeline, live_pipeline

ROOT = Path(__file__).resolve().parent

def make_server(pipeline, offline=False, port=8000, trace_path=None):
    mode = "mock_gemini" if offline else "live_gemini"
    trace_path = trace_path or ROOT / "results" / ("team_offline" if offline else "team_live") / "ui_trace.jsonl"

    class Handler(BaseHTTPRequestHandler):
        def reply(self, code, data, kind="application/json"):
            if kind == "application/json":
                data = json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", kind + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(data)

        def same_origin(self):
            return self.headers.get("Host") in (f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}") and self.headers.get("Origin") in (
                None, f"http://127.0.0.1:{self.server.server_port}", f"http://localhost:{self.server.server_port}")

        def do_GET(self):
            if not self.same_origin():
                return self.reply(403, {"error":"Local access only"})
            if self.path in ("/", "/index.html"):
                return self.reply(200, (ROOT/"index.html").read_bytes(), "text/html")
            if self.path == "/api/status":
                return self.reply(200, {"mode":mode,"scope":"FULL_FOUR_AGENT_PIPELINE"})
            return self.reply(404, {"error":"Not found"})

        def do_POST(self):
            if not self.same_origin():
                return self.reply(403, {"error":"Local access only"})
            if self.path != "/api/evaluate":
                return self.reply(404, {"error":"Not found"})
            try:
                length = int(self.headers.get("Content-Length", 0))
                if not 1 <= length <= 65536:
                    return self.reply(413, {"error":"Invalid request size"})
                if self.headers.get_content_type() != "application/json":
                    return self.reply(415, {"error":"Expected JSON"})
                body = json.loads(self.rfile.read(length))
                if not isinstance(body, dict) or not isinstance(body.get("recipe"), (dict, str)):
                    raise ValueError()
            except (ValueError, UnicodeError):
                return self.reply(400, {"error":"Supply a recipe as text or JSON"})
            try:
                run_id = uuid4().hex
                result = pipeline.run(body["recipe"], trace=TraceRecorder(trace_path, run_id))
                return self.reply(200, {"mode":mode,"run_id":run_id,"observation":result})
            except Exception:
                return self.reply(500, {"error":"Pipeline error. No label approved."})

    return HTTPServer(("127.0.0.1", port), Handler)

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--offline", action="store_true", help="Explicit test double; no live model call")
    args = p.parse_args()
    if args.offline:
        from tests.scripted_backend import ScriptedBackend
        pipeline = create_pipeline(ScriptedBackend("valid"))
        print("OFFLINE TEST MODE — no live Gemini requests")
    else:
        pipeline = live_pipeline(verbose=True)
        print("LIVE GEMINI MODE")
    with make_server(pipeline, args.offline, args.port) as server:
        print(f"Open http://127.0.0.1:{server.server_port}/ in your browser. Ctrl+C to stop.")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass

if __name__ == "__main__":
    main()
