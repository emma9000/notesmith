"""Assembles root_agent. Run with `adk web` from the repository root."""
from __future__ import annotations

from notesmith.agents.intake import build_intake_agent
from notesmith.agents.research import build_research_agent
from notesmith.agents.review import build_review_loop, build_reviser
from notesmith.agents.strategist import build_strategist_agent
from notesmith.agents.writers import build_writers
from notesmith.models import get_model
from notesmith.orchestrator import (
    AssemblerAgent,
    FinalizerAgent,
    NotesmithOrchestrator,
)


def build_root_agent(model=None) -> NotesmithOrchestrator:
    """`model` is a model name or a BaseLlm instance; tests pass a fake one."""
    model = model or get_model()
    return NotesmithOrchestrator(
        name="Notesmith",
        description="Generates Xiaohongshu notes from the user's own material.",
        sub_agents=[
            build_intake_agent(model),
            build_research_agent(model),
            build_strategist_agent(model),
            build_writers(model),
            AssemblerAgent(name="Assembler"),
            build_review_loop(model),
            FinalizerAgent(name="Finalizer"),
            build_reviser(model, "RevisionReviserAgent"),
        ],
    )


root_agent = build_root_agent()
