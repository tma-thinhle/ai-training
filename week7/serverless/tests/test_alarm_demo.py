"""Exercise manual alarm controls without AWS credentials or notifications."""

import re
from datetime import datetime, timezone
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from week7.serverless.alarm_demo import AlarmDemo, create_app


@pytest.fixture
def operator():
    session = Mock()
    clients = {name: Mock() for name in ("cloudformation", "cloudwatch", "sns", "sts")}
    session.client.side_effect = lambda name, **kwargs: clients[name]
    clients["sts"].get_caller_identity.return_value = {"Account": "123456789012"}
    topic = "arn:aws:sns:us-east-1:123456789012:demo-alerts"
    clients["cloudformation"].describe_stack_resource.side_effect = lambda **kwargs: {
        "StackResourceDetail": {"PhysicalResourceId": "demo-queue-alarm" if kwargs["LogicalResourceId"] == "QueueAlarm" else topic}
    }
    clients["cloudwatch"].describe_alarms.return_value = {"MetricAlarms": [{
        "AlarmName": "demo-queue-alarm", "StateValue": "OK", "ActionsEnabled": True,
        "AlarmActions": [topic], "OKActions": [topic],
    }]}
    clients["cloudwatch"].describe_alarm_history.return_value = {"AlarmHistoryItems": [{
        "Timestamp": datetime(2026, 1, 1, tzinfo=timezone.utc),
        "HistoryItemType": "Action", "HistorySummary": "SNS action executed",
    }]}
    clients["sns"].list_subscriptions_by_topic.return_value = {"Subscriptions": [
        {"SubscriptionArn": topic + ":subscription"}, {"SubscriptionArn": "PendingConfirmation"},
    ]}
    return AlarmDemo({"stage": "week7-demo-test", "region": "us-east-1", "account": "123456789012"}, session)


def test_alarm_change_uses_cloudwatch_not_direct_sns(operator):
    result = operator.set_state("ALARM")
    assert result["changed"] is True
    args = operator.cw.set_alarm_state.call_args.kwargs
    assert args["AlarmName"] == "demo-queue-alarm"
    assert args["StateValue"] == "ALARM"
    assert "MANUAL DEMO" in args["StateReason"]
    operator.sns.publish.assert_not_called()
    assert operator.set_state("OK")["changed"] is False
    assert operator.cw.set_alarm_state.call_count == 1


@pytest.mark.parametrize("change", ["disabled", "other-action", "missing-topic"])
def test_alarm_change_requires_existing_sns_actions(operator, change):
    alarm = operator.alarm()
    if change == "disabled":
        alarm["ActionsEnabled"] = False
    elif change == "other-action":
        alarm["AlarmActions"].append("arn:aws:autoscaling:us-east-1:123456789012:policy:test")
    else:
        alarm["AlarmActions"] = []
    with pytest.raises(ValueError):
        operator.set_state("ALARM")
    operator.cw.set_alarm_state.assert_not_called()


def test_account_mismatch_prevents_aws_mutation(operator):
    operator.sts.get_caller_identity.return_value = {"Account": "000000000000"}
    with pytest.raises(ValueError, match="account"):
        operator.set_state("ALARM")
    operator.cfn.describe_stack_resource.assert_not_called()
    operator.cw.set_alarm_state.assert_not_called()


def test_status_counts_subscriptions_and_shows_history(operator):
    status = operator.status()
    assert status["confirmed_subscriptions"] == 1
    assert status["pending_subscriptions"] == 1
    assert status["history"][0]["type"] == "Action"
    assert status["alarm_routes_to_sns"] is True
    operator.cw.set_alarm_state.assert_not_called()


def test_local_page_rejects_cross_origin_and_requires_token(operator):
    with TestClient(create_app(operator), base_url="http://127.0.0.1:8008") as client:
        page = client.get("/")
        token = re.search(r'const token = "([^"]+)";', page.text)[1]
        assert "Kích hoạt ALARM" in page.text
        assert client.get("/api/status").status_code == 200
        path = "/api/state/ALARM"
        assert client.post(path).status_code == 403
        assert client.post(path, headers={"Origin": "https://foreign.example", "X-Demo-Token": token}).status_code == 403
        assert client.get("/api/status", headers={"Host": "foreign.example"}).status_code == 403
        operator.cw.set_alarm_state.assert_not_called()
        headers = {"Origin": "http://127.0.0.1:8008", "X-Demo-Token": token}
        assert client.post("/api/state/INSUFFICIENT_DATA", headers=headers).status_code == 422
        assert client.post(path, headers=headers).json()["changed"] is True
        assert client.post(path, headers=headers).headers["cache-control"] == "no-store"
