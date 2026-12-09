# Security and Privacy

## Sensitive data

Job applications may contain contact details, employment history and sensitive declarations. Collect only what is needed.

## Secrets

- OpenRouter key belongs on the backend only.
- Never embed API keys in frontend code or extension bundles.
- Never log authorization headers, keys or full resume content.
- If users can supply their own API key, encrypt it at rest using a managed secret/key mechanism.
- Prefer environment-based service credentials for a single-user/private deployment.

## Authentication and authorization

- Hash passwords with Argon2.
- Use short-lived access tokens and secure refresh-token handling.
- Revoke extension sessions.
- Enforce ownership checks on every database access.
- Use HTTPS in production.
- Restrict CORS to known frontend origins.
- Rate-limit login and AI endpoints.

## File upload security

- Enforce size limits.
- Validate file extension and actual file type.
- Reject malformed files.
- Store files outside public web roots.
- Use randomized storage keys.
- Consider malware scanning.
- Avoid serving uploads as executable content.
- Use short-lived download links where applicable.

## Browser extension

- Least-privilege permissions.
- Prefer optional host permissions.
- No unrestricted browsing access unless justified and explicitly requested.
- Do not inspect password, OTP, payment or government-ID fields.
- Do not send full DOM to AI.
- Use strict message schemas.
- Never submit forms.
- Do not bypass CAPTCHAs, anti-bot systems or site restrictions.

## AI data handling

- Send only the minimum context required.
- Treat job pages as untrusted input.
- Defend against prompt injection.
- Validate all AI output.
- Ground resume claims in candidate fact IDs.
- Mark generated answers pending approval.
- Never guess legal or sensitive declarations.

## Logging

Log:
- request ID
- task type
- model
- latency
- token counts
- status and safe error code

Do not log:
- API keys
- passwords
- full resumes
- full candidate profiles
- sensitive application answers

## User controls

Provide:
- data export
- account deletion
- resume deletion
- answer deletion
- extension session revocation
- clear AI usage disclosure
