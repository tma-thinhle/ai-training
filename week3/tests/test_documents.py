"""Check document text and traceability against the supplied corpus."""

import json

import pytest
from pypdf import PdfReader, PdfWriter

from week3.documents import PROJECT_ROOT, load_document


def manifest_entry(doc_id: str) -> dict:
    path = PROJECT_ROOT / "data/documents/manifest.json"
    entries = json.loads(path.read_text(encoding="utf-8"))
    for entry in entries:
        if entry["doc_id"] == doc_id:
            return entry
    raise AssertionError("Document ID not found in the manifest.")


def test_markdown_keeps_text_and_manifest_metadata():
    entry = manifest_entry("TEC-02")
    records = load_document(entry)
    assert len(records) == 1
    document = records[0]

    assert document["doc_id"] == "TEC-02"
    assert document["project_id"] == "ALPHA"
    assert document["title"] == entry["title"]
    assert document["source"] == entry["path"]
    assert document["page"] is None
    assert document["text"].startswith("# Alpha – Security architecture\n\n")
    assert "Application technology: FastAPI + PostgreSQL." in document["text"]
    assert document["text"].endswith("Do not use real customer data.\n")
    assert load_document(entry) == records


def test_offsets_cover_the_whole_unicode_text():
    document = load_document(manifest_entry("TEC-02"))[0]
    text = document["text"]

    assert document["start_char"] == 0
    assert document["end_char"] == len(text)
    assert len(text.encode("utf-8")) > document["end_char"]
    assert text[document["start_char"]:document["end_char"]] == text


def test_txt_keeps_text_and_has_no_page_number():
    entry = manifest_entry("PM-01")
    records = load_document(entry)
    assert len(records) == 1
    document = records[0]

    assert document["doc_id"] == "PM-01"
    assert document["project_id"] == "BETA"
    assert document["source"] == entry["path"]
    assert document["page"] is None
    assert document["text"].startswith("# Beta – Delivery plan\n\n")
    assert "Application technology: Node.js + Azure Functions." in document["text"]


def test_unsupported_format_is_rejected():
    with pytest.raises(ValueError, match="Only Markdown, TXT, and PDF"):
        load_document({"path": "data/documents/example.docx"})


def pdf_example_entry() -> dict:
    return {
        "doc_id": "DEMO-PDF-01",
        "project_id": "ORCHID",
        "title": "Orchid reference",
        "path": "week3/demo/orchid_reference.pdf",
    }


def test_pdf_keeps_page_boundaries_and_source_metadata():
    entry = pdf_example_entry()
    records = load_document(entry)

    assert len(records) == 2
    assert records[0]["page"] == 1
    assert records[1]["page"] == 2
    assert "Orchid uses PostgreSQL for its demonstration database." in records[0]["text"]
    assert "A release requires approval from the release coordinator." in records[1]["text"]
    assert "release coordinator" not in records[0]["text"]
    assert "PostgreSQL" not in records[1]["text"]
    for record in records:
        assert record["doc_id"] == entry["doc_id"]
        assert record["project_id"] == entry["project_id"]
        assert record["title"] == entry["title"]
        assert record["source"] == entry["path"]
        assert record["start_char"] == 0
        assert record["end_char"] == len(record["text"])
        assert record["text"][record["start_char"]:record["end_char"]] == record["text"]
    assert load_document(entry) == records


def test_pdf_page_without_text_is_rejected(tmp_path):
    entry = pdf_example_entry()
    source = PROJECT_ROOT / entry["path"]
    path = tmp_path / "with_blank_page.pdf"
    writer = PdfWriter()
    writer.add_page(PdfReader(source).pages[0])
    writer.add_blank_page(width=300, height=300)
    writer.write(path)
    entry["path"] = str(path)

    with pytest.raises(ValueError, match="No text extracted from PDF page 2"):
        load_document(entry)


def test_pdf_without_pages_is_rejected(tmp_path):
    path = tmp_path / "no_pages.pdf"
    writer = PdfWriter()
    writer.write(path)
    entry = pdf_example_entry()
    entry["path"] = str(path)

    with pytest.raises(ValueError, match="PDF contains no pages"):
        load_document(entry)
