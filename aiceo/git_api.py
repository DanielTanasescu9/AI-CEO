"""Owner-scoped Git review, fixed Git operations and optional draft PR integration."""
from typing import Literal,Annotated
from fastapi import APIRouter,Depends,Request
from fastapi.responses import Response
from pydantic import BaseModel,ConfigDict,Field
from sqlalchemy import select,update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from .security import identity,get_db
from .models import GitReview,StudioWorkspace,Membership
from .services import within,audit
from .studio_core import StudioFiles,canonical,sha,safe_path
from . import git_engine as ge,github_pr as gh

router=APIRouter(prefix='/api/git')
class Spec(BaseModel):
    model_config=ConfigDict(extra='forbid')
    request_key:str=Field(pattern='^[A-Za-z0-9._:-]{8,100}$')
    operation:Literal['commit','create_branch','switch','merge','bundle','github_pr']
    expected_head:str=Field(pattern='^[a-f0-9]{40}$')
    expected_tree:str=Field(pattern='^[a-f0-9]{64}$')
    target:str|None=Field(default=None,max_length=60)
    message:str=Field(default='',max_length=300)
    author_name:str=Field(default='AI-CEO Studio',max_length=70)
    author_email:str=Field(default='studio@localhost',max_length=150)
    resolutions:dict[Annotated[str,Field(min_length=1,max_length=160)],Literal['ours','theirs']]=Field(default_factory=dict,max_length=30)
    remote_head:str=Field(default='',max_length=100)
    remote_base:str=Field(default='',max_length=100)
    remote_base_sha:str=Field(default='',max_length=40)
    remote_body:str=Field(default='',max_length=2000)
    authorize_remote:bool=False
    authorize_history_export:bool=False
class Decision(BaseModel):
    model_config=ConfigDict(extra='forbid')
    decision:Literal['approve','reject']
    payload_hash:str=Field(pattern='^[a-f0-9]{64}$')

def workspace(db,ctx,wid):return within(db,StudioWorkspace,wid,ctx['workspace_id'])
def git(request,w):return ge.Git(StudioFiles(str(request.app.state.artifact_store.root)),w.id)
def checked(db,ctx,rid):
    r=within(db,GitReview,rid,ctx['workspace_id']);w=workspace(db,ctx,r.studio_workspace_id)
    if sha(canonical(r.payload))!=r.payload_hash or (r.result is not None and sha(canonical(r.result))!=r.result_hash) or r.payload.get('studio_id')!=w.id:ge.fail('Git review integrity mismatch')
    return r,w

def view(r):return dict(id=r.id,studio_workspace_id=r.studio_workspace_id,status=r.status,payload=r.payload,payload_hash=r.payload_hash,result=r.result,result_hash=r.result_hash,created_at=r.created_at)
def validate_spec(s):
    if s['authorize_history_export'] and s['operation']!='bundle':ge.fail('History export consent applies only to bundle export',422)
    if s['operation']=='github_pr':
        if s['target'] or s['resolutions']:ge.fail('Unexpected local Git fields for PR',422)
    elif any(s[k] for k in ('remote_head','remote_base','remote_base_sha','remote_body','authorize_remote')):ge.fail('Unexpected remote fields for local Git operation',422)

def build(g,w,s):
    validate_spec(s)
    if s['operation']=='github_pr':return gh.prepare(w,g,s),None
    out=ge.prepare(g,w,s)
    return out if isinstance(out,tuple) else (out,None)

@router.get('/workspaces/{wid}')
def state(wid:str,request:Request,ctx=Depends(identity),db:Session=Depends(get_db)):
    w=workspace(db,ctx,wid);g=git(request,w)
    return {**g.status(w),'workspace_status':w.status,'index_clean':g.index_clean(g.head()[1]),'github':gh.available(w.id)}
@router.get('/workspaces/{wid}/history')
def history(wid:str,branch:str,request:Request,ctx=Depends(identity),db:Session=Depends(get_db)):
    w=workspace(db,ctx,wid);return git(request,w).history(branch)
@router.get('/workspaces/{wid}/compare')
def compare(wid:str,base:str,candidate:str,request:Request,ctx=Depends(identity),db:Session=Depends(get_db)):
    w=workspace(db,ctx,wid);g=git(request,w);a=g.tree(g.reachable(base));b=g.tree(g.reachable(candidate));return {'base':base,'candidate':candidate,'changes':ge.diff(a,b),'diff':ge.preview_diff(a,b)}
@router.get('/workspaces/{wid}/commit-file')
def commit_file(wid:str,commit:str,path:str,request:Request,ctx=Depends(identity),db:Session=Depends(get_db)):
    w=workspace(db,ctx,wid);g=git(request,w);files=g.tree(g.reachable(commit));path=safe_path(path)
    if path not in files:ge.fail('File not in commit',404)
    return {'path':path,'commit':commit,'content':files[path],'sha256':sha(files[path].encode())}
@router.get('/workspaces/{wid}/reviews')
def reviews(wid:str,ctx=Depends(identity),db:Session=Depends(get_db)):
    w=workspace(db,ctx,wid);return [view(checked(db,ctx,r.id)[0]) for r in db.scalars(select(GitReview).where(GitReview.workspace_id==w.workspace_id,GitReview.studio_workspace_id==w.id).order_by(GitReview.created_at.desc()).limit(30))]
@router.get('/reviews/{rid}')
def detail(rid:str,ctx=Depends(identity),db:Session=Depends(get_db)):return view(checked(db,ctx,rid)[0])
@router.post('/workspaces/{wid}/reviews',status_code=201)
def stage(wid:str,payload:Spec,request:Request,ctx=Depends(identity),db:Session=Depends(get_db)):
    w=workspace(db,ctx,wid);s=payload.model_dump()
    def prior():return db.scalar(select(GitReview).where(GitReview.workspace_id==w.workspace_id,GitReview.studio_workspace_id==w.id,GitReview.request_key==s['request_key']))
    def replay(r):
        checked(db,ctx,r.id)
        if r.payload['spec']!=s:ge.fail('Git review key already used for a different request')
        return view(r)
    old=prior()
    if old:return replay(old)
    g=git(request,w);plan,result=build(g,w,s)
    if not plan['ready']:return plan # unresolved conflict, no executable approval created
    if s['operation']=='github_pr':
        # Uncertain publication cannot be retried under a new request key.
        for r in db.scalars(select(GitReview).where(GitReview.studio_workspace_id==w.id,GitReview.status.in_(['applying','uncertain','applied']))):
            prev=r.payload.get('plan',{})
            if prev.get('operation')=='github_pr' and all(prev.get(k)==plan.get(k) for k in ('repository','remote_head','remote_base','head')):ge.fail('PR for these revisions already submitted or uncertain')
    data={'studio_id':w.id,'spec':s,'plan':plan};r=GitReview(workspace_id=w.workspace_id,studio_workspace_id=w.id,actor_id=ctx['user'].id,request_key=s['request_key'],payload=data,payload_hash=sha(canonical(data)))
    try:
        db.add(r);db.flush();audit(db,w.workspace_id,ctx['user'].id,'git.review.created',{'review_id':r.id,'payload_hash':r.payload_hash,'operation':s['operation']});db.commit()
    except IntegrityError:
        db.rollback();old=prior()
        if old:return replay(old)
        ge.fail('Git review creation conflict')
    return view(r)
@router.get('/reviews/{rid}/diff')
def review_diff(rid:str,request:Request,ctx=Depends(identity),db:Session=Depends(get_db)):
    r,w=checked(db,ctx,rid);g=git(request,w);s=r.payload['spec'];p=r.payload['plan']
    if s['operation']=='github_pr':return {'text':'','truncated':False}
    fresh,result=build(g,w,s)
    if fresh!=p:ge.fail('Git review has become stale')
    return ge.preview_diff(g.tree(p['head']),result)
@router.post('/reviews/{rid}/decision')
def decide(rid:str,payload:Decision,request:Request,ctx=Depends(identity),db:Session=Depends(get_db)):
    # Rejection is a database-only CAS; it must remain available even if source is unsafe.
    if payload.decision=='reject':return _decide(rid,payload,request,ctx,db)
    r,w=checked(db,ctx,rid);g=git(request,w)
    with ge.operation_lock(g):
        db.rollback()
        return _decide(rid,payload,request,ctx,db)

def _decide(rid,payload,request,ctx,db):
    r,w=checked(db,ctx,rid)
    from .company_authority import owner_http
    owner_http(db,w.workspace_id,ctx['user'].id)
    if payload.payload_hash!=r.payload_hash:ge.fail('Approval hash mismatch')
    if r.status!='pending':
        if (r.status=='applied' and payload.decision=='approve') or (r.status=='rejected' and payload.decision=='reject'):return view(r)
        ge.fail('Git review is already decided or uncertain')
    if payload.decision=='reject':
        if db.execute(update(GitReview).where(GitReview.id==r.id,GitReview.status=='pending').values(status='rejected',decided_by=ctx['user'].id)).rowcount!=1:ge.fail('Concurrent Git decision')
        audit(db,w.workspace_id,ctx['user'].id,'git.review.rejected',{'review_id':r.id});db.commit();db.refresh(r);return view(r)
    owner_http(db,w.workspace_id,r.actor_id,r.created_at)
    g=git(request,w);s=r.payload['spec'];p=r.payload['plan'];fresh,result=build(g,w,s)
    if fresh!=p:ge.fail('Git review has become stale')
    # Existing Studio fence excludes concurrent source approval. No filesystem/network work before durable claim.
    if db.execute(update(StudioWorkspace).where(StudioWorkspace.id==w.id,StudioWorkspace.status=='ready',StudioWorkspace.branch==p['branch'],StudioWorkspace.revision_sha256==p['source_sha256']).values(status='applying')).rowcount!=1:ge.fail('Concurrent Studio write')
    if db.execute(update(GitReview).where(GitReview.id==r.id,GitReview.status=='pending').values(status='applying',decided_by=ctx['user'].id)).rowcount!=1:ge.fail('Concurrent Git decision')
    remote=s['operation']=='github_pr'
    if remote:
        for other in db.scalars(select(GitReview).where(GitReview.studio_workspace_id==w.id,GitReview.id!=r.id,GitReview.status.in_(['applying','uncertain','applied']))):
            prev=other.payload.get('plan',{})
            if prev.get('operation')=='github_pr' and all(prev.get(k)==p.get(k) for k in ('repository','remote_head','remote_base','head')):ge.fail('PR already submitted or uncertain')
    audit(db,w.workspace_id,ctx['user'].id,'git.review.claimed',{'review_id':r.id,'payload_hash':r.payload_hash});db.commit()
    try:
        # Revalidate once more under the persisted fence (without bypassing policy).
        db.refresh(w)
        owner_http(db,w.workspace_id,ctx['user'].id)
        owner_http(db,w.workspace_id,r.actor_id,r.created_at)
        actual=g.status(w)
        if not db.scalar(select(Membership.id).where(Membership.workspace_id==w.workspace_id,Membership.user_id==ctx['user'].id,Membership.role=='owner')):ge.fail('Owner authority revoked before execution',403)
        if actual['head']!=p['head'] or actual['tree_sha256']!=p['source_sha256'] or actual['branch']!=p['branch'] or not g.index_clean(p['head']):ge.fail('Git state changed after admission')
        if remote:
            b=gh.require(w.id)
            if sha(canonical(b))!=p['binding_sha256'] or gh.branch_head(b,p['remote_head'])!=p['head'] or gh.branch_head(b,p['remote_base'])!=p['remote_base_sha']:ge.fail('Remote branch or credential binding changed')
            outcome=gh.execute(w,p)
        else:
            if p['target_head'] and g.branches().get(p['target'])!=p['target_head']:ge.fail('Target branch moved after admission')
            if p['operation']=='create_branch' and p['target'] in g.branches():ge.fail('Target branch already exists')
            outcome=ge.export_bundle(g,p,request.app.state.artifact_store) if p['operation']=='bundle' else ge.execute(g,p,result,s)
    except Exception:
        with request.app.state.session_factory.begin() as recovery:
            rr=recovery.get(GitReview,rid);ww=recovery.get(StudioWorkspace,w.id);rr.status='uncertain';ww.status='ready' if remote else 'needs_reconciliation'
            audit(recovery,ww.workspace_id,ctx['user'].id,'git.review.uncertain',{'review_id':rid})
        raise
    with request.app.state.session_factory.begin() as final:
        rr=final.get(GitReview,rid);ww=final.get(StudioWorkspace,w.id)
        if rr.status!='applying' or ww.status!='applying':ge.fail('Git settlement state changed')
        rr.status='applied';rr.result=outcome;rr.result_hash=sha(canonical(outcome));ww.status='ready'
        if not remote:ww.branch=outcome['branch'];ww.revision_sha256=outcome['tree_sha256']
        audit(final,ww.workspace_id,ctx['user'].id,'git.review.applied',{'review_id':rid,'result_hash':rr.result_hash})
    db.expire_all();return view(db.get(GitReview,rid))

@router.get('/workspaces/{wid}/github/branch')
def remote_branch(wid:str,name:str,ctx=Depends(identity),db:Session=Depends(get_db)):
    w=workspace(db,ctx,wid);return {'name':name,'sha':gh.branch_head(gh.require(w.id),name)}
@router.get('/workspaces/{wid}/github/pulls')
def remote_pulls(wid:str,ctx=Depends(identity),db:Session=Depends(get_db)):
    w=workspace(db,ctx,wid);return gh.list_pulls(gh.require(w.id))
@router.get('/workspaces/{wid}/github/pulls/{number}')
def remote_pull(wid:str,number:int,ctx=Depends(identity),db:Session=Depends(get_db)):
    w=workspace(db,ctx,wid)
    if not 1<=number<=2147483647:ge.fail('Invalid pull request number',422)
    b=gh.require(w.id);return gh.pull(b,gh.call(b,'/pulls/'+str(number)))


class Reconcile(BaseModel):
    model_config=ConfigDict(extra='forbid')
    payload_hash:str=Field(pattern='^[a-f0-9]{64}$')
    confirm_stopped:bool=False
    remote_number:int|None=Field(default=None,ge=1,le=2147483647)

@router.post('/reviews/{rid}/reconcile')
def reconcile(rid:str,payload:Reconcile,request:Request,ctx=Depends(identity),db:Session=Depends(get_db)):
    r,w=checked(db,ctx,rid);g=git(request,w)
    if not payload.confirm_stopped:ge.fail('Confirm no active operator or execution before reconciliation',403)
    with ge.operation_lock(g):
        db.rollback();r,w=checked(db,ctx,rid)
        if r.payload_hash!=payload.payload_hash or r.status not in ('uncertain','applying'):ge.fail('Review is not eligible for reconciliation')
        p=r.payload['plan'];s=r.payload['spec'];remote=p['operation']=='github_pr'
        if remote:
            if not payload.remote_number:ge.fail('Provide an observed remote PR number; absence cannot prove no action',422)
            b=gh.require(w.id)
            if sha(canonical(b))!=p['binding_sha256']:ge.fail('GitHub binding changed')
            v=gh.pull(b,gh.call(b,'/pulls/'+str(payload.remote_number)))
            if not gh.matches(v,p):ge.fail('Observed remote PR does not match approved request')
            outcome={**v,'reconciled':True,'observation_only':True};state='applied'
            if r.status=='applying':
                x=g.status(w)
                if w.status!='applying' or x['head']!=p['head'] or x['tree_sha256']!=p['source_sha256'] or x['branch']!=p['branch']:ge.fail('Local fence cannot be safely reconciled')
                w.status='ready'
        else:
            if payload.remote_number is not None or w.status not in ('applying','needs_reconciliation'):ge.fail('Local Git fence is not recoverable')
            state,outcome=ge.reconcile_local(g,p,s)
            w.status='ready';w.branch=outcome['branch'];w.revision_sha256=outcome['tree_sha256']
        r.status=state;r.result=outcome;r.result_hash=sha(canonical(outcome));audit(db,w.workspace_id,ctx['user'].id,'git.review.reconciled',{'review_id':r.id,'state':state,'result_hash':r.result_hash});db.commit();return view(r)


@router.get('/reviews/{rid}/bundle')
def bundle_download(rid:str,request:Request,ctx=Depends(identity),db:Session=Depends(get_db)):
    r,w=checked(db,ctx,rid)
    if r.status!='applied' or r.payload['plan']['operation']!='bundle' or not r.result or not r.result.get('bundle_sha256'):ge.fail('No approved bundle available',404)
    try:raw=request.app.state.artifact_store.read(r.result['bundle_sha256'])
    except (OSError,ValueError):ge.fail('Bundle missing or corrupt',409)
    if len(raw)!=r.result['bytes']:ge.fail('Bundle size mismatch')
    return Response(content=raw,media_type='application/x-git-bundle',headers={'Content-Disposition':'attachment; filename="aiceo-reviewed-history.bundle"','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})
