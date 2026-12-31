"""Run the 40 natural questions through /ask with live rewrite, dense search and reranking."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from contextvars import ContextVar
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from week4 import accounts, api, auth
from week4.benchmark import percentiles_ms
from week4.evaluation import evaluate, long_data
from week4.evaluation.dense_baseline import QUESTIONS_PATH, natural_cases
from week4.evaluation.run import preflight
from week4.infra import costs, database, provider
from week4.infra.timing import capture, measure
from week4.rag import prompt, rerank, rewrite, search

WORKERS = 3


def record_cases(cases: list[dict], tokens: dict[str, str], output: Path) -> list[dict]:
    trace = ContextVar("rewrite_online_evidence")
    runtime_logs = evaluate.RUNS_ROOT / f"rewrite-online-{uuid4().hex[:12]}"
    rewrite_question, search_project, build_prompt = rewrite.rewrite_question, search.search_project, prompt.build_prompt

    def observe_rewrite(*args, **kwargs):
        trace.get()["cost_directory"] = kwargs["cost_log"].directory.name
        query = rewrite_question(*args, **kwargs)
        trace.get()["search_query"] = query
        return query

    def observe_search(*args, **kwargs):
        if kwargs["top_k"] != rerank.CANDIDATES or kwargs["project_id"] != trace.get()["project_id"]:
            raise ValueError("Online run must use authorized dense top ten.")
        hits = search_project(*args, **kwargs)
        trace.get()["candidates"] = [asdict(hit) for hit in hits]
        return hits

    def observe_prompt(retrieved):
        trace.get()["selected"] = [asdict(hit) for hit in retrieved.hits]
        prepared = build_prompt(retrieved)
        trace.get()["prompt_tokens"] = prepared.content_tokens
        return prepared

    def run(case):
        row = {"case_id": case["question_id"], "project_id": case["project_id"], "question": case["question"]}
        context = trace.set(row)
        try:
            with TestClient(api.app, raise_server_exceptions=False) as http, capture() as timings:
                with measure("end_to_end"):
                    response = http.post("/ask", json={"project_id": case["project_id"], "question": case["question"]},
                                         headers={"Authorization": f"Bearer {tokens[case['actor_user_id']]}"})
            row.update(http_status=response.status_code, timing_ns=timings,
                       response=response.json() if response.status_code == 200 else None)
            name = row.pop("cost_directory", None)
            if name:
                receipts = runtime_logs / name / "requests.jsonl"
                row["requests"] = [json.loads(line) for line in receipts.read_text().splitlines()]
            evaluate._write_json(output / "cases" / f"{case['question_id']}.json", row)
            print(f"{case['question_id']} HTTP {response.status_code}", flush=True)
            return row
        finally:
            trace.reset(context)

    with (patch.object(api, "COST_RUNS_ROOT", runtime_logs),
          patch.object(rewrite, "rewrite_question", observe_rewrite),
          patch.object(search, "search_project", observe_search),
          patch.object(prompt, "build_prompt", observe_prompt)):
        first = run(cases[0])
        # Confirm the real stack works before releasing the remaining paid requests.
        if first["http_status"] != 200:
            return [first]
        with ThreadPoolExecutor(max_workers=WORKERS) as executor:
            return [first, *executor.map(run, cases[1:])]


def compare(cases: list[dict], rows: list[dict], baseline: dict) -> dict:
    results, rescued, lost = [], [], []
    covered = {"dense_selected": 0, "rewrite_candidates": 0, "rewrite_selected": 0}
    complete = dict.fromkeys(covered, 0)
    historical = {row["case_id"]: row for row in baseline["cases"]}
    for case, row in zip(cases, rows):
        prior = historical[case["question_id"]]
        spans = []
        for span, saved in zip(case["required_evidence_spans"], prior["reranked_spans"], strict=True):
            if any(saved[key] != value for key, value in span.items()):
                raise ValueError("The recorded dense baseline uses different span labels.")
            spans.append({**span, "dense_selected": saved["first_covered_at"] is not None,
                          "rewrite_candidates": evaluate.span_covered(span, row.get("candidates", []), case["project_id"]),
                          "rewrite_selected": evaluate.span_covered(span, row.get("selected", []), case["project_id"])})
        for key in ("dense_selected", "rewrite_candidates", "rewrite_selected"):
            covered[key] += sum(span[key] for span in spans)
            complete[key] += all(span[key] for span in spans)
        dense_complete = all(span["dense_selected"] for span in spans)
        rewrite_complete = all(span["rewrite_selected"] for span in spans)
        if rewrite_complete and not dense_complete:
            rescued.append(row["case_id"])
        if dense_complete and not rewrite_complete:
            lost.append(row["case_id"])
        results.append({"case_id": row["case_id"], "spans": spans})
    timing = {}
    for stage in ("rewrite", "embed", "search_sql", "rerank", "answer", "end_to_end"):
        values = [row["timing_ns"][stage] for row in rows if stage in row["timing_ns"] and row["http_status"] == 200]
        if values:
            timing[stage] = dict(zip(("p50_ms", "p95_ms"), percentiles_ms(values), strict=True))
    return {"expected_cases": len(cases), "attempted_cases": len(rows),
            "http_statuses": dict(Counter(row["http_status"] for row in rows)),
            "answer_statuses": dict(Counter(row["response"]["status"] for row in rows if row["response"])),
            "complete_cases": complete, "covered_spans": covered, "rescued": rescued, "lost": lost,
            "timing": timing, "cases": results}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True, help="Saved dense top 10 → rerank top 5 results.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--execute", action="store_true", help="Issue temporary test tokens and run up to 120 paid calls.")
    args = parser.parse_args()
    questions = QUESTIONS_PATH.read_bytes()
    suite = long_data.load_suite()
    cases = natural_cases(suite["cases"], json.loads(questions))
    baseline_raw = args.baseline.read_bytes()
    baseline = json.loads(baseline_raw)
    if (baseline["questions_sha256"], baseline["model_sha256"], baseline["candidate_k"], baseline["output_k"]) != (
            sha256(questions).hexdigest(), rerank.MODEL_SHA256, rerank.CANDIDATES, search.DEFAULT_TOP_K):
        raise ValueError("The dense baseline uses different questions, reranker or cutoffs.")
    if any(c["question_id"] != r["case_id"] or c["question"] != r["question"]
           for c, r in zip(cases, baseline["cases"], strict=True)):
        raise ValueError("Dense baseline cases do not match.")
    if not args.execute:
        print(f"Plan: {len(cases)} /ask requests, up to {3 * len(cases)} provider calls; zero calls without --execute.")
        return 0
    settings = provider.load_settings()
    flags = ("WEEK4_ENABLE_MODEL_CALLS", "WEEK4_ENABLE_RERANKER", "WEEK4_ENABLE_QUERY_REWRITE")
    if any(settings.get(flag) != "1" for flag in flags):
        parser.error(f"Set all three server flags to 1: {', '.join(flags)}.")
    preflight(cases, suite="long")
    rerank.load_reranker(settings.get("WEEK4_RERANKER_MODEL_DIR"))
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "cases").mkdir()
    config = {"questions_sha256": sha256(questions).hexdigest(), "baseline_sha256": sha256(baseline_raw).hexdigest(),
              "rewrite_prompt_sha256": sha256(rewrite.SYSTEM_PROMPT.encode()).hexdigest(),
              "rewrite_model": settings["WEEK4_ANSWER_MODEL"], "workers": WORKERS,
              "candidate_k": rerank.CANDIDATES, "selected_k": search.DEFAULT_TOP_K,
              "actor_projects": suite["memberships"]}
    evaluate._write_json(args.output / "run.json", config)

    with ExitStack() as revoke:
        with database.connect_database() as connection, connection.cursor() as cursor:
            sessions = [accounts._issue_session(cursor, entry["user_id"], (entry["project_id"],))
                        for entry in suite["memberships"]]
        for session in sessions:
            revoke.callback(accounts.logout, session.user_id, session.access_token)
        rows = record_cases(cases, {session.user_id: session.access_token for session in sessions}, args.output)
    with database.connect_database() as connection:
        connection.read_only = True
        records = [auth.find_token_record(connection, auth.hash_token(session.access_token)) for session in sessions]
    if any(record is None or record.revoked_at is None for record in records):
        raise ValueError("Temporary token revocation could not be verified.")

    with (args.output / "requests.jsonl").open("x", encoding="utf-8") as stream:
        for row in rows:
            for request in row.get("requests", []):
                stream.write(json.dumps({"case_id": row["case_id"], **request}) + "\n")
    summary = compare(cases, rows, baseline)
    summary.update(costs=costs.summarize(args.output), temporary_tokens_revoked=len(sessions))
    evaluate._write_json(args.output / "summary.json", summary)
    print(json.dumps({key: value for key, value in summary.items() if key != "cases"}, indent=2))
    return int(len(rows) != len(cases) or any(row["http_status"] != 200 for row in rows))


if __name__ == "__main__":
    raise SystemExit(main())
