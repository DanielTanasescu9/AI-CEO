"""CLI: python -m aiceo_p0.cli doctor|demo"""
import json
import sys
from tempfile import TemporaryDirectory
from pathlib import Path
from .storage import Store
from .workflow import Workflow
from .doctor import host_diagnostics

def main():
    cmd=sys.argv[1] if len(sys.argv)>1 else 'help'
    if cmd=='doctor':
        print(json.dumps(host_diagnostics(),indent=2))
    elif cmd=='demo':
        with TemporaryDirectory() as d:
            w=Workflow(Store(Path(d)/'p0.sqlite'))
            rid=w.start('sample-project','Find a business opportunity using provided evidence')
            w.transition(rid,'CREATED','PLANNED',{'plan':['Review supplied facts','Assess options']})
            w.transition(rid,'PLANNED','WAITING_OWNER',{'reason':'Human must approve run'})
            print(json.dumps(w.read(rid),indent=2))
            print('SIMULATED WORKFLOW ONLY; no agent/model/remote effect was executed')
    else:
        print('Usage: python -m aiceo_p0.cli doctor|demo')
        return 2
    return 0
if __name__=='__main__':sys.exit(main())
