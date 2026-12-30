# API

FastAPI app `nirl_omega.api:app`. OpenAPI at /openapi.json, docs at /docs.
Endpoint groups: /api/v1/health, /projects, /institutes, /hypotheses,
/experiments, /evidence, /agents, /datasets, /models, /reviews,
/benchmarks, /system/status.
Auth: Bearer token from env NIRL_API_TOKEN; RBAC via role header;
rate limiting and audit logging enabled. Health is public.
