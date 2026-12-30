"""Verify and update a provisioned staging stack from GitHub or a trusted shell."""

import argparse
import json
import os
import re
import time

import boto3
import httpx
from botocore.config import Config

from week7.release_check import check
from .reports import DATA_FORMAT

NAMES = ("jira", "seed", "monitor", "worker", "app")
IMAGE = re.compile(r"[0-9]{12}\.dkr\.ecr\.[a-z0-9-]+\.amazonaws\.com/[a-z0-9/_-]+@sha256:[a-f0-9]{64}")


def seed(lambdas, stage):
    deadline = time.monotonic() + 600
    while time.monotonic() < deadline:
        result = lambdas.invoke(FunctionName=f"{stage}-seed", Payload=b"{}")
        body = json.load(result["Payload"])
        if "FunctionError" in result or not body.get("seeded"):
            raise ValueError("Release fixture seeding failed. Check the seed function logs.")
        if body.get("vector_ready"):
            print("Native DynamoDB SearchVectors returned the approved release document.", flush=True)
            return
        time.sleep(10)
    raise ValueError("DynamoDB vector index did not become searchable in time.")


def verify(config, commit):
    manager = boto3.client("secretsmanager", region_name=config["region"])
    def password(name):
        return manager.get_secret_value(SecretId=config[name + "_secret"])["SecretString"]

    with httpx.Client(base_url=config["url"], timeout=12, trust_env=False) as client:
        result = check(client, password("requester"), password("reviewer"), wait_seconds=240, expected_release=commit)
    print(f"Staging release workflow passed for job {result}.", flush=True)


def update(lambdas, name, image):
    lambdas.update_function_code(FunctionName=name, ImageUri=image)
    lambdas.get_waiter("function_updated_v2").wait(FunctionName=name)
    if lambdas.get_function(FunctionName=name)["Code"]["ResolvedImageUri"] != image:
        raise ValueError(f"{name} does not run the selected digest.")


def deploy(lambdas, config, image, commit):
    if not IMAGE.fullmatch(image or "") or not re.fullmatch(r"[a-f0-9]{40}", commit or ""):
        raise ValueError("Provide an ECR image digest and full commit.")
    expected = f"{config['account']}.dkr.ecr.{config['region']}.amazonaws.com/{config['repository']}@"
    if not image.startswith(expected):
        raise ValueError("Image must belong to the staging account and repository.")
    names = [config["stage"] + "-" + service for service in NAMES]
    prior = {name: lambdas.get_function(FunctionName=name)["Code"]["ResolvedImageUri"] for name in names}
    try:
        endpoint = httpx.get(config["url"].rstrip("/") + "/readyz", timeout=10)
        baseline = endpoint.json() if endpoint.is_success else {}
    except (httpx.HTTPError, ValueError):
        baseline = {}
    same_format = (
        baseline.get("data_format") == DATA_FORMAT
        and re.fullmatch(r"[a-f0-9]{40}", baseline.get("release", ""))
        and len(set(prior.values())) == 1
    )
    changed = []
    try:
        for name in names:
            changed.append(name)
            update(lambdas, name, image)
        seed(lambdas, config["stage"])
        verify(config, commit)
    except Exception:
        if not same_format:
            raise ValueError("Deployment failed. Inspect persisted data before rolling forward or reverting.") from None
        try:
            for name in reversed(changed):
                update(lambdas, name, prior[name])
            verify(config, baseline["release"])
        except Exception:
            raise ValueError("Deployment failed and rollback could not be verified. Operator recovery required.") from None
        raise ValueError("Deployment failed. The previous compatible release was restored and verified.") from None


def worker_schedule(config, enabled):
    scheduler = boto3.client("scheduler", region_name=config["region"])
    name = config["stage"] + "-worker"
    before = scheduler.get_schedule(Name=name)
    fields = {key: value for key, value in before.items() if key in {
        "Name", "GroupName", "ScheduleExpression", "ScheduleExpressionTimezone",
        "FlexibleTimeWindow", "Target", "ActionAfterCompletion", "Description", "KmsKeyArn", "StartDate", "EndDate",
    }}
    scheduler.update_schedule(**fields, State="ENABLED" if enabled else "DISABLED")
    print(f"Worker schedule state: {scheduler.get_schedule(Name=name)['State']}")


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("action", choices=("seed", "verify", "deploy", "pause-worker", "resume-worker"))
    cli.add_argument("--image")
    cli.add_argument("--commit")
    args = cli.parse_args()
    config = json.loads(os.environ["WEEK7_LAMBDA_CONFIG"])
    lambdas = boto3.client("lambda", region_name=config["region"], config=Config(read_timeout=125, connect_timeout=5))
    if args.action == "deploy":
        deploy(lambdas, config, args.image, args.commit)
    elif args.action == "seed":
        seed(lambdas, config["stage"])
    elif args.action == "verify":
        verify(config, args.commit)
    else:
        worker_schedule(config, args.action == "resume-worker")


if __name__ == "__main__":
    try:
        main()
    except ValueError as error:
        raise SystemExit(str(error)) from None
