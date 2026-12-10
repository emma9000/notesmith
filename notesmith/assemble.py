"""Pure helpers that assemble the draft note and render the final message."""
from __future__ import annotations

import re
from typing import Any

from notesmith.tools.format_check import count_chars

TITLE_MAX = 20
AI_DISCLOSURE = "本笔记使用了 AI 辅助生成或润色。按平台规则,建议发布时主动说明创作方式。"


def pick_title(titles: list[str], max_chars: int = TITLE_MAX) -> str:
    """First candidate that fits the limit, otherwise the shortest one."""
    cleaned = [t.strip() for t in titles if t and t.strip()]
    if not cleaned:
        return ""
    for title in cleaned:
        if count_chars(title) <= max_chars:
            return title
    return min(cleaned, key=count_chars)


def assemble_note(copy_draft: str, meta: dict[str, Any]) -> tuple[dict[str, Any], str]:
    """Combine the two parallel drafts into a note dict and the cover text."""
    body = re.sub(r"^```[a-z]*\s*|\s*```$", "", str(copy_draft or "").strip()).strip()
    hashtags = [str(t).strip().lstrip("#") for t in meta.get("hashtags", []) if str(t).strip()]
    note = {
        "title": pick_title(list(meta.get("titles", []))),
        "body": body,
        "hashtags": hashtags,
    }
    return note, str(meta.get("cover_text") or "").strip()


def extract_dropped(pillars: str, limit: int = 6) -> list[str]:
    """Items the strategist chose not to write, from the text after "舍弃".

    The strategist output is free text, so this is tolerant: bullets, numbering
    and full-width colons are stripped, and an empty list is returned if the
    keyword is missing.
    """
    text = str(pillars or "")
    idx = text.find("舍弃")
    if idx < 0:
        return []
    rest = re.sub(r"^[^\n:：]*[:：]?", "", text[idx + len("舍弃"):], count=1)
    items: list[str] = []
    for line in re.split(r"[\n;；]", rest):
        cleaned = re.sub(r"^[\s\-\*•·\d\.、)）]+", "", line).strip(" 。*")
        if cleaned:
            items.append(cleaned)
    return items[:limit]


def render_final_text(final: dict[str, Any]) -> str:
    """The message the user sees: the note, then what still needs attention.

    Sections are separated by blank lines so markdown viewers do not merge them.
    """
    note = final["note"]
    tags = " ".join(f"#{t}" for t in note["hashtags"])
    sections: list[str] = []
    if final.get("reply_to_user"):
        sections.append(f"【回复你的问题】{final['reply_to_user']}")
    sections.append(f"【标题】{note['title']}")
    if final.get("alt_titles"):
        sections.append("【备选标题】\n\n" + "\n\n".join(f"· {t}" for t in final["alt_titles"]))
    sections += [
        f"【正文】\n\n{note['body']}",
        f"【话题标签】{tags}",
        f"【封面文案】{final.get('cover_text', '')}",
        f"【AI 披露建议】{final.get('ai_disclosure_note', AI_DISCLOSURE)}",
    ]
    if final.get("dropped"):
        sections.append(
            "【这篇没写进去的内容】想保留哪条,直接回复我。\n\n"
            + "\n\n".join(f"· {d}" for d in final["dropped"])
        )
    sections += [
        "---",
        final["message"].replace("\n", "\n\n"),
    ]
    for notice in final.get("notices", []):
        sections.append(f"提示:{notice}")
    return "\n\n".join(sections)
