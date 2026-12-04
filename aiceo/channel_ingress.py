"""Optional provider-authenticated, bounded text ingress into canonical channel receipts.

These endpoints authenticate transport and an exact account/contact scope. They never
grant owner authority, start an inference, or send an answer to an external contact.
"""
import hashlib
import hmac
import logging
import os
import re
import time
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import channel_transport as transport
from .external_transport import strict_json
from .models import ChannelMessage, MessageChannel, now
from .security import get_db
from .workflows import canonical_hash

router = APIRouter(prefix='/api/channels')
MAX_EVENTS = 20
METHODS = {'telegram': 'telegram_secret_header', 'slack': 'slack_hmac_sha256',
           'whatsapp': 'meta_hmac_sha256', 'discord': 'discord_ed25519'}
COMMON = {'contract_hash', 'version', 'verify_env', 'expires_at'}
EXTRA = {'telegram': {'bot_id'}, 'slack': {'app_id', 'team_id'},
         'whatsapp': {'waba_id', 'phone_number_id', 'challenge_env'},
         'discord': {'application_id', 'guild_id'}}
OPT_OUT = frozenset({'stop', 'unsubscribe', '/stop'})


class _WebhookLogFilter(logging.Filter):
    """Meta's required GET challenge credential must not enter local URL logs."""
    pattern = re.compile(r'(?i)(hub(?:\.|%2e)verify_token=)[^&\s"\']+')

    def filter(self, record):
        original = record.getMessage()
        redacted = self.pattern.sub(r'\1[redacted]', original)
        if redacted != original:
            record.msg, record.args = redacted, ()
        return True


_webhook_log_filter = _WebhookLogFilter()
for _logger in ('uvicorn.access', 'httpx'):
    logging.getLogger(_logger).addFilter(_webhook_log_filter)


def _matches(pattern, value):
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def _secret(ref):
    if not isinstance(ref, str) or not transport.SECRET.fullmatch(ref):
        raise ValueError('Invalid ingress key reference')
    value = os.getenv(ref, '')
    if not 32 <= len(value) <= 2048 or not value.isascii() or any(ord(c) < 33 or ord(c) > 126 for c in value):
        raise ValueError('Invalid ingress key')
    return value


def configuration(ch):
    """Return an immutable config fingerprint and private keys; never expose keys."""
    _, channel_secrets = transport.binding(ch, network=False)
    kind, contract = ch.contract['kind'], ch.contract
    if kind not in EXTRA:
        transport.fail(409, 'Native inbound adapter is not configured for this channel kind')
    try:
        raw = os.getenv('AI_CEO_CHANNEL_INGRESS_BINDINGS', '{}')
        if len(raw) > 131072:
            raise ValueError()
        cfg = strict_json(raw)[ch.id]
        if not isinstance(cfg, dict) or set(cfg) != COMMON | EXTRA[kind]:
            raise ValueError()
        if cfg['contract_hash'] != ch.contract_hash or not _matches(r'[A-Za-z0-9._:-]{8,100}', cfg['version']):
            raise ValueError()
        expiry = datetime.fromisoformat(cfg['expires_at'])
        if expiry.tzinfo is None or expiry <= now():
            raise ValueError()
        secrets = {'verify_env': _secret(cfg['verify_env'])}
        if kind == 'telegram':
            if not _matches(r'[0-9]{1,20}', cfg['bot_id']) or contract['sender'] != cfg['bot_id']:
                raise ValueError()
            if not _matches(r'[0-9]{1,20}', contract['peer']) or not _matches(r'-?[0-9]{1,20}', contract['thread']):
                raise ValueError()
            if not _matches(r'[A-Za-z0-9_-]{32,256}', secrets['verify_env']):
                raise ValueError()
            if contract['adapter'] == 'native' and channel_secrets['send_env'].split(':')[0] != cfg['bot_id']:
                raise ValueError()
        elif kind == 'slack':
            if not _matches(r'A[A-Z0-9]{2,30}', cfg['app_id']) or not _matches(r'T[A-Z0-9]{2,30}', cfg['team_id']):
                raise ValueError()
            if contract['sender'] != cfg['app_id'] or not _matches(r'[UW][A-Z0-9]{2,30}', contract['peer']) or not _matches(r'[CDG][A-Z0-9]{2,30}', contract['thread']):
                raise ValueError()
        elif kind == 'whatsapp':
            if not all(_matches(r'[0-9]{5,30}', cfg[k]) for k in ('waba_id', 'phone_number_id')):
                raise ValueError()
            if contract['sender'] != cfg['phone_number_id'] or not _matches(r'[0-9]{7,15}', contract['peer']) or contract['thread'] != contract['peer']:
                raise ValueError()
            if contract['adapter'] == 'native' and contract['endpoint'].rsplit('/', 2)[-2] != cfg['phone_number_id']:
                raise ValueError()
            secrets['challenge_env'] = _secret(cfg['challenge_env'])
        else:
            if not all(_matches(r'[0-9]{5,30}', cfg[k]) for k in ('application_id', 'guild_id')):
                raise ValueError()
            if contract['sender'] != cfg['application_id'] or not all(_matches(r'[0-9]{5,30}', contract[k]) for k in ('peer', 'thread')):
                raise ValueError()
            if not _matches(r'[a-fA-F0-9]{64}', secrets['verify_env']):
                raise ValueError()
        values = list(secrets.values()) + list(channel_secrets.values())
        if len(set(values)) != len(values):
            raise ValueError()
        cfg_hash = canonical_hash(cfg)
        proofs = {k: hmac.new(v.encode(), ('AI-CEO ingress ' + ch.id + ' ' + cfg_hash + ' ' + k).encode(), hashlib.sha256).hexdigest() for k, v in secrets.items()}
        return canonical_hash({'config': cfg_hash, 'proofs': proofs}), cfg, secrets
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError, UnicodeError):
        transport.fail(409, 'Operator native ingress binding unavailable')


def summary(ch):
    """Owner-visible availability only; private provider setup never enters the UI."""
    kind = ch.contract.get('kind')
    supported, configured = kind in METHODS, False
    if supported:
        try:
            configuration(ch)
            if kind == 'discord':
                from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
            configured = True
        except (HTTPException, ImportError):
            pass
    return {'supported': supported, 'configured': configured,
            'authentication': METHODS.get(kind),
            'identity_assurance': 'provider_authenticated' if configured else None}


def revalidate(ch, authentication):
    """Called under the canonical channel lock before persisting an authenticated event."""
    fingerprint, _, secrets = configuration(ch)
    kind = ch.contract['kind']
    if (authentication.get('identity_assurance') != 'provider_authenticated'
            or authentication.get('provider') != kind
            or authentication.get('authentication_method') != METHODS.get(kind)
            or authentication.get('ingress_binding_hash') != fingerprint
            or type(authentication.get('signed_at')) is not int
            or abs(time.time() - authentication['signed_at']) > 300):
        transport.fail(401, 'Native callback authentication changed or expired')
    return secrets


def validate_source(ch, payload):
    """Ingress rotation/revocation invalidates previously reviewed external context."""
    if payload.get('identity_assurance') != 'provider_authenticated':
        return
    fingerprint, _, _ = configuration(ch)
    if (payload.get('ingress_binding_hash') != fingerprint
            or payload.get('provider') != ch.contract['kind']
            or payload.get('authentication_method') != METHODS.get(ch.contract['kind'])):
        transport.fail(409, 'Native inbound source authority changed')


def _header(headers, name):
    values = headers.getlist(name) if hasattr(headers, 'getlist') else [headers.get(name, '')]
    if len(values) != 1 or not isinstance(values[0], str):
        transport.fail(401, 'Invalid native callback authentication')
    return values[0]


def _timestamp(value):
    if not _matches(r'[0-9]{1,10}', value) or abs(time.time() - int(value)) > 300:
        transport.fail(401, 'Native callback timestamp outside allowed window')
    return int(value)


def authenticate(ch, headers, raw):
    """Authenticate the exact received bytes before JSON parsing."""
    fingerprint, cfg, secrets = configuration(ch)
    key, kind = secrets['verify_env'], ch.contract['kind']
    signed_at = int(time.time())
    if kind == 'telegram':
        candidate = _header(headers, 'x-telegram-bot-api-secret-token')
        if not hmac.compare_digest(candidate.encode(), key.encode()):
            transport.fail(401, 'Invalid Telegram webhook secret')
    elif kind == 'slack':
        timestamp = _header(headers, 'x-slack-request-timestamp')
        signed_at = _timestamp(timestamp)
        expected = 'v0=' + hmac.new(key.encode(), b'v0:' + timestamp.encode() + b':' + raw, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(_header(headers, 'x-slack-signature').encode(), expected.encode()):
            transport.fail(401, 'Invalid Slack callback signature')
    elif kind == 'whatsapp':
        expected = 'sha256=' + hmac.new(key.encode(), raw, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(_header(headers, 'x-hub-signature-256').encode(), expected.encode()):
            transport.fail(401, 'Invalid Meta callback signature')
    else:
        timestamp = _header(headers, 'x-signature-timestamp')
        signed_at = _timestamp(timestamp)
        signature = _header(headers, 'x-signature-ed25519')
        if not _matches(r'[a-fA-F0-9]{128}', signature):
            transport.fail(401, 'Invalid Discord callback signature')
        try:
            from cryptography.exceptions import InvalidSignature
            from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        except ImportError:
            transport.fail(503, 'Discord ingress requires the optional channel cryptography dependency')
        try:
            Ed25519PublicKey.from_public_bytes(bytes.fromhex(key)).verify(bytes.fromhex(signature), timestamp.encode() + raw)
        except (InvalidSignature, ValueError):
            transport.fail(401, 'Invalid Discord callback signature')
    return cfg, secrets, {'identity_assurance': 'provider_authenticated', 'provider': kind,
                          'authentication_method': METHODS[kind], 'ingress_binding_hash': fingerprint,
                          'signed_at': signed_at, 'request_sha256': hashlib.sha256(raw).hexdigest()}


def _obj(value):
    if not isinstance(value, dict):
        transport.fail(422, 'Malformed native event object')
    return value


def _array(value, maximum=MAX_EVENTS):
    if not isinstance(value, list) or not 1 <= len(value) <= maximum:
        transport.fail(422, 'Invalid native event batch size')
    return value


def _native_id(value):
    if type(value) not in (str, int) or not _matches(r'[!-~]{1,256}', str(value)):
        transport.fail(422, 'Missing native event identifier')
    return str(value)


def _record(ch, identifier, text=None, delivery=None):
    contract = ch.contract
    payload = {'sender': contract['peer'], 'recipient': contract['sender'], 'thread': contract['thread']}
    if delivery:
        payload.update(kind='delivery', provider_message_id=delivery['id'], delivery_state=delivery['status'])
    else:
        transport.safe_text(text)
        payload['kind'] = 'opt_out' if text.strip().lower() in OPT_OUT else 'message'
        if payload['kind'] == 'message':
            payload['text'] = text
    event = 'native:' + contract['kind'] + ':' + hashlib.sha256(identifier.encode()).hexdigest()
    digest = canonical_hash({'provider': contract['kind'], 'native_id': identifier, 'payload': payload})
    return {'event': event, 'digest': digest, 'payload': payload}


def decode(ch, cfg, data):
    """Return fully validated events and any protocol-only challenge response."""
    data = _obj(data)
    kind, contract = ch.contract['kind'], ch.contract
    if kind == 'telegram':
        identifier = _native_id(data.get('update_id'))
        if type(data.get('update_id')) is not int or data['update_id'] < 0:
            transport.fail(422, 'Invalid Telegram update ID')
        if 'message' not in data:
            return [], None
        message = _obj(data['message'])
        user, chat = _obj(message.get('from')), _obj(message.get('chat'))
        if str(user.get('id')) != contract['peer'] or str(chat.get('id')) != contract['thread']:
            transport.fail(403, 'Telegram account or chat scope mismatch')
        if user.get('is_bot') is not False or any(k in message for k in ('sender_chat', 'forward_origin', 'message_thread_id')):
            transport.fail(422, 'Unsupported Telegram sender or topic')
        if 'text' not in message:
            return [], None
        return [_record(ch, identifier, message['text'])], None
    if kind == 'slack':
        if data.get('type') == 'url_verification':
            challenge = data.get('challenge')
            if not _matches(r'[A-Za-z0-9_-]{1,256}', challenge):
                transport.fail(422, 'Invalid Slack verification challenge')
            return [], {'challenge': challenge}
        if data.get('type') != 'event_callback':
            return [], None
        if data.get('api_app_id') != cfg['app_id'] or data.get('team_id') != cfg['team_id']:
            transport.fail(403, 'Slack application or workspace scope mismatch')
        event = _obj(data.get('event'))
        if event.get('type') != 'message' or event.get('subtype') or event.get('bot_id') or event.get('app_id'):
            return [], None
        if event.get('channel') != contract['thread'] or event.get('user') != contract['peer']:
            transport.fail(403, 'Slack contact or channel scope mismatch')
        if event.get('thread_ts') and event.get('thread_ts') != event.get('ts'):
            transport.fail(422, 'Slack nested threads are outside this channel binding')
        return [_record(ch, _native_id(data.get('event_id')), event.get('text'))], None
    if kind == 'discord':
        if data.get('application_id') != cfg['application_id']:
            transport.fail(403, 'Discord application scope mismatch')
        if data.get('type') == 1:
            return [], {'type': 1}
        if data.get('type') != 2:
            transport.fail(422, 'Only the configured Discord text command is supported')
        member = _obj(data.get('member'))
        user = _obj(member.get('user'))
        if data.get('guild_id') != cfg['guild_id'] or data.get('channel_id') != contract['thread'] or user.get('id') != contract['peer'] or user.get('bot', False) is not False:
            transport.fail(403, 'Discord guild, channel or contact scope mismatch')
        command = _obj(data.get('data'))
        options = _array(command.get('options'), 1)
        option = _obj(options[0])
        if command.get('type') != 1 or command.get('name') != 'aiceo' or set(option) != {'name', 'type', 'value'} or option.get('name') != 'text' or option.get('type') != 3:
            transport.fail(422, 'Expected the aiceo command with one text argument')
        event = _record(ch, _native_id(data.get('id')), option['value'])
        wording = 'Your contact has opted out.' if event['payload']['kind'] == 'opt_out' else 'Received for owner review.'
        return [event], {'type': 4, 'data': {'content': wording, 'flags': 64, 'allowed_mentions': {'parse': []}}}
    if data.get('object') != 'whatsapp_business_account':
        transport.fail(422, 'Unsupported Meta webhook object')
    records = []
    for entry in _array(data.get('entry')):
        entry = _obj(entry)
        if entry.get('id') != cfg['waba_id']:
            transport.fail(403, 'WhatsApp business account scope mismatch')
        for change in _array(entry.get('changes')):
            change = _obj(change)
            if change.get('field') != 'messages':
                continue
            value = _obj(change.get('value'))
            metadata = _obj(value.get('metadata'))
            if value.get('messaging_product') != 'whatsapp' or metadata.get('phone_number_id') != cfg['phone_number_id']:
                transport.fail(403, 'WhatsApp phone scope mismatch')
            for message in _array(value['messages']) if 'messages' in value else []:
                message = _obj(message)
                if message.get('from') != contract['peer']:
                    transport.fail(403, 'WhatsApp contact scope mismatch')
                if message.get('type') != 'text':
                    continue
                records.append(_record(ch, 'message:' + _native_id(message.get('id')), _obj(message.get('text')).get('body')))
            for status in _array(value['statuses']) if 'statuses' in value else []:
                status = _obj(status)
                if status.get('recipient_id') != contract['peer']:
                    transport.fail(403, 'WhatsApp status recipient mismatch')
                state = status.get('status')
                if state == 'sent':
                    continue
                if state not in ('delivered', 'read', 'failed'):
                    transport.fail(422, 'Unsupported WhatsApp delivery status')
                native_id = _native_id(status.get('id'))
                records.append(_record(ch, 'status:' + native_id + ':' + state, delivery={'id': native_id, 'status': state}))
            if len(records) > MAX_EVENTS:
                transport.fail(413, 'Native callback has too many events')
    return records, None


@router.get('/{cid}/native-callback')
def challenge(cid: str, request: Request, db: Session = Depends(get_db)):
    ch = db.get(MessageChannel, cid)
    if not ch or ch.contract['kind'] != 'whatsapp':
        transport.fail(404, 'Native verification unavailable')
    _, _, secrets = configuration(ch)
    query = request.query_params
    if set(query) != {'hub.mode', 'hub.verify_token', 'hub.challenge'} or any(len(query.getlist(k)) != 1 for k in query):
        transport.fail(403, 'Invalid Meta verification request')
    token = query.get('hub.verify_token', '')
    if query['hub.mode'] != 'subscribe' or not hmac.compare_digest(token.encode(), secrets['challenge_env'].encode()) or not _matches(r'[0-9]{1,128}', query['hub.challenge']):
        transport.fail(403, 'Invalid Meta verification request')
    return Response(query['hub.challenge'], media_type='text/plain')


@router.post('/{cid}/native-callback')
async def native_callback(cid: str, request: Request, db: Session = Depends(get_db)):
    from . import channel_api as api
    ch = db.get(MessageChannel, cid)
    if not ch:
        transport.fail(404, 'Native callback unavailable')
    if request.headers.get('content-type', '').split(';')[0].lower().strip() != 'application/json':
        transport.fail(415, 'Native callbacks require JSON')
    raw = bytearray()
    async for part in request.stream():
        if len(raw) + len(part) > transport.MAX_BODY:
            transport.fail(413, 'Native callback too large')
        raw.extend(part)
    raw = bytes(raw)
    cfg, secrets, authentication = authenticate(ch, request.headers, raw)
    try:
        data = strict_json(raw)
    except (ValueError, TypeError, UnicodeError, RecursionError):
        transport.fail(422, 'Malformed native callback JSON')
    events, response = decode(ch, cfg, data)
    # Resolve every scope and delivery reference before committing the first event.
    for event in events:
        payload = event['payload']
        transport.no_secret(payload, secrets)
        if payload['kind'] == 'delivery':
            digest = hashlib.sha256(payload['provider_message_id'].encode()).hexdigest()
            rows = db.scalars(select(ChannelMessage).where(ChannelMessage.channel_id == ch.id,
                ChannelMessage.direction == 'outbound', ChannelMessage.state == 'accepted',
                ChannelMessage.result['message_id_sha256'].as_string() == digest).limit(2)).all()
            if len(rows) != 1:
                transport.fail(409, 'Native delivery status has no unique accepted send')
            payload['operation_id'] = rows[0].id
        event['incoming'] = api.Incoming.model_validate(payload)
    results = [api.accept_incoming(db, ch, event['incoming'], event['event'], event['digest'], authentication) for event in events]
    if response is not None:
        return response
    return {'accepted': True, 'events': results, 'ignored': not bool(results)}
