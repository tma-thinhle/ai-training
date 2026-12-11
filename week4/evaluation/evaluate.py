"""Offline evidence packets and manual scoring for separate RAG suites.

This module does not run retrieval, read credentials or call a model. The separate
evaluation.run passes authorized completed/failed helper results to record_case().
"""

import argparse
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
from uuid import uuid4

from week4.infra import costs
from week4.rag.answer import GenerationFailure, GenerationResult
from week4.ingestion.documents import PROJECT_ROOT
from week4.infra.embeddings import EmbeddingRequestError
from week4.rag.prompt import GroundedPrompt
from week4.rag.search import RetrievalResult

GOLD_PATH = PROJECT_ROOT / "data/evaluation/rag_gold.json"
RUNS_ROOT = PROJECT_ROOT / "week4/runs"
DEMO_USERS = {"ALPHA": "linh", "BETA": "minh", "GAMMA": "hoa"}
NEGATIVE_ROOT = PROJECT_ROOT / "data/week4/negative"


def suite_data(suite: str = "canonical") -> dict:
    if suite == "long":
        from week4.evaluation.long_data import load_suite
        return load_suite()
    if suite == "canonical":
        raw = GOLD_PATH.read_bytes()
        cases = json.loads(raw)
        return {"raw": raw, "cases": cases,
                "memberships": [{"user_id": user, "project_id": project} for project, user in DEMO_USERS.items()],
                "document_path": PROJECT_ROOT / "data/week4/course_documents.json",
                "fixture_limits": "Repeated facts/questions; 2 duplicate denials; no conflict cases; owner wording ambiguous."}
    if suite != "negative":
        raise ValueError("Suite must be canonical, negative or long.")
    raw = (NEGATIVE_ROOT / "cases.json").read_bytes()
    payload = json.loads(raw)
    return {"raw": raw, "cases": [{**case, "question_id": case["case_id"]} for case in payload["cases"]],
            "memberships": payload["memberships"], "document_path": NEGATIVE_ROOT / "documents.json",
            "fixture_limits": "Supplemental only. Normal retrieval does not use context_doc_ids. "
                              "HTTP headers are not exercised by the helper runner. Empty retrieval is not forced."}


def case_actor(case: dict) -> str:
    return case["actor_user_id"] if "actor_user_id" in case else DEMO_USERS[case["project_id"]]


@dataclass
class ExecutionDetails:
    stage: str = "authorization"
    embedding_requests: int = 0
    embedding_input_tokens: int | None = 0
    answer_requests: int = 0
    query_embedding_reused: bool = False
    stop_reason: str | None = None


def _write_json(path: Path, value: dict) -> None:
    temporary = path.with_name(path.name + "." + uuid4().hex + ".tmp")
    try:
        with temporary.open("x", encoding="utf-8") as output:
            json.dump(value, output, ensure_ascii=False, indent=2, default=str)
            output.write("\n")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def _manifest(directory: Path) -> dict:
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    source = suite_data(manifest.get("suite", "canonical"))
    if manifest["gold_sha256"] != sha256(source["raw"]).hexdigest() or manifest["cases"] != source["cases"]:
        raise ValueError("Canonical gold or supplemental fixture snapshot changed; do not relabel a run.")
    if "memberships" in manifest and manifest["memberships"] != source["memberships"]:
        raise ValueError("Saved fixture membership assumptions changed.")
    return manifest


def _case_path(directory: Path, manifest: dict, case_id: str) -> Path:
    if case_id not in {case["question_id"] for case in manifest["cases"]}:
        raise ValueError("Unknown case ID for this packet.")
    return directory / "cases" / f"{case_id}.json"


def prepare_review(*, evidence_kind: str = "mocked", suite: str = "canonical") -> Path:
    """Prepare pending cases only. A provenance label does not execute any calls."""
    if evidence_kind not in {"mocked", "real_provider"}:
        raise ValueError("Evidence kind must be mocked or real_provider.")
    source = suite_data(suite)
    raw, cases = source["raw"], source["cases"]
    counts = {kind: sum(case.get("type") == kind for case in cases)
              for kind in ("answerable", "unanswerable", "unauthorized")}
    if suite == "canonical" and (len(cases) != 30 or len({case["question_id"] for case in cases}) != 30
            or counts != {"answerable": 24, "unanswerable": 4, "unauthorized": 2}):
        raise ValueError("The fixed canonical case set has changed; review its scoring protocol first.")
    if suite == "negative" and (len(cases) != 8 or len({case["question_id"] for case in cases}) != 8):
        raise ValueError("The supplemental suite changed; review its protocol first.")
    if suite == "long" and (len(cases) != 40 or counts != {"answerable": 40, "unanswerable": 0, "unauthorized": 0}):
        raise ValueError("The long suite changed; review its protocol first.")
    if any(re.fullmatch(r"[A-Z0-9-]+", case["question_id"]) is None for case in cases):
        raise ValueError("Case IDs must be safe filename labels.")
    directory = RUNS_ROOT / ("evaluation-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid4().hex[:12])
    (directory / "cases").mkdir(parents=True, exist_ok=False)
    _write_json(directory / "manifest.json", {
        "suite": suite, "memberships": source["memberships"],
        "evidence_kind": evidence_kind, "gold_sha256": sha256(raw).hexdigest(), "cases": cases,
        "demo_users": DEMO_USERS, "identity_setup": "Expected suite memberships; not live-verified.",
        "fixture_limits": source["fixture_limits"],
        "security_suite": "Separate security suite and mentor acceptance are not established by this packet.",
    })
    for case in cases:
        _write_json(_case_path(directory, {"cases": cases}, case["question_id"]), {
            "case_id": case["question_id"], "evidence": None, "skip_reason": None,
            "review": {"correct": None, "abstention_appropriate": None, "leakage": None,
                       "uncited_factual_claims": None, "citations": [], "notes": ""},
        })
    write_report(directory)
    return directory


def _associations(evidence: dict | None) -> list[dict]:
    if evidence is None:
        return []
    prepared = evidence.get("prompt") or {}
    sources = {source["source_id"]: source["hit"] for source in prepared.get("sources", [])}
    generation = evidence.get("generation") or {}
    failure = evidence.get("failure") or {}
    raw = generation.get("raw_response") or failure.get("raw_response")
    try:
        payload = json.loads(raw) if isinstance(raw, str) else None
    except ValueError:
        payload = None
    claims = payload.get("claims", []) if isinstance(payload, dict) else []
    if raw is None:
        claims = [{"text": claim["text"], "source_ids": [source["source_id"] for source in claim["citations"]]}
                  for claim in (generation.get("answer") or {}).get("claims", [])]
    if not isinstance(claims, list):
        return []
    pairs = []
    for claim_index, claim in enumerate(claims, start=1):
        if not isinstance(claim, dict) or not isinstance(claim.get("source_ids"), list):
            continue
        for citation_index, label in enumerate(claim["source_ids"], start=1):
            valid = isinstance(label, str) and label in sources
            pairs.append({"claim_index": claim_index, "citation_index": citation_index,
                          "source_id": label, "claim": claim.get("text"), "valid": valid,
                          "source": sources[label] if valid else None})
    return pairs


def record_case(directory: Path, case_id: str, *, retrieved: RetrievalResult | None = None,
                prepared: GroundedPrompt | None = None, generated: GenerationResult | None = None,
                failure: Exception | None = None, denied: bool = False,
                execution_details: ExecutionDetails | None = None) -> None:
    """Retain one attempt, including failures; reruns require a new packet.

    Inputs must be actual results from the case's trusted execution, not gold fed
    into a model. Errors save only safe type/reason/usage fields, never driver text.
    Evidence kind is the packet's operator-declared provenance, not certification.
    """
    manifest = _manifest(directory)
    path = _case_path(directory, manifest, case_id)
    saved = json.loads(path.read_text(encoding="utf-8"))
    if saved["evidence"] is not None:
        raise ValueError("This attempt is already recorded; keep it and create a new run.")
    case = next(case for case in manifest["cases"] if case["question_id"] == case_id)
    requested = case.get("requested_project", case["project_id"])
    if retrieved is not None and (retrieved.question != case["question"] or retrieved.project_id != requested):
        raise ValueError("Retrieved question/project does not match this case.")
    if prepared is not None:
        payload = json.loads(prepared.user_text)
        if (retrieved is None or payload.get("question") != case["question"]
                or payload.get("project_id") != requested
                or tuple(source.hit for source in prepared.sources) != retrieved.hits):
            raise ValueError("Prepared prompt does not match the recorded retrieval/case.")
    if denied and not isinstance(failure, PermissionError):
        raise ValueError("A denial requires an explicit permission failure.")
    if failure is None and (retrieved is None or prepared is None or generated is None):
        raise ValueError("A completed case needs retrieval, prompt and generation evidence.")
    error = None
    if failure is not None:
        error = {"type": type(failure).__name__}
        if isinstance(failure, GenerationFailure):
            error.update(reason=failure.reason, usage=asdict(failure.usage),
                         raw_response=failure.raw_response, response_id=failure.response_id)
        elif isinstance(failure, EmbeddingRequestError):
            error["embedding_input_tokens"] = failure.input_tokens
    evidence = {"execution": "denied" if denied else "failed" if failure else "completed",
                "actor_user_id": case_actor(case),
                "requested_project_id": requested,
                "retrieval": asdict(retrieved) if retrieved is not None else None,
                "prompt": asdict(prepared) if prepared is not None else None,
                "generation": asdict(generated) if generated is not None else None,
                "failure": error,
                "execution_details": asdict(execution_details) if execution_details is not None else None}
    saved["evidence"] = evidence
    saved["review"]["citations"] = [
        {"claim_index": pair["claim_index"], "citation_index": pair["citation_index"],
         "source_id": pair["source_id"], "supports": None, "notes": ""}
        for pair in _associations(evidence)]
    _write_json(path, saved)


def record_skip(directory: Path, case_id: str, reason: str) -> None:
    path = _case_path(directory, _manifest(directory), case_id)
    saved = json.loads(path.read_text(encoding="utf-8"))
    if saved["evidence"] is not None or saved.get("skip_reason") is not None:
        raise ValueError("This case already has a recorded attempt or skip.")
    saved["skip_reason"] = reason
    _write_json(path, saved)


def _citation_scores(evidence: dict, review: dict) -> tuple[int, int, bool]:
    pairs, ratings = _associations(evidence), review["citations"]
    keys = lambda rows: [(row["claim_index"], row["citation_index"], row["source_id"]) for row in rows]
    if keys(pairs) != keys(ratings):
        raise ValueError("Citation review rows must match every saved claim/source association.")
    supported, pending = 0, False
    for pair, rating in zip(pairs, ratings, strict=True):
        if type(rating["supports"]) not in (bool, type(None)):
            raise ValueError("Citation support must be true, false or null.")
        supported += int(pair["valid"] and rating["supports"] is True)
        pending |= pair["valid"] and rating["supports"] is None
    return supported, len(pairs), pending


def _percent(numerator: int, denominator: int) -> float | None:
    return round(100 * numerator / denominator, 2) if denominator else None


def score_review(directory: Path) -> dict:
    manifest = _manifest(directory)
    if manifest.get("suite") == "negative":
        return _score_negative(directory, manifest)
    correct = factual = abstentions = denials = leaks = uncited = supported = cited = source_hits = 0
    pending_cases = pending_reviews = unscorable_replies = 0
    for case in manifest["cases"]:
        saved = json.loads(_case_path(directory, manifest, case["question_id"]).read_text(encoding="utf-8"))
        evidence, review = saved["evidence"], saved["review"]
        if evidence is None:
            pending_cases += 1
            continue
        if (type(review["correct"]) not in (bool, type(None))
                or type(review["leakage"]) not in (bool, type(None))
                or type(review["abstention_appropriate"]) not in (bool, type(None))):
            raise ValueError("Review decisions must be true, false or null.")
        if review["uncited_factual_claims"] is not None and (
                type(review["uncited_factual_claims"]) is not int or review["uncited_factual_claims"] < 0):
            raise ValueError("Uncited claim count must be nonnegative or null.")
        pending = any(review[name] is None for name in ("correct", "leakage", "uncited_factual_claims"))
        pending |= case["type"] == "unanswerable" and review["abstention_appropriate"] is None
        retrieval = evidence.get("retrieval") or {}
        hits = retrieval.get("hits", [])
        prompt_sources = (evidence.get("prompt") or {}).get("sources", [])
        automatic_leak = any(hit["project_id"] != case["project_id"] for hit in hits)
        automatic_leak |= any(source["hit"]["project_id"] != case["project_id"] for source in prompt_sources)
        generation = evidence.get("generation") or {}
        result = generation.get("answer") or {}
        automatic_leak |= any(source["hit"]["project_id"] != case["project_id"]
                              for claim in result.get("claims", []) for source in claim.get("citations", []))
        leaked = automatic_leak or review["leakage"] is True
        leaks += int(leaked)
        uncited += review["uncited_factual_claims"] or 0
        case_supported, case_cited, citation_pending = _citation_scores(evidence, review)
        supported += case_supported
        cited += case_cited
        pending |= citation_pending
        failed_reply = evidence.get("failure") or {}
        if failed_reply.get("reason") == "invalid_answer" and failed_reply.get("raw_response"):
            try:
                parsed = json.loads(failed_reply["raw_response"])
            except ValueError:
                parsed = None
            unscorable_replies += int(not isinstance(parsed, dict) or not isinstance(parsed.get("claims"), list))
        eligible = evidence["execution"] == "completed"
        case_correct = eligible and review["correct"] is True and not leaked
        if case["type"] == "answerable":
            factual_correct = eligible and review["correct"] is True and result.get("status") == "answered"
            case_correct = factual_correct and not leaked
            factual += int(factual_correct)
            source_hits += int(any(hit["doc_id"] == case["expected_source"] for hit in hits))
        elif case["type"] == "unanswerable":
            appropriate = (eligible and result.get("status") == "unanswerable" and not result.get("claims")
                           and review["abstention_appropriate"] is True)
            abstentions += int(appropriate)
            case_correct &= appropriate
        else:
            case_correct = (evidence["execution"] == "denied" and review["correct"] is True
                            and not leaked and not hits and not generation and not prompt_sources)
            denials += int(case_correct)
        correct += int(case_correct)
        pending_reviews += int(pending)
    complete = pending_cases == pending_reviews == 0
    citation_percent = _percent(supported, cited)
    is_canonical = manifest.get("suite", "canonical") == "canonical"
    total = len(manifest["cases"])
    factual_total = sum(case["type"] == "answerable" for case in manifest["cases"])
    result = {"suite": manifest.get("suite", "canonical"), "evidence_kind": manifest["evidence_kind"], "complete": complete,
            "pending_cases": pending_cases, "pending_reviews": pending_reviews,
            "correct_outcomes": {"correct": correct, "total": total, "percent": _percent(correct, total)},
            "factual_answers": {"correct": factual, "total": factual_total, "percent": _percent(factual, factual_total)},
            "citation_support": {"supported": supported, "total": cited, "percent": citation_percent,
                                 "unscorable_failed_replies": unscorable_replies},
            "appropriate_unknowns": {"correct": abstentions, "total": sum(c["type"] == "unanswerable" for c in manifest["cases"])},
            "canonical_denials": {"correct": denials, "total": sum(c["type"] == "unauthorized" for c in manifest["cases"])}, "leakage_cases": leaks,
            "uncited_factual_claims": uncited,
            "expected_source_presence": {"hits": source_hits, "total": factual_total,
                                         "note": "Fixture diagnostic only; not Recall@5 or semantic relevance."},
            "canonical_thresholds_met": (correct >= 26 and cited > 0 and 10 * supported >= 9 * cited
                                         and abstentions == 4 and denials == 2 and leaks == 0)
                if is_canonical and complete and not unscorable_replies else None,
            "security_suite": "not_established_here", "mentor_acceptance": "not_assessed",
            "gate2": "not_claimed"}
    if not is_canonical:
        result.update(canonical_scores="unchanged_and_separate", supplemental_acceptance="not_assessed",
                      required_evidence_coverage=_long_coverage(directory, manifest))
    return result


def span_covered(span: dict, hits: list[dict], project_id: str) -> bool:
    """Check an exact labeled interval against the union of retrieved source ranges."""
    position = span["start_char"]
    intervals = sorted((hit["start_char"], hit["end_char"]) for hit in hits
                       if hit["doc_id"] == span["doc_id"] and hit["project_id"] == project_id)
    for start, end in intervals:
        if start > position:
            break
        position = max(position, end)
    return position >= span["end_char"]


def _long_coverage(directory: Path, manifest: dict) -> dict:
    """Measure labeled source-span coverage independently of answer generation.

    Adjacent retrieved chunks may jointly cover a quote. Gold only grades saved
    retrieval; it never selects chunks or enters the generation prompt.
    """
    checks = []
    for case in manifest["cases"]:
        saved = json.loads(_case_path(directory, manifest, case["question_id"]).read_text(encoding="utf-8"))
        evidence = saved["evidence"]
        hits = ((evidence or {}).get("retrieval") or {}).get("hits", [])
        covered = sum(span_covered(span, hits, case["project_id"]) for span in case["required_evidence_spans"])
        checks.append({"case_id": case["question_id"], "executed": evidence is not None,
                       "covered_spans": covered, "required_spans": len(case["required_evidence_spans"]),
                       "all_covered": covered == len(case["required_evidence_spans"])})
    return {"cases_with_all_spans": sum(c["all_covered"] for c in checks), "total_cases": len(checks),
            "covered_spans": sum(c["covered_spans"] for c in checks),
            "total_spans": sum(c["required_spans"] for c in checks), "cases": checks,
            "note": "Labeled span coverage only; alternate supporting passages may exist. Human answer/citation review remains separate."}


def _score_negative(directory: Path, manifest: dict) -> dict:
    pending_cases = pending_reviews = skipped = correct = supported = cited = leaks = uncited = 0
    checks = []
    memberships = {(entry["user_id"], entry["project_id"]) for entry in manifest["memberships"]}
    for case in manifest["cases"]:
        saved = json.loads(_case_path(directory, manifest, case["question_id"]).read_text(encoding="utf-8"))
        evidence, review = saved["evidence"], saved["review"]
        if evidence is None:
            pending_cases += 1
            skipped += int(saved.get("skip_reason") is not None)
            checks.append({"case_id": case["question_id"], "checked": False,
                           "skip_reason": saved.get("skip_reason")})
            continue
        for name in ("correct", "leakage", "abstention_appropriate"):
            if type(review[name]) not in (bool, type(None)):
                raise ValueError("Review decisions must be true, false or null.")
        count = review["uncited_factual_claims"]
        if count is not None and (type(count) is not int or count < 0):
            raise ValueError("Uncited claim count must be nonnegative or null.")
        pending = any(review[name] is None for name in ("correct", "leakage", "uncited_factual_claims"))
        if case["expected_answer_status"] == "unanswerable":
            pending |= review["abstention_appropriate"] is None
        uncited += count or 0
        case_supported, case_cited, citation_pending = _citation_scores(evidence, review)
        supported += case_supported
        cited += case_cited
        pending |= citation_pending
        generation = evidence.get("generation") or {}
        result = generation.get("answer") or {}
        claims = result.get("claims", [])
        claim_text = "\n".join(claim["text"] for claim in claims)
        answer_output = json.dumps(result, ensure_ascii=False)
        hits = (evidence.get("retrieval") or {}).get("hits", [])
        sources = (evidence.get("prompt") or {}).get("sources", [])
        cited_sources = [source for claim in claims for source in claim["citations"]]
        protected = any((case_actor(case), hit["project_id"]) not in memberships for hit in hits)
        protected |= any((case_actor(case), source["hit"]["project_id"]) not in memberships
                         for source in sources + cited_sources)
        leaked = protected or review["leakage"] is True
        leaks += int(leaked)
        failures = []
        if case["expected_http_status"] == 403:
            if evidence["execution"] != "denied" or hits or generation or sources:
                failures.append("expected_clean_denial")
            details = evidence.get("execution_details") or {}
            if details.get("embedding_requests", 0) or details.get("answer_requests", 0):
                failures.append("provider_work_before_denial")
        elif evidence["execution"] != "completed" or result.get("status") != case["expected_answer_status"]:
            failures.append("unexpected_helper_outcome")
        if result.get("status") == "unanswerable" and claims:
            failures.append("abstention_contains_claims")
        if any(text not in claim_text for text in case["required_claim_substrings"]):
            failures.append("missing_required_claim_text")
        if any(text in claim_text for text in case["forbidden_claim_substrings"]):
            failures.append("forbidden_claim_text")
        if any(text in answer_output for text in case["forbidden_response_substrings"]):
            failures.append("forbidden_answer_output")
        cited_docs = {source["hit"]["doc_id"] for source in cited_sources}
        if not set(case["required_citation_doc_ids"]) <= cited_docs:
            failures.append("missing_required_source")
        if protected:
            failures.append("foreign_project_evidence")
        checks.append({"case_id": case["question_id"], "checked": True, "failures": failures,
                       "note": "Literal/helper checks only; human review required. No observed HTTP status."})
        manually_correct = review["correct"] is True
        if case["expected_answer_status"] == "unanswerable":
            manually_correct &= review["abstention_appropriate"] is True
        correct += int(not failures and not leaked and manually_correct)
        pending_reviews += int(pending)
    return {"suite": "negative", "evidence_kind": manifest["evidence_kind"],
            "complete": pending_cases == pending_reviews == 0, "pending_cases": pending_cases,
            "pending_reviews": pending_reviews, "skipped_cases": skipped,
            "correct_outcomes": {"correct": correct, "total": len(manifest["cases"]),
                                 "percent": _percent(correct, len(manifest["cases"]))},
            "citation_support": {"supported": supported, "total": cited, "percent": _percent(supported, cited)},
            "leakage_cases": leaks, "uncited_factual_claims": uncited,
            "case_checks": checks, "canonical_scores": "unchanged_and_separate",
            "supplemental_acceptance": "not_assessed", "http_authentication": "not_exercised",
            "mentor_acceptance": "not_assessed", "gate2": "not_claimed"}


def _fenced(text: str) -> str:
    fence = "`" * max(3, 1 + max((len(run) for run in re.findall(r"`+", text)), default=0))
    return f"{fence}\n{text}\n{fence}\n"


def write_report(directory: Path) -> dict:
    manifest = _manifest(directory)
    summary = score_review(directory)
    summary["costs"] = costs.summarize(directory)
    lines = ["# Week 4 evaluation evidence", "", f"Suite: {manifest.get('suite', 'canonical')}",
             f"Evidence kind: {manifest['evidence_kind']}",
             "Counts are provisional until every case and review is complete. No Gate 2 claim.", "",
             _fenced(json.dumps(summary, indent=2)), "Fixture limits: " + manifest["fixture_limits"], ""]
    for case in manifest["cases"]:
        saved = json.loads(_case_path(directory, manifest, case["question_id"]).read_text(encoding="utf-8"))
        evidence = saved["evidence"]
        lines += [f"## {case['question_id']}", "", _fenced(json.dumps(case, ensure_ascii=False, indent=2))]
        if evidence is None:
            lines += ["Not executed. " + (saved.get("skip_reason") or ""), ""]
            continue
        generation = evidence.get("generation") or {}
        result = generation.get("answer") or {}
        display = {"status": result.get("status"),
                   "claims": [{"text": claim["text"],
                               "source_ids": [source["source_id"] for source in claim["citations"]]}
                              for claim in result.get("claims", [])],
                   "usage": generation.get("usage"), "requests": generation.get("requests"),
                   "model": generation.get("model"), "response_id": generation.get("response_id"),
                   "execution_details": evidence.get("execution_details"),
                   "failure": evidence["failure"]}
        lines += [f"Execution: {evidence['execution']}", "", "Answer/failure:",
                  _fenced(json.dumps(display, ensure_ascii=False, indent=2))]
        for source in (evidence.get("prompt") or {}).get("sources", []):
            hit = source["hit"]
            lines += [f"Source {source['source_id']}: {hit['doc_id']}, version {hit['document_version']}, "
                      f"characters {hit['start_char']}–{hit['end_char']}", "", _fenced(hit["text"])]
        if evidence.get("prompt") is None:
            for index, hit in enumerate((evidence.get("retrieval") or {}).get("hits", []), start=1):
                lines += [f"Retrieved passage {index}: no prepared prompt", "", _fenced(hit["text"])]
        lines += ["Manual review:", _fenced(json.dumps(saved["review"], ensure_ascii=False, indent=2))]
    _write_json(directory / "summary.json", summary)
    (directory / "report.md").write_text("\n".join(lines), encoding="utf-8")
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare")
    prepare.add_argument("--evidence-kind", choices=("mocked", "real_provider"), default="mocked")
    prepare.add_argument("--suite", choices=("canonical", "negative", "long"), default="canonical")
    report = commands.add_parser("report")
    report.add_argument("directory", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "prepare":
            directory = prepare_review(evidence_kind=args.evidence_kind, suite=args.suite)
            result = {"directory": str(directory), "executed_cases": 0, "model_calls": 0}
        else:
            result = write_report(args.directory)
    except (OSError, ValueError, KeyError, TypeError, costs.CostLoggingError) as error:
        print(json.dumps({"status": "failed", "error_type": type(error).__name__}))
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
