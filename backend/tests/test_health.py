from fastapi.testclient import TestClient


def test_health_endpoint(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "connected"}

    v1_response = client.get("/api/v1/health")
    assert v1_response.status_code == 200
    assert v1_response.json() == {"status": "ok", "database": "connected"}
