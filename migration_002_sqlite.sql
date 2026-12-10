-- Generated additive migration; back up first.

CREATE TABLE IF NOT EXISTS extraction_runs (
	id VARCHAR NOT NULL, 
	user_id VARCHAR, 
	model_used VARCHAR, 
	escalated INTEGER, 
	escalation_reason TEXT, 
	latency_ms FLOAT, 
	estimated_cost_usd FLOAT, 
	details TEXT, 
	created FLOAT, 
	PRIMARY KEY (id)
)

;
CREATE INDEX IF NOT EXISTS ix_extraction_runs_user_id ON extraction_runs (user_id);

CREATE TABLE IF NOT EXISTS review_drafts (
	id VARCHAR NOT NULL, 
	user_id VARCHAR, 
	raw_text TEXT, 
	ai_json TEXT, 
	final_json TEXT, 
	created FLOAT, 
	state VARCHAR, 
	application_id VARCHAR, 
	PRIMARY KEY (id)
)

;
CREATE INDEX IF NOT EXISTS ix_review_drafts_user_id ON review_drafts (user_id);

CREATE TABLE IF NOT EXISTS user_edit_telemetry (
	id VARCHAR NOT NULL, 
	user_id VARCHAR, 
	draft_id VARCHAR, 
	field_name VARCHAR, 
	ai_value TEXT, 
	user_final_value TEXT, 
	was_edited INTEGER, 
	review_ms FLOAT, 
	PRIMARY KEY (id)
)

;
CREATE INDEX IF NOT EXISTS ix_user_edit_telemetry_draft_id ON user_edit_telemetry (draft_id);
CREATE INDEX IF NOT EXISTS ix_user_edit_telemetry_user_id ON user_edit_telemetry (user_id);

CREATE TABLE IF NOT EXISTS workflow_events (
	id VARCHAR NOT NULL, 
	user_id VARCHAR, 
	draft_id VARCHAR, 
	event VARCHAR, 
	created FLOAT, 
	PRIMARY KEY (id)
)

;
CREATE INDEX IF NOT EXISTS ix_workflow_events_user_id ON workflow_events (user_id);

CREATE TABLE IF NOT EXISTS request_budgets (
	id VARCHAR NOT NULL, 
	user_id VARCHAR, 
	count INTEGER, 
	window INTEGER, 
	PRIMARY KEY (id)
)

;
CREATE INDEX IF NOT EXISTS ix_request_budgets_user_id ON request_budgets (user_id);