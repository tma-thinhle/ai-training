import json
from dataclasses import replace
from datetime import date
from contextlib import nullcontext
from types import SimpleNamespace

import httpx
import pytest
from openai import OpenAI
from pydantic import ValidationError

from week7.auth import DEMO_USERS
from week7.db import connect, init
from week7.documents import agent, search
from week7.documents.ingest import ingest
from week7.provider import Provider
from week7.reporting.models import Generate
from week7.settings import settings

from .support import completed_report, prepare, session


def vector(dimension):
    result = [0.0] * 1536
    result[dimension] = 1.0
    return result


def query(keys, text):
    return dict(issue_keys=keys, query=text)


def issue(number, blocker):
    return dict(
        issue_key=f"RETRIEVAL-{number}", project_id="RETRIEVAL", sprint_id=12,
        status="Blocked", blocker=blocker, summary=f"Sprint task {number}",
        assignee=None, due_date=None, priority="P1", issue_type="Task",
    )


def completion(*, batch=None, content=None):
    message = {"role": "assistant", "content": json.dumps(content) if content is not None else None}
    if batch is not None:
        message["tool_calls"] = [{"id": "call_search", "type": "function", "function": {
            "name": "search_documents", "arguments": json.dumps({"queries": batch}),
        }}]
    return httpx.Response(200, json={
        "id": "chat-test", "object": "chat.completion", "created": 0, "model": "gpt-6-luna",
        "choices": [{"index": 0, "message": message, "finish_reason": "stop" if batch is None else "tool_calls"}],
        "usage": {"prompt_tokens": 100, "completion_tokens": 40, "total_tokens": 140},
    })


@pytest.fixture
def indexed_lab(monkeypatch):
    try:
        cfg = settings(test=True)
    except ValueError as error:
        pytest.skip(str(error))
    monkeypatch.setitem(DEMO_USERS, "retrieval-member", ("RETRIEVAL", "member"))
    monkeypatch.setitem(DEMO_USERS, "retrieval-pm", ("RETRIEVAL", "pm"))
    prepare(cfg)
    docs = [
        ("RET-01", "# Versioned contract\nUse schema negotiation for legacy clients.\n\n"
                   "## Sign-off\nThe contract owner signs the compatibility record.", 0),
        ("RET-02", "# Contract validation\nRun consumer verification before contract publication.", 0),
        ("RET-03", "# Rollback\nConfirm the release rollback checkpoint.", 1),
        ("RET-04", "# Deploy checklist\nConfirm the traffic canary.", 1),
        ("RET-05", "# Deploy approval\nThe release coordinator checks the deployment checklist.", 1),
        ("RET-06", "# Rollback checklist\nIdentify the release owner.\n\n"
                   "## Before deploying\nRecord the change window.\n\n"
                   "## Monitoring\nWatch the staging dashboard.\n\n"
                   "## Rollback criteria\nRoll back if data integrity checks fail.", 4),
        ("RET-07", "# Identity rollout\nStage the migration through a pilot group.", 2),
    ]
    with connect(cfg) as db:
        init(db)
        for doc_id, body, dimension in docs + [
            ("RET-00", "# Unapproved document\nPrivate rollout details.", 1),
            ("RET-00F", "# Future document\nFuture rollout details.", 1),
            ("RET-00X", "# Foreign document\nForeign rollout details.", 1),
        ]:
            ingest(db, [dict(
                doc_id=doc_id, body=body, title=doc_id,
                source="docs/rollback-checklist.md" if doc_id == "RET-06" else f"docs/{doc_id}.md",
                project_id="BETA" if doc_id == "RET-00X" else "RETRIEVAL",
                approved=doc_id != "RET-00", effective="2099-01-01" if doc_id == "RET-00F" else "2020-01-01",
            )])
            db.execute("UPDATE chunks SET embedding=%s::vector WHERE doc_id=%s", (str(vector(dimension)), doc_id))
        target = db.execute(
            """UPDATE chunks SET embedding=%s::vector
            WHERE doc_id='RET-06' AND excerpt LIKE '%%data integrity checks fail%%'
            RETURNING position""", (str(vector(3)),),
        ).fetchone()
        assert target["position"] >= 2
        raw = db.execute("""SELECT body,excerpt,start_char,end_char FROM chunks JOIN documents USING(doc_id)
                             WHERE doc_id='RET-01' ORDER BY position""").fetchall()
        assert len(raw) == 2
        assert all(row["body"][row["start_char"]:row["end_char"]] == row["excerpt"] for row in raw)
    return replace(cfg, enabled=True, key="fake", model="gpt-6-luna", requests=7, inputs=30000, outputs=4000)


def test_generate_multi_query_report_and_approve(indexed_lab):
    keys = [f"RETRIEVAL-{i}" for i in range(1, 7)]
    findings = [issue(index, blocker) for index, blocker in enumerate([
        "Awaiting contract verification", "Awaiting the same contract", "Deployment readiness",
        "Follow docs/rollback-checklist.md", "Identity rollout plan unknown", "See docs/RET-08.md",
    ], start=1)]
    embed_batches = []
    decisions = []

    def model(request):
        body = json.loads(request.content)
        if request.url.path == "/v1/embeddings":
            dimensions = {
                "contract verification": 0, "deployment readiness": 1,
                "rollback checklist for release risks": 3, "identity rollout": 2,
            }
            embed_batches.append(body["input"])
            return httpx.Response(200, json={
                "model": "text-embedding-3-small", "object": "list", "usage": {"prompt_tokens": 18, "total_tokens": 18},
                "data": [{"index": index, "object": "embedding", "embedding": vector(dimensions[text])}
                         for index, text in reversed(list(enumerate(body["input"])))],
            })

        messages = body["messages"]
        tool_outputs = [json.loads(message["content"]) for message in messages if message["role"] == "tool"]
        if body["response_format"]["json_schema"]["name"] == "Narrative":
            evidence = json.loads(messages[-1]["content"])
            decisions.append(evidence)
            refs = evidence["step:documents"]["sources_by_issue"][keys[0]]
            return completion(content={"risks": [], "actions": [{
                "text": f"Confirm the compatibility record for {keys[0]}.",
                "kind": "proposal", "refs": ["jira:" + keys[0], refs[0]],
            }]})

        if not tool_outputs:
            assert body["parallel_tool_calls"] is False and body["reasoning_effort"] == "none"
            return completion(batch=[
                query(keys[:2], "contract verification"),
                query(keys[2:3], "deployment readiness"),
                query(keys[3:4], "rollback checklist for release risks"),
            ])
        if len(tool_outputs) == 1:
            returned = tool_outputs[0]["passages"]
            rollback_refs = tool_outputs[0]["results"][2]["refs"]
            assert "data integrity checks fail" in returned[rollback_refs[0]]["excerpt"]
            assert not any(ref.startswith("doc:RET-00") for ref in returned)
            assert sum(ref.startswith("doc:RET-01:") for ref in returned) == 2
            return completion(batch=[
                query(keys[4:5], "identity rollout"),
                query(["UNKNOWN-1"], "outside sprint findings"),
            ])

        assert "tools" not in body
        by_issue = {
            key: [
                ref for ref in hit["refs"]
                if key not in (keys[3], keys[4])
                or ref.startswith("doc:RET-06:" if key == keys[3] else "doc:RET-07:")
            ]
            for output in tool_outputs for hit in output["results"] for key in hit["issue_keys"]
        }
        assert tool_outputs[1]["skipped_queries"] == 1
        return completion(content={"sources_by_issue": [
            {"issue_key": key, "refs": refs} for key, refs in by_issue.items()
        ] + [{"issue_key": keys[5], "refs": by_issue[keys[3]]}], "gaps": [
            {"issue_keys": [keys[5]], "missing_evidence": "No evidence topic is given beyond the document ID."},
        ]})

    with httpx.Client(transport=httpx.MockTransport(model)) as http:
        sdk = OpenAI(api_key="fake", http_client=http, max_retries=0)
        options = dict(
            search=agent.retrieve,
            transport=httpx.MockTransport(lambda _: httpx.Response(200, json=findings)),
            provider_factory=lambda cfg, deadline: Provider(cfg, deadline, sdk),
        )
        with session(indexed_lab, "retrieval-member") as client:
            report = completed_report(client, indexed_lab, {"project_id": "RETRIEVAL", "sprint_id": 12}, **options)
            assert report["complete"] and report["state"] == "draft"
            assert any(keys[-1] in gap["text"] for gap in report["sections"]["gaps"])
            assert len({doc["doc_id"] for key, doc in report["evidence"].items() if key.startswith("doc:")}) == 7
            assert len(decisions) == 1
            links = decisions[0]["step:documents"]["sources_by_issue"]
            assert links[keys[0]] == links[keys[1]]
            assert embed_batches == [
                ["contract verification", "deployment readiness", "rollback checklist for release risks"],
                ["identity rollout"],
            ]
            trace = client.get("/api/runs/" + report["run_id"]).json()
            search_step = next(step for step in trace["steps"] if step["name"] == "documents")
            assert search_step["agent_turns"] == 3 and sum(batch["queries"] for batch in search_step["batches"]) == 4
            assert search_step["rejected_refs"] == 1 and search_step["batches"][1]["skipped_queries"] == 1
            assert trace["steps"][-1]["usage"]["requests"] == 6
            path = "/api/reports/" + report["id"]
            assert client.post(path + "/submit", json={"expected_revision": 1}).status_code == 200
            client.headers["X-Demo-User"] = "retrieval-pm"
            assert client.post(path + "/send", json={"expected_revision": 1}).status_code == 409
            assert client.post(path + "/approve", json={"expected_revision": 1}).status_code == 200
            receipt = client.post(path + "/send", json={"expected_revision": 1}).json()
            assert receipt["state"] == "sent" and receipt["receipt"]["revision"] == 1


def reply(batch=None, selection=None):
    if batch is None:
        return SimpleNamespace(tool_calls=None, parsed=agent.Selection.model_validate(selection))
    args = agent.SearchBatch(queries=batch)
    return SimpleNamespace(tool_calls=[SimpleNamespace(id="search", function=SimpleNamespace(
        name="search_documents", arguments=args.model_dump_json(), parsed_arguments=args,
    ))])


@pytest.mark.parametrize("failure", ["budget", "timeout"])
def test_agent_bounds_search_and_validates_issue_sources(monkeypatch, failure):
    findings = [issue(index, "Need a source") for index in (1, 2)]
    findings = [{**row, "blocked": True} for row in findings]
    first, second = (row["issue_key"] for row in findings)
    executed = []

    def search(cfg, actor, request, queries, provider):
        executed.append(queries)
        if len(executed) > 1 and failure == "timeout":
            raise TimeoutError
        ref = "doc:source" if len(executed) == 1 else "doc:other"
        return [{ref: {
            "title": "Source", "excerpt": "Supporting section.", "doc_id": "NOTE", "source": "docs/NOTE.md",
        }} for _ in queries]

    monkeypatch.setattr(agent, "search_documents", search)
    responses = iter([
        reply(batch=[query([first], "topic")] * 4),
        reply(batch=[query([second], "other topic")] * (3 if failure == "budget" else 1)),
        reply(selection={"sources_by_issue": [
            {"issue_key": first, "refs": ["doc:source"]},
            {"issue_key": second, "refs": ["doc:source"]},
        ], "gaps": []}),
    ])

    def turn(messages, schema, tools):
        if len(messages) > 4:
            assert not tools
        return next(responses)

    result = agent.retrieve(
        None, "retrieval-pm", Generate(project_id="RETRIEVAL", sprint_id=12, as_of=date.today()),
        findings, SimpleNamespace(retrieval_turn=turn),
    )
    assert result.turns == 3 and result.rejected_refs == 1
    assert result.sources_by_issue == {first: ["doc:source"]}
    assert result.gaps[0].issue_keys == [second]
    if failure == "budget":
        assert not result.failed
        assert [len(batch) for batch in executed] == [4, 2]
        assert result.batches[-1]["outcome"] == "limited"
        assert result.batches[-1]["skipped_queries"] == 1
    else:
        assert result.failed
        assert len(executed) == 2 and result.batches[-1]["outcome"] == "failed"


@pytest.mark.parametrize("text", ["", "   "])
def test_search_query_requires_text(text):
    with pytest.raises(ValidationError, match="at least 1 character"):
        agent.Query(**query(["RETRIEVAL-1"], text))


def test_agent_can_return_gap_without_search_for_opaque_document_ref():
    finding = {**issue(1, "See docs/RET-08.md"), "summary": "Follow up", "blocked": True}
    key = finding["issue_key"]

    def turn(messages, schema, tools):
        assert tools
        payload = json.loads(messages[-1]["content"])
        assert payload["findings"][0]["blocker"] == "See docs/RET-08.md"
        return reply(selection={
            "sources_by_issue": [],
            "gaps": [{"issue_keys": [key], "missing_evidence": "The linked document has no clear topic."}],
        })

    result = agent.retrieve(
        None, "retrieval-pm", Generate(project_id="RETRIEVAL", sprint_id=12),
        [finding], SimpleNamespace(retrieval_turn=turn),
        search_batch=lambda *args: pytest.fail("A ref-only gap requires no search"),
    )
    assert result.turns == 1 and not result.failed
    assert result.batches == [] and result.documents == {}
    assert [gap.issue_keys for gap in result.gaps] == [[key]]


def test_semantic_batch_embeds_once_and_queries_each_vector(monkeypatch):
    calls = []
    embeddings = [[1.0], [2.0], [3.0]]

    def execute(sql, params):
        calls.append((sql, params))
        if sql.startswith("SELECT 1"):
            return SimpleNamespace(fetchone=lambda: None)
        chunk_id = str(len(calls) - 1)
        return SimpleNamespace(fetchall=lambda: [
            {"chunk_id": chunk_id, "effective": date(2026, 1, 1)},
        ])

    def embed(texts, *, keep_requests):
        calls.append(("embed", texts, keep_requests))
        return embeddings

    monkeypatch.setattr(search, "connect", lambda cfg: nullcontext(SimpleNamespace(execute=execute)))
    texts = ["contract verification", "deployment readiness", "rollback checklist"]
    request = Generate(project_id="RETRIEVAL", sprint_id=12)
    queries = [agent.Query(**query(["RETRIEVAL-1"], text)) for text in texts]
    results = search.search_documents(None, "retrieval-pm", request, queries, SimpleNamespace(embed=embed))
    assert calls[1] == ("embed", texts, 2)
    selects = calls[2:]
    assert len(selects) == 3
    for (sql, params), vector in zip(selects, embeddings, strict=True):
        assert "c.embedding <=>" in sql and "d.approved" in sql and "d.effective<=" in sql
        assert params == (str(vector), "retrieval-pm", "RETRIEVAL", request.as_of, search.BOILERPLATE, 3)
    assert [list(result) for result in results] == [["doc:2"], ["doc:3"], ["doc:4"]]
