"""Deterministic fault injection for explicitly selected demo jobs."""

import json
import time
from types import SimpleNamespace

import httpx

from ..db import connect
from ..documents.agent import SearchBatch, Selection
from ..documents.search import BOILERPLATE, FIELDS, PASSAGES, SCOPE, passages
from .models import Narrative


class JiraDemoTransport(httpx.HTTPTransport):
    def __init__(self, scenario):
        super().__init__()
        self.scenario = scenario
        self.timed_out = False

    def handle_request(self, request):
        if "/sprints/" in request.url.path and (self.scenario == "jira-unavailable" or not self.timed_out):
            self.timed_out = True
            time.sleep(0.65)
            raise httpx.ReadTimeout("Simulated sprint read timeout", request=request)
        return super().handle_request(request)


class DemoProvider:
    def __init__(self, *, batches):
        self.batches = batches
        self.usage = {"requests": 0, "actual_input": 0, "actual_output": 0}

    def retrieval_turn(self, messages, response_format, tools):
        context = json.loads(messages[1]["content"])
        findings = sorted(context["findings"], key=lambda item: not item["blocked"])
        results = [json.loads(item["content"]) for item in messages if item["role"] == "tool"]
        if tools and len(results) < self.batches:
            finding = findings[min(len(results), len(findings) - 1)] if findings else None
            keys = [finding["issue_key"]] if finding else []
            batch = SearchBatch(queries=[{
                "issue_keys": keys,
                "query": finding["summary"][:600] if finding else "Project context",
                "doc_refs": [],
            }])
            call = SimpleNamespace(id=f"demo-search-{len(results) + 1}", function=SimpleNamespace(
                name="search_documents", arguments=batch.model_dump_json(), parsed_arguments=batch,
            ))
            return SimpleNamespace(tool_calls=[call])

        sources = []
        gaps = []
        for index, result in enumerate(results):
            for hit in result.get("results", []):
                if hit["refs"]:
                    key = next(iter(hit["issue_keys"]), None)
                    sources.append({"issue_key": key, "refs": hit["refs"]})
            if result.get("error"):
                keys = [findings[min(index, len(findings) - 1)]["issue_key"]] if findings else []
                gaps.append({"issue_keys": keys, "missing_evidence": "The follow-up document search timed out."})
        return SimpleNamespace(tool_calls=[], parsed=Selection(sources_by_issue=sources, gaps=gaps))

    def compose(self, evidence):
        return Narrative(risks=[], actions=[])


def options(scenario):
    batches = 2 if scenario == "retrieval-partial" else 1
    calls = 0

    def search_batch(cfg, actor, request, queries, provider):
        nonlocal calls
        calls += 1
        if scenario == "retrieval-partial":
            time.sleep(0.65)
            if calls == 2:
                raise TimeoutError("Simulated search batch timeout")
        scope = (actor, request.project_id, request.as_of, BOILERPLATE)
        with connect(cfg) as db:
            return [
                passages(db.execute(
                    f"""SELECT {FIELDS} {SCOPE} {PASSAGES}
                    ORDER BY (strpos(c.excerpt, %s) > 0) DESC,
                        ts_rank_cd(to_tsvector('simple', c.excerpt), plainto_tsquery('simple', %s)) DESC,
                        d.doc_id,c.position LIMIT 1""",
                    (*scope, next(iter(query.issue_keys), ""), query.query),
                ).fetchall())
                for query in queries
            ]

    workflow = {"provider_factory": lambda *_: DemoProvider(batches=batches), "search_batch": search_batch}
    if scenario in ("jira-retry", "jira-unavailable"):
        workflow["transport"] = JiraDemoTransport(scenario)
    return workflow
