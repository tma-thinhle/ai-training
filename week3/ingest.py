"""Coordinate chunk embedding and ingestion."""

import json
from pathlib import Path


from week3.documents import PROJECT_ROOT
from psycopg.rows import dict_row
from time import perf_counter

from week3.embeddings import EMBEDDING_DIMENSIONS, EMBEDDING_MODEL, create_client, embed_text, embedding_fingerprint, new_embedding_stats
from week3.storage import connect_database, save_chunk
from week3.verify import READ_INDEX_SQL, compare_index, expected_rows

CHUNK_CACHE = PROJECT_ROOT / "week3/cache/chunk_embeddings"

MANIFEST_PATH = PROJECT_ROOT / "data/documents/manifest.json"


def load_manifest(path: Path = MANIFEST_PATH) -> list[dict]:
    entries = json.loads(path.read_text(encoding="utf-8"))
    validate_manifest(entries)
    return entries


def validate_manifest(entries: list[dict]) -> None:
    if not isinstance(entries, list) or not entries:
        raise ValueError("Manifest must be a nonempty list.")
    doc_ids = set()
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("Each manifest entry must be an object.")
        for field in ["doc_id", "project_id", "title", "path"]:
            if not isinstance(entry.get(field), str) or not entry[field].strip():
                raise ValueError(f"Manifest entry requires a nonblank {field}.")
        if entry["doc_id"] in doc_ids:
            raise ValueError("Manifest document IDs must be unique.")
        doc_ids.add(entry["doc_id"])
        source = Path(entry["path"])
        resolved = (PROJECT_ROOT / source).resolve()
        if source.is_absolute() or not resolved.is_relative_to(PROJECT_ROOT):
            raise ValueError("Document paths must stay inside the repository.")
        if resolved.suffix.lower() not in {".md", ".txt", ".pdf"}:
            raise ValueError("Manifest supports only Markdown, TXT, and PDF files.")
        if not resolved.is_file():
            raise ValueError("Manifest source file does not exist.")


def chunk_vector(client, chunk: dict, directory: Path, stats: dict) -> list[float]:
    from week3 import evaluate
    vector = evaluate.load_query_vector(directory, chunk["text"], chunk["project_id"])
    if vector is not None:
        stats["reused_chunks"] += 1
        return vector
    vector = embed_text(client, chunk["text"], stats)
    path = evaluate.query_cache_path(directory, chunk["text"], chunk["project_id"])
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as output:
        json.dump({
            "project_id": chunk["project_id"], "model": EMBEDDING_MODEL,
            "dimensions": EMBEDDING_DIMENSIONS, "fingerprint": embedding_fingerprint(chunk["text"]),
            "embedding": vector,
        }, output, allow_nan=False)
    return vector


def replace_active_index(chunks: list[dict], vectors: list[list[float]]) -> dict:
    """Delete the previous corpus and insert the next one in a single transaction."""
    expected = expected_rows(chunks)
    if len(chunks) != len(vectors):
        raise ValueError("Each prepared chunk requires one vector.")
    with connect_database() as connection:
        with connection.cursor() as cursor:
            cursor.execute("LOCK TABLE document_chunks IN EXCLUSIVE MODE")
            cursor.execute("DELETE FROM document_chunks")
            removed = cursor.rowcount
        for chunk, vector in zip(chunks, vectors):
            save_chunk(connection, chunk, vector, EMBEDDING_MODEL)
        with connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(READ_INDEX_SQL)
            check = compare_index(expected, cursor.fetchall())
        if not check["matches_manifest"]:
            raise ValueError("Replacement verification failed; rolling back.")
    return {"removed_chunks": removed, "inserted_chunks": len(chunks), "committed": True,
            "backup_created": False, "replacement": "transactional_delete_then_insert"}


def ingest_chunks(chunks: list[dict], directory: Path, cache: Path) -> dict:
    started = perf_counter()
    report = {"status": "running", "phase": "database_preflight", "activity": new_embedding_stats()}
    try:
        with connect_database() as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1 FROM document_chunks LIMIT 1")
        report["phase"] = "embeddings"
        with create_client() as client:
            vectors = [chunk_vector(client, chunk, cache, report["activity"]) for chunk in chunks]
        report["phase"] = "replace_active_index"
        report["replacement"] = replace_active_index(chunks, vectors)
        report.update(status="completed", phase="finished")
    except KeyboardInterrupt:
        report["status"] = "interrupted"
        raise
    except Exception as error:
        report.update(status="failed", error_type=type(error).__name__)
    finally:
        report["elapsed_seconds"] = perf_counter() - started
        (directory / "ingestion.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8",
        )
    return report

