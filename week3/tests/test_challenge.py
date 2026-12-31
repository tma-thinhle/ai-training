"""Check frozen question references and evidence split across retrieved chunks."""

import json
from collections import Counter

import pytest

from week3 import evaluate, run
from week3.documents import PROJECT_ROOT

QUESTIONS = PROJECT_ROOT / "data/evaluation/long_challenge.json"


def test_challenge_has_forty_source_grounded_cases_and_ten_cross_document_cases():
    entries, records, cases, _ = run.load_dataset("long-documents", QUESTIONS)
    assert len(entries) == len(records) == 10
    assert len(cases) == 40
    assert Counter(c["primary_doc_id"] for c in cases) == {r["doc_id"]: 4 for r in records}
    assert sum(len(c["relevant_doc_ids"]) > 1 for c in cases) == 10
    for case in cases:
        assert case["expected_action"] == "answer"
        assert case["evidence_match"] == evaluate.UNION_EVIDENCE_POLICY
        assert case["expected_answer"] and case["required_evidence"]


@pytest.mark.parametrize("mutation", ["source_hash", "quote", "project", "duplicate_id"])
def test_challenge_rejects_changed_or_invalid_references(tmp_path, mutation):
    entries, records, _, _ = run.load_dataset("long-documents")
    fixture = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    if mutation == "source_hash":
        fixture["source_sha256"]["LONG-A01"] = "changed"
    elif mutation == "quote":
        fixture["cases"][0]["evidence"][0]["quote"] = "not in source"
    elif mutation == "project":
        fixture["cases"][0]["project_id"] = "BETA"
    else:
        fixture["cases"][1]["query_id"] = fixture["cases"][0]["query_id"]
    path = tmp_path / "questions.json"
    path.write_text(json.dumps(fixture), encoding="utf-8")
    with pytest.raises(ValueError):
        evaluate.load_evidence_cases(entries, records, path)


def reference():
    return {"query_id": "Q", "project_id": "ALPHA", "question": "What is the rule?",
            "relevant_doc_ids": ["A"], "evidence_match": evaluate.UNION_EVIDENCE_POLICY,
            "required_evidence": [{"doc_id": "A", "source": "a.md", "page": None,
                                   "start_char": 10, "end_char": 20, "text": "abcdefghij"}]}


def chunk(start, text, **changes):
    return {"chunk_id": str(start), "doc_id": "A", "project_id": "ALPHA", "source": "a.md",
            "page": None, "start_char": start, "end_char": start + len(text), "text": text, **changes}


def test_adjacent_retrieved_fragments_complete_evidence_at_the_correct_rank():
    chunks = [chunk(15, "fghij"), chunk(10, "abcde"), chunk(10, "abcde")]
    partial = evaluate.score_query(reference(), chunks[:1])
    assert partial["all_evidence_at_5"] == 0
    assert partial["evidence_completion_rank"] is None
    result = evaluate.score_query(reference(), chunks)
    assert result["evidence_recall_at_5"] == result["all_evidence_at_5"] == 1
    assert result["evidence_completion_rank"] == 2


@pytest.mark.parametrize("second", [
    chunk(16, "ghij"), chunk(15, "WRONG"), chunk(15, "fghij", source="other.md"),
    chunk(15, "fghij", doc_id="B"), chunk(15, "fghij", page=2), chunk(10, "abcde"),
])
def test_gaps_wrong_content_identity_and_duplicate_coverage_do_not_complete_evidence(second):
    result = evaluate.score_query(reference(), [chunk(10, "abcde"), second])
    assert result["evidence_recall_at_5"] == result["all_evidence_at_5"] == 0


def test_existing_fixtures_keep_their_original_containment_policy():
    case = reference()
    case.pop("evidence_match")
    result = evaluate.score_query(case, [chunk(10, "abcde"), chunk(15, "fghij")])
    assert result["all_evidence_at_5"] == 0


def test_main_plan_accepts_question_selection(capsys):
    assert run.main(["plan", "--questions", str(QUESTIONS)]) == 0
    assert json.loads(capsys.readouterr().out)["questions"] == 40
