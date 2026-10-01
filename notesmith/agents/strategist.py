from google.adk.agents import LlmAgent

from notesmith.prompts import load_prompt


def build_strategist_agent(model) -> LlmAgent:
    return LlmAgent(
        name="StrategistAgent",
        model=model,
        description="Chooses the angle, hook and three points.",
        instruction=load_prompt("strategist"),
        include_contents="none",
        output_key="pillars",
    )
