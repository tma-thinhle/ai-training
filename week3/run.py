"""Plan or run the shared project-scoped RAG flow."""

import argparse
import json
import sys
from hashlib import sha256
from datetime import datetime, timezone
from pathlib import Path

from week3.documents import PROJECT_ROOT
from week3.embeddings import create_client, new_embedding_stats
from week3.evaluate import QUERY_CACHE_DIRECTORY, load_cases, plan_evaluation, write_json
from week3 import ingest, verify
from week3.ingest import load_manifest
from week3.storage import DatabaseConfigurationError, initialize_database
from week3 import documents, rag, search

REPORT_DIRECTORY = PROJECT_ROOT / "week3/reports"
DATASETS = ("short-documents", "long-documents", "retrieval-abstention")
UNRELATED_PROBES = [
    ("ALPHA", "What is the capital of the Canary Islands?"),
    ("BETA", "How often should I water an orchid houseplant?"),
    ("GAMMA", "What is the boiling point of ethanol at sea level?"),
]


def load_dataset(name: str, questions_path: Path | None = None) -> tuple[list[dict], list[dict], list[dict], str]:
    """Adapt existing fixture formats; all datasets then enter the same pipeline."""
    from week3 import evaluate, experiment
    reference_time = datetime.now(timezone.utc).isoformat()
    if name == "long-documents":
        entries, records, cases = experiment.load_inputs()
    elif name == "retrieval-abstention":
        fixture, entries, records, cases = evaluate.load_abstention_inputs()
        reference_time = fixture["reference_time_utc"]
    elif name == "short-documents":
        entries = load_manifest()
        records = [record for entry in entries for record in documents.load_document(entry)]
        cases = load_cases(entries)
    else:
        raise ValueError("Unknown dataset.")
    if questions_path is not None:
        cases = evaluate.load_evidence_cases(entries, records, questions_path)
    return entries, records, [{**case, "expected_action": case.get("expected_action", "answer")} for case in cases], reference_time


def evaluate_index(chunks: list[dict], cases: list[dict], directory: Path, cache: Path,
                   reference_time: str, max_distance: float = search.MAX_COSINE_DISTANCE) -> dict:
    from week3 import evaluate
    started = datetime.now(timezone.utc)
    all_cases = [{**case, "expected_action": case.get("expected_action", "answer")} for case in cases]
    all_cases += [{"query_id": f"UNRELATED-{project}", "project_id": project,
                   "question": question, "expected_action": "abstain", "probe": True}
                  for project, question in UNRELATED_PROBES]
    results = []
    for case in all_cases:
        result = evaluate.empty_result(case) if case["expected_action"] == "answer" else {
            "query_id": case["query_id"], "project_id": case["project_id"], "question": case["question"],
            "status": "not_run", "expected_doc_ids": [], "retrieved_chunks": [], "retrieved_doc_ids": [],
            "recall_at_5": None, "hit_at_5": None, "reciprocal_rank_at_5": None,
        }
        result.update(expected_action=case["expected_action"], probe=case.get("probe", False),
                      split=case.get("split"), scope_control=case.get("scope_control", False),
                      retrieval_status="not_run")
        results.append(result)
    stats = new_embedding_stats()
    stats.pop("reused_chunks")
    stats.update(query_cache_hits=0, embedding_request_limit=len(all_cases))
    report = {
        "status": "running", "started_at": started.isoformat(), "reference_time_utc": reference_time,
        "max_cosine_distance": max_distance, "results": results, "activity": stats, "answer_activity": rag.new_stats(),
        "permission_checks": evaluate.permission_cases(), "index_verification": {"matches_manifest": False},
        "cases": all_cases,
        "limitations": [
            "Cutoff rejects low similarity, not every unsupported question; it was calibrated on another synthetic corpus.",
            "Decision accuracy scores answer/abstain/clarify labels; generated answer correctness is not automatically graded.",
            "Citation membership is checked; that check does not establish semantic support for every generated claim.",
            "Required-evidence coverage is separate from response correctness. One run per chunker; model output can vary.",
        ],
    }
    try:
        report["index_verification"] = verify.verify_chunks(chunks)
        write_json(directory / "verification.json", report["index_verification"])
        if not report["index_verification"]["matches_manifest"]:
            raise ValueError("Index does not match prepared chunks.")
        with create_client() as client:
            for case, row in zip(all_cases, results):
                phase = "retrieval"
                try:
                    search.require_project_access(case["project_id"], case["project_id"])
                    search.validate_question(case["question"])
                    with search.connect_database() as connection:
                        vector = evaluate.get_query_vector(client, case["question"], case["project_id"], cache, stats)
                        context = search.retrieve_context(connection, vector, case["project_id"], case["project_id"], max_distance)
                    row.update(status="ok", context_status=context["status"],
                               context_tokens=sum(c["token_count"] for c in context["chunks"]),
                               candidates=context["candidates"], nearest_distance=min((c["distance"] for c in context["candidates"]), default=None),
                               retrieved_chunks=[{**c, "rank": rank} for rank, c in enumerate(context["chunks"], 1)])
                    if case["expected_action"] == "answer":
                        row.update(evaluate.score_query(case, context["chunks"]))
                        row["raw_recall_at_5"] = evaluate.score_query(case, context["candidates"])["recall_at_5"]
                        if case.get("required_evidence"):
                            row["raw_all_evidence_at_5"] = evaluate.score_query(case, context["candidates"])["all_evidence_at_5"]
                            for k in (1, 3, 5):
                                row[f"all_evidence_at_{k}"] = evaluate.score_query(case, context["chunks"][:k])["all_evidence_at_5"]
                    row["retrieval_status"] = "ok"
                    phase = "response"
                    row.update(rag.respond(client, case["question"], context, reference_time, report["answer_activity"]))
                except Exception as error:
                    row.update(status="scope_violation" if isinstance(error, search.SearchScopeError) else "error",
                               error_type=type(error).__name__, error_stage=phase)
                    if phase == "retrieval":
                        row["retrieval_status"] = "error"
                    if phase == "retrieval" and case["expected_action"] == "answer":
                        row.update(recall_at_5=0.0, hit_at_5=0, reciprocal_rank_at_5=0.0)
                        if case.get("required_evidence"):
                            row.update(evidence_recall_at_5=0.0, all_evidence_at_1=0, all_evidence_at_3=0, all_evidence_at_5=0)
        evaluate.check_permissions(report["permission_checks"])
        report["final_index_verification"] = verify.verify_chunks(chunks)
        if not report["final_index_verification"]["matches_manifest"]:
            raise ValueError("Index changed during evaluation.")
        report["status"] = "completed" if all(r["status"] == "ok" for r in results) else "failed"
    except KeyboardInterrupt:
        report["status"] = "interrupted"
        raise
    except Exception as error:
        report.update(status="failed", error_type=type(error).__name__)
    finally:
        positives = [row for row in results if row["expected_action"] == "answer"]
        evidence_rows = [row for row in positives if "required_evidence" in row]
        probes = [row for row in results if row["probe"]]
        denied = sum(check["status"] == "denied" for check in report["permission_checks"])
        errors = sum(row["status"] != "ok" for row in results)
        summary = {
            "query_count": len(results), "successful_queries": len(results) - errors,
            "retrieval_successful_queries": sum(r["retrieval_status"] == "ok" for r in results),
            "failed_or_missing_queries": errors, "answerable_queries": len(positives),
            "accepted_answerable_queries": sum(r.get("decision") == "answer" and r["status"] == "ok" for r in positives),
            "decision_accuracy": sum(r.get("decision") == r["expected_action"] and r["status"] == "ok" for r in results) / len(results),
            "mean_recall_at_5": sum(r["recall_at_5"] for r in positives) / len(positives) if positives else None,
            "mean_evidence_recall_at_5": sum(r.get("evidence_recall_at_5", 0) for r in evidence_rows) / len(evidence_rows) if evidence_rows else None,
            "mean_answerable_context_tokens": sum(r.get("context_tokens", 0) for r in positives) / len(positives) if positives else None,
            "unrelated_probes": len(probes), "unrelated_rejected_by_cutoff": sum(r.get("reason") == "distance_cutoff" and r["status"] == "ok" for r in probes),
            "denied_permission_checks": denied, "scope_violation_queries": sum(r["status"] == "scope_violation" for r in results),
            "execution_checks_passed": report["status"] == "completed" and denied == 6,
        }
        for k in (1, 3, 5):
            summary[f"complete_evidence_hit_rate_at_{k}"] = sum(r.get(f"all_evidence_at_{k}", 0) for r in evidence_rows) / len(evidence_rows) if evidence_rows else None
        report["summary"] = summary
        report["finished_at"] = datetime.now(timezone.utc).isoformat()
        write_json(directory / "retrieval.json", report)
        evaluate.write_query_csv(directory / "retrieval.csv", results)
    return report


def run_pipeline(records: list[dict], cases: list[dict], strategy: str, directory: Path,
                 max_tokens: int = 500, overlap_tokens: int = 75, chunk_cache: Path | None = None,
                 query_cache: Path = QUERY_CACHE_DIRECTORY, reference_time: str | None = None) -> dict:
    from time import perf_counter
    from week3.chunking import compare
    directory.mkdir(parents=True, exist_ok=False)
    started = perf_counter()
    summary = {"strategy": strategy, "status": "running", "max_cosine_distance": search.MAX_COSINE_DISTANCE}
    try:
        print(f"{strategy}: chunking", flush=True)
        chunking = compare.compare_strategy(records, strategy, max_tokens, overlap_tokens)
        write_json(directory / "chunks.json", chunking)
        summary.update(chunking["summary"])
        summary["chunking_seconds"] = summary.pop("elapsed_seconds")
        if chunking["status"] != "completed":
            summary.update(status=chunking["status"], failed_phase="chunking")
            return summary
        chunks = [chunk for record in chunking["records"] for chunk in record["chunks"]]
        print(f"{strategy}: indexing {len(chunks)} chunks", flush=True)
        ingestion = ingest.ingest_chunks(chunks, directory, chunk_cache or ingest.CHUNK_CACHE)
        summary.update(document_embedding_requests=ingestion["activity"]["embedding_requests"],
                       document_cache_hits=ingestion["activity"]["reused_chunks"],
                       document_prompt_tokens=ingestion["activity"]["reported_prompt_tokens"])
        if ingestion["status"] != "completed":
            summary.update(status=ingestion["status"], failed_phase="ingestion")
            return summary
        summary["removed_chunks"] = ingestion["replacement"]["removed_chunks"]
        print(f"{strategy}: shared retrieval, cutoff and grounded responses", flush=True)
        report = evaluate_index(chunks, cases, directory, query_cache,
                                reference_time or datetime.now(timezone.utc).isoformat())
        summary.update(report["summary"], query_embedding_requests=report["activity"]["embedding_requests"],
                       query_cache_hits=report["activity"]["query_cache_hits"],
                       answer_requests=report["answer_activity"]["requests"],
                       answer_input_tokens=report["answer_activity"]["input_tokens"],
                       answer_output_tokens=report["answer_activity"]["output_tokens"])
        summary["status"] = "completed" if report["summary"]["execution_checks_passed"] else "failed"
    except KeyboardInterrupt:
        summary["status"] = "interrupted"
        raise
    except Exception as error:
        summary.update(status="failed", error_type=type(error).__name__)
    finally:
        summary["elapsed_seconds"] = perf_counter() - started
        summary["implementation_sha256"] = {
            name: sha256((PROJECT_ROOT / "week3" / name).read_bytes()).hexdigest()
            for name in ("run.py", "search.py", "rag.py", "api.py", "experiment.py", "evaluate.py", "ingest.py", "verify.py")
        }
        write_json(directory / "summary.json", summary)
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("test", "plan", "init-db", "explain"))
    parser.add_argument("--dataset", choices=DATASETS, default="long-documents")
    parser.add_argument("--chunker", choices=("paragraph", "library", "llm"), default="paragraph")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--questions", type=Path, help="Optional compact question/answer/evidence fixture for the selected corpus.")
    args = parser.parse_args(argv)
    supplied = argv if argv is not None else sys.argv[1:]
    if args.command == "init-db" and any(flag in supplied for flag in ("--dataset", "--chunker", "--output", "--questions")):
        parser.error("init-db initializes the schema only; dataset options belong to plan/test.")
    if args.command == "plan" and args.output is not None:
        parser.error("--output belongs to test.")
    if args.command == "explain" and "--chunker" in supplied:
        parser.error("explain measures the currently stored chunks; it does not regenerate chunk boundaries.")
    try:
        if args.command == "init-db":
            initialize_database()
            print("Database schema initialized.")
            return 0
        entries, records, cases, reference_time = load_dataset(args.dataset, args.questions) if args.questions else load_dataset(args.dataset)
        if args.command == "explain":
            from week3.experiment import benchmark_indexes
            output = args.output or REPORT_DIRECTORY / "index-benchmarks" / f"{args.dataset}-project-btree-hnsw" / datetime.now(timezone.utc).strftime("%Y-%m-%d_%H%M%S_UTC")
            report = benchmark_indexes(output, records, cases, args.dataset)
            print(json.dumps({"status": report["status"], "summary": report.get("summary", [])}, indent=2))
            print(f"Read first: {output / 'README.md'}")
            return 0 if report["status"] == "completed" else 1
        if args.command == "plan":
            from week3.chunking.compare import compare_strategy
            plan = {"dataset": args.dataset, "chunker": args.chunker, "documents": len(entries),
                    "source_records": len(records), "questions": len(cases),
                    "max_cosine_distance": search.MAX_COSINE_DISTANCE}
            if args.chunker == "llm":
                plan.update(chunk_count=None, boundary_requests=len(records))
            else:
                chunking = compare_strategy(records, args.chunker)
                plan.update(chunk_count=chunking["summary"]["chunks"], chunk_tokens=chunking["summary"]["chunk_tokens"], status=chunking["status"])
            plan["fixture_query_cache"] = plan_evaluation(cases, QUERY_CACHE_DIRECTORY)
            plan["additional_unrelated_probes"] = len(UNRELATED_PROBES)
            print(json.dumps(plan, indent=2))
            return 0 if plan.get("status", "completed") == "completed" else 1
        output = args.output or REPORT_DIRECTORY / args.dataset / datetime.now(timezone.utc).strftime("%Y-%m-%d_%H%M%S_UTC")
        output.mkdir(parents=True, exist_ok=False)
        (output / "artifacts").mkdir()
        path = output / f"{args.chunker}-chunking"
        from week3.experiment import write_run_readme
        summary = {"strategy": args.chunker, "status": "failed"}
        try:
            summary = run_pipeline(records, cases, args.chunker, path, reference_time=reference_time)
        finally:
            if (path / "summary.json").is_file():
                summary = json.loads((path / "summary.json").read_text(encoding="utf-8"))
            write_run_readme(output, [{"strategy": args.chunker, **summary}],
                             sum(c.get("expected_action", "answer") == "answer" for c in cases),
                             f"Kết quả: {args.dataset}")
        print(json.dumps({k: v for k, v in summary.items() if k != "implementation_sha256"}, indent=2))
        print(f"Read first: {output / 'README.md'}")
        return 0 if summary["status"] == "completed" else 1
    except DatabaseConfigurationError:
        print("DATABASE_URL is not configured. Set it in the repository-root .env or the process environment.", file=sys.stderr)
        return 1
    except Exception as error:
        print(f"Command failed: {type(error).__name__}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
