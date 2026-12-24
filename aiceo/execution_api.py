"""Owner-scoped execution receipts and reconciliation. No independent task queue."""
from __future__ import annotations
import os
from fastapi import APIRouter,Depends,HTTPException,Request
from sqlalchemy import select,update
from sqlalchemy.orm import Session
from .security import identity,get_db
from .services import within,audit
from .models import EnvironmentExecution,Project,ToolInvocation,StudioCheck,now
from .execution_protocol import RunnerClient,ExecutionDenied,digest,configured,validate_spec

router=APIRouter(prefix='/api/environments')

def new_receipt(db,workspace,project,actor,key,spec,*,tool=None,check=None):
    from .company_authority import owner_http
    owner_http(db,workspace,actor)
    within(db,Project,project,workspace)
    validate_spec(spec)
    record=EnvironmentExecution(workspace_id=workspace,project_id=project,actor_id=actor,request_key=key,
                                spec_sha256=digest(spec),tool_invocation_id=tool,studio_check_id=check,state='admitted')
    db.add(record);db.flush();return record

def view(r):
    valid=r.receipt is None or r.receipt_sha256==digest(r.receipt)
    return {'id':r.id,'project_id':r.project_id,'tool_invocation_id':r.tool_invocation_id,'studio_check_id':r.studio_check_id,
            'state':r.state if valid else 'integrity_error','spec_sha256':r.spec_sha256,'receipt':r.receipt if valid else None,
            'receipt_sha256':r.receipt_sha256,'integrity_valid':valid,'created_at':r.created_at,'updated_at':r.updated_at,
            'requires_inspection':r.state in ('admitted','unknown') or not valid}

def settle(db,rid,reply):
    # The runner response has already been authenticated and bound to the request by RunnerClient.
    r=db.get(EnvironmentExecution,rid)
    if r is None or reply.get('run_id')!=rid or reply.get('spec_sha256')!=r.spec_sha256:raise ExecutionDenied('Runner receipt identity mismatch')
    if r.receipt is not None and r.receipt_sha256!=digest(r.receipt):raise ExecutionDenied('Stored receipt integrity mismatch')
    state=reply.get('state');result=reply.get('result')
    if state=='started':return r
    if state not in ('finished','unknown') or not isinstance(result,dict) or type(result.get('cleanup_verified')) is not bool:raise ExecutionDenied('Invalid runner result')
    if state=='finished' and not result['cleanup_verified']:raise ExecutionDenied('Invalid cleanup claim')
    if result.get('status') not in ('PASS','FAIL','ERROR','NOT_RUN','CANCELLED','TIMEOUT','UNKNOWN','INTERRUPTED'):raise ExecutionDenied('Unknown execution outcome')
    if result['status']=='PASS' and result.get('exit_code')!=0:raise ExecutionDenied('Invalid success receipt')
    if r.state=='finished':return r
    receipt={k:reply[k] for k in ('run_id','spec_sha256','state','result')}
    # A late response cannot overwrite a finished record. Unknown cleanup can be reconciled, never replayed.
    won=db.execute(update(EnvironmentExecution).where(EnvironmentExecution.id==rid,EnvironmentExecution.state.in_(['admitted','unknown'])).values(state=state,receipt=receipt,receipt_sha256=digest(receipt),updated_at=now())).rowcount
    if won:
        audit(db,r.workspace_id,r.actor_id,'environment.'+state,{'execution_id':rid,'status':result['status'],'cleanup_verified':result['cleanup_verified']})
    db.commit();db.expire_all();return db.get(EnvironmentExecution,rid)

def mark_unknown(db,rid):
    db.rollback();r=db.get(EnvironmentExecution,rid)
    if r is not None and r.state=='admitted':
        if db.execute(update(EnvironmentExecution).where(EnvironmentExecution.id==rid,EnvironmentExecution.state=='admitted').values(state='unknown',updated_at=now())).rowcount:
            audit(db,r.workspace_id,r.actor_id,'environment.unknown',{'execution_id':rid,'reason':'Runner transport or receipt unavailable'})
    db.commit();db.expire_all()

def dispatch(db,rid,spec):
    db.rollback()  # admission is already durable; do not hold DB locks over runner I/O.
    from .company_authority import owner
    from .gateway import PreflightError
    record=db.get(EnvironmentExecution,rid)
    if record is None or record.state!='admitted' or record.spec_sha256!=digest(spec):
        raise ExecutionDenied('Runner admission is unavailable or already dispatched')
    project=db.get(Project,record.project_id)
    origin=db.get(ToolInvocation,record.tool_invocation_id) if record.tool_invocation_id else db.get(StudioCheck,record.studio_check_id)
    if (project is None or project.workspace_id!=record.workspace_id or origin is None or
            origin.workspace_id!=record.workspace_id or
            (record.tool_invocation_id and origin.project_id!=record.project_id)):
        raise ExecutionDenied('Runner company origin scope changed')
    try:owner(db,record.workspace_id,record.actor_id,record.created_at)
    except PreflightError:raise ExecutionDenied('Company runner authority revoked before dispatch') from None
    db.rollback()
    try:
        response=RunnerClient().run(rid,spec)
        return settle(db,rid,response)
    except (ExecutionDenied,ValueError,TypeError):
        mark_unknown(db,rid);raise ExecutionDenied('Runner outcome unavailable; inspect execution receipt, do not replay') from None

def sync_origin(db,r):
    """Repair the existing authority after a lost API response. Never execute again."""
    if r.state!='finished' or not r.receipt or r.receipt_sha256!=digest(r.receipt):return
    result=r.receipt['result'];status=result['status']
    if r.tool_invocation_id:
        call=db.get(ToolInvocation,r.tool_invocation_id)
        if call and not call.tool_id.startswith(('research.','desktop.')) and call.state in ('started','outcome_unknown'):
            call.state='completed' if status in ('PASS','FAIL') else 'denied'
            call.result={'environment_execution_id':r.id,'sha256':digest(result),'not_retained':'local_output_in_environment_receipt'}
            call.error=None if call.state=='completed' else 'Runner operation did not complete normally'
            call.finished_at=now()
    if r.studio_check_id:
        check=db.get(StudioCheck,r.studio_check_id)
        if check and check.status in ('RUNNING','ERROR'):
            check.status=status if status in ('PASS','FAIL','NOT_RUN') else 'ERROR'
            check.exit_code=result.get('exit_code');check.stdout=result.get('stdout','');check.stderr=result.get('stderr') or result.get('reason') or '';check.runtime=result.get('runtime','unavailable')
    db.commit()

@router.get('/doctor')
def doctor(ctx=Depends(identity)):
    from .sandbox import DockerSandbox
    from .studio_runner import doctor as studio_doctor
    return {'protocol':'aiceo-execution-v1','transport':'local_unix_socket','configured':configured(),'python':DockerSandbox(enabled=os.getenv('AI_CEO_SANDBOX_EXPERIMENTAL')=='1').doctor(),'studio':studio_doctor(),'remote_supported':False,'native_host_execution':False,'isolation_qualified':False}

@router.get('/executions')
def executions(project_id:str,ctx=Depends(identity),db:Session=Depends(get_db)):
    within(db,Project,project_id,ctx['workspace_id'])
    return [view(r) for r in db.scalars(select(EnvironmentExecution).where(EnvironmentExecution.workspace_id==ctx['workspace_id'],EnvironmentExecution.project_id==project_id).order_by(EnvironmentExecution.created_at.desc()).limit(100)).all()]

@router.get('/executions/{rid}')
def detail(rid:str,ctx=Depends(identity),db:Session=Depends(get_db)):
    return view(within(db,EnvironmentExecution,rid,ctx['workspace_id']))

@router.post('/executions/{rid}/reconcile')
@router.post('/executions/{rid}/cancel')
def reconcile_or_cancel(rid:str,request:Request,ctx=Depends(identity),db:Session=Depends(get_db)):
    r=within(db,EnvironmentExecution,rid,ctx['workspace_id']);actor=ctx['user'].id;workspace=r.workspace_id
    if not view(r)['integrity_valid']:raise HTTPException(409,'Execution receipt integrity failed')
    if r.state in ('finished','not_dispatched'):sync_origin(db,r);return view(r)
    action='cancel' if request.url.path.endswith('/cancel') else 'status'
    db.rollback()
    try:
        response=RunnerClient().call(action,run_id=rid);r=settle(db,rid,response);sync_origin(db,r)
    except (ExecutionDenied,ValueError,TypeError):raise HTTPException(503,'Runner status unavailable; original execution will not be replayed') from None
    if action=='cancel':audit(db,workspace,actor,'environment.cancel_requested',{'execution_id':rid,'accepted':response.get('cancellation_requested',False)});db.commit()
    return {**view(r),'cancellation_requested':response.get('cancellation_requested',False)}
