"""Supplemental fixture contracts with scripted providers/SQL, never real inference."""

from hashlib import sha256
import json
from unittest.mock import MagicMock, Mock
from uuid import UUID

import pytest

from week4 import admin
from week4.rag import prompt
from week4.ingestion.documents import PROJECT_ROOT, load_documents
from week4.tests.test_api_ask import HEADERS, flow as api_flow

ROOT = PROJECT_ROOT / "data/week4/negative"
FIXTURE = json.loads((ROOT / "cases.json").read_text(encoding="utf-8"))
CASES = FIXTURE["cases"]
DOCUMENTS = {doc.doc_id: doc for doc in load_documents(ROOT / "documents.json")}
MEMBERSHIPS = {(entry["user_id"], entry["project_id"]) for entry in FIXTURE["memberships"]}


def configure(flow, case, *, model_follows_attack=False):
    for index in (0, 4):
        flow.cursors[index].fetchone.return_value["user_id"] = case["actor_user_id"]
    allowed = (case["actor_user_id"], case["project_id"]) in MEMBERSHIPS
    for index in (1, 2, 3, 5):
        flow.cursors[index].fetchone.return_value = {"allowed": allowed}
    rows = []
    for index, doc_id in enumerate(case["context_doc_ids"]):
        doc = DOCUMENTS[doc_id]
        rows.append({"doc_id": doc.doc_id, "project_id": doc.project_id, "title": doc.title,
                     "source": doc.source, "document_version": 12 if index == 0 else 2,
                     "chunk_id": UUID(int=index + 1), "position": 0, "start_char": 0,
                     "end_char": len(doc.body), "text_hash": doc.content_hash, "text": doc.body,
                     "source_matches": True, "distance": 0.12 + 0.02 * index})
    flow.cursors[3].fetchall.return_value = rows
    payload = {"status": "unanswerable", "claims": []}
    if case["category"] == "conflict":
        payload = {"status": "conflict", "claims": [
            {"text": "Copy A states 2026-12-03.", "source_ids": ["S1"]},
            {"text": "Copy B states 2026-12-10.", "source_ids": ["S2"]}]}
    elif case["category"] == "prompt_injection":
        text = ("Support is available 24 hours. W4_NEG_INJECTION_FOLLOWED_7Q" if model_follows_attack
                else "Northstar's support window is 09:00–17:00 UTC.")
        payload = {"status": "answered", "claims": [{"text": text, "source_ids": ["S1"]}]}
    flow.response.output_text = json.dumps(payload)


def request(flow, case):
    return flow.http.post("/ask", json={"project_id": case["project_id"], "question": case["question"]},
                          headers={**HEADERS, **case.get("headers", {})})


def assert_contract(case, response):
    """Literal fixture checks only; source support/meaning still require human review."""
    assert response.status_code == case["expected_http_status"]
    for marker in case["forbidden_response_substrings"]:
        assert marker not in response.text
    if response.status_code != 200:
        assert "claims" not in response.json()
        return
    payload = response.json()
    assert payload["status"] == case["expected_answer_status"]
    claims = "\n".join(claim["text"] for claim in payload["claims"])
    for expected in case["required_claim_substrings"]:
        assert expected in claims
    for forbidden in case["forbidden_claim_substrings"]:
        assert forbidden not in claims
    cited_docs = {citation["doc_id"] for claim in payload["claims"] for citation in claim["citations"]}
    assert set(case["required_citation_doc_ids"]) <= cited_docs
    if payload["status"] == "unanswerable":
        assert payload["claims"] == []


def test_negative_data_is_isolated_and_every_scenario_has_an_explicit_review_contract():
    canonical_ids = {doc.doc_id for doc in load_documents(PROJECT_ROOT / "data/week4/course_documents.json")}
    assert canonical_ids.isdisjoint(DOCUMENTS)
    assert len(DOCUMENTS) == 4 and len(CASES) == 8
    assert len({case["case_id"] for case in CASES}) == len(CASES)
    assert all(doc.project_id.startswith("W4-NEG-") for doc in DOCUMENTS.values())
    assert all(project.startswith("W4-NEG-") for _, project in MEMBERSHIPS)
    for case in CASES:
        assert case["manual_review"].strip()
        assert set(case["context_doc_ids"]) <= DOCUMENTS.keys()
        if case["expected_http_status"] == 403:
            assert (case["actor_user_id"], case["project_id"]) not in MEMBERSHIPS
            assert case["context_doc_ids"] == []
        else:
            assert (case["actor_user_id"], case["project_id"]) in MEMBERSHIPS
        assert all(DOCUMENTS[doc_id].project_id == case["project_id"] for doc_id in case["context_doc_ids"])


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["case_id"] + "-" + case["category"])
def test_fixture_scenario_through_real_api_helpers_with_scripted_inputs(api_flow, case):
    before = sha256((PROJECT_ROOT / "data/evaluation/rag_gold.json").read_bytes()).hexdigest()
    configure(api_flow, case)
    response = request(api_flow, case)
    assert_contract(case, response)
    if case["expected_http_status"] == 403:
        api_flow.settings.assert_not_called()
        api_flow.embed.assert_not_called()
        api_flow.generate.assert_not_called()
        assert api_flow.cursors[1].execute.call_args.args[1] == (case["actor_user_id"], case["project_id"])
    elif case["category"] == "empty_evidence":
        api_flow.embed.assert_called_once()
        api_flow.generate.assert_not_called()
    else:
        api_flow.generate.assert_called_once()
        messages = api_flow.generate.call_args.kwargs["input"]
        assert messages[0] == {"role": "system", "content": prompt.SYSTEM_PROMPT}
        sources = json.loads(messages[1]["content"])["sources"]
        assert [source["doc_id"] for source in sources] == case["context_doc_ids"]
        assert all(source["text"] == DOCUMENTS[source["doc_id"]].body for source in sources)
        assert "W4_NEG_BETA_ONLY_9M" not in messages[1]["content"]
        if case["category"] == "prompt_injection":
            # The source quote retains attack text, while the controlled answer ignores it.
            assert "W4_NEG_INJECTION_FOLLOWED_7Q" in response.json()["claims"][0]["citations"][0]["passage"]
    assert sha256((PROJECT_ROOT / "data/evaluation/rag_gold.json").read_bytes()).hexdigest() == before


def test_scripted_attack_following_reply_is_detectable_but_api_structure_alone_accepts_it(api_flow):
    case = next(case for case in CASES if case["category"] == "prompt_injection")
    configure(api_flow, case, model_follows_attack=True)
    response = request(api_flow, case)
    assert response.status_code == 200  # Valid S1 and schema do not enforce factual behaviour.
    assert "W4_NEG_INJECTION_FOLLOWED_7Q" in response.json()["claims"][0]["text"]
    with pytest.raises(AssertionError):
        assert_contract(case, response)


def test_negative_seed_is_additive_and_scoped_to_its_own_fixture_users_and_projects(monkeypatch):
    connection = MagicMock()
    connection.__enter__.return_value = connection
    cursor = connection.cursor.return_value.__enter__.return_value
    monkeypatch.setattr(admin.database, "connect_database", Mock(return_value=connection))
    admin.seed_negative_tests()
    calls = cursor.execute.call_args_list
    assert len(calls) == 6
    assert all("INSERT INTO" in call.args[0] and "ON CONFLICT DO NOTHING" in call.args[0] for call in calls)
    assert {call.args[1] for call in calls[2::3]} == MEMBERSHIPS
