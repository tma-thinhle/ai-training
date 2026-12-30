import json
import os
from datetime import UTC, datetime

import boto3

from .ddb import database


def sample(db):
    waiting = db.query("QUEUE", "WAIT#", limit=1)
    running = db.query("QUEUE", "LEASE#", limit=1)
    now = datetime.now(UTC)
    oldest = waiting[0] if waiting else None
    seconds = (now - datetime.fromisoformat(oldest["created"])).total_seconds() if oldest else 0
    overdue = bool(running and running[0]["expires"] < int(now.timestamp()))
    return {"oldest_job": oldest["job_id"] if oldest else None, "wait_seconds": max(0, seconds),
            "expired_claim": running[0]["job_id"] if overdue else None}


def handler(event, context):
    data = sample(database())
    print(json.dumps(data))
    cloudwatch = boto3.client("cloudwatch")
    cloudwatch.put_metric_data(
        Namespace="Week7/Serverless",
        MetricData=[{
            "MetricName": metric, "Value": value,
            "Dimensions": [{"Name": "Stack", "Value": os.environ["WEEK7_STACK"]}],
        } for metric, value in (("OldestQueuedSeconds", data["wait_seconds"]),
                               ("ExpiredClaim", int(bool(data["expired_claim"]))))],
    )
    return data
