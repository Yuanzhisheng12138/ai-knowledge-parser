from __future__ import annotations

from fastapi.testclient import TestClient

TEXT = "第一段第一行\n第一段第二行\n\n第二段内容。\n\n- 第一项\n- 第二项\n"


def test_txt_paragraphs_and_lists(client: TestClient) -> None:
    response = client.post(
        "/api/v1/parse",
        files={"file": ("notes.txt", TEXT.encode("utf-8"), "text/plain")},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["document"]["file_type"] == "txt"
    assert body["document"]["parser"] == "text"
    assert body["document"]["page_count"] is None
    assert any("页码" in warning for warning in body["document"]["warnings"])

    paragraphs = [block for block in body["blocks"] if block["type"] == "paragraph"]
    assert [block["text"] for block in paragraphs] == [
        "第一段第一行\n第一段第二行",
        "第二段内容。",
    ]

    lists = [block for block in body["blocks"] if block["type"] == "list"]
    assert [block["text"] for block in lists] == ["第一项", "第二项"]
    assert all(block["meta"]["ordered"] is False for block in lists)


def test_txt_falls_back_to_gb18030(client: TestClient) -> None:
    content = "中文编码测试".encode("gb18030")
    response = client.post(
        "/api/v1/parse",
        files={"file": ("gbk.txt", content, "text/plain")},
    )

    assert response.status_code == 200
    assert response.json()["blocks"][0]["text"] == "中文编码测试"
