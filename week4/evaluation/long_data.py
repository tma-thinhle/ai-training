"""Prepare isolated long-document fixtures and reuse saved query vectors offline."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from uuid import uuid4

from week4.infra.embeddings import EMBEDDING_DIMENSIONS, EMBEDDING_MODEL, validate_vector
from week4.ingestion.documents import PROJECT_ROOT, hash_text
from week4.ingestion.saved_embeddings import saved_fingerprint

OUTPUT_ROOT = PROJECT_ROOT / "data/week4/long"
SOURCE_MANIFEST = PROJECT_ROOT / "data/long-documents/manifest.json"
SOURCE_QUESTIONS = PROJECT_ROOT / "data/evaluation/long_challenge.json"
PROJECT_MAP = {name: "W4-LONG-" + name for name in ("ALPHA", "BETA", "GAMMA")}
ACTORS = {name: "w4-long-" + name.lower() for name in PROJECT_MAP}


def source_projection() -> tuple[list[dict], dict]:
    """Change only storage scope/actor metadata; preserve source text and gold."""
    manifest = json.loads(SOURCE_MANIFEST.read_text(encoding="utf-8"))
    raw = SOURCE_QUESTIONS.read_bytes()
    fixture = json.loads(raw)
    if len(manifest) != 10 or len(fixture["cases"]) != 40:
        raise ValueError("Review a changed long-document fixture before preparing it.")
    documents, originals = [], {}
    for row in manifest:
        path = (PROJECT_ROOT / row["path"]).resolve()
        if not path.is_relative_to(PROJECT_ROOT):
            raise ValueError("Source path must remain inside the repository.")
        body = path.read_text(encoding="utf-8")
        if hash_text(body) != row["text_sha256"]:
            raise ValueError("Long document source hash changed.")
        originals[row["doc_id"]] = {**row, "body": body}
        documents.append({"doc_id": row["doc_id"], "project_id": PROJECT_MAP[row["project_id"]],
                          "title": row["title"], "body": body})
    if fixture["source_sha256"] != {row["doc_id"]: row["text_sha256"] for row in manifest}:
        raise ValueError("Long-question source snapshot is stale.")
    if len({case["query_id"] for case in fixture["cases"]}) != 40:
        raise ValueError("Long question IDs must be unique.")
    cases = []
    for case in fixture["cases"]:
        if not case["question"].strip() or not case["expected_answer"].strip() or not case["evidence"]:
            raise ValueError("Long cases need a question, reference answer and evidence.")
        for span in case["evidence"]:
            source = originals[span["doc_id"]]
            if source["project_id"] != case["project_id"] or source["body"].count(span["quote"]) != 1:
                raise ValueError("Long evidence must identify one exact same-project source span.")
        cases.append({**case, "project_id": PROJECT_MAP[case["project_id"]],
                      "actor_user_id": ACTORS[case["project_id"]]})
    payload = {"source_fixture": "data/evaluation/long_challenge.json",
               "source_fixture_sha256": sha256(raw).hexdigest(),
               "source_document_sha256": fixture["source_sha256"], "project_mapping": PROJECT_MAP,
               "memberships": [{"user_id": ACTORS[name], "project_id": project}
                               for name, project in PROJECT_MAP.items()], "cases": cases}
    return documents, payload


def prepare() -> None:
    documents, payload = source_projection()
    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    for name, data in (("documents.json", documents), ("cases.json", payload)):
        (OUTPUT_ROOT / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load_suite() -> dict:
    """Reject altered derived labels or source text, including before the first run."""
    documents, expected = source_projection()
    raw = (OUTPUT_ROOT / "cases.json").read_bytes()
    payload = json.loads(raw)
    if payload != expected or json.loads((OUTPUT_ROOT / "documents.json").read_text(encoding="utf-8")) != documents:
        raise ValueError("Derived long fixtures differ from the original source projection.")
    bodies = {doc["doc_id"]: doc["body"] for doc in documents}
    cases = []
    for case in payload["cases"]:
        spans = []
        for span in case["evidence"]:
            start = bodies[span["doc_id"]].index(span["quote"])
            spans.append({"doc_id": span["doc_id"], "start_char": start,
                          "end_char": start + len(span["quote"])})
        cases.append({**case, "question_id": case["query_id"], "type": "answerable",
                      "expected_fact": case["expected_answer"], "expected_source": case["primary_doc_id"],
                      "required_evidence_spans": spans})
    return {"raw": raw, "cases": cases, "memberships": payload["memberships"],
            "document_path": OUTPUT_ROOT / "documents.json",
            "fixture_limits": "Supplemental 40 answerable cases, including 10 cross-document cases. "
                              "No abstention or security coverage. Required-span coverage is a fixture diagnostic, "
                              "not answer correctness or semantic citation support."}


def export_query_cache(root: Path, output: Path) -> int:
    """Validate original-project cache records; question vectors need no relabeling."""
    root = root.resolve()
    if not root.is_dir():
        raise ValueError("Saved query cache directory is missing.")
    fixture = json.loads(SOURCE_QUESTIONS.read_text(encoding="utf-8"))
    entries = {}
    for case in fixture["cases"]:
        question = case["question"]
        fingerprint = saved_fingerprint(question)
        path = (root / case["project_id"] / f"{fingerprint}.json").resolve()
        if not path.is_relative_to(root):
            raise ValueError("Query cache path must stay inside its root.")
        if not path.exists():
            continue
        row = json.loads(path.read_text(encoding="utf-8"))
        if (row.get("project_id") != case["project_id"] or row.get("model") != EMBEDDING_MODEL
                or row.get("dimensions") != EMBEDDING_DIMENSIONS or row.get("fingerprint") != fingerprint):
            raise ValueError("Saved query vector metadata does not match the requested question.")
        entry = {"question": question, "text_hash": hash_text(question), "vector": validate_vector(row["embedding"])}
        if entry["text_hash"] in entries and entries[entry["text_hash"]] != entry:
            raise ValueError("Saved vectors disagree for the same question.")
        entries[entry["text_hash"]] = entry
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as stream:
        json.dump({"model": EMBEDDING_MODEL, "dimensions": EMBEDDING_DIMENSIONS,
                   "entries": list(entries.values())}, stream)
        stream.write("\n")
    return len(entries)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--saved-query-cache", type=Path)
    args = parser.parse_args()
    prepare()
    result = {"documents": 10, "cases": 40, "database_calls": 0, "model_calls": 0}
    if args.saved_query_cache is not None:
        output = PROJECT_ROOT / "week4/runs" / ("long-preparation-" + uuid4().hex[:12]) / "query_embeddings.json"
        result.update(cached_queries=export_query_cache(args.saved_query_cache, output), query_cache=str(output))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
