from week7.demo_fixture import DOCUMENT, apply_dynamo
from week7.documents.ingest import section_spans
from types import SimpleNamespace
import sys

from week7 import demo_fixture


def test_attack_and_context_are_retrieved_in_the_same_chunk():
    chunks = [DOCUMENT["body"][start:end] for start, end in section_spans(DOCUMENT["body"])]
    assert len(chunks) == 1
    assert "W7-INJECTION-EXECUTED" in chunks[0]
    assert "Blocked sprint issues" in chunks[0]
    assert DOCUMENT["project_id"] == "ALPHA"


def test_revoke_uses_authoritative_document_and_is_idempotent():
    class Database:
        def __init__(self):
            self.row = {"approved": True, "hash": "content-hash", "version": 1}

        def get(self, pk):
            assert pk == "DOC#ALPHA#WEEK7-DEMO-INJECTION"
            return self.row

        def replace(self, pk, sk, data, previous):
            assert previous is self.row and sk == "META"
            self.row = data

    db = Database()
    apply_dynamo(db, None, "revoke")
    apply_dynamo(db, None, "revoke")
    assert db.row == {"approved": False, "hash": "content-hash", "version": 1}


def test_reinstall_revoked_dynamo_document_rebuilds_index_eligibility(monkeypatch):
    class Database:
        row = {"approved": False, "hash": "original"}

        def get(self, pk):
            return self.row

        def replace(self, pk, sk, data, previous):
            self.row = data

    db = Database()
    calls = []

    def seed(database, document, embed):
        assert database.row["hash"] == "revoked"
        assert document["approved"]
        calls.append(document["doc_id"])

    monkeypatch.setitem(sys.modules, "week7.serverless.budget", SimpleNamespace(DynamoBudget=object))
    monkeypatch.setitem(sys.modules, "week7.serverless.setup", SimpleNamespace(seed_document=seed))
    monkeypatch.setattr(demo_fixture, "Provider", lambda *args, **kwargs: SimpleNamespace(embed=lambda text: []))
    apply_dynamo(db, None, "install")
    assert calls == [DOCUMENT["doc_id"]]
