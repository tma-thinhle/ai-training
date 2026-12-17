"""Reuse exact text/model/dimension cache records without importing old app code."""

from hashlib import sha256
import json
from pathlib import Path

from week4.ingestion.chunking import DEFAULT_MAX_TOKENS, chunk_text
from week4.ingestion.documents import Document
from week4.infra.embeddings import EMBEDDING_DIMENSIONS, EMBEDDING_MODEL, validate_vector


def saved_fingerprint(text: str) -> str:
    payload = {"text": text, "model": EMBEDDING_MODEL, "dimensions": EMBEDDING_DIMENSIONS}
    return sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def load_saved_vectors(root: Path, documents: list[Document],
                       max_tokens: int = DEFAULT_MAX_TOKENS, *,
                       source_project: str | None = None) -> dict[str, list[float]]:
    """Read matching cache files once before ingestion. Missing files remain misses.

    The supported record shape is project_id/model/dimensions/fingerprint/embedding,
    stored at project_id/fingerprint.json. No trimming/normalization is permitted.
    Invalid metadata/vectors are errors, not permission to regenerate. Provenance
    still relies on the trusted saved cache; a model tag cannot prove its origin.
    """
    if source_project is not None and (not isinstance(source_project, str) or not source_project.strip()):
        raise ValueError("Cache source project must contain text.")
    root = root.resolve()
    if not root.is_dir():
        raise ValueError("Saved embedding cache directory is missing.")
    vectors = {}
    for doc in documents:
        cache_project = source_project if source_project is not None else doc.project_id
        for chunk in chunk_text(doc.body, max_tokens):
            fingerprint = saved_fingerprint(chunk.text)
            path = (root / cache_project / f"{fingerprint}.json").resolve()
            if not path.is_relative_to(root):
                raise ValueError("Cache project path must stay within the selected directory.")
            if not path.exists():
                continue
            item = json.loads(path.read_text(encoding="utf-8"))
            if (not isinstance(item, dict)
                    or set(item) != {"project_id", "model", "dimensions", "fingerprint", "embedding"}
                    or item["project_id"] != cache_project or item["model"] != EMBEDDING_MODEL
                    or item["dimensions"] != EMBEDDING_DIMENSIONS or item["fingerprint"] != fingerprint):
                raise ValueError("Saved embedding metadata does not match the exact requested text/model.")
            vector = validate_vector(item["embedding"])
            if chunk.text_hash in vectors and vectors[chunk.text_hash] != vector:
                raise ValueError("Matching cache records disagree on a shared text vector.")
            vectors[chunk.text_hash] = vector
    return vectors
