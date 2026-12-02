from __future__ import annotations
import concurrent.futures
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
import tempfile
import threading
import time
import unittest
from aiceo_p0.storage import Store
from aiceo_p0.budget import BudgetLedger, BudgetDenied, InvalidPricing, Price
from aiceo_p0.actions import ActionBroker, ActionDenied, SimulatedConnector, SimulatedCrash
from aiceo_p0.gateway import ModelGateway, Route, GatewayDenied, ProviderUncertain
from aiceo_p0.workflow import Workflow, WorkflowDenied
from aiceo_p0.doctor import host_diagnostics, require_isolated_execution, IsolationDenied
from aiceo_p0.studio import propose_edit, StudioDenied

class LocalProvider(BaseHTTPRequestHandler):
    mode='ok'
    def log_message(self,*args):pass
    def do_POST(self):
        length=int(self.headers.get('Content-Length','0'))
        request=json.loads(self.rfile.read(length))
        if self.path!='/v1/chat/completions' or not request.get('model'):
            self.send_error(404);return
        if self.mode=='429':self.send_error(429);return
        if self.mode=='500':self.send_error(500);return
        if self.mode=='redirect':
            self.send_response(302);self.send_header('Location','http://example.com/steal');self.end_headers();return
        if self.mode=='delay':time.sleep(0.25)
        if self.mode=='malformed':result={'unexpected':'schema'}
        elif self.mode=='oversized':result={'choices':[{'message':{'content':'ok'}}], 'usage':{'prompt_tokens':10, 'completion_tokens':10_000}}
        else:result={'choices':[{'message':{'content':'mock '+request['model']}}], 'usage':{'prompt_tokens':10, 'completion_tokens':5}}
        payload=json.dumps(result).encode()
        self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(payload)));self.end_headers()
        try:self.wfile.write(payload)
        except (BrokenPipeError,ConnectionResetError):pass

class Harness(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.db=Path(self.tmp.name)/'test.sqlite'
        self.store=Store(self.db)
    def tearDown(self):self.tmp.cleanup()

class BudgetTests(Harness):
    def test_01_exact_atomic_admission_under_20_way_race(self):
        led=BudgetLedger(self.store);led.configure('p',100)
        def reserve(_):
            try:return led.reserve('p',10)
            except BudgetDenied:return None
        with concurrent.futures.ThreadPoolExecutor(max_workers=20) as pool:
            a=list(pool.map(reserve,range(20)))
        self.assertEqual(sum(x is not None for x in a),10)
        s=led.snapshot('p');self.assertEqual(s['held_micro_usd'],100);self.assertEqual(s['available_micro_usd'],0)
    def test_02_unknown_price_denied(self):
        with self.assertRaises(InvalidPricing):Price(1000000,1000000,False).worst_case(10,20)
    def test_03_negative_price_denied(self):
        with self.assertRaises(InvalidPricing):Price(-1,100,True).worst_case(10,20)
    def test_04_reserve_settle_and_release(self):
        b=BudgetLedger(self.store);b.configure('p',100);r=b.reserve('p',50);b.settle(r,27)
        self.assertEqual(b.snapshot('p')['spent_micro_usd'],27)
        r2=b.reserve('p',30);b.release_before_dispatch(r2)
        self.assertEqual(b.snapshot('p')['held_micro_usd'],0)
    def test_05_uncertain_hold_cannot_release(self):
        b=BudgetLedger(self.store);b.configure('p',100);r=b.reserve('p',50);b.uncertain(r)
        with self.assertRaises(BudgetDenied):b.release_before_dispatch(r)
        self.assertEqual(b.snapshot('p')['held_micro_usd'],50)
    def test_06_overspend_detected_without_debit(self):
        b=BudgetLedger(self.store);b.configure('p',100);r=b.reserve('p',20)
        with self.assertRaises(BudgetDenied):b.settle(r,21)
        self.assertEqual(b.snapshot('p')['held_micro_usd'],20)
    def test_07_double_settlement_denied(self):
        b=BudgetLedger(self.store);b.configure('p',100);r=b.reserve('p',20);b.settle(r,10)
        with self.assertRaises(BudgetDenied):b.settle(r,10)
    def test_08_ceil_cost(self):
        self.assertEqual(Price(1500000,2000000,True).worst_case(5,7),22)
    def test_09_cap_change_rejected(self):
        b=BudgetLedger(self.store);b.configure('p',10)
        with self.assertRaises(BudgetDenied):b.configure('p',10000)

class ActionTests(Harness):
    def setUp(self):
        super().setUp();self.b=ActionBroker(self.store);self.conn=SimulatedConnector()
        self.p=self.b.propose('p','fake','connector.draft',{'name':'sample'})
    def test_10_unapproved_cannot_dispatch(self):
        with self.assertRaises(ActionDenied):self.b.dispatch(self.p['action_id'],self.conn)
        self.assertEqual(self.conn.count,0)
    def test_11_payload_tampering_fails(self):
        with self.assertRaises(ActionDenied):self.b.approve(self.p['action_id'],'0'*64,'owner')
    def test_12_cannot_self_approve(self):
        with self.assertRaises(ActionDenied):self.b.approve(self.p['action_id'],self.p['payload_sha256'],'agent')
    def test_13_approval_is_one_time(self):
        self.b.approve(self.p['action_id'],self.p['payload_sha256'],'owner')
        with self.assertRaises(ActionDenied):self.b.approve(self.p['action_id'],self.p['payload_sha256'],'owner')
    def test_14_expired_approval_fails(self):
        with self.store.write() as c:c.execute('UPDATE actions SET expires_at=? WHERE id=?',(time.time()-10,self.p['action_id']))
        with self.assertRaises(ActionDenied):self.b.approve(self.p['action_id'],self.p['payload_sha256'],'owner')
    def test_15_committed_effect_cannot_replay(self):
        aid=self.p['action_id'];self.b.approve(aid,self.p['payload_sha256'],'owner')
        self.b.dispatch(aid,self.conn)
        with self.assertRaises(ActionDenied):self.b.dispatch(aid,self.conn)
        self.assertEqual(self.conn.count,1)
    def test_16_crash_after_effect_reconciles_without_duplication(self):
        aid=self.p['action_id'];self.b.approve(aid,self.p['payload_sha256'],'owner')
        with self.assertRaises(SimulatedCrash):self.b.dispatch(aid,self.conn,crash_after_effect=True)
        self.assertEqual(self.b.recover(),1)
        self.assertEqual(self.b.state(aid)['state'],'UNKNOWN_EFFECT')
        with self.assertRaises(ActionDenied):self.b.dispatch(aid,self.conn)
        result=self.b.reconcile(aid,self.conn)
        self.assertEqual(result['state'],'RECONCILED_COMMITTED')
        self.assertEqual(self.conn.count,1)
    def test_17_missing_remote_receipt_does_not_retry(self):
        aid=self.p['action_id'];self.b.approve(aid,self.p['payload_sha256'],'owner')
        with self.store.write() as c:c.execute("UPDATE actions SET state='DISPATCHING' WHERE id=?",(aid,))
        self.b.recover()
        self.assertEqual(self.b.reconcile(aid,self.conn)['state'],'UNKNOWN_EFFECT')
        self.assertEqual(self.conn.count,0)
    def test_18_rejected_action_remains_blocked(self):
        aid=self.p['action_id'];self.b.reject(aid,'owner')
        with self.assertRaises(ActionDenied):self.b.dispatch(aid,self.conn)
    def test_19_operation_allowlist(self):
        with self.assertRaises(ActionDenied):self.b.propose('p','bank','bank.transfer',{'amount':1000})
    def test_20_no_duplicate_recover(self):
        self.assertEqual(self.b.recover(),0)
    def test_21_approval_expiry_at_dispatch(self):
        aid=self.p['action_id'];self.b.approve(aid,self.p['payload_sha256'],'owner')
        with self.store.write() as c:c.execute('UPDATE actions SET expires_at=? WHERE id=?',(time.time()-10,aid))
        with self.assertRaises(ActionDenied):self.b.dispatch(aid,self.conn)

class WorkflowTests(Harness):
    def test_22_checkpoint_survives_new_instances(self):
        w=Workflow(self.store);rid=w.start('p','Research fixture data');w.transition(rid,'CREATED','PLANNED',{'steps':[1]})
        w2=Workflow(Store(self.db));self.assertEqual(w2.read(rid)['state'],'PLANNED')
        self.assertEqual(len(w2.read(rid)['events']),2)
    def test_23_stale_transition_rejected(self):
        w=Workflow(self.store);rid=w.start('p','Research');w.transition(rid,'CREATED','PLANNED',{})
        with self.assertRaises(WorkflowDenied):w.transition(rid,'CREATED','PLANNED',{})
    def test_24_require_evidence_report(self):
        w=Workflow(self.store);rid=w.start('p','Research')
        w.transition(rid,'CREATED','PLANNED',{});w.transition(rid,'PLANNED','WAITING_OWNER',{});w.transition(rid,'WAITING_OWNER','RUNNING',{})
        with self.assertRaises(WorkflowDenied):w.report(rid,{'claims':['unsupported']})
        w.report(rid,{'claims':[{'text':'illustrative','source_id':'s1'}],'sources':[{'id':'s1','url':'fixture'}],'limitations':['mock evidence']})
        w.transition(rid,'RUNNING','COMPLETED',{})
        self.assertEqual(w.read(rid)['state'],'COMPLETED')
    def test_25_no_resume_from_terminal(self):
        w=Workflow(self.store);rid=w.start('p','A');w.transition(rid,'CREATED','CANCELLED',{})
        with self.assertRaises(WorkflowDenied):w.transition(rid,'CANCELLED','RUNNING',{})
    def test_26_no_blank_objective(self):
        with self.assertRaises(WorkflowDenied):Workflow(self.store).start('p','  ')

class GatewayTests(Harness):
    @classmethod
    def setUpClass(cls):
        cls.server=ThreadingHTTPServer(('127.0.0.1',0),LocalProvider)
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()
    @classmethod
    def tearDownClass(cls):cls.server.shutdown();cls.server.server_close();cls.thread.join(timeout=3)
    def setUp(self):
        super().setUp();LocalProvider.mode='ok'
        self.ledger=BudgetLedger(self.store);self.ledger.configure('p',10000)
        self.gateway=ModelGateway(self.ledger)
        self.base=f'http://127.0.0.1:{self.server.server_port}/v1'
        self.price=Price(1000000,1000000,True)
    def route(self,cat):return Route(cat,self.base,'test-only-no-model',self.price,test_only=True)
    def test_27_all_four_categories_mock_http_contract(self):
        for cat in ('managed_api','hosted_open','local','dedicated_gpu'):
            r=self.gateway.complete('p',self.route(cat),[{'role':'user','content':'test'}],20,10)
            self.assertEqual(r['category'],cat);self.assertTrue(r['synthetic']);self.assertEqual(r['cost_micro_usd'],15)
        self.assertEqual(self.ledger.snapshot('p')['held_micro_usd'],0)
    def test_28_429_results_uncertain_budget(self):
        LocalProvider.mode='429'
        with self.assertRaises(ProviderUncertain):self.gateway.complete('p',self.route('hosted_open'),[{'role':'user','content':'x'}],20,10)
        self.assertEqual(self.ledger.snapshot('p')['held_micro_usd'],30)
    def test_29_500_results_uncertain_budget(self):
        LocalProvider.mode='500'
        with self.assertRaises(ProviderUncertain):self.gateway.complete('p',self.route('managed_api'),[{'role':'user','content':'x'}],20,10)
    def test_30_malformed_json_structure_rejected(self):
        LocalProvider.mode='malformed'
        with self.assertRaises(ProviderUncertain):self.gateway.complete('p',self.route('managed_api'),[{'role':'user','content':'x'}],20,10)
    def test_31_output_over_ceiling_rejected(self):
        LocalProvider.mode='oversized'
        with self.assertRaises(ProviderUncertain):self.gateway.complete('p',self.route('local'),[{'role':'user','content':'x'}],20,10)
    def test_32_redirect_not_followed(self):
        LocalProvider.mode='redirect'
        with self.assertRaises(ProviderUncertain):self.gateway.complete('p',self.route('managed_api'),[{'role':'user','content':'x'}],20,10)
    def test_33_timeout_keeps_budget_reservation(self):
        LocalProvider.mode='delay'
        with self.assertRaises(ProviderUncertain):self.gateway.complete('p',self.route('hosted_open'),[{'role':'user','content':'x'}],20,10,timeout=.02)
        self.assertEqual(self.ledger.snapshot('p')['held_micro_usd'],30)
    def test_34_unverified_pricing_prevents_call(self):
        r=Route('managed_api',self.base,'test',Price(1,1,False),test_only=True)
        with self.assertRaises(InvalidPricing):self.gateway.complete('p',r,[{'role':'user','content':'x'}],10,10)
        self.assertEqual(self.ledger.snapshot('p')['held_micro_usd'],0)
    def test_35_remote_cleartext_forbidden(self):
        with self.assertRaises(GatewayDenied):Route('managed_api','http://example.com/v1','m',self.price).validate()
    def test_36_internal_remote_ip_denied(self):
        with self.assertRaises(GatewayDenied):Route('dedicated_gpu','https://127.0.0.1/v1','m',self.price).validate()
    def test_37_unapproved_provider_url_cannot_redirect(self):
        with self.assertRaises(GatewayDenied):Route('managed_api','https://u:pass@example.com/v1','m',self.price).validate()
    def test_38_bad_category(self):
        with self.assertRaises(GatewayDenied):Route('other',self.base,'m',self.price,test_only=True).validate()

class SecurityTests(Harness):
    def test_39_sandbox_execution_disabled_without_verified_isolation(self):
        with self.assertRaises(IsolationDenied):require_isolated_execution({'rootless_verified':True})
    def test_40_doctor_never_claims_sandbox_verified(self):
        self.assertFalse(host_diagnostics()['untrusted_code_execution_enabled'])
    def test_41_git_path_traversal_rejected(self):
        root=Path(self.tmp.name)/'repo';root.mkdir();subprocess.run(['git','init','-q',str(root)],check=True)
        (root/'file.txt').write_text('safe\n')
        subprocess.run(['git','-C',str(root),'add','file.txt'],check=True)
        subprocess.run(['git','-C',str(root),'-c','user.name=Fixture','-c','user.email=fixture@example.test','commit','-qm','base'],check=True)
        with self.assertRaises(StudioDenied):propose_edit(str(root),'../outside.txt','secret')
    def test_42_git_proposal_returns_diff_but_unchanged_file(self):
        root=Path(self.tmp.name)/'repo';root.mkdir();subprocess.run(['git','init','-q',str(root)],check=True)
        (root/'file.txt').write_text('before\n')
        subprocess.run(['git','-C',str(root),'add','file.txt'],check=True)
        subprocess.run(['git','-C',str(root),'-c','user.name=Fixture','-c','user.email=fixture@example.test','commit','-qm','base'],check=True)
        res=propose_edit(str(root),'file.txt','after\n')
        self.assertIn('+after',res['diff'])
        self.assertEqual((root/'file.txt').read_text(),'before\n')
    def test_43_git_symlink_escape_rejected(self):
        root=Path(self.tmp.name)/'repo';root.mkdir();subprocess.run(['git','init','-q',str(root)],check=True)
        (root/'file.txt').write_text('before\n')
        subprocess.run(['git','-C',str(root),'add','file.txt'],check=True)
        subprocess.run(['git','-C',str(root),'-c','user.name=Fixture','-c','user.email=fixture@example.test','commit','-qm','base'],check=True)
        (root/'link').symlink_to(Path(self.tmp.name)/'other.txt')
        with self.assertRaises(StudioDenied):propose_edit(str(root),'link','secret')

if __name__=='__main__':unittest.main()
