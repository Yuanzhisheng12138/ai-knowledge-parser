from __future__ import annotations

from fastapi.testclient import TestClient


def _build_minimal_pdf(lines: list[str]) -> bytes:
    """在测试内构造一个最小可解析的单页 PDF（ASCII 文本）。"""

    escaped = [line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") for line in lines]
    content_lines = ["BT /F1 12 Tf 72 720 Td 16 TL"]
    for line in escaped:
        content_lines.append(f"({line}) Tj T*")
    content_lines.append("ET")
    stream = "\n".join(content_lines).encode("latin-1")

    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>"
        ),
        (
            b"<< /Length "
            + str(len(stream)).encode("ascii")
            + b" >>\nstream\n"
            + stream
            + b"\nendstream"
        ),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]

    pdf = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = []
    for index, body in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf.extend(f"{index} 0 obj\n".encode("ascii"))
        pdf.extend(body)
        pdf.extend(b"\nendobj\n")

    xref_offset = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    pdf.extend(b"0000000000 65535 f \n")
    for offset in offsets:
        pdf.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    pdf.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(pdf)


def test_pdf_text_and_pages(client: TestClient) -> None:
    pdf_bytes = _build_minimal_pdf(
        ["1 Introduction", "This is the body text.", "2 Methods", "Body of methods."]
    )

    response = client.post(
        "/api/v1/parse",
        files={"file": ("paper.pdf", pdf_bytes, "application/pdf")},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    document = body["document"]

    assert document["file_type"] == "pdf"
    assert document["parser"] == "pypdf"
    assert document["page_count"] == 1
    assert document["size_bytes"] == len(pdf_bytes)
    assert document["warnings"] is not None

    blocks = body["blocks"]
    assert blocks
    assert all(block["page"] == 1 for block in blocks)

    headings = [block for block in blocks if block["type"] == "heading"]
    assert [(block["level"], block["text"]) for block in headings] == [
        (1, "1 Introduction"),
        (1, "2 Methods"),
    ]

    paragraphs = [block for block in blocks if block["type"] == "paragraph"]
    combined = "\n".join(block["text"] for block in paragraphs)
    assert "body text" in combined
    assert "Body of methods" in combined


def test_pdf_encrypted_returns_parse_failed(client: TestClient) -> None:
    # 非 PDF 内容会触发 pypdf 读取异常，验证统一错误体。
    response = client.post(
        "/api/v1/parse",
        files={"file": ("broken.pdf", b"not a real pdf", "application/pdf")},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "parse_failed"
