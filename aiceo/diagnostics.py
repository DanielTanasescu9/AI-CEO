"""Milestone 21: static diagnostics, candidate test inventory and evidence comparison.
No imported source, test collection, shell commands, or claims of independent qualification.
"""
from __future__ import annotations
import ast,json,tomllib,re
from pathlib import PurePosixPath
from fastapi import HTTPException
from sqlalchemy import select
from . import repository as repo
from .execution_protocol import digest as wire_digest, CHECKS, validate_spec, ExecutionDenied
from .models import DiagnosticReport, DiagnosticRollback, StudioCheck, EnvironmentExecution
from .engineering import text_hash

VERSION='diagnostics-v1'
MAX_FINDINGS=180
MAX_TESTS=400
CONFIG_NAMES={'pytest.ini','pyproject.toml','setup.cfg','tox.ini','conftest.py','setup.py','package.json','package-lock.json','requirements.txt','requirements-dev.txt','uv.lock','poetry.lock','pdm.lock','Pipfile','Pipfile.lock'}

def fail(message,status=409):raise HTTPException(status,message)

def is_test_input(path):
    p=PurePosixPath(path);name=p.name
    return (any(x.lower() in ('test','tests','testing','__tests__') for x in p.parts[:-1]) or name.startswith('test_') or name.endswith(('_test.py','.test.js','.test.ts','.spec.js','.spec.ts')) or name in CONFIG_NAMES or name.startswith('requirements'))

def inspect_source(files,source):
    tests=[];findings=[];checks=[];truncated=False;test_inputs=[]
    def append(items,value,cap):
        nonlocal truncated
        if len(items)<cap:items.append(value)
        else:truncated=True
    def finding(path,line,rule,severity,message):
        row={'path':path,'line':line,'rule':rule,'severity':severity,'message':message,'source_sha256':text_hash(files[path])}
        append(findings,{**row,'id':repo.digest(row)},MAX_FINDINGS)
    def candidate(path,node,name):
        append(tests,{'path':path,'name':name,'line':node.lineno,'source_sha256':text_hash(files[path])},MAX_TESTS)
    for path,body in sorted(files.items()):
        p=PurePosixPath(path);suffix=p.suffix.lower()
        if is_test_input(path):test_inputs.append({'path':path,'sha256':text_hash(body)})
        if suffix not in ('.py','.pyi','.json','.toml'):continue
        status='PASS';kind='syntax_only'
        try:
            if suffix in ('.py','.pyi'):
                tree=ast.parse(body,filename=path);compile(tree,path,'exec',dont_inherit=True)
                if p.name.startswith('test_') or p.name.endswith('_test.py'):
                    for n in tree.body:
                        if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name.startswith('test_'):candidate(path,n,n.name)
                        if isinstance(n,ast.ClassDef):
                            # Candidate inventory, not actual pytest collection (custom collectors may differ).
                            for f in n.body:
                                if isinstance(f,(ast.FunctionDef,ast.AsyncFunctionDef)) and f.name.startswith('test_'):candidate(path,f,n.name+'::'+f.name)
                for n in ast.walk(tree):
                    if not isinstance(n,ast.Call):continue
                    func=n.func
                    name=func.id if isinstance(func,ast.Name) else (func.value.id+'.'+func.attr if isinstance(func,ast.Attribute) and isinstance(func.value,ast.Name) else '')
                    if name in ('eval','exec','builtins.eval','builtins.exec','os.system','pickle.loads','pickle.load','marshal.loads','marshal.load','yaml.unsafe_load'):
                        finding(path,n.lineno,'potential_unsafe_call','warning','Review potentially unsafe call: '+name)
                    if name.startswith('subprocess.') and any(k.arg=='shell' and isinstance(k.value,ast.Constant) and k.value.value is True for k in n.keywords):
                        finding(path,n.lineno,'shell_true','warning','Review subprocess invocation with shell=True')
            elif suffix=='.json':json.loads(body,object_pairs_hook=repo.json_pairs,parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
            else:tomllib.loads(body)
        except (SyntaxError,ValueError,TypeError,RecursionError,OverflowError,UnicodeError) as e:
            status='FAIL';finding(path,getattr(e,'lineno',1) or 1,'invalid_syntax','error','Source failed static syntax validation')
        checks.append({'path':path,'sha256':text_hash(body),'kind':kind,'status':status})
    spec_hashes={}
    for name in CHECKS:
        spec={'operation':'studio','check':name,'files':files,'tree_sha256':source['tree_sha256']}
        try:validate_spec(spec);spec_hashes[name]=wire_digest(spec)
        except (ExecutionDenied,ValueError,TypeError,UnicodeError):pass
    return {'version':VERSION,'source':source,'manifest':[{'path':p,'size':len(body.encode('utf8')),'sha256':text_hash(body)} for p,body in sorted(files.items())],'checks':checks,'findings':findings,'test_candidates':tests,'test_inputs':test_inputs,'test_inputs_sha256':repo.digest(test_inputs),'runner_specs':spec_hashes,'truncated':truncated,'runtime_qualification':'NOT_RUN','security_qualification':'NOT_RUN','collection':'static_candidates_only'}

def checked_report(db,report,w=None,*,current=False):
    if report.data_sha256!=repo.digest(report.data) or report.data.get('source',{}).get('tree_sha256')!=report.tree_sha256 or repo.digest(report.data.get('manifest'))!=report.tree_sha256:fail('Diagnostic report integrity failed')
    if w and (report.studio_workspace_id!=w.id or report.workspace_id!=w.workspace_id):fail('Diagnostic report not found',404)
    if current:
        idx,files=repo.checked(db,w)
        if report.data['source']!=repo.reference(idx):fail('Diagnostic source generation changed')
        return files
    return report.data

def runtime_evidence(db,report,w,check_id):
    checked_report(db,report,w)
    c=db.get(StudioCheck,check_id)
    if not c or c.workspace_id!=w.workspace_id or c.studio_workspace_id!=w.id:fail('Studio check not found',404)
    if c.tree_sha256!=report.tree_sha256 or c.check_name not in report.data['runner_specs']:fail('Check is not bound to report source and supported operation')
    env=db.scalar(select(EnvironmentExecution).where(EnvironmentExecution.studio_check_id==c.id))
    if not env:
        # A legacy or disabled check cannot establish a test result.
        return {'check_id':c.id,'operation':c.check_name,'status':'NOT_RUN','reason':'No canonical runner receipt','qualification':'NOT_RUN'}
    if env.workspace_id!=w.workspace_id or env.project_id!=w.project_id or env.spec_sha256!=report.data['runner_specs'][c.check_name]:fail('Runner scope or request hash mismatch')
    if env.state in ('admitted','unknown'):return {'check_id':c.id,'operation':c.check_name,'execution_id':env.id,'status':'UNCERTAIN','qualification':'NOT_RUN'}
    if env.state=='not_dispatched':return {'check_id':c.id,'operation':c.check_name,'execution_id':env.id,'status':'NOT_RUN','qualification':'NOT_RUN'}
    r=env.receipt
    if env.state!='finished' or not isinstance(r,dict) or env.receipt_sha256!=wire_digest(r) or r.get('run_id')!=env.id or r.get('spec_sha256')!=env.spec_sha256 or r.get('state')!='finished':fail('Runner receipt integrity failed')
    result=r.get('result',{})
    status=result.get('status')
    if result.get('cleanup_verified') is not True or status not in ('PASS','FAIL','ERROR','NOT_RUN','CANCELLED','TIMEOUT','INTERRUPTED'):fail('Invalid runner result')
    if status=='PASS' and result.get('exit_code')!=0:fail('Invalid successful runner exit')
    if status=='FAIL' and (type(result.get('exit_code')) is not int or result['exit_code']==0):fail('Invalid failed runner exit')
    # The runner is operator-trusted; a reported exit status is not independent proof of correct tests.
    return {'check_id':c.id,'operation':c.check_name,'execution_id':env.id,'status':status,'exit_code':result.get('exit_code'),'image':result.get('image'),'runtime':result.get('runtime'),'limits':result.get('limits'),'receipt_sha256':env.receipt_sha256,'output_truncated':result.get('output_truncated',False),'stdout':str(result.get('stdout',''))[:12000],'stderr':str(result.get('stderr',''))[:12000],'qualification':'NOT_RUN'}

def compare(a,b,ar=None,br=None):
    def keys(d):return {(x['path'],x['line'],x['rule']) for x in d['findings']}
    old,new=keys(a),keys(b)
    same=a['test_inputs_sha256']==b['test_inputs_sha256'] and not a['truncated'] and not b['truncated']
    out={'baseline_tree':a['source']['tree_sha256'],'candidate_tree':b['source']['tree_sha256'],'same_discovered_test_inputs':same,'static_findings_resolved':[list(k) for k in sorted(old-new)],'static_findings_added':[list(k) for k in sorted(new-old)],'static_comparison_complete':not(a['truncated'] or b['truncated']),'runtime_comparison':'NOT_RUN','qualification':'NOT_RUN','independent_acceptance':'NOT_RUN'}
    if ar and br:
        out['runtime_baseline']=ar;out['runtime_candidate']=br
        matching=(same and any(x['path'].startswith('backend/') for x in a['test_candidates']) and a['source']['tree_sha256']!=b['source']['tree_sha256'] and ar['operation']==br['operation']=='backend_tests' and isinstance(ar.get('image'),str) and re.fullmatch(r'.+@sha256:[0-9a-f]{64}',ar['image']) and ar.get('image')==br.get('image') and ar.get('runtime') and ar.get('runtime')==br.get('runtime') and ar.get('limits') and ar.get('limits')==br.get('limits') and ar.get('status') in ('PASS','FAIL') and br.get('status') in ('PASS','FAIL') and ar.get('exit_code') in (0,1) and br.get('exit_code') in (0,1) and not ar.get('output_truncated') and not br.get('output_truncated'))
        if matching:out['runtime_comparison']='REPORTED_'+ar['status']+'_TO_'+br['status']
        else:out['runtime_comparison']='NOT_COMPARABLE'
    return out

def check_repair_ref(db,issue,w):
    ref=issue.spec.get('diagnostic_reference')
    if not ref:return
    report=db.get(DiagnosticReport,ref['report_id'])
    if not report or report.data_sha256!=ref['report_sha256']:fail('Repair diagnostic reference changed')
    checked_report(db,report,w,current=True)
    if ref.get('check_id'):
        evidence=runtime_evidence(db,report,w,ref['check_id'])
        if evidence.get('receipt_sha256')!=ref.get('receipt_sha256') or evidence['status']!='FAIL':fail('Repair runtime evidence changed')


def rollback_changes(baseline,candidate,files,preimages):
    """Owner-supplied originals, verified against the earlier report manifest.
    No Git hooks, second source store, automatic writes, or arbitrary shell.
    """
    from .engineering import path_ok
    from .studio_core import content_ok,MAX_CHANGED_BYTES
    before={x['path']:x for x in baseline['manifest']};after={x['path']:x for x in candidate['manifest']}
    paths=sorted(p for p in set(before)|set(after) if before.get(p)!=after.get(p))
    if not 1<=len(paths)<=12:fail('Rollback requires 1–12 changed paths',422)
    if any(is_test_input(p) for p in paths):fail('Rollback cannot change discovered test inputs',422)
    if set(preimages)!={p for p in paths if p in before}:fail('Provide exactly the original contents of changed or deleted baseline files',422)
    restored=dict(files);changes=[];total=0
    for p in paths:
        path_ok(p)
        if p in before:
            body=preimages[p]
            try:raw=body.encode('utf8')
            except UnicodeError:fail('Rollback source is not UTF-8',422)
            content_ok(raw);total+=len(raw)
            if text_hash(body)!=before[p]['sha256'] or len(raw)!=before[p]['size'] or repo.SECRET_TEXT.search(body):fail('Rollback preimage does not match safe baseline source',422)
            restored[p]=body;changes.append({'path':p,'operation':'upsert','content':body})
        else:
            restored.pop(p);changes.append({'path':p,'operation':'delete','content':None})
    if total>MAX_CHANGED_BYTES:fail('Rollback exceeds changed byte limit',413)
    rows=[{'path':p,'size':len(body.encode('utf8')),'sha256':text_hash(body)} for p,body in sorted(restored.items())]
    if rows!=baseline['manifest'] or repo.digest(rows)!=baseline['source']['tree_sha256']:fail('Rollback does not reproduce the baseline revision')
    return changes


def guard_rollback(db,p,w):
    link=db.get(DiagnosticRollback,p.id)
    if link is None:return None
    a=db.get(DiagnosticReport,link.baseline_report_id);b=db.get(DiagnosticReport,link.candidate_report_id)
    if not a or not b or link.workspace_id!=w.workspace_id or a.data_sha256!=link.baseline_sha256 or b.data_sha256!=link.candidate_sha256 or p.base_tree_sha256!=b.tree_sha256:fail('Rollback provenance changed')
    checked_report(db,a,w);files=checked_report(db,b,w,current=True)
    from .studio_core import StudioFiles
    preimages={c['path']:c['content'] for c in p.changes if c['operation']=='upsert'}
    fresh=rollback_changes(a.data,b.data,files,preimages)
    if StudioFiles(db.info['artifact_root']).changes(w.id,fresh)!=p.changes:fail('Rollback proposal no longer matches baseline')
    return a.tree_sha256
