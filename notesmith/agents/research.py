from google.adk.agents import LlmAgent
from google.adk.tools import google_search

from notesmith.prompts import load_prompt


def build_research_agent(model) -> LlmAgent:
    """Looks up public information. Only runs when the user asked for it.

    The built-in search tool lives in its own agent, so it is never mixed with
    custom function tools.
    """
    return LlmAgent(
        name="ResearchAgent",
        model=model,
        description="Fills requested fields from public information.",
        instruction=load_prompt("research"),
        tools=[google_search],
        include_contents="none",
        output_key="research",
    )
