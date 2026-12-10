"""Explicit orchestration in plain Python.

The control flow (ask or proceed, search or not, new note or revision) is
decided by code, not by a model. Models only do the language work inside the
sub-agents.
"""
from __future__ import annotations

from typing import Any, AsyncGenerator

from google.adk.agents import BaseAgent
from google.adk.agents.invocation_context import InvocationContext
from google.adk.events import Event, EventActions
from google.genai import types

from notesmith.assemble import (
    AI_DISCLOSURE,
    TITLE_MAX,
    assemble_note,
    extract_dropped,
    render_final_text,
)
from notesmith.tools.format_check import count_chars
from notesmith.brief import (
    apply_research,
    assess_brief,
    build_brief,
    build_question,
    collect_source_text,
    default_undecided_to_vague,
    length_hint,
    render_brief_text,
)
from notesmith.tools.fact_check import coerce_brief
from notesmith.tools.review import build_final_output, coerce_note, run_checks
from notesmith.voice import EMPTY_TEXT, load_voice_samples

MAX_CLARIFY_ROUNDS = 2  # how many times we answer the user's own questions before moving on


def latest_user_text(events: list[Any]) -> str:
    for event in reversed(events):
        if getattr(event, "author", None) != "user":
            continue
        parts = getattr(getattr(event, "content", None), "parts", None) or []
        text = "".join(p.text for p in parts if getattr(p, "text", None))
        if text:
            return text
    return ""


def _state_event(author: str, delta: dict[str, Any]) -> Event:
    return Event(author=author, actions=EventActions(state_delta=delta))


def _message_event(author: str, text: str) -> Event:
    return Event(
        author=author,
        content=types.Content(role="model", parts=[types.Part(text=text)]),
    )


class AssemblerAgent(BaseAgent):
    """Combines the parallel drafts into one note. No model call."""

    async def _run_async_impl(
        self, ctx: InvocationContext
    ) -> AsyncGenerator[Event, None]:
        state = ctx.session.state
        meta = coerce_brief(state.get("meta_draft"))
        note, cover_text = assemble_note(state.get("copy_draft", ""), meta)
        yield _state_event(self.name, {"note": note, "cover_text": cover_text})


class FinalizerAgent(BaseAgent):
    """Runs the checks one last time and builds the message for the user."""

    async def _run_async_impl(
        self, ctx: InvocationContext
    ) -> AsyncGenerator[Event, None]:
        state = ctx.session.state
        note = coerce_note(state.get("note"))
        brief = coerce_brief(state.get("brief"))
        report = run_checks(note, brief)
        output = build_final_output(note, report, exhausted=not report["passed"])
        notices: list[str] = []
        if state.get("voice_samples") == EMPTY_TEXT:
            notices.append(
                "没有找到风格样本(notesmith/config/voice_samples/),"
                "这篇没有参考你以前的写法。"
            )
        # Show the choices the pipeline made, on the first draft only: the other
        # title candidates and what the strategist left out. Later turns are revisions.
        alt_titles: list[str] = []
        dropped: list[str] = []
        if not state.get("final_note"):
            meta = coerce_brief(state.get("meta_draft"))
            for t in meta.get("titles", []):
                t = str(t).strip()
                if t and t != note["title"] and t not in alt_titles and count_chars(t) <= TITLE_MAX:
                    alt_titles.append(t)
            dropped = extract_dropped(str(state.get("pillars") or ""))
        final = {
            **output,
            "alt_titles": alt_titles,
            "dropped": dropped,
            "cover_text": str(state.get("cover_text") or ""),
            "ai_disclosure_note": AI_DISCLOSURE,
            "reply_to_user": str(state.get("pending_reply") or ""),
            "notices": notices,
        }
        yield _state_event(
            self.name,
            {"final_note": final, "check_report": report, "pending_reply": ""},
        )
        yield _message_event(self.name, render_final_text(final))


class NotesmithOrchestrator(BaseAgent):
    """Root agent. Sub-agents are looked up by name."""

    async def _call(
        self, name: str, ctx: InvocationContext
    ) -> AsyncGenerator[Event, None]:
        agent = self.find_sub_agent(name)
        if agent is None:
            raise ValueError(f"Sub-agent {name} not found")
        async for event in agent.run_async(ctx):
            yield event

    async def _run_async_impl(
        self, ctx: InvocationContext
    ) -> AsyncGenerator[Event, None]:
        state = ctx.session.state
        events = ctx.session.events
        user_text = latest_user_text(events)
        source_text = collect_source_text(events)

        if state.get("final_note"):
            async for event in self._revise(ctx, user_text, source_text):
                yield event
            return

        async for event in self._call("IntakeAgent", ctx):
            yield event
        intake = coerce_brief(state.get("intake"))
        reply = str(intake.get("reply_to_user") or "").strip()
        rounds = int(state.get("clarify_rounds") or 0)
        brief = build_brief(intake, source_text)
        assessment = assess_brief(brief, bool(state.get("asked_optional")))

        # The user asked us something (for example "which data do you want?"). Answer
        # it and ask again about what is still open, instead of silently moving on.
        if (
            reply
            and rounds < MAX_CLARIFY_ROUNDS
            and assessment["ready"]
            and assessment["undecided_optional"]
        ):
            assessment = {**assessment, "ready": False, "ask_optional": True, "again": True}

        if not assessment["ready"]:
            asked = bool(state.get("asked_optional")) or assessment["ask_optional"]
            delta: dict[str, Any] = {"brief": brief, "asked_optional": asked}
            if reply:
                delta["clarify_rounds"] = rounds + 1
            yield _state_event(self.name, delta)
            question = build_question(assessment)
            yield _message_event(
                self.name, f"{reply}\n\n{question}" if reply else question
            )
            return

        brief = default_undecided_to_vague(brief)
        requested = [n for n, f in brief["fields"].items() if f["status"] == "search_requested"]
        if requested:
            yield _state_event(self.name, {
                "brief_text": render_brief_text(brief),
                "research_request": "、".join(requested),
            })
            async for event in self._call("ResearchAgent", ctx):
                yield event
            research = coerce_brief(state.get("research"))
            brief = apply_research(brief, {str(k): str(v) for k, v in research.items()})

        yield _state_event(self.name, {
            "brief": brief,
            "brief_text": render_brief_text(brief),
            "source_text": source_text,
            "voice_samples": load_voice_samples(brief["note_type"]),
            "length_hint": length_hint(brief["note_type"]),
            "user_feedback": "",
            "critique": "",
            "pending_reply": reply,
        })
        for name in ("StrategistAgent", "Writers", "Assembler", "ReviewLoop", "Finalizer"):
            async for event in self._call(name, ctx):
                yield event

    async def _revise(
        self, ctx: InvocationContext, user_text: str, source_text: str
    ) -> AsyncGenerator[Event, None]:
        """A note already exists: apply the user's feedback, then review again."""
        state = ctx.session.state
        brief = coerce_brief(state.get("brief"))
        brief["source_text"] = source_text
        previous = state.get("final_note") or {}
        yield _state_event(self.name, {
            "brief": brief,
            "source_text": source_text,
            "user_feedback": user_text,
            "length_hint": length_hint(brief.get("note_type", "")),
            "critique": "\n".join(previous.get("unresolved_issues", [])),
            "pending_reply": "",
        })
        for name in ("RevisionReviserAgent", "ReviewLoop", "Finalizer"):
            async for event in self._call(name, ctx):
                yield event
