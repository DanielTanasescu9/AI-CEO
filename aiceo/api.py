"""AI-CEO API. Real persisted resources, no fabricated UI figures or fake LLM output."""
from __future__ import annotations
from datetime import timezone, timedelta
from pathlib import Path
from base64 import b64decode
from binascii import Error as B64Error
import re
import hmac
from typing import Literal
from fastapi import FastAPI, Depends, HTTPException, Response, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from sqlalchemy import select, func, delete, update, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from .config import Settings
from .first_owner import OwnerInput, OwnerExists, create_first_owner
from .db import connect
from .models import (StoredArtifact, Workflow, WorkflowCheckpoint, OutboxMessage, ActionLedger,
    User, Workspace, Membership, LoginSession, Project, Provider, Agent,
    Run, Approval, AuditEvent, Reservation, ModelCard, ModelUsage, ModelQuotaBucket,
    SpendPolicy, SpendBucket, now)
from .security import (new_session, clear_session, identity, authenticated, auth_view,
                       select_company, get_db, ph, digest, verify_password)
from .services import (audit, within, project_dict, provider_dict, agent_dict,
                       run_dict, approval_dict, create_run, cancel_queued, propose_publish, decide_publish)
from .gateway import validate_provider, PreflightError, discover_model
from .model_routes import route_dict, ensure_profile, fingerprint, receipt_dict
from .models import ModelRouteProfile
from .ceo_api import router as ceo_router
from .knowledge_tools_api import router as milestone5_router
from .studio_api import router as studio_router
from .runtime_api import router as runtime_router
from .agent_api import router as agent_router
from .graph_api import router as graph_router
from .communication_api import router as communication_router
from .collaboration_api import router as collaboration_router
from .memory_api import router as memory_router
from .skills_api import router as skills_router
from .workforce_api import router as workforce_router
from .human_workforce_api import router as human_workforce_router
from .objectives_api import router as objectives_router
from .portfolio_api import router as portfolio_router
from .workforce_intelligence_api import router as intelligence_router
from .corporate_finance_api import router as finance_router
from .executive_api import router as executive_router
from .strategy_api import router as strategy_router
from .opportunity_api import router as opportunity_router
from .market_api import router as market_router
from .financial_intelligence_api import router as financial_intelligence_router
from .business_intelligence_api import router as business_intelligence_router
from .risk_intelligence_api import router as risk_intelligence_router
from .product_innovation_api import router as product_innovation_router
from .sales_operations_api import router as sales_operations_router
from .marketing_operations_api import router as marketing_operations_router
from .customer_operations_api import router as customer_operations_router
from .recruitment_api import router as recruitment_router
from .interview_api import owner_router as interview_owner_router, guest_router as interview_guest_router
from .executive_reporting_api import router as executive_reporting_router
from .organizational_optimization_api import router as optimization_router
from .governance_api import router as governance_router
from .independent_verification_api import router as independent_verification_router
from .security_qualification_api import router as security_qualification_router
from .performance_engineering_api import router as performance_router
from .local_first_api import router as local_first_router
from .competitive_benchmarking_api import router as competitive_benchmarking_router
from .performance_engineering import PerformanceMeter, ScanGate
from time import perf_counter_ns
from .artifacts import ArtifactStore
from .reconcile import reconcile
from .workflows import workflow_view, checkpoint_view, cancel_request
from .modelhub import (CAPABILITIES, DEFAULT_LIMITS, PRIVACY_CLASSES, ensure_card,
                       ensure_policy, card_dict, usage_dict, find_provider)

STATIC = Path(__file__).resolve().parent.parent / "static"


class Registration(OwnerInput):
    bootstrap_token: str = Field(min_length=1, max_length=300)


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr
    password: str = Field(max_length=128)


class CreateProject(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=5000)
    kind: Literal["research", "studio_plan"] = "research"
    budget_usd: float = Field(ge=0, le=10000)


class CreateAgent(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    instruction: str = Field(min_length=10, max_length=6000)


class CreateProvider(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    category: Literal["managed_api", "hosted_open", "local", "dedicated_gpu"]
    base_url: str = Field(min_length=8, max_length=500)
    model: str = Field(min_length=1, max_length=200)
    api_key_env: str | None = Field(default=None, max_length=100)
    input_micro_per_million: int = Field(ge=0, le=100_000_000_000)
    output_micro_per_million: int = Field(ge=0, le=100_000_000_000)
    pricing_confirmed: bool = False


class CreateRun(BaseModel):
    project_id: str
    agent_id: str
    provider_id: str | None = None
    privacy_class: Literal['PUBLIC','CONFIDENTIAL','LOCAL_ONLY'] = 'PUBLIC'
    required_capabilities: list[Literal['chat','structured_json','tools','streaming','embeddings','code']] = Field(default_factory=lambda: ['chat'], max_length=6)
    kind: Literal["research", "studio_plan"]
    objective: str = Field(min_length=5, max_length=12000)
    max_output_tokens: int = Field(default=768, ge=128, le=4096)
    use_project_memory: bool = False
    governance_request_id: str | None = None


class UpdateModelCard(BaseModel):
    revision: str = Field(default='unverified', min_length=1, max_length=160)
    region: str = Field(default='unverified', min_length=1, max_length=100)
    context_window: int = Field(ge=256, le=4_000_000)
    max_output_tokens: int = Field(ge=128, le=200_000)
    capabilities: dict[str, bool]
    privacy_verified: bool = False
    data_policy_note: str = Field(default='Provider terms not reviewed', max_length=600)
    terms_verified: bool = False
    free_offer: bool = False
    free_verified: bool = False
    quota_verified: bool = False
    requests_per_minute: int = Field(ge=1, le=100000)
    requests_per_day: int = Field(ge=1, le=1000000)
    tokens_per_minute: int = Field(ge=1, le=100000000)
    tokens_per_day: int = Field(ge=1, le=1000000000)

    @field_validator('capabilities')
    @classmethod
    def known_capabilities(cls, value):
        if not value or any(key not in CAPABILITIES or type(v) is not bool for key,v in value.items()):
            raise ValueError('Only known boolean capabilities are supported')
        if value.get('chat') is not True:
            raise ValueError('This OpenAI-compatible chat adapter requires chat capability')
        return value


class UpdateRouteProfile(BaseModel):
    enabled: bool = True
    automatic: bool = True
    priority: int = Field(default=100,ge=0,le=1000)
    require_probe: bool = False
    runtime_label: str = Field(default='OpenAI-compatible HTTP',min_length=1,max_length=120)
    deployment_label: str = Field(default='Operator configured',min_length=1,max_length=120)


class UpdateSpendPolicy(BaseModel):
    workspace_daily_micro: int = Field(ge=0, le=10_000_000_000)
    workspace_monthly_micro: int = Field(ge=0, le=10_000_000_000)
    agent_daily_micro: int = Field(ge=0, le=10_000_000_000)
    agent_monthly_micro: int = Field(ge=0, le=10_000_000_000)


class NewArtifact(BaseModel):
    filename: str = Field(min_length=1,max_length=180)
    content_type: str = Field(default="application/octet-stream",max_length=100)
    content_base64: str = Field(min_length=1,max_length=2_000_000)
    run_id: str | None = None


class ReconcileBilling(BaseModel):
    outcome: Literal['charged','no_charge']
    receipt_reference: str = Field(min_length=10,max_length=400)
    input_tokens: int = Field(default=0,ge=0,le=20_000_000)
    output_tokens: int = Field(default=0,ge=0,le=20_000_000)


class Decision(BaseModel):
    decision: Literal["approve", "reject"]
    payload_hash: str = Field(default="", max_length=64)


class CompanySelection(BaseModel):
    model_config = ConfigDict(extra='forbid')
    workspace_id: str = Field(min_length=36, max_length=36)
    scope_revision: int = Field(ge=0, le=9223372036854775806, strict=True)

    @field_validator('workspace_id')
    @classmethod
    def canonical_uuid(cls, value):
        from uuid import UUID
        if str(UUID(value)) != value:
            raise ValueError('Company identifier must be canonical')
        return value


def create_app(settings: Settings | None = None):
    settings = settings or Settings.from_env()
    settings.validate_deployment()
    engine, session_factory = connect(settings.database_url, settings.artifact_root)
    app = FastAPI(title="AI-CEO SaaS", version="0.63.0", docs_url=None, redoc_url=None)
    if settings.deployment_mode == 'production':
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=sorted(settings.trusted_hosts),www_redirect=False)
    app.state.session_factory = session_factory
    app.state.settings = settings
    app.state.performance_meter = PerformanceMeter()
    app.state.security_scan_gate = ScanGate(settings.security_scan_max_inflight)
    app.state.engine = engine
    artifact_root=settings.artifact_root
    if not artifact_root:
        if settings.database_url.startswith('sqlite:///'):
            artifact_root=str(Path(settings.database_url.split('///',1)[-1]).absolute().parent/'artifacts')
        else:artifact_root='./data/artifacts'
    app.state.artifact_store=ArtifactStore(artifact_root)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        start_ns = perf_counter_ns()
        res = await call_next(request)
        # Bounded observational metadata only. The response has already passed
        # endpoint authentication; unauthorized/error traffic is excluded.
        try:
            app.state.performance_meter.observe(request.url.path, status=res.status_code,
                elapsed_ms=max(0, (perf_counter_ns()-start_ns)//1_000_000))
        except Exception:
            # Monitoring must never change authorization or business outcomes.
            pass
        if settings.deployment_mode == 'production':
            res.headers['Strict-Transport-Security'] = 'max-age=31536000'
        res.headers["X-Content-Type-Options"] = "nosniff"
        res.headers["X-Frame-Options"] = "DENY"
        res.headers["Referrer-Policy"] = "no-referrer"
        res.headers["Cache-Control"] = "no-store" if request.url.path.startswith("/api/") else "no-cache"
        if request.url.path.startswith('/api/releases/') and request.url.path.endswith('/preview'):
            res.headers['Content-Security-Policy'] = "sandbox; default-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
        elif '/api/studio/workspaces/' in request.url.path and request.url.path.endswith('/preview'):
            # Treat owner-provided HTML as untrusted even though the API is authenticated.
            res.headers['Content-Security-Policy'] = (
                "sandbox; default-src 'none'; img-src data:; style-src 'unsafe-inline'; "
                "base-uri 'none'; form-action 'none'")
        else:
            res.headers["Content-Security-Policy"] = ("default-src 'self'; script-src 'self'; style-src 'self'; "
                                                      "img-src 'self' data:; media-src 'self' blob:; connect-src 'self'; object-src 'none'; "
                                                      "base-uri 'none'; frame-ancestors 'none'; frame-src blob:")
        return res

    @app.get("/api/health")
    def health(db: Session=Depends(get_db)):
        from sqlalchemy import text
        db.execute(text("SELECT 1"))
        return {"status":"ok", "milestone":"63", "database":"connected"}

    @app.get("/api/bootstrap")
    def bootstrap(db: Session=Depends(get_db)):
        has_owner = bool(db.scalar(select(User.id).limit(1)))
        return {"registration_available":settings.allow_signup and not has_owner and bool(settings.bootstrap_token),
                "configured":has_owner,"local_model_base_url":settings.local_model_base_url,
                "provider_hosts":sorted(settings.allowed_provider_hosts),"milestone":"63"}

    from .company_api import bounded as bounded_body

    @app.post("/api/auth/register", status_code=201)
    def register(response: Response, payload: Registration=Depends(bounded_body(Registration, 4096)), db: Session=Depends(get_db)):
        if not settings.allow_signup or not settings.bootstrap_token:
            raise HTTPException(403,"Owner setup disabled")
        if not hmac.compare_digest(payload.bootstrap_token,settings.bootstrap_token):
            raise HTTPException(403,"Invalid bootstrap token")
        try:
            u=create_first_owner(db,payload)
        except OwnerExists:
            raise HTTPException(409,"Owner already configured. Sign in instead")
        session = new_session(db,u,response,settings.cookie_secure)
        db.commit()
        return auth_view(db, u, session)

    @app.post("/api/auth/login")
    def login(response:Response,payload: Login=Depends(bounded_body(Login, 4096)),db:Session=Depends(get_db)):
        user=db.scalar(select(User).where(User.email==payload.email.lower()))
        if user is None or not verify_password(payload.password,user.password_hash):
            raise HTTPException(401,"Invalid credentials")
        session = new_session(db,user,response,settings.cookie_secure)
        db.commit()
        return auth_view(db, user, session)

    @app.get("/api/auth/me")
    def me(ctx=Depends(authenticated),db:Session=Depends(get_db)):
        return auth_view(db, ctx['user'], ctx['session'])

    @app.post('/api/companies/select')
    def choose_company(payload: CompanySelection = Depends(bounded_body(CompanySelection, 4096)),
                       ctx=Depends(authenticated), db: Session=Depends(get_db)):
        result = select_company(db, ctx, payload.workspace_id, payload.scope_revision)
        db.commit()
        return result

    @app.post("/api/auth/logout")
    def logout(response:Response,ctx=Depends(authenticated),db:Session=Depends(get_db)):
        db.delete(ctx["session"])
        db.commit()
        clear_session(response)
        return {"ok":True}

    @app.get("/api/overview")
    def overview(ctx=Depends(identity),db:Session=Depends(get_db)):
        w=ctx["workspace_id"]
        projects=db.scalars(select(Project).where(Project.workspace_id==w)).all()
        run_counts = dict(db.execute(select(Run.status,func.count(Run.id)).where(Run.workspace_id==w).group_by(Run.status)).all())
        return {"projects":len(projects),"agents":db.scalar(select(func.count(Agent.id)).where(Agent.workspace_id==w)),
                "providers":db.scalar(select(func.count(Provider.id)).where(Provider.workspace_id==w)),
                "pending_approvals":db.scalar(select(func.count(Approval.id)).where(Approval.workspace_id==w,Approval.state=="pending")),
                "runs":run_counts,"spent_micro_usd":sum(x.spent_micro_usd for x in projects),
                "held_micro_usd":sum(x.held_micro_usd for x in projects),
                "budget_micro_usd":sum(x.budget_micro_usd for x in projects),
                "recent_runs":[run_dict(x) for x in db.scalars(select(Run).where(Run.workspace_id==w)
                    .order_by(Run.created_at.desc()).limit(6)).all()]}

    @app.get("/api/projects")
    def projects(ctx=Depends(identity),db:Session=Depends(get_db)):
        return [project_dict(x) for x in db.scalars(select(Project).where(Project.workspace_id==ctx["workspace_id"])
                          .order_by(Project.created_at.desc()).limit(200)).all()]

    @app.post("/api/projects",status_code=201)
    def add_project(payload:CreateProject,ctx=Depends(identity),db:Session=Depends(get_db)):
        from .company_authority import capacity
        try: capacity(db, ctx['workspace_id'], 'projects')
        except PreflightError as exc: raise HTTPException(409, str(exc)) from None
        project=Project(workspace_id=ctx["workspace_id"],name=payload.name.strip(),description=payload.description.strip(),
                        kind=payload.kind,budget_micro_usd=round(payload.budget_usd*1_000_000))
        db.add(project); db.flush()
        audit(db,ctx["workspace_id"],ctx["user"].id,"project.created",{"project_id":project.id})
        db.commit()
        return project_dict(project)

    @app.get("/api/agents")
    def agents(ctx=Depends(identity),db:Session=Depends(get_db)):
        return [agent_dict(x) for x in db.scalars(select(Agent).where(Agent.workspace_id==ctx["workspace_id"])
                            .order_by(Agent.created_at)).all()]

    @app.post("/api/agents",status_code=201)
    def add_agent(payload:CreateAgent,ctx=Depends(identity),db:Session=Depends(get_db)):
        from .company_authority import capacity, owner_http
        owner_http(db,ctx['workspace_id'],ctx['user'].id)
        try: capacity(db, ctx['workspace_id'], 'agents')
        except PreflightError as exc: raise HTTPException(409, str(exc)) from None
        agent=Agent(workspace_id=ctx["workspace_id"],name=payload.name.strip(),instruction=payload.instruction.strip(), enabled=False,workforce_managed=True,lifecycle_state='draft',availability='available',max_parallel_runs=1)
        db.add(agent); db.flush()
        from .workforce import record
        record(db,agent,ctx['user'].id,'onboarded',{'state':'draft','initial_authority':'none'})
        audit(db,ctx["workspace_id"],ctx["user"].id,"agent.created",{"agent_id":agent.id})
        db.commit()
        return agent_dict(agent)

    @app.get("/api/providers")
    def providers(ctx=Depends(identity),db:Session=Depends(get_db)):
        return [provider_dict(x) for x in db.scalars(select(Provider).where(Provider.workspace_id==ctx["workspace_id"])
                               .order_by(Provider.created_at)).all()]

    @app.post("/api/providers",status_code=201)
    def add_provider(payload:CreateProvider,ctx=Depends(identity),db:Session=Depends(get_db)):
        from .company_authority import capacity, provider_secret
        try: capacity(db, ctx['workspace_id'], 'providers')
        except PreflightError as exc: raise HTTPException(409, str(exc)) from None
        try:
            validate_provider(payload.category,payload.base_url,payload.api_key_env,settings)
        except PreflightError as exc:
            raise HTTPException(422,str(exc)) from exc
        provider=Provider(workspace_id=ctx["workspace_id"],name=payload.name.strip(),category=payload.category,
                          base_url=payload.base_url.rstrip("/"),model=payload.model,
                          api_key_env=payload.api_key_env or None,
                          input_micro_per_million=payload.input_micro_per_million,
                          output_micro_per_million=payload.output_micro_per_million,
                          pricing_confirmed=payload.pricing_confirmed)
        try: provider_secret(db, provider)
        except PreflightError as exc: raise HTTPException(409, str(exc)) from None
        db.add(provider); db.flush()
        ensure_card(db,provider)
        audit(db,ctx["workspace_id"],ctx["user"].id,"provider.created",{"provider_id":provider.id,"category":provider.category})
        db.commit()
        return provider_dict(provider)

    @app.get('/api/model-hub')
    def model_hub(ctx=Depends(identity),db:Session=Depends(get_db)):
        workspace=ctx['workspace_id']
        cards=[]
        minute,day,_=__import__('aiceo.modelhub',fromlist=['period_keys']).period_keys()
        for p in db.scalars(select(Provider).where(Provider.workspace_id==workspace)
                            .order_by(Provider.created_at)).all():
            card=ensure_card(db,p)
            quotas={}
            for period,key in [('minute',minute),('day',day)]:
                bucket=db.scalar(select(ModelQuotaBucket).where(ModelQuotaBucket.provider_id==p.id,
                                  ModelQuotaBucket.period==period,ModelQuotaBucket.window_key==key))
                quotas[period]={'requests':bucket.requests if bucket else 0,
                    'held_tokens':bucket.held_tokens if bucket else 0,
                    'used_tokens':bucket.used_tokens if bucket else 0}
            attempts=db.scalars(select(ModelUsage).where(ModelUsage.provider_id==p.id,
                                  ModelUsage.workspace_id==workspace).order_by(ModelUsage.created_at.desc()).limit(20)).all()
            cards.append({'provider':provider_dict(p),'card':card_dict(card),'quotas':quotas,'routing':route_dict(db,p),
                          'health':{'recent_runs':len(attempts),
                                    'completed':sum(u.status=='completed' for u in attempts),
                                    'uncertain':sum(u.status=='uncertain' for u in attempts)}})
        db.rollback()  # GET never persists default cards; rows are instantiated in POST/create flows.
        return cards

    @app.put('/api/providers/{provider_id}/profile')
    def update_model_card(provider_id:str,payload:UpdateModelCard,ctx=Depends(identity),db:Session=Depends(get_db)):
        provider=within(db,Provider,provider_id,ctx['workspace_id'])
        if payload.max_output_tokens > payload.context_window:
            raise HTTPException(422,'Output limit exceeds model context window')
        if payload.free_offer and payload.free_verified and not payload.terms_verified:
            raise HTTPException(422,'Free-offer verification requires reviewed provider terms')
        if payload.privacy_verified and not payload.terms_verified:
            raise HTTPException(422,'Privacy verification requires reviewed provider terms')
        c=ensure_card(db,provider)
        for field in ('revision','region','context_window','max_output_tokens','capabilities',
                'privacy_verified','data_policy_note','free_offer','requests_per_minute',
                'requests_per_day','tokens_per_minute','tokens_per_day'):
            setattr(c,field,getattr(payload,field))
        c.terms_verified_at=now() if payload.terms_verified else None
        c.free_verified_at=now() if payload.free_offer and payload.free_verified else None
        c.quota_verified_at=now() if payload.quota_verified else None
        audit(db,ctx['workspace_id'],ctx['user'].id,'model.profile_updated',
              {'provider_id':provider.id,'privacy_verified':c.privacy_verified,
               'quota_verified':payload.quota_verified,'free_verified':bool(c.free_verified_at)})
        db.commit()
        return {'provider':provider_dict(provider),'card':card_dict(c)}

    @app.put('/api/providers/{provider_id}/routing')
    def configure_route(provider_id:str,payload:UpdateRouteProfile,ctx=Depends(identity),db:Session=Depends(get_db)):
        p=within(db,Provider,provider_id,ctx['workspace_id'])
        row=ensure_profile(db,p)
        for field in ('automatic','priority','require_probe','runtime_label','deployment_label'):
            setattr(row,field,getattr(payload,field))
        p.enabled=payload.enabled
        audit(db,p.workspace_id,ctx['user'].id,'model.route_configured',{'provider_id':p.id,**payload.model_dump()})
        db.commit()
        return {'provider':provider_dict(p),'routing':route_dict(db,p)}

    @app.post('/api/providers/{provider_id}/probe')
    def probe_route(provider_id:str,ctx=Depends(identity),db:Session=Depends(get_db)):
        p=within(db,Provider,provider_id,ctx['workspace_id'])
        if not p.enabled:raise HTTPException(409,'Provider is disabled')
        ensure_profile(db,p)
        stamp=now(); identity_hash=fingerprint(p)
        changed=db.execute(update(ModelRouteProfile).where(ModelRouteProfile.provider_id==p.id,
            or_(ModelRouteProfile.probe_at==None,ModelRouteProfile.probe_at<=stamp-timedelta(seconds=30)))
            .values(probe_at=stamp,probe={'status':'pending','fingerprint':identity_hash}))
        if changed.rowcount!=1:raise HTTPException(429,'Probe cooldown: 30 seconds')
        db.commit()
        from .company_authority import owner as company_owner, provider_secret, lock as company_lock
        try:
            company_lock(db, ctx['workspace_id'])
            db.refresh(p)
            company_owner(db, ctx['workspace_id'], ctx['user'].id, stamp)
            provider_secret(db, p)
            if fingerprint(p) != identity_hash or not p.enabled:
                raise PreflightError('Provider changed before endpoint probe')
        except PreflightError as exc:
            raise HTTPException(409, str(exc)) from None
        db.expunge(p)
        db.commit()
        report={**discover_model(p,settings),'fingerprint':identity_hash}
        current=within(db,Provider,provider_id,ctx['workspace_id'])
        if fingerprint(current)!=identity_hash or not current.enabled:
            report={'status':'unavailable','reason':'Provider changed or disabled during probe','fingerprint':identity_hash}
        changed=db.execute(update(ModelRouteProfile).where(ModelRouteProfile.provider_id==provider_id,
            ModelRouteProfile.probe_at==stamp).values(probe=report,probe_at=now()))
        if changed.rowcount!=1:raise HTTPException(409,'Probe superseded')
        audit(db,current.workspace_id,ctx['user'].id,'model.route_probed',{'provider_id':provider_id,'status':report['status']})
        db.commit()
        return route_dict(db,current)

    @app.get('/api/model-usage')
    def model_usage(ctx=Depends(identity),db:Session=Depends(get_db)):
        return [usage_dict(x) for x in db.scalars(select(ModelUsage).where(
            ModelUsage.workspace_id==ctx['workspace_id']).order_by(ModelUsage.created_at.desc()).limit(100)).all()]

    @app.get('/api/economics')
    def economics(ctx=Depends(identity),db:Session=Depends(get_db)):
        w=ctx['workspace_id']; policy=ensure_policy(db,w)
        _,day,month=__import__('aiceo.modelhub',fromlist=['period_keys']).period_keys()
        buckets=db.scalars(select(SpendBucket).where(SpendBucket.scope=='workspace',
               SpendBucket.scope_id==w,SpendBucket.period.in_(['day','month']),
               SpendBucket.window_key.in_([day,month]))).all()
        spends={b.period:{'held_micro':b.held_micro,'spent_micro':b.spent_micro} for b in buckets}
        info={'workspace_daily_micro':policy.workspace_daily_micro,
                    'workspace_monthly_micro':policy.workspace_monthly_micro,
                    'agent_daily_micro':policy.agent_daily_micro,
                    'agent_monthly_micro':policy.agent_monthly_micro}
        db.rollback()
        return {'policy':info,
                'workspace_usage':spends,
                'note':'Ledger totals include settled actual charges and conservative held amounts. They are not invoices.'}

    @app.put('/api/economics/policy')
    def set_economics_policy(payload:UpdateSpendPolicy,ctx=Depends(identity),db:Session=Depends(get_db)):
        p=ensure_policy(db,ctx['workspace_id'])
        for key,val in payload.model_dump().items():setattr(p,key,val)
        audit(db,ctx['workspace_id'],ctx['user'].id,'economics.policy_updated',payload.model_dump())
        db.commit()
        return {'policy':payload.model_dump()}

    @app.get("/api/runs")
    def runs(ctx=Depends(identity),db:Session=Depends(get_db)):
        return [run_dict(x) for x in db.scalars(select(Run).where(Run.workspace_id==ctx["workspace_id"])
                          .order_by(Run.created_at.desc()).limit(200)).all()]

    @app.post("/api/runs",status_code=201)
    def add_run(payload:CreateRun,ctx=Depends(identity),db:Session=Depends(get_db)):
        try:
            r=create_run(db,ctx["workspace_id"],ctx["user"].id,payload.project_id,payload.agent_id,
                         payload.provider_id,payload.objective,payload.kind,payload.max_output_tokens,
                         payload.privacy_class,payload.required_capabilities,payload.use_project_memory,
                         governance_request_id=payload.governance_request_id)
            db.commit()
            return run_dict(r)
        except Exception:
            db.rollback()
            raise

    @app.get("/api/runs/{run_id}")
    def get_run(run_id:str,ctx=Depends(identity),db:Session=Depends(get_db)):
        run=within(db,Run,run_id,ctx["workspace_id"])
        reservation=db.scalar(select(Reservation).where(Reservation.run_id==run.id))
        from .models import AgentExecutionStep
        internal_step=db.get(AgentExecutionStep,run.id)
        return {**run_dict(run),"routing_receipt":receipt_dict(db,run),"agent_execution_id":internal_step.execution_id if internal_step else None,"reservation":{"status":reservation.status,
            "maximum_micro_usd":reservation.maximum_micro_usd,"actual_micro_usd":reservation.actual_micro_usd}}

    @app.post("/api/runs/{run_id}/cancel")
    def cancel_run(run_id:str,ctx=Depends(identity),db:Session=Depends(get_db)):
        run=within(db,Run,run_id,ctx["workspace_id"])
        cancel_queued(db,run,ctx["user"].id)
        db.commit()
        return {"ok":True}

    @app.post("/api/runs/{run_id}/propose-publish",status_code=201)
    def request_publication(run_id:str,ctx=Depends(identity),db:Session=Depends(get_db)):
        run=within(db,Run,run_id,ctx["workspace_id"])
        approval=propose_publish(db,run,ctx["user"].id)
        db.commit()
        return approval_dict(approval)

    @app.get("/api/approvals")
    def approvals(ctx=Depends(identity),db:Session=Depends(get_db)):
        return [approval_dict(x) for x in db.scalars(select(Approval).where(Approval.workspace_id==ctx["workspace_id"])
                              .order_by(Approval.created_at.desc()).limit(200)).all()]

    @app.post("/api/approvals/{approval_id}/decision")
    def approval_decision(approval_id:str,payload:Decision,ctx=Depends(identity),db:Session=Depends(get_db)):
        # Lock row for concurrent approvals on PostgreSQL.
        approval=db.scalar(select(Approval).where(Approval.id==approval_id,
                         Approval.workspace_id==ctx["workspace_id"]).with_for_update())
        if approval is None:
            raise HTTPException(404,"Resource not found")
        approval=decide_publish(db,approval,ctx["user"].id,payload.payload_hash,payload.decision)
        db.commit()
        return approval_dict(approval)

    @app.get("/api/audit")
    def audit_log(ctx=Depends(identity),db:Session=Depends(get_db)):
        return [{"id":a.id,"event_type":a.event_type,"payload":a.payload,"run_id":a.run_id,
                 "created_at":a.created_at} for a in db.scalars(select(AuditEvent)
                     .where(AuditEvent.workspace_id==ctx["workspace_id"])
                     .order_by(AuditEvent.created_at.desc(),AuditEvent.id.desc()).limit(100)).all()]

    @app.post('/api/projects/{project_id}/artifacts',status_code=201)
    def create_artifact(project_id:str,payload:NewArtifact,request:Request,
                        ctx=Depends(identity),db:Session=Depends(get_db)):
        project=within(db,Project,project_id,ctx['workspace_id'])
        try:
            data=b64decode(payload.content_base64,validate=True)
        except (ValueError,B64Error):
            raise HTTPException(422,'Invalid base64 content')
        if not data or len(data)>1_000_000:
            raise HTTPException(413,'Artifact must be between 1 byte and 1 MB')
        run=None
        if payload.run_id:
            run=within(db,Run,payload.run_id,ctx['workspace_id'])
            if run.project_id!=project_id:
                raise HTTPException(403,'Run does not belong to the selected project')
        filename=Path(payload.filename.replace('\\','/')).name
        filename=re.sub(r'[^a-zA-Z0-9._ -]','_',filename).strip('. ')
        if not filename:raise HTTPException(422,'Invalid filename')
        digest=request.app.state.artifact_store.save(data)
        a=StoredArtifact(workspace_id=ctx['workspace_id'],project_id=project.id,
            run_id=run.id if run else None,sha256=digest,byte_size=len(data),
            filename=filename,content_type=payload.content_type)
        db.add(a);db.flush()
        audit(db,ctx['workspace_id'],ctx['user'].id,'artifact.created',
              {'artifact_id':a.id,'digest':digest,'bytes':len(data)})
        db.commit()
        return {'id':a.id,'project_id':project.id,'sha256':a.sha256,
                'byte_size':a.byte_size,'filename':a.filename,'created_at':a.created_at}

    @app.get('/api/projects/{project_id}/artifacts')
    def project_artifacts(project_id:str,ctx=Depends(identity),db:Session=Depends(get_db)):
        within(db,Project,project_id,ctx['workspace_id'])
        return [{'id':a.id,'project_id':a.project_id,'filename':a.filename,
                 'sha256':a.sha256,'byte_size':a.byte_size,'created_at':a.created_at}
                for a in db.scalars(select(StoredArtifact).where(
                    StoredArtifact.workspace_id==ctx['workspace_id'],
                    StoredArtifact.project_id==project_id).order_by(StoredArtifact.created_at.desc()).limit(200)).all()]

    @app.get('/api/artifacts/{artifact_id}/download')
    def artifact_download(artifact_id:str,request:Request,ctx=Depends(identity),db:Session=Depends(get_db)):
        a=within(db,StoredArtifact,artifact_id,ctx['workspace_id'])
        within(db,Project,a.project_id,ctx['workspace_id'])
        try:content=request.app.state.artifact_store.read(a.sha256)
        except (FileNotFoundError,ValueError):
            raise HTTPException(503,'Stored artifact failed integrity verification')
        return Response(content=content,media_type='application/octet-stream',headers={
            'Content-Disposition':f'attachment; filename="{a.filename}"',
            'X-Artifact-SHA256':a.sha256})

    @app.post('/api/runs/{run_id}/reconcile-billing')
    def reconcile_billing(run_id:str,payload:ReconcileBilling,ctx=Depends(identity),db:Session=Depends(get_db)):
        run=within(db,Run,run_id,ctx['workspace_id'])
        answer=reconcile(db,run,ctx['user'].id,**payload.model_dump())
        db.commit()
        return answer

    @app.get('/api/workflows')
    def list_workflows(ctx=Depends(identity),db:Session=Depends(get_db)):
        return [workflow_view(w) for w in db.scalars(select(Workflow).where(
            Workflow.workspace_id==ctx['workspace_id']).order_by(Workflow.created_at.desc()).limit(200)).all()]

    @app.get('/api/workflows/{workflow_id}')
    def workflow_detail(workflow_id:str,ctx=Depends(identity),db:Session=Depends(get_db)):
        w=within(db,Workflow,workflow_id,ctx['workspace_id'])
        checkpoints=db.scalars(select(WorkflowCheckpoint).where(
            WorkflowCheckpoint.workflow_id==w.id).order_by(WorkflowCheckpoint.seq)).all()
        outbox=db.scalar(select(OutboxMessage).where(OutboxMessage.workflow_id==w.id))
        return {**workflow_view(w),'checkpoints':[checkpoint_view(c) for c in checkpoints],
                'outbox':{'state':outbox.state,'attempt':outbox.attempt,
                          'error':outbox.error} if outbox else None}

    @app.post('/api/workflows/{workflow_id}/cancel')
    def stop_workflow(workflow_id:str,ctx=Depends(identity),db:Session=Depends(get_db)):
        w=within(db,Workflow,workflow_id,ctx['workspace_id'])
        run=within(db,Run,w.run_id,ctx['workspace_id'])
        if run.status=='queued':
            cancel_queued(db,run,ctx['user'].id)
            status='cancelled_before_dispatch'
        else:
            status=cancel_request(db,run)
            audit(db,ctx['workspace_id'],ctx['user'].id,'workflow.cancel_requested',
                  {'outcome':status},run.id)
        db.commit()
        return {'id':w.id,'cancel_requested':True,'status':status}

    @app.get('/api/actions')
    def actions(ctx=Depends(identity),db:Session=Depends(get_db)):
        return [{'id':a.id,'operation':a.operation,'status':a.status,
                 'project_id':a.project_id,'run_id':a.run_id,
                 'approval_id':a.approval_id,'payload_hash':a.payload_hash,
                 'receipt':a.receipt,'created_at':a.created_at}
                for a in db.scalars(select(ActionLedger).where(
                    ActionLedger.workspace_id==ctx['workspace_id'])
                    .order_by(ActionLedger.created_at.desc()).limit(200)).all()]

    @app.get("/api/capabilities")
    def capabilities(ctx=Depends(identity)):
        return {"competitive_benchmarking":True,"competitive_matched_task_contracts":True,"competitive_independent_superiority_proof":False,"competitive_external_agents_executed_by_dashboard":False,"local_first_optimization":True,"local_hardware_resource_profiles":True,"local_offline_only_model_routes":True,"local_cuda_free_memory_observation":True,"local_metal_resource_qualified":False,"local_real_model_verified":False,"local_global_resource_reservation":False,"installation_configuration":True,"guided_local_setup":True,"docker_fresh_install_config":True,"installation_disposable_task_smoke":True,"installation_real_provider_qualified":False,"installation_cross_platform_qualified":False,"performance_engineering":True,"performance_company_scoped_metrics":True,"performance_source_scan_bounded":True,"performance_load_benchmark_cli":True,"performance_fleet_qualified":False,"security_qualification":True,"security_source_secret_scan":True,"security_direct_dependency_sbom":True,"security_threat_model":True,"security_production_qualified":False,"security_external_pentest_executed":False,"security_transitive_cve_scan_complete":False,"independent_verification":True,"verification_fixed_run_checks":True,"verification_separate_reviewer":True,"verification_source_freshness_gate":True,"verification_auto_real_world_correctness":False,"verification_external_test_execution":False,"verification_auto_publish":False,"advanced_governance":True,"governance_policy_as_code":True,"governance_separation_of_duties":True,"governance_native_scoped_enforcement":True,"governance_global_all_actions_enforced":False,"governance_approvals_self_authorize_actions":False,"organizational_optimization":True,"optimization_observational_source_lineage":True,"optimization_owner_approved_experiments":True,"optimization_rollback_planning":True,"optimization_automatic_changes":False,"optimization_independently_verified_outcomes":False,"executive_reporting":True,"executive_on_demand_briefings":True,"executive_scheduled_private_inbox":True,"executive_source_lineage":True,"executive_optional_local_voice":True,"executive_external_delivery":False,"executive_independent_business_verification":False,"interview_engine":True,"interview_candidate_portal":True,"interview_explicit_consent":True,"interview_structured_transcript":True,"interview_human_only_review":True,"interview_optional_local_voice":True,"interview_auto_hiring":False,"interview_automated_scoring":False,"interview_external_invite_dispatch":False,"recruitment_center":True,"recruitment_manual_job_review":True,"recruitment_cv_literal_extraction":True,"recruitment_human_only_decisions":True,"recruitment_candidate_access_erasure":True,"recruitment_external_job_posting":False,"recruitment_auto_ranking":False,"recruitment_automated_hiring":False,"recruitment_candidate_portal":False,"customer_operations":True,"customer_ticket_triage":True,"customer_sla_tracking":True,"customer_public_knowledge_citations":True,"customer_owner_review":True,"customer_manual_delivery_attestation":True,"customer_external_dispatch":False,"customer_automatic_refunds":False,"customer_external_delivery_verified":False,"marketing_operations":True,"marketing_owner_review":True,"marketing_seo_planning":True,"marketing_manual_attribution":True,"marketing_external_publishing":False,"marketing_bulk_messaging":False,"marketing_engagement_verified":False,"sales_operations":True,"sales_lead_deduplication":True,"sales_consent_suppression":True,"sales_owner_approval":True,"sales_smtp_manual_dispatch":True,"sales_smtp_configured":__import__("aiceo.sales_operations",fromlist=["smtp_configured"]).smtp_configured(),"sales_auto_outreach":False,"sales_external_delivery_verified":False,"sales_revenue_independently_verified":False,"product_innovation":True,"product_owner_review":True,"product_requirements_traceable":True,"product_internal_release_authority":True,"product_external_deployment":False,"product_automatic_outreach":False,"product_independent_qa_certified":False,"risk_intelligence":True,"risk_owner_review":True,"risk_source_provenance":True,"risk_internal_escalation":True,"risk_actual_hard_controls_override":False,"risk_external_alert_delivery":False,"risk_background_monitoring":False,"risk_simulated_probabilities_validated":False,"business_intelligence":True,"bi_owner_review":True,"bi_reproducible_lineage":True,"bi_fresh_master_sql":True,"bi_external_data_verified":False,"bi_arbitrary_sql_enabled":False,"bi_autonomous_actions":False,"financial_intelligence":True,"financial_intelligence_owner_review":True,"financial_intelligence_real_payments":False,"financial_intelligence_verified_bank_balances":False,"financial_intelligence_automatic_fx":False,"market_intelligence":True,"market_owner_source_review":True,"market_original_research_citations":True,"market_scheduled_assist":True,"market_autonomous_web_fetch":False,"market_independent_truth_verified":False,"market_outreach_enabled":False,"market_new_spending_ledger":False,"opportunity_discovery":True,"opportunity_experiment_owner_review":True,"opportunity_external_contact_enabled":False,"opportunity_model_budget_reserved":False,"opportunity_independent_demand_verified":False,"corporate_strategy":True,"corporate_strategy_requires_owner_review":True,"corporate_strategy_external_autonomy":False,"corporate_strategy_real_market_outcomes_verified":False,"executive_decisions":True,"executive_owner_review_required":True,"executive_external_actions_enabled":False,"executive_business_outcomes_independently_verified":False,"corporate_financial_control":True,"corporate_owner_reviewed_expenses":True,"corporate_finance_csv_import":True,"corporate_finance_external_connectors_enabled":False,"corporate_finance_real_payments":False,"workforce_intelligence":True,"owner_reviewed_capacity":True,"evidence_backed_allocation_recommendations":True,"human_workforce_management":True,"permanent_employee_numbers":True,"human_task_review":True,"organization_management":True,"organization_role_delegation_limited":True,"multi_company":True,"company_membership_controls":True,"company_scope_fencing":True,
                "reviewed_company_metadata_export":True,"logical_company_deletion":True,
                "durable_schedules":True,"schedule_timezone_preview":True,"event_automation":True,
                "research_model_draft":True,"studio_model_plan":True,"real_openai_compatible_inference":True,
                "project_artifact_approval":True,"durable_database_queue":True,
                "actual_web_research":False,"owner_public_http_research":True,"interactive_browser_qualified":False,"autonomous_file_editing":False,"studio_git_workspaces":True,"reviewed_git_operations":True,"optional_github_draft_pr":True,"remote_git_push":False,"repository_intelligence":True,"reviewed_software_engineering":True,"static_testing_diagnostics":True,"reviewed_repair_workflow":True,"isolated_test_repair_qualified":False,
                "studio_change_review":True,"studio_zip_import":True,"studio_approved_export":True,
                "studio_isolated_build_verified":False,"studio_live_react_preview":False,"sandboxed_code_execution":False,"experimental_sandbox_adapter":True,"separate_execution_service":True,"execution_isolation_qualified":False,"project_knowledge":True,"lexical_retrieval":True,"approved_memory_tools":True,"mcp_connectors":True,"universal_tool_registry":True,"owner_application_json_connectors":True,"signed_application_callbacks":True,"autonomous_application_connectors":False,"a2a_owner_text_0_3":True,"autonomous_external_tools":False,
                "openhands":False,"langgraph":False,"live_provider_verified":False,
                "multi_tenant_public_signup":False,"ceo_control_loop":True,"ceo_evidence_registry":True,
                "ceo_csv_vendor_import":True,"ceo_deterministic_scoring":True,"ceo_model_delegation":True,
                "ceo_live_web_search":False,"ceo_autonomous_external_actions":False,"model_capacity_registry":True,
                "atomic_quota_admission":True,"daily_monthly_spend_controls":True,
                "workspace_model_routing":True,"priority_model_routing":True,"owner_model_discovery":True,"structured_json_inference":True,"routing_provenance":True,"versioned_schema":True,"scoped_artifact_store":True,
                "autonomous_read_tool_execution":True,"native_workflow_graphs":True,"durable_graph_controls":True,"native_agent_mailboxes":True,"native_workforce_collaboration":True,"corporate_memory":True,"versioned_procedural_skills":True,"versioned_document_ingestion":True,"source_relationship_graph":True,"local_turn_voice":True,"voice_streaming":False,"reviewed_external_channels":True,"autonomous_external_messaging":False,"provider_authenticated_channel_ingress":True,"channel_notification_routes":True,"authorized_fixed_status_notifications":True,"runtime_contract_v1":True,"native_runtime_dispatch":True,"runtime_idempotent_submission":True,"workflow_outbox":True,"workflow_checkpoints":True,"action_ledger":True,"real_provider_verified":False,"operator_encrypted_disaster_recovery":True,"tenant_database_backup_download":False,"sqlite_recovery_rehearsal_local":True,"postgres_recovery_live_verified":False,"recovery_automatic_global_quiescence":False}

    @app.get("/interview")
    def candidate_interview():
        return FileResponse(STATIC / "interview.html", headers={"Cache-Control": "no-store"})

    @app.get("/")
    def root():
        return FileResponse(STATIC / "index.html")

    from .execution_api import router as environment_router
    app.include_router(environment_router)
    app.include_router(ceo_router)
    app.include_router(milestone5_router)
    from .repository_api import router as repository_router
    app.include_router(repository_router)
    app.include_router(studio_router)
    from .engineering_api import router as engineering_router
    from .diagnostics_api import router as diagnostics_router
    app.include_router(engineering_router)
    app.include_router(diagnostics_router)
    from .git_api import router as git_router
    app.include_router(git_router)
    from .release_api import router as release_router
    app.include_router(release_router)
    from .research_api import router as research_router
    app.include_router(research_router)
    from .research_agent_api import router as research_agent_router
    app.include_router(research_agent_router)
    from .computer_api import router as computer_router
    app.include_router(computer_router)
    from .application_api import router as application_router
    app.include_router(application_router)
    from .conversation_api import router as conversation_router
    app.include_router(conversation_router)
    from .voice_api import router as voice_router
    app.include_router(voice_router)
    from .channel_api import router as channel_router
    app.include_router(channel_router)
    from .channel_ingress import router as channel_ingress_router
    app.include_router(channel_ingress_router)
    from .channel_notifications import router as channel_notifications_router
    app.include_router(channel_notifications_router)
    from .scheduling_api import router as scheduling_router
    app.include_router(scheduling_router)
    from .event_api import router as event_router
    app.include_router(event_router)
    from .operations_api import router as operations_router
    app.include_router(operations_router)
    from .company_api import router as company_router
    app.include_router(company_router)
    from .organization_api import router as organization_router
    app.include_router(organization_router)
    app.include_router(workforce_router)
    app.include_router(human_workforce_router)
    app.include_router(objectives_router)
    app.include_router(portfolio_router)
    app.include_router(intelligence_router)
    app.include_router(finance_router)
    app.include_router(executive_router)
    app.include_router(strategy_router)
    app.include_router(opportunity_router)
    app.include_router(market_router)
    app.include_router(financial_intelligence_router)
    app.include_router(business_intelligence_router)
    app.include_router(risk_intelligence_router)
    app.include_router(product_innovation_router)
    app.include_router(sales_operations_router)
    app.include_router(marketing_operations_router)
    app.include_router(customer_operations_router)
    app.include_router(recruitment_router)
    app.include_router(interview_owner_router)
    app.include_router(interview_guest_router)
    app.include_router(executive_reporting_router)
    app.include_router(optimization_router)
    app.include_router(governance_router)
    app.include_router(independent_verification_router)
    app.include_router(security_qualification_router)
    app.include_router(performance_router)
    app.include_router(local_first_router)
    app.include_router(competitive_benchmarking_router)
    app.include_router(runtime_router)
    app.include_router(agent_router)
    app.include_router(graph_router)
    app.include_router(communication_router)
    app.include_router(collaboration_router)
    app.include_router(memory_router)
    app.include_router(skills_router)
    app.mount("/static",StaticFiles(directory=str(STATIC)),name="static")
    return app


app=create_app()
