from __future__ import annotations

from fastapi.testclient import TestClient

MARKDOWN = """\
# 第一章

正文第一段，包含 **加粗** 与 [链接](https://example.com)。

## 1.1 小节

- 要点一
- 要点二

| 列A | 列B |
| --- | --- |
| 1 | 2 |

![图注](figure.png)
"""


def _parse(client: TestClient) -> dict:
    response = client.post(
        "/api/v1/parse",
        files={"file": ("sample.md", MARKDOWN.encode("utf-8"), "text/markdown")},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_markdown_document_metadata(client: TestClient) -> None:
    body = _parse(client)
    document = body["document"]

    assert document["filename"] == "sample.md"
    assert document["file_type"] == "md"
    assert document["page_count"] is None
    assert document["size_bytes"] == len(MARKDOWN.encode("utf-8"))
    assert document["parser"] == "markdown-it"
    assert any("页码" in warning for warning in document["warnings"])


def test_markdown_heading_hierarchy(client: TestClient) -> None:
    blocks = _parse(client)["blocks"]
    headings = [block for block in blocks if block["type"] == "heading"]

    assert [(block["level"], block["text"]) for block in headings] == [
        (1, "第一章"),
        (2, "1.1 小节"),
    ]
    for heading in headings:
        assert heading["page"] is None
        assert heading["meta"]["page_available"] is False


def test_markdown_paragraph_list_table_and_image(client: TestClient) -> None:
    blocks = _parse(client)["blocks"]

    paragraphs = [block for block in blocks if block["type"] == "paragraph"]
    assert any("正文第一段" in block["text"] for block in paragraphs)
    assert all("**" not in block["text"] for block in paragraphs)

    lists = [block for block in blocks if block["type"] == "list"]
    assert [block["text"] for block in lists] == ["要点一", "要点二"]
    assert all(block["meta"]["ordered"] is False for block in lists)

    tables = [block for block in blocks if block["type"] == "table"]
    assert len(tables) == 1
    assert tables[0]["table"]["rows"] == [["列A", "列B"], ["1", "2"]]
    assert tables[0]["text"] == ""
    assert tables[0]["page"] is None

    images = [block for block in blocks if block["type"] == "image"]
    assert len(images) == 1
    assert images[0]["text"] == "图注"
    assert images[0]["meta"]["caption"] == "图注"
    assert images[0]["meta"]["src"] == "figure.png"


def test_markdown_ordered_nested_list(client: TestClient) -> None:
    markdown = "1. 第一步\n2. 第二步\n   - 子步骤\n"
    response = client.post(
        "/api/v1/parse",
        files={"file": ("nested.md", markdown.encode("utf-8"), "text/markdown")},
    )

    assert response.status_code == 200
    lists = [block for block in response.json()["blocks"] if block["type"] == "list"]
    assert [block["text"] for block in lists] == ["第一步", "第二步", "子步骤"]
    assert lists[0]["meta"]["ordered"] is True
    assert lists[1]["meta"]["list_depth"] == 1
    assert lists[2]["meta"]["list_depth"] == 2
    assert lists[2]["meta"]["ordered"] is False
