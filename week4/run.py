"""Small operator CLI. Preview is offline; writes and provider calls are explicit."""

import argparse
from dataclasses import asdict
from datetime import datetime, timezone
import json
from pathlib import Path
from uuid import uuid4

from week4 import admin
from week4.infra import costs, embeddings
from week4.ingestion import pipeline
from week4.ingestion.chunking import DEFAULT_MAX_TOKENS, chunk_text, chunking_hash
from week4.ingestion.documents import Document, PROJECT_ROOT, hash_text, load_documents
from week4.infra.provider import create_client as create_provider_client
from week4.ingestion.saved_embeddings import load_saved_vectors

DEFAULT_INPUT = PROJECT_ROOT / "data/week4/course_documents.json"
RUNS_ROOT = Path(__file__).resolve().parent / "runs"


def select_documents(path: Path, project: str) -> list[Document]:
    documents = [doc for doc in load_documents(path) if doc.project_id == project]
    if not documents:
        raise ValueError("No documents match the requested project.")
    return documents


def preview(documents: list[Document], max_tokens: int = DEFAULT_MAX_TOKENS) -> dict:
    """A cold-cache estimate, not a database check or spending authorization."""
    rows, unique = [], {}
    for doc in documents:
        chunks = chunk_text(doc.body, max_tokens)
        unique.update({chunk.text_hash: chunk for chunk in chunks})
        rows.append({"doc_id": doc.doc_id, "characters": len(doc.body), "chunks": len(chunks)})
    return {"documents": rows, "total_chunks": sum(row["chunks"] for row in rows),
            "unique_texts": len(unique),
            "cold_cache_input_tokens": sum(chunk.token_count for chunk in unique.values()),
            "chunking_hash": chunking_hash(max_tokens), "provider_requests": 0, "database_calls": 0}


def ingest_file(path: Path, *, project: str, allow_provider: bool = False,
                max_new_texts: int = 0, max_input_tokens: int = 0,
                max_tokens: int = DEFAULT_MAX_TOKENS, embedding_cache: Path | None = None,
                cache_project: str | None = None) -> dict:
    """Write selected documents one at a time; cap provider work across the file.

    Stops on the first failure or unknown usage. Earlier successful documents stay
    committed. A retry must use a new run; there is no automatic retry/resume.
    """
    if (type(max_new_texts) is not int or max_new_texts < 0
            or type(max_input_tokens) is not int or max_input_tokens < 0):
        raise ValueError("Limits must be nonnegative integers.")
    if allow_provider:
        if not max_new_texts or not max_input_tokens:
            raise ValueError("Provider work requires positive text and input-token limits.")
    elif max_new_texts or max_input_tokens:
        raise ValueError("Provider limits require explicit --allow-provider.")
    documents = select_documents(path, project)
    settings = chunking_hash(max_tokens)
    # Validate every selected document before opening a database connection.
    preview(documents, max_tokens)
    if cache_project is not None and embedding_cache is None:
        raise ValueError("A cache project requires a selected embedding cache directory.")
    cache_options = {"source_project": cache_project} if cache_project is not None else {}
    saved_vectors = load_saved_vectors(embedding_cache, documents, max_tokens, **cache_options) if embedding_cache is not None else None
    directory = RUNS_ROOT / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid4().hex[:12])
    directory.mkdir(parents=True, exist_ok=False)
    cost_log = costs.CostLog(directory)
    metadata = {"source": documents[0].source, "source_sha256": hash_text(path.read_text(encoding="utf-8")),
                "documents": [{"doc_id": doc.doc_id, "content_hash": doc.content_hash} for doc in documents],
                "project_id": project, "model": embeddings.EMBEDDING_MODEL,
                "dimensions": embeddings.EMBEDDING_DIMENSIONS, "chunking_hash": settings,
                "allow_provider": allow_provider, "max_new_texts": max_new_texts,
                "max_input_tokens": max_input_tokens,
                "saved_cache_vectors": len(saved_vectors) if saved_vectors is not None else 0,
                "cache_source_project": cache_project}
    (directory / "input.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    client = None
    remaining_texts, remaining_tokens = max_new_texts, max_input_tokens
    outcomes, stopped = {}, None
    cleanup_error = None
    try:
        with (directory / "documents.jsonl").open("x", encoding="utf-8") as output:
            for doc in documents:
                if stopped:
                    row = {"doc_id": doc.doc_id, "status": "not_run", "reason": stopped}
                else:
                    try:
                        if allow_provider and client is None:
                            client = create_provider_client()
                        cache_options = {"saved_vectors": saved_vectors} if saved_vectors is not None else {}
                        report = pipeline.ingest_document(
                            doc, allowed_project=project, client=client,
                            max_new_texts=remaining_texts, max_input_tokens=remaining_tokens,
                            max_tokens=max_tokens, cost_log=cost_log, **cache_options)
                    except pipeline.IngestionFailure as error:
                        report = error.report
                        if error.prepared_vectors:
                            texts = {chunk.text_hash: chunk.text for chunk in chunk_text(doc.body, max_tokens)}
                            artifact = {"doc_id": doc.doc_id, "model": embeddings.EMBEDDING_MODEL,
                                        "dimensions": embeddings.EMBEDDING_DIMENSIONS,
                                        "embeddings": [{"text_hash": key, "text": texts[key], "vector": vector}
                                                       for key, vector in error.prepared_vectors.items()]}
                            (directory / "prepared_vectors.json").write_text(
                                json.dumps(artifact) + "\n", encoding="utf-8")
                    except Exception as error:
                        report = pipeline.IngestionReport(doc.doc_id, status="failed", stage="setup",
                                                          error_type=type(error).__name__)
                    row = asdict(report)
                    remaining_texts -= report.generated_vectors
                    if report.requests:
                        remaining_tokens -= max(report.planned_input_tokens, report.known_input_tokens)
                    if report.status == "failed":
                        stopped = "previous_document_failed"
                    elif report.input_tokens is None:
                        stopped = "provider_usage_unknown"
                    elif remaining_texts < 0 or remaining_tokens < 0:
                        stopped = "provider_limit_exceeded"
                outcomes[row["status"]] = outcomes.get(row["status"], 0) + 1
                output.write(json.dumps(row) + "\n")
                output.flush()
    finally:
        if client is not None:
            try:
                client.close()
            except Exception as error:
                cleanup_error = type(error).__name__
    summary = {"run_directory": str(directory), "project_id": project, "outcomes": outcomes,
               "stopped": stopped, "remaining_new_texts": remaining_texts,
               "remaining_input_tokens": remaining_tokens, "cleanup_error": cleanup_error,
               "costs": costs.summarize(directory)}
    (directory / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init-db", help="Create initial Week 4 tables; never reset data")
    commands.add_parser("migrate-auth", help="Add password login to existing accounts without resetting data")
    commands.add_parser("seed-demo", help="Grant synthetic demo users project read access")
    commands.add_parser("seed-negative-tests", help="Add isolated negative-test projects and readers")
    commands.add_parser("seed-long-tests", help="Add isolated long-test projects and readers")
    issue = commands.add_parser("issue-token", help="Issue a private token file for an active user")
    issue.add_argument("user_id")
    issue.add_argument("--hours", type=int, default=admin.TOKEN_LIFETIME_HOURS)
    revoke = commands.add_parser("revoke-token")
    revoke.add_argument("token_hash")
    for name in ("preview", "ingest"):
        command = commands.add_parser(name)
        command.add_argument("path", type=Path, nargs="?", default=DEFAULT_INPUT)
        command.add_argument("--project", required=True)
        command.add_argument("--chunk-tokens", type=int, default=DEFAULT_MAX_TOKENS)
        if name == "ingest":
            command.add_argument("--embedding-cache", type=Path)
            command.add_argument("--cache-project", help="Original project label in the trusted saved embedding cache")
            command.add_argument("--allow-provider", action="store_true")
            command.add_argument("--max-new-texts", type=int, default=0)
            command.add_argument("--max-input-tokens", type=int, default=0)
    args = parser.parse_args(argv)
    try:
        if args.command == "preview":
            result = preview(select_documents(args.path, args.project), args.chunk_tokens)
        elif args.command == "ingest":
            result = ingest_file(args.path, project=args.project, allow_provider=args.allow_provider,
                                 max_new_texts=args.max_new_texts, max_input_tokens=args.max_input_tokens,
                                 max_tokens=args.chunk_tokens, embedding_cache=args.embedding_cache,
                                 cache_project=args.cache_project)
        elif args.command == "init-db":
            admin.initialize_database()
            result = {"status": "initialized"}
        elif args.command == "migrate-auth":
            admin.migrate_auth()
            result = {"status": "auth_migrated"}
        elif args.command == "seed-demo":
            admin.seed_demo()
            result = {"status": "seeded"}
        elif args.command == "seed-negative-tests":
            admin.seed_negative_tests()
            result = {"status": "negative_test_memberships_seeded"}
        elif args.command == "seed-long-tests":
            admin.seed_long_tests()
            result = {"status": "long_test_memberships_seeded"}
        elif args.command == "issue-token":
            result = admin.issue_token(args.user_id, hours=args.hours)
        else:
            result = {"revoked": admin.revoke_token(args.token_hash)}
    except Exception as error:
        # Do not echo raw driver/provider messages, URLs, credentials or document text.
        print(json.dumps({"status": "failed", "error_type": type(error).__name__}))
        return 1
    print(json.dumps(result, indent=2))
    return int(bool(result.get("stopped")))


if __name__ == "__main__":
    raise SystemExit(main())
