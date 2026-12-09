# API Contracts

All endpoints are versioned under `/api/v1`. Authenticated endpoints must enforce user ownership.

## Authentication

- `POST /auth/register`
- `POST /auth/login`
- `POST /auth/refresh`
- `POST /auth/logout`
- `GET /auth/me`

## Profile

- `GET /profile`
- `PUT /profile`
- `POST /profile/verify`
- `GET /profile/export`

## Master resumes

- `POST /resumes/upload`
- `GET /resumes`
- `GET /resumes/{id}`
- `DELETE /resumes/{id}`
- `POST /resumes/extract`

## Jobs

- `POST /jobs`
- `GET /jobs`
- `GET /jobs/{id}`
- `PUT /jobs/{id}`
- `DELETE /jobs/{id}`

## AI

- `POST /ai/analyze-job`
- `POST /ai/tailor-resume`
- `POST /ai/generate-answer`
- `POST /ai/map-fields`
- `GET /ai/models`
- `GET /ai/usage`

## Tailored resumes

- `GET /tailored-resumes`
- `GET /tailored-resumes/{id}`
- `GET /tailored-resumes/{id}/download`
- `POST /tailored-resumes/{id}/regenerate`

## Applications

- `POST /applications`
- `GET /applications`
- `PUT /applications/{id}`
- `DELETE /applications/{id}`

## One-click orchestration

### `POST /automation/prepare-application`

Request:

```json
{
  "page_url": "https://example.com/jobs/123",
  "page_title": "Software Engineering Intern",
  "extracted_page_content": {
    "job_title": "Software Engineering Intern",
    "company_name": "Example Company",
    "job_description": "..."
  },
  "application_fields": [
    {
      "field_id": "email-field",
      "tag": "input",
      "type": "email",
      "label": "Email address",
      "name": "email",
      "required": true
    }
  ],
  "user_preferences": {
    "resume_template": "ats_single_column"
  }
}
```

Response:

```json
{
  "preparation_id": "uuid",
  "status": "CREATED",
  "job": {},
  "analysis": {},
  "tailored_resume": {
    "id": "uuid",
    "status": "PENDING"
  },
  "answers": [],
  "field_mappings": [],
  "missing_information": []
}
```

Use an asynchronous job for long-running generation. Return a preparation ID and provide status endpoints:

- `GET /automation/preparations/{id}`
- `GET /automation/preparations/{id}/events` (optional SSE)
- `POST /automation/preparations/{id}/cancel`

### Autofill result

The extension should report actual results, for example:

```json
{
  "preparation_id": "uuid",
  "filled": ["name-field", "email-field"],
  "skipped": ["salary-field"],
  "failed": ["custom-select-2"],
  "needs_user_input": ["work-authorization"],
  "resume_attachment": "USER_ACTION_REQUIRED",
  "submission_performed": false
}
```

## API requirements

- Validate request and response schemas.
- Enforce ownership on every resource.
- Apply rate limits to expensive AI endpoints.
- Use request IDs and idempotency keys for preparation requests.
- Avoid returning provider secrets or private storage paths.
- Do not log full resume content or sensitive application answers.
