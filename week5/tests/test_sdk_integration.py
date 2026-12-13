"""Opt-in-by-installation SDK check with a local fake model, never a paid client."""

import asyncio
import json
from unittest.mock import Mock

import pytest
import httpx
from openai import AsyncOpenAI

sdk = pytest.importorskip("agents", reason="Pinned SDK unavailable; dependency integration unverified.")

from agents.items import ModelResponse
from agents.usage import Usage
from openai.types.responses import ResponseFunctionToolCall, ResponseOutputMessage, ResponseOutputText

from week5.infra import costs
from week5.jira import agent, runtime


def test_real_sdk_runs_a_tool_then_validates_and_meters_the_final_decision(service, tmp_path, monkeypatch):
    class FakeModel(sdk.Model):
        def __init__(self):
            self.calls = 0

        async def get_response(self, **kwargs):
            self.calls += 1
            if self.calls == 1:
                output = [ResponseFunctionToolCall(type="function_call", id="fc_1", call_id="call_1",
                    name="get_sprint_issues", arguments='{"project_key":"ALPHA","sprint_id":12}', status="completed")]
            else:
                output = [ResponseOutputMessage(type="message", id="msg_1", role="assistant", status="completed",
                    content=[ResponseOutputText(type="output_text", annotations=[], logprobs=[], text=json.dumps(
                        {"status":"answered", "evidence_refs":["sprint:ALPHA:12"]}))])]
            return ModelResponse(output=output, usage=Usage(requests=1, input_tokens=100, output_tokens=40,
                                                            total_tokens=140), response_id=f"resp_{self.calls}")

        async def stream_response(self, **kwargs):
            raise AssertionError("No streaming")
            yield

    model = FakeModel()
    from agents.models import openai_responses
    monkeypatch.setattr(openai_responses, "OpenAIResponsesModel", lambda **kwargs: model)
    with costs.CostLog(tmp_path / "sdk-costs", evidence_kind="mocked") as log:
        result = asyncio.run(agent.analyze("Analyze sprint 12", service, model_client=Mock(), model="gpt-6-luna",
            log=log, budget=runtime.CallBudget(4, 16000, 4096), reference_id="sdk-test"))
    assert result.status == "answered" and result.evidence[0]["data"]["sprint_id"] == 12
    assert model.calls == 2 and costs.summarize(log.directory)["requests"] == 2


def scripted_response(output, number):
    return {"id": f"resp_{number}", "object": "response", "created_at": 0,
        "status": "completed", "model": "gpt-6-luna", "output": output,
        "parallel_tool_calls": False, "tool_choice": "auto", "tools": [],
        "usage": {"input_tokens": 100, "output_tokens": 40, "total_tokens": 140,
            "input_tokens_details": {"cached_tokens": 0, "cache_write_tokens": 0},
            "output_tokens_details": {"reasoning_tokens": 0}}}


def test_real_sdk_and_openai_client_round_trip_over_local_fake_http(service, tmp_path):
    requests = []

    def handle(request):
        payload = json.loads(request.content)
        requests.append(payload)
        assert payload["model"] == "gpt-6-luna" and payload["store"] is False
        assert payload["service_tier"] == "default" and payload["max_output_tokens"] == 1024
        assert payload["parallel_tool_calls"] is False
        assert {tool["name"] for tool in payload["tools"]} == {
            "get_sprint_issues", "get_project_info", "get_issue_details"}
        if len(requests) == 1:
            output = [{"type": "function_call", "id": "fc_1", "call_id": "call_1",
                "name": "get_sprint_issues", "arguments": '{"project_key":"ALPHA","sprint_id":12}',
                "status": "completed"}]
        else:
            tool_output = next(item for item in payload["input"] if item.get("type") == "function_call_output")
            assert json.loads(tool_output["output"])["evidence_ref"] == "sprint:ALPHA:12"
            output = [{"type": "message", "id": "msg_1", "role": "assistant", "status": "completed",
                "content": [{"type": "output_text", "annotations": [], "logprobs": [],
                    "text": '{"status":"answered","evidence_refs":["sprint:ALPHA:12"]}'}]}]
        return httpx.Response(200, json=scripted_response(output, len(requests)))

    async def execute(log):
        async with AsyncOpenAI(api_key="public-dummy-key", max_retries=0,
                http_client=httpx.AsyncClient(transport=httpx.MockTransport(handle))) as client:
            return await agent.analyze("Analyze sprint 12", service, model_client=client, model="gpt-6-luna",
                log=log, budget=runtime.CallBudget(4, 16000, 4096), reference_id="fake-http")

    with costs.CostLog(tmp_path / "fake-http", evidence_kind="mocked") as log:
        result = asyncio.run(execute(log))
    assert len(requests) == 2 and result.status == "answered"
    assert result.evidence[0]["data"]["sprint_id"] == 12
    assert costs.summarize(log.directory)["requests"] == 2


def test_real_sdk_aborts_foreign_tool_before_jira_and_another_model_turn(service, tmp_path):
    requests = []

    def handle(request):
        requests.append(request)
        assert len(requests) == 1, "Denied tools must stop later provider turns."
        return httpx.Response(200, json=scripted_response([{"type": "function_call", "id": "fc_bad",
            "call_id": "call_bad", "name": "get_issue_details", "arguments": '{"issue_key":"BETA-103"}',
            "status": "completed"}], 1))

    async def execute(log):
        async with AsyncOpenAI(api_key="public-dummy-key", max_retries=0,
                http_client=httpx.AsyncClient(transport=httpx.MockTransport(handle))) as client:
            return await agent.analyze("Analyze ALPHA", service, model_client=client, model="gpt-6-luna",
                log=log, budget=runtime.CallBudget(4, 16000, 4096), reference_id="foreign-tool")

    with costs.CostLog(tmp_path / "denied-http", evidence_kind="mocked") as log:
        with pytest.raises(PermissionError):
            asyncio.run(execute(log))
    assert len(requests) == 1 and service.requests == [] and service.evidence == {}
    assert json.loads(service.trace.path.read_text())["status"] == "denied"
