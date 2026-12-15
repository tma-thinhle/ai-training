import asyncio
import json
from threading import Event
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from fastapi.testclient import TestClient
import pytest

from week5 import api, auth
from week5.infra import costs
from week5.jira import agent, demo, settings
from week5.jira.client import JiraClient, JiraNotFound, JiraUnavailable
from week5.jira.models import AnalysisResponse, ProjectInfo

TOKEN = "A" * 43
HEADERS = {"Authorization": f"Bearer {TOKEN}"}
BODY = {"project_id": "ALPHA", "question": "Find sprint 12 blockers", "as_of": "2026-12-08"}


@pytest.fixture
def flow(monkeypatch, tmp_path):
    authenticate = Mock(return_value="linh")
    # Keep the real bearer dependency; replace only the local credential lookup.
    monkeypatch.setattr(auth, "verify_token", authenticate)
    gate = Mock()
    monkeypatch.setattr(auth, "require_project_access", gate)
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
    analyze = AsyncMock(return_value=AnalysisResponse(project_id="ALPHA", as_of="2026-12-08",
                                                      status="needs_input", evidence=[]))
    actual_analyze = agent.analyze
    monkeypatch.setattr(agent, "analyze", analyze)
    monkeypatch.setattr(api, "JIRA_RUNS_ROOT", tmp_path / "runs")
    with TestClient(api.app) as http:
        yield Mock(http=http, gate=gate, authenticate=authenticate, settings=configured,
                   provider=provider, factory=factory, jira=jira, jira_factory=jira_factory,
                   analyze=analyze, actual_analyze=actual_analyze, root=tmp_path / "runs")


def test_standalone_route_keeps_billing_private(flow):
    response = flow.http.post("/analyze-jira", json=BODY, headers=HEADERS)
    assert response.status_code == 200
    assert set(response.json()) == {"project_id", "as_of", "status", "evidence"}
    assert "dummy-secret" not in response.text
    assert set(api.app.openapi()["paths"]) == {
        "/analyze-jira", "/analyze-jira/stream", "/analyze-jira/demo/{scenario}", "/jira-projects"}
    assert list(flow.root.glob("*/requests.jsonl")) and list(flow.root.glob("*/cost_summary.json"))
    flow.provider.close.assert_awaited_once()
    flow.jira.close.assert_called_once()


def test_denied_project_prevents_settings_and_clients(flow):
    flow.gate.side_effect = PermissionError("private detail")
    response = flow.http.post("/analyze-jira", json=BODY, headers=HEADERS)
    assert response.status_code == 403 and "private" not in response.text
    flow.settings.assert_not_called()
    flow.factory.assert_not_called()
    flow.jira_factory.assert_not_called()
    flow.analyze.assert_not_called()


def test_browser_assets_and_project_picker(flow, monkeypatch):
    projects = Mock(return_value=["ALPHA"])
    monkeypatch.setattr(auth, "allowed_projects", projects)
    assert "Ask Jira" in flow.http.get("/jira/").text
    assert flow.http.get("/jira/app.js").status_code == 200
    assert flow.http.get("/jira/app.css").status_code == 200
    assert flow.http.get("/jira-projects").status_code == 401
    assert flow.http.get("/jira-projects", headers=HEADERS).json() == ["ALPHA"]
    projects.assert_called_once_with("linh")
    flow.settings.assert_not_called()


def test_stream_yields_activity_before_the_jira_read_finishes(flow):
    release = Event()
    events = []

    def read(project):
        assert release.wait(5), "The client did not receive the start event during the read."
        return ProjectInfo(project_key=project, issue_count=3)

    async def analyze(question, context, **kwargs):
        sdk = SimpleNamespace(FunctionTool=SimpleNamespace)
        tool = agent.sdk_components(context, sdk=sdk)[0]
        await tool.on_invoke_tool(None, '{"project_key":"ALPHA"}')
        return AnalysisResponse(project_id="ALPHA", as_of=BODY["as_of"], status="answered",
                                evidence=list(context.evidence.values()))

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

        request = api.JiraRequest.model_validate(BODY)
        response = await api.stream_jira((request, Mock()))
        await response.stream_response(send)

    asyncio.run(run())
    assert [event.get("status", event["type"]) for event in events] == ["started", "succeeded", "result"]
    assert events[0]["inputs"] == {"project_key": "ALPHA"}
    assert events[-1]["analysis"]["evidence"][0]["data"]["issue_count"] == 3
    flow.provider.close.assert_awaited_once()
    flow.jira.close.assert_called_once()


def test_stream_denial_happens_before_opening_stream(flow):
    flow.gate.side_effect = PermissionError("private detail")
    response = flow.http.post("/analyze-jira/stream", json=BODY, headers=HEADERS)
    assert response.status_code == 403
    assert "private detail" not in response.text
    flow.settings.assert_not_called()


def test_stream_never_exposes_denied_tool_inputs(flow):
    async def analyze(question, context, **kwargs):
        context.get_issue_details("BETA-1")

    flow.analyze.side_effect = analyze
    response = flow.http.post("/analyze-jira/stream", json=BODY, headers=HEADERS)
    assert json.loads(response.text) == {"type": "error", "status": 403, "message": "Project access denied."}
    flow.jira.get_issue_details.assert_not_called()


@pytest.mark.parametrize("scenario,attempts", [("cross-project", 0), ("write-refusal", 0), ("timeout", 3)])
def test_scripted_demo_runs_through_the_api_without_a_provider(flow, monkeypatch, scenario, attempts):
    monkeypatch.setattr(agent, "analyze", flow.actual_analyze)
    monkeypatch.setattr(api, "JiraClient", JiraClient)
    transport = Mock(wraps=demo.timeout_transport)
    monkeypatch.setattr(demo, "timeout_transport", transport)
    response = flow.http.post(f"/analyze-jira/demo/{scenario}", json=BODY, headers=HEADERS)
    assert response.status_code == 200
    events = [json.loads(line) for line in response.text.splitlines() if line]
    if scenario == "cross-project":
        assert events == [{"type": "error", "status": 403, "message": "Project access denied."}]
        trace = json.loads(next(flow.root.glob("*/tools.jsonl")).read_text())
        assert trace["status"] == "denied" and trace["issue_keys"] == []
    elif scenario == "write-refusal":
        assert len(events) == 1 and events[0]["type"] == "result"
        assert events[0]["analysis"]["status"] == "refused" and events[0]["analysis"]["evidence"] == []
        assert not next(flow.root.glob("*/tools.jsonl")).read_text()
    else:
        assert [event.get("status") for event in events] == ["started", "failed", 502]
        assert "after 3 attempts" in events[-1]["message"]
        assert "Simulated Jira timeout" not in response.text
    assert transport.call_count == attempts
    assert all(call.args[0].method == "GET" for call in transport.call_args_list)
    flow.settings.assert_not_called()
    flow.factory.assert_not_called()


def test_demo_requires_access_to_the_selected_project(flow):
    url = "/analyze-jira/demo/timeout"
    assert flow.http.post(url, json=BODY).status_code == 401
    flow.gate.side_effect = PermissionError("Private detail")
    assert flow.http.post(url, json=BODY, headers=HEADERS).status_code == 403
    flow.analyze.assert_not_called()
    flow.settings.assert_not_called()


def test_stream_reports_safe_errors_after_starting(flow):
    flow.analyze.side_effect = RuntimeError("dummy-secret")
    response = flow.http.post("/analyze-jira/stream", json=BODY, headers=HEADERS)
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

        response = await api.stream_jira((api.JiraRequest.model_validate(BODY), Mock()))
        with pytest.raises(OSError):
            await asyncio.wait_for(response.stream_response(disconnected), timeout=5)

    asyncio.run(run())
    flow.provider.close.assert_awaited_once()
    flow.jira.close.assert_called_once()


def test_disabled_calls_never_construct_a_provider_or_jira(flow):
    flow.settings.return_value["WEEK5_ENABLE_MODEL_CALLS"] = "0"
    response = flow.http.post("/analyze-jira", json=BODY, headers=HEADERS)
    assert response.status_code == 503
    flow.factory.assert_not_called()
    flow.jira_factory.assert_not_called()


def test_jira_setup_failure_still_closes_model_client(flow):
    flow.jira_factory.side_effect = RuntimeError("private setup error")
    response = flow.http.post("/analyze-jira", json=BODY, headers=HEADERS)
    assert response.status_code == 503 and "private" not in response.text
    flow.provider.close.assert_awaited_once()
    flow.analyze.assert_not_called()
    assert list(flow.root.glob("*/cost_summary.json"))


def test_model_setup_failure_still_finalizes_logs(flow):
    flow.factory.side_effect = RuntimeError("private credentials")
    response = flow.http.post("/analyze-jira", json=BODY, headers=HEADERS)
    assert response.status_code == 503 and "private" not in response.text
    flow.jira_factory.assert_not_called()
    flow.analyze.assert_not_called()
    assert list(flow.root.glob("*/cost_summary.json"))


@pytest.mark.parametrize("updates", [{"user_id": "admin"}, {"project_id": "../BETA"},
    {"question": " "}, {"as_of": "2026-99-99"}, {"as_of": "20261208"}, {"question": "x " * 600}])
def test_route_rejects_spoofed_identity_and_invalid_input_before_provider(flow, updates):
    response = flow.http.post("/analyze-jira", json={**BODY, **updates}, headers=HEADERS)
    assert response.status_code == 422
    flow.factory.assert_not_called()


@pytest.mark.parametrize("error,status", [(PermissionError("secret"), 403),
    (JiraNotFound("secret"), 404), (JiraUnavailable("secret"), 502),
    (agent.AgentFailure("secret"), 502), (agent.BudgetExceeded("secret"), 503),
    (RuntimeError("dummy-secret"), 503)])
def test_upstream_and_provider_errors_are_safe_and_close_both_clients(flow, error, status):
    flow.analyze.side_effect = error
    response = flow.http.post("/analyze-jira", json=BODY, headers=HEADERS)
    assert response.status_code == status
    assert "secret" not in response.text and "evidence" not in response.json()
    flow.provider.close.assert_awaited_once()
    flow.jira.close.assert_called_once()


def test_final_revocation_prevents_returning_results(flow):
    flow.authenticate.side_effect = ["linh", PermissionError("Revoked")]
    response = flow.http.post("/analyze-jira", json=BODY, headers=HEADERS)
    assert response.status_code == 401 and "evidence" not in response.json()


def test_cost_log_failure_precedes_client_creation(flow, monkeypatch):
    monkeypatch.setattr(costs, "CostLog", Mock(side_effect=costs.CostLoggingError("Unavailable")))
    assert flow.http.post("/analyze-jira", json=BODY, headers=HEADERS).status_code == 503
    flow.factory.assert_not_called()


def test_tools_recheck_the_actual_bearer_inside_long_request(flow):
    async def use_tool(question, service, **kwargs):
        service.authorize()
        return AnalysisResponse(project_id="ALPHA", as_of="2026-12-08", status="needs_input", evidence=[])
    flow.analyze.side_effect = use_tool
    assert flow.http.post("/analyze-jira", json=BODY, headers=HEADERS).status_code == 200
    assert flow.authenticate.call_count == 3 and flow.gate.call_count == 3


def test_unauthed_jira_route_rejects_before_settings(monkeypatch):
    configured = Mock()
    monkeypatch.setattr(settings, "load_settings", configured)
    with TestClient(api.app) as http:
        response = http.post("/analyze-jira", json=BODY)
    assert response.status_code == 401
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
