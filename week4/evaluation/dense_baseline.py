"""Benchmark exact dense retrieval on paired long-document questions without generation."""

import argparse
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
from uuid import uuid4

from psycopg import IsolationLevel

from week4.evaluation import evaluate, long_data
from week4.evaluation.run import load_query_cache, preflight
from week4.infra import costs, database, embeddings, provider
from week4.ingestion.chunking import count_tokens
from week4.ingestion.documents import hash_text
from week4.rag import search

QUESTIONS_PATH = long_data.OUTPUT_ROOT / "natural_questions.json"


def natural_cases(originals: list[dict], questions: dict[str, str]) -> list[dict]:
    if set(questions) != {case["question_id"] for case in originals}:
        raise ValueError("Supply one natural question for each source case.")
    original_texts = {case["question"].casefold().strip() for case in originals}
    normalized = [text.strip().casefold() if isinstance(text, str) else "" for text in questions.values()]
    if (not all(normalized) or len(normalized) != len(set(normalized))
            or original_texts.intersection(normalized)):
        raise ValueError("Natural questions must be distinct, nonblank and different from the originals.")
    return [
        {**case, "source_case_id": case["question_id"], "question_id": case["question_id"].replace("-HARD-", "-NAT-"),
         "question": questions[case["question_id"]]}
        for case in originals
    ]


def retrieve_cases(connection, cases: list[dict], vectors: dict) -> list[dict]:
    results = []
    for case in cases:
        hits = search.search_project(
            connection, user_id=evaluate.case_actor(case), project_id=case["project_id"],
            query_vector=vectors[hash_text(case["question"])], top_k=search.MAX_TOP_K,
        )
        results.append({"case_id": case["question_id"], "question": case["question"],
                        "project_id": case["project_id"],
                        "hits": [{**asdict(hit), "chunk_id": str(hit.chunk_id)} for hit in hits]})
    return results


def grade(cases: list[dict], results: list[dict]) -> dict:
    rows = []
    cutoff = search.DEFAULT_TOP_K
    for case, result in zip(cases, results, strict=True):
        hits = result["hits"]
        spans = [
            {**span, "first_covered_at": next((k for k in range(1, len(hits) + 1)
                                              if evaluate.span_covered(span, hits[:k], case["project_id"])), None)}
            for span in case["required_evidence_spans"]
        ]
        rows.append({"case_id": case["question_id"], "source_case_id": case.get("source_case_id", case["question_id"]),
                     "project_id": case["project_id"],
                     "evidence_document_count": len({span["doc_id"] for span in spans}),
                     "primary_document_at_5": any(hit["doc_id"] == case["expected_source"] for hit in hits[:cutoff]),
                     "spans": spans})

    def at(k: int) -> dict:
        covered = [sum(span["first_covered_at"] is not None and span["first_covered_at"] <= k
                       for span in row["spans"]) for row in rows]
        return {"cases_with_all_spans": sum(n == len(row["spans"]) for n, row in zip(covered, rows, strict=True)),
                "covered_spans": sum(covered)}

    return {"total_cases": len(rows), "total_spans": sum(len(row["spans"]) for row in rows),
            "primary_document_at_5": sum(row["primary_document_at_5"] for row in rows),
            "at_5": at(cutoff), "at_20": at(search.MAX_TOP_K), "cases": rows}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true", help="Run read-only retrieval and embed uncached questions.")
    parser.add_argument("--max-input-tokens", type=int, default=0, help="Cap for one optional paid embedding batch.")
    parser.add_argument("--query-cache", type=Path, help="Saved embeddings for the natural questions.")
    parser.add_argument("--control-cache", type=Path, help="Saved embeddings for rerunning all original questions.")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)

    source = long_data.load_suite()
    originals = source["cases"]
    questions = QUESTIONS_PATH.read_bytes()
    cases = natural_cases(originals, json.loads(questions))
    cache = load_query_cache(args.query_cache)
    missing = {hash_text(case["question"]): case["question"] for case in cases
               if hash_text(case["question"]) not in cache}
    token_estimate = sum(count_tokens(text) for text in missing.values())
    control = load_query_cache(args.control_cache)
    if args.control_cache is not None and any(hash_text(case["question"]) not in control for case in originals):
        parser.error("--control-cache must cover every original question.")
    plan = {"questions": len(cases), "cached_questions": len(cases) - len(missing),
            "control_questions": len(originals) if args.control_cache is not None else 0,
            "new_embedding_requests": int(bool(missing)), "estimated_new_input_tokens": token_estimate,
            "generation_requests": 0}
    if not args.execute:
        print(json.dumps(plan, indent=2))
        return 0
    if args.max_input_tokens < token_estimate:
        parser.error(f"Set --max-input-tokens to cover the approved batch of {token_estimate} estimated tokens.")

    snapshot = preflight(originals, suite="long")
    output = args.output or evaluate.RUNS_ROOT / f"dense-baseline-{uuid4().hex[:12]}"
    output.mkdir(parents=True, exist_ok=False)
    run = {**plan, "questions_sha256": sha256(questions).hexdigest(),
           "long_suite_sha256": sha256(source["raw"]).hexdigest(),
           "control_cache_sha256": sha256(args.control_cache.read_bytes()).hexdigest() if args.control_cache else None,
           "embedding_model": embeddings.EMBEDDING_MODEL, "top_k": search.DEFAULT_TOP_K,
           "saved_candidate_depth": search.MAX_TOP_K,
           "documents": [{k: row[k] for k in ("doc_id", "project_id", "version", "content_hash",
                                              "chunking_hash", "chunk_count")}
                         for row in snapshot["documents"]]}
    evaluate._write_json(output / "run.json", run)

    vectors = {key: entry["vector"] for key, entry in cache.items()}
    if missing:
        with provider.create_client() as client, costs.CostLog(output) as cost_log:
            batch = embeddings.create_missing_embeddings(client, missing, max_texts=len(missing),
                                                         max_input_tokens=args.max_input_tokens, cost_log=cost_log)
        vectors.update(batch.vectors)
    evaluate._write_json(output / "query_embeddings.json", {
        "model": embeddings.EMBEDDING_MODEL, "dimensions": embeddings.EMBEDDING_DIMENSIONS,
        "entries": [{"question": case["question"], "text_hash": hash_text(case["question"]),
                     "vector": vectors[hash_text(case["question"])]} for case in cases]})

    with database.connect_database() as connection:
        connection.read_only = True
        connection.isolation_level = IsolationLevel.REPEATABLE_READ
        natural_results = retrieve_cases(connection, cases, vectors)
        control_results = retrieve_cases(connection, originals, {key: entry["vector"] for key, entry in control.items()}) if control else []

    evaluate._write_json(output / "rankings.json", {"natural": natural_results, "control": control_results})
    summary = {"natural": grade(cases, natural_results), "costs": costs.summarize(output)}
    if control_results:
        summary["control"] = grade(originals, control_results)
    evaluate._write_json(output / "summary.json", summary)
    print(json.dumps({"output": str(output), **{group: {k: v for k, v in summary[group].items() if k != "cases"}
                                                 for group in ("natural", "control") if group in summary}}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
