"""Check the canonical corpus plan and sequential ingestion boundaries."""

from unittest.mock import MagicMock, Mock

import pytest
from psycopg import OperationalError

from week3 import ingest
from week3.embeddings import new_embedding_stats


def test_invalid_manifest_shapes_and_duplicate_ids_are_rejected():
    entry = ingest.load_manifest()[0]
    invalid_manifests = [None, {}, [], [1], [{}], [entry, entry]]
    for entries in invalid_manifests:
        with pytest.raises(ValueError):
            ingest.validate_manifest(entries)


def test_missing_blank_or_nonstring_required_fields_are_rejected():
    for field in ["doc_id", "project_id", "title", "path"]:
        for value in [None, "  ", 7]:
            entry = ingest.load_manifest()[0].copy()
            entry[field] = value
            with pytest.raises(ValueError):
                ingest.validate_manifest([entry])


def test_paths_outside_repository_unsupported_files_and_missing_files_are_rejected():
    for path in ["../outside.txt", str(ingest.PROJECT_ROOT / "requirements.txt"),
                 "week3/schema.sql", "week3/demo/missing.txt"]:
        entry = ingest.load_manifest()[0].copy()
        entry["path"] = path
        with pytest.raises(ValueError):
            ingest.validate_manifest([entry])


def test_manifest_loader_rejects_malformed_json(tmp_path):
    path = tmp_path / "manifest.json"
    path.write_text("[", encoding="utf-8")

    with pytest.raises(ValueError):
        ingest.load_manifest(path)


