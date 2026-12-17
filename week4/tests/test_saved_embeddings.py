"""Strict saved-cache reuse, independent of any Week 3 application imports."""

from dataclasses import replace
from hashlib import sha256
import json

import pytest

from week4.infra import embeddings
from week4.ingestion import saved_embeddings
from week4.ingestion.chunking import chunk_text
from week4.ingestion.documents import Document, hash_text

VECTOR = [1.0] + [0.0] * 1535


def fixture(tmp_path, *, text="Exact text.\n\n", project="ALPHA"):
    doc = Document("DOC-1", project, "Plan", text, "documents.json", hash_text(text))
    fingerprint = sha256(json.dumps({"dimensions": 1536, "model": "text-embedding-3-small", "text": text},
                                   ensure_ascii=False).encode("utf-8")).hexdigest()
    path = tmp_path / project / (fingerprint + ".json")
    path.parent.mkdir(parents=True, exist_ok=True)
    entry = {"project_id": project, "model": embeddings.EMBEDDING_MODEL, "dimensions": 1536,
             "fingerprint": fingerprint, "embedding": VECTOR}
    path.write_text(json.dumps(entry), encoding="utf-8")
    return doc, path, entry


def test_exact_record_reuses_vector_and_changes_to_whitespace_do_not_match(tmp_path):
    doc, _, _ = fixture(tmp_path)
    assert saved_embeddings.load_saved_vectors(tmp_path, [doc]) == {hash_text(doc.body): VECTOR}
    changed = replace(doc, body=doc.body.rstrip(), content_hash=hash_text(doc.body.rstrip()))
    assert saved_embeddings.load_saved_vectors(tmp_path, [changed]) == {}


@pytest.mark.parametrize("change", ["model", "dimensions", "fingerprint", "project_id", "embedding"])
def test_wrong_metadata_or_corrupt_vectors_fail_instead_of_silent_regeneration(tmp_path, change):
    doc, path, entry = fixture(tmp_path)
    entry[change] = [0.0] * 1536 if change == "embedding" else "wrong"
    path.write_text(json.dumps(entry), encoding="utf-8")
    with pytest.raises(ValueError):
        saved_embeddings.load_saved_vectors(tmp_path, [doc])


def test_missing_file_is_a_miss_but_a_missing_directory_is_an_error(tmp_path):
    doc, path, _ = fixture(tmp_path)
    path.unlink()
    assert saved_embeddings.load_saved_vectors(tmp_path, [doc]) == {}
    with pytest.raises(ValueError):
        saved_embeddings.load_saved_vectors(tmp_path / "absent", [doc])


def test_project_path_cannot_escape_selected_cache_root(tmp_path):
    body = "Exact text."
    doc = Document("DOC-1", "../outside", "Plan", body, "documents.json", hash_text(body))
    with pytest.raises(ValueError, match="within"):
        saved_embeddings.load_saved_vectors(tmp_path, [doc])
