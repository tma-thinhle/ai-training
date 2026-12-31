"""Read consistent document snapshots and save version-checked document changes."""

from dataclasses import dataclass
from uuid import UUID

from psycopg import Connection
from psycopg.pq import TransactionStatus
from psycopg.rows import dict_row

from week4.ingestion.chunking import DEFAULT_MAX_TOKENS, chunking_hash, count_tokens
from week4.ingestion.documents import Document, hash_text
from week4.infra.embeddings import validate_vector
from week4.ingestion.update_plan import ChunkUpdate, ExistingChunk

SET_SNAPSHOT_SQL = "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"
READ_DOCUMENT_SQL = """
SELECT doc_id, project_id, title, source, body, content_hash, chunking_hash, version
FROM week4.documents WHERE doc_id = %s AND project_id = %s
"""
DOCUMENT_ID_EXISTS_SQL = "SELECT 1 FROM week4.documents WHERE doc_id = %s"
READ_SNAPSHOT_CHUNKS_SQL = """
SELECT c.chunk_id, c.doc_id, c.position, c.start_char, c.end_char, c.text_hash, e.text
FROM week4.document_chunks AS c
JOIN week4.documents AS d ON d.doc_id = c.doc_id
JOIN week4.embeddings AS e ON e.text_hash = c.text_hash
WHERE c.doc_id = %s AND d.project_id = %s
ORDER BY c.position
"""

CREATE_DOCUMENT_SQL = """
INSERT INTO week4.documents
    (doc_id, project_id, title, source, body, content_hash, chunking_hash)
VALUES (%s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (doc_id) DO NOTHING
RETURNING version
"""
UPDATE_DOCUMENT_SQL = """
UPDATE week4.documents
SET title = %s, source = %s, body = %s, content_hash = %s,
    chunking_hash = %s, version = version + 1
WHERE doc_id = %s AND project_id = %s AND version = %s
RETURNING version
"""
READ_CHUNKS_SQL = """
SELECT chunk_id, doc_id, position, start_char, end_char, text_hash
FROM week4.document_chunks WHERE doc_id = %s FOR UPDATE
"""
INSERT_EMBEDDING_SQL = """
INSERT INTO week4.embeddings (text_hash, text, embedding)
VALUES (%s, %s, %s::vector)
ON CONFLICT (text_hash) DO NOTHING
"""
READ_EMBEDDING_TEXTS_SQL = """
SELECT text_hash, text FROM week4.embeddings
WHERE text_hash = ANY(%s) ORDER BY text_hash FOR KEY SHARE
"""
DELETE_CHUNKS_SQL = """
DELETE FROM week4.document_chunks WHERE doc_id = %s AND chunk_id = ANY(%s)
"""
UPDATE_CHUNK_SQL = """
UPDATE week4.document_chunks SET position = %s, start_char = %s, end_char = %s
WHERE chunk_id = %s AND doc_id = %s AND text_hash = %s
"""
INSERT_CHUNK_SQL = """
INSERT INTO week4.document_chunks
    (chunk_id, doc_id, position, start_char, end_char, text_hash)
VALUES (%s, %s, %s, %s, %s, %s)
"""


class DocumentConflictError(RuntimeError):
    """The saved document no longer matches the prepared update's starting state."""


@dataclass(frozen=True)
class DocumentSnapshot:
    document: Document
    version: int
    chunking_hash: str
    chunks: tuple[ExistingChunk, ...]


def read_document_snapshot(connection: Connection, doc_id: str,
                           allowed_project: str) -> DocumentSnapshot | None:
    """Read one trusted ingestion scope without holding a transaction for model work.

    Returns None only when the global document ID does not exist. If it belongs
    to another project, deny without fetching its body or chunks. This is not a
    public existence API or a grant of write rights. Caller closes the connection.
    """
    if any(not isinstance(value, str) or not value.strip() for value in (doc_id, allowed_project)):
        raise ValueError("Document and trusted project IDs must contain text.")
    if connection.info.transaction_status != TransactionStatus.IDLE:
        raise ValueError("Snapshot requires an idle connection.")
    with connection.transaction():
        with connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(SET_SNAPSHOT_SQL)
            cursor.execute(READ_DOCUMENT_SQL, (doc_id, allowed_project))
            row = cursor.fetchone()
            if row is None:
                cursor.execute(DOCUMENT_ID_EXISTS_SQL, (doc_id,))
                if cursor.fetchone() is not None:
                    raise PermissionError("Document access denied.")
                return None
            if row["doc_id"] != doc_id or row["project_id"] != allowed_project:
                raise PermissionError("Document access denied.")
            document = Document(
                doc_id=row["doc_id"], project_id=row["project_id"], title=row["title"],
                source=row["source"], body=row["body"], content_hash=row["content_hash"],
            )
            if (any(not isinstance(value, str) or not value.strip()
                    for value in (document.title, document.source, document.body, row["chunking_hash"]))
                    or document.content_hash != hash_text(document.body)
                    or type(row["version"]) is not int or row["version"] < 1):
                raise ValueError("Stored document metadata or body hash is invalid.")
            cursor.execute(READ_SNAPSHOT_CHUNKS_SQL, (doc_id, allowed_project))
            chunks, ids, previous_end = [], set(), 0
            for position, chunk in enumerate(cursor.fetchall()):
                start, end = chunk["start_char"], chunk["end_char"]
                if (chunk["doc_id"] != doc_id or not isinstance(chunk["chunk_id"], UUID)
                        or chunk["chunk_id"] in ids or type(chunk["position"]) is not int
                        or chunk["position"] != position
                        or type(start) is not int or type(end) is not int
                        or not previous_end <= start < end <= len(document.body)
                        or document.body[previous_end:start].strip()
                        or document.body[start:end] != chunk["text"]
                        or not chunk["text"].strip()
                        or hash_text(chunk["text"]) != chunk["text_hash"]):
                    raise ValueError("Stored chunks do not match the document source.")
                chunks.append(ExistingChunk(chunk["chunk_id"], doc_id, position,
                                            chunk["text"], chunk["text_hash"]))
                ids.add(chunk["chunk_id"])
                previous_end = end
            if not chunks or document.body[previous_end:].strip():
                raise ValueError("Stored chunks omit document text.")
            snapshot = DocumentSnapshot(document, row["version"], row["chunking_hash"], tuple(chunks))
    return snapshot


def document_unchanged(document: Document, snapshot: DocumentSnapshot | None,
                       max_tokens: int = DEFAULT_MAX_TOKENS) -> bool:
    """Compare current input with a validated snapshot, including citation metadata.

    True means unchanged at the observed version, not a lock on future updates.
    Does no writes/provider work. Changes to title/source/settings must not be
    hidden by an unchanged body hash.
    """
    settings_hash = chunking_hash(max_tokens)
    if document.content_hash != hash_text(document.body):
        raise ValueError("Document body and hash do not match.")
    if snapshot is None:
        return False
    old = snapshot.document
    if document.doc_id != old.doc_id or document.project_id != old.project_id:
        raise ValueError("Cannot compare different documents or projects.")
    return (document.content_hash == old.content_hash and document.title == old.title
            and document.source == old.source and settings_hash == snapshot.chunking_hash)


def _check_inputs(document: Document, update: ChunkUpdate, new_vectors: dict,
                  allowed_project: str, expected_version: int | None, max_tokens: int):
    if document.project_id != allowed_project or not allowed_project:
        raise PermissionError("Document project does not match the trusted write scope.")
    if expected_version is not None and (type(expected_version) is not int or expected_version < 1):
        raise ValueError("Expected version must be positive, or None for a new document.")
    for value in (document.doc_id, document.project_id, document.title, document.source, document.body):
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Document fields must contain text.")
    if document.content_hash != hash_text(document.body):
        raise ValueError("Document body and hash do not match.")
    settings_hash = chunking_hash(max_tokens)
    if update.doc_id != document.doc_id or not update.chunks:
        raise ValueError("Chunk plan must contain this document's chunks.")
    ids, texts, previous_end = set(), {}, 0
    for position, item in enumerate(update.chunks):
        chunk = item.chunk
        if (not isinstance(item.chunk_id, UUID) or item.chunk_id in ids
                or type(item.is_new) is not bool):
            raise ValueError("Chunk assignments require distinct UUIDs and a new/reused flag.")
        if (type(chunk.position) is not int or chunk.position != position
                or type(chunk.start_char) is not int or type(chunk.end_char) is not int
                or not previous_end <= chunk.start_char < chunk.end_char <= len(document.body)):
            raise ValueError("Chunk positions or source ranges are invalid.")
        if (document.body[previous_end:chunk.start_char].strip()
                or document.body[chunk.start_char:chunk.end_char] != chunk.text
                or hash_text(chunk.text) != chunk.text_hash or not chunk.text.strip()
                or count_tokens(chunk.text) != chunk.token_count or chunk.token_count > max_tokens):
            raise ValueError("Chunks must cover the exact source text within the token limit.")
        ids.add(item.chunk_id)
        texts[chunk.text_hash] = chunk.text
        previous_end = chunk.end_char
    if document.body[previous_end:].strip():
        raise ValueError("Chunks omit source text.")
    if (any(not isinstance(key, UUID) for key in update.removed_ids)
            or len(set(update.removed_ids)) != len(update.removed_ids)
            or ids.intersection(update.removed_ids)):
        raise ValueError("Removed IDs must be distinct and separate from retained IDs.")
    if expected_version is None and (update.removed_ids or any(not item.is_new for item in update.chunks)):
        raise ValueError("A new document cannot reuse or remove existing chunk IDs.")
    if not isinstance(new_vectors, dict) or set(new_vectors) - set(texts):
        raise ValueError("New vectors must belong to this document's exact chunk texts.")
    vectors = {key: validate_vector(vector) for key, vector in new_vectors.items()}
    return settings_hash, texts, vectors


def save_document(connection: Connection, document: Document, update: ChunkUpdate,
                  new_vectors: dict[str, list[float]], *, allowed_project: str,
                  expected_version: int | None,
                  max_tokens: int = DEFAULT_MAX_TOKENS) -> int:
    """Commit one create/update and return its new version; no provider calls.

    Internal trusted-ingestion operation, not a write permission granted by read
    membership. allowed_project must come from trusted operator configuration.
    None means create-only; an integer means update that exact project/version.
    Requires an idle connection so transaction exit is a real commit, not a nested
    savepoint. Finish preparation/read transactions before calling this function.
    Caller owns connection cleanup. Existing embeddings are never overwritten or
    garbage-collected here. Only newly generated vectors need to be supplied.
    """
    settings_hash, texts, vectors = _check_inputs(
        document, update, new_vectors, allowed_project, expected_version, max_tokens)
    if connection.info.transaction_status != TransactionStatus.IDLE:
        raise ValueError("Save requires an idle connection after preparation.")
    with connection.transaction():
        with connection.cursor(row_factory=dict_row) as cursor:
            if expected_version is None:
                cursor.execute(CREATE_DOCUMENT_SQL, (
                    document.doc_id, document.project_id, document.title, document.source,
                    document.body, document.content_hash, settings_hash))
            else:
                cursor.execute(UPDATE_DOCUMENT_SQL, (
                    document.title, document.source, document.body, document.content_hash,
                    settings_hash, document.doc_id, allowed_project, expected_version))
            row = cursor.fetchone()
            if row is None:
                raise DocumentConflictError("Document changed; prepare the update again.")
            version = row["version"]
            if type(version) is not int or version != (1 if expected_version is None else expected_version + 1):
                raise ValueError("Saved document version is invalid.")

            cursor.execute(READ_CHUNKS_SQL, (document.doc_id,))
            rows = cursor.fetchall()
            current = {row["chunk_id"]: row for row in rows}
            retained = {item.chunk_id for item in update.chunks if not item.is_new}
            if (len(current) != len(rows) or set(current) != retained | set(update.removed_ids)
                    or any(row["doc_id"] != document.doc_id for row in rows)):
                raise DocumentConflictError("Stored chunks do not match the prepared update.")
            if any(current[item.chunk_id]["text_hash"] != item.chunk.text_hash
                   for item in update.chunks if not item.is_new):
                raise DocumentConflictError("A reused chunk's text changed.")

            if vectors:
                cursor.executemany(INSERT_EMBEDDING_SQL,
                                   [(key, texts[key], vectors[key]) for key in sorted(vectors)])
            cursor.execute(READ_EMBEDDING_TEXTS_SQL, (sorted(texts),))
            rows = cursor.fetchall()
            stored_texts = {row["text_hash"]: row["text"] for row in rows}
            if len(stored_texts) != len(rows) or stored_texts != texts:
                raise ValueError("Required embeddings are missing or their text does not match.")

            if update.removed_ids:
                cursor.execute(DELETE_CHUNKS_SQL, (document.doc_id, list(update.removed_ids)))
                if cursor.rowcount != len(update.removed_ids):
                    raise DocumentConflictError("Obsolete chunks changed before removal.")
            moves, inserts = [], []
            for item in update.chunks:
                chunk = item.chunk
                location = (chunk.position, chunk.start_char, chunk.end_char)
                if item.is_new:
                    inserts.append((item.chunk_id, document.doc_id, *location, chunk.text_hash))
                else:
                    old = current[item.chunk_id]
                    if location != (old["position"], old["start_char"], old["end_char"]):
                        moves.append((*location, item.chunk_id, document.doc_id, chunk.text_hash))
            if moves:
                cursor.executemany(UPDATE_CHUNK_SQL, moves)
                if cursor.rowcount != len(moves):
                    raise DocumentConflictError("Reused chunks changed before moving.")
            if inserts:
                cursor.executemany(INSERT_CHUNK_SQL, inserts)
                if cursor.rowcount != len(inserts):
                    raise DocumentConflictError("Not all new chunks were inserted.")
    return version
