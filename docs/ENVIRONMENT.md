# Environment Configuration

Create `.env.example` in the repository root and separate backend/frontend configuration as needed.

```dotenv
# Backend
APP_ENV=development
BACKEND_URL=http://localhost:8000
FRONTEND_URL=http://localhost:5173
DATABASE_URL=postgresql+psycopg://jobpilot:jobpilot@localhost:5432/jobpilot

JWT_SECRET_KEY=replace_with_long_random_secret
JWT_ACCESS_TOKEN_EXPIRE_MINUTES=20
JWT_REFRESH_TOKEN_EXPIRE_DAYS=14

# OpenRouter — backend only
OPENROUTER_API_KEY=
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
OPENROUTER_DEFAULT_MODEL=
OPENROUTER_EXTRACTION_MODEL=
OPENROUTER_ANALYSIS_MODEL=
OPENROUTER_RESUME_MODEL=
OPENROUTER_ANSWER_MODEL=
OPENROUTER_MAPPING_MODEL=

# Uploads
MAX_UPLOAD_SIZE_MB=10
FILE_STORAGE_PATH=./private_uploads

# Optional observability
LOG_LEVEL=INFO
```

## Rules

- `.env` must be gitignored.
- `.env.example` contains placeholders only.
- Do not use `VITE_OPENROUTER_API_KEY`.
- Do not include the OpenRouter key in extension storage.
- Validate required variables at backend startup.
- Fail with a safe, clear error if required secrets are missing.
