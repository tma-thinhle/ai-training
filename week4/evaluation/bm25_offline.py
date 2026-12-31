"""Compare saved dense top ten with BM25 plus reciprocal rank fusion."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from math import log1p
from pathlib import Path
import re

from week4.evaluation import long_data
from week4.evaluation.dense_baseline import QUESTIONS_PATH, natural_cases
from week4.evaluation.evaluate import span_covered

TOP_K = 10
K1 = 1.2
B = 0.75
RRF_K = 60
WORD = re.compile(r"[^\W_]+(?:-[^\W_]+)*")
ARMS = ("dense", "bm25", "union", "hybrid")


class BM25:
    def __init__(self, chunks: list[dict]):
        self.chunks = sorted(chunks, key=lambda hit: (hit["doc_id"], hit["position"], hit["chunk_id"]))
        self.terms = [Counter(WORD.findall(hit["text"].casefold())) for hit in self.chunks]
        lengths = [sum(terms.values()) for terms in self.terms]
        average_length = sum(lengths) / len(lengths)
        self.length_factors = [K1 * (1 - B + B * length / average_length) for length in lengths]
        document_frequency = Counter(term for terms in self.terms for term in terms)
        self.idf = {term: log1p((len(self.chunks) - frequency + 0.5) / (frequency + 0.5))
                    for term, frequency in document_frequency.items()}

    def rank(self, question: str) -> list[tuple[str, float]]:
        terms = dict.fromkeys(WORD.findall(question.casefold()))
        scored = []
        for hit, frequencies, length_factor in zip(self.chunks, self.terms, self.length_factors, strict=True):
            score = sum(self.idf[term] * frequencies[term] * (K1 + 1) / (frequencies[term] + length_factor)
                        for term in terms if term in frequencies)
            if score > 0:
                scored.append((hit["chunk_id"], score))
        return sorted(scored, key=lambda item: -item[1])[:TOP_K]


def fuse(dense: list[dict], bm25: list[dict]) -> list[tuple[dict, float]]:
    chunks = {hit["chunk_id"]: hit for hit in dense + bm25}
    scores = Counter()
    for ranks in (dense, bm25):
        for rank, hit in enumerate(ranks, start=1):
            scores[hit["chunk_id"]] += 1 / (RRF_K + rank)
    # A tie retains the order of first appearance, starting with dense rank.
    return [(chunks[key], scores[key]) for key in sorted(chunks, key=lambda key: -scores[key])]


def benchmark(cases: list[dict], rankings: list[dict], chunk_counts: Counter) -> dict:
    indexes = {}
    results = []
    for case, row in zip(cases, rankings, strict=True):
        project = case["project_id"]
        hits = row["hits"]
        by_id = {hit["chunk_id"]: hit for hit in hits}
        if ((row["case_id"], row["question"], row["project_id"]) !=
                (case["question_id"], case["question"], project)
                or not hits or len(hits) != len(by_id) or len(hits) != chunk_counts[project]
                or any(hit["project_id"] != project for hit in hits)):
            raise ValueError("BM25 needs the complete saved chunk inventory of the authorized project.")
        if project not in indexes:
            indexes[project] = BM25(hits)
        index = indexes[project]
        if by_id.keys() != {hit["chunk_id"] for hit in index.chunks}:
            raise ValueError("The saved project chunk inventory differs between questions.")

        dense = hits[:TOP_K]
        lexical = [(by_id[chunk_id], score) for chunk_id, score in index.rank(case["question"])]
        bm25 = [hit for hit, _ in lexical]
        fused = fuse(dense, bm25)
        arms = {"dense": dense, "bm25": bm25, "union": [hit for hit, _ in fused],
                "hybrid": [hit for hit, _ in fused[:TOP_K]]}
        spans = [
            {**span, "quote": evidence["quote"],
             **{name: span_covered(span, selected, project) for name, selected in arms.items()}}
            for span, evidence in zip(case["required_evidence_spans"], case["evidence"], strict=True)
        ]
        results.append({"case_id": case["question_id"], "question": case["question"], "project_id": project,
                        "dense": [hit["chunk_id"] for hit in dense],
                        "bm25": [{"chunk_id": hit["chunk_id"], "doc_id": hit["doc_id"], "score": score}
                                 for hit, score in lexical],
                        "hybrid": [{"chunk_id": hit["chunk_id"], "doc_id": hit["doc_id"], "score": score}
                                   for hit, score in fused[:TOP_K]], "spans": spans})

    summary = {name: {"cases_with_all_spans": sum(all(span[name] for span in row["spans"]) for row in results),
                      "covered_spans": sum(span[name] for row in results for span in row["spans"])}
               for name in ARMS}
    return {"case_count": len(results), "required_spans": sum(len(row["spans"]) for row in results),
            "summary": summary, "cases": results}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rankings", type=Path, required=True, help="Saved dense rankings beside their run.json.")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    suite = long_data.load_suite()
    questions = QUESTIONS_PATH.read_bytes()
    cases = natural_cases(suite["cases"], json.loads(questions))
    rankings = args.rankings.read_bytes()
    run = json.loads(args.rankings.with_name("run.json").read_bytes())
    if (sha256(questions).hexdigest() != run["questions_sha256"] or
            sha256(suite["raw"]).hexdigest() != run["long_suite_sha256"]):
        raise ValueError("Saved dense run used a different question or corpus snapshot.")
    counts = Counter()
    for document in run["documents"]:
        counts[document["project_id"]] += document["chunk_count"]
    result = benchmark(cases, json.loads(rankings)["natural"], counts)
    result.update(rankings_sha256=sha256(rankings).hexdigest(), questions_sha256=run["questions_sha256"],
                  project_chunk_counts=dict(counts), top_k=TOP_K, k1=K1, b=B, rrf_k=RRF_K)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    print(json.dumps(result["summary"], indent=2))


if __name__ == "__main__":
    main()
