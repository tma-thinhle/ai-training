"""Seed release identities/documents and manage hosted Week 7 accounts."""

import argparse
import hashlib
import json
import logging
import os
import time
from datetime import date
from getpass import getpass

import boto3

from week7.documents.corpus import load_documents
from week7.documents.ingest import CHUNKING_VERSION, section_spans
from week7.release_fixture import DOCUMENT, PROJECT, REQUESTER, REVIEWER, vector

from . import accounts
from .ddb import database
from .retrieval import DIMENSIONS, NativeVectors

LOCAL_PASSWORDS = {"requester": "local-release-requester-password", "reviewer": "local-release-reviewer-password"}


def secret(name):
    return boto3.client("secretsmanager").get_secret_value(SecretId=name)["SecretString"]


def seed_document(db, document, embed):
    pk = f"DOC#{document['project_id']}#{document['doc_id']}"
    before = db.get(pk)
    checksum = hashlib.sha256(json.dumps([CHUNKING_VERSION, document], sort_keys=True).encode()).hexdigest()
    if before and before["hash"] == checksum:
        return
    generation = "CHUNK#" + checksum + "#"
    version = before["version"] + 1 if before else 1
    spans = list(section_spans(document["body"]))
    texts = [document["title"] + "\n" + document["body"][start:end] for start, end in spans]
    vectors = []
    for index in range(0, len(texts), 16):
        vectors.extend(embed(texts[index:index + 16]))
    for index, ((start, end), embedding) in enumerate(zip(spans, vectors, strict=True)):
        if len(embedding) != DIMENSIONS:
            raise ValueError("Unexpected embedding dimensions.")
        sk = f"{generation}{index:06d}"
        fields = {field: document[field] for field in ("doc_id", "project_id", "title", "source", "effective")}
        fields.update(
            version=version, chunk_id=f"{document['doc_id']}:v{version}:{index}", start_char=start, end_char=end,
            excerpt=document["body"][start:end], embedding=embedding, vector_project=document["project_id"],
            vector_approved=int(document["approved"]), vector_effective=date.fromisoformat(document["effective"]).toordinal(),
        )
        db.replace(pk, sk, fields, db.get(pk, sk))
    db.replace(pk, "META", {
        "approved": document["approved"], "project_id": document["project_id"], "effective": document["effective"],
        "hash": checksum, "version": version, "generation": generation,
    }, before)
    if before and before["generation"] != generation:
        for row in db.query(pk, before["generation"]):
            db.transact(db.delete(row))


def initialize(db, passwords):
    accounts.invite(db, REQUESTER, passwords["requester"], PROJECT, "member", seed=True)
    accounts.invite(db, REVIEWER, passwords["reviewer"], PROJECT, "pm", seed=True)
    seed_document(db, DOCUMENT, lambda texts: [vector() for _ in texts])
    seed_document(
        db, {**DOCUMENT, "doc_id": "RELEASECHECK-DISTRACTOR", "approved": False,
             "title": "Unapproved release handoff", "body": "# Release handoff\nThis note is not approved for citation."},
        lambda texts: [vector() for _ in texts],
    )


def handler(event, context):
    logging.getLogger().setLevel(logging.INFO)
    db = database()
    initialize(db, {
        "requester": secret(os.environ["WEEK7_REQUESTER_SECRET"]),
        "reviewer": secret(os.environ["WEEK7_REVIEWER_SECRET"]),
    })
    deadline = time.monotonic() + 80
    while time.monotonic() < deadline:
        try:
            keys = NativeVectors(db).keys(PROJECT, date.today(), vector())
            if keys and all(key["pk"] == "DOC#" + PROJECT + "#" + DOCUMENT["doc_id"] for key in keys):
                return {"seeded": True, "vector_ready": True}
        except ConnectionError:
            pass
        time.sleep(4)
    return {"seeded": True, "vector_ready": False}


def main():
    cli = argparse.ArgumentParser()
    sub = cli.add_subparsers(dest="action", required=True)
    sub.add_parser("local-init")
    invite = sub.add_parser("invite")
    invite.add_argument("actor")
    invite.add_argument("project", choices=sorted({doc["project_id"] for doc in load_documents()}))
    invite.add_argument("role", choices=["member", "pm"])
    disable = sub.add_parser("disable")
    disable.add_argument("actor")
    sub.add_parser("index-ordinary-projects")
    args = cli.parse_args()
    db = database()
    if args.action == "local-init":
        if not os.environ.get("WEEK7_DDB_ENDPOINT"):
            cli.error("local-init requires an explicit DynamoDB Local endpoint.")
        db.client.create_table(
            TableName=db.name, BillingMode="PAY_PER_REQUEST",
            AttributeDefinitions=[{"AttributeName": key, "AttributeType": "S"} for key in ("pk", "sk")],
            KeySchema=[{"AttributeName": "pk", "KeyType": "HASH"}, {"AttributeName": "sk", "KeyType": "RANGE"}],
        )
        db.client.get_waiter("table_exists").wait(TableName=db.name)
        initialize(db, LOCAL_PASSWORDS)
    elif args.action == "invite":
        if args.actor in {REQUESTER, REVIEWER} or not 1 <= len(args.actor) <= 128 or not args.actor.isprintable():
            cli.error("Use a distinct printable user name.")
        first = getpass("Password: ")
        if first != getpass("Repeat password: "):
            cli.error("Passwords differ.")
        accounts.invite(db, args.actor, first, args.project, args.role)
    elif args.action == "disable":
        accounts.disable(db, args.actor)
    else:
        from dataclasses import replace
        from time import monotonic

        from week7.provider import Provider
        from week7.settings import settings
        from .budget import DynamoBudget

        config = replace(settings(), accounts=True)
        for document in load_documents():
            model = Provider(config, monotonic() + 100, budget_factory=lambda cfg: DynamoBudget(db, cfg))
            seed_document(db, document, model.embed)


if __name__ == "__main__":
    main()
