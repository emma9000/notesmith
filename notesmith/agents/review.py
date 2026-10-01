from google.adk.agents import LlmAgent, LoopAgent

from notesmith.prompts import load_prompt
from notesmith.schemas import NoteDraft
from notesmith.tools.fact_check import fact_check
from notesmith.tools.format_check import format_check
from notesmith.tools.review import exit_loop

MAX_REVIEW_ROUNDS = 3


def build_critic(model) -> LlmAgent:
    """Runs the deterministic checks, judges the voice, and may end the loop."""
    return LlmAgent(
        name="CriticAgent",
        model=model,
        description="Reviews the note with tools and judgement.",
        instruction=load_prompt("critic"),
        tools=[format_check, fact_check, exit_loop],
        include_contents="none",
        output_key="critique",
    )


def build_reviser(model, name: str = "ReviserAgent") -> LlmAgent:
    """Rewrites the note. The same prompt serves the loop and the revision turn.

    An agent can only have one parent, so each place that needs a reviser gets
    its own instance with its own name.
    """
    instruction = load_prompt("reviser").replace("<<AGENT_NAME>>", name)
    return LlmAgent(
        name=name,
        model=model,
        description="Revises the note from feedback and review comments.",
        instruction=instruction,
        include_contents="none",
        output_schema=NoteDraft,
        output_key="note",
    )


def build_review_loop(model) -> LoopAgent:
    return LoopAgent(
        name="ReviewLoop",
        max_iterations=MAX_REVIEW_ROUNDS,
        sub_agents=[build_critic(model), build_reviser(model, "LoopReviserAgent")],
    )
