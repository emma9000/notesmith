"""A scripted model so the whole pipeline can run without a network or a key."""
from __future__ import annotations

import json
import re
from typing import Any, Callable

from google.adk.models._capabilities import LlmCapabilities
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.adk.runners import InMemoryRunner
from google.genai import types

from notesmith.agent import build_root_agent

Handler = Callable[[str, Any], "str | list[types.Part]"]


def system_text(llm_request) -> str:
    si = llm_request.config.system_instruction
    if isinstance(si, str):
        return si
    parts = getattr(si, "parts", None) or []
    return "\n".join(p.text for p in parts if getattr(p, "text", None))


def agent_name(llm_request) -> str:
    m = re.search(r'Your internal name is "(\w+)"', system_text(llm_request))
    return m.group(1) if m else "unknown"


def function_responses(llm_request) -> list[Any]:
    found = []
    for content in llm_request.contents or []:
        for part in content.parts or []:
            if getattr(part, "function_response", None):
                found.append(part.function_response)
    return found


class ScriptedLlm(BaseLlm):
    model: str = "gemini-scripted"
    handler: Any = None
    log: list = []

    @property
    def capabilities(self) -> LlmCapabilities:
        return LlmCapabilities(output_schema_and_tools=False)

    async def generate_content_async(self, llm_request, stream: bool = False):
        name = agent_name(llm_request)
        self.log.append((name, system_text(llm_request)))
        result = self.handler(name, llm_request)
        if isinstance(result, str):
            parts = [types.Part(text=result)]
        else:
            parts = result
        yield LlmResponse(content=types.Content(role="model", parts=parts))


def call(name: str, **args) -> list[types.Part]:
    return [types.Part(function_call=types.FunctionCall(name=name, args=args))]


def j(obj) -> str:
    return json.dumps(obj, ensure_ascii=False)


async def run_turns(handler: Handler, messages: list[str]):
    """Run the root agent for each message in one session. Returns (events, state, log)."""
    llm = ScriptedLlm(handler=handler, log=[])
    runner = InMemoryRunner(agent=build_root_agent(llm), app_name="t")
    session = await runner.session_service.create_session(app_name="t", user_id="u")
    all_events = []
    for text in messages:
        msg = types.Content(role="user", parts=[types.Part(text=text)])
        turn = []
        async for ev in runner.run_async(user_id="u", session_id=session.id, new_message=msg):
            turn.append(ev)
        all_events.append(turn)
    final = await runner.session_service.get_session(
        app_name="t", user_id="u", session_id=session.id
    )
    return all_events, final.state, llm.log


def texts(events) -> list[str]:
    out = []
    for ev in events:
        for p in (ev.content.parts if ev.content and ev.content.parts else []):
            if getattr(p, "text", None):
                out.append(p.text)
    return out
