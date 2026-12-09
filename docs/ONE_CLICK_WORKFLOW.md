# One-Click Workflow

## User experience

The user opens a supported job posting or application page and clicks **Analyze & Prepare Application** once.

The system then:
1. Extracts job information from the current page.
2. Normalizes the job data.
3. Retrieves the authenticated user's verified profile.
4. Analyzes requirements and evidence.
5. Generates a new tailored resume.
6. Generates missing application answers when evidence is sufficient.
7. Detects application fields.
8. Maps fields to verified profile data or approved/generated answers.
9. Shows a preview.
10. Autofills supported fields after user confirmation.
11. Reports missing information and resume attachment requirements.
12. Leaves submission to the user.

## Extraction strategy

Use a layered extraction approach:

1. Structured data: JSON-LD `JobPosting`
2. Metadata: title, description and organization metadata
3. Platform-specific adapter, if available
4. Generic visible DOM extraction
5. Accessible names and labels
6. User-assisted recovery when extraction is incomplete

Do not blindly send the entire DOM to an LLM. Extract relevant sections and limit payload size. Avoid hidden text, scripts, unrelated page content and personal data.

## Job object

```json
{
  "job_title": "Software Engineering Intern",
  "company_name": "Example Company",
  "job_url": "https://example.com/jobs/123",
  "application_url": "https://example.com/apply/123",
  "location": "Hyderabad",
  "employment_type": "Internship",
  "job_description": "...",
  "responsibilities": [],
  "required_skills": [],
  "preferred_skills": [],
  "experience_requirements": [],
  "education_requirements": [],
  "extraction_confidence": 0.92
}
```

This is an illustrative schema, not a claim about a real job.

## Answer resolution order

1. Exact approved saved answer, if still applicable.
2. Verified deterministic profile fact.
3. AI-generated answer grounded in verified candidate evidence.
4. `NEEDS_USER_INPUT` when required facts are absent or the field is legally/sensitively significant.

AI-generated answers should be marked pending approval before becoming reusable saved answers.

## Field mapping

Use deterministic synonyms and field attributes first. Use AI only for ambiguous labels, with minimal metadata and no full-page DOM.

Example result:

```json
{
  "field_id": "application-question-4",
  "candidate_field": "generated_answer:why_interested",
  "confidence": 0.91,
  "reason": "Question asks why the candidate is interested in this role",
  "requires_user_confirmation": true
}
```

## Progress states

- `CREATED`
- `EXTRACTING`
- `ANALYZING`
- `GENERATING_RESUME`
- `GENERATING_ANSWERS`
- `MAPPING_FIELDS`
- `READY_TO_AUTOFILL`
- `AUTOFILLING`
- `REVIEW_REQUIRED`
- `COMPLETED`
- `FAILED`

Only show actual state transitions.

## Important limitations

- Some job pages do not expose the complete JD in the application form. The user may need to open the original posting.
- Dynamic and custom controls vary by site.
- Chrome does not generally allow arbitrary silent setting of file input values. Provide a user-driven attachment workflow and truthful status.
- Do not auto-submit.
- Do not bypass CAPTCHAs or website restrictions.
