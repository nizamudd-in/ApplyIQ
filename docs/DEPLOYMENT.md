# Deployment

## Environments

Maintain separate local, staging and production configuration.

## Frontend

Deploy the React/Vite app to Vercel or equivalent.

Configure:
- API base URL
- production domain
- authentication cookie/token strategy
- restrictive allowed origins

Do not place private API keys in Vite variables exposed to the browser.

## Backend

Deploy FastAPI to Render or equivalent.

Configure:
- `DATABASE_URL`
- JWT secret
- OpenRouter API key
- allowed frontend origins
- upload limits
- private file storage
- logging level

Use a production ASGI server configuration and health checks.

## Database

Use managed PostgreSQL with:
- automated backups
- restricted network access
- migration workflow
- separate credentials per environment

Run Alembic migrations as a controlled deployment step.

## File storage

Use private object storage in production. Do not rely on ephemeral local disk for durable resume files unless the host provides persistent storage.

## Chrome extension

- Build the Manifest V3 production bundle.
- Verify manifest permissions.
- Test unpacked locally first.
- Provide installation instructions.
- Publish to Chrome Web Store only after privacy disclosures and permission justification are ready.

## Environment variables

See `.env.example`. Never commit actual `.env` files.

## Production checklist

- HTTPS enabled
- CORS restricted
- secrets configured
- database backups enabled
- migrations tested
- upload limits configured
- private storage configured
- ownership tests passing
- AI rate limits enabled
- no secrets in logs
- extension permissions minimized
- error monitoring configured
- smoke test completed
