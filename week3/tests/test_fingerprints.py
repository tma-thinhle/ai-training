"""Check embedding identity across text and configuration changes."""

from week3.documents import source_record, split_record
from week3.embeddings import EMBEDDING_DIMENSIONS, EMBEDDING_MODEL, embedding_fingerprint


def test_identical_text_and_configuration_have_a_repeatable_fingerprint():
    text = "Orchid uses PostgreSQL."
    fingerprint = embedding_fingerprint(text)

    assert embedding_fingerprint(text, EMBEDDING_MODEL, EMBEDDING_DIMENSIONS) == fingerprint
    assert len(fingerprint) == 64
    int(fingerprint, 16)


def test_same_length_edit_changes_fingerprint_even_when_chunk_id_stays_the_same():
    entry = {"doc_id": "EXAMPLE", "project_id": "ORCHID", "title": "Release", "path": "release.txt"}
    before = split_record(source_record(entry, "Orchid release: A.", None))[0]
    after = split_record(source_record(entry, "Orchid release: B.", None))[0]

    assert before["chunk_id"] == after["chunk_id"]
    assert embedding_fingerprint(before["text"]) != embedding_fingerprint(after["text"])


def test_whitespace_and_case_changes_are_not_normalized_away():
    text = "Orchid uses PostgreSQL."
    fingerprint = embedding_fingerprint(text)
    for changed in [" " + text, text + " ", text + "\n", text.lower()]:
        assert embedding_fingerprint(changed) != fingerprint


def test_changing_model_changes_embedding_identity():
    text = "Orchid uses PostgreSQL."
    assert embedding_fingerprint(text, model="other-model") != embedding_fingerprint(text)


def test_changing_dimensions_changes_embedding_identity():
    text = "Orchid uses PostgreSQL."
    assert embedding_fingerprint(text, dimensions=768) != embedding_fingerprint(text)


def test_structured_identity_preserves_field_boundaries():
    first = embedding_fingerprint("ab", model="c", dimensions=1)
    second = embedding_fingerprint("a", model="bc", dimensions=1)
    assert first != second


def test_unicode_text_is_stable_and_sensitive_to_exact_characters():
    text = "Orchid – café ☕"
    fingerprint = embedding_fingerprint(text)
    assert embedding_fingerprint(text) == fingerprint
    assert embedding_fingerprint("Orchid – cafe ☕") != fingerprint
