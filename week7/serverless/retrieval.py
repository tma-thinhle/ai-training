"""Native project-scoped DynamoDB ANN, with authoritative eligibility checks."""

from datetime import date

from botocore.exceptions import BotoCoreError, ClientError

from week7.reporting.models import Excerpt

from .accounts import authorize
from .ddb import decode, encode, json_value

INDEX = "DocumentVectors"
DIMENSIONS = 1536
CANDIDATES = 12
RESULTS = 3


class NativeVectors:
    def __init__(self, db):
        self.db = db

    def keys(self, project, as_of, vector):
        if len(vector) != DIMENSIONS:
            raise ValueError("Unexpected embedding dimensions.")
        try:
            reply = self.db.client.search_vectors(
                TableName=self.db.name, IndexName=INDEX, TopK=CANDIDATES,
                SearchVector=[{"N": str(json_value(number))} for number in vector],
                SearchConditionExpression="#project = :project AND #approved = :approved AND #date <= :date",
                ExpressionAttributeNames={"#project": "vector_project", "#approved": "vector_approved",
                                          "#date": "vector_effective"},
                ExpressionAttributeValues=encode({
                    ":project": project, ":approved": 1, ":date": date.fromisoformat(str(as_of)).toordinal(),
                }),
                ProjectionExpression="pk,sk",
            )
        except (BotoCoreError, ClientError) as error:
            raise ConnectionError("Document vector index unavailable.") from error
        return [decode(result["Item"]) for result in reply["SearchResults"]]


def search_batch(db, vectors, actor, request, queries, provider):
    authorize(db, actor, request.project_id)
    embeddings = provider.embed([query.query for query in queries], keep_requests=2)
    output = []
    for vector in embeddings:
        hits = {}
        excerpts = set()
        for key in vectors.keys(request.project_id, request.as_of, vector):
            chunk = db.get(key["pk"], key["sk"])
            if not chunk:
                continue
            doc = db.get(chunk["pk"])
            if (not doc or not doc["approved"] or not chunk["vector_approved"] or doc["version"] != chunk["version"]
                    or doc["project_id"] != request.project_id or doc["effective"] > str(request.as_of)):
                continue
            if chunk["excerpt"] in excerpts:
                continue
            excerpt = Excerpt(**{name: chunk[name] for name in Excerpt.model_fields})
            hits["doc:" + excerpt.chunk_id] = excerpt.model_dump(mode="json")
            excerpts.add(chunk["excerpt"])
            if len(hits) == RESULTS:
                break
        output.append(hits)
    return output
