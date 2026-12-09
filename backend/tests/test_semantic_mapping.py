from fastapi.testclient import TestClient


def _register(client: TestClient, email: str) -> str:
    res = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "full_name": "Alex Rivera"},
    )
    assert res.status_code == 201
    return str(res.json()["access_token"])


def test_zoho_recruit_semantic_mapping_and_grouped_controls(client: TestClient) -> None:
    token = _register(client, "zoho_map@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    client.put(
        "/api/v1/profile",
        headers=headers,
        json={
            "full_name": "Alex Rivera",
            "email": "alex@example.com",
            "phone": "+91 9876543210",
        },
    )
    client.post(
        "/api/v1/profile/experiences",
        headers=headers,
        json={"organization": "Acme Cloud", "role": "Backend Engineer"},
    )
    client.post(
        "/api/v1/profile/education",
        headers=headers,
        json={"institution": "State University", "degree": "B.Tech"},
    )

    map_res = client.post(
        "/api/v1/ai/map-fields",
        headers=headers,
        json={
            "fields": [
                {
                    "field_id": "rec-form_45468000000003148",
                    "tag": "select",
                    "type": "select",
                    "label": "Salutation",
                    "group_id": "group-1",
                    "group_role": "salutation",
                },
                {
                    "field_id": "rec-form_45468000000003149",
                    "tag": "input",
                    "type": "text",
                    "label": "First Name",
                    "label_evidence": "nearby_container_text",
                    "group_id": "group-1",
                    "group_role": "primary",
                },
                {
                    "field_id": "rec-form_45468000000003151",
                    "tag": "input",
                    "type": "text",
                    "label": "Last Name",
                    "label_evidence": "nearby_container_text",
                },
                {
                    "field_id": "rec-form_45468000000003155",
                    "tag": "input",
                    "type": "text",
                    "label": "Email",
                    "label_evidence": "wrapping_label",
                },
                {
                    "field_id": "rec-form_45468000000003160",
                    "tag": "select",
                    "type": "select",
                    "label": "Country Code",
                    "group_id": "group-2",
                    "group_role": "country_code",
                },
                {
                    "field_id": "inputId",
                    "tag": "input",
                    "type": "text",
                    "label": "Mobile",
                    "group_id": "group-2",
                    "group_role": "primary",
                },
                {
                    "field_id": "rec-form_45468000000003161",
                    "tag": "input",
                    "type": "text",
                    "label": "Current Company",
                },
                {
                    "field_id": "rec-form_45468000000009999",
                    "tag": "input",
                    "type": "text",
                    "label": "Internal Referral Code",
                },
            ]
        },
    )
    assert map_res.status_code == 200
    by_id = {m["field_id"]: m for m in map_res.json()}

    # Salutation is never mistaken for first_name
    assert by_id["rec-form_45468000000003148"]["semantic_field"] == "salutation"
    assert by_id["rec-form_45468000000003148"]["status"] == "NEEDS_USER_INPUT"

    # First Name & Last Name
    assert by_id["rec-form_45468000000003149"]["semantic_field"] == "first_name"
    assert by_id["rec-form_45468000000003149"]["proposed_value"] == "Alex"
    assert by_id["rec-form_45468000000003151"]["semantic_field"] == "last_name"
    assert by_id["rec-form_45468000000003151"]["proposed_value"] == "Rivera"

    # Email
    assert by_id["rec-form_45468000000003155"]["semantic_field"] == "email"
    assert by_id["rec-form_45468000000003155"]["proposed_value"] == "alex@example.com"

    # Country code & Mobile separated cleanly
    assert by_id["rec-form_45468000000003160"]["semantic_field"] == "phone_country_code"
    assert by_id["rec-form_45468000000003160"]["proposed_value"] == "+91"
    assert by_id["inputId"]["semantic_field"] == "phone"
    assert by_id["inputId"]["proposed_value"] == "9876543210"

    # Current Company with verified provenance
    assert by_id["rec-form_45468000000003161"]["semantic_field"] == "current_company"
    assert by_id["rec-form_45468000000003161"]["proposed_value"] == "Acme Cloud"
    assert by_id["rec-form_45468000000003161"]["is_verified"] is True

    # Unknown field stays UNMAPPED
    assert by_id["rec-form_45468000000009999"]["semantic_field"] == "UNMAPPED"
    assert by_id["rec-form_45468000000009999"]["status"] == "UNMAPPED"
