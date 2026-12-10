"""Load the user's own notes as style samples.

Files live in config/voice_samples/ and are named "<note_type>__<anything>.md",
for example "探店__rotorua.md". Samples of the same note type are preferred;
if there are none, all samples are used. The total size is capped to bound tokens.
"""
from __future__ import annotations

from pathlib import Path

VOICE_DIR = Path(__file__).resolve().parent / "config" / "voice_samples"
MAX_CHARS = 6000
EMPTY_TEXT = "(暂无风格样本)"


def load_voice_samples(
    note_type: str, directory: Path | str | None = None, max_chars: int = MAX_CHARS
) -> str:
    folder = Path(directory) if directory else VOICE_DIR
    if not folder.is_dir():
        return EMPTY_TEXT
    files = sorted(p for p in folder.glob("*__*.md") if p.is_file())
    same_type = [p for p in files if p.name.split("__", 1)[0] == note_type]
    chosen = same_type or files
    if not chosen:
        return EMPTY_TEXT

    parts: list[str] = []
    used = 0
    for path in chosen:
        text = path.read_text(encoding="utf-8").strip()
        remaining = max_chars - used
        if remaining <= 0:
            break
        text = text[:remaining]
        parts.append(f"--- 样本:{path.stem} ---\n{text}")
        used += len(text)
    return "\n\n".join(parts)
