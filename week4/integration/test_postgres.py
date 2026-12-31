"""Real SQL checks with synthetic vectors; skipped without explicit database opt-in."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
from threading import Barrier

from fastapi.testclient import TestClient
import psycopg
from psycopg.pq import TransactionStatus
import pytest

from week4 import admin, api, auth
from week4.infra import database, embeddings
from week4.ingestion import pipeline, storage
from week4.rag import search
from week4.ingestion.chunking import chunk_text
from week4.ingestion.documents import PROJECT_ROOT, Document, hash_text
from week4.ingestion.update_plan import plan_chunk_update

pytestmark = pytest.mark.week4_postgres
E1 = [1.0] + [0.0] * 1535
E2 = [0.0, 1.0] + [0.0] * 1534


def document(doc_id, project_id, *paragraphs):
    body = "".join(text + "\n\n" for text in paragraphs)
    return Document(doc_id, project_id, doc_id, body, "postgres_fixture.json", hash_text(body))


def snapshot(db, doc):
    with db.connect() as connection:
        return storage.read_document_snapshot(connection, doc.doc_id, doc.project_id)


def prepared(db, doc, old=None, *, max_tokens=2, vector=None):
    chunks = chunk_text(doc.body, max_tokens)
    update = plan_chunk_update(doc.doc_id, list(old.chunks) if old else [], chunks)
    with db.connect() as connection:
        existing = embeddings.plan_embeddings(connection, chunks)
    return update, {key: list(E1 if vector is None else vector) for key in existing.missing}


def save(db, doc, old=None, *, max_tokens=2, vector=None):
    update, vectors = prepared(db, doc, old, max_tokens=max_tokens, vector=vector)
    with db.connect() as connection:
        return storage.save_document(connection, doc, update, vectors, allowed_project=doc.project_id,
                                     expected_version=old.version if old else None, max_tokens=max_tokens)


def test_save_commits_before_return_and_is_visible_on_another_connection(postgres_database):
    db = postgres_database
    doc = document("DOC-A", "ALPHA", "A")
    update, vectors = prepared(db, doc)
    with db.connect() as connection:
        assert storage.save_document(connection, doc, update, vectors, allowed_project="ALPHA",
                                     expected_version=None, max_tokens=2) == 1
        assert connection.info.transaction_status == TransactionStatus.IDLE
        assert snapshot(db, doc).document == doc


def test_actual_pipeline_reorders_cached_chunks_and_preserves_other_project(postgres_database, monkeypatch):
    db = postgres_database
    alpha, beta = document("DOC-A", "ALPHA", "A", "B"), document("DOC-B", "BETA", "B")
    save(db, alpha)
    save(db, beta)
    before, beta_before = snapshot(db, alpha), snapshot(db, beta)
    changed = document("DOC-A", "ALPHA", "B", "A")
    monkeypatch.setattr(database, "connect_database", db.connect)
    report = pipeline.ingest_document(changed, allowed_project="ALPHA", max_tokens=2)
    after = snapshot(db, changed)
    assert report.status == "updated" and report.version == 2
    assert report.requests == report.generated_vectors == 0
    assert [chunk.chunk_id for chunk in after.chunks] == [before.chunks[1].chunk_id, before.chunks[0].chunk_id]
    assert snapshot(db, beta) == beta_before


def test_duplicate_occurrences_moves_addition_and_removal_commit_with_deferred_positions(postgres_database):
    db = postgres_database
    old_doc = document("DOC-A", "ALPHA", "A", "A", "B", "D")
    save(db, old_doc)
    old = snapshot(db, old_doc)
    new_doc = document("DOC-A", "ALPHA", "A", "B", "A", "C")
    save(db, new_doc, old)
    new = snapshot(db, new_doc)
    assert [chunk.chunk_id for chunk in new.chunks[:3]] == [old.chunks[i].chunk_id for i in (0, 2, 1)]
    assert new.chunks[3].chunk_id not in {chunk.chunk_id for chunk in old.chunks}
    with db.connect() as connection:
        assert connection.execute("SELECT 1 FROM week4.document_chunks WHERE chunk_id = %s",
                                  (old.chunks[3].chunk_id,)).fetchone() is None
        # Unreferenced vectors are retained, not silently garbage-collected.
        assert connection.execute("SELECT 1 FROM week4.embeddings WHERE text_hash = %s",
                                  (old.chunks[3].text_hash,)).fetchone() is not None


def test_stale_update_changes_neither_current_document_nor_cached_embeddings(postgres_database):
    db = postgres_database
    original = document("DOC-A", "ALPHA", "A", "B")
    save(db, original)
    old = snapshot(db, original)
    winner = document("DOC-A", "ALPHA", "A", "C")
    save(db, winner, old)
    stale_doc = document("DOC-A", "ALPHA", "B", "D")
    update, vectors = prepared(db, stale_doc, old)
    with db.connect() as connection:
        with pytest.raises(storage.DocumentConflictError):
            storage.save_document(connection, stale_doc, update, vectors, allowed_project="ALPHA",
                                  expected_version=old.version, max_tokens=2)
        assert connection.info.transaction_status == TransactionStatus.IDLE
    assert snapshot(db, winner).document == winner
    with db.connect() as connection:
        assert connection.execute("SELECT 1 FROM week4.embeddings WHERE text_hash = %s", (hash_text("D\n\n"),)).fetchone() is None


def test_two_concurrent_writers_have_one_winner_without_overwriting_it(postgres_database):
    db = postgres_database
    original = document("DOC-A", "ALPHA", "A")
    save(db, original)
    old = snapshot(db, original)
    candidates = [document("DOC-A", "ALPHA", "B"), document("DOC-A", "ALPHA", "C")]
    plans = [prepared(db, doc, old) for doc in candidates]
    ready = Barrier(2)
    def write(index):
        with db.connect() as connection:
            ready.wait(timeout=5)
            try:
                storage.save_document(connection, candidates[index], *plans[index], allowed_project="ALPHA",
                                      expected_version=old.version, max_tokens=2)
                return index
            except storage.DocumentConflictError:
                return None
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(write, range(2)))
    winners = [index for index in results if index is not None]
    assert len(winners) == 1
    current = snapshot(db, original)
    assert current.version == 2 and current.document == candidates[winners[0]]


def test_late_sql_failure_rolls_back_document_chunks_and_new_vector_together(postgres_database):
    db = postgres_database
    original = document("DOC-A", "ALPHA", "A", "B")
    save(db, original)
    old = snapshot(db, original)
    with db.connect() as connection:
        connection.execute("""CREATE FUNCTION week4.reject_chunk() RETURNS trigger LANGUAGE plpgsql AS $$
                              BEGIN RAISE EXCEPTION 'Synthetic late insert failure'; END; $$""")
        connection.execute("""CREATE TRIGGER reject_chunk BEFORE INSERT ON week4.document_chunks
                              FOR EACH ROW EXECUTE FUNCTION week4.reject_chunk()""")
    changed = document("DOC-A", "ALPHA", "A", "C")
    update, vectors = prepared(db, changed, old)
    with db.connect() as connection:
        with pytest.raises(psycopg.errors.RaiseException):
            storage.save_document(connection, changed, update, vectors, allowed_project="ALPHA",
                                  expected_version=old.version, max_tokens=2)
        assert connection.info.transaction_status == TransactionStatus.IDLE
        assert snapshot(db, original) == old
    with db.connect() as connection:
        assert connection.execute("SELECT 1 FROM week4.embeddings WHERE text_hash = %s", (hash_text("C\n\n"),)).fetchone() is None


def test_cosine_ranking_filters_project_before_top_k_and_keeps_unicode_source(postgres_database):
    db = postgres_database
    alpha = document("ALPHA-NEAR", "ALPHA", "Ngày phát hành: 2026-12-03. 🚀")
    other_alpha = document("ALPHA-FAR", "ALPHA", "Different ALPHA passage.")
    beta = document("BETA-EXACT", "BETA", "A closer but unauthorized BETA passage.")
    save(db, alpha, max_tokens=500, vector=[0.8, 0.6] + [0.0] * 1534)
    save(db, other_alpha, max_tokens=500, vector=E2)
    save(db, beta, max_tokens=500, vector=E1)
    with db.connect() as connection:
        hits = search.search_project(connection, user_id="pg-reader-a", project_id="ALPHA", query_vector=E1, top_k=1)
    assert len(hits) == 1 and hits[0].doc_id == alpha.doc_id
    assert hits[0].distance == pytest.approx(0.2, abs=1e-6)
    assert hits[0].text == alpha.body and hits[0].end_char == len(alpha.body)


@pytest.mark.parametrize("project", ["BETA", "ALPHA' OR true --", "UNKNOWN"])
def test_actual_membership_lookup_denies_foreign_or_sql_like_project(postgres_database, project):
    with postgres_database.connect() as connection:
        with pytest.raises(PermissionError):
            search.search_project(connection, user_id="pg-reader-a", project_id=project, query_vector=E1)


@pytest.mark.parametrize("change", ["membership", "active_user"])
def test_next_real_search_observes_revocation(postgres_database, change):
    db = postgres_database
    doc = document("DOC-A", "ALPHA", "A")
    save(db, doc)
    with db.connect() as connection:
        assert search.search_project(connection, user_id="pg-reader-a", project_id="ALPHA", query_vector=E1)
    with db.connect() as connection:
        if change == "membership":
            connection.execute("DELETE FROM week4.project_memberships WHERE user_id = 'pg-reader-a' AND project_id = 'ALPHA'")
        else:
            connection.execute("UPDATE week4.app_users SET is_active = false WHERE user_id = 'pg-reader-a'")
    with db.connect() as connection:
        with pytest.raises(PermissionError):
            search.search_project(connection, user_id="pg-reader-a", project_id="ALPHA", query_vector=E1)


def test_shared_vectors_are_not_overwritten_and_document_delete_cascades_only_its_chunks(postgres_database):
    db = postgres_database
    alpha, beta = document("DOC-A", "ALPHA", "Shared"), document("DOC-B", "BETA", "Shared")
    save(db, alpha, max_tokens=500, vector=E1)
    chunks = chunk_text(beta.body)
    update = plan_chunk_update(beta.doc_id, [], chunks)
    with db.connect() as connection:
        storage.save_document(connection, beta, update, {chunks[0].text_hash: E2},
                              allowed_project="BETA", expected_version=None)
    old_beta = snapshot(db, beta)
    with db.connect() as connection:
        cached = embeddings.plan_embeddings(connection, chunks)
        assert cached.reused[chunks[0].text_hash] == E1
        connection.execute("DELETE FROM week4.documents WHERE doc_id = %s AND project_id = %s", (alpha.doc_id, "ALPHA"))
    assert snapshot(db, alpha) is None and snapshot(db, beta) == old_beta
    with db.connect() as connection:
        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            with connection.transaction():
                connection.execute("DELETE FROM week4.embeddings WHERE text_hash = %s", (chunks[0].text_hash,))
        assert connection.info.transaction_status == TransactionStatus.IDLE


@pytest.mark.parametrize("vector,error", [([0.0] * 1536, psycopg.errors.CheckViolation), ([1.0] * 3, psycopg.DataError)])
def test_database_enforces_vector_shape_and_nonzero_value(postgres_database, vector, error):
    with postgres_database.connect() as connection:
        with pytest.raises(error):
            with connection.transaction():
                connection.execute("INSERT INTO week4.embeddings VALUES (%s, %s, %s::vector)",
                                   (hash_text("Invalid"), "Invalid", json.dumps(vector)))


def test_bearer_identity_and_spoofed_headers_with_real_postgres_without_a_model(postgres_database, monkeypatch):
    db = postgres_database
    monkeypatch.setattr(database, "connect_database", db.connect)
    admin.seed_negative_tests()
    fixture = json.loads((PROJECT_ROOT / "data/week4/negative/cases.json").read_text(encoding="utf-8"))
    case = next(case for case in fixture["cases"] if case["case_id"] == "W4-NEG-05")
    token = "A" * 43  # Public synthetic credential, valid only in this fresh disposable schema.
    with db.connect() as connection:
        connection.execute("INSERT INTO week4.access_tokens (token_hash, user_id, expires_at) VALUES (%s, %s, %s)",
                           (auth.hash_token(token), case["actor_user_id"], datetime.now(timezone.utc) + timedelta(hours=1)))
    with TestClient(api.app) as http:
        response = http.post("/ask", json={"project_id": case["project_id"], "question": case["question"]},
                             headers={"Authorization": f"Bearer {token}", **case["headers"]})
    assert response.status_code == 403
    assert response.json() == {"detail": "Project access denied."}
    assert "claims" not in response.json() and token not in response.text
