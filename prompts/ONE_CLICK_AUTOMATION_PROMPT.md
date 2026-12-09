# Focused Build Prompt — One-Click Automation

Implement the complete one-click workflow described in `docs/ONE_CLICK_WORKFLOW.md` and `docs/CHROME_EXTENSION.md`.

The extension popup must have a primary action: **Analyze & Prepare Application**.

On click:
1. Extract current-page job content using structured metadata, platform adapters and visible DOM.
2. Detect supported application form fields.
3. Send minimal, validated page content and field metadata to the backend.
4. Create or reuse the normalized job record.
5. Analyze requirements against the authenticated user's verified profile.
6. Generate a new tailored resume for this job.
7. Generate answers for unanswered ordinary questions using verified evidence.
8. Mark missing factual/legal answers as `NEEDS_USER_INPUT`.
9. Return field mappings and actual preparation status.
10. Show a review screen.
11. Autofill supported fields only after explicit user confirmation.
12. Report exact successes, failures and skipped fields.
13. Provide the tailored resume for user-driven attachment.
14. Never click submit.

Implement a state machine, idempotency, timeout/retry behavior, cancellation and clear error recovery. Do not fake progress. Build a local mock job page and prove the complete workflow with an end-to-end test.
