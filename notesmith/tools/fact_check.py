"""Deterministic fact check: the note may only use facts the brief supports.

Rules:
- Every checked number in the note must appear in the allowed text, which is
  the user's original material plus every brief field whose status is "provided"
  or "searched". Fields with status "vague" or "omitted" contribute nothing, so
  a number invented for them is flagged automatically.
- Numbers that appear only in "searched" fields are allowed, but reported in
  `needs_verification` so the note can say "from public information, please verify".
- A number right after "第" (as in "第3天") is an ordinal and is ignored.
- Latin-script proper nouns (for example "Cabbage Tree Cafe") must appear in the
  allowed text. Chinese names are not checked here.
- Relative time words that models like to invent ("前几天", "上周") must also appear
  in the allowed text. The word list lives in fact_rules.json (time_check).

Brief shape (stored in state["brief"]):
    {
      "note_type": "探店",
      "source_text": "the user's raw material",
      "fields": {"价格": {"value": "45刀/人", "status": "provided"}, ...}
    }
"""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import Any

from google.adk.tools import ToolContext

DEFAULT_FACT_RULES_PATH = (
    Path(__file__).resolve().parent.parent / "config" / "fact_rules.json"
)

ALLOWED_STATUSES = ("provided", "searched")

_NUM = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
_TIME = re.compile(r"(?<!\d)(\d{1,2}):(\d{2})(?!\d)")
_LATIN_WORD = r"[A-ZÀ-Þ][A-Za-zÀ-ÿ'’\-]*"
_LATIN_PHRASE = re.compile(rf"{_LATIN_WORD}(?:\s+{_LATIN_WORD})*")


def load_fact_rules(path: Path | str | None = None) -> dict[str, Any]:
    rules_path = Path(path) if path else DEFAULT_FACT_RULES_PATH
    with open(rules_path, encoding="utf-8") as f:
        return json.load(f)


def _canon_number(raw: str) -> str:
    """'1,000' -> '1000', '7.50' -> '7.5', '45' -> '45'."""
    s = raw.replace(",", "")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s


def _canon_time(hour: str, minute: str) -> str:
    return f"{int(hour):02d}:{minute}"


def _build_number_regex(rules: dict[str, Any]) -> re.Pattern[str]:
    cfg = rules["number_check"]
    prefixes = sorted(cfg["currency_prefixes"], key=len, reverse=True)
    units = sorted(cfg["unit_markers"], key=len, reverse=True)
    pre = "|".join(re.escape(p) for p in prefixes)
    post = "|".join(re.escape(u) for u in units)
    return re.compile(
        rf"(?P<pre>(?:{pre})\s*)?"
        rf"(?P<n1>{_NUM})"
        rf"(?:\s*[-–~到至]\s*(?P<n2>{_NUM}))?"
        rf"(?P<post>\s*(?:{post}))?"
    )


def extract_numbers(
    text: str, rules: dict[str, Any] | None = None
) -> list[dict[str, Any]]:
    """Find numbers in text. Each item: value, text (snippet), checked (bool)."""
    rules = rules or load_fact_rules()
    min_digits = rules["number_check"]["min_bare_digits"]
    found: list[dict[str, Any]] = []

    def blank_time(m: re.Match[str]) -> str:
        found.append({
            "value": _canon_time(m.group(1), m.group(2)),
            "text": m.group(0),
            "checked": True,
        })
        return " " * len(m.group(0))

    remaining = _TIME.sub(blank_time, text)

    for m in _build_number_regex(rules).finditer(remaining):
        has_context = bool(m.group("pre") or m.group("post"))
        start = m.start("n1")
        is_ordinal = start > 0 and remaining[start - 1] == "第"
        for key in ("n1", "n2"):
            raw = m.group(key)
            if not raw:
                continue
            digits = re.sub(r"\D", "", raw.split(".")[0])
            checked = has_context or "." in raw or len(digits) >= min_digits
            if key == "n1" and is_ordinal:
                checked = False  # "第3天" is an ordinal, not a fact
            found.append({
                "value": _canon_number(raw),
                "text": m.group(0).strip(),
                "checked": checked,
            })
    return found


def _normalize_name(s: str) -> str:
    s = s.replace("’", "'")
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", s).strip().lower()


def extract_latin_names(text: str, rules: dict[str, Any] | None = None) -> list[str]:
    """Capitalised Latin-script phrases, with ignorable words trimmed off the edges."""
    rules = rules or load_fact_rules()
    ignore = {w.lower() for w in rules["name_check"]["ignore_words"]}
    names: list[str] = []
    for m in _LATIN_PHRASE.finditer(text):
        words = m.group(0).split()
        while words and words[0].lower() in ignore:
            words.pop(0)
        while words and words[-1].lower() in ignore:
            words.pop()
        if words:
            names.append(" ".join(words))
    return names


def coerce_brief(value: Any) -> dict[str, Any]:
    """Accept a dict or a JSON string (optionally fenced) and return a dict."""
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value.strip():
        text = value.strip()
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


def _field_texts(brief: dict[str, Any]) -> tuple[str, dict[str, str], dict[str, str]]:
    """Return (source_text, provided_fields, searched_fields)."""
    source_text = str(brief.get("source_text") or "")
    provided: dict[str, str] = {}
    searched: dict[str, str] = {}
    for name, field in (brief.get("fields") or {}).items():
        if isinstance(field, dict):
            value = str(field.get("value") or "")
            status = field.get("status", "provided")
        else:
            value, status = str(field or ""), "provided"
        if status == "provided":
            provided[name] = value
        elif status == "searched":
            searched[name] = value
    return source_text, provided, searched


def check_facts(
    title: str,
    body: str,
    brief: dict[str, Any],
    rules: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Check the note text against the brief. Pure function, easy to unit test."""
    rules = rules or load_fact_rules()
    source_text, provided, searched = _field_texts(brief)

    trusted_text = "\n".join([source_text, *provided.values()])
    searched_text = "\n".join(searched.values())
    allowed_text = trusted_text + "\n" + searched_text

    trusted_numbers = {n["value"] for n in extract_numbers(trusted_text, rules)}
    searched_numbers: dict[str, list[str]] = {}
    for name, value in searched.items():
        for n in extract_numbers(value, rules):
            searched_numbers.setdefault(n["value"], []).append(name)
    allowed_numbers = trusted_numbers | set(searched_numbers)

    violations: list[dict[str, Any]] = []
    needs_verification: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()

    note_text = f"{title or ''}\n{body or ''}"
    for item in extract_numbers(note_text, rules):
        if not item["checked"]:
            continue
        key = ("number", item["value"])
        if key in seen:
            continue
        seen.add(key)
        if item["value"] not in allowed_numbers:
            violations.append({
                "rule": "unsupported_number",
                "text": item["text"],
                "message": f"数字「{item['text']}」在你提供的素材里找不到,请确认或删除",
            })
        elif item["value"] not in trusted_numbers:
            needs_verification.append({
                "text": item["text"],
                "fields": searched_numbers[item["value"]],
                "message": f"「{item['text']}」来自公开检索,发布前请核实",
            })

    allowed_norm = _normalize_name(allowed_text)
    for name in extract_latin_names(note_text, rules):
        key = ("name", name.lower())
        if key in seen:
            continue
        seen.add(key)
        if _normalize_name(name) not in allowed_norm:
            violations.append({
                "rule": "unsupported_name",
                "text": name,
                "message": f"名称「{name}」在你提供的素材里找不到,请确认或删除",
            })

    for word in rules.get("time_check", {}).get("words", []):
        if word in note_text and word not in allowed_text:
            violations.append({
                "rule": "unsupported_time",
                "text": word,
                "message": f"时间表述「{word}」在你提供的素材里找不到,请确认或删除",
            })

    return {
        "passed": not violations,
        "violations": violations,
        "needs_verification": needs_verification,
    }


def fact_check(title: str, body: str, tool_context: ToolContext) -> dict:
    """Check that a note only uses facts supported by the user's brief.

    Reads the brief from session state. Numbers and Latin-script names in the
    note must appear in the user's material (or in fields marked as searched).

    Args:
        title: The note title.
        body: The note body, without hashtags.

    Returns:
        A dict with `passed` (bool), `violations` and `needs_verification`.
    """
    brief = coerce_brief(tool_context.state.get("brief"))
    return check_facts(title, body, brief)
