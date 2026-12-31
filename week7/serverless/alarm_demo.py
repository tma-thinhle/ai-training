"""Local operator buttons for testing the staging CloudWatch -> SNS path."""

import argparse
import json
import re
import secrets
from datetime import datetime, timezone
from pathlib import Path

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse


class AlarmDemo:
    def __init__(self, config, session=None):
        if not re.fullmatch(r"week7-demo-[a-z0-9-]{1,30}", config.get("stage", "")):
            raise ValueError("Use a week7-demo staging configuration.")
        self.config = config
        session = session or boto3.Session(region_name=config["region"])
        options = Config(connect_timeout=3, read_timeout=8, retries={"total_max_attempts": 1})
        self.cfn = session.client("cloudformation", config=options)
        self.cw = session.client("cloudwatch", config=options)
        self.sns = session.client("sns", config=options)
        self.sts = session.client("sts", config=options)
        self.resources = None

    def resolve(self):
        if self.resources:
            return self.resources
        if self.sts.get_caller_identity()["Account"] != self.config["account"]:
            raise ValueError("AWS credentials do not match the configured account.")
        resources = {}
        for key in ("QueueAlarm", "Alerts"):
            resources[key] = self.cfn.describe_stack_resource(
                StackName=self.config["stage"], LogicalResourceId=key,
            )["StackResourceDetail"]["PhysicalResourceId"]
        self.resources = resources
        return resources

    def alarm(self):
        resources = self.resolve()
        alarms = self.cw.describe_alarms(AlarmNames=[resources["QueueAlarm"]])["MetricAlarms"]
        if len(alarms) != 1:
            raise ValueError("Queue metric alarm was not found.")
        return alarms[0]

    def status(self):
        alarm = self.alarm()
        topic = self.resolve()["Alerts"]
        subscriptions = []
        args = {"TopicArn": topic}
        while True:
            page = self.sns.list_subscriptions_by_topic(**args)
            subscriptions.extend(page["Subscriptions"])
            if not page.get("NextToken"):
                break
            args["NextToken"] = page["NextToken"]
        history = self.cw.describe_alarm_history(
            AlarmName=alarm["AlarmName"], MaxRecords=15, ScanBy="TimestampDescending",
        )["AlarmHistoryItems"]
        return {
            "stage": self.config["stage"], "region": self.config["region"],
            "alarm_name": alarm["AlarmName"], "state": alarm["StateValue"],
            "reason": alarm.get("StateReason", ""), "topic": topic,
            "actions_enabled": alarm.get("ActionsEnabled", False),
            "alarm_routes_to_sns": topic in alarm.get("AlarmActions", []),
            "ok_routes_to_sns": topic in alarm.get("OKActions", []),
            "confirmed_subscriptions": sum(
                row["SubscriptionArn"].startswith("arn:") for row in subscriptions
            ),
            "pending_subscriptions": sum(
                row["SubscriptionArn"] == "PendingConfirmation" for row in subscriptions
            ),
            "history": [{"time": row["Timestamp"].isoformat(), "type": row["HistoryItemType"],
                         "summary": row["HistorySummary"]} for row in history],
        }

    def set_state(self, state):
        if state not in {"ALARM", "OK"}:
            raise ValueError("Choose ALARM or OK.")
        alarm = self.alarm()
        action_key = "AlarmActions" if state == "ALARM" else "OKActions"
        topic = self.resolve()["Alerts"]
        if not alarm.get("ActionsEnabled") or topic not in alarm.get(action_key, []):
            raise ValueError("Alarm actions are disabled or the stack SNS topic is not configured for this state.")
        if any(action != topic for action in alarm.get(action_key, [])):
            raise ValueError("This demo only supports alarm actions targeting the stack SNS topic.")
        if alarm["StateValue"] == state:
            return {"changed": False, "requested_state": state,
                    "message": f"Alarm is already {state}; no transition requested. Switch to the other state first."}
        stamp = datetime.now(timezone.utc).isoformat()
        self.cw.set_alarm_state(
            AlarmName=alarm["AlarmName"], StateValue=state,
            StateReason=f"MANUAL DEMO {stamp}: test CloudWatch -> SNS only; not a queue failure.",
        )
        return {"changed": True, "requested_state": state,
                "message": f"AWS accepted manual {state}. Check alarm action history and the subscribed inbox; email delivery is not confirmed here."}


def create_app(operator):
    app = FastAPI(title="Local alarm demo", docs_url=None, redoc_url=None, openapi_url=None)
    token = secrets.token_urlsafe(32)

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        if request.url.hostname != "127.0.0.1":
            return JSONResponse({"detail": "Use 127.0.0.1."}, 403)
        if request.method == "POST":
            if request.headers.get("origin") != str(request.base_url).rstrip("/"):
                return JSONResponse({"detail": "Use the local demo page."}, 403)
            if not secrets.compare_digest(request.headers.get("x-demo-token", ""), token):
                return JSONResponse({"detail": "Reload the local demo page."}, 403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Frame-Options"] = "DENY"
        return response

    @app.exception_handler(BotoCoreError)
    @app.exception_handler(ClientError)
    async def aws_error(request, error):
        code = error.response["Error"]["Code"] if isinstance(error, ClientError) else type(error).__name__
        return JSONResponse({"detail": f"AWS request failed: {code}. Check credentials and operator permissions."}, 502)

    @app.exception_handler(ValueError)
    async def invalid(request, error):
        return JSONResponse({"detail": str(error)}, 409)

    @app.get("/", response_class=HTMLResponse)
    def page():
        return Path(__file__).with_suffix(".html").read_text(encoding="utf-8").replace(
            "__DEMO_TOKEN__", json.dumps(token),
        )

    @app.get("/api/status")
    def status():
        return operator.status()

    @app.post("/api/state/{state}")
    def change(state: str):
        if state not in {"ALARM", "OK"}:
            raise HTTPException(422, "Choose ALARM or OK.")
        return operator.set_state(state)

    return app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path(__file__).parents[1] / ".runtime/week7-demo-serverless.lambda.json")
    parser.add_argument("--port", type=int, default=8008)
    parser.add_argument("--profile", help="AWS operator profile (for example the stack account's SSO profile)")
    args = parser.parse_args()
    config = json.loads(args.config.read_text(encoding="utf-8-sig"))
    operator = AlarmDemo(config, boto3.Session(profile_name=args.profile, region_name=config["region"]))
    import uvicorn

    print(f"Open http://127.0.0.1:{args.port} - no AWS state changes until you click a test button.")
    uvicorn.run(create_app(operator), host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
