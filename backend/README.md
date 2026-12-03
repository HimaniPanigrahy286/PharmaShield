# PharmaShield Backend

FastAPI modular monolith for the Cold Chain Failure Risk Prediction System.

## Setup

1. Create and activate a virtual environment:
   ```bash
   python -m venv .venv
   source .venv/bin/activate  # Windows: .venv\Scripts\activate
   ```
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Copy `.env.example` to `.env` and fill in environment variables:
   ```bash
   cp .env.example .env
   ```
4. Start local PostgreSQL:
   ```bash
   docker compose up -d postgres
   ```
5. Run database migrations:
   ```bash
   alembic upgrade head
   ```

## Run the API

```bash
uvicorn app.main:app --reload
```

API docs are available at `http://localhost:8000/docs`.

## Run Tests

```bash
pytest
```

## Notes

- The `/api/v1/auth/login` rate limiter (`app/core/rate_limit.py`) is **per-process and in-memory**, keyed by `email + IP`. `X-Forwarded-For` is only trusted when `TRUST_PROXY=true`.
- Environment variables:
  - `CORS_ORIGINS`: comma-separated allowed origins (never `*` with credentials).
  - `TRUST_PROXY`: set `true` behind a trusted reverse proxy (e.g. Render) to read `X-Forwarded-For`.
  - `INITIAL_ADMIN_EMAIL` / `INITIAL_ADMIN_PASSWORD`: optional startup bootstrap for the first admin account if none exists.
  - `TEST_DATABASE_URL`: optional PostgreSQL URL for running `pytest` against PostgreSQL (defaults to in-memory SQLite when unset).


