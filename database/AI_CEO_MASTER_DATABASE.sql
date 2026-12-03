-- AI-CEO CANONICAL MASTER DATABASE SQL / FRESH POSTGRESQL INSTALL ONLY
-- Complete schema for an EMPTY database. No ALTER upgrades or migrations.
-- Derived from all current SQLAlchemy application models; never run over existing data.
-- SQLite local tests use the same declarative metadata without PostgreSQL-specific SQL.

CREATE TABLE scheduler_workers (
	id VARCHAR(36) NOT NULL, 
	started_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	last_seen_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	capabilities JSON NOT NULL, 
	PRIMARY KEY (id)
);

CREATE TABLE spend_buckets (
	id VARCHAR(36) NOT NULL, 
	scope VARCHAR(12) NOT NULL, 
	scope_id VARCHAR(36) NOT NULL, 
	period VARCHAR(10) NOT NULL, 
	window_key VARCHAR(30) NOT NULL, 
	held_micro BIGINT NOT NULL, 
	spent_micro BIGINT NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (scope, scope_id, period, window_key), 
	CHECK (held_micro >= 0 AND spent_micro >= 0)
);

CREATE TABLE users (
	id VARCHAR(36) NOT NULL, 
	email VARCHAR(254) NOT NULL, 
	password_hash TEXT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id)
);

CREATE TABLE workspaces (
	id VARCHAR(36) NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	state VARCHAR(16) NOT NULL, 
	revision INTEGER NOT NULL, 
	configuration JSON NOT NULL, 
	authority_cutoff TIMESTAMP WITH TIME ZONE, 
	last_dispatch_at TIMESTAMP WITH TIME ZONE, 
	created_by VARCHAR(36), 
	request_key VARCHAR(128), 
	request_hash VARCHAR(64), 
	receipt_sequence INTEGER NOT NULL, 
	receipt_hash VARCHAR(64), 
	org_revision INTEGER NOT NULL, 
	org_receipt_sequence INTEGER NOT NULL, 
	org_receipt_hash VARCHAR(64), 
	human_revision INTEGER NOT NULL, 
	human_number_counter INTEGER NOT NULL, 
	objective_revision INTEGER NOT NULL, 
	objective_receipt_sequence INTEGER NOT NULL, 
	objective_receipt_hash VARCHAR(64), 
	portfolio_revision INTEGER NOT NULL, 
	portfolio_receipt_sequence INTEGER NOT NULL, 
	portfolio_receipt_hash VARCHAR(64), 
	workforce_intelligence_revision INTEGER NOT NULL, 
	workforce_intelligence_sequence INTEGER NOT NULL, 
	workforce_intelligence_digest VARCHAR(64), 
	finance_revision INTEGER NOT NULL, 
	finance_receipt_sequence INTEGER NOT NULL, 
	finance_receipt_digest VARCHAR(64), 
	executive_revision INTEGER NOT NULL, 
	executive_receipt_sequence INTEGER NOT NULL, 
	executive_receipt_digest VARCHAR(64), 
	strategy_revision INTEGER NOT NULL, 
	strategy_receipt_sequence INTEGER NOT NULL, 
	strategy_receipt_digest VARCHAR(64), 
	opportunity_revision INTEGER NOT NULL, 
	opportunity_receipt_sequence INTEGER NOT NULL, 
	opportunity_receipt_digest VARCHAR(64), 
	market_revision INTEGER NOT NULL, 
	market_receipt_sequence INTEGER NOT NULL, 
	market_receipt_digest VARCHAR(64), 
	financial_intelligence_revision INTEGER NOT NULL, 
	financial_intelligence_sequence INTEGER NOT NULL, 
	financial_intelligence_digest VARCHAR(64), 
	business_intelligence_revision INTEGER NOT NULL, 
	business_intelligence_sequence INTEGER NOT NULL, 
	business_intelligence_digest VARCHAR(64), 
	risk_intelligence_revision INTEGER NOT NULL, 
	risk_intelligence_sequence INTEGER NOT NULL, 
	risk_intelligence_digest VARCHAR(64), 
	product_innovation_revision INTEGER NOT NULL, 
	product_innovation_sequence INTEGER NOT NULL, 
	product_innovation_digest VARCHAR(64), 
	sales_revision INTEGER NOT NULL, 
	sales_receipt_sequence INTEGER NOT NULL, 
	sales_receipt_digest VARCHAR(64), 
	executive_reporting_revision INTEGER NOT NULL, 
	executive_reporting_sequence INTEGER NOT NULL, 
	executive_reporting_digest VARCHAR(64), 
	optimization_revision INTEGER NOT NULL, 
	optimization_sequence INTEGER NOT NULL, 
	optimization_digest VARCHAR(64), 
	governance_revision INTEGER NOT NULL, 
	governance_sequence INTEGER NOT NULL, 
	governance_digest VARCHAR(64), 
	verification_revision INTEGER NOT NULL, 
	verification_sequence INTEGER NOT NULL, 
	verification_digest VARCHAR(64), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_company_create_request UNIQUE (created_by, request_key), 
	FOREIGN KEY(created_by) REFERENCES users (id)
);

CREATE TABLE audit_events (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36), 
	run_id VARCHAR(36), 
	event_type VARCHAR(80) NOT NULL, 
	payload JSON NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id)
);

CREATE TABLE benchmark_campaigns (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	creator_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	spec JSON NOT NULL, 
	spec_digest VARCHAR(64) NOT NULL, 
	state VARCHAR(20) NOT NULL, 
	revision INTEGER NOT NULL, 
	receipt_seq INTEGER NOT NULL, 
	receipt_head VARCHAR(64), 
	final_digest VARCHAR(64), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	finalized_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_benchmark_campaign_key UNIQUE (workspace_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(creator_id) REFERENCES users (id)
);

CREATE TABLE bi_datasets (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	spec JSON NOT NULL, 
	spec_digest VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_bi_dataset_request UNIQUE (workspace_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE bi_pipeline_runs (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	spec JSON NOT NULL, 
	spec_digest VARCHAR(64) NOT NULL, 
	result JSON NOT NULL, 
	result_digest VARCHAR(64) NOT NULL, 
	source_digest VARCHAR(64) NOT NULL, 
	state VARCHAR(20) NOT NULL, 
	revision INTEGER NOT NULL, 
	check_count INTEGER NOT NULL, 
	reviewed_by VARCHAR(36), 
	reviewed_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_bi_pipeline_request UNIQUE (workspace_id, request_key), 
	CONSTRAINT ck_bi_pipeline_bound CHECK (check_count BETWEEN 1 AND 3), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	FOREIGN KEY(reviewed_by) REFERENCES users (id)
);

CREATE TABLE bi_receipts (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	seq INTEGER NOT NULL, 
	kind VARCHAR(48) NOT NULL, 
	payload JSON NOT NULL, 
	previous_digest VARCHAR(64), 
	digest VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_bi_receipt_sequence UNIQUE (workspace_id, seq), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE company_invitations (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	email VARCHAR(254) NOT NULL, 
	role VARCHAR(20) NOT NULL, 
	token_hash VARCHAR(64) NOT NULL, 
	request_key VARCHAR(128) NOT NULL, 
	request_hash VARCHAR(64) NOT NULL, 
	state VARCHAR(16) NOT NULL, 
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	accepted_user_id VARCHAR(36), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_company_invitation_request UNIQUE (workspace_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	UNIQUE (token_hash), 
	FOREIGN KEY(accepted_user_id) REFERENCES users (id)
);

CREATE TABLE company_receipts (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	seq INTEGER NOT NULL, 
	kind VARCHAR(40) NOT NULL, 
	payload JSON NOT NULL, 
	digest VARCHAR(64) NOT NULL, 
	previous_digest VARCHAR(64), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_company_receipt_seq UNIQUE (workspace_id, seq), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE customer_receipts (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	seq INTEGER NOT NULL, 
	event VARCHAR(60) NOT NULL, 
	payload JSON NOT NULL, 
	previous_digest VARCHAR(64), 
	digest VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_customer_receipt_seq UNIQUE (workspace_id, seq), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE customer_tickets (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	spec JSON NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	category VARCHAR(30) NOT NULL, 
	priority VARCHAR(3) NOT NULL, 
	triage_note VARCHAR(700), 
	escalation_note VARCHAR(700), 
	resolution_note VARCHAR(1000), 
	resolution_reference VARCHAR(500), 
	revision INTEGER NOT NULL, 
	first_response_due_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	resolution_due_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	first_response_reported_at TIMESTAMP WITH TIME ZONE, 
	escalated_at TIMESTAMP WITH TIME ZONE, 
	resolved_at TIMESTAMP WITH TIME ZONE, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_customer_ticket_request UNIQUE (workspace_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE executive_receipts (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	seq INTEGER NOT NULL, 
	kind VARCHAR(48) NOT NULL, 
	payload JSON NOT NULL, 
	previous_digest VARCHAR(64), 
	digest VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_executive_receipt_seq UNIQUE (workspace_id, seq), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE executive_report_policies (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	spec JSON NOT NULL, 
	spec_digest VARCHAR(64) NOT NULL, 
	state VARCHAR(20) NOT NULL, 
	revision INTEGER NOT NULL, 
	next_due_at TIMESTAMP WITH TIME ZONE, 
	last_due_at TIMESTAMP WITH TIME ZONE, 
	reviewed_by VARCHAR(36), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_ex_report_policy_request UNIQUE (workspace_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	FOREIGN KEY(reviewed_by) REFERENCES users (id)
);

CREATE TABLE executive_report_receipts (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	seq INTEGER NOT NULL, 
	kind VARCHAR(48) NOT NULL, 
	payload JSON NOT NULL, 
	previous_digest VARCHAR(64), 
	digest VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_ex_report_receipt_sequence UNIQUE (workspace_id, seq), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE finance_categories (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	code VARCHAR(24) NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	kind VARCHAR(12) NOT NULL, 
	state VARCHAR(16) NOT NULL, 
	revision INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_finance_category_code UNIQUE (workspace_id, code), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id)
);

CREATE TABLE finance_receipts (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	seq INTEGER NOT NULL, 
	kind VARCHAR(48) NOT NULL, 
	payload JSON NOT NULL, 
	previous_digest VARCHAR(64), 
	digest VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_finance_receipt_seq UNIQUE (workspace_id, seq), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE financial_analyses (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	spec JSON NOT NULL, 
	spec_digest VARCHAR(64) NOT NULL, 
	snapshot JSON NOT NULL, 
	snapshot_digest VARCHAR(64) NOT NULL, 
	state VARCHAR(20) NOT NULL, 
	revision INTEGER NOT NULL, 
	reviewed_by VARCHAR(36), 
	reviewed_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_finintel_analysis_key UNIQUE (workspace_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	FOREIGN KEY(reviewed_by) REFERENCES users (id)
);

CREATE TABLE financial_intelligence_receipts (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	seq INTEGER NOT NULL, 
	kind VARCHAR(48) NOT NULL, 
	payload JSON NOT NULL, 
	previous_digest VARCHAR(64), 
	digest VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_finintel_receipt_sequence UNIQUE (workspace_id, seq), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE governance_policies (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	creator_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	action VARCHAR(50) NOT NULL, 
	resource_id VARCHAR(36) NOT NULL, 
	rule JSON NOT NULL, 
	rule_digest VARCHAR(64) NOT NULL, 
	state VARCHAR(18) NOT NULL, 
	revision INTEGER NOT NULL, 
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	revoked_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_gov_policy_key UNIQUE (workspace_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(creator_id) REFERENCES users (id)
);

CREATE TABLE governance_receipts (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	seq INTEGER NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	kind VARCHAR(70) NOT NULL, 
	payload JSON NOT NULL, 
	previous_digest VARCHAR(64), 
	digest VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_gov_receipt_seq UNIQUE (workspace_id, seq), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE graph_definitions (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	version INTEGER NOT NULL, 
	definition JSON NOT NULL, 
	digest VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_graph_version UNIQUE (workspace_id, name, version), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id)
);

CREATE TABLE interview_receipts (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36), 
	actor_kind VARCHAR(24) NOT NULL, 
	seq INTEGER NOT NULL, 
	event VARCHAR(80) NOT NULL, 
	payload JSON NOT NULL, 
	previous_digest VARCHAR(64), 
	digest VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_interview_receipt_seq UNIQUE (workspace_id, seq), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE local_execution_policies (
	workspace_id VARCHAR(36) NOT NULL, 
	revision INTEGER NOT NULL, 
	mode VARCHAR(20) NOT NULL, 
	allow_remote_fallback BOOLEAN NOT NULL, 
	memory_reserve_mb INTEGER NOT NULL, 
	max_parallel_local INTEGER NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (workspace_id), 
	CHECK (mode IN ('standard','prefer_local','offline_only')), 
	CHECK (memory_reserve_mb BETWEEN 128 AND 65536), 
	CHECK (max_parallel_local BETWEEN 1 AND 16), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id)
);

CREATE TABLE login_sessions (
	id VARCHAR(36) NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	token_hash VARCHAR(64) NOT NULL, 
	csrf_hash VARCHAR(64) NOT NULL, 
	selected_workspace_id VARCHAR(36), 
	scope_revision INTEGER NOT NULL, 
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	FOREIGN KEY(selected_workspace_id) REFERENCES workspaces (id)
);

CREATE TABLE market_receipts (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	seq INTEGER NOT NULL, 
	kind VARCHAR(48) NOT NULL, 
	payload JSON NOT NULL, 
	previous_digest VARCHAR(64), 
	digest VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_market_receipt_sequence UNIQUE (workspace_id, seq), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE market_subjects (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	kind VARCHAR(20) NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	market VARCHAR(200) NOT NULL, 
	geography VARCHAR(100) NOT NULL, 
	description TEXT NOT NULL, 
	spec_digest VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_market_subject_key UNIQUE (workspace_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE marketing_campaigns (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	spec JSON NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	revision INTEGER NOT NULL, 
	reviewed_digest VARCHAR(64), 
	review_note VARCHAR(700), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_marketing_campaign_key UNIQUE (workspace_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE marketing_receipts (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	seq INTEGER NOT NULL, 
	event VARCHAR(50) NOT NULL, 
	payload JSON NOT NULL, 
	previous_digest VARCHAR(64), 
	digest VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_marketing_receipt_seq UNIQUE (workspace_id, seq), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE mcp_connections (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	endpoint VARCHAR(600) NOT NULL, 
	token_env VARCHAR(120), 
	enabled BOOLEAN NOT NULL, 
	discovered_tools JSON NOT NULL, 
	checked_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id)
);

CREATE TABLE memberships (
	id VARCHAR(36) NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	role VARCHAR(20) NOT NULL, 
	revision INTEGER NOT NULL, 
	authority_cutoff TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	UNIQUE (user_id, workspace_id), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id)
);

CREATE TABLE objective_receipts (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	seq INTEGER NOT NULL, 
	kind VARCHAR(48) NOT NULL, 
	payload JSON NOT NULL, 
	previous_digest VARCHAR(64), 
	digest VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_objective_receipt_seq UNIQUE (workspace_id, seq), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE opportunity_cases (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	brief JSON NOT NULL, 
	brief_digest VARCHAR(64) NOT NULL, 
	observed JSON NOT NULL, 
	source_digest VARCHAR(64) NOT NULL, 
	options JSON NOT NULL, 
	state VARCHAR(24) NOT NULL, 
	selected_option VARCHAR(24), 
	wave INTEGER NOT NULL, 
	revision INTEGER NOT NULL, 
	reviewed_by VARCHAR(36), 
	reviewed_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_opportunity_request UNIQUE (workspace_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	FOREIGN KEY(reviewed_by) REFERENCES users (id)
);

CREATE TABLE opportunity_receipts (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	seq INTEGER NOT NULL, 
	kind VARCHAR(48) NOT NULL, 
	payload JSON NOT NULL, 
	previous_digest VARCHAR(64), 
	digest VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_opportunity_receipt_seq UNIQUE (workspace_id, seq), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE optimization_cases (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	spec JSON NOT NULL, 
	baseline JSON NOT NULL, 
	baseline_digest VARCHAR(64) NOT NULL, 
	state VARCHAR(20) NOT NULL, 
	revision INTEGER NOT NULL, 
	reviewed_by VARCHAR(36), 
	reviewed_at TIMESTAMP WITH TIME ZONE, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_optimization_case_key UNIQUE (workspace_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	FOREIGN KEY(reviewed_by) REFERENCES users (id)
);

CREATE TABLE optimization_receipts (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	seq INTEGER NOT NULL, 
	kind VARCHAR(48) NOT NULL, 
	payload JSON NOT NULL, 
	previous_digest VARCHAR(64), 
	digest VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_optimization_receipt_seq UNIQUE (workspace_id, seq), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE org_departments (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	parent_id VARCHAR(36), 
	name VARCHAR(120) NOT NULL, 
	description VARCHAR(1000) NOT NULL, 
	responsibilities JSON NOT NULL, 
	state VARCHAR(16) NOT NULL, 
	revision INTEGER NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(parent_id) REFERENCES org_departments (id)
);

CREATE TABLE org_receipts (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	seq INTEGER NOT NULL, 
	kind VARCHAR(48) NOT NULL, 
	payload JSON NOT NULL, 
	digest VARCHAR(64) NOT NULL, 
	previous_digest VARCHAR(64), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_org_receipt_seq UNIQUE (workspace_id, seq), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE portfolio_dependencies (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	dependent_kind VARCHAR(12) NOT NULL, 
	dependent_id VARCHAR(36) NOT NULL, 
	prerequisite_kind VARCHAR(12) NOT NULL, 
	prerequisite_id VARCHAR(36) NOT NULL, 
	created_by VARCHAR(36) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_portfolio_dependency UNIQUE (workspace_id, dependent_kind, dependent_id, prerequisite_kind, prerequisite_id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(created_by) REFERENCES users (id)
);

CREATE TABLE portfolio_receipts (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	seq INTEGER NOT NULL, 
	kind VARCHAR(48) NOT NULL, 
	payload JSON NOT NULL, 
	previous_digest VARCHAR(64), 
	digest VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_portfolio_receipt_seq UNIQUE (workspace_id, seq), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE product_receipts (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	seq INTEGER NOT NULL, 
	kind VARCHAR(48) NOT NULL, 
	payload JSON NOT NULL, 
	previous_digest VARCHAR(64), 
	digest VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_product_receipt_sequence UNIQUE (workspace_id, seq), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE projects (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	description TEXT NOT NULL, 
	kind VARCHAR(20) NOT NULL, 
	budget_micro_usd BIGINT NOT NULL, 
	held_micro_usd BIGINT NOT NULL, 
	spent_micro_usd BIGINT NOT NULL, 
	published_artifact JSON, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CHECK (budget_micro_usd >= 0 AND held_micro_usd >= 0 AND spent_micro_usd >= 0), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id)
);

CREATE TABLE providers (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	category VARCHAR(30) NOT NULL, 
	base_url TEXT NOT NULL, 
	model VARCHAR(200) NOT NULL, 
	api_key_env VARCHAR(100), 
	input_micro_per_million BIGINT NOT NULL, 
	output_micro_per_million BIGINT NOT NULL, 
	pricing_confirmed BOOLEAN NOT NULL, 
	enabled BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id)
);

CREATE TABLE recruitment_jobs (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	spec JSON NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	revision INTEGER NOT NULL, 
	content_digest VARCHAR(64) NOT NULL, 
	reviewed_by VARCHAR(36), 
	reviewed_at TIMESTAMP WITH TIME ZONE, 
	review_note VARCHAR(700), 
	posting_channel VARCHAR(32), 
	posting_reference VARCHAR(500), 
	posting_reported_at TIMESTAMP WITH TIME ZONE, 
	closure_note VARCHAR(700), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_recruitment_job_key UNIQUE (workspace_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	FOREIGN KEY(reviewed_by) REFERENCES users (id)
);

CREATE TABLE recruitment_receipts (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	seq INTEGER NOT NULL, 
	event VARCHAR(60) NOT NULL, 
	payload JSON NOT NULL, 
	previous_digest VARCHAR(64), 
	digest VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_recruitment_receipt_seq UNIQUE (workspace_id, seq), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE risk_cases (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	spec JSON NOT NULL, 
	spec_digest VARCHAR(64) NOT NULL, 
	original_evidence JSON NOT NULL, 
	original_digest VARCHAR(64) NOT NULL, 
	state VARCHAR(20) NOT NULL, 
	revision INTEGER NOT NULL, 
	reviewed_by VARCHAR(36), 
	reviewed_at TIMESTAMP WITH TIME ZONE, 
	closed_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_risk_case_request UNIQUE (workspace_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	FOREIGN KEY(reviewed_by) REFERENCES users (id)
);

CREATE TABLE risk_receipts (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	seq INTEGER NOT NULL, 
	kind VARCHAR(48) NOT NULL, 
	payload JSON NOT NULL, 
	previous_digest VARCHAR(64), 
	digest VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_risk_receipt_seq UNIQUE (workspace_id, seq), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE sales_accounts (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	identity_key VARCHAR(64) NOT NULL, 
	details JSON NOT NULL, 
	revision INTEGER NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_sales_account_request UNIQUE (workspace_id, request_key), 
	CONSTRAINT uq_sales_account_identity UNIQUE (workspace_id, identity_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE sales_receipts (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	seq INTEGER NOT NULL, 
	kind VARCHAR(48) NOT NULL, 
	payload JSON NOT NULL, 
	previous_digest VARCHAR(64), 
	digest VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_sales_receipt_seq UNIQUE (workspace_id, seq), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE spend_policies (
	workspace_id VARCHAR(36) NOT NULL, 
	workspace_daily_micro BIGINT NOT NULL, 
	workspace_monthly_micro BIGINT NOT NULL, 
	agent_daily_micro BIGINT NOT NULL, 
	agent_monthly_micro BIGINT NOT NULL, 
	PRIMARY KEY (workspace_id), 
	CHECK (workspace_daily_micro >= 0 AND workspace_monthly_micro >= 0 AND agent_daily_micro >= 0 AND agent_monthly_micro >= 0), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id)
);

CREATE TABLE strategy_cycles (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	brief JSON NOT NULL, 
	brief_digest VARCHAR(64) NOT NULL, 
	observed JSON NOT NULL, 
	source_digest VARCHAR(64) NOT NULL, 
	alternatives JSON NOT NULL, 
	selected_option VARCHAR(24), 
	state VARCHAR(20) NOT NULL, 
	revision INTEGER NOT NULL, 
	wave INTEGER NOT NULL, 
	reviewed_by VARCHAR(36), 
	reviewed_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_strategy_request UNIQUE (workspace_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	FOREIGN KEY(reviewed_by) REFERENCES users (id)
);

CREATE TABLE strategy_receipts (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	seq INTEGER NOT NULL, 
	kind VARCHAR(48) NOT NULL, 
	payload JSON NOT NULL, 
	previous_digest VARCHAR(64), 
	digest VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_strategy_receipt_seq UNIQUE (workspace_id, seq), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE verification_cases (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	creator_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	subject_kind VARCHAR(24) NOT NULL, 
	subject_id VARCHAR(36) NOT NULL, 
	subject_actor_id VARCHAR(36), 
	source_digest VARCHAR(64) NOT NULL, 
	criteria JSON NOT NULL, 
	criteria_digest VARCHAR(64) NOT NULL, 
	state VARCHAR(20) NOT NULL, 
	revision INTEGER NOT NULL, 
	generation INTEGER NOT NULL, 
	check_id VARCHAR(36), 
	reviewer_id VARCHAR(36), 
	reviewer_membership_revision INTEGER, 
	review_note VARCHAR(1200) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_verification_case_request UNIQUE (workspace_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(creator_id) REFERENCES users (id), 
	FOREIGN KEY(reviewer_id) REFERENCES users (id)
);

CREATE TABLE verification_receipts (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	seq INTEGER NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	kind VARCHAR(44) NOT NULL, 
	payload JSON NOT NULL, 
	previous_digest VARCHAR(64), 
	digest VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_verification_receipt_seq UNIQUE (workspace_id, seq), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE workforce_capacities (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	subject_kind VARCHAR(12) NOT NULL, 
	subject_id VARCHAR(36) NOT NULL, 
	start_date VARCHAR(10) NOT NULL, 
	end_date VARCHAR(10) NOT NULL, 
	weekly_minutes INTEGER NOT NULL, 
	state VARCHAR(16) NOT NULL, 
	revision INTEGER NOT NULL, 
	created_by VARCHAR(36) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_workforce_weekly_capacity CHECK (weekly_minutes BETWEEN 60 AND 10080), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(created_by) REFERENCES users (id)
);

CREATE TABLE workforce_intelligence_receipts (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	seq INTEGER NOT NULL, 
	kind VARCHAR(48) NOT NULL, 
	payload JSON NOT NULL, 
	previous_digest VARCHAR(64), 
	digest VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_workforce_intelligence_receipt_seq UNIQUE (workspace_id, seq), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE agents (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	instruction TEXT NOT NULL, 
	enabled BOOLEAN NOT NULL, 
	workforce_managed BOOLEAN NOT NULL, 
	lifecycle_state VARCHAR(20) NOT NULL, 
	lifecycle_revision INTEGER NOT NULL, 
	availability VARCHAR(20) NOT NULL, 
	max_parallel_runs INTEGER NOT NULL, 
	preferred_provider_id VARCHAR(36), 
	authority_cutoff TIMESTAMP WITH TIME ZONE, 
	activated_at TIMESTAMP WITH TIME ZONE, 
	retired_at TIMESTAMP WITH TIME ZONE, 
	lifecycle_seq INTEGER NOT NULL, 
	lifecycle_hash VARCHAR(64), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(preferred_provider_id) REFERENCES providers (id)
);

CREATE TABLE benchmark_observations (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	campaign_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	task_id VARCHAR(40) NOT NULL, 
	system_id VARCHAR(40) NOT NULL, 
	entry JSON NOT NULL, 
	checks JSON NOT NULL, 
	entry_digest VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_benchmark_observation_key UNIQUE (workspace_id, request_key), 
	CONSTRAINT uq_benchmark_task_system UNIQUE (campaign_id, task_id, system_id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(campaign_id) REFERENCES benchmark_campaigns (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE benchmark_receipts (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	campaign_id VARCHAR(36) NOT NULL, 
	seq INTEGER NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	kind VARCHAR(32) NOT NULL, 
	payload JSON NOT NULL, 
	previous_digest VARCHAR(64), 
	digest VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_benchmark_receipt_sequence UNIQUE (campaign_id, seq), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(campaign_id) REFERENCES benchmark_campaigns (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE bi_kpis (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	dataset_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	spec JSON NOT NULL, 
	spec_digest VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_bi_kpi_request UNIQUE (workspace_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(dataset_id) REFERENCES bi_datasets (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE ceo_goals (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	owner_id VARCHAR(36) NOT NULL, 
	objective TEXT NOT NULL, 
	success_measure VARCHAR(400) NOT NULL, 
	horizon VARCHAR(160) NOT NULL, 
	restrictions TEXT NOT NULL, 
	data_scope TEXT NOT NULL, 
	capital_limit_cents BIGINT NOT NULL, 
	rubric JSON NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CHECK (capital_limit_cents >= 0), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(owner_id) REFERENCES users (id)
);

CREATE TABLE collaboration_teams (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	config JSON NOT NULL, 
	state VARCHAR(16) NOT NULL, 
	revision INTEGER NOT NULL, 
	request_key VARCHAR(128) NOT NULL, 
	request_hash VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	deadline TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_team_request UNIQUE (workspace_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE customer_responses (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	ticket_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	kind VARCHAR(24) NOT NULL, 
	body TEXT NOT NULL, 
	sources JSON NOT NULL, 
	state VARCHAR(24) NOT NULL, 
	content_digest VARCHAR(64) NOT NULL, 
	review_note VARCHAR(700), 
	reviewed_by VARCHAR(36), 
	reviewed_at TIMESTAMP WITH TIME ZONE, 
	reported_channel VARCHAR(24), 
	reported_reference VARCHAR(500), 
	reported_at TIMESTAMP WITH TIME ZONE, 
	revision INTEGER NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_customer_response_request UNIQUE (workspace_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(ticket_id) REFERENCES customer_tickets (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	FOREIGN KEY(reviewed_by) REFERENCES users (id)
);

CREATE TABLE executive_briefings (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	policy_id VARCHAR(36), 
	scheduled_for TIMESTAMP WITH TIME ZONE, 
	snapshot JSON NOT NULL, 
	snapshot_digest VARCHAR(64) NOT NULL, 
	source_digest VARCHAR(64) NOT NULL, 
	state VARCHAR(20) NOT NULL, 
	revision INTEGER NOT NULL, 
	inbox_at TIMESTAMP WITH TIME ZONE, 
	reviewed_by VARCHAR(36), 
	reviewed_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_ex_briefing_request UNIQUE (workspace_id, request_key), 
	CONSTRAINT uq_ex_briefing_schedule_slot UNIQUE (policy_id, scheduled_for), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	FOREIGN KEY(policy_id) REFERENCES executive_report_policies (id), 
	FOREIGN KEY(reviewed_by) REFERENCES users (id)
);

CREATE TABLE finance_cost_centers (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	code VARCHAR(24) NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	currency VARCHAR(3) NOT NULL, 
	owner_member_id VARCHAR(36) NOT NULL, 
	state VARCHAR(16) NOT NULL, 
	revision INTEGER NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_finance_center_code UNIQUE (workspace_id, code), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(owner_member_id) REFERENCES memberships (id)
);

CREATE TABLE financial_scenarios (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	analysis_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	assumptions JSON NOT NULL, 
	forecast JSON NOT NULL, 
	forecast_digest VARCHAR(64) NOT NULL, 
	basis_digest VARCHAR(64) NOT NULL, 
	selected_option VARCHAR(24), 
	state VARCHAR(20) NOT NULL, 
	revision INTEGER NOT NULL, 
	reviewed_by VARCHAR(36), 
	reviewed_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_finintel_scenario_key UNIQUE (analysis_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(analysis_id) REFERENCES financial_analyses (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	FOREIGN KEY(reviewed_by) REFERENCES users (id)
);

CREATE TABLE governance_requests (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	policy_id VARCHAR(36) NOT NULL, 
	initiator_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	action VARCHAR(50) NOT NULL, 
	resource_id VARCHAR(36) NOT NULL, 
	effect_digest VARCHAR(64) NOT NULL, 
	rule_digest VARCHAR(64) NOT NULL, 
	state VARCHAR(18) NOT NULL, 
	revision INTEGER NOT NULL, 
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	closed_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_gov_request_key UNIQUE (workspace_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(policy_id) REFERENCES governance_policies (id), 
	FOREIGN KEY(initiator_id) REFERENCES users (id)
);

CREATE TABLE human_employees (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	employee_number INTEGER NOT NULL, 
	full_name VARCHAR(160) NOT NULL, 
	member_id VARCHAR(36), 
	state VARCHAR(20) NOT NULL, 
	revision INTEGER NOT NULL, 
	authority_cutoff TIMESTAMP WITH TIME ZONE, 
	onboarded_at TIMESTAMP WITH TIME ZONE, 
	offboarded_at TIMESTAMP WITH TIME ZONE, 
	redacted_at TIMESTAMP WITH TIME ZONE, 
	receipt_sequence INTEGER NOT NULL, 
	receipt_hash VARCHAR(64), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_human_number_company UNIQUE (workspace_id, employee_number), 
	CONSTRAINT uq_human_member_company UNIQUE (workspace_id, member_id), 
	CONSTRAINT ck_human_employee_number CHECK (employee_number > 0), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(member_id) REFERENCES memberships (id)
);

CREATE TABLE knowledge_documents (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	title VARCHAR(180) NOT NULL, 
	source_type VARCHAR(32) NOT NULL, 
	source_ref VARCHAR(600) NOT NULL, 
	source_sha256 VARCHAR(64) NOT NULL, 
	body TEXT NOT NULL, 
	classification VARCHAR(24) NOT NULL, 
	trust_state VARCHAR(24) NOT NULL, 
	injection_flag BOOLEAN NOT NULL, 
	expires_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	reviewed_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id)
);

CREATE TABLE local_model_resource_profiles (
	provider_id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	revision INTEGER NOT NULL, 
	device VARCHAR(16) NOT NULL, 
	ram_required_mb INTEGER NOT NULL, 
	vram_required_mb INTEGER NOT NULL, 
	minimum_logical_cores INTEGER NOT NULL, 
	max_parallel INTEGER NOT NULL, 
	operator_confirmed BOOLEAN NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (provider_id), 
	CHECK (device IN ('cpu','cuda','metal')), 
	CHECK (ram_required_mb BETWEEN 128 AND 262144), 
	CHECK (vram_required_mb BETWEEN 0 AND 262144), 
	CHECK (minimum_logical_cores BETWEEN 1 AND 256), 
	CHECK (max_parallel BETWEEN 1 AND 16), 
	FOREIGN KEY(provider_id) REFERENCES providers (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id)
);

CREATE TABLE market_monitors (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	subject_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	spec JSON NOT NULL, 
	spec_digest VARCHAR(64) NOT NULL, 
	state VARCHAR(20) NOT NULL, 
	revision INTEGER NOT NULL, 
	reviewed_by VARCHAR(36), 
	reviewed_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_market_monitor_key UNIQUE (workspace_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(subject_id) REFERENCES market_subjects (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	FOREIGN KEY(reviewed_by) REFERENCES users (id)
);

CREATE TABLE marketing_content (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	campaign_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	spec JSON NOT NULL, 
	state VARCHAR(24) NOT NULL, 
	revision INTEGER NOT NULL, 
	digest VARCHAR(64), 
	review_note VARCHAR(700), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_marketing_content_key UNIQUE (workspace_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(campaign_id) REFERENCES marketing_campaigns (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE model_cards (
	provider_id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	revision VARCHAR(160) NOT NULL, 
	region VARCHAR(100) NOT NULL, 
	context_window INTEGER NOT NULL, 
	max_output_tokens INTEGER NOT NULL, 
	capabilities JSON NOT NULL, 
	privacy_verified BOOLEAN NOT NULL, 
	data_policy_note VARCHAR(600) NOT NULL, 
	terms_verified_at TIMESTAMP WITH TIME ZONE, 
	free_offer BOOLEAN NOT NULL, 
	free_verified_at TIMESTAMP WITH TIME ZONE, 
	quota_verified_at TIMESTAMP WITH TIME ZONE, 
	requests_per_minute INTEGER NOT NULL, 
	requests_per_day INTEGER NOT NULL, 
	tokens_per_minute INTEGER NOT NULL, 
	tokens_per_day INTEGER NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (provider_id), 
	CHECK (context_window > 0 AND max_output_tokens > 0), 
	FOREIGN KEY(provider_id) REFERENCES providers (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id)
);

CREATE TABLE model_quota_buckets (
	id VARCHAR(36) NOT NULL, 
	provider_id VARCHAR(36) NOT NULL, 
	period VARCHAR(10) NOT NULL, 
	window_key VARCHAR(30) NOT NULL, 
	requests INTEGER NOT NULL, 
	held_tokens BIGINT NOT NULL, 
	used_tokens BIGINT NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (provider_id, period, window_key), 
	CHECK (requests >= 0 AND held_tokens >= 0 AND used_tokens >= 0), 
	FOREIGN KEY(provider_id) REFERENCES providers (id)
);

CREATE TABLE model_route_profiles (
	provider_id VARCHAR(36) NOT NULL, 
	automatic BOOLEAN NOT NULL, 
	priority INTEGER NOT NULL, 
	require_probe BOOLEAN NOT NULL, 
	runtime_label VARCHAR(120) NOT NULL, 
	deployment_label VARCHAR(120) NOT NULL, 
	probe JSON NOT NULL, 
	probe_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (provider_id), 
	CHECK (priority >= 0 AND priority <= 1000), 
	FOREIGN KEY(provider_id) REFERENCES providers (id)
);

CREATE TABLE opportunity_experiments (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	case_id VARCHAR(36) NOT NULL, 
	wave INTEGER NOT NULL, 
	option_id VARCHAR(24) NOT NULL, 
	option_digest VARCHAR(64) NOT NULL, 
	plan JSON NOT NULL, 
	plan_digest VARCHAR(64) NOT NULL, 
	baseline JSON NOT NULL, 
	baseline_digest VARCHAR(64) NOT NULL, 
	anchor_digest VARCHAR(64) NOT NULL, 
	state VARCHAR(24) NOT NULL, 
	reviewed_by VARCHAR(36) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_opportunity_wave_experiment UNIQUE (case_id, wave), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(case_id) REFERENCES opportunity_cases (id), 
	FOREIGN KEY(reviewed_by) REFERENCES users (id)
);

CREATE TABLE optimization_evaluations (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	case_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	spec JSON NOT NULL, 
	evidence JSON NOT NULL, 
	evidence_digest VARCHAR(64) NOT NULL, 
	state VARCHAR(20) NOT NULL, 
	revision INTEGER NOT NULL, 
	reviewed_by VARCHAR(36), 
	reviewed_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_optimization_eval_key UNIQUE (workspace_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(case_id) REFERENCES optimization_cases (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	FOREIGN KEY(reviewed_by) REFERENCES users (id)
);

CREATE TABLE org_roles (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	parent_id VARCHAR(36), 
	department_id VARCHAR(36), 
	name VARCHAR(120) NOT NULL, 
	description VARCHAR(1000) NOT NULL, 
	responsibilities JSON NOT NULL, 
	authorities JSON NOT NULL, 
	state VARCHAR(16) NOT NULL, 
	revision INTEGER NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(parent_id) REFERENCES org_roles (id), 
	FOREIGN KEY(department_id) REFERENCES org_departments (id)
);

CREATE TABLE portfolio_milestones (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	title VARCHAR(160) NOT NULL, 
	due_date VARCHAR(10) NOT NULL, 
	state VARCHAR(20) NOT NULL, 
	revision INTEGER NOT NULL, 
	evidence_kind VARCHAR(24), 
	evidence_id VARCHAR(36), 
	evidence_note VARCHAR(600), 
	evidence_digest VARCHAR(64), 
	reviewed_by VARCHAR(36), 
	reviewed_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(reviewed_by) REFERENCES users (id)
);

CREATE TABLE portfolio_proposals (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	kind VARCHAR(32) NOT NULL, 
	target_id VARCHAR(36) NOT NULL, 
	proposed JSON NOT NULL, 
	rationale VARCHAR(600) NOT NULL, 
	evidence_hash VARCHAR(64) NOT NULL, 
	expected_revision INTEGER NOT NULL, 
	state VARCHAR(20) NOT NULL, 
	revision INTEGER NOT NULL, 
	reviewed_by VARCHAR(36), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	reviewed_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(reviewed_by) REFERENCES users (id)
);

CREATE TABLE portfolio_risks (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	title VARCHAR(160) NOT NULL, 
	severity VARCHAR(12) NOT NULL, 
	state VARCHAR(20) NOT NULL, 
	note VARCHAR(600) NOT NULL, 
	resolution VARCHAR(600), 
	revision INTEGER NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id)
);

CREATE TABLE product_initiatives (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	spec JSON NOT NULL, 
	spec_digest VARCHAR(64) NOT NULL, 
	source_digest VARCHAR(64) NOT NULL, 
	state VARCHAR(20) NOT NULL, 
	revision INTEGER NOT NULL, 
	reviewed_by VARCHAR(36), 
	reviewed_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_product_initiative_key UNIQUE (workspace_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	FOREIGN KEY(reviewed_by) REFERENCES users (id)
);

CREATE TABLE recruitment_applications (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	job_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	profile JSON NOT NULL, 
	extraction JSON NOT NULL, 
	assessment JSON NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	processing_restricted BOOLEAN NOT NULL, 
	revision INTEGER NOT NULL, 
	human_decision_note VARCHAR(1200), 
	rights_note VARCHAR(700), 
	decided_by VARCHAR(36), 
	decided_at TIMESTAMP WITH TIME ZONE, 
	retention_until TIMESTAMP WITH TIME ZONE NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	erased_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_recruitment_application_key UNIQUE (workspace_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(job_id) REFERENCES recruitment_jobs (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	FOREIGN KEY(decided_by) REFERENCES users (id)
);

CREATE TABLE risk_scenarios (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	case_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	assumptions JSON NOT NULL, 
	assessment JSON NOT NULL, 
	assessment_digest VARCHAR(64) NOT NULL, 
	basis_digest VARCHAR(64) NOT NULL, 
	state VARCHAR(20) NOT NULL, 
	revision INTEGER NOT NULL, 
	reviewed_by VARCHAR(36), 
	reviewed_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_risk_scenario_request UNIQUE (case_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(case_id) REFERENCES risk_cases (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	FOREIGN KEY(reviewed_by) REFERENCES users (id)
);

CREATE TABLE risk_warnings (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	case_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	observation JSON NOT NULL, 
	observation_digest VARCHAR(64) NOT NULL, 
	source_digest VARCHAR(64) NOT NULL, 
	state VARCHAR(20) NOT NULL, 
	revision INTEGER NOT NULL, 
	acknowledged_by VARCHAR(36), 
	acknowledged_at TIMESTAMP WITH TIME ZONE, 
	acknowledgement VARCHAR(700), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_risk_warning_request UNIQUE (case_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(case_id) REFERENCES risk_cases (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	FOREIGN KEY(acknowledged_by) REFERENCES users (id)
);

CREATE TABLE sales_account_plans (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	account_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	spec JSON NOT NULL, 
	state VARCHAR(20) NOT NULL, 
	review_reason VARCHAR(700), 
	reviewed_by VARCHAR(36), 
	reviewed_at TIMESTAMP WITH TIME ZONE, 
	revision INTEGER NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_sales_plan_request UNIQUE (workspace_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(account_id) REFERENCES sales_accounts (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	FOREIGN KEY(reviewed_by) REFERENCES users (id)
);

CREATE TABLE sales_contacts (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	account_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	identity_key VARCHAR(64) NOT NULL, 
	details JSON NOT NULL, 
	consent JSON NOT NULL, 
	state VARCHAR(20) NOT NULL, 
	revision INTEGER NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_sales_contact_request UNIQUE (workspace_id, request_key), 
	CONSTRAINT uq_sales_contact_email UNIQUE (workspace_id, identity_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	FOREIGN KEY(account_id) REFERENCES sales_accounts (id)
);

CREATE TABLE strategy_followups (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	cycle_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	wave INTEGER NOT NULL, 
	source_digest VARCHAR(64) NOT NULL, 
	observation JSON NOT NULL, 
	observation_digest VARCHAR(64) NOT NULL, 
	comparison JSON NOT NULL, 
	decision VARCHAR(24) NOT NULL, 
	note VARCHAR(600) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(cycle_id) REFERENCES strategy_cycles (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE strategy_proposals (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	cycle_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	wave INTEGER NOT NULL, 
	expected_plan_revision INTEGER NOT NULL, 
	proposed_priority INTEGER NOT NULL, 
	proposal_digest VARCHAR(64) NOT NULL, 
	state VARCHAR(20) NOT NULL, 
	actual_plan_revision INTEGER, 
	reviewed_by VARCHAR(36), 
	reviewed_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_strategy_wave_project UNIQUE (cycle_id, wave, project_id), 
	CONSTRAINT ck_strategy_proposed_priority CHECK (proposed_priority BETWEEN 1 AND 5), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(cycle_id) REFERENCES strategy_cycles (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(reviewed_by) REFERENCES users (id)
);

CREATE TABLE studio_workspaces (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	source_kind VARCHAR(24) NOT NULL, 
	recipe VARCHAR(40) NOT NULL, 
	base_commit VARCHAR(40) NOT NULL, 
	branch VARCHAR(60) NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	revision_sha256 VARCHAR(64) NOT NULL, 
	brief TEXT NOT NULL, 
	acceptance JSON NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id)
);

CREATE TABLE tool_connector_profiles (
	connection_id VARCHAR(36) NOT NULL, 
	protocol VARCHAR(24) NOT NULL, 
	card_digest VARCHAR(64), 
	PRIMARY KEY (connection_id), 
	FOREIGN KEY(connection_id) REFERENCES mcp_connections (id)
);

CREATE TABLE verification_checks (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	case_id VARCHAR(36) NOT NULL, 
	generation INTEGER NOT NULL, 
	executor_id VARCHAR(36) NOT NULL, 
	executor_membership_revision INTEGER NOT NULL, 
	source_digest VARCHAR(64) NOT NULL, 
	criteria_digest VARCHAR(64) NOT NULL, 
	results JSON NOT NULL, 
	passed BOOLEAN NOT NULL, 
	digest VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_verification_check_generation UNIQUE (case_id, generation), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(case_id) REFERENCES verification_cases (id), 
	FOREIGN KEY(executor_id) REFERENCES users (id)
);

CREATE TABLE workforce_output_reviews (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	source_kind VARCHAR(16) NOT NULL, 
	source_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36), 
	quality VARCHAR(16) NOT NULL, 
	source_digest VARCHAR(64) NOT NULL, 
	revision INTEGER NOT NULL, 
	reviewed_by VARCHAR(36) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_workforce_source_review UNIQUE (workspace_id, source_kind, source_id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(reviewed_by) REFERENCES users (id)
);

CREATE TABLE application_connectors (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	agent_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	contract JSON NOT NULL, 
	contract_hash VARCHAR(64) NOT NULL, 
	enabled BOOLEAN NOT NULL, 
	generation INTEGER NOT NULL, 
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(agent_id) REFERENCES agents (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE ceo_cycles (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	goal_id VARCHAR(36) NOT NULL, 
	stage VARCHAR(32) NOT NULL, 
	version INTEGER NOT NULL, 
	approved_scope_hash VARCHAR(64), 
	issues JSON NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(goal_id) REFERENCES ceo_goals (id)
);

CREATE TABLE conversation_sessions (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	agent_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	provider_id VARCHAR(36) NOT NULL, 
	title VARCHAR(120) NOT NULL, 
	privacy_class VARCHAR(20) NOT NULL, 
	context_bytes INTEGER NOT NULL, 
	sequence INTEGER NOT NULL, 
	state VARCHAR(20) NOT NULL, 
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(agent_id) REFERENCES agents (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	FOREIGN KEY(provider_id) REFERENCES providers (id)
);

CREATE TABLE corporate_objectives (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	parent_id VARCHAR(36), 
	scope VARCHAR(16) NOT NULL, 
	department_id VARCHAR(36), 
	project_id VARCHAR(36), 
	owner_member_id VARCHAR(36), 
	owner_agent_id VARCHAR(36), 
	title VARCHAR(160) NOT NULL, 
	description VARCHAR(2000) NOT NULL, 
	start_date VARCHAR(10) NOT NULL, 
	end_date VARCHAR(10) NOT NULL, 
	state VARCHAR(20) NOT NULL, 
	revision INTEGER NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_objective_scope CHECK (scope IN ('company','department','project')), 
	CONSTRAINT ck_objective_owner CHECK ((owner_member_id IS NOT NULL AND owner_agent_id IS NULL) OR (owner_member_id IS NULL AND owner_agent_id IS NOT NULL)), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(parent_id) REFERENCES corporate_objectives (id), 
	FOREIGN KEY(department_id) REFERENCES org_departments (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(owner_member_id) REFERENCES memberships (id), 
	FOREIGN KEY(owner_agent_id) REFERENCES agents (id)
);

CREATE TABLE diagnostic_reports (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	studio_workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	tree_sha256 VARCHAR(64) NOT NULL, 
	data JSON NOT NULL, 
	data_sha256 VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_diagnostic_report UNIQUE (studio_workspace_id, data_sha256), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(studio_workspace_id) REFERENCES studio_workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE engineering_issues (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	studio_workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	spec JSON NOT NULL, 
	spec_sha256 VARCHAR(64) NOT NULL, 
	state VARCHAR(16) NOT NULL, 
	generation INTEGER NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(studio_workspace_id) REFERENCES studio_workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE event_records (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	agent_id VARCHAR(36) NOT NULL, 
	seq BIGINT NOT NULL, 
	source_kind VARCHAR(16) NOT NULL, 
	source_id VARCHAR(36) NOT NULL, 
	source_receipt_id VARCHAR(36) NOT NULL, 
	source_snapshot JSON NOT NULL, 
	source_evidence JSON NOT NULL, 
	envelope JSON NOT NULL, 
	envelope_hash VARCHAR(64) NOT NULL, 
	occurred_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	received_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	state VARCHAR(24) NOT NULL, 
	reason VARCHAR(300), 
	parent_id VARCHAR(36), 
	root_id VARCHAR(36) NOT NULL, 
	depth INTEGER NOT NULL, 
	rule_path JSON NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_event_workspace_seq UNIQUE (workspace_id, seq), 
	CONSTRAINT uq_event_source_receipt UNIQUE (workspace_id, source_kind, source_id, source_receipt_id), 
	CHECK (seq >= 1 AND depth >= 0 AND depth <= 5), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(agent_id) REFERENCES agents (id), 
	FOREIGN KEY(parent_id) REFERENCES event_records (id)
);

CREATE TABLE event_rules (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	agent_id VARCHAR(36) NOT NULL, 
	provider_id VARCHAR(36) NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	version INTEGER NOT NULL, 
	request_key VARCHAR(128) NOT NULL, 
	request_hash VARCHAR(64) NOT NULL, 
	source_kind VARCHAR(16) NOT NULL, 
	source_id VARCHAR(36) NOT NULL, 
	source_snapshot JSON NOT NULL, 
	condition JSON NOT NULL, 
	target_kind VARCHAR(12) NOT NULL, 
	template JSON NOT NULL, 
	limits JSON NOT NULL, 
	store_payload BOOLEAN NOT NULL, 
	ordering VARCHAR(16) NOT NULL, 
	definition_hash VARCHAR(64) NOT NULL, 
	state VARCHAR(24) NOT NULL, 
	revision INTEGER NOT NULL, 
	enabled_at TIMESTAMP WITH TIME ZONE, 
	expires_at TIMESTAMP WITH TIME ZONE, 
	start_sequence BIGINT NOT NULL, 
	scan_sequence BIGINT NOT NULL, 
	source_cursor_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	source_cursor_id VARCHAR(36) NOT NULL, 
	last_occurred_at TIMESTAMP WITH TIME ZONE, 
	last_collected_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	last_evaluated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	last_selected_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	evaluated_count INTEGER NOT NULL, 
	matched_count INTEGER NOT NULL, 
	ignored_count INTEGER NOT NULL, 
	admitted_count INTEGER NOT NULL, 
	dead_letter_count INTEGER NOT NULL, 
	spent_micro BIGINT NOT NULL, 
	held_micro BIGINT NOT NULL, 
	event_sequence INTEGER NOT NULL, 
	event_hash VARCHAR(64), 
	last_error VARCHAR(300), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_event_rule_request UNIQUE (workspace_id, request_key), 
	CONSTRAINT uq_event_rule_version UNIQUE (workspace_id, actor_id, name, version), 
	CHECK (spent_micro >= 0 AND held_micro >= 0), 
	CHECK (version >= 1 AND revision >= 0), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(agent_id) REFERENCES agents (id), 
	FOREIGN KEY(provider_id) REFERENCES providers (id)
);

CREATE TABLE finance_budgets (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	cost_center_id VARCHAR(36) NOT NULL, 
	period VARCHAR(7) NOT NULL, 
	currency VARCHAR(3) NOT NULL, 
	limit_minor BIGINT NOT NULL, 
	held_minor BIGINT NOT NULL, 
	committed_minor BIGINT NOT NULL, 
	posted_minor BIGINT NOT NULL, 
	revision INTEGER NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_finance_center_period UNIQUE (cost_center_id, period), 
	CONSTRAINT ck_finance_budget_conservation CHECK (limit_minor >= 0 AND held_minor >= 0 AND committed_minor >= 0 AND posted_minor >= 0 AND held_minor + committed_minor + posted_minor <= limit_minor), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(cost_center_id) REFERENCES finance_cost_centers (id)
);

CREATE TABLE git_reviews (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	studio_workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(100) NOT NULL, 
	payload JSON NOT NULL, 
	payload_hash VARCHAR(64) NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	result JSON, 
	result_hash VARCHAR(64), 
	decided_by VARCHAR(36), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_git_review_request UNIQUE (studio_workspace_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(studio_workspace_id) REFERENCES studio_workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	FOREIGN KEY(decided_by) REFERENCES users (id)
);

CREATE TABLE governance_votes (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	request_id VARCHAR(36) NOT NULL, 
	reviewer_id VARCHAR(36) NOT NULL, 
	membership_revision INTEGER NOT NULL, 
	sequence INTEGER NOT NULL, 
	decision VARCHAR(10) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_gov_vote_order UNIQUE (request_id, sequence), 
	CONSTRAINT uq_gov_vote_reviewer UNIQUE (request_id, reviewer_id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(request_id) REFERENCES governance_requests (id), 
	FOREIGN KEY(reviewer_id) REFERENCES users (id)
);

CREATE TABLE graph_executions (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	definition_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	agent_id VARCHAR(36) NOT NULL, 
	provider_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(128) NOT NULL, 
	request_hash VARCHAR(64) NOT NULL, 
	config JSON NOT NULL, 
	plan JSON NOT NULL, 
	plan_hash VARCHAR(64) NOT NULL, 
	nodes JSON NOT NULL, 
	events JSON NOT NULL, 
	revision INTEGER NOT NULL, 
	state VARCHAR(24) NOT NULL, 
	stop_reason VARCHAR(300), 
	deadline TIMESTAMP WITH TIME ZONE NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	finished_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_graph_request UNIQUE (workspace_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(definition_id) REFERENCES graph_definitions (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(agent_id) REFERENCES agents (id), 
	FOREIGN KEY(provider_id) REFERENCES providers (id)
);

CREATE TABLE human_receipts (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	employee_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	sequence INTEGER NOT NULL, 
	kind VARCHAR(48) NOT NULL, 
	payload JSON NOT NULL, 
	previous_digest VARCHAR(64), 
	digest VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_human_receipt_sequence UNIQUE (employee_id, sequence), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(employee_id) REFERENCES human_employees (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE human_tasks (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	employee_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36), 
	created_by VARCHAR(36) NOT NULL, 
	title VARCHAR(160) NOT NULL, 
	description TEXT NOT NULL, 
	state VARCHAR(20) NOT NULL, 
	revision INTEGER NOT NULL, 
	submitted_at TIMESTAMP WITH TIME ZONE, 
	completed_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(employee_id) REFERENCES human_employees (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(created_by) REFERENCES users (id)
);

CREATE TABLE interview_sessions (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	job_id VARCHAR(36) NOT NULL, 
	application_id VARCHAR(36) NOT NULL, 
	owner_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	spec JSON NOT NULL, 
	spec_digest VARCHAR(64) NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	revision INTEGER NOT NULL, 
	access_token_hash VARCHAR(64), 
	access_expires_at TIMESTAMP WITH TIME ZONE, 
	consent JSON NOT NULL, 
	answers JSON NOT NULL, 
	reviews JSON NOT NULL, 
	voice_requests INTEGER NOT NULL, 
	closed_at TIMESTAMP WITH TIME ZONE, 
	reviewed_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_interview_request_key UNIQUE (workspace_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(job_id) REFERENCES recruitment_jobs (id), 
	FOREIGN KEY(application_id) REFERENCES recruitment_applications (id), 
	FOREIGN KEY(owner_id) REFERENCES users (id)
);

CREATE TABLE knowledge_chunks (
	id VARCHAR(36) NOT NULL, 
	document_id VARCHAR(36) NOT NULL, 
	ordinal INTEGER NOT NULL, 
	excerpt TEXT NOT NULL, 
	sha256 VARCHAR(64) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (document_id, ordinal), 
	FOREIGN KEY(document_id) REFERENCES knowledge_documents (id) ON DELETE CASCADE
);

CREATE TABLE knowledge_source_versions (
	document_id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	family_id VARCHAR(36) NOT NULL, 
	version INTEGER NOT NULL, 
	previous_id VARCHAR(36), 
	request_key VARCHAR(160) NOT NULL, 
	request_hash VARCHAR(64) NOT NULL, 
	metadata_json JSON NOT NULL, 
	digest VARCHAR(64) NOT NULL, 
	PRIMARY KEY (document_id), 
	CONSTRAINT uq_knowledge_ingest_request UNIQUE (workspace_id, project_id, request_key), 
	CONSTRAINT uq_knowledge_source_version UNIQUE (family_id, version), 
	FOREIGN KEY(document_id) REFERENCES knowledge_documents (id) ON DELETE CASCADE, 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id)
);

CREATE TABLE market_reports (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	monitor_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	report JSON NOT NULL, 
	report_digest VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_market_report_key UNIQUE (monitor_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(monitor_id) REFERENCES market_monitors (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE marketing_observations (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	content_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	spec JSON NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_marketing_observation_key UNIQUE (workspace_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(content_id) REFERENCES marketing_content (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE opportunity_outcomes (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	case_id VARCHAR(36) NOT NULL, 
	experiment_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	report JSON NOT NULL, 
	report_digest VARCHAR(64) NOT NULL, 
	observation JSON NOT NULL, 
	observation_digest VARCHAR(64) NOT NULL, 
	comparison JSON NOT NULL, 
	comparison_digest VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(case_id) REFERENCES opportunity_cases (id), 
	UNIQUE (experiment_id), 
	FOREIGN KEY(experiment_id) REFERENCES opportunity_experiments (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE org_assignments (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	member_id VARCHAR(36), 
	agent_id VARCHAR(36), 
	department_id VARCHAR(36) NOT NULL, 
	role_id VARCHAR(36) NOT NULL, 
	reports_to_id VARCHAR(36), 
	title VARCHAR(120) NOT NULL, 
	responsibilities JSON NOT NULL, 
	state VARCHAR(16) NOT NULL, 
	revision INTEGER NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_org_assignment_member UNIQUE (workspace_id, member_id), 
	CONSTRAINT uq_org_assignment_agent UNIQUE (workspace_id, agent_id), 
	CONSTRAINT ck_org_assignment_subject CHECK ((member_id IS NOT NULL AND agent_id IS NULL) OR (member_id IS NULL AND agent_id IS NOT NULL)), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(member_id) REFERENCES memberships (id), 
	FOREIGN KEY(agent_id) REFERENCES agents (id), 
	FOREIGN KEY(department_id) REFERENCES org_departments (id), 
	FOREIGN KEY(role_id) REFERENCES org_roles (id), 
	FOREIGN KEY(reports_to_id) REFERENCES org_assignments (id)
);

CREATE TABLE portfolio_allocations (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	member_id VARCHAR(36), 
	agent_id VARCHAR(36), 
	start_date VARCHAR(10) NOT NULL, 
	end_date VARCHAR(10) NOT NULL, 
	capacity_pct INTEGER NOT NULL, 
	state VARCHAR(16) NOT NULL, 
	revision INTEGER NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_portfolio_allocation_percent CHECK (capacity_pct BETWEEN 1 AND 100), 
	CONSTRAINT ck_portfolio_allocation_subject CHECK ((member_id IS NULL) != (agent_id IS NULL)), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(member_id) REFERENCES memberships (id), 
	FOREIGN KEY(agent_id) REFERENCES agents (id)
);

CREATE TABLE product_experiments (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	initiative_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	plan JSON NOT NULL, 
	plan_digest VARCHAR(64) NOT NULL, 
	state VARCHAR(20) NOT NULL, 
	revision INTEGER NOT NULL, 
	outcome JSON, 
	outcome_digest VARCHAR(64), 
	reviewed_by VARCHAR(36), 
	reviewed_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_product_experiment_key UNIQUE (initiative_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(initiative_id) REFERENCES product_initiatives (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	FOREIGN KEY(reviewed_by) REFERENCES users (id)
);

CREATE TABLE product_feedback (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	initiative_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	report JSON NOT NULL, 
	report_digest VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_product_feedback_key UNIQUE (initiative_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(initiative_id) REFERENCES product_initiatives (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE product_releases (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	initiative_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	manifest JSON NOT NULL, 
	manifest_digest VARCHAR(64) NOT NULL, 
	basis_digest VARCHAR(64) NOT NULL, 
	state VARCHAR(20) NOT NULL, 
	revision INTEGER NOT NULL, 
	reviewed_by VARCHAR(36), 
	reviewed_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_product_release_key UNIQUE (initiative_id, request_key), 
	CONSTRAINT uq_product_release_manifest UNIQUE (initiative_id, manifest_digest), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(initiative_id) REFERENCES product_initiatives (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	FOREIGN KEY(reviewed_by) REFERENCES users (id)
);

CREATE TABLE product_requirements (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	initiative_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	spec JSON NOT NULL, 
	spec_digest VARCHAR(64) NOT NULL, 
	score INTEGER NOT NULL, 
	state VARCHAR(20) NOT NULL, 
	revision INTEGER NOT NULL, 
	reviewed_by VARCHAR(36), 
	reviewed_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_product_requirement_key UNIQUE (initiative_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(initiative_id) REFERENCES product_initiatives (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	FOREIGN KEY(reviewed_by) REFERENCES users (id)
);

CREATE TABLE product_roadmap_items (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	initiative_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	spec JSON NOT NULL, 
	spec_digest VARCHAR(64) NOT NULL, 
	state VARCHAR(20) NOT NULL, 
	revision INTEGER NOT NULL, 
	review_note VARCHAR(700), 
	reviewed_by VARCHAR(36), 
	reviewed_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_product_roadmap_key UNIQUE (initiative_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(initiative_id) REFERENCES product_initiatives (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	FOREIGN KEY(reviewed_by) REFERENCES users (id)
);

CREATE TABLE repository_indexes (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	studio_workspace_id VARCHAR(36) NOT NULL, 
	generation INTEGER NOT NULL, 
	tree_sha256 VARCHAR(64) NOT NULL, 
	metadata_sha256 VARCHAR(64) NOT NULL, 
	data JSON NOT NULL, 
	state VARCHAR(16) NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	UNIQUE (studio_workspace_id), 
	FOREIGN KEY(studio_workspace_id) REFERENCES studio_workspaces (id)
);

CREATE TABLE research_sessions (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	agent_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	objective TEXT NOT NULL, 
	hosts JSON NOT NULL, 
	max_requests INTEGER NOT NULL, 
	used_requests INTEGER NOT NULL, 
	state VARCHAR(16) NOT NULL, 
	generation INTEGER NOT NULL, 
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(agent_id) REFERENCES agents (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE risk_mitigations (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	case_id VARCHAR(36) NOT NULL, 
	scenario_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	plan JSON NOT NULL, 
	plan_digest VARCHAR(64) NOT NULL, 
	basis_digest VARCHAR(64) NOT NULL, 
	state VARCHAR(20) NOT NULL, 
	revision INTEGER NOT NULL, 
	reviewed_by VARCHAR(36), 
	reviewed_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_risk_mitigation_request UNIQUE (case_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(case_id) REFERENCES risk_cases (id), 
	FOREIGN KEY(scenario_id) REFERENCES risk_scenarios (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	FOREIGN KEY(reviewed_by) REFERENCES users (id)
);

CREATE TABLE runs (
	actor_id VARCHAR(36), 
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	agent_id VARCHAR(36) NOT NULL, 
	provider_id VARCHAR(36) NOT NULL, 
	kind VARCHAR(20) NOT NULL, 
	objective TEXT NOT NULL, 
	status VARCHAR(30) NOT NULL, 
	output TEXT, 
	error TEXT, 
	max_output_tokens INTEGER NOT NULL, 
	lease_token VARCHAR(36), 
	lease_until TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	started_at TIMESTAMP WITH TIME ZONE, 
	finished_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(agent_id) REFERENCES agents (id), 
	FOREIGN KEY(provider_id) REFERENCES providers (id)
);

CREATE TABLE sales_deals (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	account_id VARCHAR(36) NOT NULL, 
	contact_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	spec JSON NOT NULL, 
	stage VARCHAR(20) NOT NULL, 
	qualification JSON, 
	revision INTEGER NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_sales_deal_request UNIQUE (workspace_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(account_id) REFERENCES sales_accounts (id), 
	FOREIGN KEY(contact_id) REFERENCES sales_contacts (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE schedules (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	agent_id VARCHAR(36) NOT NULL, 
	provider_id VARCHAR(36) NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	kind VARCHAR(12) NOT NULL, 
	request_key VARCHAR(128) NOT NULL, 
	request_hash VARCHAR(64) NOT NULL, 
	timing JSON NOT NULL, 
	template JSON NOT NULL, 
	limits JSON NOT NULL, 
	definition_hash VARCHAR(64) NOT NULL, 
	priority INTEGER NOT NULL, 
	state VARCHAR(24) NOT NULL, 
	revision INTEGER NOT NULL, 
	next_due_at TIMESTAMP WITH TIME ZONE, 
	expires_at TIMESTAMP WITH TIME ZONE, 
	last_selected_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	admitted_count INTEGER NOT NULL, 
	completed_count INTEGER NOT NULL, 
	skipped_count BIGINT NOT NULL, 
	blocked_count INTEGER NOT NULL, 
	spent_micro BIGINT NOT NULL, 
	held_micro BIGINT NOT NULL, 
	event_sequence INTEGER NOT NULL, 
	event_hash VARCHAR(64), 
	last_error VARCHAR(300), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_schedule_request UNIQUE (workspace_id, request_key), 
	CHECK (priority >= 0 AND priority <= 9), 
	CHECK (spent_micro >= 0 AND held_micro >= 0), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(agent_id) REFERENCES agents (id), 
	FOREIGN KEY(provider_id) REFERENCES providers (id)
);

CREATE TABLE skill_versions (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	agent_id VARCHAR(36), 
	skill_id VARCHAR(36) NOT NULL, 
	version INTEGER NOT NULL, 
	previous_id VARCHAR(36), 
	spec JSON NOT NULL, 
	provenance JSON NOT NULL, 
	digest VARCHAR(64) NOT NULL, 
	request_key VARCHAR(160) NOT NULL, 
	request_hash VARCHAR(64) NOT NULL, 
	state VARCHAR(20) NOT NULL, 
	reviewed_by VARCHAR(36), 
	reviewed_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_skill_request UNIQUE (workspace_id, project_id, request_key), 
	CONSTRAINT uq_skill_version UNIQUE (skill_id, version), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(agent_id) REFERENCES agents (id), 
	FOREIGN KEY(previous_id) REFERENCES skill_versions (id), 
	FOREIGN KEY(reviewed_by) REFERENCES users (id)
);

CREATE TABLE studio_checks (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	studio_workspace_id VARCHAR(36) NOT NULL, 
	tree_sha256 VARCHAR(64) NOT NULL, 
	check_name VARCHAR(60) NOT NULL, 
	status VARCHAR(16) NOT NULL, 
	exit_code INTEGER, 
	stdout TEXT NOT NULL, 
	stderr TEXT NOT NULL, 
	runtime VARCHAR(80) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(studio_workspace_id) REFERENCES studio_workspaces (id)
);

CREATE TABLE studio_export_approvals (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	studio_workspace_id VARCHAR(36) NOT NULL, 
	tree_sha256 VARCHAR(64) NOT NULL, 
	files_sha256 VARCHAR(64) NOT NULL, 
	status VARCHAR(16) NOT NULL, 
	approver_id VARCHAR(36), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	decided_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(studio_workspace_id) REFERENCES studio_workspaces (id), 
	FOREIGN KEY(approver_id) REFERENCES users (id)
);

CREATE TABLE studio_releases (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	studio_workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(100) NOT NULL, 
	payload JSON NOT NULL, 
	payload_hash VARCHAR(64) NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	decided_by VARCHAR(36), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_studio_release_request UNIQUE (studio_workspace_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(studio_workspace_id) REFERENCES studio_workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	FOREIGN KEY(decided_by) REFERENCES users (id)
);

CREATE TABLE tool_grants (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	agent_id VARCHAR(36) NOT NULL, 
	tool_id VARCHAR(240) NOT NULL, 
	enabled BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (project_id, agent_id, tool_id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(agent_id) REFERENCES agents (id)
);

CREATE TABLE tool_invocations (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	agent_id VARCHAR(36) NOT NULL, 
	tool_id VARCHAR(240) NOT NULL, 
	args_hash VARCHAR(64) NOT NULL, 
	state VARCHAR(24) NOT NULL, 
	result JSON, 
	error VARCHAR(300), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	finished_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(agent_id) REFERENCES agents (id)
);

CREATE TABLE workforce_projects (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	agent_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	state VARCHAR(16) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_workforce_project UNIQUE (agent_id, project_id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(agent_id) REFERENCES agents (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id)
);

CREATE TABLE workforce_receipts (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	agent_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	seq INTEGER NOT NULL, 
	kind VARCHAR(48) NOT NULL, 
	payload JSON NOT NULL, 
	previous_digest VARCHAR(64), 
	digest VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_workforce_receipt_seq UNIQUE (agent_id, seq), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(agent_id) REFERENCES agents (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE agent_executions (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	agent_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	provider_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(128) NOT NULL, 
	request_hash VARCHAR(64) NOT NULL, 
	objective TEXT NOT NULL, 
	config JSON NOT NULL, 
	state VARCHAR(24) NOT NULL, 
	revision INTEGER NOT NULL, 
	active_run_id VARCHAR(36), 
	spent_micro BIGINT NOT NULL, 
	used_tokens BIGINT NOT NULL, 
	result JSON, 
	reason VARCHAR(300), 
	cancel_requested BOOLEAN NOT NULL, 
	deadline TIMESTAMP WITH TIME ZONE NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	finished_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_agent_execution_request UNIQUE (workspace_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(agent_id) REFERENCES agents (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	FOREIGN KEY(provider_id) REFERENCES providers (id), 
	UNIQUE (active_run_id), 
	FOREIGN KEY(active_run_id) REFERENCES runs (id)
);

CREATE TABLE application_callbacks (
	id VARCHAR(36) NOT NULL, 
	connector_id VARCHAR(36) NOT NULL, 
	event_id VARCHAR(100) NOT NULL, 
	body_hash VARCHAR(64) NOT NULL, 
	signed_at INTEGER NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_application_callback_event UNIQUE (connector_id, event_id), 
	FOREIGN KEY(connector_id) REFERENCES application_connectors (id)
);

CREATE TABLE application_operations (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	connector_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	invocation_id VARCHAR(36), 
	request_key VARCHAR(100) NOT NULL, 
	plan JSON NOT NULL, 
	plan_hash VARCHAR(64) NOT NULL, 
	state VARCHAR(24) NOT NULL, 
	result JSON, 
	result_hash VARCHAR(64), 
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	finished_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_application_operation_key UNIQUE (workspace_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(connector_id) REFERENCES application_connectors (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	UNIQUE (invocation_id), 
	FOREIGN KEY(invocation_id) REFERENCES tool_invocations (id)
);

CREATE TABLE approvals (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	run_id VARCHAR(36) NOT NULL, 
	operation VARCHAR(60) NOT NULL, 
	payload JSON NOT NULL, 
	payload_hash VARCHAR(64) NOT NULL, 
	state VARCHAR(24) NOT NULL, 
	actor_id VARCHAR(36), 
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	applied_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(run_id) REFERENCES runs (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE ceo_evidence (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	cycle_id VARCHAR(36) NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	source_type VARCHAR(30) NOT NULL, 
	source_ref VARCHAR(600) NOT NULL, 
	source_date VARCHAR(30), 
	excerpt TEXT NOT NULL, 
	content_sha256 VARCHAR(64) NOT NULL, 
	reliability VARCHAR(25) NOT NULL, 
	contradiction_of VARCHAR(36), 
	quarantined BOOLEAN NOT NULL, 
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(cycle_id) REFERENCES ceo_cycles (id)
);

CREATE TABLE ceo_options (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	cycle_id VARCHAR(36) NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	summary TEXT NOT NULL, 
	capital_cents BIGINT NOT NULL, 
	impact INTEGER NOT NULL, 
	feasibility INTEGER NOT NULL, 
	evidence_ids JSON NOT NULL, 
	assumptions TEXT NOT NULL, 
	downside_risk TEXT NOT NULL, 
	stop_plan TEXT NOT NULL, 
	dissent TEXT NOT NULL, 
	score INTEGER, 
	status VARCHAR(30) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CHECK (capital_cents >= 0 AND impact BETWEEN 0 AND 5 AND feasibility BETWEEN 0 AND 5), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(cycle_id) REFERENCES ceo_cycles (id)
);

CREATE TABLE ceo_reports (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	cycle_id VARCHAR(36) NOT NULL, 
	status VARCHAR(30) NOT NULL, 
	content JSON NOT NULL, 
	content_hash VARCHAR(64) NOT NULL, 
	approved_by VARCHAR(36), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	UNIQUE (cycle_id), 
	FOREIGN KEY(cycle_id) REFERENCES ceo_cycles (id), 
	FOREIGN KEY(approved_by) REFERENCES users (id)
);

CREATE TABLE computer_sessions (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	agent_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	invocation_id VARCHAR(36), 
	request_key VARCHAR(100) NOT NULL, 
	plan JSON NOT NULL, 
	plan_hash VARCHAR(64) NOT NULL, 
	state VARCHAR(24) NOT NULL, 
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_computer_request UNIQUE (workspace_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(agent_id) REFERENCES agents (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	UNIQUE (invocation_id), 
	FOREIGN KEY(invocation_id) REFERENCES tool_invocations (id)
);

CREATE TABLE conversation_turns (
	id VARCHAR(36) NOT NULL, 
	session_id VARCHAR(36) NOT NULL, 
	run_id VARCHAR(36) NOT NULL, 
	linked_run_id VARCHAR(36), 
	reply_to_id VARCHAR(36), 
	sequence INTEGER NOT NULL, 
	request_key VARCHAR(100) NOT NULL, 
	request_hash VARCHAR(64) NOT NULL, 
	body TEXT, 
	body_hash VARCHAR(64) NOT NULL, 
	context_refs JSON NOT NULL, 
	mailbox_ref JSON, 
	prompt_hash VARCHAR(64) NOT NULL, 
	output_hash VARCHAR(64), 
	state VARCHAR(20) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_conversation_sequence UNIQUE (session_id, sequence), 
	CONSTRAINT uq_conversation_request UNIQUE (session_id, request_key), 
	FOREIGN KEY(session_id) REFERENCES conversation_sessions (id), 
	UNIQUE (run_id), 
	FOREIGN KEY(run_id) REFERENCES runs (id), 
	FOREIGN KEY(linked_run_id) REFERENCES runs (id), 
	FOREIGN KEY(reply_to_id) REFERENCES conversation_turns (id)
);

CREATE TABLE environment_executions (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	tool_invocation_id VARCHAR(36), 
	studio_check_id VARCHAR(36), 
	request_key VARCHAR(128) NOT NULL, 
	spec_sha256 VARCHAR(64) NOT NULL, 
	state VARCHAR(20) NOT NULL, 
	receipt JSON, 
	receipt_sha256 VARCHAR(64), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_environment_request UNIQUE (workspace_id, request_key), 
	CONSTRAINT ck_environment_origin CHECK ((tool_invocation_id IS NOT NULL AND studio_check_id IS NULL) OR (tool_invocation_id IS NULL AND studio_check_id IS NOT NULL)), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	UNIQUE (tool_invocation_id), 
	FOREIGN KEY(tool_invocation_id) REFERENCES tool_invocations (id), 
	UNIQUE (studio_check_id), 
	FOREIGN KEY(studio_check_id) REFERENCES studio_checks (id)
);

CREATE TABLE executive_cycles (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	objective_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	mandate JSON NOT NULL, 
	mandate_digest VARCHAR(64) NOT NULL, 
	observed JSON NOT NULL, 
	source_digest VARCHAR(64), 
	options JSON NOT NULL, 
	selected_option VARCHAR(20), 
	state VARCHAR(24) NOT NULL, 
	revision INTEGER NOT NULL, 
	wave INTEGER NOT NULL, 
	previous_cycle_digest VARCHAR(64), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_executive_request UNIQUE (workspace_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(objective_id) REFERENCES corporate_objectives (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE financial_proposals (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	scenario_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	budget_id VARCHAR(36) NOT NULL, 
	proposed_minor BIGINT NOT NULL, 
	reason VARCHAR(700) NOT NULL, 
	source_digest VARCHAR(64) NOT NULL, 
	budget_digest VARCHAR(64) NOT NULL, 
	proposal_digest VARCHAR(64) NOT NULL, 
	state VARCHAR(20) NOT NULL, 
	revision INTEGER NOT NULL, 
	reviewed_by VARCHAR(36), 
	reviewed_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_finintel_proposal_key UNIQUE (scenario_id, request_key), 
	CONSTRAINT ck_finintel_proposal_amount CHECK (proposed_minor > 0 AND proposed_minor <= 1000000000000), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(scenario_id) REFERENCES financial_scenarios (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	FOREIGN KEY(budget_id) REFERENCES finance_budgets (id), 
	FOREIGN KEY(reviewed_by) REFERENCES users (id)
);

CREATE TABLE graph_checkpoints (
	id VARCHAR(36) NOT NULL, 
	graph_id VARCHAR(36) NOT NULL, 
	seq INTEGER NOT NULL, 
	actor_id VARCHAR(36), 
	kind VARCHAR(40) NOT NULL, 
	snapshot JSON NOT NULL, 
	digest VARCHAR(64) NOT NULL, 
	previous_digest VARCHAR(64), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_graph_checkpoint_seq UNIQUE (graph_id, seq), 
	FOREIGN KEY(graph_id) REFERENCES graph_executions (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE message_channels (
	id VARCHAR(36) NOT NULL, 
	session_id VARCHAR(36) NOT NULL, 
	contract JSON NOT NULL, 
	contract_hash VARCHAR(64) NOT NULL, 
	enabled BOOLEAN NOT NULL, 
	opted_out BOOLEAN NOT NULL, 
	generation INTEGER NOT NULL, 
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(session_id) REFERENCES conversation_sessions (id)
);

CREATE TABLE model_quota_reservations (
	run_id VARCHAR(36) NOT NULL, 
	provider_id VARCHAR(36) NOT NULL, 
	minute_key VARCHAR(30) NOT NULL, 
	day_key VARCHAR(30) NOT NULL, 
	held_tokens BIGINT NOT NULL, 
	actual_tokens BIGINT, 
	status VARCHAR(20) NOT NULL, 
	PRIMARY KEY (run_id), 
	FOREIGN KEY(run_id) REFERENCES runs (id), 
	FOREIGN KEY(provider_id) REFERENCES providers (id)
);

CREATE TABLE model_route_receipts (
	run_id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	decision JSON NOT NULL, 
	digest VARCHAR(64) NOT NULL, 
	outcome JSON, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (run_id), 
	FOREIGN KEY(run_id) REFERENCES runs (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id)
);

CREATE TABLE model_usage (
	id VARCHAR(36) NOT NULL, 
	run_id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	provider_id VARCHAR(36) NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	privacy_class VARCHAR(20) NOT NULL, 
	input_tokens INTEGER, 
	output_tokens INTEGER, 
	reserved_micro BIGINT NOT NULL, 
	settled_micro BIGINT, 
	price_source VARCHAR(30) NOT NULL, 
	latency_ms BIGINT, 
	error_code VARCHAR(40), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(run_id) REFERENCES runs (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(provider_id) REFERENCES providers (id)
);

CREATE TABLE objective_key_results (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	objective_id VARCHAR(36) NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	source VARCHAR(32) NOT NULL, 
	filter_project_id VARCHAR(36), 
	unit VARCHAR(32) NOT NULL, 
	baseline_milli BIGINT NOT NULL, 
	target_milli BIGINT NOT NULL, 
	weight INTEGER NOT NULL, 
	freshness_days INTEGER NOT NULL, 
	state VARCHAR(20) NOT NULL, 
	revision INTEGER NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_okr_weight CHECK (weight BETWEEN 1 AND 100), 
	CONSTRAINT ck_okr_freshness CHECK (freshness_days BETWEEN 1 AND 365), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(objective_id) REFERENCES corporate_objectives (id), 
	FOREIGN KEY(filter_project_id) REFERENCES projects (id)
);

CREATE TABLE objective_milestones (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	objective_id VARCHAR(36) NOT NULL, 
	title VARCHAR(160) NOT NULL, 
	due_date VARCHAR(10) NOT NULL, 
	state VARCHAR(16) NOT NULL, 
	revision INTEGER NOT NULL, 
	evidence_kind VARCHAR(24), 
	evidence_id VARCHAR(36), 
	evidence_note VARCHAR(600), 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(objective_id) REFERENCES corporate_objectives (id)
);

CREATE TABLE operations_monitors (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	version INTEGER NOT NULL, 
	request_key VARCHAR(128) NOT NULL, 
	request_hash VARCHAR(64) NOT NULL, 
	source_kind VARCHAR(16) NOT NULL, 
	source_id VARCHAR(36) NOT NULL, 
	source_snapshot JSON NOT NULL, 
	policy JSON NOT NULL, 
	playbook JSON, 
	definition_hash VARCHAR(64) NOT NULL, 
	event_rule_id VARCHAR(36), 
	state VARCHAR(24) NOT NULL, 
	revision INTEGER NOT NULL, 
	enabled_at TIMESTAMP WITH TIME ZONE, 
	expires_at TIMESTAMP WITH TIME ZONE, 
	next_observation_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	last_checked_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	latest_observation_id VARCHAR(36), 
	active_incident_id VARCHAR(36), 
	health VARCHAR(16) NOT NULL, 
	severity VARCHAR(12) NOT NULL, 
	breach_streak INTEGER NOT NULL, 
	healthy_streak INTEGER NOT NULL, 
	observation_count INTEGER NOT NULL, 
	incident_count INTEGER NOT NULL, 
	last_alert_at TIMESTAMP WITH TIME ZONE, 
	receipt_sequence INTEGER NOT NULL, 
	receipt_hash VARCHAR(64), 
	last_error VARCHAR(300), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_operations_monitor_request UNIQUE (workspace_id, request_key), 
	CONSTRAINT uq_operations_monitor_version UNIQUE (workspace_id, actor_id, name, version), 
	CHECK (version >= 1 AND revision >= 0 AND observation_count >= 0 AND incident_count >= 0), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	UNIQUE (event_rule_id), 
	FOREIGN KEY(event_rule_id) REFERENCES event_rules (id)
);

CREATE TABLE portfolio_project_plans (
	project_id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	objective_id VARCHAR(36), 
	department_id VARCHAR(36), 
	owner_member_id VARCHAR(36), 
	owner_agent_id VARCHAR(36), 
	priority INTEGER NOT NULL, 
	state VARCHAR(20) NOT NULL, 
	start_date VARCHAR(10) NOT NULL, 
	due_date VARCHAR(10) NOT NULL, 
	revision INTEGER NOT NULL, 
	review_note VARCHAR(600) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (project_id), 
	CONSTRAINT ck_portfolio_priority CHECK (priority BETWEEN 1 AND 5), 
	CONSTRAINT ck_portfolio_owner CHECK ((owner_member_id IS NULL) != (owner_agent_id IS NULL)), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(objective_id) REFERENCES corporate_objectives (id), 
	FOREIGN KEY(department_id) REFERENCES org_departments (id), 
	FOREIGN KEY(owner_member_id) REFERENCES memberships (id), 
	FOREIGN KEY(owner_agent_id) REFERENCES agents (id)
);

CREATE TABLE product_acceptances (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	initiative_id VARCHAR(36) NOT NULL, 
	requirement_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	evidence JSON NOT NULL, 
	evidence_digest VARCHAR(64) NOT NULL, 
	source_digest VARCHAR(64) NOT NULL, 
	initiative_source_digest VARCHAR(64) NOT NULL, 
	state VARCHAR(20) NOT NULL, 
	revision INTEGER NOT NULL, 
	reviewed_by VARCHAR(36), 
	reviewed_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_product_acceptance_key UNIQUE (requirement_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(initiative_id) REFERENCES product_initiatives (id), 
	FOREIGN KEY(requirement_id) REFERENCES product_requirements (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	FOREIGN KEY(reviewed_by) REFERENCES users (id)
);

CREATE TABLE research_requests (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	session_id VARCHAR(36) NOT NULL, 
	invocation_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(100) NOT NULL, 
	spec JSON NOT NULL, 
	spec_hash VARCHAR(64) NOT NULL, 
	state VARCHAR(24) NOT NULL, 
	result JSON, 
	result_hash VARCHAR(64), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	finished_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_research_request_key UNIQUE (session_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(session_id) REFERENCES research_sessions (id), 
	UNIQUE (invocation_id), 
	FOREIGN KEY(invocation_id) REFERENCES tool_invocations (id)
);

CREATE TABLE reservations (
	id VARCHAR(36) NOT NULL, 
	run_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	maximum_micro_usd BIGINT NOT NULL, 
	actual_micro_usd BIGINT, 
	input_bound_tokens INTEGER NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(run_id) REFERENCES runs (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id)
);

CREATE TABLE run_knowledge_selections (
	run_id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	entries JSON NOT NULL, 
	selection_sha256 VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (run_id), 
	FOREIGN KEY(run_id) REFERENCES runs (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id)
);

CREATE TABLE run_model_policies (
	run_id VARCHAR(36) NOT NULL, 
	privacy_class VARCHAR(20) NOT NULL, 
	required_capabilities JSON NOT NULL, 
	input_price_micro BIGINT NOT NULL, 
	output_price_micro BIGINT NOT NULL, 
	model_revision VARCHAR(160) NOT NULL, 
	route_reason VARCHAR(100) NOT NULL, 
	PRIMARY KEY (run_id), 
	FOREIGN KEY(run_id) REFERENCES runs (id)
);

CREATE TABLE runtime_submissions (
	run_id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	runtime_id VARCHAR(60) NOT NULL, 
	contract_version VARCHAR(16) NOT NULL, 
	idempotency_key VARCHAR(128) NOT NULL, 
	request_sha256 VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (run_id), 
	CONSTRAINT uq_runtime_workspace_key UNIQUE (workspace_id, idempotency_key), 
	FOREIGN KEY(run_id) REFERENCES runs (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE sales_proposals (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	deal_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	spec JSON NOT NULL, 
	state VARCHAR(20) NOT NULL, 
	review_reason VARCHAR(700), 
	reviewed_by VARCHAR(36), 
	reviewed_at TIMESTAMP WITH TIME ZONE, 
	withdraw_reason VARCHAR(700), 
	revision INTEGER NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_sales_proposal_request UNIQUE (workspace_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(deal_id) REFERENCES sales_deals (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	FOREIGN KEY(reviewed_by) REFERENCES users (id)
);

CREATE TABLE schedule_events (
	id VARCHAR(36) NOT NULL, 
	schedule_id VARCHAR(36) NOT NULL, 
	seq INTEGER NOT NULL, 
	kind VARCHAR(32) NOT NULL, 
	payload JSON NOT NULL, 
	digest VARCHAR(64) NOT NULL, 
	previous_digest VARCHAR(64), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_schedule_event_seq UNIQUE (schedule_id, seq), 
	FOREIGN KEY(schedule_id) REFERENCES schedules (id)
);

CREATE TABLE spend_allocations (
	id VARCHAR(36) NOT NULL, 
	run_id VARCHAR(36) NOT NULL, 
	bucket_id VARCHAR(36) NOT NULL, 
	maximum_micro BIGINT NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (run_id, bucket_id), 
	FOREIGN KEY(run_id) REFERENCES runs (id), 
	FOREIGN KEY(bucket_id) REFERENCES spend_buckets (id)
);

CREATE TABLE stored_artifacts (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	run_id VARCHAR(36), 
	sha256 VARCHAR(64) NOT NULL, 
	byte_size BIGINT NOT NULL, 
	filename VARCHAR(180) NOT NULL, 
	content_type VARCHAR(100) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CHECK (byte_size >= 0), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(run_id) REFERENCES runs (id)
);

CREATE TABLE studio_proposals (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	studio_workspace_id VARCHAR(36) NOT NULL, 
	source_run_id VARCHAR(36), 
	title VARCHAR(140) NOT NULL, 
	base_tree_sha256 VARCHAR(64) NOT NULL, 
	changes JSON NOT NULL, 
	payload_hash VARCHAR(64) NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	applied_tree_sha256 VARCHAR(64), 
	decided_by VARCHAR(36), 
	decided_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(studio_workspace_id) REFERENCES studio_workspaces (id), 
	UNIQUE (source_run_id), 
	FOREIGN KEY(source_run_id) REFERENCES runs (id), 
	FOREIGN KEY(decided_by) REFERENCES users (id)
);

CREATE TABLE tool_request_receipts (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	invocation_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(128) NOT NULL, 
	request_hash VARCHAR(64) NOT NULL, 
	capability_hash VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_tool_request_key UNIQUE (workspace_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	UNIQUE (invocation_id), 
	FOREIGN KEY(invocation_id) REFERENCES tool_invocations (id)
);

CREATE TABLE workflows (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	run_id VARCHAR(36) NOT NULL, 
	state VARCHAR(32) NOT NULL, 
	step VARCHAR(80) NOT NULL, 
	sequence INTEGER NOT NULL, 
	cancel_requested BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	UNIQUE (run_id), 
	FOREIGN KEY(run_id) REFERENCES runs (id)
);

CREATE TABLE workforce_allocation_proposals (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	allocation_id VARCHAR(36) NOT NULL, 
	proposed_percent INTEGER NOT NULL, 
	expected_revision INTEGER NOT NULL, 
	snapshot_digest VARCHAR(64) NOT NULL, 
	start_date VARCHAR(10) NOT NULL, 
	end_date VARCHAR(10) NOT NULL, 
	state VARCHAR(16) NOT NULL, 
	revision INTEGER NOT NULL, 
	created_by VARCHAR(36) NOT NULL, 
	reviewed_by VARCHAR(36), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	reviewed_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_workforce_proposed_percent CHECK (proposed_percent BETWEEN 0 AND 100), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(allocation_id) REFERENCES portfolio_allocations (id), 
	FOREIGN KEY(created_by) REFERENCES users (id), 
	FOREIGN KEY(reviewed_by) REFERENCES users (id)
);

CREATE TABLE workforce_skills (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	agent_id VARCHAR(36) NOT NULL, 
	version_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	state VARCHAR(16) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_workforce_skill UNIQUE (agent_id, version_id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(agent_id) REFERENCES agents (id), 
	FOREIGN KEY(version_id) REFERENCES skill_versions (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id)
);

CREATE TABLE workforce_worklogs (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	employee_id VARCHAR(36) NOT NULL, 
	task_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	work_date VARCHAR(10) NOT NULL, 
	minutes INTEGER NOT NULL, 
	source_digest VARCHAR(64) NOT NULL, 
	state VARCHAR(16) NOT NULL, 
	revision INTEGER NOT NULL, 
	created_by VARCHAR(36) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_workforce_worklog_minutes CHECK (minutes BETWEEN 1 AND 1440), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(employee_id) REFERENCES human_employees (id), 
	FOREIGN KEY(task_id) REFERENCES human_tasks (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(created_by) REFERENCES users (id)
);

CREATE TABLE action_ledger (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	run_id VARCHAR(36) NOT NULL, 
	approval_id VARCHAR(36) NOT NULL, 
	operation VARCHAR(80) NOT NULL, 
	idempotency_key VARCHAR(64) NOT NULL, 
	payload_hash VARCHAR(64) NOT NULL, 
	status VARCHAR(30) NOT NULL, 
	receipt JSON, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(run_id) REFERENCES runs (id), 
	UNIQUE (approval_id), 
	FOREIGN KEY(approval_id) REFERENCES approvals (id), 
	UNIQUE (idempotency_key)
);

CREATE TABLE agent_execution_steps (
	run_id VARCHAR(36) NOT NULL, 
	execution_id VARCHAR(36) NOT NULL, 
	seq INTEGER NOT NULL, 
	messages JSON NOT NULL, 
	messages_hash VARCHAR(64) NOT NULL, 
	decision JSON, 
	observation JSON, 
	invocation_id VARCHAR(36), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (run_id), 
	CONSTRAINT uq_agent_execution_step UNIQUE (execution_id, seq), 
	FOREIGN KEY(run_id) REFERENCES runs (id), 
	FOREIGN KEY(execution_id) REFERENCES agent_executions (id), 
	FOREIGN KEY(invocation_id) REFERENCES tool_invocations (id)
);

CREATE TABLE agent_messages (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	sender_key VARCHAR(42) NOT NULL, 
	recipient_key VARCHAR(42) NOT NULL, 
	request_key VARCHAR(128) NOT NULL, 
	request_hash VARCHAR(64) NOT NULL, 
	thread_id VARCHAR(36) NOT NULL, 
	parent_id VARCHAR(36), 
	execution_id VARCHAR(36), 
	run_id VARCHAR(36), 
	category VARCHAR(24) NOT NULL, 
	classification VARCHAR(16) NOT NULL, 
	body JSON NOT NULL, 
	artifacts JSON NOT NULL, 
	content_hash VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	delivered_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	read_at TIMESTAMP WITH TIME ZONE, 
	acknowledged_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_agent_message_request UNIQUE (workspace_id, project_id, sender_key, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(parent_id) REFERENCES agent_messages (id), 
	FOREIGN KEY(execution_id) REFERENCES agent_executions (id), 
	FOREIGN KEY(run_id) REFERENCES runs (id)
);

CREATE TABLE ceo_kpis (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	cycle_id VARCHAR(36) NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	unit VARCHAR(40) NOT NULL, 
	baseline VARCHAR(100) NOT NULL, 
	target VARCHAR(100) NOT NULL, 
	observed VARCHAR(100), 
	source_evidence_id VARCHAR(36), 
	collection_method VARCHAR(400) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(cycle_id) REFERENCES ceo_cycles (id), 
	FOREIGN KEY(source_evidence_id) REFERENCES ceo_evidence (id)
);

CREATE TABLE ceo_work_items (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	cycle_id VARCHAR(36) NOT NULL, 
	option_id VARCHAR(36) NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	acceptance VARCHAR(1000) NOT NULL, 
	estimated_cost_cents BIGINT NOT NULL, 
	status VARCHAR(30) NOT NULL, 
	run_id VARCHAR(36), 
	verification_evidence_ids JSON NOT NULL, 
	reviewer_note TEXT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CHECK (estimated_cost_cents >= 0), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(cycle_id) REFERENCES ceo_cycles (id), 
	FOREIGN KEY(option_id) REFERENCES ceo_options (id), 
	FOREIGN KEY(run_id) REFERENCES runs (id)
);

CREATE TABLE channel_messages (
	id VARCHAR(36) NOT NULL, 
	channel_id VARCHAR(36) NOT NULL, 
	turn_id VARCHAR(36), 
	direction VARCHAR(12) NOT NULL, 
	request_key VARCHAR(100) NOT NULL, 
	payload JSON NOT NULL, 
	payload_hash VARCHAR(64) NOT NULL, 
	state VARCHAR(24) NOT NULL, 
	result JSON, 
	result_hash VARCHAR(64), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	finished_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_channel_message_request UNIQUE (channel_id, direction, request_key), 
	FOREIGN KEY(channel_id) REFERENCES message_channels (id), 
	FOREIGN KEY(turn_id) REFERENCES conversation_turns (id)
);

CREATE TABLE channel_notification_routes (
	id VARCHAR(36) NOT NULL, 
	channel_id VARCHAR(36) NOT NULL, 
	config JSON NOT NULL, 
	config_hash VARCHAR(64) NOT NULL, 
	enabled BOOLEAN NOT NULL, 
	generation INTEGER NOT NULL, 
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	last_checked_at TIMESTAMP WITH TIME ZONE, 
	last_status VARCHAR(32) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(channel_id) REFERENCES message_channels (id)
);

CREATE TABLE corporate_memory (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	agent_id VARCHAR(36), 
	execution_id VARCHAR(36), 
	team_id VARCHAR(36), 
	kind VARCHAR(16) NOT NULL, 
	scope VARCHAR(16) NOT NULL, 
	topic VARCHAR(120) NOT NULL, 
	body TEXT NOT NULL, 
	classification VARCHAR(16) NOT NULL, 
	provenance JSON NOT NULL, 
	digest VARCHAR(64) NOT NULL, 
	request_key VARCHAR(128) NOT NULL, 
	request_hash VARCHAR(64) NOT NULL, 
	state VARCHAR(16) NOT NULL, 
	reviewed_by VARCHAR(36), 
	reviewed_at TIMESTAMP WITH TIME ZONE, 
	supersedes_id VARCHAR(36), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	observed_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	last_used_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_memory_request UNIQUE (workspace_id, project_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(agent_id) REFERENCES agents (id), 
	FOREIGN KEY(execution_id) REFERENCES agent_executions (id), 
	FOREIGN KEY(team_id) REFERENCES collaboration_teams (id), 
	FOREIGN KEY(reviewed_by) REFERENCES users (id), 
	FOREIGN KEY(supersedes_id) REFERENCES corporate_memory (id)
);

CREATE TABLE diagnostic_rollbacks (
	proposal_id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	baseline_report_id VARCHAR(36) NOT NULL, 
	candidate_report_id VARCHAR(36) NOT NULL, 
	baseline_sha256 VARCHAR(64) NOT NULL, 
	candidate_sha256 VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (proposal_id), 
	FOREIGN KEY(proposal_id) REFERENCES studio_proposals (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(baseline_report_id) REFERENCES diagnostic_reports (id), 
	FOREIGN KEY(candidate_report_id) REFERENCES diagnostic_reports (id)
);

CREATE TABLE engineering_attempts (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	issue_id VARCHAR(36) NOT NULL, 
	run_id VARCHAR(36) NOT NULL, 
	ordinal INTEGER NOT NULL, 
	stage VARCHAR(16) NOT NULL, 
	prompt_sha256 VARCHAR(64) NOT NULL, 
	request_sha256 VARCHAR(64) NOT NULL, 
	parent_id VARCHAR(36), 
	result JSON, 
	result_sha256 VARCHAR(64), 
	validation_error TEXT, 
	proposal_id VARCHAR(36), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_engineering_attempt_ordinal UNIQUE (issue_id, ordinal), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(issue_id) REFERENCES engineering_issues (id), 
	UNIQUE (run_id), 
	FOREIGN KEY(run_id) REFERENCES runs (id), 
	FOREIGN KEY(parent_id) REFERENCES engineering_attempts (id), 
	UNIQUE (proposal_id), 
	FOREIGN KEY(proposal_id) REFERENCES studio_proposals (id)
);

CREATE TABLE event_deliveries (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	rule_id VARCHAR(36) NOT NULL, 
	event_id VARCHAR(36) NOT NULL, 
	rule_hash VARCHAR(64) NOT NULL, 
	event_hash VARCHAR(64) NOT NULL, 
	state VARCHAR(24) NOT NULL, 
	revision INTEGER NOT NULL, 
	rule_revision INTEGER NOT NULL, 
	attempts INTEGER NOT NULL, 
	cycle_attempts INTEGER NOT NULL, 
	replay_count INTEGER NOT NULL, 
	claim_token VARCHAR(36), 
	lease_until TIMESTAMP WITH TIME ZONE, 
	next_attempt_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	authorized_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	execution_id VARCHAR(36), 
	graph_id VARCHAR(36), 
	allocated_micro BIGINT NOT NULL, 
	spent_micro BIGINT NOT NULL, 
	held_micro BIGINT NOT NULL, 
	reason VARCHAR(300), 
	error_code VARCHAR(40), 
	receipt JSON NOT NULL, 
	emit_pending BOOLEAN NOT NULL, 
	emitted_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	claimed_at TIMESTAMP WITH TIME ZONE, 
	admitted_at TIMESTAMP WITH TIME ZONE, 
	settled_at TIMESTAMP WITH TIME ZONE, 
	last_checked_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_event_delivery UNIQUE (rule_id, event_id), 
	CHECK (allocated_micro >= 0 AND spent_micro >= 0 AND held_micro >= 0), 
	CHECK (revision >= 0 AND attempts >= 0 AND replay_count >= 0), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	FOREIGN KEY(rule_id) REFERENCES event_rules (id), 
	FOREIGN KEY(event_id) REFERENCES event_records (id), 
	UNIQUE (execution_id), 
	FOREIGN KEY(execution_id) REFERENCES agent_executions (id), 
	UNIQUE (graph_id), 
	FOREIGN KEY(graph_id) REFERENCES graph_executions (id)
);

CREATE TABLE executive_delegations (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	cycle_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	wave INTEGER NOT NULL, 
	execution_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(128) NOT NULL, 
	source_digest VARCHAR(64) NOT NULL, 
	template_digest VARCHAR(64) NOT NULL, 
	template_payload JSON NOT NULL, 
	state VARCHAR(20) NOT NULL, 
	result_digest VARCHAR(64), 
	result JSON, 
	revision INTEGER NOT NULL, 
	reviewed_by VARCHAR(36), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	reviewed_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_executive_wave_project UNIQUE (cycle_id, wave, project_id), 
	CONSTRAINT uq_executive_delegation_key UNIQUE (workspace_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(cycle_id) REFERENCES executive_cycles (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	UNIQUE (execution_id), 
	FOREIGN KEY(execution_id) REFERENCES agent_executions (id), 
	FOREIGN KEY(reviewed_by) REFERENCES users (id)
);

CREATE TABLE finance_entries (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	cost_center_id VARCHAR(36) NOT NULL, 
	category_id VARCHAR(36) NOT NULL, 
	budget_id VARCHAR(36), 
	project_id VARCHAR(36), 
	kind VARCHAR(12) NOT NULL, 
	currency VARCHAR(3) NOT NULL, 
	amount_minor BIGINT NOT NULL, 
	incurred_on VARCHAR(10) NOT NULL, 
	description VARCHAR(500) NOT NULL, 
	source_artifact_id VARCHAR(36) NOT NULL, 
	source_sha256 VARCHAR(64) NOT NULL, 
	source_row_digest VARCHAR(64) NOT NULL, 
	entry_digest VARCHAR(64) NOT NULL, 
	source_system VARCHAR(24) NOT NULL, 
	external_ref VARCHAR(120) NOT NULL, 
	state VARCHAR(16) NOT NULL, 
	revision INTEGER NOT NULL, 
	created_by VARCHAR(36) NOT NULL, 
	reviewed_by VARCHAR(36), 
	reconciled_by VARCHAR(36), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	reviewed_at TIMESTAMP WITH TIME ZONE, 
	reconciled_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_finance_entry_source_ref UNIQUE (workspace_id, source_system, external_ref), 
	CONSTRAINT ck_finance_entry_amount CHECK (amount_minor > 0 AND amount_minor <= 1000000000000), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(cost_center_id) REFERENCES finance_cost_centers (id), 
	FOREIGN KEY(category_id) REFERENCES finance_categories (id), 
	FOREIGN KEY(budget_id) REFERENCES finance_budgets (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(source_artifact_id) REFERENCES stored_artifacts (id), 
	FOREIGN KEY(created_by) REFERENCES users (id), 
	FOREIGN KEY(reviewed_by) REFERENCES users (id), 
	FOREIGN KEY(reconciled_by) REFERENCES users (id)
);

CREATE TABLE finance_import_batches (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	source_system VARCHAR(24) NOT NULL, 
	batch_key VARCHAR(120) NOT NULL, 
	source_artifact_id VARCHAR(36) NOT NULL, 
	source_sha256 VARCHAR(64) NOT NULL, 
	preview_digest VARCHAR(64) NOT NULL, 
	rows_imported INTEGER NOT NULL, 
	created_by VARCHAR(36) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_finance_import_batch UNIQUE (workspace_id, source_system, batch_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(source_artifact_id) REFERENCES stored_artifacts (id), 
	FOREIGN KEY(created_by) REFERENCES users (id)
);

CREATE TABLE graph_agent_links (
	execution_id VARCHAR(36) NOT NULL, 
	graph_id VARCHAR(36) NOT NULL, 
	node_id VARCHAR(240) NOT NULL, 
	PRIMARY KEY (execution_id), 
	CONSTRAINT uq_graph_node_execution UNIQUE (graph_id, node_id), 
	FOREIGN KEY(execution_id) REFERENCES agent_executions (id), 
	FOREIGN KEY(graph_id) REFERENCES graph_executions (id)
);

CREATE TABLE market_observations (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	monitor_id VARCHAR(36) NOT NULL, 
	research_request_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	period VARCHAR(10) NOT NULL, 
	metric_milli BIGINT NOT NULL, 
	sample_size INTEGER, 
	evidence JSON NOT NULL, 
	evidence_digest VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_market_capture_per_monitor UNIQUE (monitor_id, research_request_id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(monitor_id) REFERENCES market_monitors (id), 
	FOREIGN KEY(research_request_id) REFERENCES research_requests (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE objective_evidence (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	key_result_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	source_kind VARCHAR(24) NOT NULL, 
	source_id VARCHAR(36), 
	note VARCHAR(600) NOT NULL, 
	value_milli BIGINT NOT NULL, 
	observed_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	state VARCHAR(16) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	retracted_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(key_result_id) REFERENCES objective_key_results (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE objective_snapshots (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	key_result_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	source_digest VARCHAR(64) NOT NULL, 
	value_milli BIGINT, 
	progress_bps INTEGER, 
	quality VARCHAR(20) NOT NULL, 
	provenance JSON NOT NULL, 
	calculated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(key_result_id) REFERENCES objective_key_results (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE operations_observations (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	monitor_id VARCHAR(36) NOT NULL, 
	seq INTEGER NOT NULL, 
	definition_hash VARCHAR(64) NOT NULL, 
	health VARCHAR(16) NOT NULL, 
	severity VARCHAR(12) NOT NULL, 
	metric VARCHAR(40) NOT NULL, 
	value BIGINT, 
	reason VARCHAR(300) NOT NULL, 
	evidence JSON NOT NULL, 
	observation_hash VARCHAR(64) NOT NULL, 
	observed_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	valid_until TIMESTAMP WITH TIME ZONE NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_operations_observation_seq UNIQUE (monitor_id, seq), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	FOREIGN KEY(monitor_id) REFERENCES operations_monitors (id)
);

CREATE TABLE outbox_messages (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	workflow_id VARCHAR(36) NOT NULL, 
	run_id VARCHAR(36) NOT NULL, 
	event_type VARCHAR(50) NOT NULL, 
	state VARCHAR(20) NOT NULL, 
	attempt INTEGER NOT NULL, 
	lease_token VARCHAR(36), 
	lease_until TIMESTAMP WITH TIME ZONE, 
	error VARCHAR(300), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (run_id, event_type), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(workflow_id) REFERENCES workflows (id), 
	FOREIGN KEY(run_id) REFERENCES runs (id)
);

CREATE TABLE sales_outreach (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	contact_id VARCHAR(36) NOT NULL, 
	deal_id VARCHAR(36), 
	proposal_id VARCHAR(36), 
	actor_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(120) NOT NULL, 
	spec JSON NOT NULL, 
	consent_revision INTEGER NOT NULL, 
	state VARCHAR(20) NOT NULL, 
	review_reason VARCHAR(700), 
	reviewed_by VARCHAR(36), 
	reviewed_at TIMESTAMP WITH TIME ZONE, 
	operation_id VARCHAR(36), 
	dispatch_at TIMESTAMP WITH TIME ZONE, 
	completed_at TIMESTAMP WITH TIME ZONE, 
	withdraw_reason VARCHAR(700), 
	revision INTEGER NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_sales_outreach_request UNIQUE (workspace_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(contact_id) REFERENCES sales_contacts (id), 
	FOREIGN KEY(deal_id) REFERENCES sales_deals (id), 
	FOREIGN KEY(proposal_id) REFERENCES sales_proposals (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	FOREIGN KEY(reviewed_by) REFERENCES users (id)
);

CREATE TABLE schedule_occurrences (
	id VARCHAR(36) NOT NULL, 
	schedule_id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	due_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	definition_hash VARCHAR(64) NOT NULL, 
	due_hash VARCHAR(64) NOT NULL, 
	state VARCHAR(24) NOT NULL, 
	schedule_revision INTEGER NOT NULL, 
	claim_token VARCHAR(36), 
	lease_until TIMESTAMP WITH TIME ZONE, 
	claim_attempts INTEGER NOT NULL, 
	execution_id VARCHAR(36), 
	graph_id VARCHAR(36), 
	allocated_micro BIGINT NOT NULL, 
	spent_micro BIGINT NOT NULL, 
	held_micro BIGINT NOT NULL, 
	reason VARCHAR(300), 
	receipt JSON NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	claimed_at TIMESTAMP WITH TIME ZONE, 
	settled_at TIMESTAMP WITH TIME ZONE, 
	last_checked_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_schedule_due UNIQUE (schedule_id, due_at), 
	CHECK (allocated_micro >= 0 AND spent_micro >= 0 AND held_micro >= 0), 
	FOREIGN KEY(schedule_id) REFERENCES schedules (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	UNIQUE (execution_id), 
	FOREIGN KEY(execution_id) REFERENCES agent_executions (id), 
	UNIQUE (graph_id), 
	FOREIGN KEY(graph_id) REFERENCES graph_executions (id)
);

CREATE TABLE skill_evaluations (
	id VARCHAR(36) NOT NULL, 
	version_id VARCHAR(36) NOT NULL, 
	execution_id VARCHAR(36) NOT NULL, 
	baseline_execution_id VARCHAR(36), 
	actor_id VARCHAR(36) NOT NULL, 
	evidence JSON NOT NULL, 
	digest VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(version_id) REFERENCES skill_versions (id), 
	UNIQUE (execution_id), 
	FOREIGN KEY(execution_id) REFERENCES agent_executions (id), 
	FOREIGN KEY(baseline_execution_id) REFERENCES agent_executions (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE team_assignments (
	id VARCHAR(36) NOT NULL, 
	team_id VARCHAR(36) NOT NULL, 
	agent_id VARCHAR(36) NOT NULL, 
	parent_id VARCHAR(36), 
	execution_id VARCHAR(36), 
	request_key VARCHAR(128) NOT NULL, 
	request_hash VARCHAR(64) NOT NULL, 
	spec JSON NOT NULL, 
	depth INTEGER NOT NULL, 
	state VARCHAR(20) NOT NULL, 
	cancel_requested BOOLEAN NOT NULL, 
	negotiation JSON, 
	review JSON, 
	resolution JSON, 
	result_hash VARCHAR(64), 
	reason VARCHAR(300), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_team_assignment_request UNIQUE (team_id, request_key), 
	FOREIGN KEY(team_id) REFERENCES collaboration_teams (id), 
	FOREIGN KEY(agent_id) REFERENCES agents (id), 
	FOREIGN KEY(parent_id) REFERENCES team_assignments (id), 
	UNIQUE (execution_id), 
	FOREIGN KEY(execution_id) REFERENCES agent_executions (id)
);

CREATE TABLE voice_receipts (
	id VARCHAR(36) NOT NULL, 
	session_id VARCHAR(36) NOT NULL, 
	turn_id VARCHAR(36), 
	request_key VARCHAR(100) NOT NULL, 
	operation VARCHAR(12) NOT NULL, 
	input_hash VARCHAR(64) NOT NULL, 
	adapter VARCHAR(64) NOT NULL, 
	state VARCHAR(24) NOT NULL, 
	metadata_json JSON NOT NULL, 
	result_hash VARCHAR(64), 
	receipt_hash VARCHAR(64), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	finished_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_voice_request UNIQUE (session_id, request_key), 
	FOREIGN KEY(session_id) REFERENCES conversation_sessions (id), 
	FOREIGN KEY(turn_id) REFERENCES conversation_turns (id)
);

CREATE TABLE workflow_checkpoints (
	id VARCHAR(36) NOT NULL, 
	workflow_id VARCHAR(36) NOT NULL, 
	seq INTEGER NOT NULL, 
	state VARCHAR(32) NOT NULL, 
	step VARCHAR(80) NOT NULL, 
	summary JSON NOT NULL, 
	summary_hash VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (workflow_id, seq), 
	FOREIGN KEY(workflow_id) REFERENCES workflows (id)
);

CREATE TABLE event_receipts (
	id VARCHAR(36) NOT NULL, 
	rule_id VARCHAR(36) NOT NULL, 
	event_id VARCHAR(36), 
	delivery_id VARCHAR(36), 
	seq INTEGER NOT NULL, 
	kind VARCHAR(40) NOT NULL, 
	payload JSON NOT NULL, 
	digest VARCHAR(64) NOT NULL, 
	previous_digest VARCHAR(64), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_event_receipt_seq UNIQUE (rule_id, seq), 
	FOREIGN KEY(rule_id) REFERENCES event_rules (id), 
	FOREIGN KEY(event_id) REFERENCES event_records (id), 
	FOREIGN KEY(delivery_id) REFERENCES event_deliveries (id)
);

CREATE TABLE market_selections (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	monitor_id VARCHAR(36) NOT NULL, 
	observation_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	period VARCHAR(10) NOT NULL, 
	candidates_digest VARCHAR(64) NOT NULL, 
	reason TEXT NOT NULL, 
	decision_digest VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(monitor_id) REFERENCES market_monitors (id), 
	FOREIGN KEY(observation_id) REFERENCES market_observations (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE operations_incidents (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	monitor_id VARCHAR(36) NOT NULL, 
	episode INTEGER NOT NULL, 
	fingerprint VARCHAR(64) NOT NULL, 
	binding_hash VARCHAR(64) NOT NULL, 
	opened_observation_id VARCHAR(36) NOT NULL, 
	latest_observation_id VARCHAR(36) NOT NULL, 
	active_key VARCHAR(12), 
	state VARCHAR(24) NOT NULL, 
	health VARCHAR(16) NOT NULL, 
	severity VARCHAR(12) NOT NULL, 
	revision INTEGER NOT NULL, 
	assigned_to VARCHAR(36), 
	acknowledged_at TIMESTAMP WITH TIME ZONE, 
	suppressed_until TIMESTAMP WITH TIME ZONE, 
	escalation_level INTEGER NOT NULL, 
	next_escalation_at TIMESTAMP WITH TIME ZONE, 
	response_count INTEGER NOT NULL, 
	closure_observation_id VARCHAR(36), 
	closure_observation_hash VARCHAR(64), 
	resolution_note VARCHAR(500), 
	closed_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_operations_active_incident UNIQUE (monitor_id, active_key), 
	CONSTRAINT uq_operations_incident_episode UNIQUE (monitor_id, episode), 
	CHECK (revision >= 0 AND escalation_level >= 0 AND escalation_level <= 3 AND response_count >= 0), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	FOREIGN KEY(monitor_id) REFERENCES operations_monitors (id), 
	FOREIGN KEY(opened_observation_id) REFERENCES operations_observations (id), 
	FOREIGN KEY(latest_observation_id) REFERENCES operations_observations (id), 
	FOREIGN KEY(assigned_to) REFERENCES users (id), 
	FOREIGN KEY(closure_observation_id) REFERENCES operations_observations (id)
);

CREATE TABLE operations_responses (
	id VARCHAR(36) NOT NULL, 
	workspace_id VARCHAR(36) NOT NULL, 
	actor_id VARCHAR(36) NOT NULL, 
	monitor_id VARCHAR(36) NOT NULL, 
	incident_id VARCHAR(36) NOT NULL, 
	observation_id VARCHAR(36) NOT NULL, 
	request_key VARCHAR(128) NOT NULL, 
	request_hash VARCHAR(64) NOT NULL, 
	binding_hash VARCHAR(64) NOT NULL, 
	definition_hash VARCHAR(64) NOT NULL, 
	observation_hash VARCHAR(64) NOT NULL, 
	state VARCHAR(24) NOT NULL, 
	event_id VARCHAR(36), 
	delivery_id VARCHAR(36), 
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	last_error VARCHAR(300), 
	last_checked_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_operations_response_request UNIQUE (workspace_id, request_key), 
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id), 
	FOREIGN KEY(monitor_id) REFERENCES operations_monitors (id), 
	FOREIGN KEY(incident_id) REFERENCES operations_incidents (id), 
	FOREIGN KEY(observation_id) REFERENCES operations_observations (id), 
	UNIQUE (event_id), 
	FOREIGN KEY(event_id) REFERENCES event_records (id), 
	UNIQUE (delivery_id), 
	FOREIGN KEY(delivery_id) REFERENCES event_deliveries (id)
);

CREATE TABLE operations_receipts (
	id VARCHAR(36) NOT NULL, 
	monitor_id VARCHAR(36) NOT NULL, 
	incident_id VARCHAR(36), 
	response_id VARCHAR(36), 
	seq INTEGER NOT NULL, 
	kind VARCHAR(40) NOT NULL, 
	payload JSON NOT NULL, 
	digest VARCHAR(64) NOT NULL, 
	previous_digest VARCHAR(64), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_operations_receipt_seq UNIQUE (monitor_id, seq), 
	FOREIGN KEY(monitor_id) REFERENCES operations_monitors (id), 
	FOREIGN KEY(incident_id) REFERENCES operations_incidents (id), 
	FOREIGN KEY(response_id) REFERENCES operations_responses (id)
);

CREATE INDEX ix_scheduler_workers_last_seen_at ON scheduler_workers (last_seen_at);

CREATE UNIQUE INDEX ix_users_email ON users (email);

CREATE INDEX ix_workspaces_last_dispatch_at ON workspaces (last_dispatch_at);

CREATE INDEX ix_workspaces_state ON workspaces (state);

CREATE INDEX ix_audit_events_workspace_id ON audit_events (workspace_id);

CREATE INDEX ix_benchmark_campaigns_workspace_id ON benchmark_campaigns (workspace_id);

CREATE INDEX ix_bi_datasets_workspace_id ON bi_datasets (workspace_id);

CREATE INDEX ix_bi_pipeline_runs_workspace_id ON bi_pipeline_runs (workspace_id);

CREATE INDEX ix_bi_receipts_workspace_id ON bi_receipts (workspace_id);

CREATE INDEX ix_company_invitations_state ON company_invitations (state);

CREATE INDEX ix_company_invitations_workspace_id ON company_invitations (workspace_id);

CREATE INDEX ix_company_receipts_workspace_id ON company_receipts (workspace_id);

CREATE INDEX ix_customer_receipts_workspace_id ON customer_receipts (workspace_id);

CREATE INDEX ix_customer_tickets_workspace_id ON customer_tickets (workspace_id);

CREATE INDEX ix_executive_receipts_workspace_id ON executive_receipts (workspace_id);

CREATE INDEX ix_executive_report_policies_next_due_at ON executive_report_policies (next_due_at);

CREATE INDEX ix_executive_report_policies_workspace_id ON executive_report_policies (workspace_id);

CREATE INDEX ix_executive_report_receipts_workspace_id ON executive_report_receipts (workspace_id);

CREATE INDEX ix_finance_categories_workspace_id ON finance_categories (workspace_id);

CREATE INDEX ix_finance_receipts_workspace_id ON finance_receipts (workspace_id);

CREATE INDEX ix_financial_analyses_workspace_id ON financial_analyses (workspace_id);

CREATE INDEX ix_financial_intelligence_receipts_workspace_id ON financial_intelligence_receipts (workspace_id);

CREATE INDEX ix_governance_policies_workspace_id ON governance_policies (workspace_id);

CREATE INDEX ix_governance_receipts_workspace_id ON governance_receipts (workspace_id);

CREATE INDEX ix_graph_definitions_workspace_id ON graph_definitions (workspace_id);

CREATE INDEX ix_interview_receipts_workspace_id ON interview_receipts (workspace_id);

CREATE UNIQUE INDEX ix_login_sessions_token_hash ON login_sessions (token_hash);

CREATE INDEX ix_login_sessions_user_id ON login_sessions (user_id);

CREATE INDEX ix_market_receipts_workspace_id ON market_receipts (workspace_id);

CREATE INDEX ix_market_subjects_workspace_id ON market_subjects (workspace_id);

CREATE INDEX ix_marketing_campaigns_workspace_id ON marketing_campaigns (workspace_id);

CREATE INDEX ix_marketing_receipts_workspace_id ON marketing_receipts (workspace_id);

CREATE INDEX ix_mcp_connections_workspace_id ON mcp_connections (workspace_id);

CREATE INDEX ix_memberships_user_id ON memberships (user_id);

CREATE INDEX ix_memberships_workspace_id ON memberships (workspace_id);

CREATE INDEX ix_objective_receipts_workspace_id ON objective_receipts (workspace_id);

CREATE INDEX ix_opportunity_cases_workspace_id ON opportunity_cases (workspace_id);

CREATE INDEX ix_opportunity_receipts_workspace_id ON opportunity_receipts (workspace_id);

CREATE INDEX ix_optimization_cases_workspace_id ON optimization_cases (workspace_id);

CREATE INDEX ix_optimization_receipts_workspace_id ON optimization_receipts (workspace_id);

CREATE INDEX ix_org_departments_company_parent ON org_departments (workspace_id, parent_id);

CREATE INDEX ix_org_departments_workspace_id ON org_departments (workspace_id);

CREATE INDEX ix_org_receipts_workspace_id ON org_receipts (workspace_id);

CREATE INDEX ix_portfolio_dependencies_workspace_id ON portfolio_dependencies (workspace_id);

CREATE INDEX ix_portfolio_receipts_workspace_id ON portfolio_receipts (workspace_id);

CREATE INDEX ix_product_receipts_workspace_id ON product_receipts (workspace_id);

CREATE INDEX ix_projects_workspace_id ON projects (workspace_id);

CREATE INDEX ix_providers_workspace_id ON providers (workspace_id);

CREATE INDEX ix_recruitment_jobs_workspace_id ON recruitment_jobs (workspace_id);

CREATE INDEX ix_recruitment_receipts_workspace_id ON recruitment_receipts (workspace_id);

CREATE INDEX ix_risk_cases_workspace_id ON risk_cases (workspace_id);

CREATE INDEX ix_risk_receipts_workspace_id ON risk_receipts (workspace_id);

CREATE INDEX ix_sales_accounts_workspace_id ON sales_accounts (workspace_id);

CREATE INDEX ix_sales_receipts_workspace_id ON sales_receipts (workspace_id);

CREATE INDEX ix_strategy_cycles_workspace_id ON strategy_cycles (workspace_id);

CREATE INDEX ix_strategy_receipts_workspace_id ON strategy_receipts (workspace_id);

CREATE INDEX ix_verification_cases_subject_id ON verification_cases (subject_id);

CREATE INDEX ix_verification_cases_workspace_id ON verification_cases (workspace_id);

CREATE INDEX ix_verification_subject ON verification_cases (workspace_id, subject_kind, subject_id);

CREATE INDEX ix_verification_receipts_workspace_id ON verification_receipts (workspace_id);

CREATE INDEX ix_workforce_capacities_workspace_id ON workforce_capacities (workspace_id);

CREATE INDEX ix_workforce_intelligence_receipts_workspace_id ON workforce_intelligence_receipts (workspace_id);

CREATE INDEX ix_agents_workspace_id ON agents (workspace_id);

CREATE INDEX ix_benchmark_observations_campaign_id ON benchmark_observations (campaign_id);

CREATE INDEX ix_benchmark_observations_workspace_id ON benchmark_observations (workspace_id);

CREATE INDEX ix_benchmark_receipts_campaign_id ON benchmark_receipts (campaign_id);

CREATE INDEX ix_benchmark_receipts_workspace_id ON benchmark_receipts (workspace_id);

CREATE INDEX ix_bi_kpis_dataset_id ON bi_kpis (dataset_id);

CREATE INDEX ix_bi_kpis_workspace_id ON bi_kpis (workspace_id);

CREATE INDEX ix_ceo_goals_project_id ON ceo_goals (project_id);

CREATE INDEX ix_ceo_goals_workspace_id ON ceo_goals (workspace_id);

CREATE INDEX ix_collaboration_teams_workspace_id ON collaboration_teams (workspace_id);

CREATE INDEX ix_customer_responses_ticket_id ON customer_responses (ticket_id);

CREATE INDEX ix_customer_responses_workspace_id ON customer_responses (workspace_id);

CREATE INDEX ix_executive_briefings_workspace_id ON executive_briefings (workspace_id);

CREATE INDEX ix_finance_cost_centers_workspace_id ON finance_cost_centers (workspace_id);

CREATE INDEX ix_financial_scenarios_analysis_id ON financial_scenarios (analysis_id);

CREATE INDEX ix_financial_scenarios_workspace_id ON financial_scenarios (workspace_id);

CREATE INDEX ix_governance_requests_policy_id ON governance_requests (policy_id);

CREATE INDEX ix_governance_requests_workspace_id ON governance_requests (workspace_id);

CREATE INDEX ix_human_employees_workspace_id ON human_employees (workspace_id);

CREATE INDEX ix_knowledge_documents_project_id ON knowledge_documents (project_id);

CREATE INDEX ix_knowledge_documents_workspace_id ON knowledge_documents (workspace_id);

CREATE INDEX ix_knowledge_project_trust ON knowledge_documents (project_id, trust_state);

CREATE INDEX ix_local_model_resource_profiles_workspace_id ON local_model_resource_profiles (workspace_id);

CREATE INDEX ix_market_monitors_subject_id ON market_monitors (subject_id);

CREATE INDEX ix_market_monitors_workspace_id ON market_monitors (workspace_id);

CREATE INDEX ix_marketing_content_campaign_id ON marketing_content (campaign_id);

CREATE INDEX ix_marketing_content_workspace_id ON marketing_content (workspace_id);

CREATE INDEX ix_model_cards_workspace_id ON model_cards (workspace_id);

CREATE INDEX ix_model_quota_buckets_provider_id ON model_quota_buckets (provider_id);

CREATE INDEX ix_opportunity_experiments_case_id ON opportunity_experiments (case_id);

CREATE INDEX ix_opportunity_experiments_workspace_id ON opportunity_experiments (workspace_id);

CREATE INDEX ix_optimization_evaluations_case_id ON optimization_evaluations (case_id);

CREATE INDEX ix_optimization_evaluations_workspace_id ON optimization_evaluations (workspace_id);

CREATE INDEX ix_org_roles_company_parent ON org_roles (workspace_id, parent_id);

CREATE INDEX ix_org_roles_workspace_id ON org_roles (workspace_id);

CREATE INDEX ix_portfolio_milestone_project_state ON portfolio_milestones (workspace_id, project_id, state);

CREATE INDEX ix_portfolio_milestones_project_id ON portfolio_milestones (project_id);

CREATE INDEX ix_portfolio_milestones_workspace_id ON portfolio_milestones (workspace_id);

CREATE INDEX ix_portfolio_proposals_project_id ON portfolio_proposals (project_id);

CREATE INDEX ix_portfolio_proposals_workspace_id ON portfolio_proposals (workspace_id);

CREATE INDEX ix_portfolio_risks_project_id ON portfolio_risks (project_id);

CREATE INDEX ix_portfolio_risks_workspace_id ON portfolio_risks (workspace_id);

CREATE INDEX ix_product_initiatives_project_id ON product_initiatives (project_id);

CREATE INDEX ix_product_initiatives_workspace_id ON product_initiatives (workspace_id);

CREATE INDEX ix_recruitment_applications_job_id ON recruitment_applications (job_id);

CREATE INDEX ix_recruitment_applications_workspace_id ON recruitment_applications (workspace_id);

CREATE INDEX ix_risk_scenarios_case_id ON risk_scenarios (case_id);

CREATE INDEX ix_risk_scenarios_workspace_id ON risk_scenarios (workspace_id);

CREATE INDEX ix_risk_warnings_case_id ON risk_warnings (case_id);

CREATE INDEX ix_risk_warnings_workspace_id ON risk_warnings (workspace_id);

CREATE INDEX ix_sales_account_plans_account_id ON sales_account_plans (account_id);

CREATE INDEX ix_sales_account_plans_workspace_id ON sales_account_plans (workspace_id);

CREATE INDEX ix_sales_contacts_account_id ON sales_contacts (account_id);

CREATE INDEX ix_sales_contacts_workspace_id ON sales_contacts (workspace_id);

CREATE INDEX ix_strategy_followups_cycle_id ON strategy_followups (cycle_id);

CREATE INDEX ix_strategy_followups_workspace_id ON strategy_followups (workspace_id);

CREATE INDEX ix_strategy_proposals_cycle_id ON strategy_proposals (cycle_id);

CREATE INDEX ix_strategy_proposals_workspace_id ON strategy_proposals (workspace_id);

CREATE UNIQUE INDEX ix_studio_workspaces_project_id ON studio_workspaces (project_id);

CREATE INDEX ix_studio_workspaces_workspace_id ON studio_workspaces (workspace_id);

CREATE INDEX ix_verification_checks_case_id ON verification_checks (case_id);

CREATE INDEX ix_verification_checks_workspace_id ON verification_checks (workspace_id);

CREATE INDEX ix_workforce_output_reviews_workspace_id ON workforce_output_reviews (workspace_id);

CREATE INDEX ix_application_connectors_project_id ON application_connectors (project_id);

CREATE INDEX ix_application_connectors_workspace_id ON application_connectors (workspace_id);

CREATE INDEX ix_ceo_cycles_goal_id ON ceo_cycles (goal_id);

CREATE INDEX ix_ceo_cycles_goal_stage ON ceo_cycles (goal_id, stage);

CREATE INDEX ix_ceo_cycles_project_id ON ceo_cycles (project_id);

CREATE INDEX ix_ceo_cycles_workspace_id ON ceo_cycles (workspace_id);

CREATE INDEX ix_conversation_sessions_workspace_id ON conversation_sessions (workspace_id);

CREATE INDEX ix_corporate_objective_parent ON corporate_objectives (workspace_id, parent_id);

CREATE INDEX ix_corporate_objectives_workspace_id ON corporate_objectives (workspace_id);

CREATE INDEX ix_diagnostic_reports_studio_workspace_id ON diagnostic_reports (studio_workspace_id);

CREATE INDEX ix_diagnostic_reports_workspace_id ON diagnostic_reports (workspace_id);

CREATE INDEX ix_engineering_issues_project_id ON engineering_issues (project_id);

CREATE INDEX ix_engineering_issues_studio_workspace_id ON engineering_issues (studio_workspace_id);

CREATE INDEX ix_engineering_issues_workspace_id ON engineering_issues (workspace_id);

CREATE INDEX ix_event_records_actor_id ON event_records (actor_id);

CREATE INDEX ix_event_records_workspace_id ON event_records (workspace_id);

CREATE INDEX ix_event_source_sequence ON event_records (workspace_id, source_kind, source_id, seq);

CREATE INDEX ix_event_rules_actor_id ON event_rules (actor_id);

CREATE INDEX ix_event_rules_expires_at ON event_rules (expires_at);

CREATE INDEX ix_event_rules_last_collected_at ON event_rules (last_collected_at);

CREATE INDEX ix_event_rules_last_evaluated_at ON event_rules (last_evaluated_at);

CREATE INDEX ix_event_rules_last_selected_at ON event_rules (last_selected_at);

CREATE INDEX ix_event_rules_source_id ON event_rules (source_id);

CREATE INDEX ix_event_rules_state ON event_rules (state);

CREATE INDEX ix_event_rules_workspace_id ON event_rules (workspace_id);

CREATE INDEX ix_finance_budgets_cost_center_id ON finance_budgets (cost_center_id);

CREATE INDEX ix_finance_budgets_workspace_id ON finance_budgets (workspace_id);

CREATE INDEX ix_git_reviews_studio_workspace_id ON git_reviews (studio_workspace_id);

CREATE INDEX ix_git_reviews_workspace_id ON git_reviews (workspace_id);

CREATE INDEX ix_governance_votes_request_id ON governance_votes (request_id);

CREATE INDEX ix_governance_votes_workspace_id ON governance_votes (workspace_id);

CREATE INDEX ix_graph_executions_workspace_id ON graph_executions (workspace_id);

CREATE INDEX ix_human_receipts_employee_id ON human_receipts (employee_id);

CREATE INDEX ix_human_receipts_workspace_id ON human_receipts (workspace_id);

CREATE INDEX ix_human_tasks_company_employee_state ON human_tasks (workspace_id, employee_id, state);

CREATE INDEX ix_human_tasks_employee_id ON human_tasks (employee_id);

CREATE INDEX ix_human_tasks_workspace_id ON human_tasks (workspace_id);

CREATE UNIQUE INDEX ix_interview_sessions_access_token_hash ON interview_sessions (access_token_hash);

CREATE INDEX ix_interview_sessions_application_id ON interview_sessions (application_id);

CREATE INDEX ix_interview_sessions_job_id ON interview_sessions (job_id);

CREATE INDEX ix_interview_sessions_workspace_id ON interview_sessions (workspace_id);

CREATE INDEX ix_knowledge_chunks_document_id ON knowledge_chunks (document_id);

CREATE INDEX ix_knowledge_source_scope ON knowledge_source_versions (workspace_id, project_id);

CREATE INDEX ix_market_reports_monitor_id ON market_reports (monitor_id);

CREATE INDEX ix_market_reports_workspace_id ON market_reports (workspace_id);

CREATE INDEX ix_marketing_observations_content_id ON marketing_observations (content_id);

CREATE INDEX ix_marketing_observations_workspace_id ON marketing_observations (workspace_id);

CREATE INDEX ix_opportunity_outcomes_case_id ON opportunity_outcomes (case_id);

CREATE INDEX ix_opportunity_outcomes_workspace_id ON opportunity_outcomes (workspace_id);

CREATE INDEX ix_org_assignments_company_department ON org_assignments (workspace_id, department_id);

CREATE INDEX ix_org_assignments_workspace_id ON org_assignments (workspace_id);

CREATE INDEX ix_portfolio_allocations_project_id ON portfolio_allocations (project_id);

CREATE INDEX ix_portfolio_allocations_workspace_id ON portfolio_allocations (workspace_id);

CREATE INDEX ix_product_experiments_initiative_id ON product_experiments (initiative_id);

CREATE INDEX ix_product_experiments_workspace_id ON product_experiments (workspace_id);

CREATE INDEX ix_product_feedback_initiative_id ON product_feedback (initiative_id);

CREATE INDEX ix_product_feedback_workspace_id ON product_feedback (workspace_id);

CREATE INDEX ix_product_releases_initiative_id ON product_releases (initiative_id);

CREATE INDEX ix_product_releases_workspace_id ON product_releases (workspace_id);

CREATE INDEX ix_product_requirements_initiative_id ON product_requirements (initiative_id);

CREATE INDEX ix_product_requirements_workspace_id ON product_requirements (workspace_id);

CREATE INDEX ix_product_roadmap_items_initiative_id ON product_roadmap_items (initiative_id);

CREATE INDEX ix_product_roadmap_items_workspace_id ON product_roadmap_items (workspace_id);

CREATE INDEX ix_repository_indexes_project_id ON repository_indexes (project_id);

CREATE INDEX ix_repository_indexes_workspace_id ON repository_indexes (workspace_id);

CREATE INDEX ix_research_sessions_project_id ON research_sessions (project_id);

CREATE INDEX ix_research_sessions_workspace_id ON research_sessions (workspace_id);

CREATE INDEX ix_risk_mitigations_case_id ON risk_mitigations (case_id);

CREATE INDEX ix_risk_mitigations_workspace_id ON risk_mitigations (workspace_id);

CREATE INDEX ix_runs_actor_id ON runs (actor_id);

CREATE INDEX ix_runs_company_status_created ON runs (workspace_id, status, created_at);

CREATE INDEX ix_runs_company_status_finished ON runs (workspace_id, status, finished_at);

CREATE INDEX ix_runs_project_id ON runs (project_id);

CREATE INDEX ix_runs_project_status ON runs (project_id, status);

CREATE INDEX ix_runs_status ON runs (status);

CREATE INDEX ix_runs_workspace_id ON runs (workspace_id);

CREATE INDEX ix_sales_deals_account_id ON sales_deals (account_id);

CREATE INDEX ix_sales_deals_contact_id ON sales_deals (contact_id);

CREATE INDEX ix_sales_deals_workspace_id ON sales_deals (workspace_id);

CREATE INDEX ix_schedules_expires_at ON schedules (expires_at);

CREATE INDEX ix_schedules_next_due_at ON schedules (next_due_at);

CREATE INDEX ix_schedules_state ON schedules (state);

CREATE INDEX ix_schedules_workspace_id ON schedules (workspace_id);

CREATE INDEX ix_skill_scope ON skill_versions (workspace_id, project_id, state);

CREATE INDEX ix_skill_versions_project_id ON skill_versions (project_id);

CREATE INDEX ix_skill_versions_workspace_id ON skill_versions (workspace_id);

CREATE INDEX ix_studio_checks_studio_workspace_id ON studio_checks (studio_workspace_id);

CREATE INDEX ix_studio_checks_workspace_id ON studio_checks (workspace_id);

CREATE INDEX ix_studio_export_approvals_studio_workspace_id ON studio_export_approvals (studio_workspace_id);

CREATE INDEX ix_studio_export_approvals_workspace_id ON studio_export_approvals (workspace_id);

CREATE INDEX ix_studio_releases_studio_workspace_id ON studio_releases (studio_workspace_id);

CREATE INDEX ix_studio_releases_workspace_id ON studio_releases (workspace_id);

CREATE INDEX ix_tool_grants_agent_id ON tool_grants (agent_id);

CREATE INDEX ix_tool_grants_project_id ON tool_grants (project_id);

CREATE INDEX ix_tool_grants_workspace_id ON tool_grants (workspace_id);

CREATE INDEX ix_tool_invocations_agent_id ON tool_invocations (agent_id);

CREATE INDEX ix_tool_invocations_project_created ON tool_invocations (project_id, created_at);

CREATE INDEX ix_tool_invocations_project_id ON tool_invocations (project_id);

CREATE INDEX ix_tool_invocations_workspace_id ON tool_invocations (workspace_id);

CREATE INDEX ix_workforce_projects_agent_id ON workforce_projects (agent_id);

CREATE INDEX ix_workforce_projects_company_agent_state ON workforce_projects (workspace_id, agent_id, state);

CREATE INDEX ix_workforce_projects_workspace_id ON workforce_projects (workspace_id);

CREATE INDEX ix_workforce_receipts_agent_id ON workforce_receipts (agent_id);

CREATE INDEX ix_workforce_receipts_workspace_id ON workforce_receipts (workspace_id);

CREATE INDEX ix_agent_executions_workspace_id ON agent_executions (workspace_id);

CREATE INDEX ix_application_callbacks_connector_id ON application_callbacks (connector_id);

CREATE INDEX ix_application_operations_connector_id ON application_operations (connector_id);

CREATE INDEX ix_application_operations_workspace_id ON application_operations (workspace_id);

CREATE INDEX ix_approvals_project_id ON approvals (project_id);

CREATE INDEX ix_approvals_run_id ON approvals (run_id);

CREATE INDEX ix_approvals_workspace_id ON approvals (workspace_id);

CREATE INDEX ix_approvals_workspace_state ON approvals (workspace_id, state);

CREATE INDEX ix_ceo_evidence_cycle_id ON ceo_evidence (cycle_id);

CREATE INDEX ix_ceo_evidence_workspace_id ON ceo_evidence (workspace_id);

CREATE INDEX ix_ceo_options_cycle_id ON ceo_options (cycle_id);

CREATE INDEX ix_ceo_options_workspace_id ON ceo_options (workspace_id);

CREATE INDEX ix_ceo_reports_workspace_id ON ceo_reports (workspace_id);

CREATE INDEX ix_computer_sessions_project_id ON computer_sessions (project_id);

CREATE INDEX ix_computer_sessions_workspace_id ON computer_sessions (workspace_id);

CREATE INDEX ix_conversation_turns_session_id ON conversation_turns (session_id);

CREATE INDEX ix_environment_executions_workspace_id ON environment_executions (workspace_id);

CREATE INDEX ix_executive_cycles_workspace_id ON executive_cycles (workspace_id);

CREATE INDEX ix_financial_proposals_scenario_id ON financial_proposals (scenario_id);

CREATE INDEX ix_financial_proposals_workspace_id ON financial_proposals (workspace_id);

CREATE INDEX ix_graph_checkpoints_graph_id ON graph_checkpoints (graph_id);

CREATE INDEX ix_message_channels_session_id ON message_channels (session_id);

CREATE INDEX ix_model_route_receipts_workspace_id ON model_route_receipts (workspace_id);

CREATE INDEX ix_model_usage_company_created ON model_usage (workspace_id, created_at);

CREATE INDEX ix_model_usage_project_id ON model_usage (project_id);

CREATE INDEX ix_model_usage_provider_id ON model_usage (provider_id);

CREATE UNIQUE INDEX ix_model_usage_run_id ON model_usage (run_id);

CREATE INDEX ix_model_usage_workspace_id ON model_usage (workspace_id);

CREATE INDEX ix_objective_key_results_objective_id ON objective_key_results (objective_id);

CREATE INDEX ix_objective_key_results_workspace_id ON objective_key_results (workspace_id);

CREATE INDEX ix_objective_kr_company_objective ON objective_key_results (workspace_id, objective_id);

CREATE INDEX ix_objective_milestones_objective_id ON objective_milestones (objective_id);

CREATE INDEX ix_objective_milestones_workspace_id ON objective_milestones (workspace_id);

CREATE INDEX ix_operations_monitors_actor_id ON operations_monitors (actor_id);

CREATE INDEX ix_operations_monitors_expires_at ON operations_monitors (expires_at);

CREATE INDEX ix_operations_monitors_last_checked_at ON operations_monitors (last_checked_at);

CREATE INDEX ix_operations_monitors_next_observation_at ON operations_monitors (next_observation_at);

CREATE INDEX ix_operations_monitors_state ON operations_monitors (state);

CREATE INDEX ix_operations_monitors_workspace_id ON operations_monitors (workspace_id);

CREATE INDEX ix_portfolio_project_plans_workspace_id ON portfolio_project_plans (workspace_id);

CREATE INDEX ix_product_acceptances_initiative_id ON product_acceptances (initiative_id);

CREATE INDEX ix_product_acceptances_requirement_id ON product_acceptances (requirement_id);

CREATE INDEX ix_product_acceptances_workspace_id ON product_acceptances (workspace_id);

CREATE INDEX ix_research_requests_session_id ON research_requests (session_id);

CREATE INDEX ix_research_requests_workspace_id ON research_requests (workspace_id);

CREATE UNIQUE INDEX ix_reservations_run_id ON reservations (run_id);

CREATE INDEX ix_run_knowledge_selections_project_id ON run_knowledge_selections (project_id);

CREATE INDEX ix_run_knowledge_selections_workspace_id ON run_knowledge_selections (workspace_id);

CREATE INDEX ix_runtime_submissions_workspace_id ON runtime_submissions (workspace_id);

CREATE INDEX ix_sales_proposals_deal_id ON sales_proposals (deal_id);

CREATE INDEX ix_sales_proposals_workspace_id ON sales_proposals (workspace_id);

CREATE INDEX ix_schedule_events_schedule_id ON schedule_events (schedule_id);

CREATE INDEX ix_spend_allocations_run_id ON spend_allocations (run_id);

CREATE INDEX ix_stored_artifacts_project_id ON stored_artifacts (project_id);

CREATE INDEX ix_stored_artifacts_workspace_id ON stored_artifacts (workspace_id);

CREATE INDEX ix_studio_proposals_studio_workspace_id ON studio_proposals (studio_workspace_id);

CREATE INDEX ix_studio_proposals_workspace_id ON studio_proposals (workspace_id);

CREATE INDEX ix_tool_request_receipts_workspace_id ON tool_request_receipts (workspace_id);

CREATE INDEX ix_workflows_project_id ON workflows (project_id);

CREATE INDEX ix_workflows_workspace_id ON workflows (workspace_id);

CREATE INDEX ix_workforce_allocation_proposals_workspace_id ON workforce_allocation_proposals (workspace_id);

CREATE INDEX ix_workforce_skills_agent_id ON workforce_skills (agent_id);

CREATE INDEX ix_workforce_skills_workspace_id ON workforce_skills (workspace_id);

CREATE INDEX ix_workforce_worklogs_employee_id ON workforce_worklogs (employee_id);

CREATE INDEX ix_workforce_worklogs_workspace_id ON workforce_worklogs (workspace_id);

CREATE INDEX ix_action_ledger_project_id ON action_ledger (project_id);

CREATE INDEX ix_action_ledger_run_id ON action_ledger (run_id);

CREATE INDEX ix_action_ledger_workspace_id ON action_ledger (workspace_id);

CREATE INDEX ix_agent_execution_steps_execution_id ON agent_execution_steps (execution_id);

CREATE INDEX ix_agent_messages_project_id ON agent_messages (project_id);

CREATE INDEX ix_agent_messages_recipient_key ON agent_messages (recipient_key);

CREATE INDEX ix_agent_messages_thread_id ON agent_messages (thread_id);

CREATE INDEX ix_agent_messages_workspace_id ON agent_messages (workspace_id);

CREATE INDEX ix_ceo_kpis_cycle_id ON ceo_kpis (cycle_id);

CREATE INDEX ix_ceo_kpis_workspace_id ON ceo_kpis (workspace_id);

CREATE INDEX ix_ceo_work_items_cycle_id ON ceo_work_items (cycle_id);

CREATE INDEX ix_ceo_work_items_workspace_id ON ceo_work_items (workspace_id);

CREATE INDEX ix_channel_messages_channel_id ON channel_messages (channel_id);

CREATE INDEX ix_channel_notification_routes_channel_id ON channel_notification_routes (channel_id);

CREATE INDEX ix_channel_notification_routes_last_checked_at ON channel_notification_routes (last_checked_at);

CREATE INDEX ix_corporate_memory_project_id ON corporate_memory (project_id);

CREATE INDEX ix_corporate_memory_workspace_id ON corporate_memory (workspace_id);

CREATE INDEX ix_memory_scope ON corporate_memory (workspace_id, project_id, state, scope);

CREATE INDEX ix_diagnostic_rollbacks_workspace_id ON diagnostic_rollbacks (workspace_id);

CREATE INDEX ix_engineering_attempts_issue_id ON engineering_attempts (issue_id);

CREATE INDEX ix_engineering_attempts_workspace_id ON engineering_attempts (workspace_id);

CREATE INDEX ix_event_deliveries_actor_id ON event_deliveries (actor_id);

CREATE INDEX ix_event_deliveries_emit_pending ON event_deliveries (emit_pending);

CREATE INDEX ix_event_deliveries_event_id ON event_deliveries (event_id);

CREATE INDEX ix_event_deliveries_expires_at ON event_deliveries (expires_at);

CREATE INDEX ix_event_deliveries_last_checked_at ON event_deliveries (last_checked_at);

CREATE INDEX ix_event_deliveries_lease_until ON event_deliveries (lease_until);

CREATE INDEX ix_event_deliveries_next_attempt_at ON event_deliveries (next_attempt_at);

CREATE INDEX ix_event_deliveries_rule_id ON event_deliveries (rule_id);

CREATE INDEX ix_event_deliveries_state ON event_deliveries (state);

CREATE INDEX ix_event_deliveries_workspace_id ON event_deliveries (workspace_id);

CREATE INDEX ix_executive_delegations_cycle_id ON executive_delegations (cycle_id);

CREATE INDEX ix_executive_delegations_workspace_id ON executive_delegations (workspace_id);

CREATE INDEX ix_finance_entries_workspace_id ON finance_entries (workspace_id);

CREATE INDEX ix_finance_import_batches_workspace_id ON finance_import_batches (workspace_id);

CREATE INDEX ix_graph_agent_links_graph_id ON graph_agent_links (graph_id);

CREATE INDEX ix_market_observations_monitor_id ON market_observations (monitor_id);

CREATE INDEX ix_market_observations_workspace_id ON market_observations (workspace_id);

CREATE INDEX ix_objective_evidence_company_result ON objective_evidence (workspace_id, key_result_id);

CREATE INDEX ix_objective_evidence_key_result_id ON objective_evidence (key_result_id);

CREATE INDEX ix_objective_evidence_workspace_id ON objective_evidence (workspace_id);

CREATE INDEX ix_objective_snapshot_company_result ON objective_snapshots (workspace_id, key_result_id);

CREATE INDEX ix_objective_snapshots_key_result_id ON objective_snapshots (key_result_id);

CREATE INDEX ix_objective_snapshots_workspace_id ON objective_snapshots (workspace_id);

CREATE INDEX ix_operations_observations_actor_id ON operations_observations (actor_id);

CREATE INDEX ix_operations_observations_monitor_id ON operations_observations (monitor_id);

CREATE INDEX ix_operations_observations_observed_at ON operations_observations (observed_at);

CREATE INDEX ix_operations_observations_valid_until ON operations_observations (valid_until);

CREATE INDEX ix_operations_observations_workspace_id ON operations_observations (workspace_id);

CREATE INDEX ix_outbox_company_state_created ON outbox_messages (workspace_id, state, created_at);

CREATE INDEX ix_outbox_messages_run_id ON outbox_messages (run_id);

CREATE INDEX ix_outbox_messages_state ON outbox_messages (state);

CREATE INDEX ix_outbox_messages_workflow_id ON outbox_messages (workflow_id);

CREATE INDEX ix_outbox_messages_workspace_id ON outbox_messages (workspace_id);

CREATE INDEX ix_sales_outreach_contact_id ON sales_outreach (contact_id);

CREATE INDEX ix_sales_outreach_workspace_id ON sales_outreach (workspace_id);

CREATE INDEX ix_schedule_occurrences_due_at ON schedule_occurrences (due_at);

CREATE INDEX ix_schedule_occurrences_last_checked_at ON schedule_occurrences (last_checked_at);

CREATE INDEX ix_schedule_occurrences_schedule_id ON schedule_occurrences (schedule_id);

CREATE INDEX ix_schedule_occurrences_state ON schedule_occurrences (state);

CREATE INDEX ix_schedule_occurrences_workspace_id ON schedule_occurrences (workspace_id);

CREATE INDEX ix_skill_evaluations_version_id ON skill_evaluations (version_id);

CREATE INDEX ix_team_assignments_team_id ON team_assignments (team_id);

CREATE INDEX ix_voice_receipts_session_id ON voice_receipts (session_id);

CREATE INDEX ix_workflow_checkpoints_workflow_id ON workflow_checkpoints (workflow_id);

CREATE INDEX ix_event_receipts_rule_id ON event_receipts (rule_id);

CREATE INDEX ix_market_selections_monitor_id ON market_selections (monitor_id);

CREATE INDEX ix_market_selections_workspace_id ON market_selections (workspace_id);

CREATE INDEX ix_operations_incidents_actor_id ON operations_incidents (actor_id);

CREATE INDEX ix_operations_incidents_monitor_id ON operations_incidents (monitor_id);

CREATE INDEX ix_operations_incidents_next_escalation_at ON operations_incidents (next_escalation_at);

CREATE INDEX ix_operations_incidents_state ON operations_incidents (state);

CREATE INDEX ix_operations_incidents_workspace_id ON operations_incidents (workspace_id);

CREATE INDEX ix_operations_responses_actor_id ON operations_responses (actor_id);

CREATE INDEX ix_operations_responses_expires_at ON operations_responses (expires_at);

CREATE INDEX ix_operations_responses_incident_id ON operations_responses (incident_id);

CREATE INDEX ix_operations_responses_last_checked_at ON operations_responses (last_checked_at);

CREATE INDEX ix_operations_responses_monitor_id ON operations_responses (monitor_id);

CREATE INDEX ix_operations_responses_state ON operations_responses (state);

CREATE INDEX ix_operations_responses_workspace_id ON operations_responses (workspace_id);

CREATE INDEX ix_operations_receipts_incident_id ON operations_receipts (incident_id);

CREATE INDEX ix_operations_receipts_monitor_id ON operations_receipts (monitor_id);
