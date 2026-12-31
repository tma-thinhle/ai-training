"""Load plain document text from one JSON format, without database/model calls."""

from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DOCUMENT_FIELDS = {"doc_id", "project_id", "title", "body"}


@dataclass(frozen=True)
class Document:
    doc_id: str
    project_id: str
    title: str
    body: str
    source: str
    content_hash: str


def hash_text(text: str) -> str:
    """Hash the exact UTF-8 text; do not trim or normalize it."""
    return sha256(text.encode("utf-8")).hexdigest()


def load_documents(path: Path) -> list[Document]:
    """Load a nonempty JSON array of documents with globally unique IDs.

    Checks input shape only, not project membership or database existence.
    File errors propagate; invalid input never becomes an empty ingestion batch.
    Sources within the repository use relative paths; external files use their
    filename as a label, avoiding exposure of absolute machine-specific paths.
    """
    if path.suffix.lower() != ".json":
        raise ValueError("Document input must be a JSON file.")
    try:
        entries = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise ValueError("Document input must contain valid UTF-8 JSON.") from None
    if not isinstance(entries, list) or not entries:
        raise ValueError("Document input must be a nonempty JSON array.")
    try:
        source = path.resolve().relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        source = path.name
    documents = []
    seen = set()
    for entry in entries:
        if not isinstance(entry, dict) or set(entry) != DOCUMENT_FIELDS:
            raise ValueError("Each document requires exactly doc_id, project_id, title and body.")
        for field in DOCUMENT_FIELDS:
            if not isinstance(entry[field], str) or not entry[field].strip():
                raise ValueError(f"Document {field} must contain text.")
        if entry["doc_id"] in seen:
            raise ValueError("Document IDs must be unique within the file.")
        seen.add(entry["doc_id"])
        documents.append(Document(
            doc_id=entry["doc_id"], project_id=entry["project_id"],
            title=entry["title"], body=entry["body"], source=source,
            content_hash=hash_text(entry["body"]),
        ))
    return documents
