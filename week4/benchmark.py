"""Measure the real /ask route in process, including configured DB and model calls."""

import argparse
from math import ceil
import os

from fastapi.testclient import TestClient

from week4.api import app
from week4.evaluation.evaluate import suite_data
from week4.infra.timing import capture, measure

STAGES = ("end_to_end", "access", "retrieve", "rewrite", "embed", "search_sql", "rerank", "db_connect", "prompt", "answer")


def sample_ask(client: TestClient, body: dict[str, str], token: str) -> tuple[int, dict[str, int]]:
    with capture() as sample:
        with measure("end_to_end"):
            response = client.post("/ask", json=body, headers={"Authorization": f"Bearer {token}"})
    return response.status_code, sample


def percentiles_ms(values_ns: list[int]) -> tuple[float, float]:
    """Nearest rank: the value at ceil(p * n) in ascending order."""
    sorted_ns = sorted(values_ns)
    count = len(sorted_ns)
    return (sorted_ns[ceil(0.50 * count) - 1] / 1_000_000,
            sorted_ns[ceil(0.95 * count) - 1] / 1_000_000)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", default="RAG-01", help="Canonical case to repeat (default: RAG-01).")
    parser.add_argument("--samples", type=int, default=5, help="Sequential /ask requests (default: 5).")
    parser.add_argument("--execute", action="store_true", help="Send requests; the configured provider may bill them.")
    args = parser.parse_args(argv)
    if args.samples < 1:
        parser.error("--samples must be positive.")
    case = next((case for case in suite_data()["cases"] if case["question_id"] == args.case), None)
    if case is None or case["type"] == "unauthorized":
        parser.error("--case must name an answerable or unanswerable canonical case.")

    print(f"{args.case} / {case['project_id']}: {args.samples} sequential in-process /ask requests")
    if not args.execute:
        print(f"Plan only. With --execute: at most {2 * args.samples} provider calls, plus {args.samples} "
              "if query rewriting is enabled. Configure the usual /ask settings.")
        return 0
    token = os.environ.get("WEEK4_BEARER_TOKEN", "").strip()
    if not token:
        parser.error("Set WEEK4_BEARER_TOKEN in the process environment before using --execute.")

    body = {"project_id": case["project_id"], "question": case["question"]}
    samples = []
    failed_status = None
    with TestClient(app, raise_server_exceptions=False) as client:
        for _ in range(args.samples):
            status, sample = sample_ask(client, body, token)
            if status != 200:
                failed_status = status
                break
            samples.append(sample)

    print(f"Completed HTTP 200 samples: {len(samples)}/{args.samples}")
    if samples:
        print(f"{'Stage':<14} {'n':>5} {'p50 (ms)':>12} {'p95 (ms)':>12}")
        for stage in STAGES:
            values = [sample[stage] for sample in samples if stage in sample]
            if values:
                p50, p95 = percentiles_ms(values)
                print(f"{stage:<14} {len(values):5d} {p50:12.2f} {p95:12.2f}")
    if failed_status is not None:
        print(f"Stopped on HTTP {failed_status}; its timing is excluded from percentiles.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
