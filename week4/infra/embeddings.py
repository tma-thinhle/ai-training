"""Shared vector reuse and explicitly bounded requests for one fixed model."""

from dataclasses import dataclass
from math import isfinite

from psycopg import Connection
from psycopg.rows import dict_row
from openai import OpenAI, OpenAIError

from week4.infra import costs
from week4.ingestion.chunking import Chunk, count_tokens
from week4.ingestion.documents import hash_text

EMBEDDING_MODEL = "text-embedding-3-small"
EMBEDDING_DIMENSIONS = 1536
MAX_BATCH_TEXTS = 2048
MAX_TEXT_TOKENS = 8192
MAX_BATCH_TOKENS = 300_000

FIND_EMBEDDINGS_SQL = """
SELECT text_hash, text, embedding::real[] AS embedding
FROM week4.embeddings
WHERE text_hash = ANY(%s)
"""


@dataclass(frozen=True)
class EmbeddingPlan:
    reused: dict[str, list[float]]
    missing: dict[str, str]


@dataclass(frozen=True)
class EmbeddingBatch:
    vectors: dict[str, list[float]]
    input_tokens: int | None


class EmbeddingRequestError(RuntimeError):
    """A request was attempted and may have incurred usage; do not auto-retry."""

    def __init__(self, message: str, input_tokens: int | None = None):
        super().__init__(message)
        self.input_tokens = input_tokens


def validate_vector(vector: list[float]) -> list[float]:
    """Require the fixed size, finite numbers and a nonzero vector; return a copy."""
    if not isinstance(vector, (list, tuple)) or len(vector) != EMBEDDING_DIMENSIONS:
        raise ValueError("Embedding must contain 1536 numbers.")
    if any(isinstance(value, bool) or not isinstance(value, (int, float)) for value in vector):
        raise ValueError("Embedding values must be numbers.")
    try:
        values = [float(value) for value in vector]
    except OverflowError:
        raise ValueError("Embedding values must be finite.") from None
    if not all(isfinite(value) for value in values):
        raise ValueError("Embedding values must be finite.")
    if not any(values):
        raise ValueError("Embedding must not be a zero vector.")
    return values


def plan_embeddings(connection: Connection, chunks: list[Chunk]) -> EmbeddingPlan:
    """Read saved vectors once; report each missing exact text once.

    Internal preparation for already-authorized documents, not a public cache API.
    The trusted cache must contain only our fixed model's vectors; size checks do
    not prove which model generated a vector. This borrows the caller's connection,
    performs no writes and cannot call a provider. Storage errors are not misses.
    """
    texts = {}
    for chunk in chunks:
        if (not isinstance(chunk.text, str) or not chunk.text.strip()
                or hash_text(chunk.text) != chunk.text_hash):
            raise ValueError("Chunk text and hash must match exactly.")
        if chunk.text_hash in texts and texts[chunk.text_hash] != chunk.text:
            raise ValueError("One text hash cannot identify different texts.")
        texts[chunk.text_hash] = chunk.text
    if not texts:
        return EmbeddingPlan({}, {})

    with connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(FIND_EMBEDDINGS_SQL, (list(texts),))
        rows = cursor.fetchall()
    reused = {}
    for row in rows:
        key = row["text_hash"]
        if key not in texts or key in reused or row["text"] != texts[key]:
            raise ValueError("Saved embedding identity is invalid.")
        reused[key] = validate_vector(row["embedding"])
    missing = {key: text for key, text in texts.items() if key not in reused}
    return EmbeddingPlan(reused, missing)


def create_missing_embeddings(client: OpenAI | None, missing: dict[str, str], *,
                              max_texts: int = 0, max_input_tokens: int = 0,
                              cost_log: costs.CostLog | None = None,
                              reference_id: str | None = None, project_id: str | None = None) -> EmbeddingBatch:
    """Fill one bounded batch, without creating clients, saving data or retrying.

    Limits default to zero. Passing limits enables code execution, not spending
    approval: the operator still needs authorization for a real provider batch.
    Larger jobs must be divided into batches by the caller. Missing usage remains
    None rather than being reported as zero. Local token counts are preflight
    estimates; provider-reported usage is retained after a request.
    """
    if (type(max_texts) is not int or max_texts < 0
            or type(max_input_tokens) is not int or max_input_tokens < 0):
        raise ValueError("Embedding limits must be nonnegative integers.")
    if not isinstance(missing, dict):
        raise ValueError("Missing embeddings must map text hashes to texts.")
    items = list(missing.items())
    if not items:
        return EmbeddingBatch({}, 0)
    if len(items) > max_texts:
        raise PermissionError("Embedding batch exceeds the enabled text limit.")
    if len(items) > MAX_BATCH_TEXTS:
        raise ValueError("Split the work into batches of at most 2048 texts.")
    token_total = 0
    for key, text in items:
        if not isinstance(text, str) or not text.strip() or hash_text(text) != key:
            raise ValueError("Embedding text and hash must match exactly.")
        tokens = count_tokens(text)
        if tokens > MAX_TEXT_TOKENS:
            raise ValueError("Embedding input exceeds the per-text token limit.")
        token_total += tokens
    if token_total > max_input_tokens:
        raise PermissionError("Embedding batch exceeds the enabled token limit.")
    if token_total > MAX_BATCH_TOKENS:
        raise ValueError("Split the work into smaller token batches.")
    if client is None:
        raise ValueError("An embedding client is required for missing vectors.")
    with costs.track(cost_log, operation="embedding", model=EMBEDDING_MODEL,
                     reference_id=reference_id, project_id=project_id) as billing:
        try:
            response = client.with_options(max_retries=0, timeout=30.0).embeddings.create(
                model=EMBEDDING_MODEL, input=[text for _, text in items],
                dimensions=EMBEDDING_DIMENSIONS, encoding_format="float",
            )
        except OpenAIError as error:
            billing.capture_error(error)
            raise EmbeddingRequestError("Embedding request failed; usage may be unknown.") from None

        billing.capture(response, "embedding")
        usage = getattr(response, "usage", None)
        input_tokens = getattr(usage, "prompt_tokens", None)
        if input_tokens is not None and (type(input_tokens) is not int or input_tokens < 0):
            raise EmbeddingRequestError("Embedding response usage is invalid.")
        if getattr(response, "model", None) != EMBEDDING_MODEL:
            raise EmbeddingRequestError("Embedding response model is invalid.", input_tokens)
        rows = getattr(response, "data", None)
        if not isinstance(rows, list) or len(rows) != len(items):
            raise EmbeddingRequestError("Embedding response count is invalid.", input_tokens)
        vectors, seen = {}, set()
        for row in rows:
            index = getattr(row, "index", None)
            if type(index) is not int or not 0 <= index < len(items) or index in seen:
                raise EmbeddingRequestError("Embedding response indices are invalid.", input_tokens)
            try:
                vector = validate_vector(getattr(row, "embedding", None))
            except ValueError:
                raise EmbeddingRequestError("Embedding response vector is invalid.", input_tokens) from None
            seen.add(index)
            vectors[items[index][0]] = vector
        return EmbeddingBatch(vectors, input_tokens)
