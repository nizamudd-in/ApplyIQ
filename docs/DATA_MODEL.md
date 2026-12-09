# Data Model

Use UUID primary keys, UTC timestamps, foreign keys, indexes and user ownership.

## Main tables

### users
- id
- email (unique)
- password_hash
- is_active
- created_at
- updated_at

### candidate_profiles
- id
- user_id
- full_name
- email
- phone
- location
- professional_summary
- links_json
- preferences_json
- created_at
- updated_at

### candidate_facts
A normalized provenance layer is recommended for important facts:
- id
- user_id
- category
- value_json
- source_type (`USER_ENTERED`, `MASTER_RESUME`, `OTHER`)
- source_reference
- verification_status (`UNVERIFIED`, `VERIFIED`, `REJECTED`)
- verified_at
- created_at

### education
- id, user_id, institution, degree, field_of_study
- start_date, end_date, graduation_date
- source_fact_ids

### skills
- id, user_id, name, proficiency (optional)
- verification_status
- source_fact_ids

### experiences
- id, user_id, organization, role, employment_type
- start_date, end_date, description
- source_fact_ids

### projects
- id, user_id, name, description, technologies, links
- source_fact_ids

### certifications
- id, user_id, name, issuer, issue_date, expiry_date
- source_fact_ids

### master_resumes
- id, user_id, original_filename, storage_key, mime_type
- file_size, parsed_text_reference, created_at

### jobs
- id, user_id, normalized_url, job_url, application_url
- title, company, location, employment_type, description
- extraction_source, extraction_confidence, created_at

### job_analyses
- id, user_id, job_id
- required_skills_json, preferred_skills_json
- responsibilities_json, requirements_json
- matches_json, missing_json, unverified_json
- keyword_coverage, created_at

### tailored_resumes
- id, user_id, job_id, master_resume_id
- version, content_json, docx_storage_key, pdf_storage_key
- validation_report_json, created_at

### application_answers
- id, user_id, job_id (nullable)
- question, answer, source_type
- status (`PENDING`, `APPROVED`, `REJECTED`)
- supporting_fact_ids, created_at, updated_at

### applications
- id, user_id, job_id, tailored_resume_id
- status, applied_at, notes, created_at, updated_at

### preparations
- id, user_id, job_id, status, progress_json
- error_code, created_at, updated_at

### autofill_logs
- id, user_id, preparation_id, field_id
- result, mapping_source, confidence, created_at

### ai_settings
- id, user_id, task, model, encrypted_api_key_reference (optional)
- temperature, max_tokens, updated_at

### ai_usage_logs
- id, user_id, task, model, prompt_tokens, completion_tokens
- latency_ms, estimated_cost, status, created_at

## Data rules

- Every user-owned record must be queried with `user_id`.
- Do not expose raw storage keys.
- Store generated resumes separately from the master resume.
- Preserve resume versions.
- Keep supporting fact IDs for generated claims.
- Encrypt user-provided provider credentials at rest if stored.
- Never store secrets in usage logs.
