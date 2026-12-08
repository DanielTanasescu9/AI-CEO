"""Scoped messaging transport. Inbound provider authentication is delegated to an operator relay."""
import hashlib,hmac,os,re,json,logging
from datetime import datetime
from urllib.parse import urlsplit
from .application_integrations import aware,fail,KEY_RE
from .external_transport import resolve,exchange,strict_json,ExternalDenied
from .workflows import canonical_hash
from .models import now

CHANNELS=('email','telegram','discord','slack','whatsapp')
MAX_BODY=16000
SECRET=re.compile(r'^AI_CEO_APP_SECRET_CHANNEL_[A-Z0-9_]{1,65}$')
IDENT=re.compile(r'^[A-Za-z0-9@._:+-]{1,254}$')
def hosts():return frozenset(x.strip().lower() for x in os.getenv('AI_CEO_CHANNEL_ALLOWED_HOSTS','').split(',') if x.strip())
def loopback():return os.getenv('AI_CEO_CHANNEL_ALLOW_LOOPBACK')=='1'
def safe_text(value):
    try:
        valid=isinstance(value,str) and value.strip() and len(value)<=1800 and len(value.encode('utf-8'))<=7200 and not any(ord(c)<32 and c not in '\n\t' for c in value)
    except UnicodeError:valid=False
    if not valid:fail(422,'Invalid or oversized channel text')
    return value

def check_contract(c, *, network=True):
    k=c['kind'];mode=c['adapter'];endpoint=c['endpoint'];peer=c['peer'];thread=c['thread'];sender=c['sender']
    if k not in CHANNELS or mode not in ('relay','native') or not all(IDENT.fullmatch(x) for x in (peer,thread,sender)):fail(422,'Invalid channel identity')
    if k=='email' and (not re.fullmatch(r'[A-Za-z0-9._+\-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}',peer) or not re.fullmatch(r'[A-Za-z0-9._+\-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}',sender)):fail(422,'Email requires simple mailbox addresses')
    if mode=='native':
        if k=='email':fail(422,'Email requires an operator mail relay')
        exact={'telegram':'https://api.telegram.org','slack':'https://slack.com/api/chat.postMessage','discord':f'https://discord.com/api/v10/channels/{thread}/messages'}
        if k in exact and endpoint!=exact[k]:fail(422,'Native endpoint must match the fixed provider contract')
        if k=='whatsapp' and not re.fullmatch(r'https://graph.facebook.com/v[0-9]{1,3}\.0/[0-9]{5,30}/messages',endpoint):fail(422,'Invalid WhatsApp Graph endpoint')
        if k=='telegram' and not re.fullmatch(r'-?[0-9]{1,20}',thread):fail(422,'Telegram requires a numeric chat ID')
        if k=='discord' and not re.fullmatch(r'[0-9]{5,30}',thread):fail(422,'Discord requires a numeric channel ID')
        if k=='slack' and not re.fullmatch(r'[CDG][A-Z0-9]{2,30}',thread):fail(422,'Slack requires a channel ID')
        if k=='whatsapp' and (not re.fullmatch(r'[0-9]{7,15}',peer) or thread!=peer):fail(422,'WhatsApp requires a numeric recipient and matching thread')
    if network:
        try:resolve(endpoint,hosts(),loopback())
        except ExternalDenied:fail(422,'Channel endpoint denied by network policy')

def binding(ch, *, network=True):
    if ch.contract_hash!=canonical_hash(ch.contract):fail(409,'Channel contract integrity mismatch')
    check_contract(ch.contract, network=network)
    try:
        b=strict_json(os.getenv('AI_CEO_CHANNEL_BINDINGS','{}'))[ch.id]
        if set(b)!={'contract_hash','version','send_env','callback_env','expires_at'} or b['contract_hash']!=ch.contract_hash or not KEY_RE.fullmatch(b['version']):raise ValueError()
        expiry=datetime.fromisoformat(b['expires_at'])
        if expiry.tzinfo is None or expiry<=now():raise ValueError()
        secrets={}
        for key in ('send_env','callback_env'):
            if not SECRET.fullmatch(b[key]):raise ValueError()
            v=os.getenv(b[key],'')
            if not 16<=len(v)<=2048 or not v.isascii() or any(ord(c)<33 or ord(c)>126 for c in v):raise ValueError()
            secrets[key]=v
        if secrets['send_env']==secrets['callback_env']:raise ValueError()
        if ch.contract['adapter']=='native' and ch.contract['kind']=='telegram' and not re.fullmatch(r'[0-9]{5,20}:[A-Za-z0-9_-]{20,100}',secrets['send_env']):raise ValueError()
        bh=canonical_hash(b);proofs={k:hmac.new(v.encode(),f'AI-CEO channel {ch.id} {bh} {k}'.encode(),hashlib.sha256).hexdigest() for k,v in secrets.items()}
        return canonical_hash({'binding':bh,'proofs':proofs}),secrets
    except (ValueError,TypeError,KeyError,AttributeError,RecursionError):fail(409,'Operator channel binding unavailable')

def no_secret(value,secrets):
    # Include the optional ingress keys and other explicitly configured channel
    # credentials. Exact-value checks are a guardrail, not comprehensive DLP.
    known=set(secrets.values())|{v for k,v in os.environ.items() if SECRET.fullmatch(k) and len(v)>=16}
    pending=[value]
    while pending:
        item=pending.pop()
        if isinstance(item,str) and any(v in item for v in known):fail(422,'Channel credentials cannot appear in messages')
        if isinstance(item,dict):pending.extend(item.keys());pending.extend(item.values())
        elif isinstance(item,list):pending.extend(item)

def request_contract(c,text,secret,operation_id):
    h={'Accept':'application/json','Idempotency-Key':operation_id,'Authorization':'Bearer '+secret};url=c['endpoint'];k=c['kind']
    if c['adapter']=='relay':return url,h,{'operation_id':operation_id,'channel':k,'sender':c['sender'],'recipient':c['peer'],'thread':c['thread'],'text':text}
    if k=='telegram':
        url+= '/bot'+secret+'/sendMessage';h.pop('Authorization');return url,h,{'chat_id':c['thread'],'text':text,'link_preview_options':{'is_disabled':True}}
    if k=='slack':return url,h,{'channel':c['thread'],'text':text,'mrkdwn':False,'unfurl_links':False,'unfurl_media':False}
    if k=='discord':
        h['Authorization']='Bot '+secret;return url,h,{'content':text,'allowed_mentions':{'parse':[]}}
    return url,h,{'messaging_product':'whatsapp','recipient_type':'individual','to':c['peer'],'type':'text','text':{'preview_url':False,'body':text}}

def ack(c,data,operation_id):
    if not isinstance(data,dict):raise ExternalDenied('Invalid provider acknowledgement')
    k=c['kind']
    if c['adapter']=='relay':
        if data.get('accepted') is not True or data.get('operation_id')!=operation_id:raise ExternalDenied('Relay acknowledgement mismatch')
        id=data.get('message_id')
    elif k=='telegram':
        r=data.get('result',{});chat=r.get('chat',{}) if isinstance(r,dict) else {}
        if data.get('ok') is not True or str(chat.get('id'))!=c['thread']:raise ExternalDenied('Telegram acknowledgement mismatch')
        id=r.get('message_id')
    elif k=='slack':
        if data.get('ok') is not True or data.get('channel')!=c['thread']:raise ExternalDenied('Slack acknowledgement mismatch')
        id=data.get('ts')
    elif k=='discord':
        if data.get('channel_id')!=c['thread']:raise ExternalDenied('Discord acknowledgement mismatch')
        id=data.get('id')
    else:
        messages=data.get('messages',[]);contacts=data.get('contacts',[])
        if data.get('messaging_product')!='whatsapp' or len(messages)!=1 or len(contacts)!=1 or contacts[0].get('wa_id')!=c['peer']:raise ExternalDenied('WhatsApp acknowledgement mismatch')
        id=messages[0].get('id')
    if type(id) not in (str,int) or not 1<=len(str(id))<=256:raise ExternalDenied('Missing acknowledgement ID')
    return hashlib.sha256(str(id).encode()).hexdigest()

class _TelegramLogFilter(logging.Filter):
    """HTTPX INFO includes the request URL; redact bot credential path before formatting."""
    pattern=re.compile(r"/bot[0-9]{5,20}(?::|%3[aA])[A-Za-z0-9_-]{20,100}/sendMessage")
    def filter(self,record):
        message=record.getMessage()
        redacted=self.pattern.sub("/bot[redacted]/sendMessage",message)
        if redacted!=message:record.msg=redacted;record.args=()
        return True

_telegram_filter=_TelegramLogFilter()

def deliver(ch,text,secrets,operation_id):
    url,headers,payload=request_contract(ch.contract,text,secrets['send_env'],operation_id)
    if ch.contract['adapter']=='native' and ch.contract['kind']=='telegram':logging.getLogger('httpx').addFilter(_telegram_filter)
    raw,h=exchange(url,hosts(),allow_private=loopback(),headers=headers,payload=payload,max_bytes=MAX_BODY,timeout=8)
    if h.get('content-type','').split(';')[0].strip().lower()!='application/json':raise ExternalDenied('Expected JSON acknowledgement')
    if any(v.encode() in raw for v in secrets.values()):raise ExternalDenied('Credential reflection denied')
    data=strict_json(raw);no_secret(data,secrets)
    return {'response_sha256':hashlib.sha256(raw).hexdigest(),'message_id_sha256':ack(ch.contract,data,operation_id),'provider_accepted':True,'delivery_verified':False}
