# Architecture

## 1. System overview

AI JobPilot has three cooperating components:

1. **Web dashboard** — profile, master resume, resume studio, job history, settings and analytics.
2. **Chrome extension** — current-page extraction, field detection, preview and user-triggered autofill.
3. **FastAPI backend** — authentication, persistence, AI orchestration, resume generation and extension APIs.

```mermaid
flowchart TD
    User --> Dashboard[React Dashboard]
    User --> Browser[Chrome Browser]
    Browser --> Extension[Manifest V3 Extension]
    Dashboard --> API[FastAPI Backend]
    Extension --> API
    API --> DB[(PostgreSQL)]
    API --> AI[OpenRouter]
    API --> Resume[Resume Engine]
    Extension --> Page[Current Job Page]
```

## 2. Technology choices

| Layer | Technology |
|---|---|
| Frontend | React, Vite, TypeScript |
| UI | Tailwind CSS, shadcn/ui, Lucide |
| State/data | Zustand, TanStack Query |
| Forms | React Hook Form, Zod |
| Backend | Python 3.11+, FastAPI, Pydantic |
| ORM/migrations | SQLAlchemy 2, Alembic |
| Database | PostgreSQL |
| AI | OpenRouter Chat Completions API |
| Extension | Chrome Manifest V3, TypeScript |
| Resume parsing | PyMuPDF, python-docx |
| DOCX output | python-docx |
| PDF output | LibreOffice headless or another documented converter |
| Tests | Pytest, Vitest, React Testing Library, Playwright |

## 3. Trust boundaries

- The browser page is untrusted.
- The extension sends only necessary extracted job content and field metadata.
- The backend owns OpenRouter credentials and performs AI requests.
- Candidate profile data is private and scoped to the authenticated user.
- The extension never receives the OpenRouter API key.
- AI-generated content is untrusted until validated and, where appropriate, approved by the user.

## 4. Backend service boundaries

- `AuthService`: registration, login, token lifecycle
- `ProfileService`: candidate facts and verification
- `ResumeParserService`: PDF/DOCX extraction
- `JobExtractionService`: normalize page-extracted job content
- `JobAnalysisService`: requirements and evidence matching
- `OpenRouterService`: model calls, retries, response validation
- `ResumeTailoringService`: grounded content generation
- `ResumeDocumentService`: DOCX/PDF generation
- `AnswerGenerationService`: saved-answer lookup and new answer generation
- `FormMappingService`: field classification
- `JobApplicationPreparationService`: orchestration
- `ApplicationTrackingService`: job/application state

## 5. Orchestration

`POST /api/v1/automation/prepare-application` should create a preparation job and return an identifier. Long-running work should use background tasks or a job queue. The extension polls or subscribes to progress using an authenticated endpoint.

Suggested state machine:

```text
CREATED
  -> EXTRACTING
  -> ANALYZING
  -> GENERATING_RESUME
  -> GENERATING_ANSWERS
  -> MAPPING_FIELDS
  -> READY_TO_AUTOFILL
  -> AUTOFILLING
  -> REVIEW_REQUIRED
  -> COMPLETED
```

Failure states should include a safe error code, a user-readable explanation and a retryable flag. Do not fake progress.

## 6. Extension communication

- Content script reads the current page and detects form controls.
- Background service worker coordinates authenticated API calls and tab messaging.
- Popup displays progress and user controls.
- Content script performs autofill only after explicit user action.
- Use message schemas and runtime validation.
- Prefer optional host permissions and request access only when needed.

## 7. Deployment topology

- React frontend on Vercel or equivalent
- FastAPI backend on Render or equivalent
- Managed PostgreSQL
- Private object storage for uploaded/generated files
- HTTPS between all components
- Restrictive CORS and extension origin handling
