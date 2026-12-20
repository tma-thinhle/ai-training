import json
import re
from hashlib import sha256


def ingest(db, documents: list[dict]):
    for doc in documents:
        checksum = sha256(json.dumps(doc, sort_keys=True).encode()).hexdigest()
        row = db.execute(
            """INSERT INTO documents(doc_id,project_id,title,source,body,approved,effective,content_hash)
        VALUES (%(doc_id)s,%(project_id)s,%(title)s,%(source)s,%(body)s,%(approved)s,%(effective)s,%(hash)s)
        ON CONFLICT(doc_id) DO UPDATE SET title=excluded.title,source=excluded.source,body=excluded.body,
        approved=excluded.approved,effective=excluded.effective,content_hash=excluded.content_hash,
        version=documents.version+1 WHERE documents.content_hash<>excluded.content_hash
        AND documents.project_id=excluded.project_id RETURNING version""",
            {**doc, "hash": checksum},
        ).fetchone()
        if not row:
            continue
        doc_id = doc["doc_id"]
        db.execute("DELETE FROM chunks WHERE doc_id=%s", (doc_id,))
        for pos, part in enumerate(re.finditer(r"[^\n]{1,900}", doc["body"])):
            ref = f"{doc_id}:v{row['version']}:{pos}"
            db.execute(
                "INSERT INTO chunks(chunk_id,doc_id,position,start_char,end_char,excerpt) VALUES(%s,%s,%s,%s,%s,%s)",
                (ref, doc_id, pos, part.start(), part.end(), part.group()),
            )
