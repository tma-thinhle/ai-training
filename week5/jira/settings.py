"""Jira-only opt-in; Week 4 answering permission never enables agent calls."""

import os

from dotenv import dotenv_values
from openai import AsyncOpenAI

from week4.infra.database import CONFIG_PATH
from .agent import CallBudget

NAMES = ("OPENAI_API_KEY", "WEEK5_ENABLE_MODEL_CALLS", "WEEK5_AGENT_MODEL", "WEEK4_ANSWER_MODEL",
         "OPENAI_MODEL", "WEEK5_MAX_REQUESTS", "WEEK5_MAX_INPUT_TOKENS", "WEEK5_MAX_OUTPUT_TOKENS",
         "JIRA_BASE_URL")


def load_settings():
    values = dotenv_values(CONFIG_PATH, interpolate=False)
    return {name: os.environ[name] if name in os.environ else values.get(name) for name in NAMES}


def configured_runtime(settings):
    model = settings.get("WEEK5_AGENT_MODEL")
    if model is None:
        model = settings.get("WEEK4_ANSWER_MODEL")
    if model is None:
        model = settings.get("OPENAI_MODEL")
    if settings.get("WEEK5_ENABLE_MODEL_CALLS") != "1" or not isinstance(model, str) or not model.strip():
        raise ValueError("Jira agent is not enabled.")
    budget = CallBudget(*(int(settings.get(name) or "0") for name in
        ("WEEK5_MAX_REQUESTS", "WEEK5_MAX_INPUT_TOKENS", "WEEK5_MAX_OUTPUT_TOKENS")))
    budget.validate()
    return model.strip(), budget


def create_client(settings):
    key = settings.get("OPENAI_API_KEY")
    if not isinstance(key, str) or not key.strip():
        raise ValueError("Provider credentials are unavailable.")
    return AsyncOpenAI(api_key=key.strip(), max_retries=0, timeout=30)
