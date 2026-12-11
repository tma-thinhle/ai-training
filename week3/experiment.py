"""Compare chunkers by invoking the same main flow with different strategies."""

import argparse
import csv
import re
from statistics import median
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path


from week3 import evaluate
from week3.chunking import compare
from week3.documents import PROJECT_ROOT, load_document
from week3.embeddings import (
    EMBEDDING_DIMENSIONS, EMBEDDING_MODEL,
)
from week3.ingest import CHUNK_CACHE, load_manifest
from week3.verify import corpus_fingerprint
from week3.evaluate import write_json
from week3.storage import connect_database, initialize_database
from week3 import search, verify
from psycopg.rows import dict_row
from week3.chunking.spans import chunks_from_spans

MANIFEST = PROJECT_ROOT / "data/long-documents/manifest.json"
QUESTIONS = PROJECT_ROOT / "data/evaluation/long_questions.json"
REPORT_DIRECTORY = PROJECT_ROOT / "week3/reports/long-documents"
EVIDENCE_POLICY = "all_spans_fully_contained_in_returned_source_chunks"

def write_run_readme(output: Path, summaries: list[dict], question_count: int | None = None,
                     title: str = "Kết quả chạy") -> None:
    """Keep one short entry point above the detailed artifacts."""
    lines = [f"# {title}", "", "**Đọc file này để xem kết quả cuối cùng của lần chạy.**", ""]
    if question_count is not None:
        lines += [f"Số câu có đáp án để chấm evidence: {question_count}. Điểm bên dưới đo việc lấy đủ evidence đã gán nhãn trong top-5 chunk.", ""]
    lines += ["| Chunker | Đủ evidence @5 | Trạng thái |", "| --- | ---: | --- |"]
    for row in summaries:
        count = row.get("answerable_queries", question_count)
        rate = row.get("complete_evidence_hit_rate_at_5", row.get("all_evidence_hit_rate_at_5"))
        score = f"{round(rate * count)}/{count}" if rate is not None and count else "Chưa đo"
        status = {"completed": "Hoàn tất", "failed": "Có lỗi", "interrupted": "Bị ngắt"}.get(row.get("status"), "Chưa xong")
        lines.append(f"| {row['strategy']} | {score} | {status} |")
    for row in summaries:
        errors = row.get("failed_or_missing_queries", 0)
        if errors:
            lines += ["", f"{row['strategy']}: {errors} lỗi xử lý; giữ nguyên trong báo cáo."]
    if not summaries:
        lines += ["", "Lần chạy chưa có kết quả chunker; xem artifacts/ để điều tra."]
    lines += ["", "Điểm evidence không phải tỷ lệ câu trả lời LLM đúng.", "",
              "Chi tiết từng chunker nằm trong thư mục `*-chunking/`. Các file dữ liệu, cấu hình,",
              "kiểm tra và ghi chú bổ sung nằm trong [artifacts/](artifacts/).", ""]
    (output / "README.md").write_text("\n".join(lines), encoding="utf-8")


INDEX_CATALOG_SQL = """
SELECT indexrel.relname AS name, pg_get_indexdef(i.indexrelid) AS definition,
       i.indisvalid AS valid, i.indisready AS ready,
       pg_relation_size(i.indexrelid) AS bytes
FROM pg_index i
JOIN pg_class tab ON tab.oid = i.indrelid
JOIN pg_namespace ns ON ns.oid = tab.relnamespace
JOIN pg_class indexrel ON indexrel.oid = i.indexrelid
WHERE ns.nspname = current_schema() AND tab.relname = 'document_chunks'
ORDER BY indexrel.relname
"""

LEGACY_SEARCH_SQL = """
SELECT chunk_id, doc_id, project_id, title, source, page,
       start_char, end_char, text, token_count, embedding_model,
       embedding <=> %s::vector AS distance
FROM document_chunks
WHERE project_id = %s AND embedding_model = %s
ORDER BY distance ASC, chunk_id ASC
LIMIT %s
"""


def active_source_chunks(records: list[dict], rows: list[dict]) -> list[dict]:
    """Check the existing chunk boundaries against source files without regenerating them."""
    keys = {(r["doc_id"], r["source"], r["page"]) for r in records}
    if any((r["doc_id"], r["source"], r["page"]) not in keys for r in rows):
        raise ValueError("Active corpus differs from the selected dataset; load it with the main test flow first.")
    chunks = []
    for record in records:
        selected = sorted((r for r in rows if (r["doc_id"], r["source"], r["page"]) ==
                           (record["doc_id"], record["source"], record["page"])), key=lambda r: r["start_char"])
        spans = [(r["start_char"] - record["start_char"], r["end_char"] - record["start_char"]) for r in selected]
        chunks.extend(chunks_from_spans(record, spans, 500, 75))
    if not verify.compare_index(verify.expected_rows(chunks), rows)["matches_manifest"]:
        raise ValueError("Active chunks do not match their source/model metadata.")
    return chunks


def plan_nodes(plan: dict) -> list[dict]:
    return [plan] + [node for child in plan.get("Plans", []) for node in plan_nodes(child)]


def readable_plan(value):
    """Omit long vector constants, retaining all observed plan structure and measurements."""
    if isinstance(value, dict):
        return {key: readable_plan(item) for key, item in value.items()}
    if isinstance(value, list):
        return [readable_plan(item) for item in value]
    if isinstance(value, str):
        return re.sub(r"'\[[^']+\]'::vector", "<query_vector>::vector", value)
    return value


def explain_variant(connection, cases: list[dict], vectors: dict, query: str,
                    settings: dict, repetitions: int, legacy: bool = False) -> dict:
    with connection.cursor() as cursor:
        for name, value in settings.items():
            cursor.execute("SELECT set_config(%s, %s, true)", (name, value))
    pending = []
    try:
        with connection.pipeline():
            for repeat in range(repetitions + 1):
                for case in cases:
                    cursor = connection.cursor()
                    vector = vectors[case["query_id"]]
                    parameters = ((vector, case["project_id"], EMBEDDING_MODEL, search.TOP_K) if legacy
                                  else (vector, case["project_id"], search.TOP_K))
                    cursor.execute("EXPLAIN (ANALYZE, BUFFERS, SETTINGS, FORMAT JSON) " + query,
                                   parameters, prepare=False)
                    pending.append((case, repeat, cursor))
        samples = {case["query_id"]: [] for case in cases}
        plans = {}
        for case, repeat, cursor in pending:
            plan = cursor.fetchone()[0][0]
            if repeat:
                samples[case["query_id"]].append({"execution_ms": plan["Execution Time"], "planning_ms": plan["Planning Time"]})
                plans.setdefault(case["query_id"], readable_plan(plan))
        results = []
        for case in cases:
            vector = vectors[case["query_id"]]
            parameters = ((vector, case["project_id"], EMBEDDING_MODEL, search.TOP_K) if legacy
                          else (vector, case["project_id"], search.TOP_K))
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(query, parameters, prepare=False)
                rows = cursor.fetchall()
            if any(row["project_id"] != case["project_id"] or row["embedding_model"] != EMBEDDING_MODEL for row in rows):
                raise ValueError("Benchmark returned an incompatible or unauthorized chunk.")
            results.append({"query_id": case["query_id"], "project_id": case["project_id"],
                            "question": case["question"], "samples": samples[case["query_id"]],
                            "plan": plans[case["query_id"]], "chunk_ids": [row["chunk_id"] for row in rows],
                            "distances": [row["distance"] for row in rows],
                            "complete_evidence_at_5": evaluate.score_query(case, rows).get("all_evidence_at_5")})
        return {"settings": settings, "repetitions": repetitions, "warmup_repetitions": 1, "results": results}
    finally:
        for case, repeat, cursor in pending:
            cursor.close()


def benchmark_indexes(output: Path, records: list[dict], cases: list[dict], dataset: str,
                      repetitions: int = 5) -> dict:
    """Measure the application SQL and diagnostic access paths using cached query vectors."""
    if repetitions < 1:
        raise ValueError("Require at least one measured repetition.")
    cases = [case for case in cases if case.get("expected_action", "answer") == "answer"]
    if not cases:
        raise ValueError("Benchmark requires answerable reference cases.")
    output.mkdir(parents=True, exist_ok=False)
    artifacts = output / "artifacts"
    artifacts.mkdir()
    report = {"status": "running", "dataset": dataset, "query_subset": "answerable cases", "started_at": datetime.now(timezone.utc).isoformat(),
              "cases": cases, "variants": {}, "model_requests": 0, "data_replaced": False,
              "notes": ["Uses existing source-verified chunks and cached query vectors; no generated answers.",
                        "EXPLAIN server execution timings include instrumentation, excluding network and model latency.",
                        "One warmup and five measured passes by default; variants run sequentially on the same data.",
                        "Diagnostic planner settings are transaction-local, not production defaults.",
                        "JIT is disabled consistently to avoid artificial compilation caused by forced-plan cost penalties.",
                        "Plans omit long query-vector literals; cache identity and SQL placeholders preserve reproducibility."]}
    try:
        vectors = {}
        for case in cases:
            vector = evaluate.load_query_vector(evaluate.QUERY_CACHE_DIRECTORY, case["question"], case["project_id"])
            if vector is None:
                raise ValueError("A query vector is not cached; run the main dataset test before benchmarking.")
            vectors[case["query_id"]] = vector
        report["query_fingerprints"] = {case["query_id"]: evaluate.embedding_fingerprint(case["question"]) for case in cases}
        with connect_database() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(verify.READ_INDEX_SQL)
                stored = cursor.fetchall()
                cursor.execute(INDEX_CATALOG_SQL)
                report["indexes_before"] = cursor.fetchall()
                cursor.execute(verify.READ_VERSIONS_SQL)
                report["server_versions"] = cursor.fetchone()
            chunks = active_source_chunks(records, stored)
            report.update(chunks=len(chunks), documents=len(records), embedding_models=sorted({r["embedding_model"] for r in stored}))
            # End preflight locks before applying the idempotent schema in another session.
            connection.commit()
            base = {"enable_seqscan": "on", "enable_indexscan": "on", "enable_bitmapscan": "on",
                    "enable_sort": "on", "jit": "off", "hnsw.iterative_scan": "strict_order"}
            print("EXPLAIN: original query and existing indexes", flush=True)
            report["variants"]["original-query-existing-indexes"] = explain_variant(
                connection, cases, vectors, LEGACY_SEARCH_SQL, base, repetitions, legacy=True)
            connection.commit()
        initialize_database()
        with connect_database() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute("ANALYZE document_chunks")
                cursor.execute(INDEX_CATALOG_SQL)
                report["indexes_after"] = cursor.fetchall()
            connection.commit()
            variants = {
                "exact-sequential-baseline": {**base, "enable_indexscan": "off", "enable_bitmapscan": "off"},
                "planner-default": base,
                "hnsw-diagnostic": {**base, "enable_seqscan": "off", "enable_bitmapscan": "off", "enable_sort": "off"},
                "project-btree-diagnostic": {**base, "enable_seqscan": "off", "enable_indexscan": "off"},
            }
            for name, settings in variants.items():
                print(f"EXPLAIN: {name}", flush=True)
                report["variants"][name] = explain_variant(connection, cases, vectors, search.SEARCH_CHUNKS_SQL,
                                                          settings, repetitions)
                connection.commit()
                write_json(artifacts / "benchmark.json", report)
        exact = {r["query_id"]: set(r["chunk_ids"]) for r in report["variants"]["exact-sequential-baseline"]["results"]}
        summaries = []
        for name, variant in report["variants"].items():
            elapsed = sorted(s["execution_ms"] for row in variant["results"] for s in row["samples"])
            nodes = [node for row in variant["results"] for node in plan_nodes(row["plan"]["Plan"])]
            summaries.append({
                "variant": name, "queries": len(cases), "measured_samples": len(elapsed),
                "median_execution_ms": median(elapsed), "p95_execution_ms": elapsed[max(0, (95 * len(elapsed) + 99) // 100 - 1)],
                "median_planning_ms": median(s["planning_ms"] for row in variant["results"] for s in row["samples"]),
                "indexes_observed": ", ".join(sorted({n["Index Name"] for n in nodes if "Index Name" in n})),
                "sequential_scan_plans": sum(any(n["Node Type"] == "Seq Scan" for n in plan_nodes(row["plan"]["Plan"])) for row in variant["results"]),
                "nearest_neighbor_recall_at_5": sum(len(exact[row["query_id"]] & set(row["chunk_ids"])) / len(exact[row["query_id"]]) for row in variant["results"]) / len(cases),
                "complete_evidence_queries": sum(row["complete_evidence_at_5"] == 1 for row in variant["results"]),
            })
        report["summary"] = summaries
        report["final_index_verification"] = verify.verify_chunks(chunks)
        if not report["final_index_verification"]["matches_manifest"]:
            raise ValueError("Active data changed during benchmarking.")
        report["status"] = "completed"
    except Exception as error:
        report.update(status="failed", error_type=type(error).__name__)
    finally:
        report["finished_at"] = datetime.now(timezone.utc).isoformat()
        report["implementation_sha256"] = {name: sha256((PROJECT_ROOT / "week3" / name).read_bytes()).hexdigest()
                                           for name in ("experiment.py", "search.py", "schema.sql", "verify.py")}
        write_json(artifacts / "benchmark.json", report)
        (artifacts / "query-before.sql").write_text(LEGACY_SEARCH_SQL, encoding="utf-8")
        (artifacts / "query-after.sql").write_text(search.SEARCH_CHUNKS_SQL, encoding="utf-8")
        if report.get("summary"):
            with (artifacts / "summary.csv").open("w", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=list(report["summary"][0]))
                writer.writeheader()
                writer.writerows(report["summary"])
        lines = ["# Kết quả kiểm tra index", "", "**Đọc file này để xem kết quả cuối cùng của lần chạy.**", "",
                 f"Trạng thái: {report['status']}.", ""]
        for row in report.get("summary", []):
            if row["variant"] == "planner-default":
                lines += [f"Query hiện tại: median {row['median_execution_ms']:.4f} ms trên server.",
                          f"Đủ evidence: {row['complete_evidence_queries']}/{row['queries']} câu.", ""]
        lines += ["Đây là phép đo database; không đo chất lượng câu trả lời LLM.", "",
                  "SQL, execution plans và số liệu đầy đủ nằm trong [artifacts/](artifacts/).", ""]
        (output / "README.md").write_text("\n".join(lines), encoding="utf-8")
    return report


def load_inputs() -> tuple[list[dict], list[dict], list[dict]]:
    entries = load_manifest(MANIFEST)
    records = [record for entry in entries for record in load_document(entry)]
    cases = evaluate.load_cases(entries, QUESTIONS)
    sources = {(record["doc_id"], record["source"], record["page"]): record for record in records}
    for entry in entries:
        matching = [record for record in records if record["doc_id"] == entry["doc_id"]]
        if len(matching) != 1 or sha256(matching[0]["text"].encode("utf-8")).hexdigest() != entry["text_sha256"]:
            raise ValueError("Long source does not match its frozen manifest hash.")
    for case in cases:
        if case.get("evidence_match") != EVIDENCE_POLICY or not case.get("required_evidence"):
            raise ValueError("Each long question requires source evidence and the fixed match policy.")
        for span in case["required_evidence"]:
            source = sources.get((span["doc_id"], span["source"], span["page"]))
            if source is None or source["project_id"] != case["project_id"]:
                raise ValueError("Evidence source is missing or belongs to another project.")
            start, end = span["start_char"], span["end_char"]
            if (type(start) is not int or type(end) is not int
                    or not 0 <= start < end <= len(source["text"])
                    or source["text"][start:end] != span["text"]
                    or sha256(source["text"].encode("utf-8")).hexdigest() != span["source_text_sha256"]
                    or span["doc_id"] not in case["relevant_doc_ids"]):
                raise ValueError("Evidence span does not match its frozen source.")
    return entries, records, cases


def run_strategy(records: list[dict], cases: list[dict], strategy: str, directory: Path,
                 max_tokens: int, overlap_tokens: int, chunk_cache: Path, query_cache: Path,
                 reference_time: str | None = None) -> dict:
    """The comparison delegates each strategy to the main application flow."""
    from week3.run import run_pipeline
    return run_pipeline(records, cases, strategy, directory, max_tokens, overlap_tokens,
                        chunk_cache, query_cache, reference_time)


def run_experiment(output: Path, strategies: list[str], max_tokens: int = 500,
                   overlap_tokens: int = 75, chunk_cache: Path = CHUNK_CACHE,
                   query_cache: Path = evaluate.QUERY_CACHE_DIRECTORY,
                   dataset: str = "long-documents", questions_path: Path | None = None) -> list[dict]:
    from week3.run import load_dataset
    from week3.search import MAX_COSINE_DISTANCE
    entries, records, cases, reference_time = load_dataset(dataset, questions_path) if questions_path else load_dataset(dataset)
    output.mkdir(parents=True, exist_ok=False)
    artifacts = output / "artifacts"
    artifacts.mkdir()
    write_json(artifacts / "corpus-manifest.json", entries)
    write_json(artifacts / "questions.json", cases)
    if questions_path:
        (artifacts / "question-fixture.json").write_bytes(questions_path.read_bytes())
    summaries = []
    try:
        for strategy in strategies:
            summary = run_strategy(records, cases, strategy, output / f"{strategy}-chunking",
                                   max_tokens, overlap_tokens, chunk_cache, query_cache, reference_time)
            summaries.append({key: value for key, value in summary.items() if key != "implementation_sha256"})
            write_json(artifacts / "comparison.json", summaries)
            fields = list(dict.fromkeys(field for row in summaries for field in row))
            with (artifacts / "comparison.csv").open("w", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=fields)
                writer.writeheader()
                writer.writerows(summaries)
            print(f"{strategy}: {summary['status']}", flush=True)
    finally:
        write_json(artifacts / "run.json", {
            "dataset": dataset, "strategies": strategies,
            "max_cosine_distance": MAX_COSINE_DISTANCE, "reference_time_utc": reference_time,
            "cutoff_origin": "Frozen calibration-F1 selection from reports/retrieval-abstention/2026-12-03_081701_UTC/artifacts/results.json; not tuned on this run.",
            "max_tokens": max_tokens, "overlap_tokens": overlap_tokens,
            "embedding_model": EMBEDDING_MODEL, "dimensions": EMBEDDING_DIMENSIONS,
            "top_k": 5, "metric": "cosine_distance", "evidence_match": sorted({c.get("evidence_match", EVIDENCE_POLICY) for c in cases}),
            "question_fixture": str(questions_path) if questions_path else None,
            "question_fixture_sha256": sha256((artifacts / "question-fixture.json").read_bytes()).hexdigest() if questions_path else None,
            "corpus_fingerprint": corpus_fingerprint(entries),
            "questions_fingerprint": corpus_fingerprint(cases),
            "implementation_sha256": {
                name: sha256((PROJECT_ROOT / "week3" / name).read_bytes()).hexdigest()
                for name in ("experiment.py", "run.py", "rag.py", "evaluate.py", "ingest.py", "verify.py", "documents.py", "search.py",
                             "chunking/library.py", "chunking/llm.py", "chunking/compare.py")
            },
            "chunk_cache": str(chunk_cache), "query_cache": str(query_cache),
            "finished_at": datetime.now(timezone.utc).isoformat(),
            "active_index": "Last strategy whose ingestion committed; see ingestion.json files.",
        })
        write_run_readme(output, summaries, sum(c.get("expected_action", "answer") == "answer" for c in cases),
                         f"Kết quả: {dataset}")
    return summaries


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strategies", nargs="+", choices=compare.STRATEGIES, default=list(compare.STRATEGIES))
    parser.add_argument("--output", type=Path)
    parser.add_argument("--questions", type=Path, help="Optional compact question/answer/evidence fixture.")
    parser.add_argument("--dataset", choices=("short-documents", "long-documents", "retrieval-abstention"), default="long-documents")
    args = parser.parse_args(argv)
    if len(set(args.strategies)) != len(args.strategies):
        parser.error("Choose each strategy once.")
    output = args.output or REPORT_DIRECTORY.parent / args.dataset / datetime.now(timezone.utc).strftime("%Y-%m-%d_%H%M%S_UTC")
    print(f"Reports: {output}", flush=True)
    try:
        summaries = run_experiment(output, args.strategies, dataset=args.dataset, questions_path=args.questions)
        print(f"Read first: {output / 'README.md'}", flush=True)
        return 0 if all(row["status"] == "completed" for row in summaries) else 1
    except Exception as error:
        print(f"Experiment failed: {type(error).__name__}", flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
