"""Milestone 50: human-reviewed marketing plans, content, SEO and evidence.

No network publishing, campaign recipients, SMTP, synthetic engagement or automated
attribution. Observations are manual source-labelled measurements only.
"""
from datetime import datetime,timezone,date
from fastapi import HTTPException
from sqlalchemy import select
from . import models as m
from .corporate_finance import authority
from .workflows import canonical_hash

LIMITS={'campaign':300,'content':1200,'observation':4000,'receipt':12000}
CLASSES={'campaign':m.MarketingCampaign,'content':m.MarketingContent,'observation':m.MarketingObservation}

def error(code,message):raise HTTPException(code,message)

def iso(dt):
    if dt is None:return None
    if dt.tzinfo is None:dt=dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()

def serial(obj):
    return {col.name:iso(v) if isinstance((v:=getattr(obj,col.name)),datetime) else v for col in obj.__table__.columns}

def records(db,cls,wid,limit):
    rs=db.scalars(select(cls).where(cls.workspace_id==wid).limit(limit+1)).all()
    if len(rs)>limit:error(409,'Marketing register cap reached; manual retention review required')
    return rs

def item(db,cls,wid,rid):
    obj=db.get(cls,rid,populate_existing=True)
    if obj is None or obj.workspace_id!=wid:error(404,'Marketing item not found in current company')
    return obj

def integrity(db,wid,actor,lock=False):
    authority(db,wid,actor,lock=lock)
    receipts=sorted(records(db,m.MarketingReceipt,wid,LIMITS['receipt']),key=lambda r:r.seq)
    previous=None
    for n,r in enumerate(receipts,1):
        envelope={'workspace_id':wid,'actor_id':r.actor_id,'seq':r.seq,'event':r.event,
                  'payload':r.payload,'previous_digest':r.previous_digest,'at':iso(r.created_at)}
        if r.seq!=n or r.previous_digest!=previous or r.digest!=canonical_hash(envelope):
            error(409,'Marketing audit receipt integrity mismatch')
        previous=r.digest
    latest={}
    for r in receipts:
        payload=r.payload
        if payload.get('kind') not in CLASSES or not isinstance(payload.get('id'),str):error(409,'Malformed marketing receipt')
        latest[(payload['kind'],payload['id'])]=payload['hash']
    for kind,cls in CLASSES.items():
        for x in records(db,cls,wid,LIMITS[kind]):
            if latest.get((kind,x.id))!=canonical_hash(serial(x)):
                error(409,'Marketing record differs from audit receipt')
    return receipts,previous

def append(db,wid,actor,event,kind,obj,receipts,head):
    payload={'kind':kind,'id':obj.id,'hash':canonical_hash(serial(obj))}
    at=datetime.now(timezone.utc)
    envelope={'workspace_id':wid,'actor_id':actor,'seq':len(receipts)+1,'event':event,
              'payload':payload,'previous_digest':head,'at':iso(at)}
    r=m.MarketingReceipt(workspace_id=wid,actor_id=actor,seq=len(receipts)+1,event=event,
                         payload=payload,previous_digest=head,digest=canonical_hash(envelope),created_at=at)
    db.add(r)
    return serial(obj)

def create(db,wid,actor,kind,request_key,spec,parent_id=None):
    receipts,head=integrity(db,wid,actor,lock=True)
    cls=CLASSES[kind];current=records(db,cls,wid,LIMITS[kind])
    found=next((x for x in current if x.request_key==request_key),None)
    if found:
        if found.spec!=spec or (kind=='content' and found.campaign_id!=parent_id) or (kind=='observation' and found.content_id!=parent_id):
            error(409,'Idempotency key already used with different content')
        return serial(found)
    if len(current)>=LIMITS[kind]:error(409,'Marketing register capacity reached')
    params={'workspace_id':wid,'actor_id':actor,'request_key':request_key,'spec':spec}
    if kind=='content':
        parent=item(db,m.MarketingCampaign,wid,parent_id)
        if parent.status=='withdrawn':error(409,'Campaign withdrawn')
        params['campaign_id']=parent_id
    elif kind=='observation':
        parent=item(db,m.MarketingContent,wid,parent_id)
        campaign=item(db,m.MarketingCampaign,wid,parent.campaign_id)
        if parent.state!='approved' or campaign.status!='approved':error(409,'Current approved content and campaign required')
        if spec['recorded_on']>date.today().isoformat():error(422,'Future measured engagement not permitted')
        params['content_id']=parent_id
    obj=cls(**params);db.add(obj);db.flush()
    return append(db,wid,actor,kind+'.created',kind,obj,receipts,head)

def decide(db,wid,actor,kind,rid,revision,digest,decision,note,rights_confirmed=False):
    receipts,head=integrity(db,wid,actor,lock=True)
    obj=item(db,CLASSES[kind],wid,rid)
    if obj.revision!=revision:error(409,'Stale marketing revision')
    state=obj.status if kind=='campaign' else obj.state
    if state!='draft':error(409,'Only drafts may be reviewed')
    if canonical_hash(obj.spec)!=digest:error(409,'Content changed; review exact digest')
    if decision=='approve' and not rights_confirmed:error(409,'Explicit truthful-content, rights and consent review required')
    if kind=='content':
        campaign=item(db,m.MarketingCampaign,wid,obj.campaign_id)
        if campaign.status!='approved' and decision=='approve':error(409,'Campaign approval is required first')
    if kind=='campaign':obj.status='approved' if decision=='approve' else 'rejected';obj.reviewed_digest=digest
    else:obj.state='approved' if decision=='approve' else 'rejected';obj.digest=digest
    obj.review_note=note;obj.revision+=1;db.flush()
    return append(db,wid,actor,kind+'.reviewed',kind,obj,receipts,head)

def withdraw(db,wid,actor,kind,rid,revision,note):
    receipts,head=integrity(db,wid,actor,lock=True)
    obj=item(db,CLASSES[kind],wid,rid)
    if obj.revision!=revision:error(409,'Stale marketing revision')
    state=obj.status if kind=='campaign' else obj.state
    if state not in ('draft','approved'):error(409,'Already final')
    if kind=='campaign':obj.status='withdrawn'
    else:obj.state='withdrawn'
    obj.review_note=note;obj.revision+=1;db.flush()
    return append(db,wid,actor,kind+'.withdrawn',kind,obj,receipts,head)

def dashboard(db,wid,actor):
    receipts,head=integrity(db,wid,actor)
    campaigns=sorted(records(db,m.MarketingCampaign,wid,LIMITS['campaign']),key=lambda x:x.created_at,reverse=True)
    contents=sorted(records(db,m.MarketingContent,wid,LIMITS['content']),key=lambda x:x.created_at,reverse=True)
    observations=sorted(records(db,m.MarketingObservation,wid,LIMITS['observation']),key=lambda x:x.created_at,reverse=True)
    # No summing observations across different periods/sources: overlapping counts are not additive.
    return {'company_id':wid,'campaigns':[dict(serial(x),spec_digest=canonical_hash(x.spec)) for x in campaigns],
            'contents':[dict(serial(x),spec_digest=canonical_hash(x.spec)) for x in contents],
            'observations':[serial(x) for x in observations],
            'counts':{'campaigns':len(campaigns),'contents':len(contents),'observations':len(observations)},
            'audit':{'count':len(receipts),'head':head},
            'external_publication':False,'bulk_email':False,'engagement_verified':False,
            'attribution_verified':False}

def history(db,wid,actor):
    receipts,head=integrity(db,wid,actor)
    return {'head':head,'receipts':[serial(x) for x in receipts]}
