from google.adk.agents import LlmAgent

from notesmith.brief import describe_note_types
from notesmith.prompts import load_prompt
from notesmith.schemas import IntakeResult


def build_intake_agent(model) -> LlmAgent:
    """Turns the conversation into a structured brief. Sees the full conversation."""
    instruction = load_prompt("intake").replace("<<NOTE_TYPES>>", describe_note_types())
    return LlmAgent(
        name="IntakeAgent",
        model=model,
        description="Extracts note type, topic and field statuses from the user's material.",
        instruction=instruction,
        output_schema=IntakeResult,
        output_key="intake",
    )
