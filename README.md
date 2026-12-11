# AI Video Drama

A cross-platform AI drama creation studio for developing story worlds, generating short episodic scripts, and producing complete seasons.

## Project status

The repository has moved from planning into the implementation foundation and the first identity/project-management slice.

- Product roadmap: [docs/ROADMAP.md](docs/ROADMAP.md)
- Technical master specification: [docs/TECHNICAL_SPEC.md](docs/TECHNICAL_SPEC.md)
- Implementation backlog: [docs/IMPLEMENTATION_BACKLOG.md](docs/IMPLEMENTATION_BACKLOG.md)
- Authentication decision: [ADR-0003 — OIDC API authentication](docs/adr/0003-oidc-api-authentication.md)
- FastAPI backend scaffold: `backend/`
- Flutter client shell: `apps/mobile/`
- Backend CI workflow: `.github/workflows/backend-ci.yml`
- Flutter CI workflow: `.github/workflows/flutter-ci.yml`

The backend now has asynchronous SQLAlchemy persistence, Alembic migrations verified against PostgreSQL 16 in CI, OIDC access-token validation, local user profiles, owner-scoped project operations, and owner-scoped project create/read/update/archive operations, season and episode create/read/update APIs, and append-only audit events for project, season, and episode mutations. Episodes are numbered 1–120 per season and default to a 180-second target duration. The Flutter app is an initial shell; sign-in and project creation are not yet connected to the API. AI script generation, video generation/rendering, offline synchronization, and production deployment remain unimplemented.

## Proposed architecture

- **Client:** Flutter for iOS, Android, desktop, and web.
- **API:** FastAPI / Python.
- **Persistence:** PostgreSQL; local SQLite cache and outbox for offline work.
- **Identity:** OIDC-compatible identity provider; the API validates RS256 bearer access tokens using the provider's JWKS endpoint.
- **Media:** S3-compatible object storage and FFmpeg-based assembly.
- **Workflows:** Durable asynchronous orchestration for season-scale generation.

## Local development

### Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp ../.env.example .env
uvicorn app.main:app --reload
```

Health endpoint: `http://localhost:8000/api/v1/health`

Configure `OIDC_ISSUER`, `OIDC_AUDIENCE`, and `OIDC_JWKS_URL` in `backend/.env` using your identity provider's application/API settings before calling authenticated routes. The identity provider owns sign-in, refresh-token rotation, and provider logout; the API accepts access tokens and does not store refresh tokens.

Run backend checks from `backend/`:

```bash
ruff check .
pytest
```

### Flutter client

Install the Flutter stable SDK, then:

```bash
cd apps/mobile
flutter pub get
flutter run
```

Run client checks:

```bash
flutter analyze
flutter test
```

## Configuration and secrets

Copy `.env.example` to `backend/.env` for local backend configuration. Never commit secrets, provider API keys, signing credentials, or production environment files.
