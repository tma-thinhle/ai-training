"""Load the kit corpus directly using its source manifest."""

import json

from ..settings import ROOT

MANIFEST = ROOT.parent / "data/documents/manifest.json"


def load_documents() -> list[dict]:
    rows = json.loads(MANIFEST.read_text(encoding="utf8"))
    return [
        {
            "doc_id": row["doc_id"],
            "project_id": row["project_id"],
            "title": row["title"],
            "source": row["path"],
            "body": (ROOT.parent / row["path"]).read_text(encoding="utf8"),
            "approved": True,
            "effective": "1970-01-01",
        }
        for row in rows
    ]
