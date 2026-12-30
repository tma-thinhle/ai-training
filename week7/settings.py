import os
from dataclasses import dataclass, field
from pathlib import Path
from uuid import UUID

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
    job_lease_seconds: int = 120
    job_max_attempts: int = 3
    accounts: bool = False
    max_queued: int = 0
    daily_microusd: int = 0
    evaluation_microusd: int = 0
    input_price: int = 0
    output_price: int = 0
    embedding_price: int = 0
    spend_category: str = "reviewer"
    model_job: UUID | None = None
    budget_dsn: str = field(default="", repr=False)
    secure_cookies: bool = True


def settings(test=False) -> Settings:
    env = {**dotenv_values(ROOT / ".env"), **os.environ}

    def read(name, default=""):
        return env.get("WEEK7_" + name) or default

    app = read("DATABASE_URL")
    if test:
        from psycopg.conninfo import conninfo_to_dict

        dsn = read("TEST_DATABASE_URL")
        if (
            not dsn
            or conninfo_to_dict(dsn).get("dbname") != "week7_test"
            or conninfo_to_dict(app).get("dbname") == "week7_test"
        ):
            raise ValueError("Set a separate WEEK7_TEST_DATABASE_URL ending in /week7_test")
        return Settings(dsn)
    mode = read("MODE", "live")
    if mode != "live":
        raise ValueError("Week 7 requires WEEK7_MODE=live")
    auth_mode = read("AUTH_MODE", "accounts")
    if auth_mode not in {"demo", "accounts"}:
        raise ValueError("WEEK7_AUTH_MODE must be demo or accounts")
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
        int(read("JOB_LEASE_SECONDS", "120")),
        int(read("JOB_MAX_ATTEMPTS", "3")),
        auth_mode == "accounts",
        int(read("MAX_QUEUED", "25" if auth_mode == "accounts" else "0")),
        int(read("DAILY_MICROUSD", "0")),
        int(read("EVALUATION_MICROUSD", "0")),
        int(read("INPUT_MICROUSD_PER_MILLION", "0")),
        int(read("OUTPUT_MICROUSD_PER_MILLION", "0")),
        int(read("EMBEDDING_MICROUSD_PER_MILLION", "0")),
        read("SPEND_CATEGORY", "reviewer"),
        budget_dsn=read("BUDGET_DATABASE_URL"),
        secure_cookies=read("COOKIE_SECURE", "1") != "0",
    )
