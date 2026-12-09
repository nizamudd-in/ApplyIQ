from fastapi.testclient import TestClient


def test_register_login_refresh_and_logout(client: TestClient) -> None:
    register_res = client.post(
        "/api/v1/auth/register",
        json={
            "email": "alice@example.com",
            "password": "StrongPassword123!",
            "full_name": "Alice Candidate",
        },
    )
    assert register_res.status_code == 201
    reg_data = register_res.json()
    assert reg_data["user"]["email"] == "alice@example.com"
    assert reg_data["access_token"]
    assert reg_data["refresh_token"]

    # Duplicate email fails with 409
    dup_res = client.post(
        "/api/v1/auth/register",
        json={"email": "alice@example.com", "password": "StrongPassword123!"},
    )
    assert dup_res.status_code == 409

    # Protected route works with access token
    me_res = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {reg_data['access_token']}"},
    )
    assert me_res.status_code == 200
    assert me_res.json()["email"] == "alice@example.com"

    # Unauthenticated request fails with 401
    unauth_res = client.get("/api/v1/auth/me")
    assert unauth_res.status_code == 401

    # Login succeeds
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@example.com", "password": "StrongPassword123!"},
    )
    assert login_res.status_code == 200
    login_data = login_res.json()

    # Refresh rotates token
    refresh_res = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": login_data["refresh_token"]},
    )
    assert refresh_res.status_code == 200
    refreshed = refresh_res.json()
    assert refreshed["refresh_token"] != login_data["refresh_token"]

    # Old refresh token is now revoked
    reuse_res = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": login_data["refresh_token"]},
    )
    assert reuse_res.status_code == 401

    # Logout revokes current refresh token
    logout_res = client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {refreshed['access_token']}"},
        json={"refresh_token": refreshed["refresh_token"]},
    )
    assert logout_res.status_code == 204

    post_logout_refresh = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refreshed["refresh_token"]},
    )
    assert post_logout_refresh.status_code == 401
