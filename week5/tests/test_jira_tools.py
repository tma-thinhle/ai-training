from datetime import date
import json
from unittest.mock import Mock

import httpx
import pytest
from pydantic import ValidationError

from app.mock_jira import issue_summary
from week5.jira.analysis import issue_finding
from week5.evaluation.run import mock_transport
from week5.jira import client as jira
from week5.jira.client import JiraClient, JiraNotFound, JiraRateLimited, JiraUnavailable
from week5.jira.models import Issue
from week5.jira.tools import ToolLimitError, TraceError


@pytest.mark.parametrize("tool,args,ref", [
    ("get_project_info", {"project_key": "ALPHA"}, "project:ALPHA"),
    ("get_sprint_issues", {"project_key": "ALPHA", "sprint_id": 12}, "sprint:ALPHA:12"),
    ("get_issue_details", {"issue_key": "ALPHA-103"}, "issue:ALPHA-103"),
])
def test_tools_use_exact_ids_and_record_validated_source_evidence(service, tool, args, ref):
    result = service.invoke(tool, args)
    assert result["evidence_ref"] == ref
    assert service.evidence[ref] == result
    assert service.authorize.call_count == 2
    assert len(service.requests) == 1
    assert service.requests[0].method == "GET"
    assert service.requests[0].headers["X-Allowed-Project"] == "ALPHA"
    row = json.loads(service.trace.path.read_text())
    assert row["tool"] == tool and row["arguments"] == args and row["status"] == "succeeded"


@pytest.mark.parametrize("tool,args", [
    ("get_project_info", {"project_key": "BETA"}),
    ("get_sprint_issues", {"project_key": "BETA", "sprint_id": 12}),
    ("get_issue_details", {"issue_key": "GAMMA-103"}),
])
def test_foreign_tool_calls_never_reach_jira(service, tool, args):
    with pytest.raises(PermissionError):
        service.invoke(tool, args)
    assert service.requests == [] and service.evidence == {}
    row = json.loads(service.trace.path.read_text())
    assert row["status"] == "denied" and row["issue_keys"] == []


def test_a_failed_tool_stops_later_tools_even_in_the_same_sdk_batch(service):
    with pytest.raises(PermissionError):
        service.invoke("get_issue_details", {"issue_key": "BETA-103"})
    with pytest.raises(PermissionError):
        service.invoke("get_project_info", {"project_key": "ALPHA"})
    assert service.requests == [] and service.evidence == {}


@pytest.mark.parametrize("tool,args", [
    ("get_project_info", {"project_key": "ALPHA", "user_id": "admin"}),
    ("get_project_info", {"project_key": "../BETA"}),
    ("get_sprint_issues", {"project_key": "ALPHA", "sprint_id": "12"}),
    ("get_sprint_issues", {"project_key": "ALPHA", "sprint_id": True}),
    ("get_sprint_issues", {"project_key": "ALPHA", "sprint_id": 0}),
    ("get_issue_details", {"issue_key": "ALPHA-103/../../BETA"}),
    ("get_issue_details", {}),
    ("update_issue", {"issue_key": "ALPHA-103", "secret": "dummy-secret"}),
])
def test_invalid_or_write_tools_are_rejected_without_network_or_sensitive_trace(service, tool, args):
    with pytest.raises((ValueError, ValidationError)):
        service.invoke(tool, args)
    assert service.requests == [] and service.evidence == {}
    assert "dummy-secret" not in service.trace.path.read_text()


@pytest.mark.parametrize("raw", ['{"project_key":"ALPHA","project_key":"BETA"}',
    '{"project_key":"dummy-secret"', 'x' * 4097])
def test_invalid_json_is_traced_without_retaining_raw_content(service, raw):
    with pytest.raises(ValueError):
        service.invoke_json("get_project_info", raw)
    assert service.requests == [] and "dummy-secret" not in service.trace.path.read_text()
    assert json.loads(service.trace.path.read_text())["error_type"] == "InvalidArguments"


def test_revoked_membership_before_tool_blocks_read(service):
    service.authorize.side_effect = PermissionError("Denied")
    with pytest.raises(PermissionError):
        service.invoke("get_project_info", {"project_key": "ALPHA"})
    assert service.requests == []


def test_revoked_membership_after_read_discards_data_and_keys(service):
    service.authorize.side_effect = [None, PermissionError("Denied")]
    with pytest.raises(PermissionError):
        service.invoke("get_sprint_issues", {"project_key": "ALPHA", "sprint_id": 12})
    assert len(service.requests) == 1 and service.evidence == {}
    assert json.loads(service.trace.path.read_text())["issue_keys"] == []


def test_trace_failure_stops_work(service):
    service.trace.append = Mock(side_effect=TraceError("Unavailable"))
    with pytest.raises(TraceError):
        service.invoke("get_project_info", {"project_key": "ALPHA"})
    assert isinstance(service.failure, TraceError)
    with pytest.raises(TraceError):
        service.get_issue_details("ALPHA-103")
    assert len(service.requests) == 1


def test_tool_limit_bounds_repeated_work(service):
    service.max_calls = 1
    service.invoke("get_project_info", {"project_key": "ALPHA"})
    with pytest.raises(ToolLimitError):
        service.invoke("get_project_info", {"project_key": "ALPHA"})
    assert len(service.requests) == 1


@pytest.mark.parametrize("status,blocker,due,expected", [
    ("Done", "old blocker", "2026-01-01", (False, False)),
    ("In Progress", None, "2026-12-08", (False, False)),
    ("In Review", None, "2026-12-07", (True, False)),
    ("To Do", "Dependency unavailable", None, (False, True)),
    ("Blocked", None, "2026-12-09", (False, True)),
    ("In Progress", " ", "2026-12-07", (True, False)),
])
def test_overdue_and_blocker_boundaries(issues, status, blocker, due, expected):
    raw = {**issues[0], "status": status, "blocker": blocker, "due_date": due}
    result = issue_finding(Issue.model_validate(raw), date(2026, 12, 8))
    assert (result["overdue"], result["blocked"]) == expected
    assert {k: result[k] for k in raw} == raw


def test_empty_sprint_is_evidence_of_empty_result_not_missing_project(service):
    result = service.invoke("get_sprint_issues", {"project_key": "ALPHA", "sprint_id": 999})
    assert result["data"]["issues"] == []
    assert result["data"]["summary"] == "0 overdue; 0 blocked."


@pytest.mark.parametrize("kind", ["timeout", "429", "503"])
def test_jira_failures_have_three_attempts_and_two_small_waits(kind):
    calls, sleeps = [], Mock()
    def handle(request):
        calls.append(request)
        if kind == "timeout":
            raise httpx.ReadTimeout("private-url-and-credentials")
        return httpx.Response(int(kind))
    client = JiraClient(transport=httpx.MockTransport(handle), sleep=sleeps)
    try:
        with pytest.raises(JiraUnavailable) as caught:
            client.get_project_info("ALPHA")
        assert len(calls) == 3 and sleeps.call_count == 2
        assert sum(call.args[0] for call in sleeps.call_args_list) < 1
        assert "private" not in str(caught.value)
    finally:
        client.close()


@pytest.mark.parametrize("method,args", [
    ("get_project_info", ("ALPHA",)),
    ("get_sprint_issues", ("ALPHA", 12)),
    ("get_issue_details", ("ALPHA-2001", "ALPHA")),
    ("export_sprint_csv", ("ALPHA", 12, 1000)),
])
def test_all_jira_reads_retry_after_rate_limit(method, args):
    mock_http, transport = mock_transport()
    calls = []
    waits, retry = Mock(), Mock()

    def respond(request):
        calls.append(request.url)
        if len(calls) == 1:
            return httpx.Response(429, headers={"Retry-After": "1"})
        return transport.handle_request(request)

    with mock_http:
        client = JiraClient(transport=httpx.MockTransport(respond), sleep=waits, on_retry=retry, dataset="large")
        try:
            assert getattr(client, method)(*args)
        finally:
            client.close()
    assert len(calls) == 2 and calls[0] == calls[1]
    waits.assert_called_once_with(1)
    retry.assert_called_once_with(1, 1, "rate_limit")


def test_retry_after_http_date(monkeypatch):
    from datetime import datetime, timezone

    clock = Mock()
    clock.now.return_value = datetime(2026, 12, 17, 8, 0, 0, 250_000, tzinfo=timezone.utc)
    monkeypatch.setattr(jira, "datetime", clock)
    assert jira.retry_after_seconds("Thu, 17 Dec 2026 08:00:02 GMT") == 2
    assert jira.retry_after_seconds("Thu, 17 Dec 2026 07:59:59 GMT") == 0
    assert jira.retry_after_seconds("bad header") is None


@pytest.mark.parametrize("header, attempts, waits", [("30", 1, []), ("3", 2, [3]), ("1", 3, [1, 1])])
def test_rate_limit_stops_when_wait_or_attempt_budget_is_exhausted(header, attempts, waits):
    handle = Mock(return_value=httpx.Response(429, headers={"Retry-After": header}))
    sleep = Mock()
    client = JiraClient(transport=httpx.MockTransport(handle), sleep=sleep)
    try:
        with pytest.raises(JiraRateLimited) as caught:
            client.get_project_info("ALPHA")
        assert caught.value.retry_after == int(header) and handle.call_count == caught.value.attempts == attempts
        assert [call.args[0] for call in sleep.call_args_list] == waits
    finally:
        client.close()


@pytest.mark.parametrize("status,error", [(403, PermissionError), (404, JiraNotFound),
                                          (302, JiraUnavailable), (500, JiraUnavailable)])
def test_permanent_failures_and_redirects_do_not_retry(status, error):
    handle = Mock(return_value=httpx.Response(status, headers={"Location": "https://other.test/"}))
    client = JiraClient(transport=httpx.MockTransport(handle), sleep=Mock())
    try:
        with pytest.raises(error):
            client.get_project_info("ALPHA")
        assert handle.call_count == 1
    finally:
        client.close()


@pytest.mark.parametrize("change", ["foreign", "duplicate", "wrong_sprint", "invalid_date", "wrong_key", "oversized"])
def test_untrusted_upstream_data_cannot_supply_foreign_or_invalid_evidence(issues, change):
    rows = [dict(issues[0])]
    if change == "foreign": rows[0]["project_id"] = "BETA"
    if change == "duplicate": rows *= 2
    if change == "wrong_sprint": rows[0]["sprint_id"] = 13
    if change == "invalid_date": rows[0]["due_date"] = "not-a-date"
    if change == "wrong_key": rows[0]["issue_key"] = "BETA-101"
    content = b"x" * 256001 if change == "oversized" else json.dumps(
        {"total": len(rows), "issues": [issue_summary(row) for row in rows]}).encode()
    client = JiraClient(transport=httpx.MockTransport(lambda _: httpx.Response(200, content=content)))
    try:
        with pytest.raises(JiraUnavailable):
            client.get_sprint_issues("ALPHA", 12)
    finally:
        client.close()


@pytest.mark.parametrize("url", ["http://remote.example", "https://user:password@host/", "https://host/path", "https://host/?token=x"])
def test_jira_origin_rejects_credentials_and_unencrypted_remote_hosts(url):
    with pytest.raises(ValueError):
        JiraClient(url)
