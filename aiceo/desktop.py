"""Bounded owner-reviewed desktop contracts. No host desktop or arbitrary application access."""
import base64,binascii,hashlib,re,struct,os,zlib
from .execution_protocol import ExecutionDenied,digest,configured

APP='offline_notes'
TOOL='desktop.run'
WIDTH,HEIGHT=640,360
KEYS=('BackSpace','Delete','Left','Right','Home','End','Return','Tab')
TOOL_META={TOOL:{'version':'1.0.0','risk':'execute','description':'Owner-approved offline notes desktop action batch; dedicated Computer Use session only','schema':{'type':'object','properties':{'actions':{'type':'array','minItems':1,'maxItems':12}},'required':['actions'],'additionalProperties':False}}}

def image_config():
    image=os.getenv('AI_CEO_DESKTOP_IMAGE','')
    if os.getenv('AI_CEO_DESKTOP_EXPERIMENTAL')!='1' or not configured() or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9./:_-]{0,239}@sha256:[0-9a-f]{64}',image):return None
    return image

def actions_valid(actions):
    if not isinstance(actions,list) or not 1<=len(actions)<=12:raise ExecutionDenied('Invalid desktop action count')
    for a in actions:
        if not isinstance(a,dict):raise ExecutionDenied('Invalid action')
        kind=a.get('kind')
        if kind=='observe' and set(a)=={'kind'}:continue
        if kind=='click' and set(a)=={'kind','x','y'} and type(a['x']) is int and type(a['y']) is int and 0<=a['x']<WIDTH and 0<=a['y']<HEIGHT:continue
        if kind=='type' and set(a)=={'kind','text'} and isinstance(a['text'],str) and re.fullmatch(r'[a-zA-Z0-9 .,-]{1,48}',a['text']):continue
        if kind=='key' and set(a)=={'kind','key'} and a['key'] in KEYS:continue
        raise ExecutionDenied('Unsupported or invalid desktop action')
    if actions[0]!={'kind':'observe'}:raise ExecutionDenied('First action must observe the initial screen')
    if sum(len(a.get('text','')) for a in actions)>160:raise ExecutionDenied('Desktop input limit exceeded')
    return actions

def validate_desktop_spec(spec):
    if set(spec)!={'operation','application','actions','expected_image'} or spec['application']!=APP or not isinstance(spec['expected_image'],str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9./:_-]{0,239}@sha256:[0-9a-f]{64}',spec['expected_image']):raise ExecutionDenied('Invalid desktop specification')
    actions_valid(spec['actions']);return spec

def screen_bytes(value):
    if not isinstance(value,str) or len(value)>5200:raise ExecutionDenied('Screenshot size invalid')
    try:raw=base64.b64decode(value,validate=True)
    except (ValueError,binascii.Error):raise ExecutionDenied('Invalid screenshot encoding') from None
    if len(raw)<45 or raw[:8]!=b'\x89PNG\r\n\x1a\n' or raw[8:16]!=b'\x00\x00\x00\rIHDR' or struct.unpack('>II',raw[16:24])!=(320,180) or raw[-12:]!=b'\x00\x00\x00\x00IEND\xaeB`\x82':raise ExecutionDenied('Invalid screenshot format')
    # Accept only the small grayscale/indexed PNG subset emitted by the fixed runtime.
    # Validate chunk boundaries, CRCs, raster size and bounded decompression before display.
    try:
        i=8;chunks=[];compressed=[];palette=None;header=None
        while i<len(raw):
            if i+12>len(raw):raise ValueError()
            n=struct.unpack('>I',raw[i:i+4])[0];kind=raw[i+4:i+8];end=i+12+n
            if end>len(raw) or kind not in (b'IHDR',b'PLTE',b'IDAT',b'IEND'):raise ValueError()
            body=raw[i+8:i+8+n]
            if zlib.crc32(kind+body)!=struct.unpack('>I',raw[i+8+n:end])[0]:raise ValueError()
            if kind==b'IHDR':
                if chunks or n!=13:raise ValueError()
                header=struct.unpack('>IIBBBBB',body)
                w,h,bits,color,compression,filt,interlace=header
                if (w,h)!=(320,180) or bits not in (1,2,4,8) or color not in (0,3) or (compression,filt,interlace)!=(0,0,0):raise ValueError()
            elif kind==b'PLTE':
                if chunks!=[b'IHDR'] or header[3]!=3 or n%3 or not 1<=n//3<=2**header[2]:raise ValueError()
                palette=body
            elif kind==b'IDAT':
                if not chunks or chunks[-1] not in (b'IHDR',b'PLTE',b'IDAT') or (header[3]==3 and palette is None):raise ValueError()
                compressed.append(body)
            elif n!=0 or not compressed or end!=len(raw):raise ValueError()
            chunks.append(kind);i=end
        if chunks[-1]!=b'IEND':raise ValueError()
        stride=(320*header[2]+7)//8+1;expected=stride*180
        dec=zlib.decompressobj();pixels=dec.decompress(b''.join(compressed),expected+1)
        if len(pixels)!=expected or not dec.eof or dec.unused_data or dec.unconsumed_tail or any(pixels[i]>4 for i in range(0,expected,stride)):raise ValueError()
    except (ValueError,TypeError,IndexError,struct.error,zlib.error):raise ExecutionDenied('Invalid bounded screenshot raster') from None
    return raw

def observation(env,spec):
    if env.state!='finished' or not env.receipt or env.receipt_sha256!=digest(env.receipt) or env.spec_sha256!=digest(spec):raise ExecutionDenied('Desktop receipt unavailable or altered')
    r=env.receipt.get('result',{})
    if r.get('status')!='PASS' or r.get('exit_code')!=0 or r.get('cleanup_verified') is not True or r.get('output_truncated') or r.get('image')!=spec['expected_image']:raise ExecutionDenied('Desktop execution not successful')
    try:
        from .external_transport import strict_json
        data=strict_json(r['stdout'].encode('utf-8'))
        if set(data)!={'application','viewport','steps','initial_png','final_png','text'} or data['application']!=APP or data['viewport']!=[WIDTH,HEIGHT] or not isinstance(data['text'],str) or len(data['text'])>160:raise ValueError()
        first=hashlib.sha256(screen_bytes(data['initial_png'])).hexdigest();last=hashlib.sha256(screen_bytes(data['final_png'])).hexdigest()
        steps=data['steps'];prior=first
        if not isinstance(steps,list) or len(steps)!=len(spec['actions']):raise ValueError()
        for i,(step,action) in enumerate(zip(steps,spec['actions'])):
            if set(step)!={'index','kind','before','after'} or type(step['index']) is not int or step['index']!=i or step['kind']!=action['kind'] or step['before']!=prior or not isinstance(step['after'],str) or not re.fullmatch('[0-9a-f]{64}',step['after']):raise ValueError()
            prior=step['after']
        if steps[0]['before']!=steps[0]['after'] or prior!=last:raise ValueError()
    except (KeyError,ValueError,TypeError,AttributeError,RecursionError) as exc:raise ExecutionDenied('Invalid screen observation') from exc
    return {**data,'initial_sha256':first,'final_sha256':last,'classification':'LOCAL_ONLY','untrusted':True,'environment_execution_id':env.id,'fixture_or_runtime_receipt_only':True}
