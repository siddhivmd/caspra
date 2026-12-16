# Caspra

Open-source cashless stored-value backend: tenants, customers, cards/wristbands, wallets,
double-entry ledger, devices, webhooks. AGPL-3.0.

## Stack
- Backend: Python 3.13, FastAPI, SQLAlchemy (async, asyncpg), PostgreSQL 16, Redis, Celery
  (worker + beat), Alembic.
- Frontend (`web/`): Vue 3 + Vite + TypeScript + Tailwind v4, TanStack Vue Query, Chart.js,
  Remix icons. API types generated from `openapi.json` via `openapi-typescript`.

## Layout
- `app/api/{admin,device,public,v1}/`: three API surfaces plus health; each has `router.py`
  and `endpoints/`.
- `app/api/deps.py`: auth dependencies (admin JWT + permissions, device HMAC, public API keys).
- `app/services/`: business logic (ledger, wallet, card, device_payment, report, ...).
- `app/models/<domain>/`: SQLAlchemy models; `app/schemas/`: Pydantic I/O models.
- `app/core/`: config, security (password hashing, JWT, device HMAC v1/v2), permissions.
- `migrations/versions/`: Alembic migrations.
- `scripts/seed_mock_data.py`: creates a separate demo tenant with 30 days of data.
- `scripts/gen_openapi.py`: writes `openapi.json`.
- `tests/`: `integration/`, `device/`, `ledger/`, `tenant/`, `unit/`, `factories/`.

## Commands
```bash
docker compose up --build             # postgres, redis, migrate, api (:8000), worker, beat
alembic upgrade head
python scripts/seed_mock_data.py --dry-run   # then without --dry-run
python scripts/gen_openapi.py
pytest
ruff check .
cd web && npm install && npm run dev        # http://127.0.0.1:5173
cd web && npm run generate:api && npm run typecheck
```
`.env` is created from `.env.example` and is gitignored. API docs live at `/scalar`,
`/admin/docs`, `/device/docs` and `/public/docs`.

## Conventions
- Money is integer minor units (`amount_minor`, `price_minor`) plus a 3-letter currency.
- Ledger, wallet and auth core are load-bearing: extend them, don't rewrite them.
- Device API requests are HMAC-signed. v2 canonical string:
  `METHOD\nPATH\nDEVICE_ID\nTIMESTAMP\nNONCE\nsha256(body)`, with headers `X-Device-Id`,
  `X-Device-Timestamp`, `X-Device-Nonce`, `X-Device-Signature` and
  `X-Device-Signature-Version: 2`. Per-device secrets are stored Fernet-encrypted.
- Admin routes are guarded with `require_admin_permission(AdminPermission.X)`.
- Ruff: line length 100, py313, isort with force-sort-within-sections.
- Pydantic request models use `extra="forbid"`.
