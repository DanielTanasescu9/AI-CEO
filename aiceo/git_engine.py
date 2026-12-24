"""Bounded local Git plumbing over the existing Studio repository.

No checkout filters, project scripts, arbitrary commands, shell or network Git.
The host/operator and Git metadata are trusted; source files are not.
"""
from __future__ import annotations
import os,re,stat,subprocess,tempfile
from contextlib import contextmanager
from pathlib import Path
from fastapi import HTTPException
from .studio_core import StudioFiles,safe_path,content_ok,canonical,sha,MAX_FILES,MAX_UNPACKED

OID=re.compile(r'^[0-9a-f]{40}$')
BRANCH=re.compile(r'^(?:main|(?:studio|work)/[a-zA-Z0-9][a-zA-Z0-9_-]{0,47})$')
ZERO='0'*40
MAX_BRANCHES=60
MAX_OUTPUT=1_000_000

def fail(msg,code=409):raise HTTPException(code,msg)
def oid(value):
    if not isinstance(value,str) or not OID.fullmatch(value):fail('Invalid Git object identity',422)
    return value

def branch(value,write=False):
    if not isinstance(value,str) or not BRANCH.fullmatch(value) or (write and value=='main'):fail('Invalid or protected branch',422)
    return value

def env(extra=None):
    # Do not inherit Git configuration, alternate directories, tracing or credentials.
    e={k:v for k,v in os.environ.items() if k in ('PATH','HOME','USERPROFILE','SYSTEMROOT','WINDIR','TMP','TEMP','TMPDIR','LANG','LC_ALL')}
    e.update(GIT_CONFIG_NOSYSTEM='1',GIT_CONFIG_GLOBAL=os.devnull,GIT_TERMINAL_PROMPT='0',GIT_LFS_SKIP_SMUDGE='1',GIT_OPTIONAL_LOCKS='0',GIT_NO_REPLACE_OBJECTS='1',LC_ALL='C')
    if extra:e.update(extra)
    return e

class Git:
    def __init__(self,store:StudioFiles,wid:str):
        self.store=store;self.wid=wid;self.root=store.path(wid);g=self.root/'.git'
        if g.is_symlink() or not g.is_dir():fail('Private Git metadata missing or unsafe')
        for name in ('commondir','gitdir','objects/info/alternates','objects/info/http-alternates','shallow','info/grafts'):
            if (g/name).exists() or (g/name).is_symlink():fail('Unsupported Git metadata indirection')
        for name in ('config','HEAD','index','objects','refs'):
            if (g/name).is_symlink():fail('Unsafe Git metadata link')
        config=self.run('config','--local','--no-includes','--list').decode('utf8','replace')
        allowed={'core.repositoryformatversion','core.filemode','core.bare','core.logallrefupdates','core.ignorecase','core.precomposeunicode'}
        if any(line.partition('=')[0].lower() not in allowed for line in config.splitlines()):fail('Unsupported repository-local Git configuration; reconcile with administrator')
        if self.run('rev-parse','--show-object-format').strip()!=b'sha1':fail('Unsupported Git object format')
    def run(self,*args,data=None,extra=None,allowed=(0,),max_output=MAX_OUTPUT):
        try:
            # Output bounds are checked before parsing; Git command set is fixed by callers.
            with tempfile.TemporaryFile() as out,tempfile.TemporaryFile() as err:
                r=subprocess.run(['git','--no-pager','--no-replace-objects','-c','core.hooksPath='+os.devnull,'-c','core.fsmonitor=false','-c','core.autocrlf=false','-c','protocol.allow=never',*args],cwd=self.root,env=env(extra),input=data,stdout=out,stderr=err,timeout=12,check=False)
                if r.returncode not in allowed:fail('Git operation rejected or failed')
                if out.tell()>max_output or err.tell()>MAX_OUTPUT:fail('Git output exceeds limit',413)
                out.seek(0);return out.read(max_output+1)
        except (OSError,subprocess.TimeoutExpired):fail('Git operation unavailable or timed out',503)
    def branches(self):
        raw=self.run('for-each-ref','--count='+str(MAX_BRANCHES+1),'--format=%(refname:short) %(objectname)','refs/heads/').decode('ascii','strict').splitlines()
        if len(raw)>MAX_BRANCHES:fail('Branch limit exceeded',413)
        result={}
        for row in raw:
            n,h=row.split(' ',1);result[branch(n)]=oid(h)
        return result
    def head(self):
        ref=self.run('symbolic-ref','HEAD').decode().strip()
        if not ref.startswith('refs/heads/'):fail('Detached HEAD is not supported')
        b=branch(ref[len('refs/heads/'):]);heads=self.branches()
        if b not in heads:fail('HEAD branch missing')
        return b,heads[b]
    def tree(self,commit):
        raw=self.run('ls-tree','-r','-z','--full-tree',oid(commit))
        rows={};total=0
        for row in raw.split(b'\0'):
            if not row:continue
            meta,p=row.split(b'\t',1);mode,kind,h=meta.decode('ascii').split(' ')
            if mode!='100644' or kind!='blob':fail('Only regular non-executable UTF-8 Git files are supported')
            name=p.decode('utf8','strict')
            if safe_path(name)!=name or name in rows:fail('Unsafe Git tree path')
            size=int(self.run('cat-file','-s',oid(h)).strip());total+=size
            if size>150000 or total>MAX_UNPACKED or len(rows)>=MAX_FILES:fail('Git tree exceeds Studio limits',413)
            data=self.run('cat-file','blob',h)
            if len(data)!=size:fail('Git blob size mismatch')
            rows[name]=content_ok(data)
        return rows
    def source(self):
        from .repository import secure_snapshot
        rows,_,_=secure_snapshot(self.root)
        return rows
    def reachable(self,h):
        h=oid(h)
        # Only commits reachable from this Studio repository's local branches.
        if self.run('cat-file','-t',h).strip()!=b'commit':fail('Git object is not a commit')
        if not self.run('for-each-ref','--count=1','--contains='+h,'--format=%(refname)','refs/heads/').strip():fail('Commit not reachable from local branches',404)
        return h
    def history(self,b):
        h=self.branches().get(branch(b))
        if not h:fail('Branch not found',404)
        ids=self.run('rev-list','--max-count=50',h).decode().splitlines();result=[]
        for c in ids:
            raw=self.run('show','-s','--format=%H%x00%P%x00%aI%x00%s',oid(c)).decode('utf8','replace').rstrip('\n').split('\0',3)
            result.append(dict(commit=raw[0],parents=raw[1].split(),date=raw[2],subject=raw[3][:200]))
        return result
    def status(self,w):
        b,h=self.head();source=self.source();committed=self.tree(h);rev=manifest(source)
        if w.branch!=b or w.revision_sha256!=rev:fail('Studio and Git metadata/source differ; reconciliation required')
        return dict(branch=b,head=h,tree_sha256=rev,dirty=source!=committed,branches=self.branches(),changes=diff(committed,source))
    def index_clean(self,h):
        # No diff drivers: compare stage-0 index to the commit's raw tree entries.
        index=self.run('ls-files','--stage','-z');tree=self.run('ls-tree','-r','-z','--full-tree',oid(h))
        expected=[]
        for row in tree.split(b'\0'):
            if row:
                meta,p=row.split(b'\t',1);m,k,o=meta.split(b' ');expected.append(m+b' '+o+b' 0\t'+p)
        return sorted(x for x in index.split(b'\0') if x)==sorted(expected)
    def tree_object(self,files):
        # Build a tree through a fresh temporary index, without reading .gitignore,
        # applying attributes/filters or touching the working tree/index.
        with tempfile.TemporaryDirectory() as temp:
            e={'GIT_INDEX_FILE':str(Path(temp)/'index')};records=[]
            self.run('read-tree','--empty',extra=e)
            for name,text in sorted(files.items()):
                if safe_path(name)!=name:fail('Invalid source path')
                body=text.encode('utf8');content_ok(body)
                h=oid(self.run('hash-object','-w','--stdin',data=body).decode().strip())
                records.append(('100644 '+h+'\t'+name).encode()+b'\0')
            self.run('update-index','-z','--index-info',data=b''.join(records),extra=e)
            return oid(self.run('write-tree',extra=e).decode().strip())
    def commit(self,files,parents,message,author):
        tree=self.tree_object(files);args=['commit-tree',tree]
        for p in parents:args+=['-p',oid(p)]
        e={'GIT_AUTHOR_NAME':author['name'],'GIT_AUTHOR_EMAIL':author['email'],'GIT_COMMITTER_NAME':author['name'],'GIT_COMMITTER_EMAIL':author['email']}
        return oid(self.run(*args,data=(message+'\n').encode(),extra=e).decode().strip())
    def set_ref(self,b,new,old):self.run('update-ref','--no-deref','refs/heads/'+branch(b,True),oid(new),oid(old))
    def reset_index(self,h):self.run('read-tree',oid(h))

def manifest(files):return sha(canonical([{'path':p,'size':len(t.encode()),'sha256':sha(t.encode())} for p,t in sorted(files.items())]))
def diff(a,b):
    return [{'path':p,'before_sha256':sha(a[p].encode()) if p in a else None,'after_sha256':sha(b[p].encode()) if p in b else None} for p in sorted(a.keys()|b.keys()) if a.get(p)!=b.get(p)]
def edits(a,b):return [dict(path=x['path'],operation='upsert' if x['path'] in b else 'delete',content=b.get(x['path'])) for x in diff(a,b)]
def validate_files(files):
    if not files or len(files)>MAX_FILES or sum(len(x.encode()) for x in files.values())>MAX_UNPACKED:fail('Resulting Git tree exceeds Studio bounds')
    for p,t in files.items():
        if safe_path(p)!=p or any(str(q) in files for q in Path(p).parents if str(q)!='.'):fail('Conflicting file/directory paths in merge')
        content_ok(t.encode())
        from .repository import SECRET_NAME,SECRET_TEXT
        if any(SECRET_NAME.search(x) or x.lower() in {'.netrc','.docker','.kube','.gnupg','id_dsa','id_ecdsa'} for x in Path(p).parts) or SECRET_TEXT.search(t):fail('Potential credential source rejected')

def author(name,email):
    if not re.fullmatch(r'[A-Za-z0-9 ._-]{1,70}',name) or not re.fullmatch(r'[A-Za-z0-9._+\-]+@[A-Za-z0-9.\-]{1,120}',email):fail('Invalid configurable commit identity',422)
    return {'name':name,'email':email}

def merge_files(base,ours,theirs,resolutions):
    result={};conflicts=[]
    for p in sorted(base.keys()|ours.keys()|theirs.keys()):
        a,b,c=base.get(p),ours.get(p),theirs.get(p)
        if b==c:val=b
        elif a==b:val=c
        elif a==c:val=b
        else:
            conflicts.append({'path':p,'base':a,'ours':b,'theirs':c})
            val=b if resolutions.get(p)=='ours' else c if resolutions.get(p)=='theirs' else None
        if val is not None:result[p]=val
    if set(resolutions)-{x['path'] for x in conflicts}:fail('Resolution does not match an actual conflict',422)
    return result,conflicts

def prepare(g,w,spec):
    s=g.status(w);b,h=s['branch'],s['head'];op=spec['operation'];target=spec.get('target');message=spec.get('message','');resolutions=spec.get('resolutions',{})
    if w.status!='ready':fail('Studio workspace locked')
    if not g.index_clean(h):fail('Staged Git changes or index conflict; reconcile before mutation')
    branch(b,True)
    if spec['expected_head']!=h or spec['expected_tree']!=s['tree_sha256']:fail('Stale Git head or source revision')
    source=g.source();current=g.tree(h);result=source;parents=[];target_head=None;conflicts=[]
    if op=='commit':
        if target or resolutions or not s['dirty']:fail('Commit requires uncommitted reviewed source and no target')
        parents=[h]
    elif op=='create_branch':
        if s['dirty']:fail('Commit reviewed changes before creating a branch')
        if not target or not target.startswith('work/') or target in s['branches'] or len(s['branches'])>=MAX_BRANCHES:fail('New branch must be an unused work/ name within limits')
        branch(target,True)
    elif op=='bundle':
        if target or resolutions or s['dirty'] or not spec['authorize_history_export']:fail('Bundle export requires clean source and explicit authorization of complete history')
        if len(g.run('rev-list','--max-count=101',h).splitlines())>100:fail('Bundle export supports at most 100 reachable commits',413)
    elif op in ('switch','merge'):
        if s['dirty']:fail('Commit reviewed changes before switching or merging')
        branch(target,op=='switch')
        if target==b or target not in s['branches']:fail('Choose another existing local branch')
        target_head=s['branches'][target]
        if op=='switch':result=g.tree(target_head)
        else:
            if target_head==h:fail('Branches already have the same head')
            bases=g.run('merge-base','--all',h,target_head).decode().splitlines()
            if len(bases)!=1:fail('Merge requires one unambiguous common ancestor')
            base=g.tree(bases[0]);result,conflicts=merge_files(base,current,g.tree(target_head),resolutions)
            if set(resolutions)!={x['path'] for x in conflicts}:
                return {'ready':False,'conflicts':[dict(path=x['path'],**{k+'_sha256':sha(x[k].encode()) if x[k] is not None else None for k in ('base','ours','theirs')}) for x in conflicts],'base':bases[0],'head':h,'target_head':target_head}
            parents=[h,target_head]
    else:fail('Unsupported local operation',422)
    if op not in ('merge',) and resolutions:fail('Conflict choices are only valid for merge',422)
    if op in ('commit','merge'):
        if not message.strip() or len(message)>300 or any(ord(x)<32 for x in message):fail('Commit requires a bounded single-line message',422)
        author(spec['author_name'],spec['author_email'])
    elif message:fail('This operation does not accept a message',422)
    validate_files(result)
    if result!=source and op in ('merge','switch'):g.store.changes(g.wid,edits(source,result))
    return {'ready':True,'operation':op,'branch':b,'head':h,'source_sha256':manifest(source),'target':target,'target_head':target_head,'result_sha256':manifest(result),'parents':parents,'changes':diff(current,result),'conflict_paths':[x['path'] for x in conflicts]},result

def preview_diff(a,b):
    import difflib
    out=[];size=0;limit=120000
    for row in diff(a,b):
        p=row['path'];lines=difflib.unified_diff(a.get(p,'').splitlines(keepends=True),b.get(p,'').splitlines(keepends=True),fromfile='a/'+p,tofile='b/'+p,n=3)
        for line in lines:
            size+=len(line.encode())
            if size>limit:return {'text':''.join(out),'truncated':True}
            out.append(line)
    return {'text':''.join(out),'truncated':False}

def execute(g,plan,result,spec):
    op=plan['operation'];h=plan['head'];b=plan['branch'];target=plan['target'];new=h;newbranch=b
    if op=='create_branch':g.set_ref(target,h,ZERO)
    elif op=='switch':
        source=g.source();changes=edits(source,result)
        if changes:g.store.apply(g.wid,g.store.changes(g.wid,changes))
        if manifest(g.source())!=plan['result_sha256']:fail('Branch switch tree mismatch')
        new=plan['target_head'];newbranch=target
        if g.branches().get(target)!=new:fail('Target branch moved during switch')
        g.run('symbolic-ref','HEAD','refs/heads/'+target);g.reset_index(new)
    elif op in ('commit','merge'):
        new=g.commit(result,plan['parents'],spec['message'],author(spec['author_name'],spec['author_email']))
        if op=='merge':
            source=g.source();changes=edits(source,result)
            if changes:g.store.apply(g.wid,g.store.changes(g.wid,changes))
        if manifest(g.source())!=plan['result_sha256'] or manifest(g.tree(new))!=plan['result_sha256']:fail('Git commit/tree mismatch')
        g.set_ref(b,new,h);g.reset_index(new)
    else:fail('Unsupported operation')
    if g.head()!=(newbranch,new) or not g.index_clean(new) or manifest(g.source())!=plan['result_sha256']:fail('Git postcondition failed; reconciliation required')
    if op=='create_branch' and g.branches().get(target)!=h:fail('Created branch postcondition failed')
    return {'branch':newbranch,'head':new,'tree_sha256':plan['result_sha256'],'created_branch':target if op=='create_branch' else None}


@contextmanager
def operation_lock(g):
    """Prevent active local Git mutation/reconciliation overlap across API processes.
    No automatic replay. On unsupported platforms mutations fail closed.
    """
    path=g.root/'.git'/'aiceo-operation.lock'
    try:
        import fcntl
    except ImportError:fail('Git mutation lock is unavailable on this host',503)
    try:
        fd=os.open(path,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    except (OSError,AttributeError):fail('Cannot open safe Git operation lock',503)
    try:
        st=os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1:fail('Unsafe Git operation lock')
        try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except (OSError,BlockingIOError):fail('Another Git operation is active')
        yield
    finally:os.close(fd)

def reconcile_local(g,p,spec):
    """Observe exact before or after state only; no ref/index/source writes."""
    b,h=g.head();rev=manifest(g.source());heads=g.branches();op=p['operation'];target=p['target']
    if not g.index_clean(h):fail('Index differs from HEAD; administrator reconciliation required')
    before=b==p['branch'] and h==p['head'] and rev==p['source_sha256']
    if op=='bundle':
        if before:return 'not_applied',{'branch':b,'head':h,'tree_sha256':rev,'reconciled':True}
    elif op=='create_branch':
        if before and heads.get(target)==h:return 'applied',{'branch':b,'head':h,'tree_sha256':rev,'created_branch':target,'reconciled':True}
        if before and target not in heads:return 'not_applied',{'branch':b,'head':h,'tree_sha256':rev,'reconciled':True}
    elif op=='switch':
        if b==target and h==p['target_head'] and rev==p['result_sha256'] and manifest(g.tree(h))==rev:return 'applied',{'branch':b,'head':h,'tree_sha256':rev,'reconciled':True}
        if before:return 'not_applied',{'branch':b,'head':h,'tree_sha256':rev,'reconciled':True}
    elif op in ('commit','merge'):
        if before:return 'not_applied',{'branch':b,'head':h,'tree_sha256':rev,'reconciled':True}
        if b==p['branch'] and h!=p['head'] and rev==p['result_sha256'] and manifest(g.tree(h))==rev:
            raw=g.run('show','-s','--format=%P%x00%an%x00%ae%x00%B',h).decode('utf8','strict').rstrip('\n').split('\0',3)
            if raw==[' '.join(p['parents']),spec['author_name'],spec['author_email'],spec['message']]:return 'applied',{'branch':b,'head':h,'tree_sha256':rev,'reconciled':True}
    fail('Git state is ambiguous; administrator must reconcile without automatic replay')


def export_bundle(g,plan,artifact_store):
    """Produce a local immutable transfer artifact for the reviewed branch/history.
    No Git network transport, source publication or remote modification.
    """
    ref='refs/heads/'+branch(plan['branch'],True)
    if g.head()!=(plan['branch'],plan['head']) or manifest(g.source())!=plan['source_sha256']:fail('Bundle source changed')
    raw=g.run('bundle','create','-',ref,max_output=8_000_000)
    with tempfile.TemporaryDirectory() as temp:
        f=Path(temp)/'source.bundle';f.write_bytes(raw)
        heads=g.run('bundle','list-heads',str(f)).decode('ascii','strict').strip().splitlines()
        if heads!=[plan['head']+' '+ref]:fail('Unexpected bundle reference')
        g.run('bundle','verify',str(f))
    if g.head()!=(plan['branch'],plan['head']) or manifest(g.source())!=plan['source_sha256']:fail('Bundle source changed during generation')
    digest=artifact_store.save(raw)
    return {'branch':plan['branch'],'head':plan['head'],'tree_sha256':plan['source_sha256'],'bundle_sha256':digest,'bytes':len(raw),'contains_complete_branch_history':True}
