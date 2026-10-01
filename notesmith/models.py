"""Model selection. Change the model by editing NOTESMITH_MODEL in .env."""
import os

DEFAULT_MODEL = "gemini-3.8-flash"


def get_model() -> str:
    return os.getenv("NOTESMITH_MODEL", DEFAULT_MODEL)
