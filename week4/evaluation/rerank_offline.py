"""Rerank saved dense or hybrid top-ten candidates and grade the final five offline."""

import argparse
from hashlib import sha256
from importlib.metadata import version
import json
from math import ceil
from pathlib import Path
import platform
from statistics import median
from time import perf_counter_ns

from week4.evaluation import long_data
from week4.evaluation.dense_baseline import QUESTIONS_PATH, grade, natural_cases
from week4.rag.rerank import CANDIDATES, CPU_THREADS, MAX_LENGTH, MODEL, MODEL_SHA256, TOKENIZER_SHA256, MiniLMRanker
from week4.rag.search import DEFAULT_TOP_K as OUTPUT_K


def saved_order(dense: list[dict], ranked: list[dict], key: str) -> list[dict]:
    results = []
    for row, ranking in zip(dense, ranked, strict=True):
        by_id = {hit["chunk_id"]: hit for hit in row["hits"]}
        ids = [candidate["chunk_id"] for candidate in ranking[key]]
        if ((row["case_id"], row["question"]) != (ranking["case_id"], ranking["question"])
                or len(ids) != CANDIDATES or len(set(ids)) != CANDIDATES
                or any(chunk_id not in by_id or by_id[chunk_id]["project_id"] != row["project_id"]
                       for chunk_id in ids)):
            raise ValueError("Saved ordering must contain ten distinct candidates from the matching question and project.")
        if key == "scored_candidates" and set(ids) != {hit["chunk_id"] for hit in row["hits"][:CANDIDATES]}:
            raise ValueError("The saved dense reranker must use the original dense top ten.")
        results.append({**row, "hits": [by_id[chunk_id] for chunk_id in ids]})
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rankings", type=Path, required=True)
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--hybrid-results", type=Path, help="Saved BM25 + dense top ten from bm25_offline.")
    parser.add_argument("--dense-rerank-baseline", type=Path, help="Saved dense reranker run for the hybrid comparison.")
    args = parser.parse_args()
    if (args.hybrid_results is None) != (args.dense_rerank_baseline is None):
        parser.error("Supply both --hybrid-results and --dense-rerank-baseline for a hybrid comparison.")

    source = args.rankings.read_bytes()
    questions = QUESTIONS_PATH.read_bytes()
    cases = natural_cases(long_data.load_suite()["cases"], json.loads(questions))
    dense = json.loads(source)["natural"]
    for case, row in zip(cases, dense, strict=True):
        if ((row["case_id"], row["question"], row["project_id"]) !=
                (case["question_id"], case["question"], case["project_id"])
                or len(row["hits"]) < CANDIDATES
                or any(hit["project_id"] != case["project_id"] for hit in row["hits"][:CANDIDATES])
                or len({hit["chunk_id"] for hit in row["hits"][:CANDIDATES]}) != CANDIDATES):
            raise ValueError("Saved dense candidates do not match the natural case and its project.")
    input_sha256, questions_sha256 = sha256(source).hexdigest(), sha256(questions).hexdigest()
    candidates_by_case = dense
    baseline = dense
    baseline_name = "dense_top_5"
    provenance = {}
    if args.hybrid_results is not None:
        hybrid_raw = args.hybrid_results.read_bytes()
        reference_raw = args.dense_rerank_baseline.read_bytes()
        hybrid, reference = json.loads(hybrid_raw), json.loads(reference_raw)
        if any(data["rankings_sha256"] != input_sha256 or data["questions_sha256"] != questions_sha256
               for data in (hybrid, reference)):
            raise ValueError("Hybrid and dense reranker results must match the saved baseline and questions.")
        expected = (MODEL_SHA256, TOKENIZER_SHA256, CANDIDATES, OUTPUT_K, MAX_LENGTH)
        if (hybrid["top_k"] != CANDIDATES or
                tuple(reference[key] for key in ("model_sha256", "tokenizer_sha256", "candidate_k", "output_k",
                                                 "max_pair_tokens")) != expected):
            raise ValueError("The comparison requires the same MiniLM model, tokenizer and cutoffs.")
        candidates_by_case = saved_order(dense, hybrid["cases"], "hybrid")
        baseline = saved_order(dense, reference["cases"], "scored_candidates")
        baseline_name = "dense_reranked_top_5"
        provenance = {"hybrid_results_sha256": sha256(hybrid_raw).hexdigest(),
                      "dense_rerank_baseline_sha256": sha256(reference_raw).hexdigest()}
    baseline_grade = grade(cases, [{**row, "hits": row["hits"][:OUTPUT_K]} for row in baseline])

    tokenizer_path = args.model_dir / "tokenizer.json"
    started = perf_counter_ns()
    ranker = MiniLMRanker(args.model_dir)
    model_load_ms = (perf_counter_ns() - started) / 1_000_000
    # Warm the session once, then time one batch of ten pairs per measured case.
    first = candidates_by_case[0]
    ranker.rank(first["question"], [hit["text"] for hit in first["hits"][:CANDIDATES]])

    reranked, details = [], []
    for row, dense_row in zip(candidates_by_case, dense, strict=True):
        dense_rank = {hit["chunk_id"]: index for index, hit in enumerate(dense_row["hits"], start=1)}
        candidates = row["hits"][:CANDIDATES]
        started = perf_counter_ns()
        order, scores, truncated = ranker.rank(row["question"], [hit["text"] for hit in candidates])
        hits = [candidates[index] for index in order[:OUTPUT_K]]
        elapsed_ms = (perf_counter_ns() - started) / 1_000_000
        reranked.append({**row, "hits": hits})
        details.append({"case_id": row["case_id"], "question": row["question"],
                        "rerank_ms": elapsed_ms, "truncated_pairs": truncated,
                        "scored_candidates": [{"candidate_rank": index + 1,
                                               "dense_rank": dense_rank[candidates[index]["chunk_id"]],
                                               "score": scores[index],
                                               "doc_id": candidates[index]["doc_id"],
                                               "chunk_id": candidates[index]["chunk_id"]} for index in order]})

    reranked_grade = grade(cases, reranked)
    rescued, lost = [], []
    baseline_spans = "dense_reranked_spans" if provenance else "dense_spans"
    for detail, before, after in zip(details, baseline_grade["cases"], reranked_grade["cases"], strict=True):
        detail[baseline_spans] = before["spans"]
        detail["reranked_spans"] = after["spans"]
        before_full = all(span["first_covered_at"] is not None for span in before["spans"])
        after_full = all(span["first_covered_at"] is not None for span in after["spans"])
        if after_full and not before_full:
            rescued.append(detail["case_id"])
        if before_full and not after_full:
            lost.append(detail["case_id"])

    timings = sorted(row["rerank_ms"] for row in details)
    summary = {"cases": len(cases), "required_spans": baseline_grade["total_spans"],
               baseline_name: baseline_grade["at_5"], "reranked_top_5": reranked_grade["at_5"],
               "rescued": rescued, "lost": lost,
               "timing_ms": {"model_load": model_load_ms, "total_rerank": sum(timings),
                             "p50": median(timings), "p95": timings[ceil(0.95 * len(timings)) - 1]},
               "truncated_pairs": sum(row["truncated_pairs"] for row in details)}
    result = {"model": MODEL, "model_sha256": MODEL_SHA256,
              "tokenizer_sha256": sha256(tokenizer_path.read_bytes()).hexdigest(),
              "rankings_sha256": input_sha256, "questions_sha256": questions_sha256,
              "candidate_source": "hybrid" if provenance else "dense", **provenance,
              "candidate_k": CANDIDATES, "output_k": OUTPUT_K, "max_pair_tokens": MAX_LENGTH,
              "onnxruntime": version("onnxruntime"), "tokenizers": version("tokenizers"), "numpy": version("numpy"),
              "device": "CPU", "processor": platform.processor(), "intra_op_threads": CPU_THREADS,
              "summary": summary, "cases": details}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
