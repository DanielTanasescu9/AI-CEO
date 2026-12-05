"""Native team coordination on canonical agent runs. All offers consume fixed,
non-reusable allocations. Team state never authorizes tools or provider access.
Team locks serialize offers and scheduling; worker calls remain outside locks.
"""
from datetime import timezone,timedelta
import json
from fastapi import HTTPException
from sqlalchemy import select,update
from sqlalchemy.exc import IntegrityError
from .models import CollaborationTeam as Team,TeamAssignment as Task,AgentExecution,Agent,Provider,Project,Membership,now
from .services import within,audit
from .workflows import canonical_hash
from .gateway import PreflightError
from .team_tools import Offer,TOOLS
from .read_tools import READ_TOOLS

ACTIVE=('pending','running')
MAX_TASKS=24


def deny(reason='Team authority unavailable'):
    raise PreflightError(reason)


def utc(d):return d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d


def rows(db,t):
    return db.scalars(select(Task).where(Task.team_id==t.id).order_by(Task.created_at,Task.id)).all()


def lock(db,id,w=None):
    q=update(Team).where(Team.id==id)
    if w is not None:q=q.where(Team.workspace_id==w)
    if db.execute(q.values(revision=Team.revision+1)).rowcount!=1:return None
    return db.get(Team,id,populate_existing=True)


def member(db,t,id):
    m=t.config['members'].get(id)
    if not m or not m['enabled']:deny('Team membership revoked or unavailable')
    member_agent=within(db,Agent,id,t.workspace_id)
    from .workforce import guard as workforce_guard, guard_origin
    try:
        guard_origin(db,t.workspace_id,member_agent.id,t.created_at)
        workforce_guard(db,member_agent,project_id=t.project_id,provider_id=m['provider_id'])
    except PreflightError: deny('Agent disabled or workforce authority revoked')
    provider=within(db,Provider,m['provider_id'],t.workspace_id)
    if not provider.enabled or provider.category!='local':deny('Team requires enabled local model provider')
    return m


def authority(db,t):
    from .company_authority import owner_http
    owner_http(db,t.workspace_id,t.actor_id,t.created_at)
    if t.state!='active' or now()>=utc(t.deadline):deny('Team is stopped or expired')
    within(db,Project,t.project_id,t.workspace_id)
    if not db.scalar(select(Membership.id).where(Membership.workspace_id==t.workspace_id,Membership.user_id==t.actor_id,Membership.role=='owner')):deny('Team owner authority revoked')


def scoped(db,t,id):
    a=db.get(Task,id)
    if not a or a.team_id!=t.id:raise HTTPException(404,'Team assignment not found')
    return a


def spec_hash(a):
    return canonical_hash({'agent_id':a.agent_id,'parent_id':a.parent_id,'spec':a.spec,'depth':a.depth})


def check_task(db,t,a):
    if a.cancel_requested:deny('Assignment cancellation requested')
    if a.team_id!=t.id or not 0<=a.depth<=t.config['max_depth'] or spec_hash(a)!=a.request_hash:deny('Assignment integrity mismatch')
    m=member(db,t,a.agent_id)
    if m['execution']!=a.spec['execution'] or m['provider_id']!=a.spec['provider_id']:deny('Member configuration changed')
    if a.parent_id:
        p=scoped(db,t,a.parent_id)
        if a.depth!=p.depth+1 or p.state not in ('running','completed') or check_task(db,t,p)['role']!='manager':deny('Delegation authority changed')
    elif a.depth!=0:deny('Invalid root assignment')
    return m


def offer(db,t,payload,parent=None):
    authority(db,t)
    m=member(db,t,payload.agent_id)
    ancestors=set();depth=0
    if parent:
        if parent.team_id!=t.id or parent.state!='running' or (parent.negotiation or {}).get('decision')!='accept' or check_task(db,t,parent)['role']!='manager':deny('Only an accepting manager can delegate')
        depth=parent.depth+1
        p=parent
        while p:
            if p.agent_id in ancestors:deny('Delegation cycle')
            ancestors.add(p.agent_id)
            p=scoped(db,t,p.parent_id) if p.parent_id else None
        if payload.agent_id in ancestors or depth>t.config['max_depth']:deny('Delegation cycle or depth limit')
    deps=list(payload.dependencies)
    if len(set(deps))!=len(deps):raise HTTPException(422,'Duplicate dependencies')
    if payload.review_target and payload.review_target not in deps:deps.append(payload.review_target)
    if len(deps)>4:raise HTTPException(422,'At most four dependencies')
    for id in deps:
        d=scoped(db,t,id)
        if d.state in ('failed','cancelled','declined','counter','uncertain'):deny('Dependency unavailable')
    if payload.review_target and scoped(db,t,payload.review_target).agent_id==payload.agent_id:deny('Peer reviewer must differ from producer')
    spec={'objective':payload.objective,'acceptance':payload.acceptance,'dependencies':deps,'review_target':payload.review_target,'provider_id':m['provider_id'],'execution':m['execution']}
    a=Task(team_id=t.id,agent_id=payload.agent_id,parent_id=parent.id if parent else None,request_key=payload.idempotency_key,spec=spec,depth=depth)
    a.request_hash=spec_hash(a)
    old=db.scalar(select(Task).where(Task.team_id==t.id,Task.request_key==a.request_key))
    if old:
        if old.request_hash!=a.request_hash:raise HTTPException(409,'Assignment key reused with changed request')
        return old,False
    assignments=rows(db,t)
    if len(assignments)>=MAX_TASKS:deny('Team assignment count limit')
    for k,total in [('max_cost_micro','cost_cap_micro'),('max_total_tokens','token_cap')]:
        if sum(x.spec['execution'][k] for x in assignments)+m['execution'][k]>t.config[total]:deny('Shared team allocation exhausted')
    db.add(a);db.flush()
    audit(db,t.workspace_id,t.actor_id if not parent else None,'team.offer',{'team_id':t.id,'assignment_id':a.id,'parent_id':a.parent_id,'agent_id':a.agent_id,'request_hash':a.request_hash})
    return a,True


def linked(db,job):
    return db.scalar(select(Task).where(Task.execution_id==job.id))


def source(db,t,a,recipient,seen=None,memo=None):
    from . import agent_engine as ae
    seen=set() if seen is None else seen
    memo={} if memo is None else memo
    if a.id in seen:deny('Cyclic source graph')
    key=(a.id,recipient.id)
    if key in memo:return memo[key]
    check_task(db,t,a)
    job=db.get(AgentExecution,a.execution_id)
    if (a.state!='completed' or not job or job.state!='completed' or job.project_id!=t.project_id or job.workspace_id!=t.workspace_id or job.agent_id!=a.agent_id or job.actor_id!=t.actor_id or job.provider_id!=a.spec['provider_id'] or job.config!=a.spec['execution'] or canonical_hash(job.result)!=a.result_hash):deny('Source result unavailable or changed')
    if a.review and (a.review.get('reviewer_agent_id')!=a.agent_id or not any(st.run_id==a.review.get('run_id') and (st.observation or {}).get('status')=='ok' and (st.observation or {}).get('result')==a.review for st in ae.steps(db,job))):deny('Review provenance mismatch')
    if a.review and a.review['verdict']=='revise' and (a.resolution or {}).get('decision')!='accept':deny('Peer conflict requires owner resolution')
    ae.check_scope(db,job)
    ae.check_history(db,job,ae.steps(db,job),team_refs=False)
    # Sharing a derived draft must not bypass the recipient's read grants.
    for step in ae.steps(db,job):
        if (step.observation or {}).get('status')!='ok' or not step.decision:continue
        tool=step.decision.get('tool')
        if tool in READ_TOOLS and (tool not in recipient.config['tools'] or not ae.grant(db,recipient,tool)):deny('Recipient lacks source tool grant')
        if tool=='memory.search':
            from .memory import check_refs
            if tool not in recipient.config['tools'] or not ae.grant(db,recipient,tool):deny('Recipient lacks memory grant')
            check_refs(db,recipient,(step.observation or {}).get('memory_refs',[]))
        elif tool and tool not in READ_TOOLS+TOOLS:deny('Private tool output is not shareable')
        if tool=='team.result':
            ref=(step.observation or {}).get('team_result_ref')
            if not ref:deny('Missing result receipt')
            target=result_scope(db,t,a,ref['assignment_id'])
            if target.result_hash!=ref['result_hash']:deny('Result reference changed')
            source(db,t,target,job,seen|{a.id},memo)
            source(db,t,target,recipient,seen|{a.id},memo)
    for id in a.spec['dependencies']:source(db,t,scoped(db,t,id),recipient,seen|{a.id},memo)
    out={'assignment_id':a.id,'agent_id':a.agent_id,'result_hash':a.result_hash,'draft':job.result,'review':a.review,'owner_resolution':a.resolution}
    memo[key]=out
    return out


def result_scope(db,t,a,id):
    target=scoped(db,t,id)
    if target.parent_id!=a.id and id not in a.spec['dependencies']:deny('Result outside direct child or dependency scope')
    return target


def check_result_ref(db,job,ref):
    a=linked(db,job)
    if not a:deny('Unlinked result observation')
    t=db.get(Team,a.team_id)
    if not t or t.workspace_id!=job.workspace_id or t.project_id!=job.project_id:deny('Result scope mismatch')
    target=result_scope(db,t,a,ref['assignment_id'])
    if target.result_hash!=ref['result_hash']:deny('Result receipt changed')
    return source(db,t,target,job)



def guard_child(db,job):
    a=linked(db,job)
    if a is None:return
    t=db.get(Team,a.team_id)
    if not t or t.workspace_id!=job.workspace_id or t.project_id!=job.project_id or t.actor_id!=job.actor_id or a.agent_id!=job.agent_id or a.state!='running' or job.config!=a.spec['execution'] or job.provider_id!=a.spec['provider_id']:deny('Team execution linkage mismatch')
    authority(db,t);check_task(db,t,a)
    from . import agent_engine as ae
    if any(not ae.grant(db,job,tool) for tool in job.config['tools']):deny('Team tool grant revoked')
    if (a.negotiation or {}).get('decision') in ('decline','counter'):deny('Assignment was not accepted')
    context(db,job)


def context(db,job):
    a=linked(db,job)
    if a is None:return None
    t=db.get(Team,a.team_id)
    data={'team_id':t.id,'assignment_id':a.id,'role':member(db,t,a.agent_id)['role'],'acceptance':a.spec['acceptance'],'negotiation':a.negotiation,'review_target':a.spec['review_target'],'dependencies':[source(db,t,scoped(db,t,id),job) for id in a.spec['dependencies']]}
    if len(json.dumps(data,ensure_ascii=False).encode())>8000:deny('Shared dependency context exceeds limit')
    return data


def view_task(a):
    return {k:getattr(a,k) for k in ('id','team_id','agent_id','parent_id','execution_id','spec','depth','state','cancel_requested','negotiation','review','resolution','result_hash','reason','created_at')}


def view(db,t):
    assignments=rows(db,t)
    return {**{k:getattr(t,k) for k in ('id','project_id','name','config','state','deadline','created_at')},'allocated_micro':sum(a.spec['execution']['max_cost_micro'] for a in assignments),'allocated_tokens':sum(a.spec['execution']['max_total_tokens'] for a in assignments),'assignments':[view_task(a) for a in assignments]}


def memory_lineage(db,t,a,seen=None):
    """Detect memory-derived drafts recursively before free-text delegation."""
    from .models import AgentExecutionStep
    seen=set() if seen is None else seen
    if a.id in seen:return False
    seen.add(a.id)
    refs=set(a.spec['dependencies'])
    if a.execution_id:
        history=db.scalars(select(AgentExecutionStep).where(AgentExecutionStep.execution_id==a.execution_id)).all()
        for step in history:
            obs=step.observation or {}
            if obs.get('memory_refs'):return True
            if obs.get('team_result_ref'):refs.add(obs['team_result_ref']['assignment_id'])
    return any(memory_lineage(db,t,scoped(db,t,id),seen) for id in refs)


def invoke(db,job,step,tool,args):
    a=linked(db,job)
    if not a:deny('Team tools require a linked team execution')
    t=lock(db,a.team_id,job.workspace_id)
    if not t:deny()
    guard_child(db,job)
    a=db.get(Task,a.id,populate_existing=True)
    if tool=='team.status':
        return {'team_id':t.id,'members':[{'agent_id':id,'role':m['role']} for id,m in t.config['members'].items() if m['enabled']], 'assignments':[{'id':x.id,'agent_id':x.agent_id,'state':x.state,'parent_id':x.parent_id,'result_hash':x.result_hash,'review_verdict':(x.review or {}).get('verdict')} for x in rows(db,t)]}
    if tool=='team.respond':
        if a.negotiation:
            if {k:a.negotiation[k] for k in ('decision','reason')}!=args:deny('Assignment response is immutable')
            return a.negotiation
        a.negotiation={**args,'run_id':step.run_id,'execution_id':job.id}
        audit(db,t.workspace_id,None,'team.negotiation',{'assignment_id':a.id,'decision':args['decision']},step.run_id)
        return a.negotiation
    if (a.negotiation or {}).get('decision')!='accept':deny('Accept the assignment first')
    if tool=='team.result':
        return source(db,t,result_scope(db,t,a,args['assignment_id']),job)
    if tool=='team.delegate':
        if memory_lineage(db,t,a):deny('Memory-derived context requires an owner-defined dependent offer')
        child,created=offer(db,t,Offer.model_validate(args),a)
        return {'assignment_id':child.id,'agent_id':child.agent_id,'state':child.state,'created':created}
    if tool=='team.review':
        if not a.spec['review_target']:deny('No review target assigned')
        upstream=source(db,t,scoped(db,t,a.spec['review_target']),job)
        if upstream['result_hash']!=args['result_hash']:deny('Review result hash mismatch')
        if a.review:
            if {k:a.review[k] for k in ('result_hash','verdict','feedback')}!=args:deny('Peer verdict is immutable')
            return a.review
        a.review={**args,'target_id':a.spec['review_target'],'reviewer_agent_id':a.agent_id,'run_id':step.run_id}
        audit(db,t.workspace_id,None,'team.peer_review',{'assignment_id':a.id,'target_id':a.spec['review_target'],'verdict':args['verdict']},step.run_id)
        return a.review
    deny('Unknown team tool')


def admit(db,t,a):
    from . import agent_engine as ae
    check_task(db,t,a)
    config=a.spec['execution']
    j=AgentExecution(workspace_id=t.workspace_id,actor_id=t.actor_id,project_id=t.project_id,agent_id=a.agent_id,provider_id=a.spec['provider_id'],objective=a.spec['objective'],config=config,request_key='team:'+a.id,request_hash=a.request_hash,deadline=min(utc(t.deadline),now()+timedelta(seconds=config['max_seconds'])))
    db.add(j);db.flush();a.execution_id=j.id;a.state='running';db.flush()
    # Every explicitly chosen tool must still be granted; no automatic grant.
    if any(not ae.grant(db,j,tool) for tool in config['tools']):deny('Team member tool grant missing or revoked')
    ae.admit(db,j,[])
    audit(db,t.workspace_id,t.actor_id,'team.assignment_admitted',{'assignment_id':a.id,'execution_id':j.id},j.active_run_id)


def sync(db,t):
    # Team lock is held, but never acquire an existing job write lock here.
    assignments=rows(db,t)
    for a in assignments:
        if a.state!='running':continue
        j=db.get(AgentExecution,a.execution_id)
        if not j:a.state='uncertain';a.reason='Missing canonical execution';continue
        if j.state=='active':continue
        decision=(a.negotiation or {}).get('decision')
        if j.state=='uncertain':a.state='uncertain';a.reason=j.reason
        elif a.cancel_requested or j.state=='cancelled':a.state='cancelled';a.reason='Assignment cancelled; canonical usage retained'
        elif decision in ('decline','counter'):a.state=decision+'d' if decision=='decline' else 'counter';a.reason=(a.negotiation or {}).get('reason')
        elif j.state=='completed' and decision=='accept' and (not a.spec['review_target'] or a.review):
            a.state='completed';a.result_hash=canonical_hash(j.result)
        else:a.state='cancelled' if j.state=='cancelled' else 'failed';a.reason=j.reason or 'Missing required negotiation or review'
        audit(db,t.workspace_id,None,'team.assignment_'+a.state,{'assignment_id':a.id,'execution_id':j.id})
    try:authority(db,t)
    except (PreflightError,HTTPException):
        if t.state=='active':t.state='stopping'
    if any(a.state=='uncertain' for a in assignments):t.state='stopping' # no blind replay
    if t.state!='active':
        for a in assignments:
            if a.state=='pending':a.state='cancelled';a.reason='Team stopped'
        if not any(a.state=='running' for a in assignments):t.state='uncertain' if any(a.state=='uncertain' for a in assignments) else 'stopped'
        return
    for a in assignments:
        if a.state!='pending':continue
        if a.cancel_requested:a.state='cancelled';a.reason='Owner cancelled assignment';continue
        try:
            m=check_task(db,t,a)
            deps=[scoped(db,t,id) for id in a.spec['dependencies']]
            if any(d.state not in ('pending','running','completed') or (d.resolution or {}).get('decision')=='reject' for d in deps):deny('Dependency did not complete or owner rejected it')
            if any(d.state!='completed' or (d.review or {}).get('verdict')=='revise' and not d.resolution for d in deps):continue
            if sum(x.state=='running' for x in assignments)>=t.config['parallelism']:continue
            if sum(x.state=='running' and x.agent_id==a.agent_id for x in assignments)>=m['workload']:continue
            with db.begin_nested():admit(db,t,a)
        except (PreflightError,HTTPException,IntegrityError) as exc:
            a.state='failed';a.reason=('Canonical admission conflict' if isinstance(exc,IntegrityError) else str(exc.detail if isinstance(exc,HTTPException) else exc))[:300]
            audit(db,t.workspace_id,None,'team.assignment_failed',{'assignment_id':a.id,'reason':a.reason})


def advance_ready(factory):
    from . import agent_engine as ae
    from .company_authority import lock as company_lock
    with factory() as db:
        ids=db.execute(select(Team.workspace_id,Team.id).where(Team.state.in_(['active','stopping'])).order_by(Team.id)).all()
    for workspace_id,id in ids:
        with factory.begin() as db:
            company_lock(db,workspace_id)
            t=lock(db,id,workspace_id)
            if not t:continue
            sync(db,t)
            stop=[]
            for a in rows(db,t):
                if a.state!='running':continue
                try:authority(db,t);check_task(db,t,a)
                except (PreflightError,HTTPException):stop.append(a.execution_id)
        # Separate transaction avoids locking team then existing job (manager
        # tool invocation acquires them in the reverse order).
        for jid in stop:
            with factory.begin() as db:
                company_lock(db,workspace_id)
                j=ae.lock(db,jid,workspace_id)
                if j and not j.cancel_requested:ae.cancel(db,j)
