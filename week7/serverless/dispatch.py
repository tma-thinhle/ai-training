"""Relay durable report requests to SQS and finalize dead-lettered jobs."""

import json
import logging
import os
from time import time
from uuid import UUID

import boto3

from week7.release_fixture import PROJECT, REQUESTER
from week7.settings import settings

from .ddb import database, decode
from .reports import Reports


def read_message(record):
    message = json.loads(record["body"])
    job_id, marker = message["job_id"], message["delivery"]
    if str(UUID(job_id)) != job_id or not marker.startswith("WAIT#") or not marker.endswith("#" + job_id):
        raise ValueError("Invalid report delivery")
    return message


def publish(sqs, queue_url, marker):
    sqs.send_message(QueueUrl=queue_url, MessageBody=json.dumps({
        "job_id": marker["job_id"], "delivery": marker["sk"],
    }))


def handler(event, context):
    logging.getLogger().setLevel(logging.INFO)
    if "Records" in event:
        for record in event["Records"]:
            if record.get("eventSource") == "aws:sqs":
                message = read_message(record)
                cfg = settings()
                reports = Reports(database(), limit=cfg.max_queued or 25)
                if reports.deadletter(message["job_id"], message["delivery"]):
                    logging.error("ReportDeadLetter job=%s", message["job_id"])
            elif record.get("eventSource") == "aws:dynamodb" and record["eventName"] == "INSERT":
                row = decode(record["dynamodb"]["NewImage"])
                if row["pk"] == "QUEUE" and row["sk"].startswith("WAIT#"):
                    publish(boto3.client("sqs"), os.environ["WEEK7_REPORT_QUEUE"], row)
        return

    db = database()
    if event.get("action") == "replay":
        pending = db.query("QUEUE", "WAIT#")
        sqs = boto3.client("sqs")
        for row in pending:
            publish(sqs, os.environ["WEEK7_REPORT_QUEUE"], row)
        return {"replayed": len(pending)}
    if event.get("action") == "interrupt":
        job_id = str(UUID(event["job_id"]))
        job = db.get("JOB#" + job_id)
        if not job or (job["project_id"], job["requested_by"], job["status"], job["attempt"]) != (
            PROJECT, REQUESTER, "queued", 0
        ):
            raise ValueError("Only a new queued release-check job can be interrupted")
        db.replace("DRILL#" + job_id, "META", {"ttl": int(time()) + 86400})
        return {"job_id": job_id}
    raise ValueError("Unknown report dispatch action")
