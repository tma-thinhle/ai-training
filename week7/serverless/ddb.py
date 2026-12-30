"""Named DynamoDB keys and conditional writes for the serverless runtime."""

import os
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

import boto3
from boto3.dynamodb.types import TypeDeserializer, TypeSerializer
from botocore.config import Config
from botocore.exceptions import ClientError

serializer = TypeSerializer()
deserializer = TypeDeserializer()


class Conflict(RuntimeError):
    pass


def json_value(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, dict):
        return {key: json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_value(item) for item in value]
    return value


def plain(value):
    if isinstance(value, Decimal):
        return int(value) if value == int(value) else float(value)
    if isinstance(value, dict):
        return {key: plain(item) for key, item in value.items()}
    if isinstance(value, list):
        return [plain(item) for item in value]
    return value


def encode(item):
    return {key: serializer.serialize(json_value(value)) for key, value in item.items()}


def decode(item):
    return plain({key: deserializer.deserialize(value) for key, value in item.items()})


def conditional(error):
    info = error.response
    code = info["Error"]["Code"]
    return code == "ConditionalCheckFailedException" or (
        code == "TransactionCanceledException" and any(
            reason["Code"] in {"ConditionalCheckFailed", "TransactionConflict"}
            for reason in info.get("CancellationReasons", [])
        )
    )


class Table:
    def __init__(self, name, client=None):
        self.name = name
        self.client = client or boto3.client("dynamodb", endpoint_url=os.getenv("WEEK7_DDB_ENDPOINT"),
                                             config=Config(connect_timeout=2, read_timeout=5,
                                                           retries={"mode": "standard", "total_max_attempts": 3}))

    def get(self, pk, sk="META"):
        result = self.client.get_item(TableName=self.name, Key=encode({"pk": pk, "sk": sk}), ConsistentRead=True)
        return decode(result["Item"]) if "Item" in result else None

    def query(self, pk, prefix="", *, limit=None, reverse=False):
        args = {
            "TableName": self.name, "KeyConditionExpression": "pk = :pk",
            "ExpressionAttributeValues": encode({":pk": pk}), "ConsistentRead": True,
            "ScanIndexForward": not reverse,
        }
        if prefix:
            args["KeyConditionExpression"] += " AND begins_with(sk,:prefix)"
            args["ExpressionAttributeValues"].update(encode({":prefix": prefix}))
        rows = []
        while True:
            if limit is not None:
                args["Limit"] = limit - len(rows)
            page = self.client.query(**args)
            rows.extend(decode(item) for item in page["Items"])
            if not page.get("LastEvaluatedKey") or (limit is not None and len(rows) >= limit):
                return rows
            args["ExclusiveStartKey"] = page["LastEvaluatedKey"]

    def put(self, pk, sk, data, previous=None):
        condition = self.expect(previous)
        item = {**data, "pk": pk, "sk": sk, "etag": uuid4().hex}
        return {"Put": {"TableName": self.name, "Item": encode(item), **condition}}

    def delete(self, row):
        return {"Delete": {"TableName": self.name, "Key": self.key(row), **self.expect(row)}}

    def guard(self, row):
        return {"ConditionCheck": {"TableName": self.name, "Key": self.key(row), **self.expect(row)}}

    @staticmethod
    def key(row):
        return encode({"pk": row["pk"], "sk": row["sk"]})

    @staticmethod
    def expect(row):
        if row is None:
            return {"ConditionExpression": "attribute_not_exists(pk)"}
        return {"ConditionExpression": "etag = :expected", "ExpressionAttributeValues": encode({":expected": row["etag"]})}

    def transact(self, *changes):
        try:
            self.client.transact_write_items(TransactItems=list(changes))
        except ClientError as error:
            if conditional(error):
                raise Conflict("Concurrent update") from None
            raise

    def replace(self, pk, sk, data, previous=None):
        try:
            self.client.put_item(**self.put(pk, sk, data, previous)["Put"])
        except ClientError as error:
            if conditional(error):
                raise Conflict("Concurrent update") from None
            raise


def database():
    return Table(os.environ["WEEK7_DDB_TABLE"])
