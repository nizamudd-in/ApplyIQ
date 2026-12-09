# Chrome Extension — Manifest V3

## Components

```text
extension/
├── manifest.json
├── src/
│   ├── background/
│   │   └── service-worker.ts
│   ├── content/
│   │   ├── page-extractor.ts
│   │   ├── form-detector.ts
│   │   ├── autofill-engine.ts
│   │   └── adapters/
│   ├── popup/
│   ├── options/
│   ├── shared/
│   │   ├── messages.ts
│   │   └── schemas.ts
│   └── api/
│       └── client.ts
└── package.json
```

## Responsibilities

### Content script
- Read relevant visible page content
- Extract job posting details
- Detect supported application controls
- Receive approved autofill mappings
- Fill supported controls only after explicit user action
- Report actual results

### Background service worker
- Coordinate tab and popup messages
- Make authenticated backend requests
- Track workflow state
- Handle extension lifecycle and token/session operations

### Popup
- Show connection status
- Show current job and company
- Provide one-click Analyze & Prepare button
- Display actual workflow progress
- Preview mappings and answers
- Allow edit, skip and confirmation
- Start autofill
- Link/download tailored resume
- Show unresolved fields and failures

## Permissions

Use least privilege:
- `activeTab` where suitable
- `scripting` only if needed
- `storage`
- optional host permissions for the backend and supported sites

Prefer optional host permissions and explain why access is requested. Do not request unrestricted access to all websites by default.

## Field detection

Inspect:
- `label` associations
- `aria-label`
- `aria-labelledby`
- `placeholder`
- `name`
- `id`
- `autocomplete`
- fieldset legend
- nearby visible text

Support:
- text/email/tel/url/number inputs
- textareas
- selects
- radio groups
- checkboxes
- supported custom controls
- file inputs as attachment guidance, not arbitrary silent file injection

Ignore:
- password, OTP, payment and government-ID fields
- hidden/invisible/disabled elements
- unrelated controls
- fields that contain unrelated sensitive data

## Autofill behavior

- Show every proposed mapping before filling.
- Require user confirmation.
- Allow per-field edit and skip.
- Dispatch appropriate bubbling input/change events.
- Support common framework-controlled inputs where possible.
- Verify values after setting them.
- Never click submit or final application buttons.
- Never claim success without reading back/confirming the value.

## Dynamic forms

Use MutationObserver conservatively to detect added fields. Avoid repeated full-page scans and duplicate mappings. Re-scan after user navigation between application steps, but do not automatically advance or submit.

## File attachment limitation

Browser security restricts programmatic assignment of arbitrary local files to file input controls. Generate the resume, provide a download, and guide the user to attach it. Use a browser-supported user-initiated flow only when available. Report `USER_ACTION_REQUIRED` otherwise.

## Security

- Never store OpenRouter API keys in the extension.
- Store only necessary session credentials using appropriate Chrome storage practices.
- Use short-lived/revocable extension sessions where possible.
- Do not send full page DOM to AI.
- Validate messages between popup, service worker and content script.
- Treat webpage content as untrusted data.
