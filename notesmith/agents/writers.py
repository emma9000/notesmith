from google.adk.agents import LlmAgent, ParallelAgent

from notesmith.prompts import load_prompt
from notesmith.schemas import MetaDraft


def build_writers(model) -> ParallelAgent:
    """Body and metadata are written in parallel from the same pillars.

    They write to different output keys, so they never overwrite each other.
    """
    copy_agent = LlmAgent(
        name="CopyAgent",
        model=model,
        description="Writes the note body.",
        instruction=load_prompt("copy_writer"),
        include_contents="none",
        output_key="copy_draft",
    )
    meta_agent = LlmAgent(
        name="MetaAgent",
        model=model,
        description="Writes title candidates, hashtags and cover text.",
        instruction=load_prompt("meta_writer"),
        include_contents="none",
        output_schema=MetaDraft,
        output_key="meta_draft",
    )
    return ParallelAgent(name="Writers", sub_agents=[copy_agent, meta_agent])
