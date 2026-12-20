"""Score the kit's document retrieval gold against the indexed Week 6 corpus."""

import argparse
import json
import time
from datetime import UTC, datetime

import psycopg
from openai import OpenAIError

from ..auth import DEMO_USERS, authorize
from ..db import connect
from ..documents.search import search
from ..provider import Provider
from ..reporting.models import SNAPSHOT_DATE
from ..settings import ROOT, settings

GOLD = ROOT.parent / "data/evaluation/retrieval_gold.json"


def evaluate_case(cfg, case):
    project = case["project_id"]
    actor = next(user for user, membership in DEMO_USERS.items() if membership == (project, "pm"))
    start = time.monotonic()
    provider = Provider(cfg, start + 100)
    with connect(cfg) as db:
        authorize(db, actor, project)
    hits = search(cfg, actor, project, SNAPSHOT_DATE, case["question"], provider)
    relevant = set(case["relevant_doc_ids"])
    found = [hit["doc_id"] for hit in hits.values()]
    return {
        "id": case["query_id"],
        "expected": sorted(relevant),
        "retrieved": found,
        "recall_at_5": len(relevant.intersection(found)) / len(relevant),
        "usage": provider.usage,
        "duration_ms": round((time.monotonic() - start) * 1000),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", help="Run one kit query, such as RET-01")
    args = parser.parse_args()
    cases = json.loads(GOLD.read_text(encoding="utf8"))
    cases = [case for case in cases if not args.case or case["query_id"] == args.case]
    if not cases:
        parser.error("Unknown retrieval query")
    cfg = settings()
    try:
        Provider(cfg, time.monotonic() + 1)
        with connect(cfg) as db:
            if (
                db.execute(
                    "SELECT count(*) AS n FROM chunks WHERE embedding IS NOT NULL"
                ).fetchone()["n"]
                == 0
            ):
                parser.error("No document embeddings in the Week 6 database")
    except (ValueError, psycopg.Error) as exc:
        parser.error(f"Week 6 provider or database is unavailable ({type(exc).__name__})")
    results = []
    for case in cases:
        try:
            result = evaluate_case(cfg, case)
        except (OpenAIError, psycopg.Error, ConnectionError, ValueError) as exc:
            result = {"id": case["query_id"], "error": type(exc).__name__, "recall_at_5": 0}
        results.append(result)
        print(result["id"], result.get("error", result["recall_at_5"]))
    summary = {
        "suite": GOLD.name,
        "mode": "live",
        "total": len(results),
        "failed": sum("error" in result for result in results),
        "mean_recall_at_5": sum(result["recall_at_5"] for result in results) / len(results),
        "cases": results,
    }
    out = ROOT / "reports" / f"retrieval-{datetime.now(UTC):%Y%m%dT%H%M%SZ}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf8")
    print(f"Mean Recall@5 {summary['mean_recall_at_5']:.1%} · {out.name}")
    if summary["failed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
