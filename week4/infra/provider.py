"""Private provider settings shared by operator commands and the HTTP service."""

import os

from dotenv import dotenv_values
from openai import OpenAI

from week4.infra.database import CONFIG_PATH

SETTING_NAMES = ("OPENAI_API_KEY", "WEEK4_ENABLE_MODEL_CALLS", "WEEK4_ANSWER_MODEL",
                 "WEEK4_ENABLE_RERANKER", "WEEK4_RERANKER_MODEL_DIR", "WEEK4_ENABLE_QUERY_REWRITE")


def load_settings() -> dict[str, str | None]:
    """Process values win, including blanks; file values remain literal."""
    values = dotenv_values(CONFIG_PATH, interpolate=False)
    settings = {name: os.environ[name] if name in os.environ else values.get(name) for name in SETTING_NAMES}
    if settings["WEEK4_ANSWER_MODEL"] is None:
        settings["WEEK4_ANSWER_MODEL"] = os.environ.get("OPENAI_MODEL", values.get("OPENAI_MODEL"))
    return settings


def create_client(settings: dict[str, str | None] | None = None) -> OpenAI:
    """Construct a client only when called; never enables or sends a request itself."""
    if settings is None:
        key = os.environ.get("OPENAI_API_KEY")
        if key is None:
            key = dotenv_values(CONFIG_PATH, interpolate=False).get("OPENAI_API_KEY")
    else:
        key = settings.get("OPENAI_API_KEY")
    if not isinstance(key, str) or not key.strip():
        raise ValueError("OPENAI_API_KEY is required for enabled provider work.")
    return OpenAI(api_key=key.strip(), max_retries=0, timeout=30)
