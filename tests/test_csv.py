from __future__ import annotations

from fastapi.testclient import TestClient


def _parse(client: TestClient, filename: str, content: bytes, content_type: str = "text/csv"):
    return client.post(
        "/api/v1/parse",
        files={"file": (filename, content, content_type)},
    )


def test_csv_basic_table(client: TestClient) -> None:
    body = _parse(client, "devices.csv", "名称,数量,备注\n苹果,3,正常\n梨,5,\n".encode()).json()

    assert body["document"]["file_type"] == "csv"
    assert body["document"]["parser"] == "csv"
    assert body["document"]["page_count"] is None

    headings = [b for b in body["blocks"] if b["type"] == "heading"]
    assert [(b["level"], b["text"]) for b in headings] == [(1, "devices")]

    tables = [b for b in body["blocks"] if b["type"] == "table"]
    assert len(tables) == 1
    assert tables[0]["table"]["rows"] == [
        ["名称", "数量", "备注"],
        ["苹果", "3", "正常"],
        ["梨", "5", ""],
    ]


def test_csv_detects_semicolon_and_quoted_newlines(client: TestClient) -> None:
    content = 'id;desc\n1;"第一行\n第二行"\n2;plain\n'.encode()
    body = _parse(client, "log.csv", content).json()

    rows = next(b for b in body["blocks"] if b["type"] == "table")["table"]["rows"]
    assert rows[1] == ["1", "第一行\n第二行"]
    assert rows[2] == ["2", "plain"]


def test_tsv_uses_tab_delimiter(client: TestClient) -> None:
    body = _parse(client, "data.tsv", b"a\tb\n1\t2\n", "text/tab-separated-values").json()
    assert body["document"]["file_type"] == "tsv"
    rows = next(b for b in body["blocks"] if b["type"] == "table")["table"]["rows"]
    assert rows == [["a", "b"], ["1", "2"]]


def test_csv_decodes_gbk(client: TestClient) -> None:
    content = "设备,状态\n储能柜,在线\n".encode("gb18030")
    body = _parse(client, "gbk.csv", content).json()
    rows = next(b for b in body["blocks"] if b["type"] == "table")["table"]["rows"]
    assert rows[1] == ["储能柜", "在线"]


def test_csv_preserves_large_files(client: TestClient) -> None:
    lines = ["col1,col2"] + [f"{i},{i * 2}" for i in range(11000)]
    body = _parse(client, "big.csv", "\n".join(lines).encode()).json()

    rows = next(b for b in body["blocks"] if b["type"] == "table")["table"]["rows"]
    assert len(rows) == 11001
    assert rows[-1] == ["10999", "21998"]
    assert not any("截断" in warning for warning in body["document"]["warnings"])


def test_csv_empty_body_rejected(client: TestClient) -> None:
    response = _parse(client, "empty.csv", b"")
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_file"


def test_csv_rejects_limits_instead_of_partial_success(client, monkeypatch):
    import app.parsers.csv as csv_parser
    monkeypatch.setattr(csv_parser, "MAX_ROWS", 2)
    response = _parse(client, "big.csv", b"a,b\n1,2\n3,4\n")
    assert response.status_code != 200
