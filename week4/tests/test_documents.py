"""Use actual JSON files to check document loading and exact text identity."""

import json
from pathlib import Path

import pytest

from week4.ingestion.documents import hash_text, load_documents

DEMO_PATH = Path(__file__).resolve().parents[2] / "data/week4/documents.json"


@pytest.fixture
def entry():
    return {"doc_id": "DOC-1", "project_id": "ALPHA", "title": "Release plan",
            "body": "Planned release: 2026-12-03."}


def write_json(tmp_path, value):
    path = tmp_path / "documents.json"
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
    return path


def test_demo_loads_two_documents_with_distinct_projects_and_relative_source():
    documents = load_documents(DEMO_PATH)
    assert [(d.doc_id, d.project_id) for d in documents] == [
        ("W4-ALPHA-01", "ALPHA"), ("W4-BETA-01", "BETA"),
    ]
    assert all(d.source == "data/week4/documents.json" for d in documents)
    assert documents[0].body.startswith("Planned release: 2026-12-03.\n\n")


def test_body_preserves_spaces_unicode_and_line_endings(tmp_path, entry):
    body = "  Lịch phát hành\r\n\r\nNgày 3 tháng 12.  "
    document = load_documents(write_json(tmp_path, [{**entry, "body": body}]))[0]
    assert document.body == body
    assert document.content_hash == hash_text(body)


def test_text_hash_matches_known_sha256_value():
    assert hash_text("abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


@pytest.mark.parametrize("changed", ["ABC", "abc ", "abc\n", "abc\r\n"])
def test_text_changes_are_not_hidden_by_normalization(changed):
    assert hash_text(changed) != hash_text("abc")


def test_shared_body_keeps_distinct_document_ids_but_the_same_content_hash(tmp_path, entry):
    documents = load_documents(write_json(tmp_path, [
        entry, {**entry, "doc_id": "DOC-2", "project_id": "BETA"},
    ]))
    assert documents[0].doc_id != documents[1].doc_id
    assert documents[0].content_hash == documents[1].content_hash


def test_metadata_changes_are_preserved_even_when_body_hash_is_unchanged(tmp_path, entry):
    path = write_json(tmp_path, [entry])
    original = load_documents(path)[0]
    write_json(tmp_path, [{**entry, "title": "Renamed plan", "project_id": "PROJECT-OTHER"}])
    changed = load_documents(path)[0]
    assert changed.title == "Renamed plan"
    assert changed.project_id == "PROJECT-OTHER"
    assert changed.content_hash == original.content_hash
    # Loading metadata is not authorization to move an existing stored document.


@pytest.mark.parametrize("value", [{}, [], "document", [None], ["document"]])
def test_wrong_json_shape_is_rejected(tmp_path, value):
    with pytest.raises(ValueError):
        load_documents(write_json(tmp_path, value))


@pytest.mark.parametrize("field", ["doc_id", "project_id", "title", "body"])
def test_missing_field_is_rejected(tmp_path, entry, field):
    del entry[field]
    with pytest.raises(ValueError, match="requires exactly"):
        load_documents(write_json(tmp_path, [entry]))


def test_extra_field_cannot_supply_a_trusted_version_or_hash(tmp_path, entry):
    with pytest.raises(ValueError, match="requires exactly"):
        load_documents(write_json(tmp_path, [{**entry, "version": 99}]))


@pytest.mark.parametrize("field", ["doc_id", "project_id", "title", "body"])
@pytest.mark.parametrize("value", [None, 7, " \n\t"])
def test_nontext_and_blank_fields_are_rejected(tmp_path, entry, field, value):
    with pytest.raises(ValueError, match="must contain text"):
        load_documents(write_json(tmp_path, [{**entry, field: value}]))


def test_duplicate_document_id_is_rejected_even_across_projects(tmp_path, entry):
    with pytest.raises(ValueError, match="unique"):
        load_documents(write_json(tmp_path, [entry, {**entry, "project_id": "BETA"}]))


def test_broken_json_is_not_treated_as_an_empty_batch(tmp_path):
    path = tmp_path / "documents.json"
    path.write_text("[not valid JSON", encoding="utf-8")
    with pytest.raises(ValueError, match="valid UTF-8 JSON"):
        load_documents(path)


def test_non_utf8_input_is_rejected(tmp_path):
    path = tmp_path / "documents.json"
    path.write_bytes(b"\xff")
    with pytest.raises(ValueError, match="valid UTF-8 JSON"):
        load_documents(path)


def test_other_file_formats_are_rejected(tmp_path):
    path = tmp_path / "documents.txt"
    path.write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="JSON file"):
        load_documents(path)


def test_missing_file_is_not_treated_as_an_empty_batch(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_documents(tmp_path / "missing.json")
