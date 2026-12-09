from fastapi.testclient import TestClient


def _register(client: TestClient, email: str) -> str:
    res = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "full_name": "Tracker Tester"},
    )
    assert res.status_code == 201
    return str(res.json()["access_token"])


def test_application_tracker_crud_and_ownership(client: TestClient) -> None:
    token = _register(client, "tracker@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    job_res = client.post(
        "/api/v1/jobs",
        headers=headers,
        json={"title": "Backend Engineer", "company": "Acme", "job_url": "https://acme.test/1"},
    )
    assert job_res.status_code == 201
    job_id = job_res.json()["id"]

    create_res = client.post(
        "/api/v1/applications",
        headers=headers,
        json={"job_id": job_id, "status": "SAVED", "notes": "Interesting role"},
    )
    assert create_res.status_code == 201
    app_id = create_res.json()["id"]
    assert create_res.json()["job_title"] == "Backend Engineer"
    assert create_res.json()["applied_at"] is None

    # Update to APPLIED sets applied_at
    upd_res = client.put(
        f"/api/v1/applications/{app_id}",
        headers=headers,
        json={"status": "APPLIED", "notes": "Submitted manually after review"},
    )
    assert upd_res.status_code == 200
    assert upd_res.json()["status"] == "APPLIED"
    assert upd_res.json()["applied_at"] is not None

    # Ownership isolation
    bob_token = _register(client, "tracker_bob@example.com")
    bob_headers = {"Authorization": f"Bearer {bob_token}"}
    assert (
        client.put(
            f"/api/v1/applications/{app_id}",
            headers=bob_headers,
            json={"status": "OFFER"},
        ).status_code
        == 404
    )
    assert client.delete(f"/api/v1/applications/{app_id}", headers=bob_headers).status_code == 404

    assert client.delete(f"/api/v1/applications/{app_id}", headers=headers).status_code == 204
