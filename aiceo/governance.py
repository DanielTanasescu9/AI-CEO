"""Milestone 56: explicit typed governance, bounded authority and one-use approvals.

This is an ADDED gate at three native effect boundaries, never replacement
authority for original company, workforce, finance and model controls. It does
not attempt to intercept unrelated legacy operations or protect against an
administrator who can rewrite application code and database simultaneously.
"""
from datetime import datetime, timedelta, timezone
from uuid import UUID
from fastapi import HTTPException
from sqlalchemy import select, update
from . import models as m
from .services import audit
from .workflows import canonical_hash
from .company_authority import lock as company_lock, owner_http

ACTIONS = ('run.admit', 'finance.approve', 'finance.post', 'company.member.change')
MAX_POLICIES, MAX_REQUESTS, MAX_RECEIPTS = 512, 4000, 16000


def fail(code, detail):
    raise HTTPException(code, detail)


def utc(dt):
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def stamp(dt):
    return utc(dt).isoformat() if dt else None


def uuid(x):
    try:
        if str(UUID(x)) == x:
            return x
    except (ValueError, TypeError, AttributeError):
        pass
    fail(422, 'Canonical UUID required')


# Schema-bound exact native effect payload keys. Preview uses the same canonical
# hash function as each service boundary; missing/extra keys cannot alter scope.
EFFECT_FIELDS = {
    'run.admit': ('project_id','agent_id','provider_id','objective','kind',
                  'max_output_tokens','privacy_class','required_capabilities','use_project_memory'),
    'finance.approve': ('entry_id','revision','decision'),
    'finance.post': ('entry_id','revision','source_sha256','decision'),
    'company.member.change': ('member_id','revision','member_revision','role'),
}


def effect_payload(action, resource_id, params):
    keys=EFFECT_FIELDS.get(action)
    if action=='company.member.change' and params.get('operation')=='transfer':
        keys=('member_id','revision','member_revision','role','operation','retain_owner')
        if params.get('role')!='owner' or type(params.get('retain_owner')) is not bool:
            fail(422,'Transfer must bind its exact retain-owner decision')
    if not keys or set(params) != set(keys):
        fail(422,'Effect payload fields must exactly match the native action contract')
    if action=='run.admit' and params['project_id']!=resource_id:
        fail(422,'Run project scope differs from governed resource')
    if action.startswith('finance.') and params['entry_id']!=resource_id:
        fail(422,'Finance entry scope differs from governed resource')
    if action=='company.member.change' and params['member_id']!=resource_id:
        fail(422,'Membership scope differs from governed resource')
    if action=='finance.approve' and params['decision']!='approve':
        fail(422,'Approval must authorize the exact approval transition')
    if action=='finance.post' and params['decision']!='post':
        fail(422,'Posting must authorize the exact posting transition')
    try:
        normalized={k:params[k] for k in keys}
        return json_hash(normalized)
    except (ValueError,TypeError,OverflowError,RecursionError):
        fail(422,'Invalid effect payload for exact governance hash')


def json_hash(payload):
    # This digest binds the EXACT serialized typed effect input, not a note or
    # proposed purpose. The protocol is documented and testable by the client.
    return canonical_hash(payload)


def current_owner(db, wid, actor, lock=False):
    if lock:
        company_lock(db, wid)
    owner_http(db, wid, actor)
    return db.get(m.Workspace, wid, populate_existing=True)


def member(db, wid, actor):
    x = db.scalar(select(m.Membership).where(m.Membership.workspace_id == wid,
        m.Membership.user_id == actor).execution_options(populate_existing=True))
    if not x or x.role != 'owner':
        fail(403, 'Reviewer owner authority revoked')
    return x


def policies(db, wid):
    items = db.scalars(select(m.GovernancePolicy).where(m.GovernancePolicy.workspace_id == wid)
        .order_by(m.GovernancePolicy.created_at, m.GovernancePolicy.id).limit(MAX_POLICIES + 1)).all()
    if len(items) > MAX_POLICIES:
        fail(409, 'Governance policy capacity exceeded')
    # Detect a table-only policy deletion, state flip or forged revocation before
    # choosing any effect gate. Otherwise changing state to `revoked` could
    # silently disable an active control even though its audit receipt remains.
    w = db.get(m.Workspace, wid, populate_existing=True)
    log = receipts(db, w)
    activated = [x for x in log if x.kind == 'policy.activated']
    revoked = [x for x in log if x.kind == 'policy.revoked']
    if len(activated) != len(items):
        fail(409, 'Governance policy count differs from audit activation history')
    for p in items:
        check_policy_seal(p)
        starts = [x for x in activated if x.payload.get('id') == p.id]
        stops = [x for x in revoked if x.payload.get('id') == p.id]
        if (len(starts) != 1 or starts[0].actor_id != p.creator_id
                or starts[0].payload.get('digest') != p.rule_digest
                or starts[0].payload.get('action') != p.action
                or starts[0].payload.get('scope') != p.resource_id):
            fail(409, 'Governance policy activation differs from audit receipt')
        if p.state == 'active':
            if stops or p.revision != 0 or p.revoked_at is not None:
                fail(409, 'Active governance policy conflicts with revocation history')
        elif p.state == 'revoked':
            if (len(stops) != 1 or p.revision != 1 or p.revoked_at is None
                    or stops[0].payload.get('revision') != p.revision):
                fail(409, 'Governance policy revocation is not audit-backed')
        else:
            fail(409, 'Unknown governance policy state')
    if any(x.payload.get('id') not in {p.id for p in items} for x in revoked):
        fail(409, 'Governance revocation references a missing policy')
    return items


def requests(db, wid):
    items = db.scalars(select(m.GovernanceRequest).where(m.GovernanceRequest.workspace_id == wid)
        .order_by(m.GovernanceRequest.created_at, m.GovernanceRequest.id).limit(MAX_REQUESTS + 1)).all()
    if len(items) > MAX_REQUESTS:
        fail(409, 'Governance request capacity exceeded')
    return items


def receipts(db, w):
    rs = db.scalars(select(m.GovernanceReceipt).where(m.GovernanceReceipt.workspace_id == w.id)
        .order_by(m.GovernanceReceipt.seq).limit(MAX_RECEIPTS + 1)).all()
    if len(rs) > MAX_RECEIPTS:
        fail(409, 'Governance receipt capacity exceeded')
    previous = None
    for n, r in enumerate(rs, 1):
        body = {'company':w.id, 'seq':r.seq, 'actor':r.actor_id, 'kind':r.kind,
                'data':r.payload, 'previous':r.previous_digest, 'at':stamp(r.created_at)}
        if n != r.seq or r.previous_digest != previous or r.digest != json_hash(body):
            fail(409, 'Governance audit chain mismatch')
        previous = r.digest
    if w.governance_sequence != len(rs) or w.governance_digest != previous:
        fail(409, 'Governance audit head mismatch')
    return rs


def record(db, w, actor, kind, data):
    receipts(db, w)
    if w.governance_sequence >= MAX_RECEIPTS:
        fail(409, 'Governance audit capacity reached')
    at = m.now()
    n = w.governance_sequence + 1
    body = {'company':w.id, 'seq':n, 'actor':actor, 'kind':kind,
            'data':data, 'previous':w.governance_digest, 'at':stamp(at)}
    sha = json_hash(body)
    db.add(m.GovernanceReceipt(workspace_id=w.id, seq=n, actor_id=actor, kind=kind,
        payload=data, previous_digest=w.governance_digest, digest=sha, created_at=at))
    w.governance_sequence = n
    w.governance_revision += 1
    w.governance_digest = sha
    audit(db, w.id, actor, 'governance.' + kind,
        {'record_id':data.get('id'), 'receipt_sha256':sha, 'seq':n})
    db.flush()


def policy_view(p):
    return {'id':p.id, 'action':p.action, 'resource_id':p.resource_id, 'state':p.state,
        'revision':p.revision, 'rule':p.rule, 'rule_digest':p.rule_digest,
        'expires_at':stamp(p.expires_at), 'created_at':stamp(p.created_at),
        'expired':utc(p.expires_at) <= m.now().astimezone(timezone.utc),
        'creator_id':p.creator_id}


def vote_view(v):
    return {'reviewer_id':v.reviewer_id, 'sequence':v.sequence, 'decision':v.decision,
            'membership_revision':v.membership_revision, 'at':stamp(v.created_at)}


def request_view(db, r):
    votes = db.scalars(select(m.GovernanceVote).where(m.GovernanceVote.request_id == r.id)
        .order_by(m.GovernanceVote.sequence)).all()
    return {'id':r.id, 'policy_id':r.policy_id, 'initiator_id':r.initiator_id,
        'action':r.action, 'resource_id':r.resource_id, 'effect_digest':r.effect_digest,
        'rule_digest':r.rule_digest, 'state':r.state, 'revision':r.revision,
        'expires_at':stamp(r.expires_at), 'created_at':stamp(r.created_at),
        'expired':utc(r.expires_at) <= m.now().astimezone(timezone.utc),
        'votes':[vote_view(v) for v in votes]}


def view(db, wid, actor):
    w = current_owner(db, wid, actor)
    rs = receipts(db, w)
    pp = policies(db, wid)
    rr = requests(db, wid)
    for p in pp:check_policy_seal(p)
    for r in rr:check_request_seal(db,w,r)
    return {'company_id':wid, 'policies':[policy_view(p) for p in pp],
        'requests':[request_view(db,r) for r in rr[-200:]],
        'actions':list(ACTIONS), 'audit':{'count':len(rs), 'head':w.governance_digest},
        'enforcement':{'native_run':True,'finance_approve':True,'finance_post':True,
            'company_member_change':True,'other_legacy_operations':False,
            'grants_replace_native_authority':False}}


def export(db, wid, actor):
    w=current_owner(db,wid,actor)
    items=receipts(db,w)
    return {'company_id':wid, 'count':len(items), 'head':w.governance_digest,
        'entries':[{'seq':r.seq,'actor_id':r.actor_id,'kind':r.kind,'payload':r.payload,
                    'previous_digest':r.previous_digest,'digest':r.digest,
                    'created_at':stamp(r.created_at)} for r in items],
        'verification':'Local SHA-256 chain, not signed or independently notarized'}


def check_policy_seal(p):
    frozen={'action':p.action,'resource_id':p.resource_id,
            'rule':p.rule,'expires_at':stamp(p.expires_at)}
    if json_hash(frozen)!=p.rule_digest:
        fail(409,'Governance policy contents differ from activated digest')
    if (type(p.rule) is not dict or not isinstance(p.rule.get('reviewer_chain'),list)
            or not 1<=len(p.rule['reviewer_chain'])<=3
            or len(set(p.rule['reviewer_chain']))!=len(p.rule['reviewer_chain'])
            or type(p.rule.get('separate_initiator')) is not bool):
        fail(409,'Governance policy rule is invalid')


def check_request_seal(db,w,r):
    rs=receipts(db,w)
    opening=[x for x in rs if x.kind=='request.opened' and x.payload.get('id')==r.id]
    if len(opening)!=1:
        fail(409,'Original governance request receipt is missing or ambiguous')
    x=opening[0]
    p=x.payload
    if (x.actor_id!=r.initiator_id or p.get('policy_id')!=r.policy_id or
        p.get('action')!=r.action or p.get('resource_id')!=r.resource_id or
        p.get('effect_digest')!=r.effect_digest or p.get('rule_digest')!=r.rule_digest
        or p.get('expires_at')!=stamp(r.expires_at)):
        fail(409,'Governance request differs from original immutable receipt')
    parent = db.get(m.GovernancePolicy, r.policy_id)
    if not parent or r.rule_digest != parent.rule_digest:
        fail(409, 'Governance request references a missing or altered policy')
    if r.action=='policy.revoke':
        if r.resource_id != parent.id:
            fail(409,'Governance revocation target changed')
    elif r.action!=parent.action or parent.resource_id not in ('*',r.resource_id):
        fail(409,'Governance requested action/resource conflicts with original policy')
    votes=_votes(db,r)
    review_receipts=[x for x in rs if x.kind=='request.reviewed' and x.payload.get('id')==r.id]
    if len(review_receipts)!=len(votes) and r.state not in ('denied',):
        fail(409,'Governance vote receipts differ from vote records')
    terminal=[x for x in rs if x.kind in ('request.consumed','request.revoked') and x.payload.get('id')==r.id]
    if len(terminal)>1 or (terminal and r.state != ('consumed' if terminal[0].kind=='request.consumed' else 'revoked')):
        fail(409,'Governance request terminal state differs from audit receipt')
    if ((r.state in ('consumed','revoked') and len(terminal) != 1)
            or (r.state in ('pending','approved','denied') and terminal)
            or (r.state=='denied' and len([e for e in review_receipts
                if e.payload.get('decision')=='reject']) != 1)
            or (r.state!='denied' and any(e.payload.get('decision')=='reject'
                for e in review_receipts))):
        fail(409,'Governance request state is inconsistent with lifecycle receipts')
    if r.state in ('approved','consumed') and len(votes)!=len(parent.rule['reviewer_chain']):
        fail(409,'Governance request falsely claims full review')
    if r.state=='pending' and len(votes)==len(parent.rule['reviewer_chain']):
        fail(409,'Governance pending request already has full review')
    for i, v in enumerate(votes):
        if i>=len(review_receipts):fail(409,'Missing review receipt')
        e=review_receipts[i]
        if (e.actor_id!=v.reviewer_id or e.payload.get('sequence')!=v.sequence
                or e.payload.get('decision')!=v.decision
                or e.payload.get('membership_revision')!=v.membership_revision
                or e.payload.get('at')!=stamp(v.created_at)):
            fail(409,'Governance vote differs from original audit receipt')


def matching_policy(db, wid, action, resource_id):
    # Both active and expired rules remain a hard gate. A revoked policy no
    # longer applies. Overlapping active/expired scopes cannot exist.
    pp = [p for p in policies(db,wid) if p.state == 'active' and p.action == action and
        p.resource_id in ('*', resource_id)]
    if len(pp) > 1:
        fail(409, 'Overlapping governance policies; fail closed')
    if pp:
        check_policy_seal(pp[0])
        if any(x.kind=='policy.revoked' and x.payload.get('id')==pp[0].id
               for x in receipts(db,db.get(m.Workspace,wid,populate_existing=True))):
            fail(409,'Governance policy was already revoked')
    return pp[0] if pp else None


def create_policy(db,wid,actor,spec):
    w = current_owner(db,wid,actor,lock=True)
    receipts(db,w)
    if spec['action'] not in ACTIONS:
        fail(422,'Unknown governed action')
    resource=spec['resource_id']
    if resource != '*':uuid(resource)
    rule={'reviewer_chain':spec['reviewer_chain'],
          'separate_initiator':spec['separate_initiator'],
          'request_ttl_seconds':spec['request_ttl_seconds']}
    reviewers=rule['reviewer_chain']
    if not reviewers or len(reviewers)>3 or len(set(reviewers))!=len(reviewers):
        fail(422,'Reviewer chain requires one to three distinct company owners')
    for id in reviewers:
        uuid(id);member(db,wid,id)
    exp=spec['expires_at']
    if not 120 <= (utc(exp)-m.now()).total_seconds() <= 90*86400:
        fail(422,'Policy expiry must be 2 minutes to 90 days ahead')
    if not 60 <= rule['request_ttl_seconds'] <= 86400:
        fail(422,'Request TTL must be 60 seconds to one day')
    params={'action':spec['action'],'resource_id':resource,'rule':rule,'expires_at':stamp(exp)}
    digest=json_hash(params)
    existing=policies(db,wid)
    old=next((p for p in existing if p.request_key==spec['request_key']),None)
    if old:
        if old.rule_digest!=digest:fail(409,'Policy idempotency key reused with changed content')
        return policy_view(old)
    if any(p.state=='active' and p.action==spec['action'] and
           (resource=='*' or p.resource_id=='*' or resource==p.resource_id)
           for p in existing):
        fail(409,'An overlapping active or expired policy already exists')
    if len(existing)>=MAX_POLICIES:fail(409,'Governance policy capacity reached')
    p=m.GovernancePolicy(workspace_id=wid,creator_id=actor,request_key=spec['request_key'],
        action=spec['action'],resource_id=resource,rule=rule,rule_digest=digest,
        expires_at=utc(exp))
    db.add(p);db.flush()
    record(db,w,actor,'policy.activated',{'id':p.id,'action':p.action,'scope':resource,'digest':digest})
    return policy_view(p)


def _get_policy(db,wid,id):
    uuid(id)
    p=db.scalar(select(m.GovernancePolicy).where(m.GovernancePolicy.id==id,
        m.GovernancePolicy.workspace_id==wid).execution_options(populate_existing=True))
    if not p:fail(404,'Governance policy not found')
    check_policy_seal(p)
    return p


def _get_request(db,wid,id):
    uuid(id)
    r=db.scalar(select(m.GovernanceRequest).where(m.GovernanceRequest.id==id,
        m.GovernanceRequest.workspace_id==wid).execution_options(populate_existing=True))
    if not r:fail(404,'Governance request not found')
    return r


def create_request(db,wid,actor,spec):
    w=current_owner(db,wid,actor,lock=True);receipts(db,w)
    action=spec['action'];rid=spec['resource_id']
    uuid(rid)
    if action=='policy.revoke':
        p=_get_policy(db,wid,rid)
        if p.state!='active':fail(409,'Policy already revoked')
    else:
        if action not in ACTIONS:fail(422,'Unsupported governance request action')
        p=matching_policy(db,wid,action,rid)
        if not p:fail(409,'No matching active governance policy for that exact action/resource')
        if utc(p.expires_at)<=m.now():fail(409,'Governance policy expired; fail closed')
    if p.rule['separate_initiator'] and actor in p.rule['reviewer_chain']:
        fail(409,'Initiator must be independent of all reviewers')
    for reviewer in p.rule['reviewer_chain']:member(db,wid,reviewer)
    effect_digest=spec['effect_digest']
    if action=='policy.revoke':
        effect_digest=json_hash({'policy_id':p.id,'rule_digest':p.rule_digest})
    if not effect_digest or len(effect_digest)!=64:
        fail(422,'A complete exact-effect SHA-256 digest is required')
    old=db.scalar(select(m.GovernanceRequest).where(m.GovernanceRequest.workspace_id==wid,
        m.GovernanceRequest.request_key==spec['request_key']))
    if old:
        if (old.action,old.resource_id,old.effect_digest,old.initiator_id,old.policy_id)!= (action,rid,effect_digest,actor,p.id):
            fail(409,'Request idempotency key reused with changed content')
        return request_view(db,old)
    if len(requests(db,wid)) >= MAX_REQUESTS:fail(409,'Governance request capacity reached')
    exp=min(m.now()+timedelta(seconds=p.rule['request_ttl_seconds']),utc(p.expires_at)) if action!='policy.revoke' else m.now()+timedelta(seconds=p.rule['request_ttl_seconds'])
    r=m.GovernanceRequest(workspace_id=wid,policy_id=p.id,initiator_id=actor,
        request_key=spec['request_key'],action=action,resource_id=rid,
        effect_digest=effect_digest,rule_digest=p.rule_digest,expires_at=exp)
    db.add(r);db.flush()
    record(db,w,actor,'request.opened',{'id':r.id,'policy_id':p.id,'action':action,
        'resource_id':rid,'effect_digest':effect_digest,'rule_digest':p.rule_digest,
        'expires_at':stamp(exp)})
    return request_view(db,r)


def _votes(db,r):
    return db.scalars(select(m.GovernanceVote).where(m.GovernanceVote.request_id==r.id)
        .order_by(m.GovernanceVote.sequence)).all()


def _valid_reviews(db,p,r,require_full):
    votes=_votes(db,r)
    chain=p.rule['reviewer_chain']
    if len(votes)>len(chain):fail(409,'Approval chain exceeds policy')
    for i, v in enumerate(votes):
        if v.sequence!=i+1 or v.reviewer_id!=chain[i] or v.decision!='approve':
            fail(409,'Review chain has an invalid or rejected approval')
        membership=member(db,r.workspace_id,v.reviewer_id)
        if membership.revision!=v.membership_revision:
            fail(409,'Reviewer membership changed since approval')
        if membership.authority_cutoff and utc(membership.authority_cutoff)>=utc(v.created_at):
            fail(409,'Reviewer authority was revoked after approval')
    if require_full and len(votes)!=len(chain):fail(409,'Approval chain incomplete')
    return votes


def decide(db,wid,actor,rid,revision,decision):
    w=current_owner(db,wid,actor,lock=True);receipts(db,w)
    r=_get_request(db,wid,rid)
    p=_get_policy(db,wid,r.policy_id)
    check_request_seal(db,w,r)
    if r.revision!=revision or r.state!='pending':fail(409,'Request was already decided or changed')
    if utc(r.expires_at)<=m.now() or (r.action!='policy.revoke' and utc(p.expires_at)<=m.now()):
        fail(409,'Governance approval expired')
    if p.state!='active' or p.rule_digest!=r.rule_digest:
        fail(409,'Policy revoked or changed')
    votes=_valid_reviews(db,p,r,False)
    reviewer=p.rule['reviewer_chain'][len(votes)]
    if actor!=reviewer:fail(403,'A different reviewer must approve this exact next step')
    if p.rule['separate_initiator'] and actor==r.initiator_id:
        fail(403,'Initiator cannot approve own request')
    membership=member(db,wid,actor)
    if decision not in ('approve','reject'):fail(422,'Unknown governance decision')
    if decision=='approve':
        db.add(m.GovernanceVote(workspace_id=wid,request_id=r.id,reviewer_id=actor,
            membership_revision=membership.revision,sequence=len(votes)+1,decision=decision,created_at=m.now()))
        if len(votes)+1==len(p.rule['reviewer_chain']):r.state='approved'
    else:
        r.state='denied';r.closed_at=m.now()
    r.revision+=1;db.flush()
    last=db.scalar(select(m.GovernanceVote).where(m.GovernanceVote.request_id==r.id,
        m.GovernanceVote.sequence==len(votes)+1)) if decision=='approve' else None
    record(db,w,actor,'request.reviewed',{'id':r.id,'policy_id':p.id,
        'sequence':len(votes)+1,'decision':decision,'state':r.state,
        'membership_revision':last.membership_revision if last else None,
        'at':stamp(last.created_at) if last else None})
    return request_view(db,r)


def revoke_request(db,wid,actor,rid,revision):
    w=current_owner(db,wid,actor,lock=True);receipts(db,w)
    r=_get_request(db,wid,rid)
    check_request_seal(db,w,r)
    if r.revision!=revision or r.state not in ('pending','approved'):
        fail(409,'Only an unused request can be revoked')
    r.state='revoked';r.revision+=1;r.closed_at=m.now()
    record(db,w,actor,'request.revoked',{'id':r.id})
    return request_view(db,r)


def _consume(db,wid,actor,action,resource_id,payload,request_id,policy):
    if not request_id:fail(409,'Active governance policy requires a reviewed one-use request ID')
    r=_get_request(db,wid,request_id)
    check_request_seal(db,db.get(m.Workspace,wid,populate_existing=True),r)
    if r.state!='approved':fail(409,'Governance request is not approved and unused')
    if r.action!=action or r.resource_id!=resource_id or r.initiator_id!=actor or r.policy_id!=policy.id:
        fail(403,'Governance request is not authorized for this exact actor/action/resource')
    if r.rule_digest!=policy.rule_digest or r.effect_digest!=(json_hash(payload) if action=='policy.revoke' else effect_payload(action,resource_id,payload)):
        fail(409,'Effect or governance policy differs from approved content')
    if utc(r.expires_at)<=m.now() or (action!='policy.revoke' and utc(policy.expires_at)<=m.now()):
        fail(409,'Governance authority expired')
    if policy.state!='active':fail(409,'Governance policy revoked')
    _valid_reviews(db,policy,r,True)
    # SQL compare-and-swap is inside the SAME transaction as the native effect,
    # so a failed effect rolls the consumption back and a replay is rejected.
    changed=db.execute(update(m.GovernanceRequest).where(m.GovernanceRequest.id==r.id,
        m.GovernanceRequest.workspace_id==wid,m.GovernanceRequest.state=='approved',
        m.GovernanceRequest.revision==r.revision).values(state='consumed',
        revision=m.GovernanceRequest.revision+1,closed_at=m.now())
        .execution_options(synchronize_session=False))
    if changed.rowcount!=1:fail(409,'Governance grant already consumed or changed')
    w=db.get(m.Workspace,wid,populate_existing=True)
    record(db,w,actor,'request.consumed',{'id':r.id,'action':action,'resource_id':resource_id,
        'effect_digest':r.effect_digest})
    return r.id


def authorize_effect(db,wid,actor,action,resource_id,payload,request_id=None):
    """Mandatory native service gate. Active and expired policies always apply.

    Call only after original domain locks / authorization and before mutations.
    For an ungated action, an unsolicited request ID is refused rather than
    silently ignored. PostgreSQL locks serialize with governance changes.
    """
    company_lock(db,wid)
    p=matching_policy(db,wid,action,resource_id)
    if not p:
        if request_id:fail(409,'No active governance policy for supplied request ID')
        return None
    w=db.get(m.Workspace,wid,populate_existing=True)
    receipts(db,w)
    return _consume(db,wid,actor,action,resource_id,payload,request_id,p)


def revoke_policy(db,wid,actor,policy_id,request_id):
    w=current_owner(db,wid,actor,lock=True);receipts(db,w)
    p=_get_policy(db,wid,policy_id)
    if p.state!='active':fail(409,'Governance policy already revoked')
    payload={'policy_id':p.id,'rule_digest':p.rule_digest}
    _consume(db,wid,actor,'policy.revoke',policy_id,payload,request_id,p)
    p.state='revoked';p.revision+=1;p.revoked_at=m.now()
    record(db,w,actor,'policy.revoked',{'id':p.id,'revision':p.revision})
    return policy_view(p)
