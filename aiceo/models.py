"""AI-CEO SQLAlchemy domain schema for a new, greenfield application."""
from datetime import datetime, timezone
from uuid import uuid4
from sqlalchemy import (
    String, Text, Integer, BigInteger, DateTime, ForeignKey, Boolean, JSON,
    UniqueConstraint, Index, CheckConstraint
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def now():
    return datetime.now(timezone.utc)


def uid():
    return str(uuid4())


def company_config_defaults():
    return {'description': '', 'locale': 'en', 'timezone': 'UTC', 'model_privacy': 'ANY',
            'max_projects': 1000, 'max_agents': 1000, 'max_providers': 200,
            'max_queued_runs': 1000, 'max_running_runs': 64}


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Workspace(Base):
    __tablename__ = "workspaces"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    name: Mapped[str] = mapped_column(String(120))
    state: Mapped[str] = mapped_column(String(16), default='active', index=True)
    revision: Mapped[int] = mapped_column(Integer, default=0)
    configuration: Mapped[dict] = mapped_column(JSON, default=company_config_defaults)
    authority_cutoff: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_dispatch_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    created_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    request_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    request_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    receipt_sequence: Mapped[int] = mapped_column(Integer, default=0)
    receipt_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    org_revision: Mapped[int] = mapped_column(Integer, default=0)
    org_receipt_sequence: Mapped[int] = mapped_column(Integer, default=0)
    org_receipt_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    human_revision: Mapped[int] = mapped_column(Integer, default=0)
    human_number_counter: Mapped[int] = mapped_column(Integer, default=0)
    objective_revision: Mapped[int] = mapped_column(Integer, default=0)
    objective_receipt_sequence: Mapped[int] = mapped_column(Integer, default=0)
    objective_receipt_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    portfolio_revision: Mapped[int] = mapped_column(Integer, default=0)
    portfolio_receipt_sequence: Mapped[int] = mapped_column(Integer, default=0)
    portfolio_receipt_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    workforce_intelligence_revision: Mapped[int] = mapped_column(Integer, default=0)
    workforce_intelligence_sequence: Mapped[int] = mapped_column(Integer, default=0)
    workforce_intelligence_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    finance_revision: Mapped[int] = mapped_column(Integer, default=0)
    finance_receipt_sequence: Mapped[int] = mapped_column(Integer, default=0)
    finance_receipt_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    executive_revision: Mapped[int] = mapped_column(Integer, default=0)
    executive_receipt_sequence: Mapped[int] = mapped_column(Integer, default=0)
    executive_receipt_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    strategy_revision: Mapped[int] = mapped_column(Integer, default=0)
    strategy_receipt_sequence: Mapped[int] = mapped_column(Integer, default=0)
    strategy_receipt_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    opportunity_revision: Mapped[int] = mapped_column(Integer, default=0)
    opportunity_receipt_sequence: Mapped[int] = mapped_column(Integer, default=0)
    opportunity_receipt_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    market_revision: Mapped[int] = mapped_column(Integer, default=0)
    market_receipt_sequence: Mapped[int] = mapped_column(Integer, default=0)
    market_receipt_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    financial_intelligence_revision: Mapped[int] = mapped_column(Integer, default=0)
    financial_intelligence_sequence: Mapped[int] = mapped_column(Integer, default=0)
    financial_intelligence_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    business_intelligence_revision: Mapped[int] = mapped_column(Integer, default=0)
    business_intelligence_sequence: Mapped[int] = mapped_column(Integer, default=0)
    business_intelligence_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    risk_intelligence_revision: Mapped[int] = mapped_column(Integer, default=0)
    risk_intelligence_sequence: Mapped[int] = mapped_column(Integer, default=0)
    risk_intelligence_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    product_innovation_revision: Mapped[int] = mapped_column(Integer, default=0)
    product_innovation_sequence: Mapped[int] = mapped_column(Integer, default=0)
    product_innovation_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    sales_revision: Mapped[int] = mapped_column(Integer, default=0)
    sales_receipt_sequence: Mapped[int] = mapped_column(Integer, default=0)
    sales_receipt_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    executive_reporting_revision: Mapped[int] = mapped_column(Integer, default=0)
    executive_reporting_sequence: Mapped[int] = mapped_column(Integer, default=0)
    executive_reporting_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    optimization_revision: Mapped[int] = mapped_column(Integer, default=0)
    optimization_sequence: Mapped[int] = mapped_column(Integer, default=0)
    optimization_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    governance_revision: Mapped[int] = mapped_column(Integer, default=0)
    governance_sequence: Mapped[int] = mapped_column(Integer, default=0)
    governance_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    verification_revision: Mapped[int] = mapped_column(Integer, default=0)
    verification_sequence: Mapped[int] = mapped_column(Integer, default=0)
    verification_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('created_by', 'request_key', name='uq_company_create_request'),)


class Membership(Base):
    __tablename__ = "memberships"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), index=True)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id"), index=True)
    role: Mapped[str] = mapped_column(String(20), default="owner")
    revision: Mapped[int] = mapped_column(Integer, default=0)
    authority_cutoff: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (UniqueConstraint("user_id", "workspace_id"),)


class LoginSession(Base):
    __tablename__ = "login_sessions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    csrf_hash: Mapped[str] = mapped_column(String(64))
    selected_workspace_id: Mapped[str | None] = mapped_column(ForeignKey('workspaces.id'), nullable=True)
    scope_revision: Mapped[int] = mapped_column(Integer, default=0)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Project(Base):
    __tablename__ = "projects"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, default="")
    kind: Mapped[str] = mapped_column(String(20), default="research")
    budget_micro_usd: Mapped[int] = mapped_column(BigInteger, default=10_000_000)
    held_micro_usd: Mapped[int] = mapped_column(BigInteger, default=0)
    spent_micro_usd: Mapped[int] = mapped_column(BigInteger, default=0)
    published_artifact: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        CheckConstraint("budget_micro_usd >= 0 AND held_micro_usd >= 0 AND spent_micro_usd >= 0"),
    )


class Agent(Base):
    __tablename__ = "agents"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    instruction: Mapped[str] = mapped_column(Text)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    # The canonical Agent ID remains the immutable AI employee identity.
    # Existing bootstrap agents remain active; newly enrolled workforce agents
    # are explicit drafts with managed=True and no authority until reviewed.
    workforce_managed: Mapped[bool] = mapped_column(Boolean, default=False)
    lifecycle_state: Mapped[str] = mapped_column(String(20), default='active')
    lifecycle_revision: Mapped[int] = mapped_column(Integer, default=0)
    availability: Mapped[str] = mapped_column(String(20), default='available')
    max_parallel_runs: Mapped[int] = mapped_column(Integer, default=16)
    preferred_provider_id: Mapped[str | None] = mapped_column(ForeignKey('providers.id'), nullable=True)
    authority_cutoff: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lifecycle_seq: Mapped[int] = mapped_column(Integer, default=0)
    lifecycle_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Provider(Base):
    __tablename__ = "providers"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    category: Mapped[str] = mapped_column(String(30))
    base_url: Mapped[str] = mapped_column(Text)
    model: Mapped[str] = mapped_column(String(200))
    api_key_env: Mapped[str | None] = mapped_column(String(100), nullable=True)
    input_micro_per_million: Mapped[int] = mapped_column(BigInteger, default=0)
    output_micro_per_million: Mapped[int] = mapped_column(BigInteger, default=0)
    pricing_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Run(Base):
    __tablename__ = "runs"
    actor_id: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True, index=True)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id"), index=True)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id"), index=True)
    agent_id: Mapped[str] = mapped_column(String(36), ForeignKey("agents.id"))
    provider_id: Mapped[str] = mapped_column(String(36), ForeignKey("providers.id"))
    kind: Mapped[str] = mapped_column(String(20))
    objective: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(30), default="queued", index=True)
    output: Mapped[str | None] = mapped_column(Text, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    max_output_tokens: Mapped[int] = mapped_column(Integer, default=768)
    lease_token: Mapped[str | None] = mapped_column(String(36), nullable=True)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (Index("ix_runs_project_status", "project_id", "status"),
                      Index("ix_runs_company_status_created", "workspace_id", "status", "created_at"),
                      Index("ix_runs_company_status_finished", "workspace_id", "status", "finished_at"),)


class Reservation(Base):
    __tablename__ = "reservations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    run_id: Mapped[str] = mapped_column(String(36), ForeignKey("runs.id"), unique=True, index=True)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id"))
    maximum_micro_usd: Mapped[int] = mapped_column(BigInteger)
    actual_micro_usd: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    input_bound_tokens: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="held")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Approval(Base):
    __tablename__ = "approvals"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id"), index=True)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id"), index=True)
    run_id: Mapped[str] = mapped_column(String(36), ForeignKey("runs.id"), index=True)
    operation: Mapped[str] = mapped_column(String(60), default="project.publish_artifact")
    payload: Mapped[dict] = mapped_column(JSON)
    payload_hash: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(24), default="pending")
    actor_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (Index("ix_approvals_workspace_state", "workspace_id", "state"),)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id"), index=True)
    actor_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    run_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    event_type: Mapped[str] = mapped_column(String(80))
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

# Milestone 2: model capability, quota and usage tables.
class ModelCard(Base):
    __tablename__ = 'model_cards'
    provider_id: Mapped[str] = mapped_column(String(36), ForeignKey('providers.id'), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey('workspaces.id'), index=True)
    revision: Mapped[str] = mapped_column(String(160), default='unverified')
    region: Mapped[str] = mapped_column(String(100), default='unverified')
    context_window: Mapped[int] = mapped_column(Integer, default=8192)
    max_output_tokens: Mapped[int] = mapped_column(Integer, default=4096)
    capabilities: Mapped[dict] = mapped_column(JSON, default=lambda: {'chat': True})
    privacy_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    data_policy_note: Mapped[str] = mapped_column(String(600), default='Provider terms not reviewed')
    terms_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    free_offer: Mapped[bool] = mapped_column(Boolean, default=False)
    free_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    quota_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    requests_per_minute: Mapped[int] = mapped_column(Integer, default=2)
    requests_per_day: Mapped[int] = mapped_column(Integer, default=20)
    tokens_per_minute: Mapped[int] = mapped_column(Integer, default=12000)
    tokens_per_day: Mapped[int] = mapped_column(Integer, default=100000)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (CheckConstraint('context_window > 0 AND max_output_tokens > 0'),)


class ModelQuotaBucket(Base):
    __tablename__ = 'model_quota_buckets'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    provider_id: Mapped[str] = mapped_column(String(36), ForeignKey('providers.id'), index=True)
    period: Mapped[str] = mapped_column(String(10))
    window_key: Mapped[str] = mapped_column(String(30))
    requests: Mapped[int] = mapped_column(Integer, default=0)
    held_tokens: Mapped[int] = mapped_column(BigInteger, default=0)
    used_tokens: Mapped[int] = mapped_column(BigInteger, default=0)
    __table_args__ = (UniqueConstraint('provider_id','period','window_key'),
                      CheckConstraint('requests >= 0 AND held_tokens >= 0 AND used_tokens >= 0'))


class ModelQuotaReservation(Base):
    __tablename__ = 'model_quota_reservations'
    run_id: Mapped[str] = mapped_column(String(36), ForeignKey('runs.id'), primary_key=True)
    provider_id: Mapped[str] = mapped_column(String(36), ForeignKey('providers.id'))
    minute_key: Mapped[str] = mapped_column(String(30))
    day_key: Mapped[str] = mapped_column(String(30))
    held_tokens: Mapped[int] = mapped_column(BigInteger)
    actual_tokens: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default='held')


class SpendPolicy(Base):
    __tablename__ = 'spend_policies'
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey('workspaces.id'), primary_key=True)
    workspace_daily_micro: Mapped[int] = mapped_column(BigInteger, default=50_000_000)
    workspace_monthly_micro: Mapped[int] = mapped_column(BigInteger, default=200_000_000)
    agent_daily_micro: Mapped[int] = mapped_column(BigInteger, default=25_000_000)
    agent_monthly_micro: Mapped[int] = mapped_column(BigInteger, default=100_000_000)
    __table_args__ = (CheckConstraint('workspace_daily_micro >= 0 AND workspace_monthly_micro >= 0 AND agent_daily_micro >= 0 AND agent_monthly_micro >= 0'),)


class SpendBucket(Base):
    __tablename__ = 'spend_buckets'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    scope: Mapped[str] = mapped_column(String(12))
    scope_id: Mapped[str] = mapped_column(String(36))
    period: Mapped[str] = mapped_column(String(10))
    window_key: Mapped[str] = mapped_column(String(30))
    held_micro: Mapped[int] = mapped_column(BigInteger, default=0)
    spent_micro: Mapped[int] = mapped_column(BigInteger, default=0)
    __table_args__ = (UniqueConstraint('scope','scope_id','period','window_key'),
                      CheckConstraint('held_micro >= 0 AND spent_micro >= 0'))


class SpendAllocation(Base):
    __tablename__ = 'spend_allocations'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    run_id: Mapped[str] = mapped_column(String(36), ForeignKey('runs.id'), index=True)
    bucket_id: Mapped[str] = mapped_column(String(36), ForeignKey('spend_buckets.id'))
    maximum_micro: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(20), default='held')
    __table_args__ = (UniqueConstraint('run_id','bucket_id'),)


class RunModelPolicy(Base):
    __tablename__ = 'run_model_policies'
    run_id: Mapped[str] = mapped_column(String(36), ForeignKey('runs.id'), primary_key=True)
    privacy_class: Mapped[str] = mapped_column(String(20), default='PUBLIC')
    required_capabilities: Mapped[list] = mapped_column(JSON, default=list)
    input_price_micro: Mapped[int] = mapped_column(BigInteger)
    output_price_micro: Mapped[int] = mapped_column(BigInteger)
    model_revision: Mapped[str] = mapped_column(String(160))
    route_reason: Mapped[str] = mapped_column(String(100))


class ModelUsage(Base):
    __tablename__ = 'model_usage'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    run_id: Mapped[str] = mapped_column(String(36), ForeignKey('runs.id'), unique=True, index=True)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey('workspaces.id'), index=True)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey('projects.id'), index=True)
    provider_id: Mapped[str] = mapped_column(String(36), ForeignKey('providers.id'), index=True)
    status: Mapped[str] = mapped_column(String(24))
    privacy_class: Mapped[str] = mapped_column(String(20))
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reserved_micro: Mapped[int] = mapped_column(BigInteger)
    settled_micro: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    price_source: Mapped[str] = mapped_column(String(30), default='none')
    latency_ms: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (Index('ix_model_usage_company_created', 'workspace_id', 'created_at'),)

# Milestone 1 — immutable, workspace-scoped artifact metadata.
class StoredArtifact(Base):
    __tablename__ = 'stored_artifacts'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey('workspaces.id'), index=True)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey('projects.id'), index=True)
    run_id: Mapped[str | None] = mapped_column(String(36), ForeignKey('runs.id'), nullable=True)
    sha256: Mapped[str] = mapped_column(String(64))
    byte_size: Mapped[int] = mapped_column(BigInteger)
    filename: Mapped[str] = mapped_column(String(180))
    content_type: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (CheckConstraint('byte_size >= 0'),)


# Milestone 3 — one durable execution identity for every model task, independent of workers.
class Workflow(Base):
    __tablename__ = 'workflows'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey('workspaces.id'), index=True)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey('projects.id'), index=True)
    run_id: Mapped[str] = mapped_column(String(36), ForeignKey('runs.id'), unique=True)
    state: Mapped[str] = mapped_column(String(32), default='queued')
    step: Mapped[str] = mapped_column(String(80), default='model_request')
    sequence: Mapped[int] = mapped_column(Integer, default=0)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class WorkflowCheckpoint(Base):
    __tablename__ = 'workflow_checkpoints'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workflow_id: Mapped[str] = mapped_column(String(36), ForeignKey('workflows.id'), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    state: Mapped[str] = mapped_column(String(32))
    step: Mapped[str] = mapped_column(String(80))
    summary: Mapped[dict] = mapped_column(JSON, default=dict)
    summary_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workflow_id','seq'),)


class OutboxMessage(Base):
    __tablename__ = 'outbox_messages'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey('workspaces.id'), index=True)
    workflow_id: Mapped[str] = mapped_column(String(36), ForeignKey('workflows.id'), index=True)
    run_id: Mapped[str] = mapped_column(String(36), ForeignKey('runs.id'), index=True)
    event_type: Mapped[str] = mapped_column(String(50), default='model.dispatch')
    state: Mapped[str] = mapped_column(String(20), default='pending', index=True)
    attempt: Mapped[int] = mapped_column(Integer, default=0)
    lease_token: Mapped[str | None] = mapped_column(String(36), nullable=True)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('run_id','event_type'),
                      Index('ix_outbox_company_state_created', 'workspace_id', 'state', 'created_at'),)


# Side-effect ledger: today only internal DB publication is enabled.
# Adapter contracts for future external effects fail closed until separately integrated.
class ActionLedger(Base):
    __tablename__ = 'action_ledger'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey('workspaces.id'), index=True)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey('projects.id'), index=True)
    run_id: Mapped[str] = mapped_column(String(36), ForeignKey('runs.id'), index=True)
    approval_id: Mapped[str] = mapped_column(String(36), ForeignKey('approvals.id'), unique=True)
    operation: Mapped[str] = mapped_column(String(80))
    idempotency_key: Mapped[str] = mapped_column(String(64), unique=True)
    payload_hash: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(30), default='PROPOSED')
    receipt: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

# Milestone 4: bounded, owner-supervised CEO goal-to-outcome workflow.
class CEOGoal(Base):
    __tablename__ = 'ceo_goals'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey('workspaces.id'), index=True)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey('projects.id'), index=True)
    owner_id: Mapped[str] = mapped_column(String(36), ForeignKey('users.id'))
    objective: Mapped[str] = mapped_column(Text)
    success_measure: Mapped[str] = mapped_column(String(400))
    horizon: Mapped[str] = mapped_column(String(160))
    restrictions: Mapped[str] = mapped_column(Text)
    data_scope: Mapped[str] = mapped_column(Text)
    capital_limit_cents: Mapped[int] = mapped_column(BigInteger)
    rubric: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(24), default='active')
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (CheckConstraint('capital_limit_cents >= 0'),)


class CEOCycle(Base):
    __tablename__ = 'ceo_cycles'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey('workspaces.id'), index=True)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey('projects.id'), index=True)
    goal_id: Mapped[str] = mapped_column(String(36), ForeignKey('ceo_goals.id'), index=True)
    stage: Mapped[str] = mapped_column(String(32), default='scope_review')
    version: Mapped[int] = mapped_column(Integer, default=1)
    approved_scope_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    issues: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (Index('ix_ceo_cycles_goal_stage','goal_id','stage'),)


class CEOEvidence(Base):
    __tablename__ = 'ceo_evidence'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey('workspaces.id'), index=True)
    cycle_id: Mapped[str] = mapped_column(String(36), ForeignKey('ceo_cycles.id'), index=True)
    title: Mapped[str] = mapped_column(String(200))
    source_type: Mapped[str] = mapped_column(String(30))
    source_ref: Mapped[str] = mapped_column(String(600))
    source_date: Mapped[str | None] = mapped_column(String(30), nullable=True)
    excerpt: Mapped[str] = mapped_column(Text)
    content_sha256: Mapped[str] = mapped_column(String(64))
    reliability: Mapped[str] = mapped_column(String(25), default='unverified')
    contradiction_of: Mapped[str | None] = mapped_column(String(36), nullable=True)
    quarantined: Mapped[bool] = mapped_column(Boolean, default=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class CEOOption(Base):
    __tablename__ = 'ceo_options'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey('workspaces.id'), index=True)
    cycle_id: Mapped[str] = mapped_column(String(36), ForeignKey('ceo_cycles.id'), index=True)
    name: Mapped[str] = mapped_column(String(160))
    summary: Mapped[str] = mapped_column(Text)
    capital_cents: Mapped[int] = mapped_column(BigInteger)
    impact: Mapped[int] = mapped_column(Integer)
    feasibility: Mapped[int] = mapped_column(Integer)
    evidence_ids: Mapped[list] = mapped_column(JSON)
    assumptions: Mapped[str] = mapped_column(Text)
    downside_risk: Mapped[str] = mapped_column(Text)
    stop_plan: Mapped[str] = mapped_column(Text)
    dissent: Mapped[str] = mapped_column(Text, default='')
    score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(30), default='unscored')
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (CheckConstraint('capital_cents >= 0 AND impact BETWEEN 0 AND 5 AND feasibility BETWEEN 0 AND 5'),)


class CEOWorkItem(Base):
    __tablename__ = 'ceo_work_items'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey('workspaces.id'), index=True)
    cycle_id: Mapped[str] = mapped_column(String(36), ForeignKey('ceo_cycles.id'), index=True)
    option_id: Mapped[str] = mapped_column(String(36), ForeignKey('ceo_options.id'))
    title: Mapped[str] = mapped_column(String(200))
    acceptance: Mapped[str] = mapped_column(String(1000))
    estimated_cost_cents: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(30), default='planned')
    run_id: Mapped[str | None] = mapped_column(String(36), ForeignKey('runs.id'), nullable=True)
    verification_evidence_ids: Mapped[list] = mapped_column(JSON, default=list)
    reviewer_note: Mapped[str] = mapped_column(Text, default='')
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (CheckConstraint('estimated_cost_cents >= 0'),)


class CEOKPI(Base):
    __tablename__ = 'ceo_kpis'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey('workspaces.id'), index=True)
    cycle_id: Mapped[str] = mapped_column(String(36), ForeignKey('ceo_cycles.id'), index=True)
    name: Mapped[str] = mapped_column(String(120))
    unit: Mapped[str] = mapped_column(String(40))
    baseline: Mapped[str] = mapped_column(String(100))
    target: Mapped[str] = mapped_column(String(100))
    observed: Mapped[str | None] = mapped_column(String(100), nullable=True)
    source_evidence_id: Mapped[str | None] = mapped_column(String(36), ForeignKey('ceo_evidence.id'), nullable=True)
    collection_method: Mapped[str] = mapped_column(String(400))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class CEOReport(Base):
    __tablename__ = 'ceo_reports'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey('workspaces.id'), index=True)
    cycle_id: Mapped[str] = mapped_column(String(36), ForeignKey('ceo_cycles.id'), unique=True)
    status: Mapped[str] = mapped_column(String(30), default='draft')
    content: Mapped[dict] = mapped_column(JSON)
    content_hash: Mapped[str] = mapped_column(String(64))
    approved_by: Mapped[str | None] = mapped_column(String(36), ForeignKey('users.id'), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

# Milestone 5: project-owned source memory, agent grants, external MCP connections and tool receipts.
class KnowledgeDocument(Base):
    __tablename__ = 'knowledge_documents'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey('workspaces.id'), index=True)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey('projects.id'), index=True)
    title: Mapped[str] = mapped_column(String(180))
    source_type: Mapped[str] = mapped_column(String(32))
    source_ref: Mapped[str] = mapped_column(String(600))
    source_sha256: Mapped[str] = mapped_column(String(64))
    body: Mapped[str] = mapped_column(Text)
    classification: Mapped[str] = mapped_column(String(24), default='CONFIDENTIAL')
    trust_state: Mapped[str] = mapped_column(String(24), default='untrusted')
    injection_flag: Mapped[bool] = mapped_column(Boolean, default=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (Index('ix_knowledge_project_trust','project_id','trust_state'),)

class KnowledgeChunk(Base):
    __tablename__ = 'knowledge_chunks'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    document_id: Mapped[str] = mapped_column(String(36), ForeignKey('knowledge_documents.id', ondelete='CASCADE'), index=True)
    ordinal: Mapped[int] = mapped_column(Integer)
    excerpt: Mapped[str] = mapped_column(Text)
    sha256: Mapped[str] = mapped_column(String(64))
    __table_args__ = (UniqueConstraint('document_id','ordinal'),)

class ToolGrant(Base):
    __tablename__ = 'tool_grants'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey('workspaces.id'), index=True)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey('projects.id'), index=True)
    agent_id: Mapped[str] = mapped_column(String(36), ForeignKey('agents.id'), index=True)
    tool_id: Mapped[str] = mapped_column(String(240))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('project_id','agent_id','tool_id'),)

class MCPConnection(Base):
    __tablename__ = 'mcp_connections'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey('workspaces.id'), index=True)
    name: Mapped[str] = mapped_column(String(100))
    endpoint: Mapped[str] = mapped_column(String(600))
    token_env: Mapped[str | None] = mapped_column(String(120), nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    discovered_tools: Mapped[list] = mapped_column(JSON, default=list)
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

class ToolInvocation(Base):
    __tablename__ = 'tool_invocations'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey('workspaces.id'), index=True)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey('projects.id'), index=True)
    agent_id: Mapped[str] = mapped_column(String(36), ForeignKey('agents.id'), index=True)
    tool_id: Mapped[str] = mapped_column(String(240))
    args_hash: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(24), default='started')
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (Index('ix_tool_invocations_project_created','project_id','created_at'),)

class RunKnowledgeSelection(Base):
    __tablename__ = 'run_knowledge_selections'
    run_id: Mapped[str] = mapped_column(String(36), ForeignKey('runs.id'), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey('workspaces.id'), index=True)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey('projects.id'), index=True)
    entries: Mapped[list] = mapped_column(JSON, default=list)
    selection_sha256: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

# Milestone 6: Studio source workspace + reviewed change sets + verification evidence.
# All resources are bound to an existing project and owner workspace.
class StudioWorkspace(Base):
    __tablename__='studio_workspaces'
    id: Mapped[str] = mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str] = mapped_column(String(36),ForeignKey('workspaces.id'),index=True)
    project_id: Mapped[str] = mapped_column(String(36),ForeignKey('projects.id'),unique=True,index=True)
    name: Mapped[str] = mapped_column(String(120))
    source_kind: Mapped[str] = mapped_column(String(24))  # trusted_recipe | owner_zip
    recipe: Mapped[str] = mapped_column(String(40))
    base_commit: Mapped[str] = mapped_column(String(40))
    branch: Mapped[str] = mapped_column(String(60))
    status: Mapped[str] = mapped_column(String(24),default='ready')
    revision_sha256: Mapped[str] = mapped_column(String(64))
    brief: Mapped[str] = mapped_column(Text,default='')
    acceptance: Mapped[list] = mapped_column(JSON,default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),default=now)

class StudioProposal(Base):
    __tablename__='studio_proposals'
    id: Mapped[str] = mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str] = mapped_column(String(36),ForeignKey('workspaces.id'),index=True)
    studio_workspace_id: Mapped[str] = mapped_column(String(36),ForeignKey('studio_workspaces.id'),index=True)
    source_run_id: Mapped[str | None] = mapped_column(String(36),ForeignKey('runs.id'),nullable=True,unique=True)
    title: Mapped[str] = mapped_column(String(140))
    base_tree_sha256: Mapped[str] = mapped_column(String(64))
    changes: Mapped[list] = mapped_column(JSON)
    payload_hash: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(24),default='pending')
    applied_tree_sha256: Mapped[str | None] = mapped_column(String(64),nullable=True)
    decided_by: Mapped[str | None] = mapped_column(String(36),ForeignKey('users.id'),nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True),nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),default=now)

class StudioCheck(Base):
    __tablename__='studio_checks'
    id: Mapped[str] = mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str] = mapped_column(String(36),ForeignKey('workspaces.id'),index=True)
    studio_workspace_id: Mapped[str] = mapped_column(String(36),ForeignKey('studio_workspaces.id'),index=True)
    tree_sha256: Mapped[str] = mapped_column(String(64))
    check_name: Mapped[str] = mapped_column(String(60))
    status: Mapped[str] = mapped_column(String(16),default='NOT_RUN')
    exit_code: Mapped[int | None] = mapped_column(Integer,nullable=True)
    stdout: Mapped[str] = mapped_column(Text,default='')
    stderr: Mapped[str] = mapped_column(Text,default='')
    runtime: Mapped[str] = mapped_column(String(80),default='unavailable')
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),default=now)

class StudioExportApproval(Base):
    __tablename__='studio_export_approvals'
    id: Mapped[str] = mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str] = mapped_column(String(36),ForeignKey('workspaces.id'),index=True)
    studio_workspace_id: Mapped[str] = mapped_column(String(36),ForeignKey('studio_workspaces.id'),index=True)
    tree_sha256: Mapped[str] = mapped_column(String(64))
    files_sha256: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16),default='pending')
    approver_id: Mapped[str | None] = mapped_column(String(36),ForeignKey('users.id'),nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),default=now)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True),nullable=True)


class RuntimeSubmission(Base):
    """Immutable receipt tying a versioned runtime request to the canonical run."""
    __tablename__ = 'runtime_submissions'
    run_id: Mapped[str] = mapped_column(String(36), ForeignKey('runs.id'), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey('workspaces.id'), index=True)
    actor_id: Mapped[str] = mapped_column(String(36), ForeignKey('users.id'))
    runtime_id: Mapped[str] = mapped_column(String(60))
    contract_version: Mapped[str] = mapped_column(String(16))
    idempotency_key: Mapped[str] = mapped_column(String(128))
    request_sha256: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id', 'idempotency_key', name='uq_runtime_workspace_key'),)


class AgentExecution(Base):
    """One autonomous objective, composed of canonical, independently billed runs."""
    __tablename__ = 'agent_executions'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey('workspaces.id'), index=True)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey('projects.id'))
    agent_id: Mapped[str] = mapped_column(String(36), ForeignKey('agents.id'))
    actor_id: Mapped[str] = mapped_column(String(36), ForeignKey('users.id'))
    provider_id: Mapped[str] = mapped_column(String(36), ForeignKey('providers.id'))
    request_key: Mapped[str] = mapped_column(String(128))
    request_hash: Mapped[str] = mapped_column(String(64))
    objective: Mapped[str] = mapped_column(Text)
    config: Mapped[dict] = mapped_column(JSON)
    state: Mapped[str] = mapped_column(String(24), default='active')
    revision: Mapped[int] = mapped_column(Integer, default=0)
    active_run_id: Mapped[str | None] = mapped_column(String(36), ForeignKey('runs.id'), nullable=True, unique=True)
    spent_micro: Mapped[int] = mapped_column(BigInteger, default=0)
    used_tokens: Mapped[int] = mapped_column(BigInteger, default=0)
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    deadline: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (UniqueConstraint('workspace_id','request_key',name='uq_agent_execution_request'),)


class AgentExecutionStep(Base):
    __tablename__ = 'agent_execution_steps'
    run_id: Mapped[str] = mapped_column(String(36), ForeignKey('runs.id'), primary_key=True)
    execution_id: Mapped[str] = mapped_column(String(36), ForeignKey('agent_executions.id'), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    messages: Mapped[list] = mapped_column(JSON)
    messages_hash: Mapped[str] = mapped_column(String(64))
    decision: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    observation: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    invocation_id: Mapped[str | None] = mapped_column(String(36), ForeignKey('tool_invocations.id'), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('execution_id','seq',name='uq_agent_execution_step'),)


class GraphDefinition(Base):
    """Immutable, workspace-scoped workflow version."""
    __tablename__ = 'graph_definitions'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey('workspaces.id'), index=True)
    name: Mapped[str] = mapped_column(String(100))
    version: Mapped[int] = mapped_column(Integer)
    definition: Mapped[dict] = mapped_column(JSON)
    digest: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id','name','version',name='uq_graph_version'),)


class GraphExecution(Base):
    __tablename__ = 'graph_executions'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey('workspaces.id'), index=True)
    definition_id: Mapped[str] = mapped_column(String(36), ForeignKey('graph_definitions.id'))
    actor_id: Mapped[str] = mapped_column(String(36), ForeignKey('users.id'))
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey('projects.id'))
    agent_id: Mapped[str] = mapped_column(String(36), ForeignKey('agents.id'))
    provider_id: Mapped[str] = mapped_column(String(36), ForeignKey('providers.id'))
    request_key: Mapped[str] = mapped_column(String(128))
    request_hash: Mapped[str] = mapped_column(String(64))
    config: Mapped[dict] = mapped_column(JSON)
    plan: Mapped[dict] = mapped_column(JSON)
    plan_hash: Mapped[str] = mapped_column(String(64))
    nodes: Mapped[dict] = mapped_column(JSON)
    events: Mapped[list] = mapped_column(JSON, default=list)
    revision: Mapped[int] = mapped_column(Integer, default=0)
    state: Mapped[str] = mapped_column(String(24), default='active')
    stop_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    deadline: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (UniqueConstraint('workspace_id','request_key',name='uq_graph_request'),)


class GraphAgentLink(Base):
    __tablename__ = 'graph_agent_links'
    execution_id: Mapped[str] = mapped_column(String(36), ForeignKey('agent_executions.id'), primary_key=True)
    graph_id: Mapped[str] = mapped_column(String(36), ForeignKey('graph_executions.id'), index=True)
    node_id: Mapped[str] = mapped_column(String(240))
    __table_args__ = (UniqueConstraint('graph_id','node_id',name='uq_graph_node_execution'),)


class GraphCheckpoint(Base):
    """Append-only application journal; no restore of stale external effects."""
    __tablename__ = 'graph_checkpoints'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    graph_id: Mapped[str] = mapped_column(String(36), ForeignKey('graph_executions.id'), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    actor_id: Mapped[str | None] = mapped_column(String(36), ForeignKey('users.id'), nullable=True)
    kind: Mapped[str] = mapped_column(String(40))
    snapshot: Mapped[dict] = mapped_column(JSON)
    digest: Mapped[str] = mapped_column(String(64))
    previous_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('graph_id','seq',name='uq_graph_checkpoint_seq'),)


class AgentMessage(Base):
    """Immutable envelope with mutable, monotonic recipient receipt timestamps."""
    __tablename__ = 'agent_messages'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    project_id: Mapped[str] = mapped_column(ForeignKey('projects.id'), index=True)
    sender_key: Mapped[str] = mapped_column(String(42))
    recipient_key: Mapped[str] = mapped_column(String(42), index=True)
    request_key: Mapped[str] = mapped_column(String(128))
    request_hash: Mapped[str] = mapped_column(String(64))
    thread_id: Mapped[str] = mapped_column(String(36), index=True)
    parent_id: Mapped[str | None] = mapped_column(ForeignKey('agent_messages.id'), nullable=True)
    execution_id: Mapped[str | None] = mapped_column(ForeignKey('agent_executions.id'), nullable=True)
    run_id: Mapped[str | None] = mapped_column(ForeignKey('runs.id'), nullable=True)
    category: Mapped[str] = mapped_column(String(24))
    classification: Mapped[str] = mapped_column(String(16))
    body: Mapped[dict] = mapped_column(JSON)
    artifacts: Mapped[list] = mapped_column(JSON)
    content_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    delivered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (UniqueConstraint('workspace_id','project_id','sender_key','request_key',name='uq_agent_message_request'),)


class CollaborationTeam(Base):
    """Owner-scoped collaboration policy; allocations are never recycled in a team."""
    __tablename__ = 'collaboration_teams'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey('workspaces.id'), index=True)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey('projects.id'))
    actor_id: Mapped[str] = mapped_column(String(36), ForeignKey('users.id'))
    name: Mapped[str] = mapped_column(String(100))
    config: Mapped[dict] = mapped_column(JSON)
    state: Mapped[str] = mapped_column(String(16), default='active')
    revision: Mapped[int] = mapped_column(Integer, default=0)
    request_key: Mapped[str] = mapped_column(String(128))
    request_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    deadline: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    __table_args__ = (UniqueConstraint('workspace_id','request_key',name='uq_team_request'),)


class TeamAssignment(Base):
    """One offer, at most one canonical agent execution, immutable allocation."""
    __tablename__ = 'team_assignments'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    team_id: Mapped[str] = mapped_column(String(36), ForeignKey('collaboration_teams.id'), index=True)
    agent_id: Mapped[str] = mapped_column(String(36), ForeignKey('agents.id'))
    parent_id: Mapped[str | None] = mapped_column(String(36), ForeignKey('team_assignments.id'), nullable=True)
    execution_id: Mapped[str | None] = mapped_column(String(36), ForeignKey('agent_executions.id'), unique=True, nullable=True)
    request_key: Mapped[str] = mapped_column(String(128))
    request_hash: Mapped[str] = mapped_column(String(64))
    spec: Mapped[dict] = mapped_column(JSON)
    depth: Mapped[int] = mapped_column(Integer)
    state: Mapped[str] = mapped_column(String(20), default='pending')
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    negotiation: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    review: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    resolution: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    result_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('team_id','request_key',name='uq_team_assignment_request'),)


class CorporateMemory(Base):
    """Scoped, reviewed data; immutable content/provenance, revocable lifecycle."""
    __tablename__ = 'corporate_memory'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    project_id: Mapped[str] = mapped_column(ForeignKey('projects.id'), index=True)
    agent_id: Mapped[str | None] = mapped_column(ForeignKey('agents.id'), nullable=True)
    execution_id: Mapped[str | None] = mapped_column(ForeignKey('agent_executions.id'), nullable=True)
    team_id: Mapped[str | None] = mapped_column(ForeignKey('collaboration_teams.id'), nullable=True)
    kind: Mapped[str] = mapped_column(String(16))
    scope: Mapped[str] = mapped_column(String(16))
    topic: Mapped[str] = mapped_column(String(120))
    body: Mapped[str] = mapped_column(Text)
    classification: Mapped[str] = mapped_column(String(16))
    provenance: Mapped[dict] = mapped_column(JSON)
    digest: Mapped[str] = mapped_column(String(64))
    request_key: Mapped[str] = mapped_column(String(128))
    request_hash: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(16))
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    supersedes_id: Mapped[str | None] = mapped_column(ForeignKey('corporate_memory.id'), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (UniqueConstraint('workspace_id','project_id','request_key',name='uq_memory_request'),
                      Index('ix_memory_scope','workspace_id','project_id','state','scope'))


class SkillVersion(Base):
    """Immutable procedure content; explicit owner-reviewed lifecycle."""
    __tablename__ = 'skill_versions'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    project_id: Mapped[str] = mapped_column(ForeignKey('projects.id'), index=True)
    agent_id: Mapped[str | None] = mapped_column(ForeignKey('agents.id'), nullable=True)
    skill_id: Mapped[str] = mapped_column(String(36))
    version: Mapped[int] = mapped_column(Integer)
    previous_id: Mapped[str | None] = mapped_column(ForeignKey('skill_versions.id'), nullable=True)
    spec: Mapped[dict] = mapped_column(JSON)
    provenance: Mapped[dict] = mapped_column(JSON)
    digest: Mapped[str] = mapped_column(String(64))
    request_key: Mapped[str] = mapped_column(String(160))
    request_hash: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(20))
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    __table_args__ = (UniqueConstraint('workspace_id','project_id','request_key',name='uq_skill_request'),
                      UniqueConstraint('skill_id','version',name='uq_skill_version'),
                      Index('ix_skill_scope','workspace_id','project_id','state'))


class SkillEvaluation(Base):
    """One immutable owner assessment of an actual terminal trial."""
    __tablename__ = 'skill_evaluations'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    version_id: Mapped[str] = mapped_column(ForeignKey('skill_versions.id'), index=True)
    execution_id: Mapped[str] = mapped_column(ForeignKey('agent_executions.id'), unique=True)
    baseline_execution_id: Mapped[str | None] = mapped_column(ForeignKey('agent_executions.id'), nullable=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    evidence: Mapped[dict] = mapped_column(JSON)
    digest: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

class KnowledgeSourceVersion(Base):
    """Immutable ingestion metadata for the canonical knowledge document."""
    __tablename__ = 'knowledge_source_versions'
    document_id: Mapped[str] = mapped_column(String(36), ForeignKey('knowledge_documents.id', ondelete='CASCADE'), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey('workspaces.id'))
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey('projects.id'))
    family_id: Mapped[str] = mapped_column(String(36))
    version: Mapped[int] = mapped_column(Integer)
    previous_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    request_key: Mapped[str] = mapped_column(String(160))
    request_hash: Mapped[str] = mapped_column(String(64))
    metadata_json: Mapped[dict] = mapped_column(JSON)
    digest: Mapped[str] = mapped_column(String(64))
    __table_args__ = (UniqueConstraint('workspace_id','project_id','request_key',name='uq_knowledge_ingest_request'), UniqueConstraint('family_id','version',name='uq_knowledge_source_version'), Index('ix_knowledge_source_scope','workspace_id','project_id'))

# Milestone 16: extend the existing connector and invocation authorities, not a second scheduler.
class ToolConnectorProfile(Base):
    __tablename__='tool_connector_profiles'
    connection_id: Mapped[str] = mapped_column(String(36),ForeignKey('mcp_connections.id'),primary_key=True)
    protocol: Mapped[str] = mapped_column(String(24))
    card_digest: Mapped[str | None] = mapped_column(String(64),nullable=True)

class ToolRequestReceipt(Base):
    __tablename__='tool_request_receipts'
    id: Mapped[str] = mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str] = mapped_column(String(36),ForeignKey('workspaces.id'),index=True)
    actor_id: Mapped[str] = mapped_column(String(36),ForeignKey('users.id'))
    invocation_id: Mapped[str] = mapped_column(String(36),ForeignKey('tool_invocations.id'),unique=True)
    request_key: Mapped[str] = mapped_column(String(128))
    request_hash: Mapped[str] = mapped_column(String(64))
    capability_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),default=now)
    __table_args__=(UniqueConstraint('workspace_id','request_key',name='uq_tool_request_key'),)

# Milestone 17: policy and provenance for the existing provider/run authorities.
class ModelRouteProfile(Base):
    __tablename__='model_route_profiles'
    provider_id: Mapped[str] = mapped_column(ForeignKey('providers.id'),primary_key=True)
    automatic: Mapped[bool] = mapped_column(Boolean,default=True)
    priority: Mapped[int] = mapped_column(Integer,default=100)
    require_probe: Mapped[bool] = mapped_column(Boolean,default=False)
    runtime_label: Mapped[str] = mapped_column(String(120),default='OpenAI-compatible HTTP')
    deployment_label: Mapped[str] = mapped_column(String(120),default='Operator configured')
    probe: Mapped[dict] = mapped_column(JSON,default=dict)
    probe_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True),nullable=True)
    __table_args__=(CheckConstraint('priority >= 0 AND priority <= 1000'),)

class ModelRouteReceipt(Base):
    __tablename__='model_route_receipts'
    run_id: Mapped[str] = mapped_column(ForeignKey('runs.id'),primary_key=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'),index=True)
    decision: Mapped[dict] = mapped_column(JSON)
    digest: Mapped[str] = mapped_column(String(64))
    outcome: Mapped[dict | None] = mapped_column(JSON,nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),default=now)

# Milestone 18: one scoped runner receipt linked to the existing tool/Studio authorities.
class EnvironmentExecution(Base):
    __tablename__='environment_executions'
    id: Mapped[str] = mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'),index=True)
    project_id: Mapped[str] = mapped_column(ForeignKey('projects.id'))
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    tool_invocation_id: Mapped[str | None] = mapped_column(ForeignKey('tool_invocations.id'),unique=True,nullable=True)
    studio_check_id: Mapped[str | None] = mapped_column(ForeignKey('studio_checks.id'),unique=True,nullable=True)
    request_key: Mapped[str] = mapped_column(String(128))
    spec_sha256: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(20),default='admitted')
    receipt: Mapped[dict | None] = mapped_column(JSON,nullable=True)
    receipt_sha256: Mapped[str | None] = mapped_column(String(64),nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),default=now)
    __table_args__=(UniqueConstraint('workspace_id','request_key',name='uq_environment_request'),
                    CheckConstraint('(tool_invocation_id IS NOT NULL AND studio_check_id IS NULL) OR (tool_invocation_id IS NULL AND studio_check_id IS NOT NULL)',name='ck_environment_origin'))

class RepositoryIndex(Base):
    """One owner-approved metadata index of the existing Studio source tree."""
    __tablename__='repository_indexes'
    id: Mapped[str] = mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'),index=True)
    project_id: Mapped[str] = mapped_column(ForeignKey('projects.id'),index=True)
    studio_workspace_id: Mapped[str] = mapped_column(ForeignKey('studio_workspaces.id'),unique=True)
    generation: Mapped[int] = mapped_column(Integer,default=1)
    tree_sha256: Mapped[str] = mapped_column(String(64))
    metadata_sha256: Mapped[str] = mapped_column(String(64))
    data: Mapped[dict] = mapped_column(JSON)
    state: Mapped[str] = mapped_column(String(16),default='active')
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),default=now)

class EngineeringIssue(Base):
    """Owner-scoped engineering contract; source authority is the Studio workspace."""
    __tablename__='engineering_issues'
    id: Mapped[str] = mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str] = mapped_column(String(36),ForeignKey('workspaces.id'),index=True)
    project_id: Mapped[str] = mapped_column(String(36),ForeignKey('projects.id'),index=True)
    studio_workspace_id: Mapped[str] = mapped_column(String(36),ForeignKey('studio_workspaces.id'),index=True)
    actor_id: Mapped[str] = mapped_column(String(36),ForeignKey('users.id'))
    spec: Mapped[dict] = mapped_column(JSON)
    spec_sha256: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(16),default='open')
    generation: Mapped[int] = mapped_column(Integer,default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),default=now)

class EngineeringAttempt(Base):
    """Each planning/refinement request is one canonical budgeted model Run."""
    __tablename__='engineering_attempts'
    id: Mapped[str] = mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str] = mapped_column(String(36),ForeignKey('workspaces.id'),index=True)
    issue_id: Mapped[str] = mapped_column(String(36),ForeignKey('engineering_issues.id'),index=True)
    run_id: Mapped[str] = mapped_column(String(36),ForeignKey('runs.id'),unique=True)
    ordinal: Mapped[int] = mapped_column(Integer)
    stage: Mapped[str] = mapped_column(String(16))
    prompt_sha256: Mapped[str] = mapped_column(String(64))
    request_sha256: Mapped[str] = mapped_column(String(64))
    parent_id: Mapped[str | None] = mapped_column(String(36),ForeignKey('engineering_attempts.id'),nullable=True)
    result: Mapped[dict | None] = mapped_column(JSON,nullable=True)
    result_sha256: Mapped[str | None] = mapped_column(String(64),nullable=True)
    validation_error: Mapped[str | None] = mapped_column(Text,nullable=True)
    proposal_id: Mapped[str | None] = mapped_column(String(36),ForeignKey('studio_proposals.id'),nullable=True,unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),default=now)
    __table_args__=(UniqueConstraint('issue_id','ordinal',name='uq_engineering_attempt_ordinal'),)

# Milestone 21: immutable analysis evidence for the existing Studio/engineering authorities.
class DiagnosticReport(Base):
    __tablename__='diagnostic_reports'
    id: Mapped[str] = mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str] = mapped_column(String(36),ForeignKey('workspaces.id'),index=True)
    studio_workspace_id: Mapped[str] = mapped_column(String(36),ForeignKey('studio_workspaces.id'),index=True)
    actor_id: Mapped[str] = mapped_column(String(36),ForeignKey('users.id'))
    tree_sha256: Mapped[str] = mapped_column(String(64))
    data: Mapped[dict] = mapped_column(JSON)
    data_sha256: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),default=now)
    __table_args__=(UniqueConstraint('studio_workspace_id','data_sha256',name='uq_diagnostic_report'),)

class DiagnosticRollback(Base):
    """Immutable link between a reviewed rollback proposal and both diagnostic revisions."""
    __tablename__='diagnostic_rollbacks'
    proposal_id: Mapped[str] = mapped_column(String(36),ForeignKey('studio_proposals.id'),primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36),ForeignKey('workspaces.id'),index=True)
    baseline_report_id: Mapped[str] = mapped_column(String(36),ForeignKey('diagnostic_reports.id'))
    candidate_report_id: Mapped[str] = mapped_column(String(36),ForeignKey('diagnostic_reports.id'))
    baseline_sha256: Mapped[str] = mapped_column(String(64))
    candidate_sha256: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),default=now)

class GitReview(Base):
    __tablename__='git_reviews'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str]=mapped_column(String(36),ForeignKey('workspaces.id'),index=True)
    studio_workspace_id: Mapped[str]=mapped_column(String(36),ForeignKey('studio_workspaces.id'),index=True)
    actor_id: Mapped[str]=mapped_column(String(36),ForeignKey('users.id'))
    request_key: Mapped[str]=mapped_column(String(100))
    payload: Mapped[dict]=mapped_column(JSON)
    payload_hash: Mapped[str]=mapped_column(String(64))
    status: Mapped[str]=mapped_column(String(24),default='pending')
    result: Mapped[dict|None]=mapped_column(JSON,nullable=True)
    result_hash: Mapped[str|None]=mapped_column(String(64),nullable=True)
    decided_by: Mapped[str|None]=mapped_column(String(36),ForeignKey('users.id'),nullable=True)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    __table_args__=(UniqueConstraint('studio_workspace_id','request_key',name='uq_git_review_request'),)

# Milestone 23: exact source release and build-plan authorization; no new scheduler.
class StudioRelease(Base):
    __tablename__='studio_releases'
    id: Mapped[str] = mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'),index=True)
    studio_workspace_id: Mapped[str] = mapped_column(ForeignKey('studio_workspaces.id'),index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str] = mapped_column(String(100))
    payload: Mapped[dict] = mapped_column(JSON)
    payload_hash: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(24),default='pending')
    decided_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'),nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),default=now)
    __table_args__=(UniqueConstraint('studio_workspace_id','request_key',name='uq_studio_release_request'),)

# Milestone 24: owner-authorized, stateless research navigation and evidence journal.
class ResearchSession(Base):
    __tablename__='research_sessions'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str]=mapped_column(ForeignKey('workspaces.id'),index=True)
    project_id: Mapped[str]=mapped_column(ForeignKey('projects.id'),index=True)
    agent_id: Mapped[str]=mapped_column(ForeignKey('agents.id'))
    actor_id: Mapped[str]=mapped_column(ForeignKey('users.id'))
    objective: Mapped[str]=mapped_column(Text)
    hosts: Mapped[list]=mapped_column(JSON)
    max_requests: Mapped[int]=mapped_column(Integer)
    used_requests: Mapped[int]=mapped_column(Integer,default=0)
    state: Mapped[str]=mapped_column(String(16),default='open')
    generation: Mapped[int]=mapped_column(Integer,default=0)
    expires_at: Mapped[datetime]=mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)

class ResearchRequest(Base):
    __tablename__='research_requests'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str]=mapped_column(ForeignKey('workspaces.id'),index=True)
    session_id: Mapped[str]=mapped_column(ForeignKey('research_sessions.id'),index=True)
    invocation_id: Mapped[str]=mapped_column(ForeignKey('tool_invocations.id'),unique=True)
    request_key: Mapped[str]=mapped_column(String(100))
    spec: Mapped[dict]=mapped_column(JSON)
    spec_hash: Mapped[str]=mapped_column(String(64))
    state: Mapped[str]=mapped_column(String(24),default='started')
    result: Mapped[dict|None]=mapped_column(JSON,nullable=True)
    result_hash: Mapped[str|None]=mapped_column(String(64),nullable=True)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    finished_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    __table_args__=(UniqueConstraint('session_id','request_key',name='uq_research_request_key'),)

# Milestone 25: one explicitly reviewed disposable desktop action batch per session.
class ComputerSession(Base):
    __tablename__='computer_sessions'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str]=mapped_column(ForeignKey('workspaces.id'),index=True)
    project_id: Mapped[str]=mapped_column(ForeignKey('projects.id'),index=True)
    agent_id: Mapped[str]=mapped_column(ForeignKey('agents.id'))
    actor_id: Mapped[str]=mapped_column(ForeignKey('users.id'))
    invocation_id: Mapped[str|None]=mapped_column(ForeignKey('tool_invocations.id'),nullable=True,unique=True)
    request_key: Mapped[str]=mapped_column(String(100))
    plan: Mapped[dict]=mapped_column(JSON)
    plan_hash: Mapped[str]=mapped_column(String(64))
    state: Mapped[str]=mapped_column(String(24),default='pending')
    expires_at: Mapped[datetime]=mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    __table_args__=(UniqueConstraint('workspace_id','request_key',name='uq_computer_request'),)

# Milestone 26: application connector contracts and reviewed operations use ToolGrant/ToolInvocation.
class ApplicationConnector(Base):
    __tablename__='application_connectors'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str]=mapped_column(ForeignKey('workspaces.id'),index=True)
    project_id: Mapped[str]=mapped_column(ForeignKey('projects.id'),index=True)
    agent_id: Mapped[str]=mapped_column(ForeignKey('agents.id'))
    actor_id: Mapped[str]=mapped_column(ForeignKey('users.id'))
    contract: Mapped[dict]=mapped_column(JSON)
    contract_hash: Mapped[str]=mapped_column(String(64))
    enabled: Mapped[bool]=mapped_column(Boolean,default=False)
    generation: Mapped[int]=mapped_column(Integer,default=0)
    expires_at: Mapped[datetime]=mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)

class ApplicationOperation(Base):
    __tablename__='application_operations'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str]=mapped_column(ForeignKey('workspaces.id'),index=True)
    connector_id: Mapped[str]=mapped_column(ForeignKey('application_connectors.id'),index=True)
    actor_id: Mapped[str]=mapped_column(ForeignKey('users.id'))
    invocation_id: Mapped[str|None]=mapped_column(ForeignKey('tool_invocations.id'),unique=True,nullable=True)
    request_key: Mapped[str]=mapped_column(String(100))
    plan: Mapped[dict]=mapped_column(JSON)
    plan_hash: Mapped[str]=mapped_column(String(64))
    state: Mapped[str]=mapped_column(String(24),default='pending')
    result: Mapped[dict|None]=mapped_column(JSON,nullable=True)
    result_hash: Mapped[str|None]=mapped_column(String(64),nullable=True)
    expires_at: Mapped[datetime]=mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    finished_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    __table_args__=(UniqueConstraint('workspace_id','request_key',name='uq_application_operation_key'),)

class ApplicationCallback(Base):
    __tablename__='application_callbacks'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    connector_id: Mapped[str]=mapped_column(ForeignKey('application_connectors.id'),index=True)
    event_id: Mapped[str]=mapped_column(String(100))
    body_hash: Mapped[str]=mapped_column(String(64))
    signed_at: Mapped[int]=mapped_column(Integer)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    __table_args__=(UniqueConstraint('connector_id','event_id',name='uq_application_callback_event'),)


class ConversationSession(Base):
    __tablename__ = 'conversation_sessions'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey('workspaces.id'), index=True)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey('projects.id'))
    agent_id: Mapped[str] = mapped_column(String(36), ForeignKey('agents.id'))
    actor_id: Mapped[str] = mapped_column(String(36), ForeignKey('users.id'))
    provider_id: Mapped[str] = mapped_column(String(36), ForeignKey('providers.id'))
    title: Mapped[str] = mapped_column(String(120))
    privacy_class: Mapped[str] = mapped_column(String(20))
    context_bytes: Mapped[int] = mapped_column(Integer)
    sequence: Mapped[int] = mapped_column(Integer, default=0)
    state: Mapped[str] = mapped_column(String(20), default='active')
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ConversationTurn(Base):
    __tablename__ = 'conversation_turns'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    session_id: Mapped[str] = mapped_column(String(36), ForeignKey('conversation_sessions.id'), index=True)
    run_id: Mapped[str] = mapped_column(String(36), ForeignKey('runs.id'), unique=True)
    linked_run_id: Mapped[str | None] = mapped_column(String(36), ForeignKey('runs.id'), nullable=True)
    reply_to_id: Mapped[str | None] = mapped_column(String(36), ForeignKey('conversation_turns.id'), nullable=True)
    sequence: Mapped[int] = mapped_column(Integer)
    request_key: Mapped[str] = mapped_column(String(100))
    request_hash: Mapped[str] = mapped_column(String(64))
    body: Mapped[str | None] = mapped_column(Text, nullable=True)
    body_hash: Mapped[str] = mapped_column(String(64))
    context_refs: Mapped[list] = mapped_column(JSON)
    mailbox_ref: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    prompt_hash: Mapped[str] = mapped_column(String(64))
    output_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    state: Mapped[str] = mapped_column(String(20), default='active')
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('session_id','sequence',name='uq_conversation_sequence'), UniqueConstraint('session_id','request_key',name='uq_conversation_request'))

# Milestone 28: metadata-only speech receipts linked to the canonical conversation.
class VoiceReceipt(Base):
    __tablename__ = 'voice_receipts'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    session_id: Mapped[str] = mapped_column(String(36), ForeignKey('conversation_sessions.id'), index=True)
    turn_id: Mapped[str | None] = mapped_column(String(36), ForeignKey('conversation_turns.id'), nullable=True)
    request_key: Mapped[str] = mapped_column(String(100))
    operation: Mapped[str] = mapped_column(String(12))
    input_hash: Mapped[str] = mapped_column(String(64))
    adapter: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(24), default='running')
    metadata_json: Mapped[dict] = mapped_column(JSON)
    result_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    receipt_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (UniqueConstraint('session_id','request_key',name='uq_voice_request'),)

# Milestone 29: external transport receipts linked to the canonical conversation.
class MessageChannel(Base):
    __tablename__='message_channels'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    session_id: Mapped[str]=mapped_column(ForeignKey('conversation_sessions.id'),index=True)
    contract: Mapped[dict]=mapped_column(JSON)
    contract_hash: Mapped[str]=mapped_column(String(64))
    enabled: Mapped[bool]=mapped_column(Boolean,default=False)
    opted_out: Mapped[bool]=mapped_column(Boolean,default=False)
    generation: Mapped[int]=mapped_column(Integer,default=0)
    expires_at: Mapped[datetime]=mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)

class ChannelMessage(Base):
    __tablename__='channel_messages'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    channel_id: Mapped[str]=mapped_column(ForeignKey('message_channels.id'),index=True)
    turn_id: Mapped[str|None]=mapped_column(ForeignKey('conversation_turns.id'),nullable=True)
    direction: Mapped[str]=mapped_column(String(12))
    request_key: Mapped[str]=mapped_column(String(100))
    payload: Mapped[dict]=mapped_column(JSON)
    payload_hash: Mapped[str]=mapped_column(String(64))
    state: Mapped[str]=mapped_column(String(24))
    result: Mapped[dict|None]=mapped_column(JSON,nullable=True)
    result_hash: Mapped[str|None]=mapped_column(String(64),nullable=True)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    expires_at: Mapped[datetime]=mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    __table_args__=(UniqueConstraint('channel_id','direction','request_key',name='uq_channel_message_request'),)


class ChannelNotificationRoute(Base):
    """Explicit, revocable authority for fixed conversation status notices."""
    __tablename__='channel_notification_routes'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    channel_id: Mapped[str]=mapped_column(ForeignKey('message_channels.id'),index=True)
    config: Mapped[dict]=mapped_column(JSON)
    config_hash: Mapped[str]=mapped_column(String(64))
    enabled: Mapped[bool]=mapped_column(Boolean,default=True)
    generation: Mapped[int]=mapped_column(Integer,default=0)
    expires_at: Mapped[datetime]=mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    last_checked_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True,index=True)
    last_status: Mapped[str]=mapped_column(String(32),default='ready')


class Schedule(Base):
    """Owner-authorized, immutable timing/template over the canonical worker."""
    __tablename__='schedules'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str]=mapped_column(String(36),ForeignKey('workspaces.id'),index=True)
    actor_id: Mapped[str]=mapped_column(String(36),ForeignKey('users.id'))
    project_id: Mapped[str]=mapped_column(String(36),ForeignKey('projects.id'))
    agent_id: Mapped[str]=mapped_column(String(36),ForeignKey('agents.id'))
    provider_id: Mapped[str]=mapped_column(String(36),ForeignKey('providers.id'))
    name: Mapped[str]=mapped_column(String(100))
    kind: Mapped[str]=mapped_column(String(12))
    request_key: Mapped[str]=mapped_column(String(128))
    request_hash: Mapped[str]=mapped_column(String(64))
    timing: Mapped[dict]=mapped_column(JSON)
    template: Mapped[dict]=mapped_column(JSON)
    limits: Mapped[dict]=mapped_column(JSON)
    definition_hash: Mapped[str]=mapped_column(String(64))
    priority: Mapped[int]=mapped_column(Integer,default=5)
    state: Mapped[str]=mapped_column(String(24),default='disabled',index=True)
    revision: Mapped[int]=mapped_column(Integer,default=0)
    next_due_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True,index=True)
    expires_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True,index=True)
    last_selected_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    admitted_count: Mapped[int]=mapped_column(Integer,default=0)
    completed_count: Mapped[int]=mapped_column(Integer,default=0)
    skipped_count: Mapped[int]=mapped_column(BigInteger,default=0)
    blocked_count: Mapped[int]=mapped_column(Integer,default=0)
    spent_micro: Mapped[int]=mapped_column(BigInteger,default=0)
    held_micro: Mapped[int]=mapped_column(BigInteger,default=0)
    event_sequence: Mapped[int]=mapped_column(Integer,default=0)
    event_hash: Mapped[str|None]=mapped_column(String(64),nullable=True)
    last_error: Mapped[str|None]=mapped_column(String(300),nullable=True)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    updated_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    __table_args__=(UniqueConstraint('workspace_id','request_key',name='uq_schedule_request'),
        CheckConstraint('priority >= 0 AND priority <= 9'),
        CheckConstraint('spent_micro >= 0 AND held_micro >= 0'))


class ScheduleOccurrence(Base):
    """One durable due instant; never a replacement billing reservation."""
    __tablename__='schedule_occurrences'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    schedule_id: Mapped[str]=mapped_column(String(36),ForeignKey('schedules.id'),index=True)
    workspace_id: Mapped[str]=mapped_column(String(36),ForeignKey('workspaces.id'),index=True)
    due_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),index=True)
    definition_hash: Mapped[str]=mapped_column(String(64))
    due_hash: Mapped[str]=mapped_column(String(64))
    state: Mapped[str]=mapped_column(String(24),default='pending',index=True)
    schedule_revision: Mapped[int]=mapped_column(Integer,default=0)
    claim_token: Mapped[str|None]=mapped_column(String(36),nullable=True)
    lease_until: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    claim_attempts: Mapped[int]=mapped_column(Integer,default=0)
    execution_id: Mapped[str|None]=mapped_column(String(36),ForeignKey('agent_executions.id'),nullable=True,unique=True)
    graph_id: Mapped[str|None]=mapped_column(String(36),ForeignKey('graph_executions.id'),nullable=True,unique=True)
    allocated_micro: Mapped[int]=mapped_column(BigInteger,default=0)
    spent_micro: Mapped[int]=mapped_column(BigInteger,default=0)
    held_micro: Mapped[int]=mapped_column(BigInteger,default=0)
    reason: Mapped[str|None]=mapped_column(String(300),nullable=True)
    receipt: Mapped[dict]=mapped_column(JSON,default=dict)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    claimed_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    settled_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    last_checked_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now,index=True)
    __table_args__=(UniqueConstraint('schedule_id','due_at',name='uq_schedule_due'),
        CheckConstraint('allocated_micro >= 0 AND spent_micro >= 0 AND held_micro >= 0'))


class ScheduleEvent(Base):
    """Append-only due, range-skip, claim, control and settlement receipts."""
    __tablename__='schedule_events'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    schedule_id: Mapped[str]=mapped_column(String(36),ForeignKey('schedules.id'),index=True)
    seq: Mapped[int]=mapped_column(Integer)
    kind: Mapped[str]=mapped_column(String(32))
    payload: Mapped[dict]=mapped_column(JSON)
    digest: Mapped[str]=mapped_column(String(64))
    previous_digest: Mapped[str|None]=mapped_column(String(64),nullable=True)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    __table_args__=(UniqueConstraint('schedule_id','seq',name='uq_schedule_event_seq'),)


class SchedulerWorker(Base):
    """Liveness only; these receipts grant no execution or message authority."""
    __tablename__='scheduler_workers'
    id: Mapped[str]=mapped_column(String(36),primary_key=True)
    started_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    last_seen_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now,index=True)
    capabilities: Mapped[dict]=mapped_column(JSON,default=dict)


class EventRule(Base):
    """An immutable owner-authorized subscription and fixed native template."""
    __tablename__ = 'event_rules'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'), index=True)
    project_id: Mapped[str] = mapped_column(ForeignKey('projects.id'))
    agent_id: Mapped[str] = mapped_column(ForeignKey('agents.id'))
    provider_id: Mapped[str] = mapped_column(ForeignKey('providers.id'))
    name: Mapped[str] = mapped_column(String(100))
    version: Mapped[int] = mapped_column(Integer, default=1)
    request_key: Mapped[str] = mapped_column(String(128))
    request_hash: Mapped[str] = mapped_column(String(64))
    source_kind: Mapped[str] = mapped_column(String(16))
    source_id: Mapped[str] = mapped_column(String(36), index=True)
    source_snapshot: Mapped[dict] = mapped_column(JSON)
    condition: Mapped[dict] = mapped_column(JSON)
    target_kind: Mapped[str] = mapped_column(String(12))
    template: Mapped[dict] = mapped_column(JSON)
    limits: Mapped[dict] = mapped_column(JSON)
    store_payload: Mapped[bool] = mapped_column(Boolean, default=False)
    ordering: Mapped[str] = mapped_column(String(16), default='arrival')
    definition_hash: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(24), default='disabled', index=True)
    revision: Mapped[int] = mapped_column(Integer, default=0)
    enabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    start_sequence: Mapped[int] = mapped_column(BigInteger, default=0)
    scan_sequence: Mapped[int] = mapped_column(BigInteger, default=0)
    source_cursor_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    source_cursor_id: Mapped[str] = mapped_column(String(36), default='')
    last_occurred_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    last_evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    last_selected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    evaluated_count: Mapped[int] = mapped_column(Integer, default=0)
    matched_count: Mapped[int] = mapped_column(Integer, default=0)
    ignored_count: Mapped[int] = mapped_column(Integer, default=0)
    admitted_count: Mapped[int] = mapped_column(Integer, default=0)
    dead_letter_count: Mapped[int] = mapped_column(Integer, default=0)
    spent_micro: Mapped[int] = mapped_column(BigInteger, default=0)
    held_micro: Mapped[int] = mapped_column(BigInteger, default=0)
    event_sequence: Mapped[int] = mapped_column(Integer, default=0)
    event_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_error: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        UniqueConstraint('workspace_id', 'request_key', name='uq_event_rule_request'),
        UniqueConstraint('workspace_id', 'actor_id', 'name', 'version', name='uq_event_rule_version'),
        CheckConstraint('spent_micro >= 0 AND held_micro >= 0'),
        CheckConstraint('version >= 1 AND revision >= 0'),
    )


class EventRecord(Base):
    """One bounded, authenticated source receipt; not a public event inbox."""
    __tablename__ = 'event_records'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'), index=True)
    project_id: Mapped[str] = mapped_column(ForeignKey('projects.id'))
    agent_id: Mapped[str] = mapped_column(ForeignKey('agents.id'))
    seq: Mapped[int] = mapped_column(BigInteger)
    source_kind: Mapped[str] = mapped_column(String(16))
    source_id: Mapped[str] = mapped_column(String(36))
    source_receipt_id: Mapped[str] = mapped_column(String(36))
    source_snapshot: Mapped[dict] = mapped_column(JSON)
    source_evidence: Mapped[dict] = mapped_column(JSON)
    envelope: Mapped[dict] = mapped_column(JSON)
    envelope_hash: Mapped[str] = mapped_column(String(64))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    state: Mapped[str] = mapped_column(String(24), default='accepted')
    reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    parent_id: Mapped[str | None] = mapped_column(ForeignKey('event_records.id'), nullable=True)
    root_id: Mapped[str] = mapped_column(String(36))
    depth: Mapped[int] = mapped_column(Integer, default=0)
    rule_path: Mapped[list] = mapped_column(JSON, default=list)
    __table_args__ = (
        UniqueConstraint('workspace_id', 'seq', name='uq_event_workspace_seq'),
        UniqueConstraint('workspace_id', 'source_kind', 'source_id', 'source_receipt_id', name='uq_event_source_receipt'),
        Index('ix_event_source_sequence', 'workspace_id', 'source_kind', 'source_id', 'seq'),
        CheckConstraint('seq >= 1 AND depth >= 0 AND depth <= 5'),
    )


class EventDelivery(Base):
    """One rule/event evaluation and at most one canonical native admission."""
    __tablename__ = 'event_deliveries'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'), index=True)
    rule_id: Mapped[str] = mapped_column(ForeignKey('event_rules.id'), index=True)
    event_id: Mapped[str] = mapped_column(ForeignKey('event_records.id'), index=True)
    rule_hash: Mapped[str] = mapped_column(String(64))
    event_hash: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(24), default='pending', index=True)
    revision: Mapped[int] = mapped_column(Integer, default=0)
    rule_revision: Mapped[int] = mapped_column(Integer, default=0)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    cycle_attempts: Mapped[int] = mapped_column(Integer, default=0)
    replay_count: Mapped[int] = mapped_column(Integer, default=0)
    claim_token: Mapped[str | None] = mapped_column(String(36), nullable=True)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    authorized_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    execution_id: Mapped[str | None] = mapped_column(ForeignKey('agent_executions.id'), nullable=True, unique=True)
    graph_id: Mapped[str | None] = mapped_column(ForeignKey('graph_executions.id'), nullable=True, unique=True)
    allocated_micro: Mapped[int] = mapped_column(BigInteger, default=0)
    spent_micro: Mapped[int] = mapped_column(BigInteger, default=0)
    held_micro: Mapped[int] = mapped_column(BigInteger, default=0)
    reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    receipt: Mapped[dict] = mapped_column(JSON, default=dict)
    emit_pending: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    emitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    admitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    __table_args__ = (
        UniqueConstraint('rule_id', 'event_id', name='uq_event_delivery'),
        CheckConstraint('allocated_micro >= 0 AND spent_micro >= 0 AND held_micro >= 0'),
        CheckConstraint('revision >= 0 AND attempts >= 0 AND replay_count >= 0'),
    )


class EventReceipt(Base):
    """Append-only rule evaluation, claim, control, replay and settlement chain."""
    __tablename__ = 'event_receipts'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    rule_id: Mapped[str] = mapped_column(ForeignKey('event_rules.id'), index=True)
    event_id: Mapped[str | None] = mapped_column(ForeignKey('event_records.id'), nullable=True)
    delivery_id: Mapped[str | None] = mapped_column(ForeignKey('event_deliveries.id'), nullable=True)
    seq: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(40))
    payload: Mapped[dict] = mapped_column(JSON)
    digest: Mapped[str] = mapped_column(String(64))
    previous_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('rule_id', 'seq', name='uq_event_receipt_seq'),)


class OperationsMonitor(Base):
    """Immutable, explicitly scoped observation policy and optional fixed playbook."""
    __tablename__ = 'operations_monitors'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'), index=True)
    project_id: Mapped[str] = mapped_column(ForeignKey('projects.id'))
    name: Mapped[str] = mapped_column(String(100))
    version: Mapped[int] = mapped_column(Integer, default=1)
    request_key: Mapped[str] = mapped_column(String(128))
    request_hash: Mapped[str] = mapped_column(String(64))
    source_kind: Mapped[str] = mapped_column(String(16))
    source_id: Mapped[str] = mapped_column(String(36))
    source_snapshot: Mapped[dict] = mapped_column(JSON)
    policy: Mapped[dict] = mapped_column(JSON)
    playbook: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    definition_hash: Mapped[str] = mapped_column(String(64))
    event_rule_id: Mapped[str | None] = mapped_column(ForeignKey('event_rules.id'), nullable=True, unique=True)
    state: Mapped[str] = mapped_column(String(24), default='disabled', index=True)
    revision: Mapped[int] = mapped_column(Integer, default=0)
    enabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    next_observation_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    last_checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    latest_observation_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    active_incident_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    health: Mapped[str] = mapped_column(String(16), default='unknown')
    severity: Mapped[str] = mapped_column(String(12), default='info')
    breach_streak: Mapped[int] = mapped_column(Integer, default=0)
    healthy_streak: Mapped[int] = mapped_column(Integer, default=0)
    observation_count: Mapped[int] = mapped_column(Integer, default=0)
    incident_count: Mapped[int] = mapped_column(Integer, default=0)
    last_alert_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    receipt_sequence: Mapped[int] = mapped_column(Integer, default=0)
    receipt_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_error: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        UniqueConstraint('workspace_id', 'request_key', name='uq_operations_monitor_request'),
        UniqueConstraint('workspace_id', 'actor_id', 'name', 'version', name='uq_operations_monitor_version'),
        CheckConstraint('version >= 1 AND revision >= 0 AND observation_count >= 0 AND incident_count >= 0'),
    )


class OperationsObservation(Base):
    """A bounded local sample; condition evidence does not establish its cause."""
    __tablename__ = 'operations_observations'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'), index=True)
    monitor_id: Mapped[str] = mapped_column(ForeignKey('operations_monitors.id'), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    definition_hash: Mapped[str] = mapped_column(String(64))
    health: Mapped[str] = mapped_column(String(16))
    severity: Mapped[str] = mapped_column(String(12))
    metric: Mapped[str] = mapped_column(String(40))
    value: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    reason: Mapped[str] = mapped_column(String(300))
    evidence: Mapped[dict] = mapped_column(JSON)
    observation_hash: Mapped[str] = mapped_column(String(64))
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    valid_until: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('monitor_id', 'seq', name='uq_operations_observation_seq'),)


class OperationsIncident(Base):
    """One correlated episode, retained until an owner reviews fresh recovery evidence."""
    __tablename__ = 'operations_incidents'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'), index=True)
    monitor_id: Mapped[str] = mapped_column(ForeignKey('operations_monitors.id'), index=True)
    episode: Mapped[int] = mapped_column(Integer)
    fingerprint: Mapped[str] = mapped_column(String(64))
    binding_hash: Mapped[str] = mapped_column(String(64))
    opened_observation_id: Mapped[str] = mapped_column(ForeignKey('operations_observations.id'))
    latest_observation_id: Mapped[str] = mapped_column(ForeignKey('operations_observations.id'))
    active_key: Mapped[str | None] = mapped_column(String(12), nullable=True, default='active')
    state: Mapped[str] = mapped_column(String(24), default='open', index=True)
    health: Mapped[str] = mapped_column(String(16))
    severity: Mapped[str] = mapped_column(String(12))
    revision: Mapped[int] = mapped_column(Integer, default=0)
    assigned_to: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    suppressed_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    escalation_level: Mapped[int] = mapped_column(Integer, default=0)
    next_escalation_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    response_count: Mapped[int] = mapped_column(Integer, default=0)
    closure_observation_id: Mapped[str | None] = mapped_column(ForeignKey('operations_observations.id'), nullable=True)
    closure_observation_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    resolution_note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        UniqueConstraint('monitor_id', 'active_key', name='uq_operations_active_incident'),
        UniqueConstraint('monitor_id', 'episode', name='uq_operations_incident_episode'),
        CheckConstraint('revision >= 0 AND escalation_level >= 0 AND escalation_level <= 3 AND response_count >= 0'),
    )


class OperationsResponse(Base):
    """Exact reviewed evidence bound to an existing event/native workflow, never a billing ledger."""
    __tablename__ = 'operations_responses'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'), index=True)
    monitor_id: Mapped[str] = mapped_column(ForeignKey('operations_monitors.id'), index=True)
    incident_id: Mapped[str] = mapped_column(ForeignKey('operations_incidents.id'), index=True)
    observation_id: Mapped[str] = mapped_column(ForeignKey('operations_observations.id'))
    request_key: Mapped[str] = mapped_column(String(128))
    request_hash: Mapped[str] = mapped_column(String(64))
    binding_hash: Mapped[str] = mapped_column(String(64))
    definition_hash: Mapped[str] = mapped_column(String(64))
    observation_hash: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(24), default='proposed', index=True)
    event_id: Mapped[str | None] = mapped_column(ForeignKey('event_records.id'), nullable=True, unique=True)
    delivery_id: Mapped[str | None] = mapped_column(ForeignKey('event_deliveries.id'), nullable=True, unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    last_error: Mapped[str | None] = mapped_column(String(300), nullable=True)
    last_checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id', 'request_key', name='uq_operations_response_request'),)


class OperationsReceipt(Base):
    """Append-only hash chain for observation, incident, escalation and response transitions."""
    __tablename__ = 'operations_receipts'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    monitor_id: Mapped[str] = mapped_column(ForeignKey('operations_monitors.id'), index=True)
    incident_id: Mapped[str | None] = mapped_column(ForeignKey('operations_incidents.id'), nullable=True, index=True)
    response_id: Mapped[str | None] = mapped_column(ForeignKey('operations_responses.id'), nullable=True)
    seq: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(40))
    payload: Mapped[dict] = mapped_column(JSON)
    digest: Mapped[str] = mapped_column(String(64))
    previous_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('monitor_id', 'seq', name='uq_operations_receipt_seq'),)


class CompanyReceipt(Base):
    """Hash-chained company/membership control records, never execution authority."""
    __tablename__ = 'company_receipts'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    seq: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(40))
    payload: Mapped[dict] = mapped_column(JSON)
    digest: Mapped[str] = mapped_column(String(64))
    previous_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id', 'seq', name='uq_company_receipt_seq'),)


class CompanyInvitation(Base):
    """Explicit, one-use membership invitation; tokens are not sent externally."""
    __tablename__ = 'company_invitations'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    email: Mapped[str] = mapped_column(String(254))
    role: Mapped[str] = mapped_column(String(20), default='viewer')
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    request_key: Mapped[str] = mapped_column(String(128))
    request_hash: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(16), default='pending', index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    accepted_user_id: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id', 'request_key', name='uq_company_invitation_request'),)

# Milestone 34: organizational hierarchy.  An organizational role is not a company
# membership, a model/tool grant, or an execution/financial authorization.
class OrgDepartment(Base):
    __tablename__ = 'org_departments'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    parent_id: Mapped[str | None] = mapped_column(ForeignKey('org_departments.id'), nullable=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(String(1000), default='')
    responsibilities: Mapped[list] = mapped_column(JSON, default=list)
    state: Mapped[str] = mapped_column(String(16), default='active')
    revision: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (Index('ix_org_departments_company_parent', 'workspace_id', 'parent_id'),)


class OrgRole(Base):
    __tablename__ = 'org_roles'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    parent_id: Mapped[str | None] = mapped_column(ForeignKey('org_roles.id'), nullable=True)
    department_id: Mapped[str | None] = mapped_column(ForeignKey('org_departments.id'), nullable=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(String(1000), default='')
    responsibilities: Mapped[list] = mapped_column(JSON, default=list)
    # Only organization.read and organization.department.edit are executable.
    authorities: Mapped[list] = mapped_column(JSON, default=list)
    state: Mapped[str] = mapped_column(String(16), default='active')
    revision: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (Index('ix_org_roles_company_parent', 'workspace_id', 'parent_id'),)


class OrgAssignment(Base):
    __tablename__ = 'org_assignments'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    member_id: Mapped[str | None] = mapped_column(ForeignKey('memberships.id'), nullable=True)
    agent_id: Mapped[str | None] = mapped_column(ForeignKey('agents.id'), nullable=True)
    department_id: Mapped[str] = mapped_column(ForeignKey('org_departments.id'))
    role_id: Mapped[str] = mapped_column(ForeignKey('org_roles.id'))
    reports_to_id: Mapped[str | None] = mapped_column(ForeignKey('org_assignments.id'), nullable=True)
    title: Mapped[str] = mapped_column(String(120), default='')
    responsibilities: Mapped[list] = mapped_column(JSON, default=list)
    state: Mapped[str] = mapped_column(String(16), default='active')
    revision: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        UniqueConstraint('workspace_id', 'member_id', name='uq_org_assignment_member'),
        UniqueConstraint('workspace_id', 'agent_id', name='uq_org_assignment_agent'),
        CheckConstraint('(member_id IS NOT NULL AND agent_id IS NULL) OR '
                        '(member_id IS NULL AND agent_id IS NOT NULL)', name='ck_org_assignment_subject'),
        Index('ix_org_assignments_company_department', 'workspace_id', 'department_id'),
    )


class OrgReceipt(Base):
    __tablename__ = 'org_receipts'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    seq: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(48))
    payload: Mapped[dict] = mapped_column(JSON)
    digest: Mapped[str] = mapped_column(String(64))
    previous_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id', 'seq', name='uq_org_receipt_seq'),)


class WorkforceProject(Base):
    """Owner-reviewed agent/project allocation, never a tool or budget grant."""
    __tablename__ = 'workforce_projects'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    agent_id: Mapped[str] = mapped_column(ForeignKey('agents.id'), index=True)
    project_id: Mapped[str] = mapped_column(ForeignKey('projects.id'))
    state: Mapped[str] = mapped_column(String(16), default='active')
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('agent_id', 'project_id', name='uq_workforce_project'),
                      Index('ix_workforce_projects_company_agent_state', 'workspace_id', 'agent_id', 'state'))


class WorkforceSkill(Base):
    """Explicit versioned procedure allocation; skill/tool authority stays separate."""
    __tablename__ = 'workforce_skills'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    agent_id: Mapped[str] = mapped_column(ForeignKey('agents.id'), index=True)
    version_id: Mapped[str] = mapped_column(ForeignKey('skill_versions.id'))
    project_id: Mapped[str] = mapped_column(ForeignKey('projects.id'))
    state: Mapped[str] = mapped_column(String(16), default='active')
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('agent_id', 'version_id', name='uq_workforce_skill'),)


class WorkforceReceipt(Base):
    """Finite verifiable per-agent hash chain, independent of global audit logs."""
    __tablename__ = 'workforce_receipts'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    agent_id: Mapped[str] = mapped_column(ForeignKey('agents.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    seq: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(48))
    payload: Mapped[dict] = mapped_column(JSON)
    previous_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    digest: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('agent_id', 'seq', name='uq_workforce_receipt_seq'),)

# Milestone 36: human workforce has its own identity, never an AI Agent or a login.
# The immutable employee number and UUID are scoped to one company; a user
# account can be linked only after an owner reviews its existing membership.
class HumanEmployee(Base):
    __tablename__ = 'human_employees'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    employee_number: Mapped[int] = mapped_column(Integer)
    full_name: Mapped[str] = mapped_column(String(160))
    member_id: Mapped[str | None] = mapped_column(ForeignKey('memberships.id'), nullable=True)
    state: Mapped[str] = mapped_column(String(20), default='draft')
    revision: Mapped[int] = mapped_column(Integer, default=0)
    authority_cutoff: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    onboarded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    offboarded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    redacted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    receipt_sequence: Mapped[int] = mapped_column(Integer, default=0)
    receipt_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        UniqueConstraint('workspace_id', 'employee_number', name='uq_human_number_company'),
        UniqueConstraint('workspace_id', 'member_id', name='uq_human_member_company'),
        CheckConstraint('employee_number > 0', name='ck_human_employee_number'),
    )


class HumanTask(Base):
    __tablename__ = 'human_tasks'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    employee_id: Mapped[str] = mapped_column(ForeignKey('human_employees.id'), index=True)
    project_id: Mapped[str | None] = mapped_column(ForeignKey('projects.id'), nullable=True)
    created_by: Mapped[str] = mapped_column(ForeignKey('users.id'))
    title: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text, default='')
    state: Mapped[str] = mapped_column(String(20), default='assigned')
    revision: Mapped[int] = mapped_column(Integer, default=0)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (Index('ix_human_tasks_company_employee_state', 'workspace_id', 'employee_id', 'state'),)


class HumanReceipt(Base):
    __tablename__ = 'human_receipts'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    employee_id: Mapped[str] = mapped_column(ForeignKey('human_employees.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    sequence: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(48))
    payload: Mapped[dict] = mapped_column(JSON)
    previous_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    digest: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('employee_id', 'sequence', name='uq_human_receipt_sequence'),)


# Milestone 37: measurable, reviewable corporate objectives. Objectives do not
# confer company membership, employee authority, model access, or budgets.
class CorporateObjective(Base):
    __tablename__ = 'corporate_objectives'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    parent_id: Mapped[str | None] = mapped_column(ForeignKey('corporate_objectives.id'), nullable=True)
    scope: Mapped[str] = mapped_column(String(16))
    department_id: Mapped[str | None] = mapped_column(ForeignKey('org_departments.id'), nullable=True)
    project_id: Mapped[str | None] = mapped_column(ForeignKey('projects.id'), nullable=True)
    owner_member_id: Mapped[str | None] = mapped_column(ForeignKey('memberships.id'), nullable=True)
    owner_agent_id: Mapped[str | None] = mapped_column(ForeignKey('agents.id'), nullable=True)
    title: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(String(2000), default='')
    start_date: Mapped[str] = mapped_column(String(10))
    end_date: Mapped[str] = mapped_column(String(10))
    state: Mapped[str] = mapped_column(String(20), default='draft')
    revision: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (CheckConstraint("scope IN ('company','department','project')", name='ck_objective_scope'),
        CheckConstraint('(owner_member_id IS NOT NULL AND owner_agent_id IS NULL) OR '
                        '(owner_member_id IS NULL AND owner_agent_id IS NOT NULL)', name='ck_objective_owner'),
        Index('ix_corporate_objective_parent', 'workspace_id', 'parent_id'))


class ObjectiveKeyResult(Base):
    __tablename__ = 'objective_key_results'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    objective_id: Mapped[str] = mapped_column(ForeignKey('corporate_objectives.id'), index=True)
    name: Mapped[str] = mapped_column(String(160))
    source: Mapped[str] = mapped_column(String(32))
    filter_project_id: Mapped[str | None] = mapped_column(ForeignKey('projects.id'), nullable=True)
    unit: Mapped[str] = mapped_column(String(32))
    baseline_milli: Mapped[int] = mapped_column(BigInteger)
    target_milli: Mapped[int] = mapped_column(BigInteger)
    weight: Mapped[int] = mapped_column(Integer, default=1)
    freshness_days: Mapped[int] = mapped_column(Integer, default=30)
    state: Mapped[str] = mapped_column(String(20), default='active')
    revision: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (Index('ix_objective_kr_company_objective','workspace_id','objective_id'),
        CheckConstraint('weight BETWEEN 1 AND 100', name='ck_okr_weight'),
        CheckConstraint('freshness_days BETWEEN 1 AND 365', name='ck_okr_freshness'))


class ObjectiveEvidence(Base):
    __tablename__ = 'objective_evidence'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    key_result_id: Mapped[str] = mapped_column(ForeignKey('objective_key_results.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    source_kind: Mapped[str] = mapped_column(String(24))
    source_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    note: Mapped[str] = mapped_column(String(600))
    value_milli: Mapped[int] = mapped_column(BigInteger)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    state: Mapped[str] = mapped_column(String(16), default='active')
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    retracted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (Index('ix_objective_evidence_company_result', 'workspace_id', 'key_result_id'),)


class ObjectiveSnapshot(Base):
    __tablename__ = 'objective_snapshots'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    key_result_id: Mapped[str] = mapped_column(ForeignKey('objective_key_results.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    source_digest: Mapped[str] = mapped_column(String(64))
    value_milli: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    progress_bps: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quality: Mapped[str] = mapped_column(String(20))
    provenance: Mapped[dict] = mapped_column(JSON)
    calculated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (Index('ix_objective_snapshot_company_result', 'workspace_id', 'key_result_id'),)


class ObjectiveMilestone(Base):
    __tablename__ = 'objective_milestones'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    objective_id: Mapped[str] = mapped_column(ForeignKey('corporate_objectives.id'), index=True)
    title: Mapped[str] = mapped_column(String(160))
    due_date: Mapped[str] = mapped_column(String(10))
    state: Mapped[str] = mapped_column(String(16), default='planned')
    revision: Mapped[int] = mapped_column(Integer, default=0)
    evidence_kind: Mapped[str | None] = mapped_column(String(24), nullable=True)
    evidence_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    evidence_note: Mapped[str | None] = mapped_column(String(600), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ObjectiveReceipt(Base):
    __tablename__ = 'objective_receipts'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    seq: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(48))
    payload: Mapped[dict] = mapped_column(JSON)
    previous_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    digest: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id', 'seq', name='uq_objective_receipt_seq'),)


# Milestone 38: portfolio planning does not replace canonical Project, Run, ledger,
# company membership, or the execution/approval engines. All decisions are
# reviewable and carry workspace-scoped revision and audit provenance.
class PortfolioProjectPlan(Base):
    __tablename__ = 'portfolio_project_plans'
    project_id: Mapped[str] = mapped_column(ForeignKey('projects.id'), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    objective_id: Mapped[str | None] = mapped_column(ForeignKey('corporate_objectives.id'), nullable=True)
    department_id: Mapped[str | None] = mapped_column(ForeignKey('org_departments.id'), nullable=True)
    owner_member_id: Mapped[str | None] = mapped_column(ForeignKey('memberships.id'), nullable=True)
    owner_agent_id: Mapped[str | None] = mapped_column(ForeignKey('agents.id'), nullable=True)
    priority: Mapped[int] = mapped_column(Integer, default=3)
    state: Mapped[str] = mapped_column(String(20), default='planned')
    start_date: Mapped[str] = mapped_column(String(10))
    due_date: Mapped[str] = mapped_column(String(10))
    revision: Mapped[int] = mapped_column(Integer, default=0)
    review_note: Mapped[str] = mapped_column(String(600), default='')
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (CheckConstraint('priority BETWEEN 1 AND 5', name='ck_portfolio_priority'),
        CheckConstraint('(owner_member_id IS NULL) != (owner_agent_id IS NULL)', name='ck_portfolio_owner'))


class PortfolioMilestone(Base):
    __tablename__ = 'portfolio_milestones'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    project_id: Mapped[str] = mapped_column(ForeignKey('projects.id'), index=True)
    title: Mapped[str] = mapped_column(String(160))
    due_date: Mapped[str] = mapped_column(String(10))
    state: Mapped[str] = mapped_column(String(20), default='planned')
    revision: Mapped[int] = mapped_column(Integer, default=0)
    evidence_kind: Mapped[str | None] = mapped_column(String(24), nullable=True)
    evidence_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    evidence_note: Mapped[str | None] = mapped_column(String(600), nullable=True)
    evidence_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (Index('ix_portfolio_milestone_project_state','workspace_id','project_id','state'),)


class PortfolioDependency(Base):
    __tablename__ = 'portfolio_dependencies'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    dependent_kind: Mapped[str] = mapped_column(String(12))
    dependent_id: Mapped[str] = mapped_column(String(36))
    prerequisite_kind: Mapped[str] = mapped_column(String(12))
    prerequisite_id: Mapped[str] = mapped_column(String(36))
    created_by: Mapped[str] = mapped_column(ForeignKey('users.id'))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id','dependent_kind','dependent_id',
        'prerequisite_kind','prerequisite_id',name='uq_portfolio_dependency'),)


class PortfolioAllocation(Base):
    __tablename__ = 'portfolio_allocations'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    project_id: Mapped[str] = mapped_column(ForeignKey('projects.id'), index=True)
    member_id: Mapped[str | None] = mapped_column(ForeignKey('memberships.id'), nullable=True)
    agent_id: Mapped[str | None] = mapped_column(ForeignKey('agents.id'), nullable=True)
    start_date: Mapped[str] = mapped_column(String(10))
    end_date: Mapped[str] = mapped_column(String(10))
    capacity_pct: Mapped[int] = mapped_column(Integer)
    state: Mapped[str] = mapped_column(String(16), default='active')
    revision: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (CheckConstraint('capacity_pct BETWEEN 1 AND 100', name='ck_portfolio_allocation_percent'),
        CheckConstraint('(member_id IS NULL) != (agent_id IS NULL)', name='ck_portfolio_allocation_subject'),)


class PortfolioRisk(Base):
    __tablename__ = 'portfolio_risks'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    project_id: Mapped[str] = mapped_column(ForeignKey('projects.id'), index=True)
    title: Mapped[str] = mapped_column(String(160))
    severity: Mapped[str] = mapped_column(String(12))
    state: Mapped[str] = mapped_column(String(20), default='open')
    note: Mapped[str] = mapped_column(String(600))
    resolution: Mapped[str | None] = mapped_column(String(600), nullable=True)
    revision: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class PortfolioProposal(Base):
    __tablename__ = 'portfolio_proposals'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    project_id: Mapped[str] = mapped_column(ForeignKey('projects.id'), index=True)
    kind: Mapped[str] = mapped_column(String(32))
    target_id: Mapped[str] = mapped_column(String(36))
    proposed: Mapped[dict] = mapped_column(JSON)
    rationale: Mapped[str] = mapped_column(String(600))
    evidence_hash: Mapped[str] = mapped_column(String(64))
    expected_revision: Mapped[int] = mapped_column(Integer)
    state: Mapped[str] = mapped_column(String(20), default='proposed')
    revision: Mapped[int] = mapped_column(Integer, default=0)
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PortfolioReceipt(Base):
    __tablename__ = 'portfolio_receipts'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    seq: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(48))
    payload: Mapped[dict] = mapped_column(JSON)
    previous_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    digest: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id','seq',name='uq_portfolio_receipt_seq'),)


# Milestone 39 — Intelligence observations and decisions only. Canonical personnel,
# allocation, model, task and financial tables remain the sole authorities.
class WorkforceCapacity(Base):
    __tablename__ = 'workforce_capacities'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    subject_kind: Mapped[str] = mapped_column(String(12))
    subject_id: Mapped[str] = mapped_column(String(36))
    start_date: Mapped[str] = mapped_column(String(10))
    end_date: Mapped[str] = mapped_column(String(10))
    weekly_minutes: Mapped[int] = mapped_column(Integer)
    state: Mapped[str] = mapped_column(String(16), default='active')
    revision: Mapped[int] = mapped_column(Integer, default=0)
    created_by: Mapped[str] = mapped_column(ForeignKey('users.id'))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (CheckConstraint('weekly_minutes BETWEEN 60 AND 10080',name='ck_workforce_weekly_capacity'),)


class WorkforceWorklog(Base):
    __tablename__ = 'workforce_worklogs'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    employee_id: Mapped[str] = mapped_column(ForeignKey('human_employees.id'), index=True)
    task_id: Mapped[str] = mapped_column(ForeignKey('human_tasks.id'))
    project_id: Mapped[str] = mapped_column(ForeignKey('projects.id'))
    work_date: Mapped[str] = mapped_column(String(10))
    minutes: Mapped[int] = mapped_column(Integer)
    source_digest: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(16), default='accepted')
    revision: Mapped[int] = mapped_column(Integer, default=0)
    created_by: Mapped[str] = mapped_column(ForeignKey('users.id'))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (CheckConstraint('minutes BETWEEN 1 AND 1440',name='ck_workforce_worklog_minutes'),)


class WorkforceOutputReview(Base):
    __tablename__ = 'workforce_output_reviews'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    source_kind: Mapped[str] = mapped_column(String(16))
    source_id: Mapped[str] = mapped_column(String(36))
    project_id: Mapped[str | None] = mapped_column(ForeignKey('projects.id'), nullable=True)
    quality: Mapped[str] = mapped_column(String(16))
    source_digest: Mapped[str] = mapped_column(String(64))
    revision: Mapped[int] = mapped_column(Integer, default=0)
    reviewed_by: Mapped[str] = mapped_column(ForeignKey('users.id'))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id','source_kind','source_id',name='uq_workforce_source_review'),)


class WorkforceAllocationProposal(Base):
    __tablename__ = 'workforce_allocation_proposals'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    allocation_id: Mapped[str] = mapped_column(ForeignKey('portfolio_allocations.id'))
    proposed_percent: Mapped[int] = mapped_column(Integer)
    expected_revision: Mapped[int] = mapped_column(Integer)
    snapshot_digest: Mapped[str] = mapped_column(String(64))
    start_date: Mapped[str] = mapped_column(String(10))
    end_date: Mapped[str] = mapped_column(String(10))
    state: Mapped[str] = mapped_column(String(16), default='proposed')
    revision: Mapped[int] = mapped_column(Integer, default=0)
    created_by: Mapped[str] = mapped_column(ForeignKey('users.id'))
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (CheckConstraint('proposed_percent BETWEEN 0 AND 100',name='ck_workforce_proposed_percent'),)


class WorkforceIntelligenceReceipt(Base):
    __tablename__ = 'workforce_intelligence_receipts'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    seq: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(48))
    payload: Mapped[dict] = mapped_column(JSON)
    previous_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    digest: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id','seq',name='uq_workforce_intelligence_receipt_seq'),)

# Milestone 40 — Corporate books are not the canonical model token/spend ledger.
# Amounts use exact currency minor units, never float-derived USD microcharges.
class FinanceCostCenter(Base):
    __tablename__ = 'finance_cost_centers'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    code: Mapped[str] = mapped_column(String(24))
    name: Mapped[str] = mapped_column(String(120))
    currency: Mapped[str] = mapped_column(String(3))
    owner_member_id: Mapped[str] = mapped_column(ForeignKey('memberships.id'))
    state: Mapped[str] = mapped_column(String(16), default='active')
    revision: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id','code',name='uq_finance_center_code'),)


class FinanceCategory(Base):
    __tablename__ = 'finance_categories'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    code: Mapped[str] = mapped_column(String(24))
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(12))
    state: Mapped[str] = mapped_column(String(16), default='active')
    revision: Mapped[int] = mapped_column(Integer, default=0)
    __table_args__ = (UniqueConstraint('workspace_id','code',name='uq_finance_category_code'),)


class FinanceBudget(Base):
    __tablename__ = 'finance_budgets'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    cost_center_id: Mapped[str] = mapped_column(ForeignKey('finance_cost_centers.id'), index=True)
    period: Mapped[str] = mapped_column(String(7))
    currency: Mapped[str] = mapped_column(String(3))
    limit_minor: Mapped[int] = mapped_column(BigInteger)
    held_minor: Mapped[int] = mapped_column(BigInteger, default=0)
    committed_minor: Mapped[int] = mapped_column(BigInteger, default=0)
    posted_minor: Mapped[int] = mapped_column(BigInteger, default=0)
    revision: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        UniqueConstraint('cost_center_id','period',name='uq_finance_center_period'),
        CheckConstraint('limit_minor >= 0 AND held_minor >= 0 AND committed_minor >= 0 AND posted_minor >= 0 AND held_minor + committed_minor + posted_minor <= limit_minor',name='ck_finance_budget_conservation'),
    )


class FinanceEntry(Base):
    __tablename__ = 'finance_entries'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    cost_center_id: Mapped[str] = mapped_column(ForeignKey('finance_cost_centers.id'))
    category_id: Mapped[str] = mapped_column(ForeignKey('finance_categories.id'))
    budget_id: Mapped[str | None] = mapped_column(ForeignKey('finance_budgets.id'), nullable=True)
    project_id: Mapped[str | None] = mapped_column(ForeignKey('projects.id'), nullable=True)
    kind: Mapped[str] = mapped_column(String(12))
    currency: Mapped[str] = mapped_column(String(3))
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    incurred_on: Mapped[str] = mapped_column(String(10))
    description: Mapped[str] = mapped_column(String(500))
    source_artifact_id: Mapped[str] = mapped_column(ForeignKey('stored_artifacts.id'))
    source_sha256: Mapped[str] = mapped_column(String(64))
    source_row_digest: Mapped[str] = mapped_column(String(64))
    entry_digest: Mapped[str] = mapped_column(String(64))
    source_system: Mapped[str] = mapped_column(String(24))
    external_ref: Mapped[str] = mapped_column(String(120))
    state: Mapped[str] = mapped_column(String(16), default='draft')
    revision: Mapped[int] = mapped_column(Integer, default=0)
    created_by: Mapped[str] = mapped_column(ForeignKey('users.id'))
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    reconciled_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reconciled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (
        UniqueConstraint('workspace_id','source_system','external_ref',name='uq_finance_entry_source_ref'),
        CheckConstraint('amount_minor > 0 AND amount_minor <= 1000000000000',name='ck_finance_entry_amount'),
    )


class FinanceImportBatch(Base):
    __tablename__ = 'finance_import_batches'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    source_system: Mapped[str] = mapped_column(String(24))
    batch_key: Mapped[str] = mapped_column(String(120))
    source_artifact_id: Mapped[str] = mapped_column(ForeignKey('stored_artifacts.id'))
    source_sha256: Mapped[str] = mapped_column(String(64))
    preview_digest: Mapped[str] = mapped_column(String(64))
    rows_imported: Mapped[int] = mapped_column(Integer)
    created_by: Mapped[str] = mapped_column(ForeignKey('users.id'))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id','source_system','batch_key',name='uq_finance_import_batch'),)


class FinanceReceipt(Base):
    __tablename__ = 'finance_receipts'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    seq: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(48))
    payload: Mapped[dict] = mapped_column(JSON)
    previous_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    digest: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id','seq',name='uq_finance_receipt_seq'),)
# Milestone 41 — owner-reviewed executive alternatives and canonical execution links.
# Plans do not grant any authority, hold budgets or assert business outcomes.
class ExecutiveCycle(Base):
    __tablename__ = 'executive_cycles'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    objective_id: Mapped[str] = mapped_column(ForeignKey('corporate_objectives.id'))
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str] = mapped_column(String(120))
    mandate: Mapped[dict] = mapped_column(JSON)
    mandate_digest: Mapped[str] = mapped_column(String(64))
    observed: Mapped[dict] = mapped_column(JSON, default=dict)
    source_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    options: Mapped[list] = mapped_column(JSON, default=list)
    selected_option: Mapped[str | None] = mapped_column(String(20), nullable=True)
    state: Mapped[str] = mapped_column(String(24), default='draft')
    revision: Mapped[int] = mapped_column(Integer, default=0)
    wave: Mapped[int] = mapped_column(Integer, default=0)
    previous_cycle_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id', 'request_key', name='uq_executive_request'),)


class ExecutiveDelegation(Base):
    __tablename__ = 'executive_delegations'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    cycle_id: Mapped[str] = mapped_column(ForeignKey('executive_cycles.id'), index=True)
    project_id: Mapped[str] = mapped_column(ForeignKey('projects.id'))
    wave: Mapped[int] = mapped_column(Integer)
    execution_id: Mapped[str] = mapped_column(ForeignKey('agent_executions.id'), unique=True)
    request_key: Mapped[str] = mapped_column(String(128))
    source_digest: Mapped[str] = mapped_column(String(64))
    template_digest: Mapped[str] = mapped_column(String(64))
    template_payload: Mapped[dict] = mapped_column(JSON, default=dict)
    state: Mapped[str] = mapped_column(String(20), default='admitted')
    result_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    revision: Mapped[int] = mapped_column(Integer, default=0)
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (UniqueConstraint('cycle_id','wave','project_id',name='uq_executive_wave_project'),
        UniqueConstraint('workspace_id','request_key',name='uq_executive_delegation_key'))


class ExecutiveReceipt(Base):
    __tablename__ = 'executive_receipts'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    seq: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(48))
    payload: Mapped[dict] = mapped_column(JSON)
    previous_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    digest: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id','seq',name='uq_executive_receipt_seq'),)

# Milestone 42: conditional corporate strategy, never a new execution authority.
class StrategyCycle(Base):
    __tablename__ = 'strategy_cycles'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str] = mapped_column(String(120))
    brief: Mapped[dict] = mapped_column(JSON)
    brief_digest: Mapped[str] = mapped_column(String(64))
    observed: Mapped[dict] = mapped_column(JSON, default=dict)
    source_digest: Mapped[str] = mapped_column(String(64))
    alternatives: Mapped[list] = mapped_column(JSON, default=list)
    selected_option: Mapped[str | None] = mapped_column(String(24), nullable=True)
    state: Mapped[str] = mapped_column(String(20), default='draft')
    revision: Mapped[int] = mapped_column(Integer, default=0)
    wave: Mapped[int] = mapped_column(Integer, default=0)
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id', 'request_key', name='uq_strategy_request'),)


class StrategyProposal(Base):
    __tablename__ = 'strategy_proposals'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    cycle_id: Mapped[str] = mapped_column(ForeignKey('strategy_cycles.id'), index=True)
    project_id: Mapped[str] = mapped_column(ForeignKey('projects.id'))
    wave: Mapped[int] = mapped_column(Integer)
    expected_plan_revision: Mapped[int] = mapped_column(Integer)
    proposed_priority: Mapped[int] = mapped_column(Integer)
    proposal_digest: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(20), default='proposed')
    actual_plan_revision: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('cycle_id','wave','project_id',name='uq_strategy_wave_project'),
        CheckConstraint('proposed_priority BETWEEN 1 AND 5', name='ck_strategy_proposed_priority'))


class StrategyFollowup(Base):
    __tablename__ = 'strategy_followups'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    cycle_id: Mapped[str] = mapped_column(ForeignKey('strategy_cycles.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    wave: Mapped[int] = mapped_column(Integer)
    source_digest: Mapped[str] = mapped_column(String(64))
    observation: Mapped[dict] = mapped_column(JSON)
    observation_digest: Mapped[str] = mapped_column(String(64))
    comparison: Mapped[dict] = mapped_column(JSON)
    decision: Mapped[str] = mapped_column(String(24))
    note: Mapped[str] = mapped_column(String(600))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class StrategyReceipt(Base):
    __tablename__ = 'strategy_receipts'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    seq: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(48))
    payload: Mapped[dict] = mapped_column(JSON)
    previous_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    digest: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id','seq',name='uq_strategy_receipt_seq'),)


# Milestone 43: opportunity hypotheses and manually reviewed validation studies.
# Neither an owner review nor a completed study authorizes external actions or
# independently validates market demand. Experiment ceilings are not reservations.
class OpportunityCase(Base):
    __tablename__ = 'opportunity_cases'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str] = mapped_column(String(120))
    brief: Mapped[dict] = mapped_column(JSON)
    brief_digest: Mapped[str] = mapped_column(String(64))
    observed: Mapped[dict] = mapped_column(JSON)
    source_digest: Mapped[str] = mapped_column(String(64))
    options: Mapped[list] = mapped_column(JSON)
    state: Mapped[str] = mapped_column(String(24), default='draft')
    selected_option: Mapped[str | None] = mapped_column(String(24), nullable=True)
    wave: Mapped[int] = mapped_column(Integer, default=0)
    revision: Mapped[int] = mapped_column(Integer, default=0)
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id','request_key',name='uq_opportunity_request'),)


class OpportunityExperiment(Base):
    __tablename__ = 'opportunity_experiments'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    case_id: Mapped[str] = mapped_column(ForeignKey('opportunity_cases.id'), index=True)
    wave: Mapped[int] = mapped_column(Integer)
    option_id: Mapped[str] = mapped_column(String(24))
    option_digest: Mapped[str] = mapped_column(String(64))
    plan: Mapped[dict] = mapped_column(JSON)
    plan_digest: Mapped[str] = mapped_column(String(64))
    baseline: Mapped[dict] = mapped_column(JSON)
    baseline_digest: Mapped[str] = mapped_column(String(64))
    anchor_digest: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(24), default='authorized')
    reviewed_by: Mapped[str] = mapped_column(ForeignKey('users.id'))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('case_id','wave',name='uq_opportunity_wave_experiment'),)


class OpportunityOutcome(Base):
    __tablename__ = 'opportunity_outcomes'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    case_id: Mapped[str] = mapped_column(ForeignKey('opportunity_cases.id'), index=True)
    experiment_id: Mapped[str] = mapped_column(ForeignKey('opportunity_experiments.id'), unique=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    report: Mapped[dict] = mapped_column(JSON)
    report_digest: Mapped[str] = mapped_column(String(64))
    observation: Mapped[dict] = mapped_column(JSON)
    observation_digest: Mapped[str] = mapped_column(String(64))
    comparison: Mapped[dict] = mapped_column(JSON)
    comparison_digest: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class OpportunityReceipt(Base):
    __tablename__ = 'opportunity_receipts'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    seq: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(48))
    payload: Mapped[dict] = mapped_column(JSON)
    previous_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    digest: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id','seq',name='uq_opportunity_receipt_seq'),)

# Milestone 44: owner-reviewed source-backed market intelligence. No separate crawler,
# scheduler, model spend ledger, customer-contact authority or external truth claim.
class MarketSubject(Base):
    __tablename__='market_subjects'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str]=mapped_column(ForeignKey('workspaces.id'),index=True)
    actor_id: Mapped[str]=mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str]=mapped_column(String(120))
    kind: Mapped[str]=mapped_column(String(20))
    name: Mapped[str]=mapped_column(String(160))
    market: Mapped[str]=mapped_column(String(200))
    geography: Mapped[str]=mapped_column(String(100))
    description: Mapped[str]=mapped_column(Text)
    spec_digest: Mapped[str]=mapped_column(String(64))
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    __table_args__=(UniqueConstraint('workspace_id','request_key',name='uq_market_subject_key'),)


class MarketMonitor(Base):
    __tablename__='market_monitors'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str]=mapped_column(ForeignKey('workspaces.id'),index=True)
    subject_id: Mapped[str]=mapped_column(ForeignKey('market_subjects.id'),index=True)
    actor_id: Mapped[str]=mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str]=mapped_column(String(120))
    spec: Mapped[dict]=mapped_column(JSON)
    spec_digest: Mapped[str]=mapped_column(String(64))
    state: Mapped[str]=mapped_column(String(20),default='draft')
    revision: Mapped[int]=mapped_column(Integer,default=0)
    reviewed_by: Mapped[str|None]=mapped_column(ForeignKey('users.id'),nullable=True)
    reviewed_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    updated_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    __table_args__=(UniqueConstraint('workspace_id','request_key',name='uq_market_monitor_key'),)


class MarketObservation(Base):
    __tablename__='market_observations'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str]=mapped_column(ForeignKey('workspaces.id'),index=True)
    monitor_id: Mapped[str]=mapped_column(ForeignKey('market_monitors.id'),index=True)
    research_request_id: Mapped[str]=mapped_column(ForeignKey('research_requests.id'))
    actor_id: Mapped[str]=mapped_column(ForeignKey('users.id'))
    period: Mapped[str]=mapped_column(String(10))
    metric_milli: Mapped[int]=mapped_column(BigInteger)
    sample_size: Mapped[int|None]=mapped_column(Integer,nullable=True)
    evidence: Mapped[dict]=mapped_column(JSON)
    evidence_digest: Mapped[str]=mapped_column(String(64))
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    __table_args__=(UniqueConstraint('monitor_id','research_request_id',name='uq_market_capture_per_monitor'),)


class MarketSelection(Base):
    __tablename__='market_selections'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str]=mapped_column(ForeignKey('workspaces.id'),index=True)
    monitor_id: Mapped[str]=mapped_column(ForeignKey('market_monitors.id'),index=True)
    observation_id: Mapped[str]=mapped_column(ForeignKey('market_observations.id'))
    actor_id: Mapped[str]=mapped_column(ForeignKey('users.id'))
    period: Mapped[str]=mapped_column(String(10))
    candidates_digest: Mapped[str]=mapped_column(String(64))
    reason: Mapped[str]=mapped_column(Text)
    decision_digest: Mapped[str]=mapped_column(String(64))
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)


class MarketReport(Base):
    __tablename__='market_reports'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str]=mapped_column(ForeignKey('workspaces.id'),index=True)
    monitor_id: Mapped[str]=mapped_column(ForeignKey('market_monitors.id'),index=True)
    actor_id: Mapped[str]=mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str]=mapped_column(String(120))
    report: Mapped[dict]=mapped_column(JSON)
    report_digest: Mapped[str]=mapped_column(String(64))
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    __table_args__=(UniqueConstraint('monitor_id','request_key',name='uq_market_report_key'),)


class MarketReceipt(Base):
    __tablename__='market_receipts'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str]=mapped_column(ForeignKey('workspaces.id'),index=True)
    actor_id: Mapped[str]=mapped_column(ForeignKey('users.id'))
    seq: Mapped[int]=mapped_column(Integer)
    kind: Mapped[str]=mapped_column(String(48))
    payload: Mapped[dict]=mapped_column(JSON)
    previous_digest: Mapped[str|None]=mapped_column(String(64),nullable=True)
    digest: Mapped[str]=mapped_column(String(64))
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    __table_args__=(UniqueConstraint('workspace_id','seq',name='uq_market_receipt_sequence'),)

# Milestone 45 — Corporate financial intelligence is advisory only. No payment or
# canonical model-spend settlement authority is granted by these records.
class FinancialAnalysis(Base):
    __tablename__ = 'financial_analyses'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str] = mapped_column(String(120))
    spec: Mapped[dict] = mapped_column(JSON)
    spec_digest: Mapped[str] = mapped_column(String(64))
    snapshot: Mapped[dict] = mapped_column(JSON)
    snapshot_digest: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(20), default='draft')
    revision: Mapped[int] = mapped_column(Integer, default=0)
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id','request_key',name='uq_finintel_analysis_key'),)


class FinancialScenario(Base):
    __tablename__ = 'financial_scenarios'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    analysis_id: Mapped[str] = mapped_column(ForeignKey('financial_analyses.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str] = mapped_column(String(120))
    assumptions: Mapped[dict] = mapped_column(JSON)
    forecast: Mapped[dict] = mapped_column(JSON)
    forecast_digest: Mapped[str] = mapped_column(String(64))
    basis_digest: Mapped[str] = mapped_column(String(64))
    selected_option: Mapped[str | None] = mapped_column(String(24), nullable=True)
    state: Mapped[str] = mapped_column(String(20), default='draft')
    revision: Mapped[int] = mapped_column(Integer, default=0)
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('analysis_id','request_key',name='uq_finintel_scenario_key'),)


class FinancialProposal(Base):
    __tablename__ = 'financial_proposals'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    scenario_id: Mapped[str] = mapped_column(ForeignKey('financial_scenarios.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str] = mapped_column(String(120))
    budget_id: Mapped[str] = mapped_column(ForeignKey('finance_budgets.id'))
    proposed_minor: Mapped[int] = mapped_column(BigInteger)
    reason: Mapped[str] = mapped_column(String(700))
    source_digest: Mapped[str] = mapped_column(String(64))
    budget_digest: Mapped[str] = mapped_column(String(64))
    proposal_digest: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(20), default='draft')
    revision: Mapped[int] = mapped_column(Integer, default=0)
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        UniqueConstraint('scenario_id','request_key',name='uq_finintel_proposal_key'),
        CheckConstraint('proposed_minor > 0 AND proposed_minor <= 1000000000000',name='ck_finintel_proposal_amount'),
    )


class FinancialIntelligenceReceipt(Base):
    __tablename__ = 'financial_intelligence_receipts'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    seq: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(48))
    payload: Mapped[dict] = mapped_column(JSON)
    previous_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    digest: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id','seq',name='uq_finintel_receipt_sequence'),)


# Milestone 46 Business Intelligence: immutable, company-specific KPI catalog and
# read-only, evidence-bound query snapshots. No external actions or spend rights.
class BIDataset(Base):
    __tablename__ = 'bi_datasets'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str] = mapped_column(String(120))
    spec: Mapped[dict] = mapped_column(JSON)
    spec_digest: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id', 'request_key', name='uq_bi_dataset_request'),)


class BIKPI(Base):
    __tablename__ = 'bi_kpis'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    dataset_id: Mapped[str] = mapped_column(ForeignKey('bi_datasets.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str] = mapped_column(String(120))
    spec: Mapped[dict] = mapped_column(JSON)
    spec_digest: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id', 'request_key', name='uq_bi_kpi_request'),)


class BIPipelineRun(Base):
    __tablename__ = 'bi_pipeline_runs'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str] = mapped_column(String(120))
    spec: Mapped[dict] = mapped_column(JSON)
    spec_digest: Mapped[str] = mapped_column(String(64))
    result: Mapped[dict] = mapped_column(JSON)
    result_digest: Mapped[str] = mapped_column(String(64))
    source_digest: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(20), default='draft')
    revision: Mapped[int] = mapped_column(Integer, default=0)
    check_count: Mapped[int] = mapped_column(Integer, default=1)
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id', 'request_key', name='uq_bi_pipeline_request'),
        CheckConstraint('check_count BETWEEN 1 AND 3', name='ck_bi_pipeline_bound'))


class BIReceipt(Base):
    __tablename__ = 'bi_receipts'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    seq: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(48))
    payload: Mapped[dict] = mapped_column(JSON)
    previous_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    digest: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id', 'seq', name='uq_bi_receipt_sequence'),)


# Milestone 47 — owner-scoped, advisory risk monitoring. No execution, budget
# or spend permissions are granted by these independent assessment records.
class RiskCase(Base):
    __tablename__ = 'risk_cases'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str] = mapped_column(String(120))
    spec: Mapped[dict] = mapped_column(JSON)
    spec_digest: Mapped[str] = mapped_column(String(64))
    original_evidence: Mapped[dict] = mapped_column(JSON)
    original_digest: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(20), default='draft')
    revision: Mapped[int] = mapped_column(Integer, default=0)
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id', 'request_key', name='uq_risk_case_request'),)


class RiskScenario(Base):
    __tablename__ = 'risk_scenarios'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    case_id: Mapped[str] = mapped_column(ForeignKey('risk_cases.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str] = mapped_column(String(120))
    assumptions: Mapped[dict] = mapped_column(JSON)
    assessment: Mapped[dict] = mapped_column(JSON)
    assessment_digest: Mapped[str] = mapped_column(String(64))
    basis_digest: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(20), default='draft')
    revision: Mapped[int] = mapped_column(Integer, default=0)
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('case_id', 'request_key', name='uq_risk_scenario_request'),)


class RiskMitigation(Base):
    __tablename__ = 'risk_mitigations'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    case_id: Mapped[str] = mapped_column(ForeignKey('risk_cases.id'), index=True)
    scenario_id: Mapped[str] = mapped_column(ForeignKey('risk_scenarios.id'))
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str] = mapped_column(String(120))
    plan: Mapped[dict] = mapped_column(JSON)
    plan_digest: Mapped[str] = mapped_column(String(64))
    basis_digest: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(20), default='proposed')
    revision: Mapped[int] = mapped_column(Integer, default=0)
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('case_id', 'request_key', name='uq_risk_mitigation_request'),)


class RiskWarning(Base):
    __tablename__ = 'risk_warnings'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    case_id: Mapped[str] = mapped_column(ForeignKey('risk_cases.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str] = mapped_column(String(120))
    observation: Mapped[dict] = mapped_column(JSON)
    observation_digest: Mapped[str] = mapped_column(String(64))
    source_digest: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(20), default='open')
    revision: Mapped[int] = mapped_column(Integer, default=0)
    acknowledged_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    acknowledgement: Mapped[str | None] = mapped_column(String(700), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('case_id', 'request_key', name='uq_risk_warning_request'),)


class RiskReceipt(Base):
    __tablename__ = 'risk_receipts'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    seq: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(48))
    payload: Mapped[dict] = mapped_column(JSON)
    previous_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    digest: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id', 'seq', name='uq_risk_receipt_seq'),)


# Milestone 48 — Product and Innovation. All actions are owner-reviewed internal
# records; none grants deployment, external outreach or model-spend authority.
class ProductInitiative(Base):
    __tablename__='product_initiatives'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str]=mapped_column(ForeignKey('workspaces.id'),index=True)
    project_id: Mapped[str]=mapped_column(ForeignKey('projects.id'),index=True)
    actor_id: Mapped[str]=mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str]=mapped_column(String(120))
    spec: Mapped[dict]=mapped_column(JSON)
    spec_digest: Mapped[str]=mapped_column(String(64))
    source_digest: Mapped[str]=mapped_column(String(64))
    state: Mapped[str]=mapped_column(String(20),default='draft')
    revision: Mapped[int]=mapped_column(Integer,default=0)
    reviewed_by: Mapped[str|None]=mapped_column(ForeignKey('users.id'),nullable=True)
    reviewed_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    __table_args__=(UniqueConstraint('workspace_id','request_key',name='uq_product_initiative_key'),)


class ProductRequirement(Base):
    __tablename__='product_requirements'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str]=mapped_column(ForeignKey('workspaces.id'),index=True)
    initiative_id: Mapped[str]=mapped_column(ForeignKey('product_initiatives.id'),index=True)
    actor_id: Mapped[str]=mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str]=mapped_column(String(120))
    spec: Mapped[dict]=mapped_column(JSON)
    spec_digest: Mapped[str]=mapped_column(String(64))
    score: Mapped[int]=mapped_column(Integer)
    state: Mapped[str]=mapped_column(String(20),default='draft')
    revision: Mapped[int]=mapped_column(Integer,default=0)
    reviewed_by: Mapped[str|None]=mapped_column(ForeignKey('users.id'),nullable=True)
    reviewed_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    __table_args__=(UniqueConstraint('initiative_id','request_key',name='uq_product_requirement_key'),)


class ProductRoadmapItem(Base):
    __tablename__='product_roadmap_items'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str]=mapped_column(ForeignKey('workspaces.id'),index=True)
    initiative_id: Mapped[str]=mapped_column(ForeignKey('product_initiatives.id'),index=True)
    actor_id: Mapped[str]=mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str]=mapped_column(String(120))
    spec: Mapped[dict]=mapped_column(JSON)
    spec_digest: Mapped[str]=mapped_column(String(64))
    state: Mapped[str]=mapped_column(String(20),default='draft')
    revision: Mapped[int]=mapped_column(Integer,default=0)
    review_note: Mapped[str|None]=mapped_column(String(700),nullable=True)
    reviewed_by: Mapped[str|None]=mapped_column(ForeignKey('users.id'),nullable=True)
    reviewed_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    __table_args__=(UniqueConstraint('initiative_id','request_key',name='uq_product_roadmap_key'),)


class ProductExperiment(Base):
    __tablename__='product_experiments'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str]=mapped_column(ForeignKey('workspaces.id'),index=True)
    initiative_id: Mapped[str]=mapped_column(ForeignKey('product_initiatives.id'),index=True)
    actor_id: Mapped[str]=mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str]=mapped_column(String(120))
    plan: Mapped[dict]=mapped_column(JSON)
    plan_digest: Mapped[str]=mapped_column(String(64))
    state: Mapped[str]=mapped_column(String(20),default='draft')
    revision: Mapped[int]=mapped_column(Integer,default=0)
    outcome: Mapped[dict|None]=mapped_column(JSON,nullable=True)
    outcome_digest: Mapped[str|None]=mapped_column(String(64),nullable=True)
    reviewed_by: Mapped[str|None]=mapped_column(ForeignKey('users.id'),nullable=True)
    reviewed_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    __table_args__=(UniqueConstraint('initiative_id','request_key',name='uq_product_experiment_key'),)


class ProductFeedback(Base):
    __tablename__='product_feedback'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str]=mapped_column(ForeignKey('workspaces.id'),index=True)
    initiative_id: Mapped[str]=mapped_column(ForeignKey('product_initiatives.id'),index=True)
    actor_id: Mapped[str]=mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str]=mapped_column(String(120))
    report: Mapped[dict]=mapped_column(JSON)
    report_digest: Mapped[str]=mapped_column(String(64))
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    __table_args__=(UniqueConstraint('initiative_id','request_key',name='uq_product_feedback_key'),)


class ProductAcceptance(Base):
    __tablename__='product_acceptances'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str]=mapped_column(ForeignKey('workspaces.id'),index=True)
    initiative_id: Mapped[str]=mapped_column(ForeignKey('product_initiatives.id'),index=True)
    requirement_id: Mapped[str]=mapped_column(ForeignKey('product_requirements.id'),index=True)
    actor_id: Mapped[str]=mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str]=mapped_column(String(120))
    evidence: Mapped[dict]=mapped_column(JSON)
    evidence_digest: Mapped[str]=mapped_column(String(64))
    source_digest: Mapped[str]=mapped_column(String(64))
    initiative_source_digest: Mapped[str]=mapped_column(String(64))
    state: Mapped[str]=mapped_column(String(20),default='draft')
    revision: Mapped[int]=mapped_column(Integer,default=0)
    reviewed_by: Mapped[str|None]=mapped_column(ForeignKey('users.id'),nullable=True)
    reviewed_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    __table_args__=(UniqueConstraint('requirement_id','request_key',name='uq_product_acceptance_key'),)


class ProductRelease(Base):
    __tablename__='product_releases'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str]=mapped_column(ForeignKey('workspaces.id'),index=True)
    initiative_id: Mapped[str]=mapped_column(ForeignKey('product_initiatives.id'),index=True)
    actor_id: Mapped[str]=mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str]=mapped_column(String(120))
    manifest: Mapped[dict]=mapped_column(JSON)
    manifest_digest: Mapped[str]=mapped_column(String(64))
    basis_digest: Mapped[str]=mapped_column(String(64))
    state: Mapped[str]=mapped_column(String(20),default='draft')
    revision: Mapped[int]=mapped_column(Integer,default=0)
    reviewed_by: Mapped[str|None]=mapped_column(ForeignKey('users.id'),nullable=True)
    reviewed_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    __table_args__=(UniqueConstraint('initiative_id','request_key',name='uq_product_release_key'),
        UniqueConstraint('initiative_id','manifest_digest',name='uq_product_release_manifest'),)


class ProductReceipt(Base):
    __tablename__='product_receipts'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str]=mapped_column(ForeignKey('workspaces.id'),index=True)
    actor_id: Mapped[str]=mapped_column(ForeignKey('users.id'))
    seq: Mapped[int]=mapped_column(Integer)
    kind: Mapped[str]=mapped_column(String(48))
    payload: Mapped[dict]=mapped_column(JSON)
    previous_digest: Mapped[str|None]=mapped_column(String(64),nullable=True)
    digest: Mapped[str]=mapped_column(String(64))
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    __table_args__=(UniqueConstraint('workspace_id','seq',name='uq_product_receipt_sequence'),)


# Milestone 49 — Sales Operations. CRM observations are owner-maintained and
# never independently certified bookings, revenue, customer consent or delivery.
class SalesAccount(Base):
    __tablename__='sales_accounts'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str]=mapped_column(ForeignKey('workspaces.id'),index=True)
    actor_id: Mapped[str]=mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str]=mapped_column(String(120))
    identity_key: Mapped[str]=mapped_column(String(64))
    details: Mapped[dict]=mapped_column(JSON)
    revision: Mapped[int]=mapped_column(Integer,default=0)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    __table_args__=(UniqueConstraint('workspace_id','request_key',name='uq_sales_account_request'),
        UniqueConstraint('workspace_id','identity_key',name='uq_sales_account_identity'))


class SalesContact(Base):
    __tablename__='sales_contacts'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str]=mapped_column(ForeignKey('workspaces.id'),index=True)
    actor_id: Mapped[str]=mapped_column(ForeignKey('users.id'))
    account_id: Mapped[str]=mapped_column(ForeignKey('sales_accounts.id'),index=True)
    request_key: Mapped[str]=mapped_column(String(120))
    identity_key: Mapped[str]=mapped_column(String(64))
    details: Mapped[dict]=mapped_column(JSON)
    consent: Mapped[dict]=mapped_column(JSON)
    state: Mapped[str]=mapped_column(String(20),default='active')
    revision: Mapped[int]=mapped_column(Integer,default=0)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    __table_args__=(UniqueConstraint('workspace_id','request_key',name='uq_sales_contact_request'),
        UniqueConstraint('workspace_id','identity_key',name='uq_sales_contact_email'))


class SalesDeal(Base):
    __tablename__='sales_deals'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str]=mapped_column(ForeignKey('workspaces.id'),index=True)
    account_id: Mapped[str]=mapped_column(ForeignKey('sales_accounts.id'),index=True)
    contact_id: Mapped[str]=mapped_column(ForeignKey('sales_contacts.id'),index=True)
    actor_id: Mapped[str]=mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str]=mapped_column(String(120))
    spec: Mapped[dict]=mapped_column(JSON)
    stage: Mapped[str]=mapped_column(String(20),default='lead')
    qualification: Mapped[dict|None]=mapped_column(JSON,nullable=True)
    revision: Mapped[int]=mapped_column(Integer,default=0)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    __table_args__=(UniqueConstraint('workspace_id','request_key',name='uq_sales_deal_request'),)


class SalesAccountPlan(Base):
    __tablename__='sales_account_plans'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str]=mapped_column(ForeignKey('workspaces.id'),index=True)
    account_id: Mapped[str]=mapped_column(ForeignKey('sales_accounts.id'),index=True)
    actor_id: Mapped[str]=mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str]=mapped_column(String(120))
    spec: Mapped[dict]=mapped_column(JSON)
    state: Mapped[str]=mapped_column(String(20),default='draft')
    review_reason: Mapped[str|None]=mapped_column(String(700),nullable=True)
    reviewed_by: Mapped[str|None]=mapped_column(ForeignKey('users.id'),nullable=True)
    reviewed_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    revision: Mapped[int]=mapped_column(Integer,default=0)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    __table_args__=(UniqueConstraint('workspace_id','request_key',name='uq_sales_plan_request'),)


class SalesProposal(Base):
    __tablename__='sales_proposals'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str]=mapped_column(ForeignKey('workspaces.id'),index=True)
    deal_id: Mapped[str]=mapped_column(ForeignKey('sales_deals.id'),index=True)
    actor_id: Mapped[str]=mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str]=mapped_column(String(120))
    spec: Mapped[dict]=mapped_column(JSON)
    state: Mapped[str]=mapped_column(String(20),default='draft')
    review_reason: Mapped[str|None]=mapped_column(String(700),nullable=True)
    reviewed_by: Mapped[str|None]=mapped_column(ForeignKey('users.id'),nullable=True)
    reviewed_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    withdraw_reason: Mapped[str|None]=mapped_column(String(700),nullable=True)
    revision: Mapped[int]=mapped_column(Integer,default=0)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    __table_args__=(UniqueConstraint('workspace_id','request_key',name='uq_sales_proposal_request'),)


class SalesOutreach(Base):
    __tablename__='sales_outreach'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str]=mapped_column(ForeignKey('workspaces.id'),index=True)
    contact_id: Mapped[str]=mapped_column(ForeignKey('sales_contacts.id'),index=True)
    deal_id: Mapped[str|None]=mapped_column(ForeignKey('sales_deals.id'),nullable=True)
    proposal_id: Mapped[str|None]=mapped_column(ForeignKey('sales_proposals.id'),nullable=True)
    actor_id: Mapped[str]=mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str]=mapped_column(String(120))
    spec: Mapped[dict]=mapped_column(JSON)
    consent_revision: Mapped[int]=mapped_column(Integer)
    state: Mapped[str]=mapped_column(String(20),default='draft')
    review_reason: Mapped[str|None]=mapped_column(String(700),nullable=True)
    reviewed_by: Mapped[str|None]=mapped_column(ForeignKey('users.id'),nullable=True)
    reviewed_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    operation_id: Mapped[str|None]=mapped_column(String(36),nullable=True)
    dispatch_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    completed_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    withdraw_reason: Mapped[str|None]=mapped_column(String(700),nullable=True)
    revision: Mapped[int]=mapped_column(Integer,default=0)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    __table_args__=(UniqueConstraint('workspace_id','request_key',name='uq_sales_outreach_request'),)


class SalesReceipt(Base):
    __tablename__='sales_receipts'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str]=mapped_column(ForeignKey('workspaces.id'),index=True)
    actor_id: Mapped[str]=mapped_column(ForeignKey('users.id'))
    seq: Mapped[int]=mapped_column(Integer)
    kind: Mapped[str]=mapped_column(String(48))
    payload: Mapped[dict]=mapped_column(JSON)
    previous_digest: Mapped[str|None]=mapped_column(String(64),nullable=True)
    digest: Mapped[str]=mapped_column(String(64))
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    __table_args__=(UniqueConstraint('workspace_id','seq',name='uq_sales_receipt_seq'),)

# Milestone 50 — owner-controlled marketing planning; no external publishing or bulk sending.
class MarketingCampaign(Base):
    __tablename__='marketing_campaigns'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str]=mapped_column(ForeignKey('workspaces.id'),index=True)
    actor_id: Mapped[str]=mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str]=mapped_column(String(120))
    spec: Mapped[dict]=mapped_column(JSON)
    status: Mapped[str]=mapped_column(String(24),default='draft')
    revision: Mapped[int]=mapped_column(Integer,default=0)
    reviewed_digest: Mapped[str|None]=mapped_column(String(64),nullable=True)
    review_note: Mapped[str|None]=mapped_column(String(700),nullable=True)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    __table_args__=(UniqueConstraint('workspace_id','request_key',name='uq_marketing_campaign_key'),)

class MarketingContent(Base):
    __tablename__='marketing_content'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str]=mapped_column(ForeignKey('workspaces.id'),index=True)
    campaign_id: Mapped[str]=mapped_column(ForeignKey('marketing_campaigns.id'),index=True)
    actor_id: Mapped[str]=mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str]=mapped_column(String(120))
    spec: Mapped[dict]=mapped_column(JSON)
    state: Mapped[str]=mapped_column(String(24),default='draft')
    revision: Mapped[int]=mapped_column(Integer,default=0)
    digest: Mapped[str|None]=mapped_column(String(64),nullable=True)
    review_note: Mapped[str|None]=mapped_column(String(700),nullable=True)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    __table_args__=(UniqueConstraint('workspace_id','request_key',name='uq_marketing_content_key'),)

class MarketingObservation(Base):
    __tablename__='marketing_observations'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str]=mapped_column(ForeignKey('workspaces.id'),index=True)
    content_id: Mapped[str]=mapped_column(ForeignKey('marketing_content.id'),index=True)
    actor_id: Mapped[str]=mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str]=mapped_column(String(120))
    spec: Mapped[dict]=mapped_column(JSON)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    __table_args__=(UniqueConstraint('workspace_id','request_key',name='uq_marketing_observation_key'),)

class MarketingReceipt(Base):
    __tablename__='marketing_receipts'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    workspace_id: Mapped[str]=mapped_column(ForeignKey('workspaces.id'),index=True)
    actor_id: Mapped[str]=mapped_column(ForeignKey('users.id'))
    seq: Mapped[int]=mapped_column(Integer)
    event: Mapped[str]=mapped_column(String(50))
    payload: Mapped[dict]=mapped_column(JSON)
    previous_digest: Mapped[str|None]=mapped_column(String(64),nullable=True)
    digest: Mapped[str]=mapped_column(String(64))
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    __table_args__=(UniqueConstraint('workspace_id','seq',name='uq_marketing_receipt_seq'),)

# Milestone 51 — owner-scoped customer service intake and internal support workflow.
# External message sending, refunds, payments and autonomous actions are disabled.
class CustomerTicket(Base):
    __tablename__ = 'customer_tickets'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str] = mapped_column(String(120))
    spec: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(24), default='new')
    category: Mapped[str] = mapped_column(String(30), default='untriaged')
    priority: Mapped[str] = mapped_column(String(3), default='p2')
    triage_note: Mapped[str | None] = mapped_column(String(700), nullable=True)
    escalation_note: Mapped[str | None] = mapped_column(String(700), nullable=True)
    resolution_note: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    resolution_reference: Mapped[str | None] = mapped_column(String(500), nullable=True)
    revision: Mapped[int] = mapped_column(Integer, default=0)
    first_response_due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    resolution_due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    first_response_reported_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    escalated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id', 'request_key', name='uq_customer_ticket_request'),)


class CustomerResponse(Base):
    __tablename__ = 'customer_responses'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    ticket_id: Mapped[str] = mapped_column(ForeignKey('customer_tickets.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(24))
    body: Mapped[str] = mapped_column(Text)
    sources: Mapped[list] = mapped_column(JSON)
    state: Mapped[str] = mapped_column(String(24), default='draft')
    content_digest: Mapped[str] = mapped_column(String(64))
    review_note: Mapped[str | None] = mapped_column(String(700), nullable=True)
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reported_channel: Mapped[str | None] = mapped_column(String(24), nullable=True)
    reported_reference: Mapped[str | None] = mapped_column(String(500), nullable=True)
    reported_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revision: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id', 'request_key', name='uq_customer_response_request'),)


class CustomerReceipt(Base):
    __tablename__ = 'customer_receipts'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    seq: Mapped[int] = mapped_column(Integer)
    event: Mapped[str] = mapped_column(String(60))
    payload: Mapped[dict] = mapped_column(JSON)
    previous_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    digest: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id', 'seq', name='uq_customer_receipt_seq'),)

# Milestone 52 — manually operated recruitment. No autonomous hiring, AI scoring,
# job-board transmission, candidate-facing access, or inferred protected traits.
class RecruitmentJob(Base):
    __tablename__ = 'recruitment_jobs'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str] = mapped_column(String(120))
    spec: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(24), default='draft')
    revision: Mapped[int] = mapped_column(Integer, default=0)
    content_digest: Mapped[str] = mapped_column(String(64))
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_note: Mapped[str | None] = mapped_column(String(700), nullable=True)
    posting_channel: Mapped[str | None] = mapped_column(String(32), nullable=True)
    posting_reference: Mapped[str | None] = mapped_column(String(500), nullable=True)
    posting_reported_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closure_note: Mapped[str | None] = mapped_column(String(700), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id', 'request_key', name='uq_recruitment_job_key'),)


class RecruitmentApplication(Base):
    __tablename__ = 'recruitment_applications'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    job_id: Mapped[str] = mapped_column(ForeignKey('recruitment_jobs.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str] = mapped_column(String(120))
    profile: Mapped[dict] = mapped_column(JSON)
    extraction: Mapped[dict] = mapped_column(JSON)
    assessment: Mapped[list] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(24), default='received')
    processing_restricted: Mapped[bool] = mapped_column(Boolean, default=False)
    revision: Mapped[int] = mapped_column(Integer, default=0)
    human_decision_note: Mapped[str | None] = mapped_column(String(1200), nullable=True)
    rights_note: Mapped[str | None] = mapped_column(String(700), nullable=True)
    decided_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    retention_until: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    erased_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (UniqueConstraint('workspace_id', 'request_key', name='uq_recruitment_application_key'),)


class RecruitmentReceipt(Base):
    __tablename__ = 'recruitment_receipts'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    seq: Mapped[int] = mapped_column(Integer)
    event: Mapped[str] = mapped_column(String(60))
    payload: Mapped[dict] = mapped_column(JSON)
    previous_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    digest: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id', 'seq', name='uq_recruitment_receipt_seq'),)

# Milestone 53 — disclosed candidate-access interviews; no autonomous hiring or biometric scoring.
# Only session access-token hashes are stored; raw speech is never retained.
class InterviewSession(Base):
    __tablename__ = 'interview_sessions'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    job_id: Mapped[str] = mapped_column(ForeignKey('recruitment_jobs.id'), index=True)
    application_id: Mapped[str] = mapped_column(ForeignKey('recruitment_applications.id'), index=True)
    owner_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str] = mapped_column(String(120))
    spec: Mapped[dict] = mapped_column(JSON)
    spec_digest: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(24), default='scheduled')
    revision: Mapped[int] = mapped_column(Integer, default=0)
    access_token_hash: Mapped[str | None] = mapped_column(String(64), unique=True, index=True, nullable=True)
    access_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    consent: Mapped[dict] = mapped_column(JSON, default=dict)
    answers: Mapped[list] = mapped_column(JSON, default=list)
    reviews: Mapped[list] = mapped_column(JSON, default=list)
    voice_requests: Mapped[int] = mapped_column(Integer, default=0)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id', 'request_key', name='uq_interview_request_key'),)


class InterviewReceipt(Base):
    __tablename__ = 'interview_receipts'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    actor_id: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    actor_kind: Mapped[str] = mapped_column(String(24))
    seq: Mapped[int] = mapped_column(Integer)
    event: Mapped[str] = mapped_column(String(80))
    payload: Mapped[dict] = mapped_column(JSON)
    previous_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    digest: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id', 'seq', name='uq_interview_receipt_seq'),)

# Milestone 54 - source-labelled executive reporting. An in-app inbox is NOT
# evidence of external notification, independent verification or approval.
class ExecutiveReportPolicy(Base):
    __tablename__ = 'executive_report_policies'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str] = mapped_column(String(120))
    spec: Mapped[dict] = mapped_column(JSON)
    spec_digest: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(20), default='draft')
    revision: Mapped[int] = mapped_column(Integer, default=0)
    next_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    last_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id', 'request_key', name='uq_ex_report_policy_request'),)


class ExecutiveBriefing(Base):
    __tablename__ = 'executive_briefings'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str] = mapped_column(String(120))
    policy_id: Mapped[str | None] = mapped_column(ForeignKey('executive_report_policies.id'), nullable=True)
    scheduled_for: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    snapshot: Mapped[dict] = mapped_column(JSON)
    snapshot_digest: Mapped[str] = mapped_column(String(64))
    source_digest: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(20), default='unreviewed')
    revision: Mapped[int] = mapped_column(Integer, default=0)
    inbox_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        UniqueConstraint('workspace_id', 'request_key', name='uq_ex_briefing_request'),
        UniqueConstraint('policy_id', 'scheduled_for', name='uq_ex_briefing_schedule_slot'),
    )


class ExecutiveReportReceipt(Base):
    __tablename__ = 'executive_report_receipts'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    seq: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(48))
    payload: Mapped[dict] = mapped_column(JSON)
    previous_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    digest: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id', 'seq', name='uq_ex_report_receipt_sequence'),)


# Milestone 55 - company-owner Organizational Optimization. Advisory analysis only:
# no model call, policy/budget edit, workforce decision, or autonomous execution.
class OptimizationCase(Base):
    __tablename__ = 'optimization_cases'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str] = mapped_column(String(120))
    spec: Mapped[dict] = mapped_column(JSON)
    baseline: Mapped[dict] = mapped_column(JSON)
    baseline_digest: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(20), default='draft')
    revision: Mapped[int] = mapped_column(Integer, default=0)
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id', 'request_key', name='uq_optimization_case_key'),)


class OptimizationEvaluation(Base):
    __tablename__ = 'optimization_evaluations'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    case_id: Mapped[str] = mapped_column(ForeignKey('optimization_cases.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str] = mapped_column(String(120))
    spec: Mapped[dict] = mapped_column(JSON)
    evidence: Mapped[dict] = mapped_column(JSON)
    evidence_digest: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(20), default='unreviewed')
    revision: Mapped[int] = mapped_column(Integer, default=0)
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id', 'request_key', name='uq_optimization_eval_key'),)


class OptimizationReceipt(Base):
    __tablename__ = 'optimization_receipts'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    seq: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(48))
    payload: Mapped[dict] = mapped_column(JSON)
    previous_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    digest: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id', 'seq', name='uq_optimization_receipt_seq'),)

# Milestone 56 — additive, immutable, reviewed governance rules. A policy never
# grants the underlying native owner/budget/role authority by itself.
class GovernancePolicy(Base):
    __tablename__ = 'governance_policies'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    creator_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str] = mapped_column(String(120))
    action: Mapped[str] = mapped_column(String(50))
    resource_id: Mapped[str] = mapped_column(String(36))  # '*' or exact UUID
    rule: Mapped[dict] = mapped_column(JSON)
    rule_digest: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(18), default='active')
    revision: Mapped[int] = mapped_column(Integer, default=0)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (UniqueConstraint('workspace_id', 'request_key', name='uq_gov_policy_key'),)


class GovernanceRequest(Base):
    __tablename__ = 'governance_requests'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    policy_id: Mapped[str] = mapped_column(ForeignKey('governance_policies.id'), index=True)
    initiator_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str] = mapped_column(String(120))
    action: Mapped[str] = mapped_column(String(50))
    resource_id: Mapped[str] = mapped_column(String(36))
    effect_digest: Mapped[str] = mapped_column(String(64))
    rule_digest: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(18), default='pending')
    revision: Mapped[int] = mapped_column(Integer, default=0)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (UniqueConstraint('workspace_id', 'request_key', name='uq_gov_request_key'),)


class GovernanceVote(Base):
    __tablename__ = 'governance_votes'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    request_id: Mapped[str] = mapped_column(ForeignKey('governance_requests.id'), index=True)
    reviewer_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    membership_revision: Mapped[int] = mapped_column(Integer)
    sequence: Mapped[int] = mapped_column(Integer)
    decision: Mapped[str] = mapped_column(String(10))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('request_id', 'sequence', name='uq_gov_vote_order'),
                      UniqueConstraint('request_id', 'reviewer_id', name='uq_gov_vote_reviewer'),)


class GovernanceReceipt(Base):
    __tablename__ = 'governance_receipts'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    kind: Mapped[str] = mapped_column(String(70))
    payload: Mapped[dict] = mapped_column(JSON)
    previous_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    digest: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id', 'seq', name='uq_gov_receipt_seq'),)


# Milestone 57: verification remains a distinct, reviewable claim. Native source
# completion and owner approval elsewhere DO NOT imply independent verification.
class VerificationCase(Base):
    __tablename__ = 'verification_cases'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    creator_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str] = mapped_column(String(120))
    subject_kind: Mapped[str] = mapped_column(String(24))
    subject_id: Mapped[str] = mapped_column(String(36), index=True)
    subject_actor_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    source_digest: Mapped[str] = mapped_column(String(64))
    criteria: Mapped[list] = mapped_column(JSON)
    criteria_digest: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(20), default='pending')
    revision: Mapped[int] = mapped_column(Integer, default=0)
    generation: Mapped[int] = mapped_column(Integer, default=1)
    check_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    reviewer_id: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    reviewer_membership_revision: Mapped[int | None] = mapped_column(Integer, nullable=True)
    review_note: Mapped[str] = mapped_column(String(1200), default='')
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id', 'request_key', name='uq_verification_case_request'),
                      Index('ix_verification_subject', 'workspace_id', 'subject_kind', 'subject_id'),)


class VerificationCheck(Base):
    __tablename__ = 'verification_checks'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    case_id: Mapped[str] = mapped_column(ForeignKey('verification_cases.id'), index=True)
    generation: Mapped[int] = mapped_column(Integer)
    executor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    executor_membership_revision: Mapped[int] = mapped_column(Integer)
    source_digest: Mapped[str] = mapped_column(String(64))
    criteria_digest: Mapped[str] = mapped_column(String(64))
    results: Mapped[list] = mapped_column(JSON)
    passed: Mapped[bool] = mapped_column(Boolean)
    digest: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('case_id', 'generation', name='uq_verification_check_generation'),)


class VerificationReceipt(Base):
    __tablename__ = 'verification_receipts'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    kind: Mapped[str] = mapped_column(String(44))
    payload: Mapped[dict] = mapped_column(JSON)
    previous_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    digest: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id', 'seq', name='uq_verification_receipt_seq'),)

# Milestone 61: explicit local-first routing policy and owner-asserted host model requirements.
# Local-first metadata never contains model weights, secrets, or executable commands.
class LocalExecutionPolicy(Base):
    __tablename__ = 'local_execution_policies'
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey('workspaces.id'), primary_key=True)
    revision: Mapped[int] = mapped_column(Integer, default=0)
    mode: Mapped[str] = mapped_column(String(20), default='standard')
    allow_remote_fallback: Mapped[bool] = mapped_column(Boolean, default=False)
    memory_reserve_mb: Mapped[int] = mapped_column(Integer, default=512)
    max_parallel_local: Mapped[int] = mapped_column(Integer, default=1)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (CheckConstraint("mode IN ('standard','prefer_local','offline_only')"),
                      CheckConstraint('memory_reserve_mb BETWEEN 128 AND 65536'),
                      CheckConstraint('max_parallel_local BETWEEN 1 AND 16'),)


class LocalModelResourceProfile(Base):
    __tablename__ = 'local_model_resource_profiles'
    provider_id: Mapped[str] = mapped_column(String(36), ForeignKey('providers.id'), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey('workspaces.id'), index=True)
    revision: Mapped[int] = mapped_column(Integer, default=0)
    device: Mapped[str] = mapped_column(String(16), default='cpu')
    ram_required_mb: Mapped[int] = mapped_column(Integer, default=1024)
    vram_required_mb: Mapped[int] = mapped_column(Integer, default=0)
    minimum_logical_cores: Mapped[int] = mapped_column(Integer, default=1)
    max_parallel: Mapped[int] = mapped_column(Integer, default=1)
    operator_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (CheckConstraint("device IN ('cpu','cuda','metal')"),
                      CheckConstraint('ram_required_mb BETWEEN 128 AND 262144'),
                      CheckConstraint('vram_required_mb BETWEEN 0 AND 262144'),
                      CheckConstraint('minimum_logical_cores BETWEEN 1 AND 256'),
                      CheckConstraint('max_parallel BETWEEN 1 AND 16'),)

# Milestone 63: owner-scoped benchmark comparison evidence. No external framework
# launches or vendor claims are authorized by storing an observation.
class BenchmarkCampaign(Base):
    __tablename__ = 'benchmark_campaigns'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    creator_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str] = mapped_column(String(120))
    spec: Mapped[dict] = mapped_column(JSON)
    spec_digest: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(20), default='draft')
    revision: Mapped[int] = mapped_column(Integer, default=0)
    receipt_seq: Mapped[int] = mapped_column(Integer, default=0)
    receipt_head: Mapped[str | None] = mapped_column(String(64), nullable=True)
    final_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    finalized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (UniqueConstraint('workspace_id', 'request_key', name='uq_benchmark_campaign_key'),)


class BenchmarkObservation(Base):
    __tablename__ = 'benchmark_observations'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    campaign_id: Mapped[str] = mapped_column(ForeignKey('benchmark_campaigns.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str] = mapped_column(String(120))
    task_id: Mapped[str] = mapped_column(String(40))
    system_id: Mapped[str] = mapped_column(String(40))
    entry: Mapped[dict] = mapped_column(JSON)
    checks: Mapped[list] = mapped_column(JSON)
    entry_digest: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('workspace_id', 'request_key', name='uq_benchmark_observation_key'),
                      UniqueConstraint('campaign_id', 'task_id', 'system_id', name='uq_benchmark_task_system'),)


class BenchmarkReceipt(Base):
    __tablename__ = 'benchmark_receipts'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    campaign_id: Mapped[str] = mapped_column(ForeignKey('benchmark_campaigns.id'), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    kind: Mapped[str] = mapped_column(String(32))
    payload: Mapped[dict] = mapped_column(JSON)
    previous_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    digest: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('campaign_id', 'seq', name='uq_benchmark_receipt_sequence'),)
