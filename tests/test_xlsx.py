from __future__ import annotations

from io import BytesIO

from fastapi.testclient import TestClient
from openpyxl import Workbook


def _build_workbook() -> bytes:
    workbook = Workbook()
    first = workbook.active
    first.title = "数据"
    first.append(["列A", "列B"])
    first.append([1, 2])

    second = workbook.create_sheet("第二页")
    second.append(["名称", "数量"])
    second.append(["苹果", 3])

    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def test_xlsx_sheets_as_headings_and_tables(client: TestClient) -> None:
    response = client.post(
        "/api/v1/parse",
        files={
            "file": (
                "book.xlsx",
                _build_workbook(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["document"]["file_type"] == "xlsx"
    assert body["document"]["parser"] == "openpyxl"
    assert body["document"]["page_count"] is None

    headings = [block for block in body["blocks"] if block["type"] == "heading"]
    assert [(block["level"], block["text"]) for block in headings] == [
        (1, "数据"),
        (1, "第二页"),
    ]
    assert headings[0]["meta"]["sheet"] == "数据"

    tables = [block for block in body["blocks"] if block["type"] == "table"]
    assert len(tables) == 2
    assert tables[0]["table"]["rows"] == [["列A", "列B"], ["1", "2"]]
    assert tables[0]["meta"]["sheet"] == "数据"
    assert tables[1]["table"]["rows"] == [["名称", "数量"], ["苹果", "3"]]
    assert all(table["text"] == "" and table["page"] is None for table in tables)


def test_xlsx_truncates_large_sheet(client: TestClient) -> None:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "明细"
    sheet.append(["编号", "值"])
    for i in range(2100):
        sheet.append([i, i * 2])
    buffer = BytesIO()
    workbook.save(buffer)

    response = client.post(
        "/api/v1/parse",
        files={
            "file": (
                "big.xlsx",
                buffer.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )

    assert response.status_code == 200, response.text
    body = response.json()
    rows = next(block for block in body["blocks"] if block["type"] == "table")["table"]["rows"]
    assert len(rows) == 2000
    assert any("截断" in warning for warning in body["document"]["warnings"])
