from fastapi.testclient import TestClient


def _register_user(client: TestClient, email: str, full_name: str) -> str:
    res = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "Password123!", "full_name": full_name},
    )
    assert res.status_code == 201
    return str(res.json()["access_token"])


def test_profile_crud_and_verification(client: TestClient) -> None:
    token = _register_user(client, "bob@example.com", "Bob Builder")
    headers = {"Authorization": f"Bearer {token}"}

    # Update base profile
    update_res = client.put(
        "/api/v1/profile",
        headers=headers,
        json={
            "full_name": "Bob Builder",
            "phone": "+1-555-0100",
            "location": "Austin, TX",
            "professional_summary": "Backend engineer with Python and PostgreSQL experience.",
            "links_json": {"github": "https://github.com/bob"},
            "preferences_json": {"work_mode": "remote"},
        },
    )
    assert update_res.status_code == 200
    assert update_res.json()["location"] == "Austin, TX"

    # Add education, skill, experience, project, certification
    edu_res = client.post(
        "/api/v1/profile/education",
        headers=headers,
        json={
            "institution": "State University",
            "degree": "B.S.",
            "field_of_study": "Computer Science",
            "graduation_date": "2024",
        },
    )
    assert edu_res.status_code == 201
    edu_id = edu_res.json()["id"]
    assert len(edu_res.json()["source_fact_ids"]) == 1

    skill_res = client.post(
        "/api/v1/profile/skills",
        headers=headers,
        json={"name": "Python", "proficiency": "Advanced"},
    )
    assert skill_res.status_code == 201
    skill_id = skill_res.json()["id"]

    exp_res = client.post(
        "/api/v1/profile/experiences",
        headers=headers,
        json={
            "organization": "Acme Corp",
            "role": "Software Engineer",
            "start_date": "2024-06",
            "end_date": "Present",
            "description": "Built FastAPI services.",
        },
    )
    assert exp_res.status_code == 201

    proj_res = client.post(
        "/api/v1/profile/projects",
        headers=headers,
        json={
            "name": "JobPilot",
            "description": "Application assistant",
            "technologies": ["FastAPI", "React"],
            "links": ["https://github.com/bob/jobpilot"],
        },
    )
    assert proj_res.status_code == 201

    cert_res = client.post(
        "/api/v1/profile/certifications",
        headers=headers,
        json={"name": "AWS Cloud Practitioner", "issuer": "AWS", "issue_date": "2025-01"},
    )
    assert cert_res.status_code == 201

    # Verify/reject state change
    verify_res = client.post(
        "/api/v1/profile/verify",
        headers=headers,
        json={"entity_type": "skill", "entity_id": skill_id, "status": "UNVERIFIED"},
    )
    assert verify_res.status_code == 200
    assert verify_res.json()["verification_status"] == "UNVERIFIED"

    # Full profile and export
    full_res = client.get("/api/v1/profile", headers=headers)
    assert full_res.status_code == 200
    full_data = full_res.json()
    assert len(full_data["education"]) == 1
    assert len(full_data["skills"]) == 1
    assert len(full_data["experiences"]) == 1
    assert len(full_data["projects"]) == 1
    assert len(full_data["certifications"]) == 1
    assert len(full_data["facts"]) == 5

    export_res = client.get("/api/v1/profile/export", headers=headers)
    assert export_res.status_code == 200
    assert export_res.json()["profile"]["full_name"] == "Bob Builder"

    # Delete education
    del_res = client.delete(f"/api/v1/profile/education/{edu_id}", headers=headers)
    assert del_res.status_code == 204


def test_profile_ownership_isolation(client: TestClient) -> None:
    alice_token = _register_user(client, "alice_iso@example.com", "Alice")
    bob_token = _register_user(client, "bob_iso@example.com", "Bob")

    alice_headers = {"Authorization": f"Bearer {alice_token}"}
    bob_headers = {"Authorization": f"Bearer {bob_token}"}

    skill_res = client.post(
        "/api/v1/profile/skills",
        headers=alice_headers,
        json={"name": "Rust"},
    )
    assert skill_res.status_code == 201
    alice_skill_id = skill_res.json()["id"]

    # Bob cannot update, delete, or verify Alice's skill
    assert (
        client.put(
            f"/api/v1/profile/skills/{alice_skill_id}",
            headers=bob_headers,
            json={"name": "Hacked"},
        ).status_code
        == 404
    )
    assert (
        client.delete(
            f"/api/v1/profile/skills/{alice_skill_id}",
            headers=bob_headers,
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/v1/profile/verify",
            headers=bob_headers,
            json={"entity_type": "skill", "entity_id": alice_skill_id, "status": "REJECTED"},
        ).status_code
        == 404
    )


def test_json_resume_import_respects_verification_confirmation(client: TestClient) -> None:
    token = _register_user(client, "json_import@example.com", "Alex")
    headers = {"Authorization": f"Bearer {token}"}

    # Default mark_verified=False -> imported as UNVERIFIED
    res1 = client.post(
        "/api/v1/profile/import-json",
        headers=headers,
        json={
            "mark_verified": False,
            "data": {
                "basics": {
                    "name": "Alex Rivera",
                    "email": "alex@example.com",
                    "phone": "+1-555-0199",
                    "location": {"city": "Hyderabad", "countryCode": "IN"},
                    "profiles": [{"network": "GitHub", "url": "https://github.com/alex"}],
                },
                "skills": [{"name": "Python", "keywords": ["FastAPI"]}],
                "work": [{"name": "Acme", "position": "Intern", "highlights": ["Built APIs"]}],
                "education": [{"institution": "State Univ", "studyType": "B.S.", "area": "CS"}],
                "projects": [{"name": "JobPilot", "description": "Copilot", "keywords": ["React"]}],
                "certificates": [{"name": "AWS CCP", "issuer": "AWS", "date": "2025"}],
            },
        },
    )
    assert res1.status_code == 200
    body = res1.json()
    assert body["skills_added"] == 2
    assert body["experiences_added"] == 1
    assert body["education_added"] == 1
    assert body["projects_added"] == 1
    assert body["certifications_added"] == 1
    assert body["verification_status"] == "UNVERIFIED"

    prof = client.get("/api/v1/profile", headers=headers).json()
    assert prof["profile"]["full_name"] == "Alex Rivera"
    assert prof["profile"]["links_json"]["github"] == "https://github.com/alex"
    assert all(s["verification_status"] == "UNVERIFIED" for s in prof["skills"])

    # Confirmed mark_verified=True -> imported as VERIFIED
    res2 = client.post(
        "/api/v1/profile/import-json",
        headers=headers,
        json={"mark_verified": True, "data": {"skills": ["PostgreSQL"]}},
    )
    assert res2.status_code == 200
    assert res2.json()["verification_status"] == "VERIFIED"
