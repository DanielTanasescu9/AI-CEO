"""Milestone 40 corporate finance. Exact minor units, owner review, immutable provenance.

This ledger is ONLY an internal corporate budget/expense/revenue register. It does
not reserve, settle or reprice model token use, issue payments, receive bank events,
create payroll, or assert that uploaded accounting documents are authenticated by
an external institution. Existing Project/Reservation/SpendAllocation/ModelUsage
remain the independent authoritative model cost domain.
"""
from __future__ import annotations
import csv
import io
import re
from collections import defaultdict
from datetime import date, datetime, timezone
from hashlib import sha256
from fastapi import HTTPException
from sqlalchemy import select
from . import models as m
from .scheduling_engine import _lock_workspace
from .workflows import canonical_hash
from .services import audit

# Bounded real currency exponents (ISO 4217). Unknown codes fail closed.
CURRENCY_DIGITS = {
    'USD':2,'EUR':2,'DKK':2,'GBP':2,'CHF':2,'SEK':2,'NOK':2,
    'CAD':2,'AUD':2,'NZD':2,'PLN':2,'CZK':2,'RON':2,'HUF':2,
    'JPY':0,'KRW':0,'ISK':0,'CLP':0,'VND':0,
    'KWD':3,'BHD':3,'OMR':3,'JOD':3,'TND':3,
}
LIMITS = {'centers':250,'categories':250,'budgets':3000,'entries':5000,'batches':300,
          'receipts':16000,'csv_rows':100,'history':150}
MAX_AMOUNT = 1_000_000_000_000
CSV_FIELDS = ('external_ref','kind','cost_center_code','category_code','incurred_on',
              'amount_minor','description','project_id')


def fail(code,detail):
    raise HTTPException(code, detail)


def iso(value):
    if value is None:return None
    if value.tzinfo is None:value=value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


def calendar_day(value):
    try:
        d=date.fromisoformat(value)
        if d.isoformat()!=value:raise ValueError
        return d
    except (ValueError,TypeError):fail(422,'Expected an exact ISO calendar date YYYY-MM-DD')


def calendar_month(value):
    if not isinstance(value,str) or not re.fullmatch(r'\d{4}-\d{2}',value):
        fail(422,'Expected an exact YYYY-MM financial period')
    calendar_day(value+'-01')
    return value


def currency(code):
    if code not in CURRENCY_DIGITS:fail(422,'Unsupported currency exponent; do not guess decimal precision')
    return code


def amount(value,zero=False):
    if type(value)!=int or not (0 if zero else 1)<=value<=MAX_AMOUNT:
        fail(422,'Financial amounts must be bounded integer currency minor units')
    return value


def code(value):
    if not isinstance(value,str) or not re.fullmatch('[A-Z][A-Z0-9_-]{1,23}',value):
        fail(422,'Finance code must use uppercase letters, digits, hyphens or underscores')
    return value


def records(db,cls,wid,key):
    results=db.scalars(select(cls).where(cls.workspace_id==wid).limit(LIMITS[key]+1)).all()
    if len(results)>LIMITS[key]:fail(409,'Finance record cap exceeded; explicit archival/export review required')
    return results


def authority(db,wid,actor,lock=False):
    if lock:_lock_workspace(db,wid)
    w=db.get(m.Workspace,wid,populate_existing=True)
    if w is None or w.state!='active':fail(404,'Active company not found')
    member=db.scalar(select(m.Membership).where(m.Membership.workspace_id==wid,
        m.Membership.user_id==actor).execution_options(populate_existing=True))
    if member is None or member.role!='owner':fail(403,'Current company owner authority required for finance')
    return w,member


def record(db,cls,wid,identifier,label):
    r=db.get(cls,identifier,populate_existing=True)
    if r is None or r.workspace_id!=wid:fail(404,label+' not found in selected company')
    return r


def member_owner(db,wid,member_id):
    r=record(db,m.Membership,wid,member_id,'Cost center accountable member')
    if r.role not in ('owner','viewer'):
        fail(409,'Cost center accountable member has been revoked')
    return r


def active_center(db,wid,identifier):
    c=record(db,m.FinanceCostCenter,wid,identifier,'Cost center')
    if c.state!='active':fail(409,'Cost center is archived')
    member_owner(db,wid,c.owner_member_id)
    currency(c.currency)
    return c


def active_category(db,wid,identifier,kind):
    c=record(db,m.FinanceCategory,wid,identifier,'Accounting category')
    if c.state!='active' or c.kind!=kind:fail(409,'Accounting category is inactive or mismatched')
    return c


def current(db,row,rev):
    if type(rev)!=int or row.revision!=rev:fail(409,'Finance record revision changed; refresh before review')


def verify_chain(db,w):
    chain=records(db,m.FinanceReceipt,w.id,'receipts')
    chain.sort(key=lambda r:r.seq)
    previous=None
    for seq,r in enumerate(chain,1):
        envelope={'company_id':w.id,'seq':r.seq,'actor_id':r.actor_id,
                  'kind':r.kind,'payload':r.payload,'previous_digest':r.previous_digest,
                  'created_at':iso(r.created_at)}
        if r.seq!=seq or r.previous_digest!=previous or r.digest!=canonical_hash(envelope):
            fail(409,'Corporate finance receipt integrity mismatch')
        previous=r.digest
    if len(chain)!=w.finance_receipt_sequence or previous!=w.finance_receipt_digest:
        fail(409,'Corporate finance receipt head mismatch')
    return chain


def verify_balances(db,wid):
    budgets=records(db,m.FinanceBudget,wid,'budgets')
    all_entries=records(db,m.FinanceEntry,wid,'entries')
    sums=defaultdict(lambda:{'submitted':0,'approved':0,'posted':0})
    for e in all_entries:
        if e.kind!='expense':
            if e.budget_id is not None:fail(409,'Revenue cannot reserve an expenditure budget')
            continue
        if e.state in ('submitted','approved','posted'):
            if not e.budget_id:fail(409,'Committed expense missing budget')
            sums[e.budget_id][e.state]+=e.amount_minor
        elif e.state not in ('draft','rejected'):
            fail(409,'Unrecognized corporate expense ledger state')
    for b in budgets:
        c=record(db,m.FinanceCostCenter,wid,b.cost_center_id,'Budget cost center')
        if b.currency!=c.currency or calendar_month(b.period)!=b.period:
            fail(409,'Budget currency or period integrity mismatch')
        expected=sums.pop(b.id,{'submitted':0,'approved':0,'posted':0})
        if (b.held_minor!=expected['submitted'] or b.committed_minor!=expected['approved']
            or b.posted_minor!=expected['posted'] or min(b.limit_minor,b.held_minor,b.committed_minor,b.posted_minor)<0
            or b.held_minor+b.committed_minor+b.posted_minor>b.limit_minor):
            fail(409,'Corporate expense budget conservation mismatch')
    if sums:fail(409,'Expense references another company or missing budget')


def receipt(db,w,actor,kind,payload):
    verify_chain(db,w)
    if w.finance_receipt_sequence>=LIMITS['receipts']:
        fail(409,'Corporate finance receipt capacity exhausted')
    at=m.now();seq=w.finance_receipt_sequence+1
    envelope={'company_id':w.id,'seq':seq,'actor_id':actor,'kind':kind,
              'payload':payload,'previous_digest':w.finance_receipt_digest,'created_at':iso(at)}
    digest=canonical_hash(envelope)
    db.add(m.FinanceReceipt(workspace_id=w.id,actor_id=actor,seq=seq,kind=kind,
        payload=payload,previous_digest=w.finance_receipt_digest,digest=digest,created_at=at))
    w.finance_receipt_sequence=seq;w.finance_receipt_digest=digest;w.finance_revision+=1
    audit(db,w.id,actor,'finance.'+kind,{'object_id':payload.get('id'),
        'finance_revision':w.finance_revision,'receipt_digest':digest})
    db.flush()


def view(obj,keys):
    return {key:getattr(obj,key) for key in keys}


def center_view(x):return view(x,('id','code','name','currency','owner_member_id','state','revision'))
def category_view(x):return view(x,('id','code','name','kind','state','revision'))
def budget_view(x):
    r=view(x,('id','cost_center_id','period','currency','limit_minor','held_minor','committed_minor','posted_minor','revision'))
    r['available_minor']=x.limit_minor-x.held_minor-x.committed_minor-x.posted_minor
    r['variance_minor']=r['available_minor']
    return r

def entry_view(x):
    r=view(x,('id','cost_center_id','category_id','budget_id','project_id','kind','currency',
              'amount_minor','incurred_on','description','source_artifact_id','source_sha256',
              'source_system','external_ref','state','revision','created_by','reviewed_by','reconciled_by'))
    r['created_at']=iso(x.created_at);r['reviewed_at']=iso(x.reviewed_at);r['reconciled_at']=iso(x.reconciled_at)
    return r


def dashboard(db,wid,actor):
    w,_=authority(db,wid,actor)
    chain=verify_chain(db,w)
    verify_balances(db,wid)
    centers=records(db,m.FinanceCostCenter,wid,'centers')
    categories=records(db,m.FinanceCategory,wid,'categories')
    budgets=records(db,m.FinanceBudget,wid,'budgets')
    entries=records(db,m.FinanceEntry,wid,'entries')
    batches=records(db,m.FinanceImportBatch,wid,'batches')
    # Model costs are read-only and unconverted; do not add them to corporate
    # budgets, nor treat unpriced/uncertain model use as a zero-dollar charge.
    uses=db.scalars(select(m.ModelUsage).where(m.ModelUsage.workspace_id==wid).limit(5001)).all()
    if len(uses)>5000:fail(409,'Model usage summary cap exceeded')
    settled=[x for x in uses if x.settled_micro is not None]
    unresolved=[x for x in uses if x.settled_micro is None]
    revenue=defaultdict(int)
    for x in entries:
        if x.kind=='revenue' and x.state=='posted':revenue[x.currency]+=x.amount_minor
    return {'company_id':wid,'revision':w.finance_revision,'receipt_head':w.finance_receipt_digest,
        'centers':[center_view(x) for x in sorted(centers,key=lambda x:x.code)],
        'categories':[category_view(x) for x in sorted(categories,key=lambda x:x.code)],
        'budgets':[budget_view(x) for x in sorted(budgets,key=lambda x:(x.period,x.cost_center_id),reverse=True)],
        'entries':[entry_view(x) for x in sorted(entries,key=lambda x:(x.created_at,x.id),reverse=True)[:250]],
        'entry_count':len(entries),'batches':[view(x,('id','source_system','batch_key','source_artifact_id','source_sha256','preview_digest','rows_imported')) for x in batches[-50:]],
        'revenue_posted_minor_by_currency':dict(sorted(revenue.items())),
        'model_ledger_separate':{'currency':'USD','unit':'microUSD','settled_micro_usd':sum(x.settled_micro for x in settled),
            'settled_records':len(settled),'unsettled_or_unknown_records':len(unresolved),
            'source':'canonical ModelUsage only','contributes_to_corporate_budgets':False},
        'disclosure':{'external_accounting_connectors':'disabled_unconfigured',
           'source_integrity':'uploaded immutable bytes verified; origin and authenticity unverified',
           'reconciliation':'owner-confirmed internal posting, not proof of payment',
           'bank_transfers':False,'payroll':False,'automatic_model_cost_allocation':False,
           'financial_totals':'per currency only; no implicit FX',
           'corporate_receipt_count':len(chain)}}



def paged_entries(db,wid,actor,offset,limit):
    """Audited bounded pagination; no invisibility of earlier finance decisions."""
    w,_=authority(db,wid,actor)
    verify_chain(db,w)
    verify_balances(db,wid)
    entries=records(db,m.FinanceEntry,wid,'entries')
    entries.sort(key=lambda e:(e.created_at,e.id),reverse=True)
    return {'company_id':wid,'count':len(entries),'offset':offset,'limit':limit,
        'items':[entry_view(e) for e in entries[offset:offset+limit]],
        'next_offset':offset+limit if offset+limit<len(entries) else None}

def history(db,wid,actor):
    w,_=authority(db,wid,actor)
    chain=verify_chain(db,w)
    return {'revision':w.finance_revision,'head':w.finance_receipt_digest,
       'receipts':[{'seq':r.seq,'actor_id':r.actor_id,'kind':r.kind,'payload':r.payload,
                    'previous_digest':r.previous_digest,'digest':r.digest,'created_at':iso(r.created_at)}
                   for r in chain[-LIMITS['history']:][::-1]]}


def create_center(db,wid,actor,p):
    w,_=authority(db,wid,actor,True)
    verify_balances(db,wid)
    if len(records(db,m.FinanceCostCenter,wid,'centers'))>=LIMITS['centers']:fail(409,'Cost center capacity reached')
    code(p['code']);currency(p['currency']);member_owner(db,wid,p['owner_member_id'])
    if db.scalar(select(m.FinanceCostCenter).where(m.FinanceCostCenter.workspace_id==wid,m.FinanceCostCenter.code==p['code'])):
        fail(409,'Cost center code already used')
    c=m.FinanceCostCenter(workspace_id=wid,**p)
    db.add(c);db.flush();receipt(db,w,actor,'center.create',{'id':c.id,'code':c.code,'currency':c.currency,'owner_member_id':c.owner_member_id})
    return center_view(c)


def edit_center(db,wid,actor,ident,p):
    w,_=authority(db,wid,actor,True);verify_balances(db,wid)
    c=record(db,m.FinanceCostCenter,wid,ident,'Cost center');current(db,c,p['revision'])
    if c.state!='active':fail(409,'Archived cost center is immutable')
    if p['state']=='archived' and any(e.cost_center_id==c.id and e.state in ('submitted','approved')
        for e in records(db,m.FinanceEntry,wid,'entries')):
        fail(409,'Resolve submitted and approved entries before archiving cost center')
    member_owner(db,wid,p['owner_member_id'])
    c.owner_member_id=p['owner_member_id'];c.name=p['name'];c.state=p['state'];c.revision+=1
    # Archiving blocks new submissions; existing commitments are kept intact.
    receipt(db,w,actor,'center.review',{'id':c.id,'revision':c.revision,'state':c.state,'owner_member_id':c.owner_member_id})
    return center_view(c)


def create_category(db,wid,actor,p):
    w,_=authority(db,wid,actor,True);verify_balances(db,wid)
    if len(records(db,m.FinanceCategory,wid,'categories'))>=LIMITS['categories']:fail(409,'Category capacity reached')
    code(p['code'])
    if db.scalar(select(m.FinanceCategory).where(m.FinanceCategory.workspace_id==wid,m.FinanceCategory.code==p['code'])):
        fail(409,'Accounting category code already used')
    c=m.FinanceCategory(workspace_id=wid,**p)
    db.add(c);db.flush();receipt(db,w,actor,'category.create',{'id':c.id,'code':c.code,'kind':c.kind})
    return category_view(c)


def edit_category(db,wid,actor,ident,p):
    w,_=authority(db,wid,actor,True);verify_balances(db,wid)
    c=record(db,m.FinanceCategory,wid,ident,'Category');current(db,c,p['revision'])
    if c.state!='active':fail(409,'Archived category is immutable')
    if p['state']=='archived' and any(e.category_id==c.id and e.state in ('submitted','approved')
        for e in records(db,m.FinanceEntry,wid,'entries')):
        fail(409,'Resolve submitted and approved entries before archiving category')
    c.name=p['name'];c.state=p['state'];c.revision+=1
    receipt(db,w,actor,'category.review',{'id':c.id,'revision':c.revision,'state':c.state})
    return category_view(c)


def upsert_budget(db,wid,actor,p):
    w,_=authority(db,wid,actor,True);verify_balances(db,wid)
    c=active_center(db,wid,p['cost_center_id']);period=calendar_month(p['period']);amount(p['limit_minor'],True)
    b=db.scalar(select(m.FinanceBudget).where(m.FinanceBudget.workspace_id==wid,
        m.FinanceBudget.cost_center_id==c.id,m.FinanceBudget.period==period)
        .execution_options(populate_existing=True))
    if b is None:
        if p['revision'] is not None:fail(409,'Expected existing budget; refresh')
        if len(records(db,m.FinanceBudget,wid,'budgets'))>=LIMITS['budgets']:fail(409,'Budget capacity reached')
        b=m.FinanceBudget(workspace_id=wid,cost_center_id=c.id,currency=c.currency,
            period=period,limit_minor=p['limit_minor'])
        db.add(b);db.flush()
    else:
        current(db,b,p['revision'])
        if p['limit_minor']<b.held_minor+b.committed_minor+b.posted_minor:
            fail(409,'Budget reduction would violate existing reservations, commitments or posts')
        b.limit_minor=p['limit_minor'];b.revision+=1
    receipt(db,w,actor,'budget.review',{'id':b.id,'center_id':c.id,'period':period,
        'currency':c.currency,'limit_minor':b.limit_minor,'revision':b.revision})
    return budget_view(b)


def artifact(db,wid,identifier,store,sha=None):
    a=record(db,m.StoredArtifact,wid,identifier,'Financial source artifact')
    project=record(db,m.Project,wid,a.project_id,'Financial source project')
    try:blob=store.read(a.sha256)
    except (OSError,ValueError):fail(409,'Financial source bytes missing or integrity check failed')
    if len(blob)!=a.byte_size or sha256(blob).hexdigest()!=a.sha256:
        fail(409,'Financial source metadata or content was modified')
    if sha is not None and a.sha256!=sha:fail(409,'Financial source digest changed')
    return a,blob


def entry_fields(e):
    return {k:getattr(e,k) for k in ('workspace_id','cost_center_id','category_id','project_id',
        'kind','currency','amount_minor','incurred_on','description','source_artifact_id',
        'source_sha256','source_system','external_ref','source_row_digest')}


def row_hash(a_sha,row):
    return canonical_hash({'source_sha256':a_sha,'source_row':row})


def parse_csv(blob,a_sha):
    if len(blob)>100_000:fail(413,'Import source exceeds 100 kB')
    try:
        content=blob.decode('utf-8-sig')
        if '\x00' in content:raise ValueError()
        reader=csv.DictReader(io.StringIO(content,newline=''),strict=True)
        if (reader.fieldnames is None or len(reader.fieldnames)!=len(set(reader.fieldnames))
            or set(reader.fieldnames)!=set(CSV_FIELDS)):
            raise ValueError()
        results=[];refs=set()
        for row in reader:
            if len(results)>=LIMITS['csv_rows'] or None in row or not all(isinstance(v,str) for v in row.values()):
                raise ValueError()
            if any(len(v)>510 for v in row.values()):raise ValueError()
            if not row['external_ref'] or len(row['external_ref'])>120 or row['external_ref'] in refs:
                raise ValueError()
            refs.add(row['external_ref'])
            results.append((row,row_hash(a_sha,row)))
        if not results:raise ValueError()
        return results
    except (UnicodeError,csv.Error,ValueError,TypeError):
        fail(422,'Invalid finance CSV: use UTF-8, the exact eight columns, unique references and at most 100 records')


def verified_entry(db,wid,e,store):
    fields=entry_fields(e)
    if canonical_hash(fields)!=e.entry_digest:fail(409,'Entry financial evidence fingerprint changed')
    a,blob=artifact(db,wid,e.source_artifact_id,store,e.source_sha256)
    if e.project_id and e.project_id!=a.project_id:
        fail(409,'Entry source project and selected project diverged')
    center=record(db,m.FinanceCostCenter,wid,e.cost_center_id,'Expense cost center')
    cat=record(db,m.FinanceCategory,wid,e.category_id,'Expense category')
    if center.currency!=e.currency or cat.kind!=e.kind:fail(409,'Entry source category/currency changed')
    if e.source_system=='owner_csv':
        candidates=parse_csv(blob,a.sha256)
        if not any(row['external_ref']==e.external_ref and digest==e.source_row_digest for row,digest in candidates):
            fail(409,'Imported CSV source row has changed')
    elif e.source_system=='owner_manual':
        expected=row_hash(a.sha256,{k:fields[k] for k in ('cost_center_id','category_id','project_id',
            'kind','currency','amount_minor','incurred_on','description','external_ref')})
        if e.source_row_digest!=expected:fail(409,'Owner-entered expense source metadata has changed')
    else:fail(409,'Unconfigured accounting source is not authorized')
    return center,cat


def new_entry(db,wid,actor,p,store,*,source_system='owner_manual',row_digest=None,
              supplied_artifact=None,external_ref=None):
    c=active_center(db,wid,p['cost_center_id'])
    cat=active_category(db,wid,p['category_id'],p['kind'])
    date_=calendar_day(p['incurred_on']);amt=amount(p['amount_minor'])
    if p.get('project_id'):
        record(db,m.Project,wid,p['project_id'],'Selected expense project')
    a,blob=artifact(db,wid,p['source_artifact_id'],store)
    if p.get('project_id') and p['project_id']!=a.project_id:
        fail(409,'Financial source artifact must belong to selected project')
    ref=external_ref if external_ref is not None else p['external_ref']
    if not ref.strip() or len(ref)>120:fail(422,'Financial source reference is required')
    exists=db.scalar(select(m.FinanceEntry).where(m.FinanceEntry.workspace_id==wid,
        m.FinanceEntry.source_system==source_system,m.FinanceEntry.external_ref==ref))
    if exists:fail(409,'Financial source reference already imported or created')
    data={'workspace_id':wid,'cost_center_id':c.id,'category_id':cat.id,
          'project_id':p.get('project_id'),'kind':cat.kind,'currency':c.currency,
          'amount_minor':amt,'incurred_on':date_.isoformat(),'description':p['description'],
          'source_artifact_id':a.id,'source_sha256':a.sha256,'source_system':source_system,'external_ref':ref}
    if not row_digest:
        row_digest=row_hash(a.sha256,{k:data[k] for k in ('cost_center_id','category_id','project_id',
          'kind','currency','amount_minor','incurred_on','description','external_ref')})
    data['source_row_digest']=row_digest
    e=m.FinanceEntry(**data,entry_digest=canonical_hash(data),created_by=actor)
    db.add(e);db.flush()
    return e


def create_entry(db,wid,actor,p,store):
    w,_=authority(db,wid,actor,True)
    verify_balances(db,wid)
    if len(records(db,m.FinanceEntry,wid,'entries'))>=LIMITS['entries']:fail(409,'Financial entry capacity reached')
    e=new_entry(db,wid,actor,p,store)
    receipt(db,w,actor,'entry.draft',{'id':e.id,'entry_digest':e.entry_digest,'source_sha256':e.source_sha256,'amount_minor':e.amount_minor,'currency':e.currency})
    return entry_view(e)


def budget_of(db,wid,e):
    b=db.scalar(select(m.FinanceBudget).where(m.FinanceBudget.workspace_id==wid,
        m.FinanceBudget.cost_center_id==e.cost_center_id,
        m.FinanceBudget.period==e.incurred_on[:7]).execution_options(populate_existing=True))
    if not b or b.currency!=e.currency:fail(409,'Exact company/period/currency budget is missing')
    return b


def transition(db,wid,actor,ident,revision,decision,store,source_sha256=None,governance_request_id=None):
    w,_=authority(db,wid,actor,True)
    verify_balances(db,wid)
    e=record(db,m.FinanceEntry,wid,ident,'Financial entry');current(db,e,revision)
    c,cat=verified_entry(db,wid,e,store)
    # Governance is additional to original source/budget/state checks; the
    # one-use authorization is rolled back if the native transition fails.
    if decision=='approve' and e.state=='submitted':
        from .governance import authorize_effect
        authorize_effect(db,wid,actor,'finance.approve',ident,
            {'entry_id':ident,'revision':revision,'decision':'approve'},governance_request_id)
    elif decision=='post' and e.state=='approved' and source_sha256==e.source_sha256:
        from .governance import authorize_effect
        authorize_effect(db,wid,actor,'finance.post',ident,
            {'entry_id':ident,'revision':revision,'source_sha256':source_sha256,'decision':'post'},governance_request_id)
    elif governance_request_id:
        fail(409,'Governance request cannot authorize this finance transition')
    if e.state in ('draft','submitted') and decision=='submit':
        if e.state!='draft':fail(409,'Entry already submitted')
        active_center(db,wid,c.id);active_category(db,wid,cat.id,e.kind)
        if e.kind=='expense':
            b=budget_of(db,wid,e)
            if b.held_minor+b.committed_minor+b.posted_minor+e.amount_minor>b.limit_minor:
                fail(409,'Corporate budget insufficient for atomic reservation')
            b.held_minor+=e.amount_minor;b.revision+=1;e.budget_id=b.id
        e.state='submitted'
    elif decision in ('approve','reject'):
        if e.state!='submitted':fail(409,'Only submitted entries can be owner reviewed')
        if decision=='approve':
            active_center(db,wid,c.id);active_category(db,wid,cat.id,e.kind)
            if e.kind=='expense':
                b=budget_of(db,wid,e)
                if b.id!=e.budget_id:fail(409,'Committed budget changed')
                b.held_minor-=e.amount_minor;b.committed_minor+=e.amount_minor;b.revision+=1
            e.state='approved'
        else:
            if e.kind=='expense':
                b=record(db,m.FinanceBudget,wid,e.budget_id,'Expense budget')
                b.held_minor-=e.amount_minor;b.revision+=1
            e.state='rejected'
        e.reviewed_by=actor;e.reviewed_at=m.now()
    elif decision=='post':
        if e.state!='approved':fail(409,'Only explicitly approved entries may be reconciled/posted')
        if source_sha256!=e.source_sha256:fail(409,'Post must confirm the exact immutable source SHA-256')
        active_center(db,wid,c.id);active_category(db,wid,cat.id,e.kind)
        if e.kind=='expense':
            b=budget_of(db,wid,e)
            if b.id!=e.budget_id:fail(409,'Expense posting budget changed')
            b.committed_minor-=e.amount_minor;b.posted_minor+=e.amount_minor;b.revision+=1
        e.state='posted';e.reconciled_by=actor;e.reconciled_at=m.now()
    else:fail(422,'Unsupported reviewed finance transition')
    e.revision+=1
    # Reconciliation assertion covers every existing entry and all four budget
    # quantities; real bank transfers and vendor settlements remain disabled.
    db.flush();verify_balances(db,wid)
    receipt(db,w,actor,'entry.'+decision,{'id':e.id,'revision':e.revision,'amount_minor':e.amount_minor,
        'currency':e.currency,'source_sha256':e.source_sha256,'budget_id':e.budget_id,
        'state':e.state,'not_payment_evidence':True})
    return entry_view(e)


def csv_payload(db,wid,source_artifact_id,store):
    a,blob=artifact(db,wid,source_artifact_id,store)
    parsed=parse_csv(blob,a.sha256)
    center_map={c.code:c for c in records(db,m.FinanceCostCenter,wid,'centers')}
    category_map={c.code:c for c in records(db,m.FinanceCategory,wid,'categories')}
    rows=[]
    for source,digest in parsed:
        c=center_map.get(source['cost_center_code']);cat=category_map.get(source['category_code'])
        if not c or not cat:fail(422,'CSV cost center or category code is unknown in company')
        active_center(db,wid,c.id);active_category(db,wid,cat.id,source['kind'])
        if not re.fullmatch(r'[0-9]+',source['amount_minor']):fail(422,'CSV requires exact integer minor-unit amounts')
        if len(source['description'])>500:fail(422,'CSV description exceeds 500 characters')
        record_id=source['project_id'] or None
        if record_id:
            record(db,m.Project,wid,record_id,'CSV project')
            if record_id!=a.project_id:fail(409,'CSV project must match source artifact project')
        calendar_day(source['incurred_on']);amount(int(source['amount_minor']))
        rows.append({'cost_center_id':c.id,'category_id':cat.id,'kind':source['kind'],
            'incurred_on':source['incurred_on'],'amount_minor':int(source['amount_minor']),
            'description':source['description'],'project_id':record_id,
            'source_artifact_id':a.id,'external_ref':source['external_ref'],
            'currency':c.currency,'source_row_digest':digest})
    preview_digest=canonical_hash({'company_id':wid,'artifact_id':a.id,'source_sha256':a.sha256,
        'rows':rows,'contract':'finance-owner-csv-v1'})
    return a,rows,preview_digest


def preview_import(db,wid,actor,source_artifact_id,store):
    authority(db,wid,actor)
    a,rows,preview=csv_payload(db,wid,source_artifact_id,store)
    return {'artifact_id':a.id,'source_sha256':a.sha256,'preview_digest':preview,
            'source_system':'owner_csv','rows':rows,'external_connector_enabled':False,
            'disclosure':'Owner-uploaded CSV; source authenticity not independently verified. Import creates drafts, not payments.'}


def commit_import(db,wid,actor,p,store):
    w,_=authority(db,wid,actor,True);verify_balances(db,wid)
    a,rows,expected=csv_payload(db,wid,p['source_artifact_id'],store)
    if expected!=p['preview_digest']:fail(409,'Imported CSV preview changed; refresh exact source')
    key=p['batch_key']
    previous=db.scalar(select(m.FinanceImportBatch).where(
        m.FinanceImportBatch.workspace_id==wid,m.FinanceImportBatch.source_system=='owner_csv',
        m.FinanceImportBatch.batch_key==key).execution_options(populate_existing=True))
    if previous:
        if previous.source_artifact_id!=a.id or previous.source_sha256!=a.sha256 or previous.preview_digest!=expected:
            fail(409,'Import batch key has been used for different financial content')
        return {'id':previous.id,'rows_imported':previous.rows_imported,'idempotent_replay':True}
    if len(records(db,m.FinanceImportBatch,wid,'batches'))>=LIMITS['batches']:fail(409,'Import batch capacity reached')
    if len(records(db,m.FinanceEntry,wid,'entries'))+len(rows)>LIMITS['entries']:fail(409,'Financial entry capacity reached')
    entries=[]
    for row in rows:
        e=new_entry(db,wid,actor,row,store,source_system='owner_csv',row_digest=row['source_row_digest'])
        entries.append(e.id)
    b=m.FinanceImportBatch(workspace_id=wid,source_system='owner_csv',batch_key=key,
        source_artifact_id=a.id,source_sha256=a.sha256,preview_digest=expected,
        rows_imported=len(entries),created_by=actor)
    db.add(b);db.flush()
    receipt(db,w,actor,'csv.import',{'id':b.id,'source_sha256':a.sha256,'preview_digest':expected,
        'rows_imported':len(entries),'entry_ids':entries})
    return {'id':b.id,'rows_imported':len(entries),'entry_ids':entries,'idempotent_replay':False}
