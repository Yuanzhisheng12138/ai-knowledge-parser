from __future__ import annotations

from fastapi.testclient import TestClient


def test_health_contract(client: TestClient) -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers.get("X-Request-ID")


def test_unknown_route_returns_error_envelope(client: TestClient) -> None:
    response = client.get("/api/v1/not-exists")

    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "not_found"
    assert body["error"]["message"]


def test_missing_file_field_is_validation_error(client: TestClient) -> None:
    response = client.post("/api/v1/parse")

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "invalid_request"
    assert body["error"]["message"]


def test_unsupported_file_type(client: TestClient) -> None:
    response = client.post(
        "/api/v1/parse",
        files={"file": ("sample.exe", b"MZ\x00", "application/octet-stream")},
    )

    assert response.status_code == 415
    body = response.json()
    assert body["error"]["code"] == "unsupported_file_type"
    assert "exe" in body["error"]["message"]


def test_file_without_extension(client: TestClient) -> None:
    response = client.post(
        "/api/v1/parse",
        files={"file": ("README", b"hello", "text/plain")},
    )

    assert response.status_code == 415
    assert response.json()["error"]["code"] == "unsupported_file_type"


def test_empty_file(client: TestClient) -> None:
    response = client.post(
        "/api/v1/parse",
        files={"file": ("empty.txt", b"", "text/plain")},
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_file"


def test_oversized_file(client: TestClient) -> None:
    # settings 中 max_file_size_mb=1，这里发送 1 MiB + 1 字节。
    payload = b"a" * (1024 * 1024 + 1)
    response = client.post(
        "/api/v1/parse",
        files={"file": ("big.txt", payload, "text/plain")},
    )

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "file_too_large"
