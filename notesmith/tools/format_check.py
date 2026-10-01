"""Deterministic format checks for a Xiaohongshu note.

No LLM calls and no network access. Hard rules (length) decide `passed`.
Soft word lists only produce warnings, because they come from third-party
sources rather than official platform rules.

Counting assumptions (verify against the app's own counter):
- one Unicode code point = one character
- emoji variation selector (U+FE0F) and zero width joiner (U+200D) are not counted
- newlines count as one character
- hashtags are rendered as "#tag", joined by a single space, and added to the body length
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

DEFAULT_RULES_PATH = Path(__file__).resolve().parent.parent / "config" / "platform_rules.json"

_INVISIBLE = {"️", "‍"}


def load_rules(path: Path | str | None = None) -> dict[str, Any]:
    """Load platform rules from JSON. Defaults to config/platform_rules.json."""
    rules_path = Path(path) if path else DEFAULT_RULES_PATH
    with open(rules_path, encoding="utf-8") as f:
        return json.load(f)


def count_chars(text: str) -> int:
    """Count characters the way the platform counter is assumed to."""
    return sum(1 for ch in text if ch not in _INVISIBLE)


def render_hashtags(hashtags: list[str]) -> str:
    """Render tags as '#tag #tag2'. A leading '#' in the input is tolerated."""
    cleaned = [t.strip().lstrip("#").strip() for t in hashtags]
    return " ".join(f"#{t}" for t in cleaned if t)


def _find_soft_matches(text: str, spec: dict[str, Any]) -> list[str]:
    found: list[str] = []
    for literal in spec.get("literals", []):
        if literal in text:
            found.append(literal)
    for pattern in spec.get("patterns", []):
        for m in re.finditer(pattern, text):
            found.append(m.group(0))
    return found


def check_note(
    title: str,
    body: str,
    hashtags: list[str],
    rules: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Check a note against the rules. Pure function, easy to unit test."""
    rules = rules or load_rules()
    title = title or ""
    body = body or ""
    hashtags = hashtags or []

    tag_text = render_hashtags(hashtags)
    title_chars = count_chars(title)
    body_chars = count_chars(body)
    total_chars = body_chars + count_chars(tag_text)

    violations: list[dict[str, Any]] = []

    if not title.strip():
        violations.append({"rule": "title_empty", "message": "标题为空"})
    else:
        title_max = rules["title"]["max_chars"]
        if title_chars > title_max:
            over = title_chars - title_max
            violations.append({
                "rule": "title_too_long",
                "message": f"标题 {title_chars} 字,超出 {over} 字(上限 {title_max})",
                "over_by": over,
            })

    if not body.strip():
        violations.append({"rule": "body_empty", "message": "正文为空"})
    else:
        total_max = rules["total"]["max_chars"]
        if total_chars > total_max:
            over = total_chars - total_max
            violations.append({
                "rule": "total_too_long",
                "message": (
                    f"正文加话题标签共 {total_chars} 字,超出 {over} 字(上限 {total_max})"
                ),
                "over_by": over,
            })

    max_tags = rules["hashtags"].get("max_count")
    if max_tags is not None and len(hashtags) > max_tags:
        over = len(hashtags) - max_tags
        violations.append({
            "rule": "too_many_hashtags",
            "message": f"话题标签 {len(hashtags)} 个,超出 {over} 个(上限 {max_tags})",
            "over_by": over,
        })

    warnings: list[dict[str, str]] = []
    sections = {"title": title, "body": body, "hashtags": tag_text}
    for category, spec in rules.get("soft_word_lists", {}).items():
        if not isinstance(spec, dict):
            continue
        for where, text in sections.items():
            for match in _find_soft_matches(text, spec):
                warnings.append({
                    "rule": "soft_word",
                    "category": category,
                    "match": match,
                    "where": where,
                })

    return {
        "passed": not violations,
        "metrics": {
            "title_chars": title_chars,
            "total_chars": total_chars,
            "hashtag_count": len(hashtags),
        },
        "violations": violations,
        "warnings": warnings,
    }


def format_check(title: str, body: str, hashtags: list[str]) -> dict:
    """Check a Xiaohongshu note against platform format rules.

    Hard rules (title length, total length including hashtags) decide `passed`.
    Soft word lists only produce `warnings` and never fail the check.

    Args:
        title: The note title.
        body: The note body, without hashtags.
        hashtags: Hashtags, with or without a leading '#'.

    Returns:
        A dict with `passed` (bool), `metrics`, `violations` (each with an
        `over_by` count where applicable) and `warnings`.
    """
    return check_note(title, body, hashtags)
