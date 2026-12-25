"""Bounded manual function-calling loop, adapted from Sections 2–4.

Google Gen AI is imported only when constructing the live backend. The Agent
itself can be unit-tested offline with explicit scripted responses.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any
import json

DEFAULT_MODEL = "gemini-3.5-flash-lite"  # Section 2 example; configurable.
MAX_TOOL_OUTPUT = 16_000
MAX_FINAL_OUTPUT = 24_000


@dataclass
class ToolCall:
    name: str
    args: dict
    call_id: str | None = None


@dataclass
class Turn:
    text: str = ""
    calls: list[ToolCall] = field(default_factory=list)
    native: Any = None


@dataclass
class AgentResult:
    status: str
    text: str
    model_calls: int
    tool_calls: int
    successful_tools: list[str] = field(default_factory=list)


class GoogleGeminiBackend:
    """Live SDK adapter. A fresh conversation is created for each recipe."""
    mode = "live_gemini"

    def __init__(self, api_key: str, model: str = DEFAULT_MODEL):
        if not api_key:
            raise ValueError("A Gemini API key is required for live mode.")
        from google import genai
        from google.genai import types
        self.types = types
        self.client = genai.Client(api_key=api_key,
                                   http_options=types.HttpOptions(
                                       timeout=60_000,
                                       retry_options=types.HttpRetryOptions(attempts=1)))
        self.model = model

    def start(self, system_prompt, tools, task):
        t = self.types
        config = t.GenerateContentConfig(
            system_instruction=system_prompt,
            tools=list(tools),
            automatic_function_calling=t.AutomaticFunctionCallingConfig(disable=True),
            temperature=0,
            max_output_tokens=4096,
        )
        return {"config": config, "contents": [
            t.Content(role="user", parts=[t.Part(text=task)])
        ]}

    def generate(self, session):
        response = self.client.models.generate_content(
            model=self.model, contents=session["contents"], config=session["config"])
        candidates = response.candidates or []
        if not candidates or candidates[0].content is None:
            raise RuntimeError("Gemini returned no candidate")
        content = candidates[0].content
        # Keep the actual model content, including thought signatures, exactly.
        session["contents"].append(content)
        calls = [
            ToolCall(c.name or "", dict(c.args or {}), getattr(c, "id", None))
            for c in (response.function_calls or [])
        ]
        return Turn(text=(response.text or "") if not calls else "", calls=calls, native=content)

    def observe(self, session, turn, results):
        t = self.types
        parts = []
        for call, result in zip(turn.calls, results):
            arguments = {"name": call.name, "response": result}
            if call.call_id is not None:
                arguments["id"] = call.call_id
            parts.append(t.Part(function_response=t.FunctionResponse(**arguments)))
        session["contents"].append(t.Content(role="user", parts=parts))


class Agent:
    """One role + tools + current-run history + bounded tool loop.

    The live model chooses which function to call. Python validates and executes
    only allowlisted functions; the model sees observations in the next turn.
    """
    def __init__(self, name, system_prompt, tools=None, max_steps=4,
                 max_tool_calls=3, backend=None, verbose=False):
        if not 1 <= max_steps <= 12 or not 1 <= max_tool_calls <= 20:
            raise ValueError("Invalid agent budget")
        self.name = name
        self.system_prompt = system_prompt
        self.tools = {f.__name__: f for f in (tools or [])}
        self.max_steps = max_steps
        self.max_tool_calls = max_tool_calls
        self.backend = backend
        self.verbose = verbose

    def run(self, task, trace=None) -> AgentResult:
        model_calls, tool_calls = 0, 0
        successful = []
        seen = set()

        def log(stage, status, **metadata):
            if trace is not None:
                trace.emit(stage, status, agent=self.name, **metadata)
            if self.verbose:
                print(f"[{self.name}] {stage}: {status}", metadata)

        def finish(status, text=""):
            log("GeminiAgent", status, model_calls=model_calls, tool_calls=tool_calls)
            return AgentResult(status, text, model_calls, tool_calls, successful)

        if self.backend is None:
            return finish("NO_BACKEND")
        try:
            session = self.backend.start(self.system_prompt, self.tools.values(), task)
            for step in range(1, self.max_steps + 1):
                model_calls += 1
                log("GeminiAgent", "MODEL_REQUEST", step=step)
                turn = self.backend.generate(session)
                if not turn.calls:
                    if not isinstance(turn.text, str) or not turn.text.strip():
                        return finish("EMPTY_RESPONSE")
                    if len(turn.text) > MAX_FINAL_OUTPUT:
                        return finish("RESPONSE_TOO_LONG")
                    return finish("FINAL_RESPONSE", turn.text)
                if tool_calls + len(turn.calls) > self.max_tool_calls:
                    return finish("TOOL_BUDGET_EXCEEDED")
                observations = []
                for call in turn.calls:
                    tool_calls += 1
                    fn = self.tools.get(call.name)
                    # Never log raw user/model arguments or invented tool names.
                    known_name = call.name if fn else "UNKNOWN"
                    try:
                        args_json = json.dumps(call.args, sort_keys=True, allow_nan=False)
                        if len(args_json) > MAX_TOOL_OUTPUT:
                            raise ValueError("Arguments too long")
                        key = (call.name, args_json)
                        if fn is None:
                            raise ValueError("Unknown tool")
                        if key in seen:
                            raise ValueError("Repeated tool call")
                        seen.add(key)
                        result = fn(**call.args)
                        encoded = json.dumps(result, ensure_ascii=False, allow_nan=False)
                        if len(encoded) > MAX_TOOL_OUTPUT:
                            raise ValueError("Tool output too long")
                        observations.append({"result": result})
                        successful.append(call.name)
                        log("GeminiTool", "SUCCESS", tool=known_name, step=step)
                    except Exception as exc:
                        # Return a controlled error observation; do not leak raw input.
                        observations.append({"error": "Tool arguments or call rejected. Use the exact source fields."})
                        log("GeminiTool", "REJECTED", tool=known_name, step=step,
                            error_type=type(exc).__name__)
                self.backend.observe(session, turn, observations)
            return finish("STEP_BUDGET_EXCEEDED")
        except Exception as exc:
            # No API key, payload, or exception message in logs.
            log("GeminiAgent", "BACKEND_ERROR", error_type=type(exc).__name__,
                http_code=getattr(exc, "code", None) if isinstance(getattr(exc, "code", None), int) else None)
            return finish("MODEL_ERROR")
