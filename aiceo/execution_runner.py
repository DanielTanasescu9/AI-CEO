"""Trusted Linux host runner. Only this process may access the configured Docker daemon.
Rootless containers are defense in depth, NOT a proven strong tenant boundary.
"""
from __future__ import annotations
import json, os, re, selectors, shutil, signal, stat, subprocess, tempfile, time
from pathlib import Path
from threading import Event
from .execution_protocol import CHECKS, ExecutionDenied, safe_source_path, validate_spec

IMAGE_RE=re.compile(r'^[A-Za-z0-9][A-Za-z0-9./:_-]{0,239}@sha256:[0-9a-f]{64}$')
LIMITS={'python':{'seconds':12,'memory_mb':192,'cpus':'0.5','pids':32,'work_mb':16},
        'studio':{'seconds':60,'memory_mb':768,'cpus':'1','pids':64,'work_mb':128},
        'desktop_batch':{'seconds':35,'memory_mb':384,'cpus':'1','pids':64,'work_mb':32,'tmp_mb':32},
        'browser_snapshot':{'seconds':35,'memory_mb':768,'cpus':'1','pids':128,'work_mb':128,'tmp_mb':64}}
# Fixed bootstrap copies only the already validated read-only input tree into a bounded tmpfs.
STUDIO_BOOTSTRAP="import os,shutil,sys; shutil.copytree('/input','/work/src'); os.chdir('/work/src/'+sys.argv[1]); os.execvp(sys.argv[2],sys.argv[2:])"

# Pre-provisioned toolchains are operator-built and reviewed, never installed here.
# The immutable image must contain exact copies of the manifest files under /opt/aiceo.
LOCKED_BOOTSTRAP = """import os,shutil,sys,re,importlib.metadata as md
from pathlib import Path
shutil.copytree('/input','/work/src')
source=Path('/work/src');provision=Path('/opt/aiceo')
for name in ['backend/requirements.txt','backend/requirements.lock']:
    if (source/name).read_bytes() != (provision/name).read_bytes():
        raise SystemExit('Provisioned Python manifest mismatch')
for line in (source/'backend/requirements.lock').read_text().splitlines():
    line=line.strip()
    if line and not line.startswith('#'):
        name,version=line.split()[0].split('==',1)
        if md.version(name)!=version: raise SystemExit('Provisioned Python version mismatch')
if sys.argv[1]=='frontend':
    for name in ['frontend/package.json','frontend/package-lock.json']:
        if (source/name).read_bytes() != (provision/name).read_bytes():
            raise SystemExit('Provisioned npm manifest mismatch')
    deps=provision/'frontend/node_modules'
    if not deps.is_dir():raise SystemExit('Provisioned npm dependencies unavailable')
    shutil.copytree(deps,source/'frontend/node_modules',symlinks=True)
os.chdir(source/sys.argv[1]);os.execvp(sys.argv[2],sys.argv[2:])
"""

# Fixed browser program. The caller cannot supply script, launch flags, target origin,
# credentials, arbitrary browser commands or a host path. Browser gets only captured HTML.
BROWSER_BOOTSTRAP = r"""import json,os,hashlib
from pathlib import Path
from playwright.sync_api import sync_playwright
raw=Path('/input/document.html').read_bytes()
assert 0<len(raw)<=256000
origin='https://capture.invalid/'
os.environ['TMPDIR']='/work'
os.environ['HOME']='/work'
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path='/usr/bin/chromium',headless=True,chromium_sandbox=True,timeout=10000,args=['--disable-dev-shm-usage','--disable-background-networking','--disable-sync','--no-first-run'])
    try:
        context=browser.new_context(java_script_enabled=False,service_workers='block',accept_downloads=False,ignore_https_errors=False)
        try:
            page=context.new_page();page.set_default_timeout(5000)
            served=False
            def route(r):
                global served
                q=r.request
                if not served and q.url==origin and q.method=='GET' and q.is_navigation_request() and q.frame==page.main_frame:
                    served=True
                    r.fulfill(status=200,headers={'content-type':'text/html; charset=utf-8','content-security-policy':"default-src 'none'; style-src 'unsafe-inline'; form-action 'none'; base-uri 'none'; frame-src 'none'; sandbox",'x-content-type-options':'nosniff'},body=raw)
                else:r.abort()
            context.route('**/*',route)
            response=page.goto(origin,wait_until='domcontentloaded',timeout=8000)
            if not served or response is None or response.status!=200 or page.url!=origin:raise RuntimeError('Snapshot navigation failed')
            title=page.title()[:180]
            text=page.locator('body').inner_text(timeout=5000)
            if page.url!=origin:raise RuntimeError('Unexpected navigation')
            # Bound actual output, not merely the number of characters.
            encoded=text.encode('utf-8');text=encoded[:4000].decode('utf-8','ignore')
            print(json.dumps({'title':title,'text':text,'html_sha256':hashlib.sha256(raw).hexdigest(),'truncated':len(encoded)>4000,'navigation':'offline_snapshot'},ensure_ascii=False))
        finally:context.close()
    finally:browser.close()
"""

def bounded_process(cmd,env,seconds,cancel=None,limit=12000):
    """Drain both pipes without accumulating unbounded logs; kill CLI on cancel/time."""
    cancel=cancel or Event();end=time.monotonic()+seconds
    buffers=[bytearray(),bytearray()];truncated=False;reason=None
    proc=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env,start_new_session=True)
    try:
        with selectors.DefaultSelector() as sel:
            for i,pipe in enumerate((proc.stdout,proc.stderr)):sel.register(pipe,selectors.EVENT_READ,i)
            while sel.get_map() or proc.poll() is None:
                if cancel.is_set() or time.monotonic()>=end:
                    reason='cancelled' if cancel.is_set() else 'timeout';break
                for key,_ in sel.select(min(.1,max(0,end-time.monotonic()))):
                    raw=os.read(key.fileobj.fileno(),8192)
                    if not raw:sel.unregister(key.fileobj);continue
                    b=buffers[key.data];room=max(0,limit-len(b));b.extend(raw[:room]);truncated|=len(raw)>room
                if not sel.get_map() and proc.poll() is None:time.sleep(.02)
        if reason:
            try:os.killpg(proc.pid,signal.SIGKILL)
            except ProcessLookupError:pass
        proc.wait(timeout=3)
    finally:
        if proc.poll() is None:
            try:os.killpg(proc.pid,signal.SIGKILL)
            except ProcessLookupError:pass
            proc.wait(timeout=3)
        proc.stdout.close();proc.stderr.close()
    return {'exit_code':None if reason else proc.returncode,'stdout':buffers[0].decode('utf-8','replace'),
            'stderr':buffers[1].decode('utf-8','replace'),'output_truncated':truncated,'reason':reason}

class DockerRunner:
    def __init__(self,state_dir,daemon_socket,python_image='',studio_image='',docker=None,browser_image='',desktop_image=''):
        self.state_dir=Path(state_dir).absolute();self.daemon_socket=daemon_socket
        self.images={'python':python_image,'studio':studio_image,'browser_snapshot':browser_image,'desktop_batch':desktop_image}
        self.docker=docker or shutil.which('docker')
        # Never pass API secrets, host environment, Docker contexts or credential helpers to CLI.
        config=self.state_dir/'docker-config';config.mkdir(mode=0o700,exist_ok=True)
        self.env={'PATH':'/usr/bin:/bin','HOME':str(self.state_dir),'DOCKER_CONFIG':str(config),'LANG':'C','LC_ALL':'C'}
    @staticmethod
    def name(run_id):return 'aiceo-p18-'+run_id.replace('-','')
    def cli(self,args,seconds=5,cancel=None,limit=12000):
        if not self.docker or not self.daemon_socket.startswith('/') or not stat.S_ISSOCK(os.stat(self.daemon_socket).st_mode):raise ExecutionDenied('Configured local Docker socket unavailable')
        return bounded_process([self.docker,'--host','unix://'+self.daemon_socket,*args],self.env,seconds,cancel,limit)
    def doctor(self,operation):
        image=self.images.get(operation,'')
        def deny(reason):return {'ready':False,'reason':reason,'verified_host_isolation':False}
        if not IMAGE_RE.fullmatch(image):return deny('Operator must configure a reviewed digest-pinned image')
        if not self.docker:return deny('Docker CLI not installed on runner host')
        if os.geteuid()==0:return deny('Runner service must not run as root')
        try:
            info=self.cli(['info','--format','{{json .}}'],limit=100000)
            if info['exit_code']!=0 or info['output_truncated']:return deny('Docker diagnostics failed')
            data=json.loads(info['stdout']);security=' '.join(data.get('SecurityOptions',[])).lower()
            if 'rootless' not in security or 'seccomp' not in security or 'unconfined' in security or str(data.get('CgroupVersion'))!='2' or data.get('CgroupDriver')!='systemd':return deny('Requires rootless Docker, seccomp and delegated cgroup v2/systemd')
            if not all(data.get(k) is True for k in ('MemoryLimit','SwapLimit','CpuCfsQuota','PidsLimit')):return deny('Required memory, swap, CPU or PID limits unavailable')
            checked=self.cli(['image','inspect','--format','{{json .Config}}',image],limit=100000)
            if checked['exit_code']!=0 or checked['output_truncated']:return deny('Pinned image not installed locally')
            config=json.loads(checked['stdout'])
            if not isinstance(config,dict) or config.get('Volumes'):return deny('Images declaring volumes are forbidden')
            return {'ready':True,'runtime':'rootless_docker_runner_v1','image':image,'limits':LIMITS[operation],'verified_host_isolation':False,'network':'none'}
        except (OSError,ExecutionDenied,ValueError,TypeError,subprocess.SubprocessError):return deny('Docker diagnostics failed')
    def command(self,run_id,spec,stage=None):
        op=spec['operation'];lim=LIMITS[op];image=self.images[op]
        if not IMAGE_RE.fullmatch(image):raise ExecutionDenied('Invalid configured image')
        args=['create','--pull','never','--name',self.name(run_id),'--label','org.aiceo.execution='+run_id,
              '--network','none','--restart','no','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges:true','--no-healthcheck',
              '--pids-limit',str(lim['pids']),'--memory',f"{lim['memory_mb']}m",'--memory-swap',f"{lim['memory_mb']}m",'--cpus',lim['cpus'],
              '--ulimit','nofile=256:256','--ulimit','core=0:0','--ulimit','fsize=67108864:67108864','--user','65534:65534',
              '--ipc','none','--cgroupns','private','--log-driver','none','--tmpfs',f"/tmp:rw,noexec,nosuid,nodev,size={lim.get('tmp_mb',16)}m,mode=1777",
              '--tmpfs',f"/work:rw,nosuid,nodev,size={lim['work_mb']}m,mode=1777",'--workdir','/work',
              '--env','HOME=/tmp','--env','PYTHONDONTWRITEBYTECODE=1','--env','PIP_NO_INDEX=1','--entrypoint','python']
        if op=='python':return args+[image,'-I','-B','-c',spec['code']]
        if stage is None:raise ExecutionDenied('Source stage missing')
        if ',' in str(stage):raise ExecutionDenied('Unsafe operator staging path')
        if op=='desktop_batch':
            if spec['expected_image']!=image:raise ExecutionDenied('Approved desktop image differs from runner configuration')
            bootstrap=Path(__file__).with_name('desktop_runtime.py').read_text(encoding='utf-8')
            return args+['--mount',f'type=bind,source={stage},target=/input,readonly,bind-propagation=rprivate',image,'-I','-B','-c',bootstrap]
        if op=='browser_snapshot':
            if spec['expected_image']!=image:raise ExecutionDenied('Approved browser image differs from runner configuration')
            return args+['--mount',f'type=bind,source={stage},target=/input,readonly,bind-propagation=rprivate',image,'-I','-B','-c',BROWSER_BOOTSTRAP]
        check=spec['check'];locked=check.startswith('locked_');base=check.removeprefix('locked_');cwd='frontend' if base.startswith('frontend_') else ('backend' if base=='backend_tests' else '.')
        if locked and spec['expected_image']!=image:raise ExecutionDenied('Approved toolchain image differs from runner configuration')
        return args+['--mount',f'type=bind,source={stage},target=/input,readonly,bind-propagation=rprivate',image,'-I','-B','-c',(LOCKED_BOOTSTRAP if locked else STUDIO_BOOTSTRAP),cwd,*CHECKS[check]]
    def cleanup(self,run_id):
        # Only the deterministic container name for a previously admitted UUID is addressed.
        try:
            name=self.name(run_id)
            found=self.cli(['container','inspect','--format','{{index .Config.Labels "org.aiceo.execution"}}',name])
            if found['exit_code']!=0:return found['reason'] is None and ('no such object' in found['stderr'].lower() or 'no such container' in found['stderr'].lower())
            if found['stdout'].strip()!=run_id:return False
            self.cli(['rm','-f',name],seconds=8)
            after=self.cli(['container','inspect',name]);return after['exit_code']!=0 and after['reason'] is None and ('no such object' in after['stderr'].lower() or 'no such container' in after['stderr'].lower())
        except (OSError,ExecutionDenied,subprocess.SubprocessError):return False
    def execute(self,run_id,spec,cancel):
        validate_spec(spec);op=spec['operation'];state=self.doctor(op)
        if spec.get('expected_image') is not None and spec['expected_image']!=self.images[op]:state={'ready':False,'reason':'Approved toolchain image differs from runner configuration'}
        if not state['ready']:return {'status':'NOT_RUN','reason':state['reason'],'cleanup_verified':True,'runtime':'unavailable','exit_code':None,'stdout':'','stderr':'','output_truncated':False}
        stage=None;start=time.monotonic();result=None;create_uncertain=False
        def stopped(reason):return {'exit_code':None,'stdout':'','stderr':'','output_truncated':False,'reason':reason}
        try:
            if op in ('studio','browser_snapshot','desktop_batch'):
                stage=Path(tempfile.mkdtemp(prefix='stage-',dir=self.state_dir));stage.chmod(0o755)
                files={'desktop.json':json.dumps(spec,ensure_ascii=True)} if op=='desktop_batch' else ({'document.html':spec['html']} if op=='browser_snapshot' else spec['files'])
                for name,body in files.items():
                    target=stage/safe_source_path(name);target.parent.mkdir(parents=True,exist_ok=True);target.write_text(body,encoding='utf-8');target.chmod(0o444)
                    for parent in target.parents:
                        if parent==stage:break
                        parent.chmod(0o755)
            if cancel.is_set():result=stopped('cancelled')
            else:
                # Separate creation and start: no untrusted process is started by an ambiguous create.
                create_uncertain=True
                created=self.cli(self.command(run_id,spec,stage),seconds=10)
                create_uncertain=created['reason'] is not None
                if create_uncertain:result=stopped('runner_error')
                elif created['exit_code']!=0:result=stopped('container_create_failed')
                elif cancel.is_set():result=stopped('cancelled')
                else:
                    name=self.name(run_id)
                    # Confirm the effective configuration before starting this exact container.
                    probe=self.cli(['container','inspect','--format','{{json .}}',name],limit=100000)
                    if probe['exit_code']!=0 or probe['output_truncated'] or not self.matches_config(json.loads(probe['stdout']),run_id,spec,stage):result=stopped('container_policy_mismatch')
                    elif cancel.is_set():result=stopped('cancelled')
                    else:
                        result=self.cli(['start','--attach',name],seconds=LIMITS[op]['seconds'],cancel=cancel)
                        if result['reason'] is None:
                            evidence=self.cli(['container','inspect','--format','{{json .State}}',name])
                            if evidence['exit_code']!=0 or evidence['output_truncated']:result={**result,'exit_code':None,'reason':'exit_evidence_unavailable'}
                            else:
                                actual=json.loads(evidence['stdout'])
                                if actual.get('Status')!='exited' or type(actual.get('ExitCode')) is not int or actual.get('Error'):
                                    result={**result,'exit_code':None,'reason':'exit_evidence_unavailable'}
                                else:result={**result,'exit_code':actual['ExitCode'],'oom_killed':actual.get('OOMKilled') is True}
        except (OSError,ExecutionDenied,subprocess.SubprocessError,ValueError,TypeError,KeyError):result=stopped('runner_error')
        finally:
            clean=self.cleanup(run_id) and not create_uncertain
            if stage is not None and clean:
                try:shutil.rmtree(stage)
                except OSError:clean=False
        code=result['exit_code'];reason=result['reason'];status='UNKNOWN' if not clean else ('CANCELLED' if reason=='cancelled' else 'TIMEOUT' if reason=='timeout' else 'ERROR' if reason else 'PASS' if code==0 else 'FAIL')
        return {**result,'status':status,'cleanup_verified':clean,'runtime':'rootless_docker_runner_v1','image':state['image'],'limits':state['limits'],'elapsed_ms':int((time.monotonic()-start)*1000)}

    def matches_config(self,container,run_id,spec,stage):
        try:
            h=container['HostConfig'];c=container['Config'];lim=LIMITS[spec['operation']];mounts=container.get('Mounts',[])
            bind=[m for m in mounts if m.get('Type')=='bind'];other=[m for m in mounts if m.get('Type') not in ('bind','tmpfs')]
            return (c['Labels']['org.aiceo.execution']==run_id and c['Image']==self.images[spec['operation']] and c['User']=='65534:65534'
                    and container['State']['Status']=='created' and h['NetworkMode']=='none' and h['ReadonlyRootfs'] is True
                    and h['Privileged'] is False and h['CapDrop']==['ALL'] and not h.get('CapAdd') and not h.get('Devices') and not h.get('DeviceRequests')
                    and h['Memory']==lim['memory_mb']*1048576 and h['MemorySwap']==h['Memory'] and h['PidsLimit']==lim['pids']
                    and h['NanoCpus']==int(float(lim['cpus'])*1e9) and h['IpcMode']=='none' and h.get('CgroupnsMode')=='private'
                    and any(x.startswith('no-new-privileges') for x in h.get('SecurityOpt',[])) and not any('unconfined' in x for x in h.get('SecurityOpt',[]))
                    and h.get('PidMode','') not in ('host',) and h.get('UTSMode','') not in ('host',) and h.get('UsernsMode','')!='host'
                    and h.get('RestartPolicy',{}).get('Name') in ('no','') and h.get('LogConfig',{}).get('Type')=='none'
                    and not h.get('Binds') and not h.get('VolumesFrom') and not h.get('GroupAdd') and not h.get('PortBindings')
                    and c.get('Entrypoint')==['python'] and c.get('Healthcheck',{}).get('Test')==['NONE']
                    and c.get('WorkingDir')=='/work' and c.get('Cmd')==self.command(run_id,spec,stage)[self.command(run_id,spec,stage).index(self.images[spec['operation']])+1:]
                    and self._limits_match(h,lim) and not other
                    and (not bind if stage is None else len(bind)==1 and bind[0]['Source']==str(stage) and bind[0]['Destination']=='/input' and bind[0]['RW'] is False))
        except (KeyError,TypeError,AttributeError):return False

    @staticmethod
    def _limits_match(h,lim):
        tmpfs=h.get('Tmpfs',{})
        if set(tmpfs)!= {'/tmp','/work'}:return False
        def valid(path,mb,nonexec):
            options=set(tmpfs[path].split(','))
            return {'rw','nosuid','nodev','mode=1777'}.issubset(options) and (not nonexec or 'noexec' in options) and (f'size={mb}m' in options or f'size={mb*1048576}' in options)
        ulimits={x['Name']:(x['Soft'],x['Hard']) for x in h.get('Ulimits',[])}
        return valid('/tmp',lim.get('tmp_mb',16),True) and valid('/work',lim['work_mb'],False) and all(ulimits.get(n)==(v,v) for n,v in [('nofile',256),('core',0),('fsize',67108864)])
