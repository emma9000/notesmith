"""Pure helpers that turn the intake result into a brief and decide what to ask.

Field status values:
    provided          the user gave the content
    searched          filled from public information (set after the research step)
    vague             keep it approximate, no specific numbers allowed
    omitted           do not mention it
    search_requested  the user asked for a public-information lookup
    missing           not mentioned at all (undecided)
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

NOTE_TYPES_PATH = Path(__file__).resolve().parent / "config" / "note_types.json"
DEFAULT_NOTE_TYPE = "经验"


def load_note_types(path: Path | str | None = None) -> dict[str, dict[str, Any]]:
    with open(Path(path) if path else NOTE_TYPES_PATH, encoding="utf-8") as f:
        return json.load(f)["note_types"]


def _with_hint(name: str, spec: dict[str, Any]) -> str:
    hint = spec.get("hints", {}).get(name)
    return f"{name}({hint})" if hint else name


def describe_note_types(note_types: dict[str, dict[str, Any]] | None = None) -> str:
    """Human-readable table for the intake prompt, with a hint for every field."""
    note_types = note_types or load_note_types()
    lines = []
    for name, spec in note_types.items():
        required = "、".join(_with_hint(n, spec) for n in spec["required"])
        optional = "、".join(_with_hint(n, spec) for n in spec["optional"])
        lines.append(f"- {name}:必填 {required};可选 {optional}")
    return "\n".join(lines)


def length_hint(note_type: str, note_types: dict[str, dict[str, Any]] | None = None) -> str:
    """Target body length for the prompts, for example "450 到 650"."""
    note_types = note_types or load_note_types()
    low, high = note_types.get(note_type, note_types[DEFAULT_NOTE_TYPE]).get(
        "target_chars", [400, 700]
    )
    return f"{low} 到 {high}"


def build_brief(
    intake: dict[str, Any],
    source_text: str,
    note_types: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Normalise the intake output into a brief with every field of the note type present."""
    note_types = note_types or load_note_types()
    note_type = intake.get("note_type")
    if note_type not in note_types:
        note_type = DEFAULT_NOTE_TYPE
    spec = note_types[note_type]

    given = {f.get("name"): f for f in intake.get("fields", []) if isinstance(f, dict)}
    fields: dict[str, dict[str, str]] = {}
    for name in spec["required"] + spec["optional"]:
        item = given.get(name, {})
        status = item.get("status", "missing")
        value = str(item.get("value") or "")
        if status == "provided" and not value.strip():
            status = "missing"
        if status != "provided":
            value = ""
        fields[name] = {"value": value, "status": status}

    return {
        "note_type": note_type,
        "topic": str(intake.get("topic") or ""),
        "source_text": source_text,
        "fields": fields,
    }


def assess_brief(brief: dict[str, Any], asked_optional: bool) -> dict[str, Any]:
    """Decide whether we can proceed.

    Required fields must be provided. Optional fields that are still undecided
    are asked about once; after that they default to vague.
    """
    spec = load_note_types()[brief["note_type"]]
    fields = brief["fields"]
    missing_required = [n for n in spec["required"] if fields[n]["status"] != "provided"]
    undecided_optional = [n for n in spec["optional"] if fields[n]["status"] == "missing"]
    ask_optional = bool(undecided_optional) and not asked_optional
    return {
        "note_type": brief["note_type"],
        "ready": not missing_required and not ask_optional,
        "missing_required": missing_required,
        "undecided_optional": undecided_optional,
        "ask_optional": ask_optional,
    }


def default_undecided_to_vague(brief: dict[str, Any]) -> dict[str, Any]:
    for field in brief["fields"].values():
        if field["status"] == "missing":
            field["status"] = "vague"
    return brief


def build_question(assessment: dict[str, Any]) -> str:
    """Message asking the user for what is missing. Generated in code, not by the model.

    Every field comes with a short hint, so it is clear what kind of answer helps.
    Set assessment["again"] to True when this is a follow-up after a clarification.
    """
    hints = load_note_types().get(assessment.get("note_type", ""), {}).get("hints", {})

    def bullets(names: list[str]) -> str:
        return "\n".join(
            f"· {n}:{hints[n]}" if n in hints else f"· {n}" for n in names
        )

    parts: list[str] = []
    if assessment["missing_required"]:
        names = assessment["missing_required"]
        parts.append(
            "这几项是写这篇笔记必须有的,补上我才能往下写:"
            + "、".join(names)
            + "\n"
            + bullets(names)
        )
    if assessment["ask_optional"]:
        names = assessment["undecided_optional"]
        intro = (
            "还剩下面这几项,不补也能写:"
            if assessment.get("again")
            else "素材我先看完了,写之前还想跟你确认几项。下面这些你没提,不补也能写:"
        )
        parts.append(
            intro
            + "\n"
            + bullets(names)
            + "\n你可以直接补充内容;想让我去查公开信息就回「帮我查」;"
            "只想大概带过就回「模糊带过」;不想写就回「不写」。"
            "都不想管的话回「你看着办」,我按模糊带过处理。"
        )
    return "\n\n".join(parts)


def apply_research(brief: dict[str, Any], research: dict[str, str]) -> dict[str, Any]:
    """Fill search_requested fields from research results; empty results become vague."""
    for name, field in brief["fields"].items():
        if field["status"] != "search_requested":
            continue
        found = str(research.get(name) or "").strip()
        if found:
            field["value"], field["status"] = found, "searched"
        else:
            field["status"] = "vague"
    return brief


def render_brief_text(brief: dict[str, Any]) -> str:
    """Brief as readable text for prompts, with the status of every field."""
    labels = {
        "provided": "用户提供",
        "searched": "公开检索,发布前需核实",
        "vague": "模糊带过,不写具体数字",
        "omitted": "不写",
    }
    lines = [f"笔记类型:{brief['note_type']}", f"选题:{brief['topic']}"]
    for name, field in brief["fields"].items():
        label = labels.get(field["status"], field["status"])
        value = field["value"] or "(无)"
        lines.append(f"- {name}:{value} [{label}]")
    return "\n".join(lines)


def collect_source_text(events: list[Any]) -> str:
    """All user messages in the session, joined. This is the user's own material."""
    texts: list[str] = []
    for event in events:
        if getattr(event, "author", None) != "user":
            continue
        content = getattr(event, "content", None)
        for part in getattr(content, "parts", None) or []:
            text = getattr(part, "text", None)
            if text:
                texts.append(text)
    return "\n".join(texts)
