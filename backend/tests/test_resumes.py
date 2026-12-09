import io

import docx
import fitz
from fastapi.testclient import TestClient


def _register(client: TestClient, email: str) -> str:
    res = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "full_name": "Resume Tester"},
    )
    assert res.status_code == 201
    return str(res.json()["access_token"])


def _build_docx_bytes(lines: list[str]) -> bytes:
    doc = docx.Document()
    for line in lines:
        doc.add_paragraph(line)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _build_pdf_bytes(text: str) -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    return doc.tobytes()


def test_docx_upload_extract_verify_and_delete(client: TestClient) -> None:
    token = _register(client, "docx_user@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    content = _build_docx_bytes(
        [
            "Alice Candidate",
            "alice@example.com",
            "Skills",
            "Python, FastAPI, PostgreSQL",
            "Education",
            "State University - B.S. Computer Science",
            "Experience",
            "Acme Corp - Software Engineer",
        ]
    )

    upload_res = client.post(
        "/api/v1/resumes/upload",
        headers=headers,
        files={
            "file": (
                "master_resume.docx",
                content,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert upload_res.status_code == 201
    resume = upload_res.json()
    resume_id = resume["id"]
    assert resume["original_filename"] == "master_resume.docx"
    assert resume["has_parsed_text"] is True
    assert "storage_key" not in resume

    # List & detail
    list_res = client.get("/api/v1/resumes", headers=headers)
    assert list_res.status_code == 200
    assert len(list_res.json()) == 1

    detail_res = client.get(f"/api/v1/resumes/{resume_id}", headers=headers)
    assert detail_res.status_code == 200
    assert "FastAPI" in detail_res.json()["parsed_text"]

    # Extract suggestions -> must be UNVERIFIED
    extract_res = client.post(
        "/api/v1/resumes/extract",
        headers=headers,
        json={"resume_id": resume_id},
    )
    assert extract_res.status_code == 200
    suggestions = extract_res.json()["suggestions"]
    assert len(suggestions) >= 4
    assert all(s["verification_status"] == "UNVERIFIED" for s in suggestions)
    assert all(s["source_type"] == "MASTER_RESUME" for s in suggestions)

    # Confirm one skill suggestion -> promotes to verified Skill
    skill_suggestion = next(s for s in suggestions if s["category"] == "skill")
    verify_res = client.post(
        "/api/v1/profile/verify",
        headers=headers,
        json={
            "entity_type": "fact",
            "entity_id": skill_suggestion["fact_id"],
            "status": "VERIFIED",
        },
    )
    assert verify_res.status_code == 200
    assert verify_res.json()["verification_status"] == "VERIFIED"

    profile_res = client.get("/api/v1/profile", headers=headers)
    assert profile_res.status_code == 200
    assert any(
        sk["name"] == skill_suggestion["value_json"]["name"] for sk in profile_res.json()["skills"]
    )

    # Delete resume
    del_res = client.delete(f"/api/v1/resumes/{resume_id}", headers=headers)
    assert del_res.status_code == 204
    assert client.get(f"/api/v1/resumes/{resume_id}", headers=headers).status_code == 404


def test_pdf_upload_and_ownership_isolation(client: TestClient) -> None:
    alice_token = _register(client, "pdf_alice@example.com")
    bob_token = _register(client, "pdf_bob@example.com")

    pdf_bytes = _build_pdf_bytes("Jane Doe\nSkills\nTypeScript, React")
    upload_res = client.post(
        "/api/v1/resumes/upload",
        headers={"Authorization": f"Bearer {alice_token}"},
        files={"file": ("resume.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_res.status_code == 201
    resume_id = upload_res.json()["id"]

    # Bob cannot access or delete Alice's resume
    bob_headers = {"Authorization": f"Bearer {bob_token}"}
    assert client.get(f"/api/v1/resumes/{resume_id}", headers=bob_headers).status_code == 404
    assert (
        client.post(
            "/api/v1/resumes/extract", headers=bob_headers, json={"resume_id": resume_id}
        ).status_code
        == 404
    )
    assert client.delete(f"/api/v1/resumes/{resume_id}", headers=bob_headers).status_code == 404


def test_malformed_and_invalid_uploads_rejected(client: TestClient) -> None:
    token = _register(client, "bad_upload@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    # Unsupported extension
    res_txt = client.post(
        "/api/v1/resumes/upload",
        headers=headers,
        files={"file": ("resume.txt", b"hello", "text/plain")},
    )
    assert res_txt.status_code == 400

    # Empty file
    res_empty = client.post(
        "/api/v1/resumes/upload",
        headers=headers,
        files={"file": ("empty.pdf", b"", "application/pdf")},
    )
    assert res_empty.status_code == 400

    # Malformed PDF bytes
    res_corrupt_pdf = client.post(
        "/api/v1/resumes/upload",
        headers=headers,
        files={"file": ("corrupt.pdf", b"%PDF-not-actually-valid", "application/pdf")},
    )
    assert res_corrupt_pdf.status_code == 400

    # Spoofed extension with wrong header
    res_spoof = client.post(
        "/api/v1/resumes/upload",
        headers=headers,
        files={"file": ("fake.pdf", b"MZ-executable", "application/pdf")},
    )
    assert res_spoof.status_code == 400
