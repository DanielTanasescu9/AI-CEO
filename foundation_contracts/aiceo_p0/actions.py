"""Centralized approval+effect ledger. External connectors must support reconciliation."""
from __future__ import annotations
import hashlib
import json
import time
import uuid
from .storage import Store

class ActionDenied(RuntimeError):
    pass

class SimulatedCrash(RuntimeError):
    pass

class SimulatedConnector:
    """In-memory idempotent fake; no real world effects. Used ONLY in tests."""
    def __init__(self):
        self.effects = {}
        self.count = 0
    def perform(self, key, operation, payload):
        if key not in self.effects:
            self.effects[key] = {'idempotency_key':key,'operation':operation,'payload':payload,'remote_receipt':'sim-'+str(self.count+1)}
            self.count += 1
        return self.effects[key]
    def lookup(self, key):
        return self.effects.get(key)

class ActionBroker:
    ALLOWED = frozenset({'repo.export', 'connector.draft'})
    def __init__(self, store: Store):
        self.store=store

    def propose(self, project: str, connector: str, operation: str, payload: dict, ttl_seconds: int=300):
        if operation not in self.ALLOWED: raise ActionDenied('Operation not allowlisted')
        if not isinstance(payload,dict) or not 1 <= ttl_seconds <= 86400:
            raise ActionDenied('Invalid payload or approval TTL')
        raw=json.dumps(payload,sort_keys=True,separators=(',',':'),ensure_ascii=False)
        digest=hashlib.sha256(raw.encode()).hexdigest()
        aid=str(uuid.uuid4())
        with self.store.write() as c:
            c.execute('''INSERT INTO actions(id,project_id,connector,operation,payload,payload_sha256,state,expires_at)
                         VALUES (?,?,?,?,?,?,?,?)''',(aid,project,connector,operation,raw,digest,'PENDING_APPROVAL',time.time()+ttl_seconds))
        return {'action_id':aid,'payload_sha256':digest,'state':'PENDING_APPROVAL'}

    def approve(self, aid: str, displayed_payload_sha256: str, actor: str):
        if actor != 'owner': raise ActionDenied('Actor must have verified owner identity')
        with self.store.write() as c:
            r=c.execute('SELECT state,expires_at,payload_sha256 FROM actions WHERE id=?',(aid,)).fetchone()
            if not r or r[0]!='PENDING_APPROVAL' or time.time()>=r[1] or r[2]!=displayed_payload_sha256:
                raise ActionDenied('Missing, expired, reused or payload-mismatched approval')
            c.execute('''UPDATE actions SET state='APPROVED',approved_at=?,actor=?,updated_at=CURRENT_TIMESTAMP WHERE id=?''',(time.time(),actor,aid))

    def reject(self, aid: str, actor: str):
        if actor!='owner': raise ActionDenied('Only owner can reject')
        with self.store.write() as c:
            result=c.execute("UPDATE actions SET state='REJECTED' WHERE id=? AND state='PENDING_APPROVAL'",(aid,))
            if result.rowcount!=1: raise ActionDenied('No pending proposal')

    def state(self, aid):
        with self.store.connection() as c:
            r=c.execute('SELECT state,receipt FROM actions WHERE id=?',(aid,)).fetchone()
            if not r: raise KeyError(aid)
            return {'state':r[0],'receipt':json.loads(r[1]) if r[1] else None}

    def dispatch(self, aid: str, connector, crash_after_effect: bool=False):
        with self.store.write() as c:
            r=c.execute('SELECT state,expires_at,operation,payload FROM actions WHERE id=?',(aid,)).fetchone()
            if not r or r[0]!='APPROVED' or time.time()>=r[1]:
                raise ActionDenied('No live, unspent approval')
            c.execute("UPDATE actions SET state='DISPATCHING',updated_at=CURRENT_TIMESTAMP WHERE id=?",(aid,))
        # Non-transactional external effect. A crash can occur AFTER remote success.
        receipt=connector.perform(aid,r[2],json.loads(r[3]))
        if crash_after_effect: raise SimulatedCrash('Remote effect sent, receipt not persisted')
        with self.store.write() as c:
            c.execute("UPDATE actions SET state='COMMITTED',receipt=?,updated_at=CURRENT_TIMESTAMP WHERE id=? AND state='DISPATCHING'", (json.dumps(receipt),aid))
        return receipt

    def recover(self):
        """Never replay DISPATCHING blindly, even if the remote action might be absent."""
        with self.store.write() as c:
            cur=c.execute("UPDATE actions SET state='UNKNOWN_EFFECT' WHERE state='DISPATCHING'")
            return cur.rowcount

    def reconcile(self, aid: str, connector):
        with self.store.connection() as c:
            state=c.execute('SELECT state FROM actions WHERE id=?',(aid,)).fetchone()
        if not state or state[0]!='UNKNOWN_EFFECT': raise ActionDenied('Not eligible for reconciliation')
        receipt=connector.lookup(aid)
        if receipt is None:
            # No affirmative proof no effect happened. Continue to block replay.
            return {'state':'UNKNOWN_EFFECT','reason':'No authoritative matching remote receipt'}
        with self.store.write() as c:
            cur=c.execute("UPDATE actions SET state='RECONCILED_COMMITTED',receipt=? WHERE id=? AND state='UNKNOWN_EFFECT'",(json.dumps(receipt),aid))
            if cur.rowcount!=1: raise ActionDenied('Concurrent reconciliation conflict')
        return {'state':'RECONCILED_COMMITTED','receipt':receipt}
