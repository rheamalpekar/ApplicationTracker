# Inspection and migration plan

The supplied archive contained a virtual environment, macOS metadata, bytecode, duplicate original implementations, and setup documents. Those items are excluded from the delivery. Original tests, license, legacy extraction contract and older evaluation utilities are retained.

Existing tables:
- users: id, email, password hash, failures, locked_until
- sessions: hashed token, user_id, expires
- applications: id, user_id, JSON payload, revision, created

Additive tables in src/telemetry.py:
- extraction_runs: id, user_id, model_used, escalated, escalation_reason, latency_ms, estimated_cost_usd, details JSON, created
- review_drafts: id, user_id, raw_text, ai_json, final_json, created, state, application_id
- user_edit_telemetry: id, user_id, draft_id, field_name, ai_value, user_final_value, was_edited, review_ms
- workflow_events: id, user_id, draft_id, event, created
- request_budgets: id, user_id, count, window

No ALTER or destructive data migration is required. Application payloads optionally gain visa_sponsorship and tech_stack. Original role/requirements names map to role_title/qualifications at the extraction boundary.

Apply to SQLite or Postgres:
```bash
python -m src.migrate --database-url sqlite:///ledger.db
python -m src.migrate --database-url postgresql+psycopg://USER:PASSWORD@HOST/DB
```

Copy a backed-up SQLite database into a NEW empty Postgres database:
```bash
python -m src.migrate --database-url postgresql+psycopg://USER:PASSWORD@HOST/DB --from-sqlite sqlite:///backup.db
```
Copy is transactional and refuses a populated destination. Accounts, password hashes, applications and available telemetry are retained. Sessions are not copied, requiring sign-in again. Compare record counts before switching production DATABASE_URL. Roll back by restoring the old connection and backup; do not erase the original SQLite file.

The original extraction prompt used a fact list with field/value/quote and discarded nonliteral quotes. The new schema requires every field and explicit nulls; verification flags unsupported evidence instead of hiding it. Both APIs remain separately testable.
