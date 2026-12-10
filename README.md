# Application Ledger

A student career workspace with React/TypeScript, FastAPI, Gemini extraction, evidence verification, review telemetry, and an evaluation CLI. The original Streamlit interface remains available.

## What changed

- FastAPI serves the compiled React frontend from the same origin. Cookie sessions reuse the original account store.
- Student-focused login page, editable applications, manual entry, CSV export, search, stage filtering, and status dropdowns with distinct card colors.
- Strict structured extraction: all nine fields carry value, evidence_quote, confidence. Unknown values are null.
- Normalized exact quote matching followed by fuzzy substring alignment at 0.90; quotes shorter than 24 characters require exact matching. Quote presence is provenance, **not semantic entailment**.
- Routing runs a configurable fast model, then a configurable heavy model for invalid JSON, missing fields, any ungrounded critical field, or mean effective confidence below .80. Missing/null fields contribute zero, so sparse postings often escalate. No automatic save, including after escalation.
- Bounded two-model attempts, 30-second per-call timeout, no escalation on authentication/quota errors, 120,000-character source limit, and shared per-account API admission budgets.
- Atomic review approval stores application, final values, and per-field edit telemetry together. Idempotent repeat saves return the existing application.
- Explicit regenerate/discard events and review duration. Stale reviews older than 24 hours are reported separately; closing a browser is not proof of abandonment.
- Function-calling agent can only extract and perform lexical resume analysis. No arbitrary URLs, file access, SQL, messages, or autonomous saves. Empty tool arguments are mandatory. Duplicate calls and four-step budget terminate loops; tool failures become structured observations. Planner failures terminate safely.
- Resume text / TXT upload: lexical requirement coverage and missing keywords. Sponsorship statements require human interpretation; this is not an eligibility classifier.

## Run

Python 3.12 and Node 22:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt pytest
export DATABASE_URL=sqlite:///ledger.db
export COOKIE_SECURE=false
export GEMINI_API_KEY=your-key
cd frontend
npm ci
npm run build
cd ..
uvicorn src.api:app --host 0.0.0.0 --port 8000
```

Open http://localhost:8000. Environment values must be exported; .env.example is documentation, not automatically loaded.
For frontend development run `npm run dev` in frontend and set PUBLIC_ORIGIN=http://localhost:5173.
For the retained UI: `streamlit run application_tracker.py`.

## Deploy on Render

The root Dockerfile compiles React in Node and serves it from a non-root Python container. render.yaml provisions one Docker web service and one private PostgreSQL database. These plans incur provider charges; inspect Render's current estimate before creating resources.

1. Put this source in your GitHub repository.
2. In Render, create a Blueprint from that repository and review render.yaml.
3. Supply GEMINI_API_KEY. COOKIE_SECURE=true is configured for HTTPS.
4. Confirm the model IDs available to your key, overriding TIER1_MODEL/TIER2_MODEL as needed.
5. Set MODEL_PRICES_JSON using verified current per-million input/output token prices.
6. Check /api/health, registration, extraction, review, save, status updates and account isolation.
7. Enable backups and decide retention policies for postings, resumes, and telemetry before inviting a broad beta.

No cloud service has been deployed by this package itself. No API keys are included.
Database URL conversion for Render's postgresql:// URL happens in src/api.py.
The CI job builds Docker and exercises PostgreSQL; local delivery checks cannot claim these passed unless their runtimes were available.

## Database migration

See MIGRATIONS.md. Existing users, sessions and application JSON stay compatible. New visa_sponsorship / tech_stack properties are optional JSON keys.
Back up the original database before migrating. Startup uses idempotent additive SQLAlchemy create_all; existing tables are not destructively rewritten.

## Evaluation

```bash
python -m pytest -q
python -m evals.run_eval --smoke --limit 5
python -m evals.run_eval --mode tier1_only --dataset evals/golden_dataset.jsonl
python -m evals.run_eval --mode tier2_only --dataset evals/golden_dataset.jsonl
python -m evals.run_eval --mode routed --dataset evals/golden_dataset.jsonl
```

Reports include field P/R/F1, accuracy counts, omissions, hallucinations, quote grounding, escalation, mean/P95 latency, and estimated cost per 100 postings. Reports are timestamped JSON and Markdown. --min-f1 can fail CI below a chosen macro-F1 threshold. Zero-support fields have F1=0; inspect support counts and exact_match rather than presenting the macro score without context. Omissions/hallucinations use all case-field pairs as denominator.

The five supplied cases are **synthetic fixture replays**, not 50 real verified postings and not evidence of model accuracy. Their mock_response is only used by --smoke. Multi-role rejection, malformed responses and routing failure paths are unit tested. Add real, consented examples and curate them before using results in a resume.

Export saved reviews:
```bash
python -m evals.build_dataset --database-url sqlite:///ledger.db --user-id ACCOUNT_ID --output evals/candidates.jsonl
```
The exporter intentionally marks candidates verified=false, because a saved review is not automatically golden truth. Manually curate each output, remove private data, add tags and set verified=true. Legacy rows without raw source cannot be exported. The runner rejects unverified records.

Matching uses normalized categorical equality and maximum bipartite fuzzy matching for lists, preventing duplicate predictions from claiming the same truth. These are lexical metrics, not embedding-based semantic judgments.
Set MODEL_PRICES_JSON, e.g. a mapping from each actual model ID to {"input": price_per_million, "output": price_per_million}. Unconfigured/incomplete costs remain null, never zero. Output tokens include reasoning tokens when provided. Failed calls may have unknown billed usage; estimates are not invoices.

## Telemetry and tracing

/api/insights exposes only the signed-in user's metrics. It includes edit rates by field, review times, explicit events, stale review count, routing and latency.
For Phoenix, set OTEL_EXPORTER_OTLP_ENDPOINT to an authorized OTLP/HTTP collector and optionally OTEL_EXPORTER_OTLP_HEADERS. src/tracing.py emits run metadata and token counts; it excludes posting/resume contents. No collector is bundled. Collector delivery has not been verified here.

Review drafts retain posting text. Resume analysis is processed transiently; it is not stored. Use a retention policy before collecting classmates' data. Authentication supports password hashing, session expiry, per-account failed-login lockout, HttpOnly cookies, origin/request guards, and tenant-scoped queries. Email verification/password recovery and a distributed edge IP limiter remain deployment hardening work.

## Layout

- ledger.py: existing persistence / authentication compatibility contract
- extraction.py: retained original extraction API for regression compatibility
- application_tracker.py: retained Streamlit interface with routed extraction
- src/: production API, schema, routing, verification, telemetry, tools, migrations, tracing
- frontend/: React/TypeScript workspace
- evals/: golden format, exporter, metrics, runner and synthetic reports
- tests/: original regression suite and new behavior tests
- scripts/, evaluation/: retained previous benchmark tools/data

See VALIDATION.md for checks actually run. Never claim 98% accuracy or a cost reduction until measured on curated live cases.
