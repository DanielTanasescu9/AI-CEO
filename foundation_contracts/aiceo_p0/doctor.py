"""Never permit untrusted code without a verified isolated runtime."""
import platform
import shutil
import subprocess

class IsolationDenied(RuntimeError):pass

def host_diagnostics():
    docker=shutil.which('docker')
    r={'platform':platform.platform(),'docker_cli_present':bool(docker),
       'docker_daemon_verified':False,'rootless_verified':False,
       'untrusted_code_execution_enabled':False}
    if docker:
        try:
            cp=subprocess.run([docker,'info','--format','{{json .SecurityOptions}}'],capture_output=True,text=True,timeout=3)
            r['docker_daemon_verified']=cp.returncode==0
            if cp.returncode==0:
                r['rootless_verified']='rootless' in cp.stdout
        except (OSError,subprocess.TimeoutExpired): pass
    # Important: even rootless Docker alone does NOT establish safe isolation.
    return r

def require_isolated_execution(_diagnostics):
    raise IsolationDenied('No sandbox isolation test has passed: generated-code execution is disabled')
