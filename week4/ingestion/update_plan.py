"""Plan a single document's chunk changes; no writes or embedding requests yet."""

from collections import defaultdict, deque
from dataclasses import dataclass
from uuid import UUID, uuid4

from week4.ingestion.chunking import Chunk
from week4.ingestion.documents import hash_text


@dataclass(frozen=True)
class ExistingChunk:
    chunk_id: UUID
    doc_id: str
    position: int
    text: str
    text_hash: str


@dataclass(frozen=True)
class ChunkAssignment:
    chunk_id: UUID
    chunk: Chunk
    is_new: bool


@dataclass(frozen=True)
class ChunkUpdate:
    doc_id: str
    chunks: tuple[ChunkAssignment, ...]
    removed_ids: tuple[UUID, ...]


def _check_text_hash(text: str, text_hash: str) -> None:
    if not isinstance(text, str) or not text.strip() or hash_text(text) != text_hash:
        raise ValueError("Chunk text and hash must match exactly.")


def plan_chunk_update(doc_id: str, old_chunks: list[ExistingChunk],
                      new_chunks: list[Chunk]) -> ChunkUpdate:
    """Match equal text one occurrence at a time, ordered by old/new position.

    Inputs must concern one authorized document and one consistent old snapshot.
    This helper checks document identity, not user permissions or update version.
    Equal duplicates are indistinguishable: first old copy matches first new copy.
    New occurrences get UUIDs; this makes no statement about cached embeddings.
    Empty new input is rejected; document deletion is a separate explicit action.
    """
    if not isinstance(doc_id, str) or not doc_id.strip():
        raise ValueError("Document ID must contain text.")
    if not new_chunks:
        raise ValueError("An update requires new chunks; use an explicit document delete.")
    old_ids, old_positions = set(), set()
    for old in old_chunks:
        if old.doc_id != doc_id:
            raise ValueError("Existing chunks must belong to the requested document.")
        if not isinstance(old.chunk_id, UUID) or old.chunk_id in old_ids:
            raise ValueError("Existing chunk IDs must be distinct UUIDs.")
        if (isinstance(old.position, bool) or not isinstance(old.position, int)
                or old.position < 0 or old.position in old_positions):
            raise ValueError("Existing positions must be distinct nonnegative integers.")
        _check_text_hash(old.text, old.text_hash)
        old_ids.add(old.chunk_id)
        old_positions.add(old.position)
    for position, chunk in enumerate(new_chunks):
        if type(chunk.position) is not int or chunk.position != position:
            raise ValueError("New chunks must have consecutive positions starting at zero.")
        _check_text_hash(chunk.text, chunk.text_hash)

    ordered_old = sorted(old_chunks, key=lambda old: old.position)
    available = defaultdict(deque)
    for old in ordered_old:
        available[(old.text_hash, old.text)].append(old)
    assignments, reused_ids = [], set()
    for chunk in new_chunks:
        candidates = available.get((chunk.text_hash, chunk.text))
        if candidates:
            matched = candidates.popleft()
            chunk_id, is_new = matched.chunk_id, False
            reused_ids.add(chunk_id)
        else:
            chunk_id, is_new = uuid4(), True
        assignments.append(ChunkAssignment(chunk_id, chunk, is_new))
    removed_ids = tuple(old.chunk_id for old in ordered_old if old.chunk_id not in reused_ids)
    return ChunkUpdate(doc_id, tuple(assignments), removed_ids)
