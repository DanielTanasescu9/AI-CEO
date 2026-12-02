"""Persistent transition contract spike; NOT a LangGraph or PostgreSQL implementation."""
from __future__ import annotations
import json
import uuid
from .storage import Store

class WorkflowDenied(RuntimeError):pass

class Workflow:
    def __init__(self,store:Store): self.store=store
    def start(self, project:str, objective:str):
        if not project or not objective.strip():raise WorkflowDenied('Missing project/objective')
        rid=str(uuid.uuid4())
        with self.store.write() as c:
            c.execute("INSERT INTO runs(id,project_id,objective,state) VALUES (?,?,?,'CREATED')",(rid,project,objective))
            self._event(c,rid,'CREATED',{'objective':objective})
        return rid
    def _event(self,c,rid,kind,data):
        c.execute('INSERT INTO events(run_id,event_type,data_json) VALUES (?,?,?)',(rid,kind,json.dumps(data,sort_keys=True)))
    def transition(self, rid:str, expected:str, new:str, data:dict):
        edges={'CREATED':{'PLANNED','CANCELLED'},'PLANNED':{'WAITING_OWNER','CANCELLED'},
               'WAITING_OWNER':{'RUNNING','CANCELLED'}, 'RUNNING':{'COMPLETED','FAILED','CANCELLED'},
               'COMPLETED':set(),'FAILED':set(),'CANCELLED':set()}
        if new not in edges.get(expected,set()): raise WorkflowDenied('Invalid transition')
        if not isinstance(data,dict):raise WorkflowDenied('Invalid event')
        with self.store.write() as c:
            cur=c.execute('UPDATE runs SET state=?,updated_at=CURRENT_TIMESTAMP WHERE id=? AND state=?', (new,rid,expected))
            if cur.rowcount!=1: raise WorkflowDenied('Stale/duplicate transition')
            self._event(c,rid,new,data)
    def report(self, rid:str, report:dict):
        if not isinstance(report,dict) or not {'sources','claims','limitations'}.issubset(report):
            raise WorkflowDenied('Report lacks evidence schema')
        with self.store.write() as c:
            cur=c.execute("UPDATE runs SET report=? WHERE id=? AND state='RUNNING'",(json.dumps(report),rid))
            if cur.rowcount!=1:raise WorkflowDenied('Report can only be committed during run')
            self._event(c,rid,'REPORT_RECORDED',{'claims':len(report['claims'])})
    def read(self, rid:str):
        with self.store.connection() as c:
            r=c.execute('SELECT project_id,objective,state,report FROM runs WHERE id=?',(rid,)).fetchone()
            if not r:raise KeyError(rid)
            events=c.execute('SELECT event_type,data_json FROM events WHERE run_id=? ORDER BY id',(rid,)).fetchall()
        return {'project':r[0],'objective':r[1],'state':r[2],
                'report':json.loads(r[3]) if r[3] else None,
                'events':[{'type':x,'data':json.loads(y)} for x,y in events]}
