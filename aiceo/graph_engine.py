"""Graph coordination on the existing worker, agent engine, admission and ledger.
No external effects: graph nodes either compute bounded data or admit canonical
Milestone 8 jobs. Unknown outcomes never cause retry. Graph rows fence advancement.
"""
from datetime import timezone, timedelta
import json
from sqlalchemy import select, update
from fastapi import HTTPException
from .models import GraphDefinition, GraphExecution, GraphAgentLink, AgentExecution, Agent, Project, Provider, Membership, Run, Reservation, ModelUsage, now
from .services import within, audit
from .workflows import canonical_hash
from .gateway import PreflightError
from .graph_definition import evaluate_branch
from . import agent_engine as ae
from . import durability as du

DONE={'completed','skipped','failed','cancelled','uncertain'}


def expired(g):
    return now() >= g.deadline.replace(tzinfo=timezone.utc) if g.deadline.tzinfo is None else now() >= g.deadline


def check_scope(db,g):
    from .company_authority import owner
    owner(db,g.workspace_id,g.actor_id,g.created_at)
    agent=within(db,Agent,g.agent_id,g.workspace_id)
    within(db,Project,g.project_id,g.workspace_id)
    within(db,Provider,g.provider_id,g.workspace_id)
    if not agent.enabled or not db.scalar(select(Membership.id).where(Membership.workspace_id==g.workspace_id,Membership.user_id==g.actor_id,Membership.role=='owner')):
        raise PreflightError('Graph authority revoked')
    if canonical_hash(g.plan)!=g.plan_hash or set(g.plan['nodes'])!=set(g.nodes):raise PreflightError('Graph plan integrity mismatch')
    from .scheduling_engine import guard_graph
    guard_graph(db,g)
    from .event_engine import guard_graph as guard_event_graph
    guard_event_graph(db,g)


def check_sources(db,g):
    # Conservative revalidation of all already completed child jobs. All nodes
    # share the same project/agent/provider/privacy in this milestone.
    links=db.scalars(select(GraphAgentLink).where(GraphAgentLink.graph_id==g.id)).all()
    for link in links:
        child=db.get(AgentExecution,link.execution_id)
        if child is None or child.workspace_id!=g.workspace_id or child.project_id!=g.project_id or child.agent_id!=g.agent_id or child.provider_id!=g.provider_id or child.actor_id!=g.actor_id or child.config['privacy_class']!=g.config['child']['privacy_class']:
            raise PreflightError('Graph child scope mismatch')
        if child.state=='completed':ae.check_history(db,child,ae.steps(db,child))


def guard_child(db,job):
    link=db.get(GraphAgentLink,job.id)
    if link is None:return
    g=db.get(GraphExecution,link.graph_id)
    if g is None or g.state not in ('active','pausing') or expired(g) or g.nodes.get(link.node_id,{}).get('child_id')!=job.id or g.nodes[link.node_id]['state']!='running':
        raise PreflightError('Graph no longer authorizes child execution')
    check_scope(db,g);check_sources(db,g);du.verify(db,g)


def lock(db,id,workspace=None):
    stmt=update(GraphExecution).where(GraphExecution.id==id,GraphExecution.state.in_(du.LIVE))
    if workspace is not None:stmt=stmt.where(GraphExecution.workspace_id==workspace)
    if db.execute(stmt.values(revision=GraphExecution.revision+1)).rowcount!=1:return None
    return db.get(GraphExecution,id,populate_existing=True)


def transition(g,id,state,**data):
    old=g.nodes[id];g.nodes={**g.nodes,id:{**old,'state':state,**data}}
    spec=g.plan.get('nodes',{}).get(id,{})
    edges=[{'from':d,'to':id,'state':g.nodes.get(d,{}).get('state','missing')} for d in spec.get('deps',[])]
    g.events=[*g.events,{'seq':len(g.events)+1,'node':id,'from':old['state'],'to':state,'at':now().isoformat(),'edges':edges,
        **({'output_hash':canonical_hash(data['output'])} if 'output' in data else {}),
        **({'branch':data['output']} if spec.get('kind')=='branch' and state=='completed' else {}),
        **({'reason':data['reason']} if 'reason' in data else {})}]


def stop(g,reason):
    if g.state in du.LIVE and g.state!='stopping':g.state='stopping';g.stop_reason=reason[:300]


def finish(db,g,state):
    g.state=state;g.finished_at=now()
    audit(db,g.workspace_id,g.actor_id,'graph.execution_'+state,{'graph_id':g.id,'reason':g.stop_reason})


def sync_children(db,g):
    for id,n in list(g.nodes.items()):
        if n['state']!='running':continue
        link=db.get(GraphAgentLink,n['child_id']);child=db.get(AgentExecution,n['child_id'])
        if not child or not link or link.graph_id!=g.id or link.node_id!=id or child.workspace_id!=g.workspace_id:
            transition(g,id,'uncertain',reason='Missing or mismatched child receipt');stop(g,'Child receipt mismatch');continue
        if child.state=='active':continue
        # Capture the observed canonical receipts (not a second ledger). Later
        # owner reconciliation updates the canonical records, not this history.
        receipts=[]
        for step in ae.steps(db,child):
            run=db.get(Run,step.run_id);reservation=db.scalar(select(Reservation).where(Reservation.run_id==step.run_id))
            usage=db.scalar(select(ModelUsage).where(ModelUsage.run_id==step.run_id))
            receipts.append({'run_id':step.run_id,'run_state':run.status if run else 'missing',
                'reservation_state':reservation.status if reservation else 'missing',
                'usage_id':usage.id if usage else None,'settled_micro':usage.settled_micro if usage else None})
        if child.state=='completed':transition(g,id,'completed',output=child.result,settlement_receipts=receipts)
        else:
            state=child.state if child.state in ('uncertain','cancelled') else 'failed'
            transition(g,id,state,reason=child.reason or child.state,settlement_receipts=receipts);stop(g,'A child did not complete: '+id)


def cancel_children(db,g):
    for id,n in list(g.nodes.items()):
        if n['state'] in ('pending','retry_wait','waiting_approval'):
            transition(g,id,'cancelled',reason=g.stop_reason,**({'approval_status':'cancelled'} if n['state']=='waiting_approval' else {}))
        elif n['state']=='running':
            child=ae.lock(db,n['child_id'],g.workspace_id)
            if child is not None and not child.cancel_requested:ae.cancel(db,child)
    sync_children(db,g)
    if any(n['state']=='running' for n in g.nodes.values()):return
    states={n['state'] for n in g.nodes.values()}
    finish(db,g,'uncertain' if 'uncertain' in states else ('cancelled' if g.stop_reason=='Owner cancellation' else 'failed'))


def input_data(db,job):
    link=db.get(GraphAgentLink,job.id)
    if link is None:return None
    g=db.get(GraphExecution,link.graph_id)
    if g is None or g.workspace_id!=job.workspace_id or link.node_id not in g.plan['nodes']:
        raise PreflightError('Graph context unavailable')
    return {k:g.nodes[k]['output'] for k in sorted(g.plan['nodes'][link.node_id]['deps']) if g.nodes[k]['state']=='completed'}


def admit_child(db,g,id,node,outputs):
    # Upstream output is data, never authority. Refuse rather than truncate.
    data=json.dumps(outputs,sort_keys=True,ensure_ascii=False,allow_nan=False)
    if len(data)>3200:raise PreflightError('Dependency data exceeds bounded node input; split workflow')
    objective=node['objective']
    child=AgentExecution(workspace_id=g.workspace_id,actor_id=g.actor_id,project_id=g.project_id,agent_id=g.agent_id,provider_id=g.provider_id,
        request_key='graph:'+g.id+':'+canonical_hash({'node':id})[:48],request_hash=canonical_hash({'graph':g.id,'node':id,'objective':objective,'inputs':outputs}),
        objective=objective,config=g.config['child'],deadline=g.deadline)
    db.add(child);db.flush();db.add(GraphAgentLink(execution_id=child.id,graph_id=g.id,node_id=id));ae.admit(db,child,[])
    return child.id


def _advance(db,g):
    sync_children(db,g)
    if g.state in ('active','pausing','paused','interrupted'):
        try:
            from .scheduling_engine import guard_graph
            guard_graph(db,g,require_origin=True)
            from .event_engine import guard_graph as guard_event_graph
            guard_event_graph(db,g,require_origin=True)
            check_scope(db,g);check_sources(db,g)
        except (PreflightError,HTTPException):stop(g,'Authority, source or graph integrity changed')
        if expired(g):stop(g,'Graph deadline reached')
    if g.state=='stopping':cancel_children(db,g);return
    if g.state=='pausing':
        if not any(n['state']=='running' for n in g.nodes.values()):g.state='paused'
        return
    if g.state=='interrupted':
        waiting=[(k,n) for k,n in g.nodes.items() if n['state']=='waiting_approval']
        if len(waiting)!=1:stop(g,'Approval state integrity mismatch')
        elif du.utc(waiting[0][1]['expires_at'])<=now():
            transition(g,waiting[0][0],'failed',reason='Approval expired',approval_status='expired');stop(g,'Approval expired')
        if g.state=='stopping':cancel_children(db,g)
        return
    if g.state=='paused':return
    # Repeat scanning after synchronous node transitions, allowing zero-model
    # graphs to finish immediately. A bounded plan prevents unbounded loops.
    progress=True
    while progress and g.state=='active':
        progress=False
        # Ready approval nodes stop new admissions before independent work starts.
        order=sorted(g.plan['nodes'],key=lambda k:g.plan['nodes'][k]['kind']!='approval')
        for id in order:
            node=g.plan['nodes'][id];current=g.nodes[id]
            if current['state']=='retry_wait':
                if not du.retry_due(current):continue
                transition(g,id,'pending',reason='Retry window reached')
            if g.nodes[id]['state']!='pending':continue
            deps={k:g.nodes[k] for k in node['deps']}
            if any(n['state'] not in DONE for n in deps.values()):continue
            if any(n['state'] not in ('completed','skipped') for n in deps.values()):stop(g,'Dependency did not complete');break
            guard=node['when'];kind=node['kind'];join=kind in ('join','gate')
            if guard and (deps[guard['node']]['state']!='completed' or deps[guard['node']].get('output') is not guard['equals']):
                transition(g,id,'skipped',reason='Branch not selected');progress=True;break
            if deps and (all(n['state']=='skipped' for n in deps.values()) or (not join and any(n['state']=='skipped' for n in deps.values()))):
                transition(g,id,'skipped',reason='Dependency skipped');progress=True;break
            outputs={k:deps[k]['output'] for k in sorted(deps) if deps[k]['state']=='completed'}
            if kind=='agent' and sum(n['state']=='running' for n in g.nodes.values())>=g.config['parallelism']:continue
            try:
                if kind=='agent':
                    with db.begin_nested():child_id=admit_child(db,g,id,node,outputs)
                    transition(g,id,'running',child_id=child_id)
                elif kind=='approval':
                    # Wait for existing children to settle; do not admit unrelated new work.
                    if any(n['state']=='running' for n in g.nodes.values()):return
                    expires=min(du.utc(g.deadline),now()+timedelta(seconds=node['expires_seconds']))
                    transition(g,id,'waiting_approval',expires_at=expires.isoformat(),approval_status='pending')
                    g.state='interrupted';return
                elif kind=='branch':transition(g,id,'completed',output=evaluate_branch(node,outputs))
                elif kind=='value':transition(g,id,'completed',output=node['value'])
                elif kind=='group_output':transition(g,id,'completed',output=next(iter(outputs.values())))
                else:
                    # Deterministic join includes only selected inputs. Keep
                    # result bounds to avoid recursively growing stored output.
                    if len(json.dumps(outputs,ensure_ascii=True))>24000:raise ValueError('Join output exceeds size limit')
                    transition(g,id,'completed',output=outputs)
            except (PreflightError,HTTPException,ValueError) as exc:
                # Only a proven rolled-back pre-admission quota failure is retryable.
                if kind=='agent' and isinstance(exc,HTTPException) and exc.status_code==429:
                    retry=du.retry_data(g,g.nodes[id])
                    if retry:
                        transition(g,id,'retry_wait',**retry);progress=True;break
                reason=str(exc.detail if isinstance(exc,HTTPException) else exc)[:300]
                transition(g,id,'failed',reason=reason);stop(g,'Node failed: '+id);break
            progress=True;break
    if g.state=='stopping':cancel_children(db,g)
    elif all(n['state'] in ('completed','skipped') for n in g.nodes.values()):
        if any(g.nodes[k]['state']=='completed' for k in g.plan['exits']):finish(db,g,'completed')
        else:stop(g,'All graph exits skipped');finish(db,g,'failed')


def advance(db,g):
    try:du.verify(db,g)
    except PreflightError:
        # Fail closed. Keep corrupted journal unchanged as investigation evidence;
        # cancel any children, never issue a fresh checkpoint over corruption.
        stop(g,'Graph checkpoint integrity mismatch');cancel_children(db,g);return
    _advance(db,g)
    du.checkpoint(db,g,'scheduler')


def advance_ready(factory):
    from .company_authority import lock as company_lock
    with factory() as db:
        ids=db.execute(select(GraphExecution.workspace_id,GraphExecution.id).where(GraphExecution.state.in_(du.LIVE)).order_by(GraphExecution.created_at,GraphExecution.id)).all()
    for workspace_id,id in ids:
        with factory.begin() as db:
            company_lock(db,workspace_id)
            g=lock(db,id,workspace_id)
            if g is not None:advance(db,g)


def view(db,g,detail=False):
    out={k:getattr(g,k) for k in ('id','definition_id','project_id','agent_id','provider_id','state','stop_reason','config','deadline','created_at','finished_at','plan_hash')}
    out['counts']={s:sum(n['state']==s for n in g.nodes.values()) for s in ('pending','retry_wait','waiting_approval','running','completed','skipped','failed','cancelled','uncertain')}
    children=db.scalars(select(GraphAgentLink).where(GraphAgentLink.graph_id==g.id)).all()
    usage=[ae.job_view(db,db.get(AgentExecution,c.execution_id)) for c in children]
    out['spent_micro']=sum(j['spent_micro'] for j in usage);out['used_tokens']=sum(j['used_tokens'] for j in usage)
    if detail:
        out.update(plan=g.plan,nodes=g.nodes,events=g.events,outputs={k:g.nodes[k]['output'] for k in g.plan['exits'] if g.nodes[k]['state']=='completed'})
        records=du.rows(db,g)
        out['checkpoints']=[{'id':r.id,'seq':r.seq,'kind':r.kind,'digest':r.digest,'previous_digest':r.previous_digest,'at':r.created_at,'actor_id':r.actor_id,'state':r.snapshot['state']} for r in records]
        out['checkpoint_id']=records[-1].id if records else None
        try:du.verify(db,g);out['checkpoint_integrity']='verified' if records else 'legacy_uncheckpointed'
        except PreflightError:out['checkpoint_integrity']='invalid' 
    return out
