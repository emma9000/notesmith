"""Structured outputs used by the agents."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

FieldStatus = Literal["provided", "vague", "omitted", "search_requested", "missing"]


class IntakeField(BaseModel):
    name: str
    value: str = ""
    status: FieldStatus


class IntakeResult(BaseModel):
    note_type: str
    topic: str
    fields: list[IntakeField]
    reply_to_user: str = Field(
        default="",
        description=(
            "Short Chinese answer if the user's latest message asks the assistant a "
            "question or makes a side request. Empty string otherwise."
        ),
    )


class MetaDraft(BaseModel):
    titles: list[str] = Field(description="3 to 5 title candidates, each at most 20 characters")
    hashtags: list[str] = Field(description="3 to 6 hashtags without the leading #")
    cover_text: str = Field(description="Short text for the cover image")


class NoteDraft(BaseModel):
    title: str
    body: str
    hashtags: list[str]
