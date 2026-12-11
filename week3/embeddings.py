"""Create and validate text embeddings."""

import json
from hashlib import sha256
from math import isfinite
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

EMBEDDING_MODEL = "text-embedding-3-small"
EMBEDDING_DIMENSIONS = 1536
CONFIG_PATH = Path(__file__).resolve().parents[1] / ".env"
REQUEST_TIMEOUT = 30


def create_client() -> OpenAI:
    load_dotenv(CONFIG_PATH, override=False)
    return OpenAI(timeout=REQUEST_TIMEOUT, max_retries=0)


def new_embedding_stats() -> dict:
    return {
        "embedding_requests": 0, "reused_chunks": 0,
        "reported_prompt_tokens": 0, "responses_without_usage": 0,
    }


def embedding_fingerprint(text: str, model: str = EMBEDDING_MODEL,
                          dimensions: int = EMBEDDING_DIMENSIONS) -> str:
    identity = {"text": text, "model": model, "dimensions": dimensions}
    serialized = json.dumps(identity, sort_keys=True, ensure_ascii=False)
    return sha256(serialized.encode("utf-8")).hexdigest()


def embed_text(client: OpenAI, text: str, stats: dict | None = None) -> list[float]:
    if not text.strip():
        raise ValueError("Embedding input must contain text.")

    if stats is not None:
        stats["embedding_requests"] += 1
    response = client.embeddings.create(
        model=EMBEDDING_MODEL,
        input=text,
        dimensions=EMBEDDING_DIMENSIONS,
        encoding_format="float",
    )
    if stats is not None:
        usage = getattr(response, "usage", None)
        tokens = getattr(usage, "prompt_tokens", None)
        if type(tokens) is int and tokens >= 0:
            stats["reported_prompt_tokens"] += tokens
        else:
            stats["responses_without_usage"] += 1
    if response.model != EMBEDDING_MODEL:
        raise ValueError("Embedding response used an unexpected model.")
    if len(response.data) != 1:
        raise ValueError("Expected one embedding result.")
    if response.data[0].index != 0:
        raise ValueError("Embedding result has an unexpected index.")

    return validate_embedding(response.data[0].embedding)


def validate_embedding(embedding: list[float]) -> list[float]:
    if len(embedding) != EMBEDDING_DIMENSIONS:
        raise ValueError("Embedding has an unexpected number of dimensions.")

    vector = []
    for value in embedding:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("Embedding values must be finite numbers.")
        if not isfinite(value):
            raise ValueError("Embedding values must be finite numbers.")
        vector.append(float(value))
    if not any(vector):
        raise ValueError("Embedding vector must not be zero.")
    return vector
