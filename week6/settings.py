import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Settings:
    dsn: str = field(repr=False)
    jira: str = "http://127.0.0.1:8001"
    mode: str = "live"
    key: str = field(default="", repr=False)
    model: str = ""
    enabled: bool = False
    requests: int = 0
    inputs: int = 0
    outputs: int = 0


def settings(test=False) -> Settings:
    env = {**dotenv_values(ROOT.parent / ".env"), **os.environ}

    def read(name, default=""):
        return env.get("WEEK6_" + name) or default

    app = read("DATABASE_URL")
    if test:
        from psycopg.conninfo import conninfo_to_dict

        dsn = read("TEST_DATABASE_URL")
        if (
            not dsn
            or conninfo_to_dict(dsn).get("dbname") != "week6_test"
            or conninfo_to_dict(app).get("dbname") == "week6_test"
        ):
            raise ValueError("Set a separate WEEK6_TEST_DATABASE_URL ending in /week6_test")
        return Settings(dsn)
    mode = read("MODE", "live")
    if mode != "live":
        raise ValueError("Week 6 requires WEEK6_MODE=live")
    return Settings(
        app,
        read("JIRA_URL", Settings.jira),
        mode,
        env.get("OPENAI_API_KEY", ""),
        read("MODEL"),
        read("ENABLE_MODEL_CALLS") == "1",
        int(read("MAX_REQUESTS", "0")),
        int(read("MAX_INPUT_TOKENS", "0")),
        int(read("MAX_OUTPUT_TOKENS", "0")),
    )
