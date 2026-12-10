# Delivery validation — December 10, 2026

## Executed
- Original regression suite before UI integration: 20 passed, 1 PostgreSQL test skipped.
- Expanded suite: 32 passed, 1 PostgreSQL test skipped. See terminal summary from delivery; two dependency deprecation warnings.
- TypeScript strict checking and Vite production build: passed.
- Five synthetic fixture cases in each mode (tier1_only, tier2_only, routed): zero failures in all three.
- API tests: cookies/login, request guard, account isolation, draft approval/idempotency, field edit telemetry, status revision conflicts, CRUD and CSV.
- Migration/export tests: additive schema preserves saved records; candidates retain raw source and require curation.
- Agent tests: tool allowlist, repeated-call detection, bounded recovery from tool failure.
- Atomic per-account request budget tested.

## Not verified
- Real Gemini extraction, model availability, billed token usage or cost savings: no live credentials supplied.
- Fifty real manually curated cases: not supplied or fabricated. Five synthetic examples only.
- PostgreSQL integration: no dedicated test database available in this environment.
- Docker image build/run: Docker runtime unavailable here; CI includes a build job.
- Browser end-to-end or visual testing: Playwright present but Chromium missing; browser download blocked with HTTP 403.
- Phoenix collector receipt: no collector connection provided.
- Cloud deployment: Render not connected; no live URL exists.

A successful frontend build and backend tests do not prove live deployment or browser UX. Smoke metrics test harness plumbing and must not be used as resume accuracy claims.
