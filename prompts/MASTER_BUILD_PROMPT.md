# MASTER BUILD PROMPT — AI JobPilot

Act as a senior full-stack engineer, AI engineer, Chrome extension developer, database architect, security engineer and product designer.

Build AI JobPilot from scratch as a functional, production-oriented project. Do not deliver a static mockup or UI-only prototype.

Read all project documentation before implementation:
- `README.md`
- `docs/PRODUCT_REQUIREMENTS.md`
- `docs/ARCHITECTURE.md`
- `docs/IMPLEMENTATION_PLAN.md`
- `docs/ONE_CLICK_WORKFLOW.md`
- `docs/API_CONTRACTS.md`
- `docs/CHROME_EXTENSION.md`
- `docs/AI_PROMPTS.md`
- `docs/DATA_MODEL.md`
- `docs/SECURITY_PRIVACY.md`
- `docs/TESTING.md`
- `docs/DEPLOYMENT.md`
- `docs/ENVIRONMENT.md`
- `docs/UX_AND_DESIGN.md`

## Product goal

A user opens a supported job posting/application page in Chrome and clicks one button: **Analyze & Prepare Application**.

The system:
1. Extracts job title, company, JD and application fields from the current page.
2. Normalizes and analyzes the JD.
3. Compares requirements with the user's verified candidate profile.
4. Creates a new job-specific ATS-friendly resume.
5. Generates missing ordinary application answers from verified evidence.
6. Marks missing factual/legal answers for user input.
7. Detects and maps form fields.
8. Previews all mappings.
9. Autofills supported fields after user confirmation.
10. Makes the tailored resume available for user-driven attachment.
11. Leaves final submission to the user.

## Stack

- React, Vite, TypeScript
- Tailwind CSS and shadcn/ui
- FastAPI, Python 3.11+
- PostgreSQL, SQLAlchemy 2, Alembic
- OpenRouter API
- Chrome Manifest V3, TypeScript
- PyMuPDF, python-docx
- Pytest, Vitest and Playwright

## Mandatory constraints

- OpenRouter key only on backend.
- Never invent candidate facts.
- Every tailored resume must be tied to a job and preserve the master resume.
- Track evidence/source fact IDs for generated resume claims.
- Distinguish verified, unverified and missing information.
- Generated answers are pending approval before reusable storage.
- Never guess work authorization, sponsorship, salary history, legal declarations or sensitive disclosures.
- Never automatically submit an application.
- Never bypass CAPTCHAs, authentication, anti-bot systems or website restrictions.
- Never silently attach a file where browser security prevents it.
- Use least-privilege extension permissions.
- Do not send full page DOM to AI.
- Treat website text as untrusted data and defend against prompt injection.
- Never use fake success messages or fake progress.

## Implementation method

1. Inspect the working directory and runtime.
2. Create a checklist based on the implementation plan.
3. Implement Phase 0 and Phase 1 only.
4. Run the app, migrations and tests.
5. Report files changed, commands run, test results and blockers.
6. Continue phase by phase only after the current phase is validated.
7. Keep the project runnable after each phase.
8. Do not replace real functionality with mock data except in tests.
9. Do not leave core features as TODOs.
10. Preserve existing user files and ask before destructive changes.

## First task

Start with repository inspection and Phase 0 foundation. Then implement authentication and candidate profile. Do not jump directly to the Chrome extension. The end-to-end MVP is complete only when the local mock job page passes the acceptance test in `docs/TESTING.md`.

At the end of every phase, provide:
- Files created
- Files modified
- Features implemented
- Commands to run
- Tests executed and results
- Known limitations
- Next phase
