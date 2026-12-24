"""Optional operator-run execution control service (Linux Unix domain socket).
Its private journal exists only for crash-safe side-effect deduplication, not
business scheduling or billing. Never mount a Docker socket in the API/worker.
"""
from __future__ import annotations
import argparse, fcntl, os, socketserver, sqlite3, stat, threading, time
from pathlib import Path
from .execution_protocol import (VERSION,MAX_FRAME,MAX_RESPONSE,ExecutionDenied,canonical,digest,
                                 signed,verified,read_frame,valid_id,validate_spec)
from .execution_runner import DockerRunner

class ExecutionService:
    def __init__(self,state_dir,runner,token):
        if len(token)<32:raise ValueError('Runner token must be at least 32 characters')
        self.root=Path(state_dir);self.root.mkdir(mode=0o700,parents=True,exist_ok=True)
        if self.root.is_symlink() or self.root.stat().st_uid!=os.geteuid() or self.root.stat().st_mode & 0o077:raise ValueError('Runner state directory must be private and operator-owned')
        self.lockfile=open(self.root/'service.lock','a+b');fcntl.flock(self.lockfile,fcntl.LOCK_EX|fcntl.LOCK_NB)
        self.token=token;self.runner=runner;self.mutex=threading.RLock();self.active={}
        self.db_path=self.root/'journal.sqlite'
        self.db=sqlite3.connect(self.db_path,check_same_thread=False)
        self.db.execute('PRAGMA journal_mode=WAL');self.db.execute('PRAGMA synchronous=FULL')
        self.db.execute('CREATE TABLE IF NOT EXISTS executions (id TEXT PRIMARY KEY, spec_sha256 TEXT NOT NULL, state TEXT NOT NULL, result TEXT, created INTEGER NOT NULL)');self.db.commit()
        self.recover()
    def close(self):
        with self.mutex:
            if self.active:raise RuntimeError('Cannot close service with active executions')
            self.db.close();self.lockfile.close()
    def row(self,run_id):
        import json
        row=self.db.execute('SELECT spec_sha256,state,result FROM executions WHERE id=?',(run_id,)).fetchone()
        if not row:return None
        return {'run_id':run_id,'spec_sha256':row[0],'state':row[1],**({'result':json.loads(row[2])} if row[2] else {})}
    def recover(self):
        # Never resume a side effect. Attempt deterministic cleanup of previously admitted jobs only.
        with self.mutex:
            rows=self.db.execute("SELECT id FROM executions WHERE state IN ('started','unknown')").fetchall()
            for (rid,) in rows:
                clean=self.runner.cleanup(rid)
                result={'status':'INTERRUPTED' if clean else 'UNKNOWN','cleanup_verified':clean,'runtime':'rootless_docker_runner_v1','exit_code':None,'stdout':'','stderr':'','reason':'Runner restarted; original outcome cannot be replayed','output_truncated':False}
                self.db.execute('UPDATE executions SET state=?,result=? WHERE id=?',('finished' if clean else 'unknown',canonical(result).decode('ascii'),rid))
            self.db.commit()
            # Staging directories are deleted only after all previously admitted containers are confirmed gone.
            if not self.db.execute("SELECT 1 FROM executions WHERE state='unknown' LIMIT 1").fetchone():
                import shutil
                for p in self.root.glob('stage-*'):
                    if p.is_dir() and not p.is_symlink():shutil.rmtree(p)
    def dispatch(self,body):
        if not isinstance(body,dict) or body.get('version')!=VERSION or not valid_id(body.get('nonce')) or type(body.get('issued_at')) is not int or abs(int(time.time())-body['issued_at'])>60:raise ExecutionDenied('Invalid or expired request')
        op=body.get('op');common={'version','op','issued_at','nonce'}
        if op=='doctor' and set(body)==common|{'operation'} and body['operation'] in ('python','studio','browser_snapshot','desktop_batch'):
            with self.mutex:
                if self.db.execute("SELECT 1 FROM executions WHERE state='unknown' LIMIT 1").fetchone():return {'ready':False,'reason':'Uncertain previous cleanup; operator recovery required','verified_host_isolation':False}
            return self.runner.doctor(body['operation'])
        if op not in ('run','status','cancel') or set(body)!=common|({'run_id','spec'} if op=='run' else {'run_id'}) or not valid_id(body.get('run_id')):raise ExecutionDenied('Invalid operation')
        rid=body['run_id']
        with self.mutex:
            prior=self.row(rid)
            if op=='status':
                if not prior:raise ExecutionDenied('Execution not admitted on runner')
                return prior
            if op=='cancel':
                if not prior:raise ExecutionDenied('Execution not admitted on runner')
                event=self.active.get(rid)
                if event:event.set()
                return {**prior,'cancellation_requested':event is not None}
            spec=validate_spec(body['spec']);fingerprint=digest(spec)
            if prior:
                if prior['spec_sha256']!=fingerprint:raise ExecutionDenied('Execution id conflict')
                return {**prior,'replayed':True}
            if self.active:raise ExecutionDenied('Runner busy; no execution admitted')
            if self.db.execute("SELECT 1 FROM executions WHERE state='unknown' LIMIT 1").fetchone():raise ExecutionDenied('Uncertain cleanup; runner blocked')
            event=threading.Event()
            self.db.execute('INSERT INTO executions VALUES (?,?,?,?,?)',(rid,fingerprint,'started',None,int(time.time())));self.db.commit();self.active[rid]=event
        try:
            result=self.runner.execute(rid,spec,event)
            # Do not let a malformed runtime receipt become a successful execution.
            if isinstance(result,dict) and len(canonical(result))>MAX_RESPONSE//2:
                result={**result,'stdout':str(result.get('stdout',''))[:2000],'stderr':str(result.get('stderr',''))[:2000],'output_truncated':True}
            if not isinstance(result,dict) or result.get('status') not in ('PASS','FAIL','ERROR','NOT_RUN','CANCELLED','TIMEOUT','UNKNOWN') or type(result.get('cleanup_verified')) is not bool or len(canonical(result))>MAX_RESPONSE//2:
                raise ExecutionDenied('Malformed runtime result')
        except Exception:
            clean=self.runner.cleanup(rid)
            result={'status':'ERROR' if clean else 'UNKNOWN','cleanup_verified':clean,'runtime':'rootless_docker_runner_v1','exit_code':None,'stdout':'','stderr':'','reason':'Runner error; no automatic replay','output_truncated':False}
        with self.mutex:
            state='finished' if result['cleanup_verified'] and result['status']!='UNKNOWN' else 'unknown'
            self.db.execute('UPDATE executions SET state=?,result=? WHERE id=?',(state,canonical(result).decode('ascii'),rid));self.db.commit();self.active.pop(rid,None)
            return {**self.row(rid),'replayed':False}

class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        self.connection.settimeout(10);service=self.server.service
        try:
            body=verified(read_frame(self.rfile,MAX_FRAME),service.token)
        except (ExecutionDenied,OSError,ValueError,TypeError,RecursionError):return # unauthenticated input gets no response
        try:
            result=service.dispatch(body);reply={'ok':True,'result':result}
        except (ExecutionDenied,ValueError,TypeError,RecursionError) as exc:reply={'ok':False,'error':str(exc)[:200]}
        except Exception:reply={'ok':False,'error':'Runner state unavailable; no automatic replay'}
        reply.update(version=VERSION,nonce=body.get('nonce'),request_sha256=digest(body))
        try:
            raw=canonical(signed(reply,service.token))+b'\n'
            if len(raw)<=MAX_RESPONSE:self.wfile.write(raw)
        except (OSError,ValueError,TypeError):pass

class RunnerServer(socketserver.ThreadingUnixStreamServer):
    daemon_threads=False;block_on_close=True;request_queue_size=8
    def __init__(self,path,service,group_access=False):
        self.service=service;self.slots=threading.BoundedSemaphore(8)
        if os.path.lexists(path):raise ValueError('Socket path exists; operator must inspect/remove stale socket')
        super().__init__(str(path),Handler);os.chmod(path,0o660 if group_access else 0o600)
    def process_request(self,request,address):
        if not self.slots.acquire(blocking=False):self.shutdown_request(request);return
        try:super().process_request(request,address)
        except BaseException:self.slots.release();raise
    def process_request_thread(self,request,address):
        try:super().process_request_thread(request,address)
        finally:self.slots.release()
    def server_close(self):
        super().server_close()
        if os.path.lexists(self.server_address) and stat.S_ISSOCK(os.lstat(self.server_address).st_mode):os.unlink(self.server_address)

def main():
    p=argparse.ArgumentParser(description='AI-CEO isolated execution host service (experimental rootless Docker)')
    p.add_argument('--socket',required=True);p.add_argument('--state-dir',required=True);p.add_argument('--docker-socket',required=True)
    p.add_argument('--group-access',action='store_true');args=p.parse_args()
    if os.geteuid()==0:raise SystemExit('Refusing to run as root')
    root=Path(args.state_dir);root.mkdir(mode=0o700,parents=True,exist_ok=True)
    if root.is_symlink() or root.stat().st_uid!=os.geteuid() or root.stat().st_mode&0o077:raise SystemExit('Private operator-owned state directory required')
    token=os.environ.get('AI_CEO_EXECUTION_TOKEN','')
    runner=DockerRunner(root,args.docker_socket,os.getenv('AI_CEO_SANDBOX_IMAGE',''),os.getenv('AI_CEO_STUDIO_SANDBOX_IMAGE',''),browser_image=os.getenv('AI_CEO_RESEARCH_BROWSER_IMAGE','') if os.getenv('AI_CEO_RESEARCH_BROWSER_EXPERIMENTAL')=='1' else '',desktop_image=os.getenv('AI_CEO_DESKTOP_IMAGE','') if os.getenv('AI_CEO_DESKTOP_EXPERIMENTAL')=='1' else '')
    service=ExecutionService(root,runner,token)
    try:
        with RunnerServer(args.socket,service,args.group_access) as server:
            print('AI-CEO execution service ready; isolation is not qualified',flush=True)
            server.serve_forever()
    except KeyboardInterrupt:pass
    finally:service.close()

if __name__=='__main__':main()
