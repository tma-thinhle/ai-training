"""Verify and update a provisioned staging stack from GitHub or a trusted shell."""

import argparse
import json
import os
import re
import ssl
import time
from getpass import getpass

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

    with httpx.Client(base_url=config["url"], timeout=12, verify=ssl.create_default_context(), trust_env=False) as client:
        result = check(client, password("requester"), password("reviewer"), wait_seconds=240, expected_release=commit)
    print(f"Staging release workflow passed for job {result}.", flush=True)


def verify_live(config, commit, requester, reviewer):
    author, approver = getpass("Live requester password: "), getpass("Live PM password: ")
    with httpx.Client(base_url=config["url"], timeout=12, verify=ssl.create_default_context(), trust_env=False) as client:
        for project in ("ALPHA", "BETA", "GAMMA"):
            result = check(client, author, approver, wait_seconds=240, expected_release=commit, project=project,
                           sprint=12, requester_actor=requester, reviewer_actor=reviewer)
            print(f"{project} live workflow passed for job {result}.", flush=True)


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


def worker_source(lambdas, config, enabled):
    source = config["worker_source"]
    expected = "Enabled" if enabled else "Disabled"
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        state = lambdas.get_event_source_mapping(UUID=source)["State"]
        if state == expected:
            print(f"Worker source state: {state}")
            return
        if state in {"Enabled", "Disabled"}:
            lambdas.update_event_source_mapping(UUID=source, Enabled=enabled)
        time.sleep(2)
    raise ValueError(f"Worker source did not become {expected}.")


def dispatch(lambdas, config, action, job_id=None):
    payload = {"action": action}
    if job_id:
        payload["job_id"] = job_id
    reply = lambdas.invoke(FunctionName=config["stage"] + "-monitor", Payload=json.dumps(payload).encode())
    body = json.load(reply["Payload"])
    if "FunctionError" in reply:
        raise ValueError("Dispatcher action failed. Check its CloudWatch log.")
    print(json.dumps(body))


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("action", choices=("seed", "verify", "verify-live", "deploy", "pause-worker", "resume-worker",
                                        "replay-queued", "interrupt-report"))
    cli.add_argument("--image")
    cli.add_argument("--commit")
    cli.add_argument("--job-id")
    cli.add_argument("--requester")
    cli.add_argument("--reviewer")
    args = cli.parse_args()
    config = json.loads(os.environ["WEEK7_LAMBDA_CONFIG"])
    lambdas = boto3.client("lambda", region_name=config["region"], config=Config(read_timeout=125, connect_timeout=5))
    if args.action == "deploy":
        if not config.get("worker_source"):
            raise ValueError("Provision the SQS stack and refresh WEEK7_LAMBDA_CONFIG before an image-only deploy.")
        deploy(lambdas, config, args.image, args.commit)
    elif args.action == "seed":
        seed(lambdas, config["stage"])
    elif args.action == "verify":
        verify(config, args.commit)
    elif args.action == "verify-live":
        if not args.requester or not args.reviewer or args.requester == args.reviewer:
            cli.error("verify-live requires distinct --requester and --reviewer accounts")
        verify_live(config, args.commit, args.requester, args.reviewer)
    elif args.action in {"pause-worker", "resume-worker"}:
        worker_source(lambdas, config, args.action == "resume-worker")
    elif args.action == "replay-queued":
        dispatch(lambdas, config, "replay")
    elif not args.job_id:
        cli.error("interrupt-report requires --job-id")
    else:
        dispatch(lambdas, config, "interrupt", args.job_id)


if __name__ == "__main__":
    try:
        main()
    except ValueError as error:
        raise SystemExit(str(error)) from None
