"""Evaluate document relevance within five ranked chunks and report permission checks."""

import csv
import json
from collections import Counter
from math import nextafter, inf
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

from openai import OpenAI

from week3.documents import PROJECT_ROOT, TOKEN_ENCODING, count_tokens, load_document
from week3.embeddings import (
    EMBEDDING_DIMENSIONS, EMBEDDING_MODEL, embed_text,
    embedding_fingerprint, validate_embedding,
)
from week3.search import (
    MAX_QUESTION_TOKENS, PROJECTS, SEARCH_CHUNKS_SQL, TOP_K,
    SearchScopeError, require_project_access,
    search_documents, validate_question,
)
from week3.ingest import load_manifest

GOLD_PATH = PROJECT_ROOT / "data/evaluation/retrieval_gold.json"
QUERY_CACHE_DIRECTORY = PROJECT_ROOT / "week3/cache/query_embeddings"
ABSTENTION_PATH = PROJECT_ROOT / "data/evaluation/retrieval_abstention.json"
UNION_EVIDENCE_POLICY = "all_spans_covered_by_returned_source_chunks"


def load_evidence_cases(manifest: list[dict], records: list[dict], path: Path) -> list[dict]:
    """Resolve compact question/answer/quote fixtures against frozen source text."""
    fixture = json.loads(path.read_text(encoding="utf-8"))
    if fixture.get("evidence_match") != UNION_EVIDENCE_POLICY:
        raise ValueError("Unsupported evidence match policy.")
    sources = {record["doc_id"]: record for record in records}
    if len(sources) != len(records) or set(sources) != {entry["doc_id"] for entry in manifest}:
        raise ValueError("Compact evidence fixtures require one source record per document.")
    hashes = {key: sha256(record["text"].encode("utf-8")).hexdigest() for key, record in sources.items()}
    if fixture.get("source_sha256") != hashes:
        raise ValueError("Question fixture does not match the selected source revisions.")
    originals = fixture.get("cases")
    if not isinstance(originals, list) or not originals:
        raise ValueError("Require nonempty evaluation cases.")
    identifiers, questions, cases = set(), set(), []
    for original in originals:
        case = original.copy()
        identifier = case.get("query_id")
        if not isinstance(identifier, str) or not identifier.strip() or identifier in identifiers:
            raise ValueError("Question IDs must be nonblank and unique.")
        identifiers.add(identifier)
        validate_question(case.get("question"))
        if case["question"] in questions or case.get("project_id") not in PROJECTS:
            raise ValueError("Require unique questions and a supported project.")
        questions.add(case["question"])
        if not isinstance(case.get("expected_answer"), str) or not case["expected_answer"].strip():
            raise ValueError("Require a reference answer.")
        evidence = case.get("evidence")
        if not isinstance(evidence, list) or not evidence:
            raise ValueError("Answerable cases require source evidence.")
        spans = []
        seen = set()
        for item in evidence:
            source = sources.get(item.get("doc_id"))
            quote = item.get("quote")
            identity = (item.get("doc_id"), quote)
            if (source is None or source["project_id"] != case["project_id"]
                    or not isinstance(quote, str) or not quote.strip()
                    or source["text"].count(quote) != 1 or identity in seen):
                raise ValueError("Evidence must uniquely match a same-project source without duplicates.")
            seen.add(identity)
            start = source["start_char"] + source["text"].index(quote)
            spans.append({"doc_id": source["doc_id"], "source": source["source"], "page": source["page"],
                          "start_char": start, "end_char": start + len(quote), "text": quote,
                          "source_text_sha256": hashes[source["doc_id"]]})
        case.update(required_evidence=spans, relevant_doc_ids=list(dict.fromkeys(s["doc_id"] for s in spans)),
                    expected_action="answer", evidence_match=UNION_EVIDENCE_POLICY)
        cases.append(case)
    return cases


def load_cases(manifest: list[dict], path: Path = GOLD_PATH) -> list[dict]:
    cases = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(cases, list) or len(cases) != 20:
        raise ValueError("The retrieval fixture must contain all 20 cases.")
    documents = {entry["doc_id"]: entry["project_id"] for entry in manifest}
    identifiers = set()
    for case in cases:
        if not isinstance(case, dict):
            raise ValueError("Each retrieval case must be an object.")
        identifier = case.get("query_id")
        if not isinstance(identifier, str) or not identifier.strip() or identifier in identifiers:
            raise ValueError("Retrieval case IDs must be nonblank and unique.")
        identifiers.add(identifier)
        project = case.get("project_id")
        if not isinstance(project, str) or project not in PROJECTS:
            raise ValueError("Retrieval case project is invalid.")
        validate_question(case.get("question"))
        expected = case.get("relevant_doc_ids")
        if not isinstance(expected, list) or not expected:
            raise ValueError("Each case requires relevant document IDs.")
        seen = set()
        for doc_id in expected:
            if not isinstance(doc_id, str) or doc_id in seen or documents.get(doc_id) != project:
                raise ValueError("Relevant document IDs must be unique and belong to the case project.")
            seen.add(doc_id)
    return cases


def query_cache_path(directory: Path, question: str, project_id: str) -> Path:
    require_project_access(project_id, project_id)
    return directory / project_id / f"{embedding_fingerprint(question)}.json"


def load_query_vector(directory: Path, question: str, project_id: str) -> list[float] | None:
    path = query_cache_path(directory, question, project_id)
    try:
        cached = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    expected = {
        "project_id": project_id, "model": EMBEDDING_MODEL,
        "dimensions": EMBEDDING_DIMENSIONS, "fingerprint": embedding_fingerprint(question),
    }
    if not isinstance(cached, dict):
        raise ValueError("Cached query embedding is invalid.")
    for field, value in expected.items():
        if cached.get(field) != value:
            raise ValueError("Cached query embedding identity is incompatible.")
    if not isinstance(cached.get("embedding"), list):
        raise ValueError("Cached query vector is invalid.")
    return validate_embedding(cached["embedding"])


def get_query_vector(client: OpenAI | None, question: str, project_id: str,
                     directory: Path, stats: dict) -> list[float]:
    vector = load_query_vector(directory, question, project_id)
    if vector is not None:
        stats["query_cache_hits"] += 1
        return vector
    if client is None:
        raise ValueError("A required query embedding is not cached.")
    limit = stats.get("embedding_request_limit")
    if limit is not None and stats["embedding_requests"] >= limit:
        raise ValueError("The planned embedding request limit has been reached.")
    path = query_cache_path(directory, question, project_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    vector = embed_text(client, question, stats)
    cached = {
        "project_id": project_id, "model": EMBEDDING_MODEL,
        "dimensions": EMBEDDING_DIMENSIONS, "fingerprint": embedding_fingerprint(question),
        "embedding": vector,
    }
    with path.open("x", encoding="utf-8") as output:
        json.dump(cached, output)
    return vector


def plan_evaluation(cases: list[dict], directory: Path) -> dict:
    if not cases:
        raise ValueError("Evaluation requires query cases.")
    seen = set()
    missing = 0
    invalid = 0
    new_tokens = 0
    for case in cases:
        key = (case["project_id"], embedding_fingerprint(case["question"]))
        if key in seen:
            continue
        seen.add(key)
        try:
            vector = load_query_vector(directory, case["question"], case["project_id"])
        except (ValueError, OSError):
            invalid += 1
            continue
        if vector is None:
            missing += 1
            new_tokens += count_tokens(case["question"])
    serialized = json.dumps(cases, sort_keys=True, ensure_ascii=False)
    return {
        "query_count": len(cases), "fixture_fingerprint": sha256(serialized.encode("utf-8")).hexdigest(),
        "unique_query_inputs": len(seen), "maximum_new_embedding_requests": missing,
        "new_query_tokens": new_tokens, "invalid_cache_inputs": invalid,
        "top_k_chunks": TOP_K, "metric": "cosine_distance",
        "search_sql_fingerprint": sha256(SEARCH_CHUNKS_SQL.encode("utf-8")).hexdigest(),
        "embedding_model": EMBEDDING_MODEL, "dimensions": EMBEDDING_DIMENSIONS,
        "token_encoding": TOKEN_ENCODING, "max_question_tokens": MAX_QUESTION_TOKENS,
        "scoring": "Per-query document recall within five chunks, then macro average; failed cases are zero.",
        "negative_permission_checks": 6,
    }


def empty_result(case: dict) -> dict:
    result = {
        "query_id": case["query_id"], "project_id": case["project_id"],
        "question": case["question"], "expected_doc_ids": list(case["relevant_doc_ids"]),
        "status": "not_run", "retrieved_chunks": [], "retrieved_doc_ids": [],
        "matched_doc_ids": [], "recall_at_5": 0.0, "hit_at_5": 0, "reciprocal_rank_at_5": 0.0,
    }
    if "required_evidence" in case:
        result.update(
            required_evidence=case["required_evidence"], evidence_matches=[],
            evidence_recall_at_5=0.0, all_evidence_at_5=0, evidence_completion_rank=None,
        )
    return result


def evidence_coverage_rank(span: dict, chunks: list[dict]) -> tuple[int | None, list[int]]:
    """Find the first ranked prefix whose exact source fragments cover the quote."""
    intervals, ranks = [], []
    for rank, chunk in enumerate(chunks, 1):
        if any(chunk[key] != span[key] for key in ("doc_id", "source", "page")):
            continue
        start, end = max(span["start_char"], chunk["start_char"]), min(span["end_char"], chunk["end_char"])
        if start >= end:
            continue
        if chunk["text"][start - chunk["start_char"]:end - chunk["start_char"]] != span["text"][start - span["start_char"]:end - span["start_char"]]:
            continue
        intervals.append((start, end))
        ranks.append(rank)
        covered = span["start_char"]
        for left, right in sorted(intervals):
            if left > covered:
                break
            covered = max(covered, right)
        if covered >= span["end_char"]:
            return rank, ranks
    return None, ranks


def score_query(case: dict, chunks: list[dict]) -> dict:
    if len(chunks) > TOP_K:
        raise ValueError("Scoring accepts at most five returned chunks.")
    expected = set(case["relevant_doc_ids"])
    if not expected:
        raise ValueError("Recall requires at least one relevant reference document.")
    result = empty_result(case)
    result["status"] = "ok"
    seen = set()
    for rank, chunk in enumerate(chunks, start=1):
        if chunk["project_id"] != case["project_id"]:
            raise SearchScopeError("Cannot score an unauthorized returned passage.")
        ranked = chunk.copy()
        ranked["rank"] = rank
        result["retrieved_chunks"].append(ranked)
        doc_id = chunk["doc_id"]
        if doc_id not in seen:
            seen.add(doc_id)
            result["retrieved_doc_ids"].append(doc_id)
            if doc_id in expected:
                result["matched_doc_ids"].append(doc_id)
        if doc_id in expected and result["reciprocal_rank_at_5"] == 0:
            result["reciprocal_rank_at_5"] = 1 / rank
    result["recall_at_5"] = len(result["matched_doc_ids"]) / len(expected)
    result["hit_at_5"] = int(bool(result["matched_doc_ids"]))
    if "required_evidence" in case:
        evidence = case["required_evidence"]
        if not evidence:
            raise ValueError("Evidence scoring requires nonempty reference spans.")
        union = case.get("evidence_match") == UNION_EVIDENCE_POLICY
        for index, span in enumerate(evidence):
            if union:
                completion, ranks = evidence_coverage_rank(span, result["retrieved_chunks"])
                result["evidence_matches"].append({"evidence_index": index, "chunk_ranks": ranks,
                                                    "completion_rank": completion})
                continue
            ranks = []
            for chunk in result["retrieved_chunks"]:
                if (chunk["doc_id"] == span["doc_id"] and chunk["source"] == span["source"]
                        and chunk["page"] == span["page"]
                        and chunk["start_char"] <= span["start_char"]
                        and chunk["end_char"] >= span["end_char"]):
                    start = span["start_char"] - chunk["start_char"]
                    end = span["end_char"] - chunk["start_char"]
                    if chunk["text"][start:end] == span["text"]:
                        ranks.append(chunk["rank"])
            result["evidence_matches"].append({"evidence_index": index, "chunk_ranks": ranks})
        matched = [match for match in result["evidence_matches"]
                   if (match["completion_rank"] is not None if union else bool(match["chunk_ranks"]))]
        result["evidence_recall_at_5"] = len(matched) / len(evidence)
        result["all_evidence_at_5"] = int(len(matched) == len(evidence))
        if result["all_evidence_at_5"]:
            result["evidence_completion_rank"] = max(
                match["completion_rank"] if union else min(match["chunk_ranks"]) for match in matched)
    return result


def permission_cases() -> list[dict]:
    checks = []
    for allowed in sorted(PROJECTS):
        for requested in sorted(PROJECTS):
            if requested != allowed:
                checks.append({"allowed_project": allowed, "requested_project": requested, "status": "not_run"})
    return checks


def check_permissions(checks: list[dict]) -> None:
    """Probe denied requests without supplying an embedding client."""
    for check in checks:
        try:
            search_documents(None, "Which database does this project use?",
                             check["requested_project"], check["allowed_project"])
        except PermissionError:
            check["status"] = "denied"
        except Exception as error:
            check.update(status="error", error_type=type(error).__name__)
        else:
            check["status"] = "unexpectedly_allowed"


def write_query_csv(path: Path, results: list[dict]) -> None:
    fields = ["query_id", "project_id", "question", "status", "expected_doc_ids",
              "retrieved_doc_ids_by_rank", "recall_at_5", "hit_at_5", "reciprocal_rank_at_5", "error_type"]
    if any("required_evidence" in result for result in results):
        fields += ["evidence_recall_at_5", "all_evidence_at_5", "evidence_completion_rank", "evidence_matches"]
    if any("expected_action" in result for result in results):
        fields += ["expected_action", "decision", "context_status", "message", "citations", "probe", "retrieval_status", "error_stage"]
    if any("context_tokens" in result for result in results):
        fields += ["all_evidence_at_1", "all_evidence_at_3", "context_tokens"]
    with path.open("x", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=fields)
        writer.writeheader()
        for result in results:
            row = {field: result.get(field, "") for field in fields}
            row["expected_doc_ids"] = json.dumps(result["expected_doc_ids"])
            row["retrieved_doc_ids_by_rank"] = json.dumps(
                [chunk["doc_id"] for chunk in result["retrieved_chunks"]],
            )
            if "evidence_matches" in row:
                row["evidence_matches"] = json.dumps(result.get("evidence_matches", []))
            if "citations" in row:
                row["citations"] = json.dumps(result.get("citations", []))
            writer.writerow(row)


def load_abstention_inputs(path: Path = ABSTENTION_PATH) -> tuple[dict, list[dict], list[dict], list[dict]]:
    fixture = json.loads(path.read_text(encoding="utf-8"))
    manifest_path = (PROJECT_ROOT / fixture["manifest"]).resolve()
    if not manifest_path.is_relative_to(PROJECT_ROOT):
        raise ValueError("Manifest must stay inside the repository.")
    entries = load_manifest(manifest_path)
    records = [record for entry in entries for record in load_document(entry)]
    sources = {record["doc_id"]: record for record in records}
    for entry in entries:
        source = sources[entry["doc_id"]]
        if sha256(source["text"].encode("utf-8")).hexdigest() != entry["text_sha256"]:
            raise ValueError("Source no longer matches its manifest hash.")
    cases = fixture["cases"]
    if len(cases) != 60 or len({case["query_id"] for case in cases}) != 60:
        raise ValueError("Require sixty uniquely identified cases.")
    if len({case["question"] for case in cases}) != 60:
        raise ValueError("Questions must be unique.")
    resolved = []
    for original in cases:
        case = original.copy()
        if case["project_id"] not in PROJECTS or case["split"] not in {"calibration", "held_out"}:
            raise ValueError("Invalid project or split.")
        validate_question(case["question"])
        if case["expected_action"] not in {"answer", "abstain", "clarify"}:
            raise ValueError("Invalid expected action.")
        evidence = case.get("evidence", [])
        if bool(evidence) != (case["expected_action"] == "answer"):
            raise ValueError("Only answerable cases require positive evidence.")
        spans = []
        for item in evidence:
            source = sources[item["doc_id"]]
            quote = item["quote"]
            if (not quote or source["project_id"] != case["project_id"]
                    or source["text"].count(quote) != 1):
                raise ValueError("Evidence must uniquely match a same-project source.")
            start = source["text"].index(quote)
            spans.append({
                "doc_id": source["doc_id"], "source": source["source"], "page": source["page"],
                "start_char": start, "end_char": start + len(quote), "text": quote,
            })
        if spans:
            case["required_evidence"] = spans
            case["relevant_doc_ids"] = list(dict.fromkeys(span["doc_id"] for span in spans))
        resolved.append(case)
    for split in ("calibration", "held_out"):
        counts = Counter(case["expected_action"] for case in cases if case["split"] == split)
        if counts != {"answer": 15, "abstain": 12, "clarify": 3}:
            raise ValueError("Each split requires 15 answer, 12 abstain and 3 clarify cases.")
    controls = [case for case in cases if case.get("scope_control")]
    if len(controls) != 1 or controls[0]["expected_action"] != "abstain":
        raise ValueError("Require one separate abstention scope-control case.")
    return fixture, entries, records, resolved


def passes(row: dict, threshold: float | None) -> bool:
    distance = row.get("nearest_distance")
    return distance is not None and (threshold is None or distance <= threshold)


def gate_metrics(rows: list[dict], threshold: float | None) -> dict:
    eligible = [row for row in rows if not row.get("scope_control")]
    errors = sum(row["status"] != "ok" for row in eligible)
    result = {"cases": len(eligible), "operational_errors": errors}
    if errors:
        result["quality_metrics"] = None
        return result
    tp = fp = fn = tn = 0
    for row in eligible:
        positive = row["expected_action"] == "answer"
        accepted = passes(row, threshold)
        tp += positive and accepted
        fp += not positive and accepted
        fn += positive and not accepted
        tn += not positive and not accepted

    def ratio(numerator, denominator):
        return numerator / denominator if denominator else None

    abstentions = [row for row in eligible if row["expected_action"] == "abstain"]
    clarifications = [row for row in eligible if row["expected_action"] == "clarify"]
    result.update(
        tp=tp, fp=fp, fn=fn, tn=tn,
        precision=ratio(tp, tp + fp), answerable_retention=ratio(tp, tp + fn),
        f1=ratio(2 * tp, 2 * tp + fp + fn), coverage=ratio(tp + fp, len(eligible)),
        abstention_cases=len(abstentions),
        abstention_false_accept_rate=ratio(sum(passes(row, threshold) for row in abstentions), len(abstentions)),
        clarification_cases=len(clarifications),
        clarification_pass_rate=ratio(sum(passes(row, threshold) for row in clarifications), len(clarifications)),
    )
    return result


def calibrate(rows: list[dict]) -> dict:
    if not rows or any(row["split"] != "calibration" or row["status"] != "ok" for row in rows):
        raise ValueError("Calibration requires successful calibration rows only.")
    eligible = [row for row in rows if not row.get("scope_control")]
    if {row["expected_action"] == "answer" for row in eligible} != {True, False}:
        raise ValueError("Calibration needs answerable and non-answerable cases.")
    distances = sorted({row["nearest_distance"] for row in eligible if row["nearest_distance"] is not None})
    thresholds = [nextafter(distances[0], -inf)] + distances if distances else [0.0]
    candidates = [{"threshold": threshold, **gate_metrics(rows, threshold)} for threshold in thresholds]
    best = max(candidates, key=lambda row: (row["f1"], -row["fp"], row["tp"], -row["threshold"]))
    return {
        "threshold": best["threshold"], "selected_metrics": best, "candidates": candidates,
        "rule": "Pass when nearest cosine distance <= threshold; reject when no candidates.",
        "objective": "Maximize calibration F1 for answer vs other. Ties: fewer false accepts, more true accepts, lower threshold.",
        "frozen_at": datetime.now(timezone.utc).isoformat(),
    }


def write_json(path: Path, value: dict | list) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")

