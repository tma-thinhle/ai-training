"""Plan canonical/supplemental evaluation offline; require bounded execution opt-in."""

import argparse
from dataclasses import asdict, dataclass
import json
from pathlib import Path

from psycopg.rows import dict_row

from week4.rag import answer, prompt, search
from week4 import auth
from week4.infra import costs, database, embeddings, provider
from week4.evaluation import evaluate
from week4.api import MAX_ANSWER_TOKENS, MAX_QUESTION_TOKENS
from week4.ingestion.chunking import chunk_text, chunking_hash, count_tokens
from week4.ingestion.documents import hash_text, load_documents

MEMBERSHIP_SQL = """
SELECT u.user_id, u.is_active, m.project_id
FROM week4.app_users AS u
LEFT JOIN week4.project_memberships AS m ON m.user_id = u.user_id
WHERE u.user_id = ANY(%s)
ORDER BY u.user_id, m.project_id
"""
CORPUS_SQL = """
SELECT d.doc_id, d.project_id, d.title, d.source, d.body, d.content_hash, d.chunking_hash,
       d.version, (SELECT count(*) FROM week4.document_chunks AS c WHERE c.doc_id = d.doc_id) AS chunk_count
FROM week4.documents AS d WHERE d.project_id = ANY(%s)
ORDER BY d.doc_id
"""


class RunLimitError(RuntimeError):
    def __init__(self, reason: str):
        super().__init__(f"Evaluation stopped ({reason}).")
        self.reason = reason


class PreflightError(ValueError):
    def __init__(self, reason: str):
        super().__init__(f"Evaluation preflight failed ({reason}).")
        self.reason = reason


@dataclass
class RunBudget:
    max_requests: int
    max_input_tokens: int
    max_output_tokens: int
    requests: int = 0
    charged_input_tokens: int = 0
    charged_output_tokens: int = 0
    known_input_tokens: int = 0
    known_output_tokens: int = 0
    usage_unknown: bool = False

    def reserve(self, input_estimate: int, output_allowance: int = 0) -> None:
        if self.usage_unknown:
            raise RunLimitError("usage_unknown")
        if self.requests >= self.max_requests:
            raise RunLimitError("request_limit")
        if self.charged_input_tokens + input_estimate > self.max_input_tokens:
            raise RunLimitError("input_token_limit")
        if self.charged_output_tokens + output_allowance > self.max_output_tokens:
            raise RunLimitError("output_token_limit")
        self.requests += 1

    def settle(self, input_estimate: int, output_allowance: int,
               input_tokens: int | None, output_tokens: int | None) -> None:
        self.charged_input_tokens += max(input_estimate, input_tokens or 0)
        self.charged_output_tokens += output_allowance if output_tokens is None else output_tokens
        self.known_input_tokens += input_tokens or 0
        self.known_output_tokens += output_tokens or 0
        self.usage_unknown |= input_tokens is None or output_tokens is None

    def stop_reason(self) -> str | None:
        if self.usage_unknown:
            return "usage_unknown"
        if self.charged_input_tokens > self.max_input_tokens or self.charged_output_tokens > self.max_output_tokens:
            return "reported_usage_exceeded_limit"
        return None


def selected_cases(case_ids: list[str] | None = None, *, suite: str = "canonical") -> list[dict]:
    cases = evaluate.suite_data(suite)["cases"]
    if case_ids is None:
        return cases
    if not case_ids or len(set(case_ids)) != len(case_ids):
        raise ValueError("Select distinct case IDs from the chosen suite.")
    if not set(case_ids) <= {case["question_id"] for case in cases}:
        raise ValueError("Unknown case ID for the chosen suite.")
    return [case for case in cases if case["question_id"] in case_ids]


def plan(case_ids: list[str] | None = None, *, suite: str = "canonical") -> dict:
    cases = selected_cases(case_ids, suite=suite)
    executable = [case for case in cases if not case.get("headers")]
    return {"mode": "offline_plan", "suite": suite, "case_ids": [case["question_id"] for case in cases],
            "case_count": len(cases), "unique_question_texts": len({case["question"] for case in cases}),
            "http_only_case_ids": [case["question_id"] for case in cases if case.get("headers")],
            "maximum_requests": len(executable) + len({case["question"] for case in executable}),
            "request_estimate_note": "Upper bound before permission, empty-context or existing-cache savings.",
            "per_answer_max_output_tokens": MAX_ANSWER_TOKENS,
            "database_calls": 0, "model_calls": 0,
            "scope": "Internal RAG helpers. HTTP header cases are skipped; bearer security needs separate HTTP evidence."}


def preflight(cases: list[dict], *, suite: str = "canonical") -> dict:
    """Verify fixture identity/corpus state using two read-only queries, with no writes."""
    source = evaluate.suite_data(suite)
    actors = {evaluate.case_actor(case) for case in cases}
    expected_users = {}
    for member in source["memberships"]:
        if suite in ("negative", "long") or member["user_id"] in actors:
            expected_users.setdefault(member["user_id"], set()).add(member["project_id"])
    projects = sorted({project for grants in expected_users.values() for project in grants})
    expected_docs = {doc.doc_id: doc for doc in load_documents(source["document_path"])
                     if doc.project_id in projects}
    with database.connect_database() as connection:
        connection.read_only = True
        with connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(MEMBERSHIP_SQL, (list(expected_users),))
            members = cursor.fetchall()
            cursor.execute(CORPUS_SQL, (projects,))
            documents = cursor.fetchall()
    actual = {user: set() for user in expected_users}
    for row in members:
        if row["user_id"] not in actual or row["is_active"] is not True:
            raise PreflightError("inactive_or_unexpected_actor")
        if row["project_id"] is not None:
            actual[row["user_id"]].add(row["project_id"])
    if actual != expected_users:
        raise PreflightError("membership_mismatch")
    if len(documents) != len(expected_docs) or {row["doc_id"] for row in documents} != set(expected_docs):
        raise PreflightError("document_set_mismatch")
    for row in documents:
        doc = expected_docs[row["doc_id"]]
        if (any(row[name] != getattr(doc, name) for name in ("project_id", "title", "source", "body", "content_hash"))
                or row["chunking_hash"] != chunking_hash() or type(row["version"]) is not int or row["version"] < 1
                or row["chunk_count"] != len(chunk_text(doc.body))):
            raise PreflightError("document_content_or_settings_mismatch")
    return {"memberships": members, "documents": documents}


def load_query_cache(path: Path | None) -> dict[str, dict]:
    if path is None:
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("model") != embeddings.EMBEDDING_MODEL or payload.get("dimensions") != embeddings.EMBEDDING_DIMENSIONS:
        raise ValueError("Question cache uses an incompatible model/dimension configuration.")
    cache = {}
    for entry in payload["entries"]:
        question, key = entry["question"], entry["text_hash"]
        if not isinstance(question, str) or not question.strip() or key != hash_text(question) or key in cache:
            raise ValueError("Question cache text/hash identity is invalid.")
        cache[key] = {"question": question, "text_hash": key,
                      "vector": embeddings.validate_vector(entry["vector"])}
    return cache


def _save_cache(directory: Path, cache: dict[str, dict]) -> None:
    evaluate._write_json(directory / "query_embeddings.json", {
        "model": embeddings.EMBEDDING_MODEL, "dimensions": embeddings.EMBEDDING_DIMENSIONS,
        "entries": list(cache.values())})


def _check_access(user_id: str, project_id: str) -> None:
    with database.connect_database() as connection:
        connection.read_only = True
        auth.require_project_access(connection, user_id, project_id)


def run_evaluation(*, case_ids: list[str] | None = None, allow_provider: bool = False,
                   max_requests: int = 0, max_input_tokens: int = 0, max_output_tokens: int = 0,
                   query_cache: Path | None = None, client=None, model: str | None = None,
                   evidence_kind: str = "real_provider", suite: str = "canonical") -> dict:
    """Run trusted actor identities through the same RAG helpers used by /ask.

    Gold expected facts/source IDs never enter retrieval or model input. This does
    not test bearer-token HTTP authentication. Limits are conservative estimates,
    not a dollar cap; actual reported usage can exceed an estimate, then work stops.
    """
    if not allow_provider:
        raise PermissionError("Execution requires explicit provider opt-in and scope.")
    if any(type(value) is not int or value <= 0 for value in (max_requests, max_input_tokens, max_output_tokens)):
        raise ValueError("Execution requires positive run-wide request/input/output limits.")
    cases = selected_cases(case_ids, suite=suite)
    cache = load_query_cache(query_cache)
    directory = evaluate.prepare_review(evidence_kind=evidence_kind, suite=suite)
    cost_log = costs.CostLog(directory, evidence_kind=evidence_kind)
    budget = RunBudget(max_requests, max_input_tokens, max_output_tokens)
    metadata = {"suite": suite, "case_ids": [case["question_id"] for case in cases], "scope": plan(case_ids, suite=suite)["scope"],
                "status": "running", "stage": "preflight", "answer_model": model, "budget": asdict(budget),
                "embedding_model": embeddings.EMBEDDING_MODEL, "stopped": None}
    evaluate._write_json(directory / "run.json", metadata)
    owned_client = client is None
    stopped = None
    try:
        evaluate._write_json(directory / "preflight.json", preflight(cases, suite=suite))
        metadata["stage"] = "provider_setup"
        if client is None or model is None:
            settings = provider.load_settings()
            model = model or settings.get("WEEK4_ANSWER_MODEL")
            if not isinstance(model, str) or not model.strip():
                raise ValueError("Configure the retained structured-output answer model.")
            if client is None:
                client = provider.create_client(settings)
        if not isinstance(model, str) or not model.strip():
            raise ValueError("Answer model must contain text.")
        metadata["answer_model"] = model
        _save_cache(directory, cache)
        for case in cases:
            if case.get("headers"):
                evaluate.record_skip(directory, case["question_id"], "Requires an HTTP header test; helper execution cannot exercise headers.")
                continue
            retrieved = prepared = generated = failure = None
            details = evaluate.ExecutionDetails()
            requested = case.get("requested_project", case["project_id"])
            user_id = evaluate.case_actor(case)
            denied = False
            try:
                _check_access(user_id, requested)
                details.stage = "question_embedding"
                question, key = case["question"], hash_text(case["question"])
                tokens = count_tokens(question)
                if tokens > MAX_QUESTION_TOKENS:
                    raise ValueError("Question exceeds the production question limit.")
                if key in cache:
                    if cache[key]["question"] != question:
                        raise ValueError("Question cache hash/text mismatch.")
                    details.query_embedding_reused = True
                else:
                    budget.reserve(tokens)
                    details.embedding_requests = 1
                    try:
                        batch = embeddings.create_missing_embeddings(client, {key: question},
                            max_texts=1, max_input_tokens=tokens, cost_log=cost_log,
                            reference_id=case["question_id"], project_id=requested)
                    except embeddings.EmbeddingRequestError as error:
                        details.embedding_input_tokens = error.input_tokens
                        budget.settle(tokens, 0, error.input_tokens, 0)
                        raise
                    except Exception:
                        details.embedding_input_tokens = None
                        budget.settle(tokens, 0, None, 0)
                        raise
                    details.embedding_input_tokens = batch.input_tokens
                    budget.settle(tokens, 0, batch.input_tokens, 0)
                    cache[key] = {"question": question, "text_hash": key, "vector": batch.vectors[key]}
                    _save_cache(directory, cache)
                details.stage = "retrieval"
                with database.connect_database() as connection:
                    connection.read_only = True
                    hits = search.search_project(connection, user_id=user_id, project_id=requested,
                                                  query_vector=cache[key]["vector"])
                retrieved = search.RetrievalResult(question, requested, hits, details.embedding_input_tokens)
                details.stage = "prompt"
                prepared = prompt.build_prompt(retrieved)
                details.stage = "answer_generation"
                if prepared.sources:
                    # Includes serialized schema plus an explicit framing allowance.
                    # This local cl100k_base estimate is not exact model tokenization.
                    estimate = prepared.content_tokens + count_tokens(json.dumps(answer.AnswerPayload.model_json_schema())) + 64
                    budget.reserve(estimate, MAX_ANSWER_TOKENS)
                    details.answer_requests = 1
                    try:
                        generated = answer.generate_answer(prepared, client=client, model=model,
                            max_output_tokens=MAX_ANSWER_TOKENS, cost_log=cost_log,
                            reference_id=case["question_id"], project_id=requested)
                    except answer.GenerationFailure as error:
                        budget.settle(estimate, MAX_ANSWER_TOKENS, error.usage.input_tokens, error.usage.output_tokens)
                        raise
                    except Exception:
                        budget.settle(estimate, MAX_ANSWER_TOKENS, None, None)
                        raise
                    budget.settle(estimate, MAX_ANSWER_TOKENS, generated.usage.input_tokens, generated.usage.output_tokens)
                else:
                    generated = answer.generate_answer(prepared)
                details.stage = "return_access"
                _check_access(user_id, requested)
                details.stage = "done"
            except RunLimitError as error:
                failure, stopped, details.stop_reason = error, error.reason, error.reason
            except PermissionError as error:
                failure = error
                denied = details.stage in {"authorization", "retrieval", "return_access"}
                if not denied:
                    stopped = "backend_or_preparation_failure"
            except (embeddings.EmbeddingRequestError, answer.GenerationFailure) as error:
                failure = error
            except Exception as error:
                failure, stopped = error, "backend_or_preparation_failure"
            evaluate.record_case(directory, case["question_id"], retrieved=retrieved, prepared=prepared,
                                 generated=generated, failure=failure, denied=denied, execution_details=details)
            stopped = stopped or budget.stop_reason()
            metadata.update(stopped=stopped, stage=details.stage, last_case_id=case["question_id"], budget=asdict(budget))
            evaluate._write_json(directory / "run.json", metadata)
            if stopped:
                break
    except Exception as error:
        stopped = "setup_or_evidence_failure"
        metadata["error_type"] = type(error).__name__
        if isinstance(error, PreflightError):
            metadata["error_reason"] = error.reason
    finally:
        if owned_client and client is not None:
            try:
                client.close()
            except Exception as error:
                metadata["cleanup_error_type"] = type(error).__name__
    metadata.update(status="stopped" if stopped else "finished", stopped=stopped,
                    budget=asdict(budget), costs=costs.summarize(directory))
    evaluate._write_json(directory / "run.json", metadata)
    summary = evaluate.write_report(directory)
    return {"directory": str(directory), "execution": metadata, "review_summary": summary}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", choices=("canonical", "negative", "long"), default="canonical")
    parser.add_argument("--case", action="append", dest="case_ids")
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--allow-provider", action="store_true")
    parser.add_argument("--max-requests", type=int, default=0)
    parser.add_argument("--max-input-tokens", type=int, default=0)
    parser.add_argument("--max-output-tokens", type=int, default=0)
    parser.add_argument("--query-cache", type=Path)
    args = parser.parse_args(argv)
    try:
        result = (run_evaluation(case_ids=args.case_ids, allow_provider=args.allow_provider,
            max_requests=args.max_requests, max_input_tokens=args.max_input_tokens,
            max_output_tokens=args.max_output_tokens, query_cache=args.query_cache, suite=args.suite)
            if args.execute else plan(args.case_ids, suite=args.suite))
    except (OSError, ValueError, PermissionError, KeyError, TypeError) as error:
        print(json.dumps({"status": "failed", "error_type": type(error).__name__}))
        return 1
    print(json.dumps(result, indent=2))
    return int(args.execute and result["execution"]["status"] != "finished")


if __name__ == "__main__":
    raise SystemExit(main())
