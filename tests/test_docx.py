from __future__ import annotations

from io import BytesIO

from docx import Document
from fastapi.testclient import TestClient


def _build_docx() -> bytes:
    document = Document()
    document.add_heading("一级标题", level=1)
    document.add_paragraph("这是正文段落。")
    document.add_paragraph("这是列表项", style="List Bullet")

    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "列A"
    table.cell(0, 1).text = "列B"
    table.cell(1, 0).text = "1"
    table.cell(1, 1).text = "2"

    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def test_docx_headings_paragraphs_lists_and_tables(client: TestClient) -> None:
    response = client.post(
        "/api/v1/parse",
        files={
            "file": (
                "sample.docx",
                _build_docx(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )

    assert response.status_code == 200, response.text
    body = response.json()
    document = body["document"]

    assert document["file_type"] == "docx"
    assert document["parser"] == "python-docx"
    assert document["page_count"] is None
    assert any("页码" in warning for warning in document["warnings"])

    headings = [block for block in body["blocks"] if block["type"] == "heading"]
    assert [(block["level"], block["text"]) for block in headings] == [(1, "一级标题")]

    paragraphs = [block for block in body["blocks"] if block["type"] == "paragraph"]
    assert any(block["text"] == "这是正文段落。" for block in paragraphs)

    lists = [block for block in body["blocks"] if block["type"] == "list"]
    assert [block["text"] for block in lists] == ["这是列表项"]

    tables = [block for block in body["blocks"] if block["type"] == "table"]
    assert len(tables) == 1
    assert tables[0]["table"]["rows"] == [["列A", "列B"], ["1", "2"]]
    assert tables[0]["page"] is None
