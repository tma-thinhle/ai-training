from ..db import connect

SCOPE = """FROM documents d JOIN chunks c USING(doc_id)
JOIN memberships m USING(project_id) JOIN users u USING(actor)
WHERE m.actor=%s AND u.active AND d.project_id=%s AND d.approved AND d.effective<=%s"""
FIELDS = "d.doc_id,d.version,d.title,d.source,d.project_id,d.effective,c.chunk_id,c.start_char,c.end_char,c.excerpt"


def retrieve(cfg, actor, request, issues, provider):
    terms = " ".join(i["summary"] + " " + (i["blocker"] or "") for i in issues)
    query = f"Sprint {request.sprint_id} risks actions " + terms[:4000]
    return search(cfg, actor, request.project_id, request.as_of, query, provider)


def search(cfg, actor, project, as_of, query, provider):
    scope = (actor, project, as_of)
    with connect(cfg) as db:
        if db.execute("SELECT 1 " + SCOPE + " AND embedding IS NULL LIMIT 1", scope).fetchone():
            raise ConnectionError("Approved project documents need embeddings.")
    vector = provider.embed([query])[0]
    with connect(cfg) as db:
        rows = db.execute(
            f"""SELECT * FROM (
                SELECT DISTINCT ON (d.doc_id) {FIELDS}, embedding <=> %s::vector AS distance
                {SCOPE} AND embedding IS NOT NULL
                ORDER BY d.doc_id,distance,c.position
            ) best ORDER BY distance,doc_id LIMIT 5""",
            (str(vector), *scope),
        ).fetchall()
    for row in rows:
        row.pop("distance")
    return {"doc:" + row["chunk_id"]: {**row, "effective": str(row["effective"])} for row in rows}
