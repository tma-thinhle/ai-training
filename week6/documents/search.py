from ..db import connect

SCOPE = """FROM documents d JOIN chunks c USING(doc_id)
JOIN memberships m USING(project_id) JOIN users u USING(actor)
WHERE m.actor=%s AND u.active AND d.project_id=%s AND d.approved AND d.effective<=%s"""
FIELDS = "d.doc_id,d.version,d.title,d.source,d.project_id,d.effective,c.chunk_id,c.start_char,c.end_char,c.excerpt"
PASSAGES = """ AND (strpos(c.excerpt, chr(10)) > 0 OR c.excerpt !~* %s)"""
BOILERPLATE = r"^\s*(#+\s|(?:Project ID|Document ID|Owner):)"
CHUNKS_PER_QUERY = 3


def search_documents(cfg, actor, request, queries, provider):
    scope = (actor, request.project_id, request.as_of, BOILERPLATE)
    results = [[] for _ in queries]
    semantic = []
    with connect(cfg) as db:
        for index, query in enumerate(queries):
            for ref in dict.fromkeys(query.doc_refs):
                rows = db.execute(
                    f"""SELECT {FIELDS} {SCOPE} {PASSAGES}
                    AND (d.doc_id=%s OR d.source=%s)
                    ORDER BY ts_rank_cd(to_tsvector('simple', c.excerpt),
                        plainto_tsquery('simple', %s)) DESC, c.position, c.chunk_id LIMIT 2""",
                    (*scope, ref, ref, query.query),
                ).fetchall()
                results[index].extend(rows)
            if query.query and not results[index]:
                semantic.append(index)
        if semantic and db.execute(
            "SELECT 1 " + SCOPE + PASSAGES + " AND c.embedding IS NULL LIMIT 1", scope
        ).fetchone():
            raise ConnectionError("Approved project documents need embeddings.")

    if semantic:
        vectors = provider.embed([queries[index].query for index in semantic], keep_requests=2)
        with connect(cfg) as db:
            for index, vector in zip(semantic, vectors, strict=True):
                results[index] = db.execute(
                    f"""SELECT * FROM (
                        SELECT DISTINCT ON (c.excerpt) {FIELDS}, c.embedding <=> %s::vector AS distance
                        {SCOPE} {PASSAGES} AND c.embedding IS NOT NULL
                        ORDER BY c.excerpt, distance, c.chunk_id
                    ) passages ORDER BY distance, chunk_id LIMIT %s""",
                    (str(vector), *scope, CHUNKS_PER_QUERY),
                ).fetchall()
    return [passages(rows) for rows in results]


def passages(rows):
    hits = {}
    for row in rows:
        row.pop("distance", None)
        hits["doc:" + row["chunk_id"]] = {**row, "effective": str(row["effective"])}
    return hits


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
    return passages(rows)
