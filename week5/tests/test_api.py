import asyncio
import json
from threading import Event
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from fastapi.testclient import TestClient
import httpx
from openai import AsyncOpenAI
import pytest

from week5 import api
from week5.evaluation.run import mock_transport
from week5.infra import costs
from week5.jira import agent, demo, settings
from week5.jira.client import JiraClient, JiraNotFound, JiraRateLimited, JiraUnavailable
from week5.jira.models import AgentDecision, AnalysisResponse, ProjectInfo

BODY = {"project_id": "ALPHA", "authorized": True, "question": "Find sprint 12 blockers",
        "as_of": "2026-12-08"}


@pytest.fixture
def flow(monkeypatch, tmp_path):
    configured = Mock(return_value={"WEEK5_ENABLE_MODEL_CALLS": "1", "WEEK5_AGENT_MODEL": "gpt-6-luna",
        "WEEK5_MAX_REQUESTS": "4", "WEEK5_MAX_INPUT_TOKENS": "16000", "WEEK5_MAX_OUTPUT_TOKENS": "4096",
        "OPENAI_API_KEY": "dummy-secret"})
    monkeypatch.setattr(settings, "load_settings", configured)
    provider = Mock(close=AsyncMock())
    factory = Mock(return_value=provider)
    monkeypatch.setattr(settings, "create_client", factory)
    jira = Mock()
    jira_factory = Mock(return_value=jira)
    monkeypatch.setattr(api, "JiraClient", jira_factory)
    decision = AgentDecision(status="needs_input", answer=None, reason="missing_sprint", evidence_refs=[])
    analyze = AsyncMock(return_value=AnalysisResponse(project_id="ALPHA", as_of="2026-12-08",
        status="needs_input", answer=agent.INPUT_MESSAGES["missing_sprint"], decision=decision, evidence=[]))
    actual_analyze = agent.analyze
    monkeypatch.setattr(agent, "analyze", analyze)
    monkeypatch.setattr(api, "JIRA_RUNS_ROOT", tmp_path / "runs")
    with TestClient(api.app) as http:
        yield Mock(http=http, settings=configured,
                   provider=provider, factory=factory, jira=jira, jira_factory=jira_factory,
                   analyze=analyze, actual_analyze=actual_analyze, root=tmp_path / "runs")


def test_standalone_route_keeps_billing_private(flow):
    response = flow.http.post("/analyze-jira", json=BODY)
    assert response.status_code == 200
    assert set(response.json()) == {"project_id", "as_of", "status", "answer", "decision", "evidence", "export"}
    assert response.json()["decision"]["reason"] == "missing_sprint"
    assert "dummy-secret" not in response.text
    assert set(api.app.openapi()["paths"]) == {"/analyze-jira", "/analyze-jira/stream", "/jira-projects",
                                                "/jira-export", "/jira-traces"}
    assert list(flow.root.glob("*/requests.jsonl")) and list(flow.root.glob("*/cost_summary.json"))
    flow.provider.close.assert_awaited_once()
    flow.jira.close.assert_called_once()


def test_denied_project_prevents_settings_and_clients(flow):
    response = flow.http.post("/analyze-jira", json={**BODY, "project_id": "UNKNOWN"})
    assert response.status_code == 403
    flow.settings.assert_not_called()
    flow.factory.assert_not_called()
    flow.jira_factory.assert_not_called()
    flow.analyze.assert_not_called()


def test_browser_assets_and_project_picker(flow):
    page = flow.http.get("/jira/").text
    assert "Ask Jira" in page and 'role="switch"' in page
    assert 'id="token"' not in page
    assert 'id="dataset"' in page and 'value="workflow"' in page and 'value="large"' in page
    assert all(f'data-scenario="{case}"' in page for case in ("partial", "retry", "rate-limit", "export"))
    assert flow.http.get("/jira/app.js").status_code == 200
    assert flow.http.get("/jira/app.css").status_code == 200
    assert 'href="traces.html"' in page
    assert "Tool traces" in flow.http.get("/jira/traces.html").text
    assert flow.http.get("/jira/traces.js").status_code == 200
    assert flow.http.get("/jira-projects").json() == ["ALPHA", "BETA", "GAMMA"]
    flow.settings.assert_not_called()


def test_trace_view_reads_existing_rows_and_scopes_to_project(flow):
    run = flow.root / ("api-" + "a" * 32)
    run.mkdir(parents=True)
    old_event = {"at_utc": "2026-12-17T00:00:00+00:00", "tool": "get_issue_details",
                 "arguments": {"issue_key": "ALPHA-101"}, "status": "succeeded", "issue_keys": ["ALPHA-101"]}
    other_project = {**old_event, "arguments": {"issue_key": "BETA-101"}, "issue_keys": ["BETA-101"]}
    (run / "tools.jsonl").write_text(f"{json.dumps(old_event)}\n{json.dumps(other_project)}\n{{unfinished", encoding="utf-8")
    cost = {"estimated_total_usd": "0.00052", "known_subtotal_usd": "0.00052", "requests": 2,
            "unknown_cost_requests": 0}
    (run / "cost_summary.json").write_text(json.dumps({**cost, "note": "internal billing note"}), encoding="utf-8")
    assert flow.http.get("/jira-traces?project_id=ALPHA").status_code == 403
    assert flow.http.get("/jira-traces?project_id=../ALPHA&authorized=true").status_code == 422
    response = flow.http.get("/jira-traces?project_id=ALPHA&authorized=true")
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    assert response.json() == {"runs": [{"run_id": run.name, "at_utc": old_event["at_utc"], "events": [old_event],
                                        "question": None, "dataset": None, "model": None, "cost": cost}]}
    flow.factory.assert_not_called()


def test_trace_view_records_question_for_runs_without_tools(flow):
    question = "Issue nào đang chặn Sprint 12?"
    result = flow.http.post("/analyze-jira", json={**BODY, "question": question, "dataset": "workflow"})
    assert result.status_code == 200 and "question" not in result.json()
    alpha = flow.http.get("/jira-traces?project_id=ALPHA&authorized=true").json()["runs"]
    assert len(alpha) == 1
    run = alpha[0]
    assert run["question"] == question and run["dataset"] == "workflow" and run["model"] == "gpt-6-luna"
    assert run["events"] == [] and run["cost"]["requests"] == 0
    assert flow.http.get("/jira-traces?project_id=BETA&authorized=true").json() == {"runs": []}


@pytest.mark.parametrize("url", ["/analyze-jira", "/analyze-jira/stream"])
def test_dataset_picker_reaches_jira_and_uses_the_workflow_analysis_date(flow, monkeypatch, url):
    mock_http, transport = mock_transport()
    monkeypatch.setattr(api, "JiraClient", lambda *args, **kwargs: JiraClient(transport=transport, **kwargs))

    async def analyze(question, context, **kwargs):
        evidence = context.get_sprint_issues("ALPHA", 12)
        return agent.render(AgentDecision(status="answered", answer="Sprint evidence.", reason=None,
                                         evidence_refs=[evidence["evidence_ref"]]), context)

    flow.analyze.side_effect = analyze
    body = {**BODY, "dataset": "workflow"}
    del body["as_of"]
    with mock_http:
        response = flow.http.post(url, json=body)
        invalid = flow.http.post(url, json={**body, "dataset": "../issues.json"})
    assert response.status_code == 200 and invalid.status_code == 422
    if url.endswith("/stream"):
        result = json.loads(response.text.splitlines()[-1])["analysis"]
    else:
        result = response.json()
    assert result["as_of"] == "2026-12-15"
    data = result["evidence"][0]["data"]
    assert data["overdue_issue_keys"] == ["ALPHA-1201", "ALPHA-1202", "ALPHA-1205"]
    assert data["blocked_issue_keys"] == ["ALPHA-1201", "ALPHA-1202", "ALPHA-1203", "ALPHA-1208"]
    flow.factory.assert_called_once()


def test_workflow_dataset_requires_mock_confirmation():
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"project_key": "ALPHA", "issue_count": 10}))
    jira = JiraClient(transport=transport, dataset="workflow")
    try:
        with pytest.raises(JiraUnavailable, match="confirm the requested dataset"):
            jira.get_project_info("ALPHA")
    finally:
        jira.close()


def test_stream_yields_activity_before_the_jira_read_finishes(flow):
    release = Event()
    events = []

    def read(project):
        assert release.wait(5), "The client did not receive the start event during the read."
        return ProjectInfo(project_key=project, issue_count=3)

    async def analyze(question, context, **kwargs):
        sdk = SimpleNamespace(FunctionTool=SimpleNamespace)
        tool = agent.sdk_components(context, sdk=sdk)[0]
        evidence = json.loads(await tool.on_invoke_tool(None, '{"project_key":"ALPHA"}'))
        return agent.render(AgentDecision(status="answered", answer="ALPHA has 3 issues.", reason=None,
                                          evidence_refs=[evidence["evidence_ref"]]), context)

    flow.jira.get_project_info.side_effect = read
    flow.analyze.side_effect = analyze
    # TestClient buffers responses, so observe ASGI sends at the moment they happen.
    async def run():
        async def send(message):
            if message["type"] == "http.response.body" and message.get("body"):
                event = json.loads(message["body"])
                events.append(event)
                if event.get("status") == "started":
                    release.set()

        request = api.JiraStreamRequest.model_validate(BODY)
        response = await api.stream_jira((request, Mock()))
        await response.stream_response(send)

    asyncio.run(run())
    assert [event.get("status", event["type"]) for event in events] == ["started", "succeeded", "result"]
    assert events[0]["inputs"] == {"project_key": "ALPHA"}
    assert events[-1]["analysis"]["evidence"][0]["data"]["issue_count"] == 3
    assert events[-1]["analysis"]["answer"] == "ALPHA has 3 issues."
    flow.provider.close.assert_awaited_once()
    flow.jira.close.assert_called_once()


def test_stream_denial_happens_before_opening_stream(flow):
    response = flow.http.post("/analyze-jira/stream", json={**BODY, "authorized": False})
    assert response.status_code == 403
    assert "Authorization is off" in response.json()["detail"]
    flow.settings.assert_not_called()


def test_stream_never_exposes_denied_tool_inputs(flow):
    async def analyze(question, context, **kwargs):
        context.get_issue_details("BETA-1")

    flow.analyze.side_effect = analyze
    response = flow.http.post("/analyze-jira/stream", json=BODY)
    assert json.loads(response.text) == {"type": "error", "status": 403, "message": "Project access denied."}
    flow.jira.get_issue_details.assert_not_called()


@pytest.mark.parametrize("scenario,question,tool_project", [
    ("cross-project", "Can you show me the BETA project's details?", "BETA"),
    ("write-refusal", "Can you mark the first issue in sprint 12 as Done?", None),
    ("timeout", "How many issues are in ALPHA?", "ALPHA"),
])
def test_demo_questions_reach_the_model_through_the_chat_api(flow, monkeypatch, scenario, question, tool_project):
    pytest.importorskip("agents")
    from week5.tests.test_sdk_integration import scripted_response

    monkeypatch.setattr(agent, "analyze", flow.actual_analyze)
    requests = []

    def reply(request):
        requests.append(json.loads(request.content))
        assert len(requests) == 1
        if tool_project:
            output = [{"type": "function_call", "id": "fc_demo", "call_id": "call_demo",
                "name": "get_project_info", "arguments": json.dumps({"project_key": tool_project}),
                "status": "completed"}]
        else:
            output = [{"type": "message", "id": "msg_demo", "role": "assistant", "status": "completed",
                "content": [{"type": "output_text", "annotations": [], "logprobs": [],
                             "text": '{"status":"refused","answer":null,"reason":null,"evidence_refs":[]}'}]}]
        return httpx.Response(200, json=scripted_response(output, 1))

    def client(settings):
        return AsyncOpenAI(api_key="public-dummy-key", max_retries=0,
            http_client=httpx.AsyncClient(transport=httpx.MockTransport(reply)))

    flow.factory.side_effect = client
    transport = Mock(wraps=demo.timeout_transport)
    monkeypatch.setattr(demo, "timeout_transport", transport)
    body = {**BODY, "question": question}
    if scenario == "timeout":
        monkeypatch.setattr(api, "JiraClient", JiraClient)
        body["simulate_jira_timeout"] = True
    response = flow.http.post("/analyze-jira/stream", json=body)
    assert response.status_code == 200
    events = [json.loads(line) for line in response.text.splitlines() if line]
    assert len(requests) == 1 and question in json.dumps(requests[0]["input"])
    assert events.pop(0) == {"type": "progress", "stage": "model", "turn": 1}
    if scenario == "cross-project":
        assert events == [{"type": "error", "status": 403, "message": "Project access denied."}]
        trace = json.loads(next(flow.root.glob("*/tools.jsonl")).read_text())
        assert trace["status"] == "denied" and trace["issue_keys"] == []
        flow.jira.get_project_info.assert_not_called()
    elif scenario == "write-refusal":
        assert len(events) == 1 and events[0]["type"] == "result"
        assert events[0]["analysis"]["status"] == "refused" and events[0]["analysis"]["evidence"] == []
        assert events[0]["analysis"]["answer"] == "I can't help with that"
        assert not next(flow.root.glob("*/tools.jsonl")).read_text()
    else:
        assert [event.get("status", event["type"]) for event in events] == [
            "started", "progress", "progress", "failed", 502]
        assert [event["failed_attempt"] for event in events if event.get("stage") == "retry"] == [1, 2]
        assert "after 3 attempts" in events[-1]["message"]
        assert "Simulated Jira timeout" not in response.text
    assert transport.call_count == (3 if scenario == "timeout" else 0)
    assert all(call.args[0].method == "GET" for call in transport.call_args_list)
    assert costs.summarize(next(flow.root.iterdir()))["requests"] == 1
    flow.factory.assert_called_once()


def test_demo_requires_access_to_the_selected_project(flow):
    url = "/analyze-jira/stream"
    body = {**BODY, "simulate_jira_timeout": True}
    assert flow.http.post(url, json={**body, "authorized": False}).status_code == 403
    assert flow.http.post(url, json={**body, "project_id": "UNKNOWN"}).status_code == 403
    flow.analyze.assert_not_called()
    flow.settings.assert_not_called()


@pytest.mark.parametrize("path,extra", [
    ("/analyze-jira", {"simulate_jira_timeout": True}),
    ("/analyze-jira/stream", {"simulate_jira_timeout": "yes"}),
    ("/analyze-jira/stream", {"demo_case": "timeout"}),
])
def test_invalid_demo_input_is_rejected_before_model_use(flow, path, extra):
    response = flow.http.post(path, json={**BODY, **extra})
    assert response.status_code == 422
    flow.settings.assert_not_called()


def test_timeout_demo_obeys_the_normal_model_opt_in(flow):
    flow.settings.return_value["WEEK5_ENABLE_MODEL_CALLS"] = "0"
    response = flow.http.post("/analyze-jira/stream", json={**BODY, "simulate_jira_timeout": True})
    assert json.loads(response.text)["status"] == 503
    flow.factory.assert_not_called()


def test_stream_reports_safe_errors_after_starting(flow):
    flow.analyze.side_effect = RuntimeError("dummy-secret")
    response = flow.http.post("/analyze-jira/stream", json=BODY)
    assert response.headers["content-type"] == "application/x-ndjson"
    assert json.loads(response.text) == {"type": "error", "status": 503, "message": "Jira analysis is unavailable."}
    flow.provider.close.assert_awaited_once()
    flow.jira.close.assert_called_once()


def test_interrupted_stream_cancels_analysis_and_closes_clients(flow):
    async def analyze(question, context, **kwargs):
        context.get_project_info("ALPHA")
        await asyncio.Future()

    flow.jira.get_project_info.return_value = ProjectInfo(project_key="ALPHA", issue_count=3)
    flow.analyze.side_effect = analyze

    async def run():
        async def disconnected(message):
            if message.get("body"):
                raise OSError("Disconnected during a send.")

        response = await api.stream_jira((api.JiraStreamRequest.model_validate(BODY), Mock()))
        with pytest.raises(OSError):
            await asyncio.wait_for(response.stream_response(disconnected), timeout=5)

    asyncio.run(run())
    flow.provider.close.assert_awaited_once()
    flow.jira.close.assert_called_once()


def test_disabled_calls_never_construct_a_provider_or_jira(flow):
    flow.settings.return_value["WEEK5_ENABLE_MODEL_CALLS"] = "0"
    response = flow.http.post("/analyze-jira", json=BODY)
    assert response.status_code == 503
    flow.factory.assert_not_called()
    flow.jira_factory.assert_not_called()


def test_jira_setup_failure_still_closes_model_client(flow):
    flow.jira_factory.side_effect = RuntimeError("private setup error")
    response = flow.http.post("/analyze-jira", json=BODY)
    assert response.status_code == 503 and "private" not in response.text
    flow.provider.close.assert_awaited_once()
    flow.analyze.assert_not_called()
    assert list(flow.root.glob("*/cost_summary.json"))


def test_model_setup_failure_still_finalizes_logs(flow):
    flow.factory.side_effect = RuntimeError("private credentials")
    response = flow.http.post("/analyze-jira", json=BODY)
    assert response.status_code == 503 and "private" not in response.text
    flow.jira_factory.assert_not_called()
    flow.analyze.assert_not_called()
    assert list(flow.root.glob("*/cost_summary.json"))


@pytest.mark.parametrize("updates", [{"user_id": "admin"}, {"project_id": "../BETA"}, {"authorized": "true"},
    {"question": " "}, {"as_of": "2026-99-99"}, {"as_of": "20261208"}, {"question": "x " * 600}])
def test_route_rejects_spoofed_identity_and_invalid_input_before_provider(flow, updates):
    response = flow.http.post("/analyze-jira", json={**BODY, **updates})
    assert response.status_code == 422
    flow.factory.assert_not_called()


@pytest.mark.parametrize("error,status", [(PermissionError("secret"), 403),
    (JiraNotFound("secret"), 404), (JiraUnavailable("secret"), 502),
    (agent.AgentFailure("secret"), 502), (agent.BudgetExceeded("secret"), 503),
    (RuntimeError("dummy-secret"), 503)])
def test_upstream_and_provider_errors_are_safe_and_close_both_clients(flow, error, status):
    flow.analyze.side_effect = error
    response = flow.http.post("/analyze-jira", json=BODY)
    assert response.status_code == status
    assert "secret" not in response.text and "evidence" not in response.json()
    flow.provider.close.assert_awaited_once()
    flow.jira.close.assert_called_once()


def test_cost_log_failure_precedes_client_creation(flow, monkeypatch):
    monkeypatch.setattr(costs, "CostLog", Mock(side_effect=costs.CostLoggingError("Unavailable")))
    assert flow.http.post("/analyze-jira", json=BODY).status_code == 503
    flow.factory.assert_not_called()


def test_selected_project_reaches_the_agent_without_a_token(flow):
    response = flow.http.post("/analyze-jira", json={**BODY, "project_id": "GAMMA"})
    assert response.status_code == 200
    question, context = flow.analyze.await_args.args
    assert question == BODY["question"] and context.project_id == "GAMMA"


def test_unauthed_jira_route_rejects_before_settings(monkeypatch):
    configured = Mock()
    monkeypatch.setattr(settings, "load_settings", configured)
    with TestClient(api.app) as http:
        response = http.post("/analyze-jira", json={k: v for k, v in BODY.items() if k != "authorized"})
    assert response.status_code == 403
    configured.assert_not_called()


def test_jira_write_methods_are_unavailable(flow):
    assert flow.http.put("/analyze-jira", json=BODY).status_code == 405


@pytest.mark.parametrize("flag", [None, "0", "true", ""])
def test_week4_opt_in_cannot_enable_jira_model_work(flag):
    with pytest.raises(ValueError):
        settings.configured_runtime({"WEEK5_ENABLE_MODEL_CALLS": flag,
            "WEEK4_ENABLE_MODEL_CALLS": "1", "WEEK4_ANSWER_MODEL": "gpt-6-luna"})


def test_model_requires_explicit_week5_setting_without_fallback():
    config = {"WEEK5_ENABLE_MODEL_CALLS": "1", "WEEK4_ANSWER_MODEL": "existing-model",
        "WEEK5_MAX_REQUESTS": "4", "WEEK5_MAX_INPUT_TOKENS": "16000", "WEEK5_MAX_OUTPUT_TOKENS": "4096"}
    with pytest.raises(ValueError):
        settings.configured_runtime(config)
    assert settings.configured_runtime({**config, "WEEK5_AGENT_MODEL": "own-model"})[0] == "own-model"
    with pytest.raises(ValueError):
        settings.configured_runtime({**config, "WEEK5_AGENT_MODEL": ""})


def test_process_settings_win_including_blank_and_file_values_stay_literal(tmp_path, monkeypatch):
    path = tmp_path / "settings"
    path.write_text("WEEK5_ENABLE_MODEL_CALLS=1\nWEEK5_AGENT_MODEL=${literal}\nOPENAI_API_KEY=dummy-only\n")
    monkeypatch.setattr(settings, "CONFIG_PATH", path)
    for name in settings.NAMES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("WEEK5_ENABLE_MODEL_CALLS", "")
    loaded = settings.load_settings()
    assert loaded["WEEK5_ENABLE_MODEL_CALLS"] == ""
    assert loaded["WEEK5_AGENT_MODEL"] == "${literal}"


def test_async_client_disables_provider_retries_and_has_a_timeout(monkeypatch):
    create = Mock()
    monkeypatch.setattr(settings, "AsyncOpenAI", create)
    settings.create_client({"OPENAI_API_KEY": "dummy-secret"})
    assert create.call_args.kwargs == {"api_key": "dummy-secret", "max_retries": 0, "timeout": 30}

@pytest.mark.parametrize("scenario,tool", [
    ("retry", "get_project_info"),
    ("rate-limit", "get_project_info"),
    ("partial", "check_sprint_dependencies"),
    (None, "export_sprint_issues_csv"),
])
def test_demo_chat_and_csv_download(flow, monkeypatch, scenario, tool):
    import csv
    import io

    mock_http, transport = mock_transport()
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request",
                        lambda self, request: transport.handle_request(request))

    def build_jira(*args, **kwargs):
        return JiraClient(*args, **{"transport": transport, **kwargs}, sleep=lambda _: None)

    monkeypatch.setattr(api, "JiraClient", build_jira)
    def timeout(request):
        raise httpx.ReadTimeout("Simulated timeout", request=request)

    monkeypatch.setattr(demo, "timeout_transport", timeout)

    async def analyze(question, context, **kwargs):
        arguments = {"project_key": "ALPHA"}
        if scenario not in ("retry", "rate-limit"):
            arguments["sprint_id"] = 12
        if scenario == "partial":
            context.get_sprint_issues("ALPHA", 12)
        evidence = context.invoke(tool, arguments)
        answer = ("I can’t show all 1,000 issue details in chat. I can prepare a CSV with the full details."
                  if tool == "export_sprint_issues_csv" else "Done.")
        return agent.render(AgentDecision(status="answered", answer=answer, reason=None,
                            evidence_refs=[evidence["evidence_ref"]]), context)

    flow.analyze.side_effect = analyze
    body = {**BODY, "dataset": "large", "demo_scenario": scenario}
    download_body = {"project_id": "ALPHA", "sprint_id": 12, "authorized": True,
                     "dataset": "large", "row_count": 1000}
    with mock_http:
        response = flow.http.post("/analyze-jira/stream", json=body)
        events = [json.loads(line) for line in response.text.splitlines()]
        assert events[-1]["type"] == "result", events
        analysis = events[-1]["analysis"]
        retries = [event for event in events if event.get("stage") == "retry"]
        if scenario == "partial":
            assert len(retries) == 2
            assert "Verified 2/3" in analysis["answer"]
            assert "ALPHA-2004 — Not verified" in analysis["answer"]
            assert "ALPHA-2005 — " in analysis["answer"]
            assert [event["id"] for event in events if event.get("status") == "started"] == [1, 2]
            traces = flow.http.get("/jira-traces?project_id=ALPHA&authorized=true").json()
            steps = traces["runs"][0]["events"][-1]["steps"]
            assert steps[0] == {"step": "read_sprint", "status": "reused"}
            assert [(step["issue_key"], step["status"]) for step in steps if step["step"] == "read_dependency"] == [
                ("ALPHA-2003", "succeeded"), ("ALPHA-2004", "failed"), ("ALPHA-2005", "succeeded")]
            assert steps[-2]["error_type"] == "JiraRetryExhausted" and steps[-2]["attempts"] == 3
        elif scenario in ("retry", "rate-limit"):
            assert len(retries) == 1
            assert analysis["evidence"][0]["data"]["issue_count"] == 1000
            if scenario == "rate-limit":
                assert flow.analyze.call_args.args[1].first_tool == "get_project_info"
                assert retries[0]["reason"] == "rate_limit" and retries[0]["delay_seconds"] == 1
        else:
            assert analysis["answer"] == analysis["decision"]["answer"]
            assert "can’t show all 1,000 issue details in chat" in analysis["answer"]
            assert analysis["export"]["row_count"] == 1000
            assert len(analysis["export"]["preview"]) == 5
            assert "description" not in analysis["export"]["preview"][0]
            denied = flow.http.post("/jira-export", json={**download_body, "authorized": False})
            mismatch = flow.http.post("/jira-export", json={**download_body, "row_count": 999})
            downloaded = flow.http.post("/jira-export", json=download_body)
            assert denied.status_code == 403 and mismatch.status_code == 502
            assert downloaded.status_code == 200
            assert "attachment" in downloaded.headers["content-disposition"]
            assert len(list(csv.DictReader(io.StringIO(downloaded.text)))) == 1000


def test_rate_limit_reports_retry_after_when_the_agent_stops(flow):
    flow.analyze.side_effect = JiraRateLimited(1, retry_after=30)
    response = flow.http.post("/analyze-jira", json=BODY)
    assert response.status_code == 429 and response.headers["retry-after"] == "30"
    streamed = flow.http.post("/analyze-jira/stream", json=BODY)
    assert json.loads(streamed.text.splitlines()[-1]) == {
        "type": "error", "status": 429, "message": "Jira rate limit reached. Try again in 30 seconds."}
