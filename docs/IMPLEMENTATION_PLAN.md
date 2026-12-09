# Implementation Plan

Build in validated phases. Do not begin browser automation before profile, AI and resume workflows are reliable.

## Phase 0 — Repository and engineering foundation

- Inspect runtime and tools
- Create monorepo structure
- Configure linting, formatting and type checking
- Add `.env.example` and `.gitignore`
- Add Docker Compose for PostgreSQL
- Add README and architecture docs
- Add CI workflow if appropriate

**Exit criteria:** frontend, backend and database start locally; health endpoint works.

## Phase 1 — Authentication and profile

- Registration/login/logout
- Password hashing
- JWT lifecycle
- Protected routes
- SQLAlchemy models and Alembic migrations
- Candidate profile CRUD
- Education, skills, experience, projects and certifications
- Per-fact source and verification status

**Exit criteria:** user can register, log in and create/edit a profile; ownership tests pass.

## Phase 2 — Master resume ingestion

- PDF/DOCX upload
- File validation and size limits
- Text extraction
- Structured extraction proposal
- User review and verification
- Private file storage
- Tests for malformed/empty files

**Exit criteria:** a resume can be uploaded and converted into editable, unverified profile suggestions.

## Phase 3 — OpenRouter foundation and job analysis

- Backend-only OpenRouter client
- Per-task model settings
- Timeouts, rate-limit handling and bounded retries
- Pydantic response validation
- Job description normalization
- Requirements extraction
- Evidence-based skill matching
- AI usage logging

**Exit criteria:** a supplied JD returns validated structured analysis with no fabricated candidate facts.

## Phase 4 — Tailored resume engine

- Resume content schema
- Evidence references for generated claims
- Tailoring prompts
- ATS-friendly templates
- DOCX generation
- PDF conversion with fallback
- Resume versioning
- Preview and download

**Exit criteria:** a job-specific resume is generated, claims are traceable to verified evidence and downloads work.

## Phase 5 — Application answers

- Approved saved-answer lookup
- Deterministic profile answer resolution
- AI-generated answer workflow
- Pending approval state
- Missing-information handling
- Sensitive/legal field policies

**Exit criteria:** ordinary questions can be answered from evidence; unknown factual/legal answers are flagged.

## Phase 6 — Chrome extension extraction

- Manifest V3 setup
- Popup UI
- Background service worker
- Content script
- Optional host permissions
- Current-page job extraction
- JSON-LD/metadata extraction
- Generic DOM extractor
- Platform adapter interface
- Application form field detection

**Exit criteria:** extension extracts a mock job page and supported fields reliably.

## Phase 7 — One-click orchestration and autofill

- Preparation endpoint and job state machine
- Extension progress updates
- Tailored resume generation in workflow
- Answer resolution in workflow
- Field mapping
- Preview/edit/skip
- User-triggered autofill
- React/Vue/Angular-compatible event handling where feasible
- Result reporting
- No submit action

**Exit criteria:** end-to-end mock page test passes from one click through review.

## Phase 8 — Tracking and polish

- Job/application tracker
- Status history
- Notes
- Usage and cost display
- Responsive dashboard
- Accessibility and empty/error states

## Phase 9 — Security and deployment

- Threat review
- Ownership and authorization audit
- Upload hardening
- Secret handling
- CORS and rate limits
- Logging review
- Production migrations
- Deployment configuration
- End-to-end smoke tests

## Development rules

- Implement one phase at a time.
- Run tests after each phase.
- Do not replace real integrations with hardcoded demo data.
- Mock external AI only in tests.
- Keep API contracts synchronized.
- Do not claim a feature works until tested.
- Preserve user data and existing working code.
