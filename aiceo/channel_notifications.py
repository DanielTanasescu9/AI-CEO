"""Bounded notifications over canonical conversations and channel receipts.

This is a transport consumer, not another model worker or event scheduler.
Only a fixed, owner-authorized status template can be sent automatically.
Prompts, replies, errors, titles and credentials are never template inputs.
"""
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field
from sqlalchemy import select, update, func
from sqlalchemy.orm import Session

from . import channel_api as channel, channel_transport as transport, conversation as conv
from .application_api import bounded
from .models import (ChannelNotificationRoute as Route, ChannelMessage as Message,
                     MessageChannel as Channel, ConversationSession as Chat,
                     ConversationTurn as Turn, Run, now)
from .security import identity, get_db
from .services import audit
from .workflows import canonical_hash

router=APIRouter(prefix='/api/channels')
STATUSES=('completed','failed','uncertain','cancelled')
TEMPLATE='AI-CEO notification: conversation turn {sequence} {status}. Review the result in AI-CEO.'
TEMPLATE_VERSION='conversation_status.v1'
ADMITTED=('started','uncertain','accepted','closed_unknown')


class NewRoute(channel.Strict):
    mode: Literal['review','automatic']='review'
    statuses: list[Literal['completed','failed','uncertain','cancelled']]=Field(min_length=1,max_length=4)
    max_notifications: int=Field(default=10,ge=1,le=100)
    max_per_hour: int=Field(default=3,ge=1,le=10)
    minutes: int=Field(default=1440,ge=1,le=43200)
    confirm_public: Literal[True]
    confirm_recipient: Literal[True]
    confirm_automatic: bool=False


class RouteState(channel.Strict):
    enabled: bool
    generation: int=Field(ge=0)
    confirm_public: Literal[True]
    confirm_recipient: Literal[True]
    confirm_automatic: bool=False


def route_messages(route):
    return select(Message).where(Message.channel_id==route.channel_id,
        Message.direction=='outbound',Message.payload['notification']['route_id'].as_string()==route.id)


def count_created(db,route):
    return db.scalar(select(func.count()).select_from(route_messages(route).subquery()))


def verify_route(route):
    if route.config_hash!=canonical_hash(route.config):transport.fail(409,'Notification route integrity mismatch')
    c=route.config
    if (c.get('template')!=TEMPLATE or c.get('template_version')!=TEMPLATE_VERSION
        or c.get('mode') not in ('review','automatic')
        or not isinstance(c.get('statuses'),list) or not c['statuses']
        or any(x not in STATUSES for x in c['statuses'])
        or type(c.get('max_notifications')) is not int or not 1<=c['max_notifications']<=100
        or type(c.get('max_per_hour')) is not int or not 1<=c['max_per_hour']<=10
        or type(c.get('start_sequence')) is not int or c['start_sequence']<0):
        transport.fail(409,'Unsupported notification route definition')


def scope_snapshot(ch,s,binding_hash):
    return dict(session_id=s.id,workspace_id=s.workspace_id,actor_id=s.actor_id,
                project_id=s.project_id,agent_id=s.agent_id,provider_id=s.provider_id,
                channel_generation=ch.generation,contract_hash=ch.contract_hash,
                binding_hash=binding_hash,start_sequence=s.sequence)


def route_authority(db,ch,s,route):
    from .company_authority import owner_http
    owner_http(db,s.workspace_id,s.actor_id,route.created_at)
    verify_route(route)
    if route.channel_id!=ch.id or not route.enabled or transport.aware(route.expires_at)<=now():
        transport.fail(409,'Notification route disabled or expired')
    # No DNS/network request while merely inspecting or preparing a local notice.
    binding_hash,_=channel.authority(db,ch,s)
    if s.privacy_class!='PUBLIC':transport.fail(403,'Notifications require a public conversation')
    snapshot=scope_snapshot(ch,s,binding_hash)
    if any(route.config.get(k)!=v for k,v in snapshot.items() if k!='start_sequence'):
        transport.fail(409,'Notification authority changed; renew explicit consent')


def route_view(db,route):
    verify_route(route)
    return dict(id=route.id,channel_id=route.channel_id,enabled=route.enabled,
                generation=route.generation,config=route.config,config_hash=route.config_hash,
                expires_at=route.expires_at,created_at=route.created_at,
                last_checked_at=route.last_checked_at,last_status=route.last_status,
                notifications_created=count_created(db,route),template_preview=TEMPLATE)


def cancel_pending(db,route):
    db.execute(update(Message).where(Message.id.in_(route_messages(route).with_only_columns(Message.id)),
        Message.state=='pending').values(state='cancelled',finished_at=now()).execution_options(synchronize_session=False))


@router.get('/{cid}/notification-routes')
def routes(cid:str,ctx=Depends(identity),db:Session=Depends(get_db)):
    ch,_=channel.owned(db,cid,ctx)
    return [route_view(db,r) for r in db.scalars(select(Route).where(Route.channel_id==ch.id).order_by(Route.created_at,Route.id)).all()]


@router.post('/{cid}/notification-routes',status_code=201)
def create_route(cid:str,ctx=Depends(identity),db:Session=Depends(get_db),p:NewRoute=Depends(bounded(NewRoute,4096))):
    ch,s=channel.owned(db,cid,ctx,True)
    binding_hash,_=channel.authority(db,ch,s)
    if s.privacy_class!='PUBLIC':transport.fail(403,'Notifications require a public conversation')
    if p.mode=='automatic' and not p.confirm_automatic:transport.fail(422,'Automatic status notices require explicit standing permission')
    if len(set(p.statuses))!=len(p.statuses):transport.fail(422,'Duplicate notification status')
    if db.scalar(select(func.count()).select_from(Route).where(Route.channel_id==ch.id))>=20:
        transport.fail(409,'Notification route limit reached')
    config={**scope_snapshot(ch,s,binding_hash),'mode':p.mode,'statuses':sorted(p.statuses),
            'max_notifications':p.max_notifications,'max_per_hour':p.max_per_hour,
            'template_version':TEMPLATE_VERSION,'template':TEMPLATE}
    route=Route(channel_id=ch.id,config=config,config_hash=canonical_hash(config),
                expires_at=min(transport.aware(ch.expires_at),now()+timedelta(minutes=p.minutes)))
    db.add(route);db.flush()
    audit(db,s.workspace_id,s.actor_id,'channel.notification_route_created',
          {'channel_id':ch.id,'route_id':route.id,'config_hash':route.config_hash,'mode':p.mode})
    db.commit();return route_view(db,route)


@router.post('/{cid}/notification-routes/{rid}/state')
def route_state(cid:str,rid:str,ctx=Depends(identity),db:Session=Depends(get_db),p:RouteState=Depends(bounded(RouteState,2048))):
    ch,s=channel.owned(db,cid,ctx,True);route=db.get(Route,rid)
    if not route or route.channel_id!=ch.id:transport.fail(404,'Notification route not found')
    verify_route(route)
    if route.generation!=p.generation:transport.fail(409,'Notification route generation changed')
    if p.enabled:
        binding_hash,_=channel.authority(db,ch,s)
        if s.privacy_class!='PUBLIC':transport.fail(403,'Notifications require a public conversation')
        if route.config['mode']=='automatic' and not p.confirm_automatic:transport.fail(422,'Automatic status notices require explicit standing permission')
        if transport.aware(route.expires_at)<=now():transport.fail(409,'Notification route expired')
        route.config={**route.config,**scope_snapshot(ch,s,binding_hash)}
        route.config_hash=canonical_hash(route.config)
    cancel_pending(db,route)
    route.enabled=p.enabled;route.generation+=1;route.last_status='ready' if p.enabled else 'disabled'
    audit(db,s.workspace_id,s.actor_id,'channel.notification_route_state',
          {'channel_id':ch.id,'route_id':route.id,'enabled':p.enabled,'generation':route.generation,'config_hash':route.config_hash})
    db.commit();return route_view(db,route)


def source_status(db,s,turn):
    if turn.state not in ('active','stopped') or turn.body is None or turn.body_hash!=conv.body_digest(turn.body):
        transport.fail(409,'Notification source revoked or altered')
    run=conv.linked(db,s,turn)
    if run.status not in STATUSES:transport.fail(409,'Notification source is not terminal')
    if run.status=='completed':conv.pair(db,s,turn)
    # Failed/uncertain status contains no model output. Only the canonical state
    # and numeric turn sequence are released, never the error or source text.
    return run


def notice_text(sequence,status):
    if type(sequence) is not int or not 1<=sequence<=200 or status not in STATUSES:
        transport.fail(409,'Invalid status notification')
    return TEMPLATE.format(sequence=sequence,status=status)


def collect_route(db,ch,s,route,limit=10):
    """Caller holds the conversation/workspace/channel scope; no network I/O."""
    route_authority(db,ch,s,route)
    remaining=route.config['max_notifications']-count_created(db,route)
    if remaining<=0:
        route.last_status='limit_reached';return 0
    existing=db.scalars(route_messages(route)).all()
    seen={m.turn_id for m in existing}
    candidates=db.scalars(select(Turn).join(Run,Run.id==Turn.run_id).where(
        Turn.session_id==s.id,Turn.sequence>route.config['start_sequence'],
        Turn.state.in_(['active','stopped']),Run.status.in_(route.config['statuses']))
        .order_by(Turn.sequence).limit(200)).all()
    room=1000-db.scalar(select(func.count()).select_from(Message).where(Message.channel_id==ch.id))
    created=0
    for turn in candidates:
        if created>=min(remaining,limit,room):break
        if turn.id in seen:continue
        try:run=source_status(db,s,turn)
        except HTTPException:continue
        meta=dict(route_id=route.id,route_generation=route.generation,config_hash=route.config_hash,
                  turn_id=turn.id,run_id=run.id,run_status=run.status,sequence=turn.sequence,
                  template_version=TEMPLATE_VERSION,mode=route.config['mode'])
        payload=dict(text=notice_text(turn.sequence,run.status),source_turn_id=turn.id,
                     generation=ch.generation,binding_hash=route.config['binding_hash'],
                     contract_hash=ch.contract_hash,recipient=ch.contract['peer'],thread=ch.contract['thread'],
                     classification='PUBLIC',notification=meta)
        expiry=min(transport.aware(route.expires_at),transport.aware(ch.expires_at))
        # Standing authority remains valid through its explicit expiry, so an
        # automatic notice can wait for its hourly slot. Review drafts still
        # require fresh exact approval within the established 15-minute window.
        if route.config['mode']=='review':expiry=min(expiry,now()+timedelta(minutes=15))
        message=Message(channel_id=ch.id,turn_id=turn.id,direction='outbound',
                        request_key='notice:'+route.id+':'+turn.id,payload=payload,payload_hash=canonical_hash(payload),
                        state='pending',expires_at=expiry)
        db.add(message);db.flush();created+=1
        audit(db,s.workspace_id,s.actor_id,'channel.notification_prepared',
              {'channel_id':ch.id,'route_id':route.id,'message_id':message.id,'payload_hash':message.payload_hash,'run_id':run.id})
    route.last_status='ready' if room>0 else 'receipt_limit'
    return created


def validate_notice(db,ch,s,message,*,automatic=False):
    meta=message.payload.get('notification')
    if not isinstance(meta,dict):transport.fail(409,'Notification provenance missing')
    route=db.get(Route,meta.get('route_id'))
    if not route:transport.fail(409,'Notification route unavailable')
    route_authority(db,ch,s,route)
    if automatic and route.config['mode']!='automatic':transport.fail(403,'This notification requires exact owner approval')
    turn=db.get(Turn,message.turn_id)
    if not turn:transport.fail(409,'Notification source unavailable')
    run=source_status(db,s,turn)
    expected=dict(route_id=route.id,route_generation=route.generation,config_hash=route.config_hash,
                  turn_id=turn.id,run_id=run.id,run_status=run.status,sequence=turn.sequence,
                  template_version=TEMPLATE_VERSION,mode=route.config['mode'])
    if (meta!=expected or run.status not in route.config['statuses']
        or turn.sequence<=route.config['start_sequence']
        or message.payload['text']!=notice_text(turn.sequence,run.status)
        or message.payload['recipient']!=ch.contract['peer'] or message.payload['thread']!=ch.contract['thread']):
        transport.fail(409,'Notification source or authority changed')
    admitted=route_messages(route).where(Message.state.in_(ADMITTED),Message.finished_at>=now()-timedelta(hours=1))
    if db.scalar(select(func.count()).select_from(admitted.subquery()))>=route.config['max_per_hour']:
        transport.fail(429,'Notification route hourly limit reached')
    if count_created(db,route)>route.config['max_notifications']:transport.fail(409,'Notification lifetime limit exceeded')
    return route


@router.post('/{cid}/notifications/collect')
def collect_now(cid:str,ctx=Depends(identity),db:Session=Depends(get_db)):
    ch,s=channel.owned(db,cid,ctx,True);channel.authority(db,ch,s)
    count=0;blocked=[]
    for route in db.scalars(select(Route).where(Route.channel_id==ch.id,Route.enabled==True).order_by(Route.created_at,Route.id)).all():
        try:count+=collect_route(db,ch,s,route)
        except HTTPException:
            blocked.append(route.id);route.last_status='authority_blocked';cancel_pending(db,route)
        route.last_checked_at=now()
    db.commit();return {'prepared':count,'blocked_routes':blocked,'dispatched':0}


def process_notifications(session_factory,*,max_routes=10,max_sends=1):
    """Bounded fair maintenance in the existing worker; returns local counters.

    Crash before admission leaves one durable pending receipt. Crash after the
    admission commit leaves started/uncertain and is never automatically replayed.
    Independent workers serialize through the existing scope/channel locks.
    """
    with session_factory() as db:
        ids=db.scalars(select(Route.id).where(Route.enabled==True)
            .order_by(Route.last_checked_at.asc().nullsfirst(),Route.created_at,Route.id)
            .limit(max(1,min(max_routes,20)))).all()
    prepared=sent=blocked=0
    for rid in ids:
        with session_factory() as db:
            route=db.get(Route,rid)
            if not route:continue
            ch=db.get(Channel,route.channel_id);s=db.get(Chat,ch.session_id) if ch else None
            if not s:continue
            # Same ordering as owner operations, to avoid lock inversions.
            channel.workspace_lock(db,s);s=conv.lock(db,s.id);channel.lock(db,ch);db.refresh(route)
            if not route.enabled:continue
            route.last_checked_at=now()
            try:
                prepared+=collect_route(db,ch,s,route)
            except HTTPException:
                route.last_status='authority_blocked';cancel_pending(db,route);db.commit();blocked+=1;continue
            db.commit()
            # One external call per worker tick by default; local collection can
            # still progress for other channels. All rates are enforced at admission.
            if sent>=max(0,min(max_sends,10)) or route.config['mode']!='automatic':continue
            channel.workspace_lock(db,s);s=conv.lock(db,s.id);channel.lock(db,ch);db.refresh(route)
            pending=db.scalars(route_messages(route).where(Message.state=='pending').order_by(Message.created_at,Message.id).limit(100)).all()
            for message in pending:
                if transport.aware(message.expires_at)<=now():
                    message.state='expired';message.finished_at=now();continue
                try:
                    result=channel.dispatch_message(db,ch,s,message,automatic=True)
                    if not result.get('replayed'):sent+=1
                except HTTPException as exc:
                    # Rates and an unresolved earlier send are temporary blocks;
                    # stale authority/source is cancelled instead of retrying it.
                    if exc.status_code==429 or exc.detail=='Previous external operation unresolved':
                        route.last_status='rate_limited' if exc.status_code==429 else 'unresolved_send'
                    else:
                        message.state='cancelled';message.finished_at=now();route.last_status='authority_blocked'
                    blocked+=1
                break
            db.commit()
    return {'prepared':prepared,'admitted':sent,'blocked':blocked}
