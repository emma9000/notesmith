"""Review step helpers: combined checks, the loop exit tool, and user-facing messages.

`exit_loop` re-runs the deterministic checks in code, so the loop can only end
early when the note really passes. If the loop runs out of rounds instead,
`build_final_output` turns the last report into concrete instructions for the user.

State keys used: "note" (dict or JSON string with title, body, hashtags),
"brief" (see fact_check.py) and "check_report" (written here).
"""
from __future__ import annotations

import json
import re
from typing import Any

from google.adk.tools import ToolContext

from notesmith.tools.fact_check import check_facts, coerce_brief
from notesmith.tools.format_check import check_note

RERUN_PHRASE = "再跑一轮"

WARNING_LABELS = {
    "absolute": "绝对化用语",
    "off_platform": "站外引流",
    "engagement": "诱导互动",
    "medical": "医疗功效",
    "false_ad": "夸大宣传",
    "crypto_finance": "加密货币或金融相关(平台对非法金融活动审核严,求职经历类内容建议换成中性说法)",
}


def coerce_note(value: Any) -> dict[str, Any]:
    """Accept a dict or a JSON string (optionally fenced). Hashtags may be a string."""
    note: dict[str, Any] = {}
    if isinstance(value, dict):
        note = dict(value)
    elif isinstance(value, str) and value.strip():
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", value.strip())
        try:
            parsed = json.loads(text)
            if isinstance(parsed, dict):
                note = parsed
        except json.JSONDecodeError:
            note = {}

    tags = note.get("hashtags", [])
    if isinstance(tags, str):
        tags = [t for t in re.split(r"[\s#]+", tags) if t]
    note["hashtags"] = [str(t) for t in (tags or [])]
    note["title"] = str(note.get("title") or "")
    note["body"] = str(note.get("body") or "")
    return note


def run_checks(note: dict[str, Any], brief: dict[str, Any]) -> dict[str, Any]:
    """Run format and fact checks and merge them into one report."""
    fmt = check_note(note["title"], note["body"], note["hashtags"])
    facts = check_facts(note["title"], note["body"], brief)
    return {
        "passed": fmt["passed"] and facts["passed"],
        "format": fmt,
        "facts": facts,
        "warnings": fmt["warnings"],
        "needs_verification": facts["needs_verification"],
    }


def _violation_lines(report: dict[str, Any]) -> list[str]:
    lines = [v["message"] for v in report["format"]["violations"]]
    lines += [v["message"] for v in report["facts"]["violations"]]
    return lines


def build_user_message(report: dict[str, Any], exhausted: bool) -> str:
    """Plain-language message for the user. `exhausted` means the loop ran out of rounds."""
    parts: list[str] = []
    if report["passed"]:
        parts.append("已通过格式和事实检查。")
    else:
        issues = _violation_lines(report)
        if exhausted:
            parts.append(f"已用完修改轮数,仍有 {len(issues)} 项未解决:")
        else:
            parts.append(f"还有 {len(issues)} 项需要修改:")
        parts += [f"{i}. {line}" for i, line in enumerate(issues, 1)]
        if exhausted:
            parts.append(
                f"你可以手动调整上面的内容,或者回复「{RERUN_PHRASE}」,"
                "我再尝试一轮修改(最多 3 次)。"
            )

    if report["needs_verification"]:
        parts.append("以下信息来自公开检索,发布前请核实:")
        parts += [f"- {item['message']}" for item in report["needs_verification"]]

    if report["warnings"]:
        by_category: dict[str, set[str]] = {}
        for w in report["warnings"]:
            by_category.setdefault(w.get("category", ""), set()).add(w["match"])
        parts.append("平台敏感词提示(仅供参考,不影响通过):")
        for category, words in by_category.items():
            label = WARNING_LABELS.get(category, category or "其他")
            parts.append(f"- {label}:" + "、".join(f"「{w}」" for w in sorted(words)))
    return "\n".join(parts)


def build_final_output(
    note: dict[str, Any], report: dict[str, Any], exhausted: bool
) -> dict[str, Any]:
    """Final payload: the best note so far plus anything still unresolved."""
    unresolved = [] if report["passed"] else _violation_lines(report)
    return {
        "note": note,
        "unresolved_issues": unresolved,
        "needs_verification": report["needs_verification"],
        "warnings": report["warnings"],
        "message": build_user_message(report, exhausted=exhausted),
    }


def exit_loop(tool_context: ToolContext) -> dict:
    """Finish the review loop, but only if the note passes all deterministic checks.

    Call this when the note is ready. It re-runs the format and fact checks on
    the current note in session state. If everything passes, the loop ends.
    If not, it returns the problems and the loop continues.

    Returns:
        A dict with `status` ("approved" or "rejected") and a `message`.
    """
    state = tool_context.state
    note = coerce_note(state.get("note"))
    brief = coerce_brief(state.get("brief"))
    report = run_checks(note, brief)
    state["check_report"] = report

    if report["passed"]:
        tool_context.actions.escalate = True
        return {"status": "approved", "message": build_user_message(report, False)}
    return {"status": "rejected", "message": build_user_message(report, False)}
