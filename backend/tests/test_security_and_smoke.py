from pathlib import Path

from fastapi.testclient import TestClient

from app.core.rate_limit import SlidingWindowRateLimiter, auth_rate_limiter


def test_security_headers_and_request_id(client: TestClient) -> None:
    res = client.get("/health")
    assert res.status_code == 200
    assert res.headers.get("X-Request-ID")
    assert res.headers.get("X-Content-Type-Options") == "nosniff"
    assert res.headers.get("X-Frame-Options") == "DENY"
    assert res.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"


def test_rate_limiter_enforces_429() -> None:
    limiter = SlidingWindowRateLimiter(max_requests=2, window_seconds=60)
    limiter.check("k1")
    limiter.check("k1")
    try:
        limiter.check("k1")
        raise AssertionError("Expected HTTPException 429")
    except Exception as exc:
        assert getattr(exc, "status_code", None) == 429


def test_account_deletion_removes_user_and_blocks_subsequent_access(client: TestClient) -> None:
    auth_rate_limiter.reset()
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "delete_me@example.com", "password": "StrongPassword123!"},
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    del_res = client.delete("/api/v1/auth/me", headers=headers)
    assert del_res.status_code == 204

    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "delete_me@example.com", "password": "StrongPassword123!"},
        ).status_code
        == 401
    )


def test_no_openrouter_secret_in_frontend_or_extension() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    for folder in ("frontend/src", "extension/src"):
        target = repo_root / folder
        for file_path in target.rglob("*"):
            if file_path.is_file() and file_path.suffix in {".ts", ".tsx", ".js", ".html"}:
                text = file_path.read_text(encoding="utf-8")
                assert "OPENROUTER_API_KEY" not in text, f"Secret reference found in {file_path}"
