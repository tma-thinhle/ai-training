"""Copy the synthetic course corpus into Week 4's single JSON input shape.

This fixture preparation does not parse Markdown/TXT, change gold labels, access
PostgreSQL or call a provider. Runtime ingestion only reads the resulting JSON.
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "data/week4/course_documents.json"


def main() -> None:
    manifest = json.loads((ROOT / "data/documents/manifest.json").read_text(encoding="utf-8"))
    documents = [{"doc_id": row["doc_id"], "project_id": row["project_id"], "title": row["title"],
                  "body": (ROOT / row["path"]).read_text(encoding="utf-8")}
                 for row in manifest]
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(documents, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Prepared {len(documents)} synthetic documents: {OUTPUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
