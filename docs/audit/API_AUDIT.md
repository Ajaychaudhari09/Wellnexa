# API Audit

- All `/api/*` endpoints validate inputs via Pydantic `Input` (`extra="forbid"`, `allow_inf_nan=False`), returning `422` with structured `{"detail": ..., "fields": [...]}`.
- Standardized error codes verified: `400` (malformed/expired token), `401` (unauthenticated/MFA needed/reuse), `403` (CSRF/role/consent), `404` (missing/IDOR), `409` (slot/email/upload/state/version conflict), `413` (>64KB or >10MB doc), `415` (bad magic bytes), `422` (validation), `429` (rate limit/queue cap).
- OpenAPI/Swagger disabled (`docs_url=None`, `redoc_url=None`, `openapi_url=None`).
