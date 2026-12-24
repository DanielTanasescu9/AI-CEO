"""Optional, repository-bound GitHub REST integration. No Git credential helpers or pushes."""
import os,re
from urllib.parse import quote
from .external_transport import exchange,strict_json,ExternalDenied
from .git_engine import fail,oid
from .studio_core import canonical,sha

REPO=re.compile(r'^[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}$')
REF=re.compile(r'^[A-Za-z0-9][A-Za-z0-9_-]*(?:/[A-Za-z0-9][A-Za-z0-9_-]*)*$')

def binding(wid):
    try:
        data=strict_json(os.environ.get('AI_CEO_GITHUB_BINDINGS','{}'));b=data.get(wid)
        if not b:return None
        if set(b)!={'repository','token_env'} or not REPO.fullmatch(b['repository']) or b['repository'].endswith('.') or not re.fullmatch(r'AI_CEO_GITHUB_TOKEN_[A-Z0-9_]{1,60}',b['token_env']):raise ValueError()
        return {'repository':b['repository'],'token_env':b['token_env']}
    except (ValueError,TypeError,AttributeError):fail('Invalid GitHub binding configuration',503)

def available(wid):
    b=binding(wid)
    return {'configured':bool(b),'repository':b['repository'] if b else None,'credential_available':bool(b and os.environ.get(b['token_env']))}

def require(wid):
    b=binding(wid)
    if not b or not os.environ.get(b['token_env']):fail('GitHub is disabled or its scoped credential is unavailable',403)
    return b

def ref(value):
    if not isinstance(value,str) or len(value)>100 or not REF.fullmatch(value):fail('Invalid remote branch name',422)
    return value

def call(b,path,method='GET',payload=None):
    token=os.environ.get(b['token_env'])
    if not token or len(token)>512 or any(ord(c)<33 or ord(c)>126 for c in token):fail('GitHub scoped credential unavailable',403)
    try:
        raw,_=exchange('https://api.github.com/repos/'+b['repository']+path,{'api.github.com'},method=method,headers={'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28','User-Agent':'AI-CEO'},payload=payload,max_bytes=512000,timeout=10)
        return strict_json(raw)
    except (ExternalDenied,ValueError,TypeError,RecursionError):fail('GitHub request failed or response is uncertain',502)

def branch_head(b,name):
    v=call(b,'/branches/'+quote(ref(name),safe=''))
    if not isinstance(v,dict) or v.get('name')!=name or not isinstance(v.get('commit'),dict):fail('Unexpected GitHub branch response',502)
    return oid(v['commit'].get('sha'))

def pull(b,p):
    try:
        number=p['number'];head=p['head'];base=p['base'];state=p['state']
        if type(number)!=int or number<1 or state not in ('open','closed') or base['repo']['full_name'].lower()!=b['repository'].lower():raise ValueError()
        return {'number':number,'state':state,'merged':bool(p.get('merged_at')),'draft':p.get('draft') is True,'title':str(p.get('title',''))[:300],'body_sha256':sha((p.get('body') or '').encode('utf8')), 'head':ref(head['ref']),'head_sha':oid(head['sha']),'head_repo':head['repo']['full_name'] if head.get('repo') else None,'base':ref(base['ref']),'base_sha':oid(base['sha']),'url':'https://github.com/'+b['repository']+'/pull/'+str(number)}
    except (ValueError,TypeError,KeyError,AttributeError):fail('Unexpected GitHub pull request response',502)

def list_pulls(b):
    v=call(b,'/pulls')
    if not isinstance(v,list) or len(v)>30:fail('Unexpected GitHub pull request listing',502)
    return [pull(b,p) for p in v]

def prepare(w,g,spec,*,probe=True):
    b=require(w.id);s=g.status(w)
    if w.status!='ready' or s['dirty'] or not g.index_clean(s['head']):fail('Commit reviewed changes before opening a pull request')
    if spec['expected_head']!=s['head'] or spec['expected_tree']!=s['tree_sha256']:fail('Stale local Git revision')
    head,base=ref(spec['remote_head']),ref(spec['remote_base'])
    if head==base or head in ('main','master'):fail('Pull request must originate from a distinct non-protected branch',422)
    if not spec['authorize_remote']:fail('Explicit authorization required to transmit PR metadata',403)
    if probe and (branch_head(b,head)!=s['head'] or branch_head(b,base)!=spec['remote_base_sha']):fail('Remote branches differ from approved revisions')
    oid(spec['remote_base_sha'])
    if not spec['message'].strip() or any(ord(c)<32 for c in spec['message']):fail('Pull request title required',422)
    return {'ready':True,'operation':'github_pr','branch':s['branch'],'head':s['head'],'source_sha256':s['tree_sha256'],'result_sha256':s['tree_sha256'],'repository':b['repository'],'binding_sha256':sha(canonical(b)),'remote_head':head,'remote_base':base,'remote_base_sha':spec['remote_base_sha'],'title':spec['message'],'body':spec['remote_body'],'draft':True}

def matches(p,plan):
    return p['head_sha']==plan['head'] and p['base_sha']==plan['remote_base_sha'] and p['head']==plan['remote_head'] and p['base']==plan['remote_base'] and (p['head_repo'] or '').lower()==plan['repository'].lower() and p['state']=='open' and p['draft'] and p['title']==plan['title'] and p['body_sha256']==sha(plan['body'].encode('utf8'))

def execute(w,plan):
    b=require(w.id)
    if sha(canonical(b))!=plan['binding_sha256']:fail('GitHub binding changed',403)
    p=pull(b,call(b,'/pulls',method='POST',payload={'title':plan['title'],'body':plan['body'],'head':plan['remote_head'],'base':plan['remote_base'],'draft':True,'maintainer_can_modify':False}))
    if not matches(p,plan):fail('GitHub created a PR with unexpected state; inspect remotely',502)
    return p
