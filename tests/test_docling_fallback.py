from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import app.parsers as parsers
from app.config import Settings
from app.main import create_app


def test_docling_failure_falls_back_with_warning(monkeypatch: pytest.MonkeyPatch) -> None:
    def _raise(context: object, settings: Settings) -> None:
        raise parsers.DoclingError("模拟 docling 不可用")

    monkeypatch.setattr(parsers, "parse_with_docling", _raise)

    settings = Settings(enable_docling=True, log_level="WARNING")
    with TestClient(create_app(settings)) as client:
        response = client.post(
            "/api/v1/parse",
            files={"file": ("note.md", b"# Title\n\nBody\n", "text/markdown")},
        )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["document"]["parser"] == "markdown-it"
    assert body["blocks"][0]["type"] == "heading"
    assert any("回退" in warning for warning in body["document"]["warnings"])
