"""Connect per-document ingestion steps without enabling live work on import."""

from dataclasses import dataclass

from openai import OpenAI

from week4.infra import costs, database, embeddings
from week4.ingestion import storage
from week4.ingestion.chunking import DEFAULT_MAX_TOKENS, chunk_text, chunking_hash
from week4.ingestion.documents import Document, hash_text
from week4.ingestion.update_plan import plan_chunk_update


@dataclass
class IngestionReport:
    doc_id: str
    status: str = "running"
    stage: str = "validation"
    version: int | None = None
    chunk_count: int = 0
    reused_chunks: int = 0
    new_chunks: int = 0
    removed_chunks: int = 0
    reused_vectors: int = 0
    file_reused_vectors: int = 0
    missing_vectors: int = 0
    generated_vectors: int = 0
    planned_input_tokens: int = 0
    requests: int = 0
    input_tokens: int | None = 0
    known_input_tokens: int = 0
    error_type: str | None = None


class IngestionFailure(RuntimeError):
    """Safe failure evidence and validated new vectors; caller decides what to retain."""

    def __init__(self, report: IngestionReport, prepared_vectors: dict[str, list[float]]):
        super().__init__(f"Ingestion failed during {report.stage} ({report.error_type}).")
        self.report = report
        self.prepared_vectors = dict(prepared_vectors)


def _batches(missing: dict[str, str], token_counts: dict[str, int]):
    batch, total = {}, 0
    for key, text in missing.items():
        tokens = token_counts[key]
        if batch and (len(batch) == embeddings.MAX_BATCH_TEXTS
                      or total + tokens > embeddings.MAX_BATCH_TOKENS):
            yield batch
            batch, total = {}, 0
        batch[key] = text
        total += tokens
    if batch:
        yield batch


def _record_usage(report: IngestionReport, tokens: int | None) -> None:
    if tokens is None:
        report.input_tokens = None
    else:
        report.known_input_tokens += tokens
        if report.input_tokens is not None:
            report.input_tokens += tokens


def ingest_document(document: Document, *, allowed_project: str,
                    client: OpenAI | None = None, max_new_texts: int = 0,
                    max_input_tokens: int = 0,
                    max_tokens: int = DEFAULT_MAX_TOKENS,
                    saved_vectors: dict[str, list[float]] | None = None,
                    cost_log: costs.CostLog | None = None) -> IngestionReport:
    """Run one trusted ingestion job. Limits apply to this document, not a whole run.

    The caller must authorize writes and any real provider work. Read membership
    is not write authorization. Connections close before provider work; save uses
    a fresh connection. No automatic retry or silent re-preparation on conflicts.
    Failures keep counts/stage and any successfully generated vectors in memory,
    not durable files; there is no automatic resume or client construction here.
    """
    report = IngestionReport(document.doc_id)
    generated = {}
    file_vectors = {}
    try:
        if not isinstance(allowed_project, str) or not allowed_project.strip() or document.project_id != allowed_project:
            raise PermissionError("Document project does not match the trusted write scope.")
        if any(not isinstance(value, str) or not value.strip()
               for value in (document.doc_id, document.title, document.source, document.body)):
            raise ValueError("Document fields must contain text.")
        if document.content_hash != hash_text(document.body):
            raise ValueError("Document body and hash do not match.")
        chunking_hash(max_tokens)
        if saved_vectors is not None and not isinstance(saved_vectors, dict):
            raise ValueError("Saved vectors must map exact text hashes to trusted vectors.")
        if (type(max_new_texts) is not int or max_new_texts < 0
                or type(max_input_tokens) is not int or max_input_tokens < 0):
            raise ValueError("Embedding limits must be nonnegative integers.")

        report.stage = "read"
        with database.connect_database() as connection:
            snapshot = storage.read_document_snapshot(connection, document.doc_id, allowed_project)
        report.version = snapshot.version if snapshot else None
        report.stage = "compare"
        if storage.document_unchanged(document, snapshot, max_tokens):
            report.status, report.stage = "unchanged", "done"
            report.chunk_count = report.reused_chunks = len(snapshot.chunks)
            return report

        report.stage = "chunk"
        chunks = chunk_text(document.body, max_tokens)
        update = plan_chunk_update(document.doc_id, list(snapshot.chunks) if snapshot else [], chunks)
        report.chunk_count = len(chunks)
        report.new_chunks = sum(item.is_new for item in update.chunks)
        report.reused_chunks = len(chunks) - report.new_chunks
        report.removed_chunks = len(update.removed_ids)

        report.stage = "embedding_lookup"
        with database.connect_database() as connection:
            connection.read_only = True
            plan = embeddings.plan_embeddings(connection, chunks)
        file_vectors = {key: embeddings.validate_vector(saved_vectors[key]) for key in plan.missing
                        if saved_vectors is not None and key in saved_vectors}
        plan = embeddings.EmbeddingPlan(plan.reused, {key: text for key, text in plan.missing.items()
                                                      if key not in file_vectors})
        report.reused_vectors, report.missing_vectors = len(plan.reused), len(plan.missing)
        report.file_reused_vectors = len(file_vectors)
        token_counts = {chunk.text_hash: chunk.token_count for chunk in chunks}
        report.planned_input_tokens = sum(token_counts[key] for key in plan.missing)

        report.stage = "embedding_budget"
        if len(plan.missing) > max_new_texts or report.planned_input_tokens > max_input_tokens:
            raise PermissionError("Missing embeddings exceed this document's enabled limits.")
        if any(token_counts[key] > embeddings.MAX_TEXT_TOKENS for key in plan.missing):
            raise ValueError("A chunk exceeds the embedding input limit.")
        if plan.missing and client is None:
            raise ValueError("An embedding client is required for missing vectors.")

        report.stage = "embedding_request"
        for batch in _batches(plan.missing, token_counts):
            report.requests += 1
            try:
                result = embeddings.create_missing_embeddings(
                    client, batch, max_texts=len(batch),
                    max_input_tokens=sum(token_counts[key] for key in batch),
                    cost_log=cost_log, reference_id=document.doc_id, project_id=allowed_project)
            except embeddings.EmbeddingRequestError as error:
                _record_usage(report, error.input_tokens)
                raise
            _record_usage(report, result.input_tokens)
            generated.update(result.vectors)
            report.generated_vectors = len(generated)
            if report.known_input_tokens > max_input_tokens:
                raise PermissionError("Reported provider usage exceeded the enabled token limit.")

        report.stage = "save"
        with database.connect_database() as connection:
            report.version = storage.save_document(
                connection, document, update, {**file_vectors, **generated}, allowed_project=allowed_project,
                expected_version=snapshot.version if snapshot else None, max_tokens=max_tokens)
        report.status = "updated" if snapshot else "created"
        report.stage = "done"
        return report
    except Exception as error:
        report.status, report.error_type = "failed", type(error).__name__
        raise IngestionFailure(report, {**file_vectors, **generated}) from None
