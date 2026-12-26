"""Bounded local document parsing and version metadata. No network or execution."""
import base64, binascii, csv, hashlib, io, json, re, zipfile
from pathlib import PurePosixPath
from xml.etree import ElementTree as ET
from datetime import datetime, timezone
from fastapi import HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select, update, func
from .models import KnowledgeSourceVersion as Version, KnowledgeDocument as Document, KnowledgeChunk, Project, uid
from .workflows import canonical_hash
from .knowledge import sha, create_document, active, INJECTION, chunk_text
from .services import within

MAX_BYTES=250_000
MAX_TEXT=60_000
FORMATS={'.txt':'text','.md':'markdown','.csv':'csv','.json':'json','.docx':'docx'}

class Ingest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    project_id:str
    filename:str=Field(min_length=1,max_length=180)
    content_base64:str=Field(min_length=4,max_length=333336)
    request_key:str=Field(min_length=8,max_length=160)
    classification:str=Field(default='LOCAL_ONLY',pattern=r'^(PUBLIC|CONFIDENTIAL|LOCAL_ONLY)$')
    previous_id:str|None=None
    expires_at:datetime|None=None

def fail(message,status=422):raise HTTPException(status,message)

async def parse_ingest_request(request:Request):
    # Bound the HTTP body before JSON/base64 parsing, not merely the decoded file.
    raw=bytearray()
    async for part in request.stream():
        if len(raw)+len(part)>350_000:fail('Ingestion request exceeds 350 KB',413)
        raw.extend(part)
    try:return Ingest.model_validate_json(raw)
    except ValidationError:fail('Invalid ingestion request fields')


def parse_docx(raw):
    # No extraction, relationships, macros, or external resource resolution.
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        entries=z.infolist(); names=[e.filename for e in entries]
        if len(entries)>100 or len(set(names))!=len(names) or sum(e.file_size for e in entries)>2_000_000:fail('DOCX archive limits exceeded')
        for e in entries:
            p=PurePosixPath(e.filename)
            if p.is_absolute() or '..' in p.parts or '\\' in e.filename or ':' in e.filename or e.flag_bits&1 or (e.external_attr>>16)&0o170000==0o120000:fail('Unsafe DOCX archive member')
            if e.file_size>max(100_000,100*e.compress_size):fail('DOCX expansion limit exceeded')
            if 'vbaproject' in e.filename.lower() or '/embeddings/' in e.filename.lower():fail('Active or embedded DOCX content unsupported')
        if 'word/document.xml' not in names or '[Content_Types].xml' not in names:fail('Invalid DOCX structure')
        xml=z.read('word/document.xml')
        if len(xml)>500_000 or re.search(br'<!\s*(DOCTYPE|ENTITY)',xml,re.I) or b'\x00' in xml:fail('Unsafe DOCX XML')
        root=ET.fromstring(xml.decode('utf-8','strict'))
        ns='{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
        if root.tag!=ns+'document':fail('Invalid DOCX document root')
        return '\n'.join(''.join(t.text or '' for t in p.iter(ns+'t')) for p in root.iter(ns+'p'))

def parse(filename,encoded):
    if '/' in filename or '\\' in filename or ':' in filename or any(ord(c)<32 for c in filename):fail('Filename must be a plain basename')
    fmt=FORMATS.get(PurePosixPath(filename).suffix.lower())
    if not fmt:fail('Supported formats: TXT, MD, CSV, JSON, DOCX',415)
    try:
        raw=base64.b64decode(encoded,validate=True)
        if not raw or len(raw)>MAX_BYTES:fail('Source exceeds byte limit',413)
        if fmt=='docx':body=parse_docx(raw)
        else:body=raw.decode('utf-8-sig','strict')
        if not body.strip() or len(body)>MAX_TEXT or any(ord(c)<32 and c not in '\t\n\r' for c in body):fail('Empty, binary or oversized parsed text')
        if fmt=='csv':
            rows=list(csv.reader(io.StringIO(body),strict=True))
            if not rows or len(rows)>5000 or any(len(r)>100 for r in rows):fail('CSV row/column limit exceeded')
        if fmt=='json':
            def pairs(items):
                out={}
                for k,v in items:
                    if k in out:raise ValueError('Duplicate JSON key')
                    out[k]=v
                return out
            json.loads(body,object_pairs_hook=pairs,parse_constant=lambda _:(_ for _ in ()).throw(ValueError('Invalid constant')))
        return body,fmt,hashlib.sha256(raw).hexdigest(),len(raw)
    except (ValueError,UnicodeError,RecursionError,binascii.Error,csv.Error,zipfile.BadZipFile,ET.ParseError,RuntimeError,NotImplementedError,OverflowError,OSError):fail('Malformed or unsupported document content')

def assertions(body,fmt):
    """Extract explicit triples only, not inferred facts. Exact source line retained."""
    if fmt not in ('csv','markdown','text'):return []
    out=[];offset=0;table=False
    csv_lines={}
    if fmt=='csv':
        reader=csv.reader(io.StringIO(body),strict=True);header=next(reader,[]);last=reader.line_num
        if [p.strip().lower() for p in header]!=['subject','predicate','object']:return []
        for row in reader:
            if reader.line_num==last+1:csv_lines[reader.line_num]=row
            last=reader.line_num
    for n,line in enumerate(body.splitlines(keepends=True),1):
        text=line.rstrip('\r\n')
        if fmt=='csv':
            parts=csv_lines.get(n,[])
        else:
            parts=[p.strip() for p in text.strip().strip('|').split('|')] if '|' in text else []
            if [p.casefold() for p in parts]==['subject','predicate','object']:table=True;parts=[]
            elif len(parts)!=3:table=False;parts=[]
            elif not table:parts=[]
        parts=[p.strip() for p in parts]
        if len(parts)==3 and all(0<len(p)<=160 for p in parts) and not all(re.fullmatch(r'[:\- ]+',p) for p in parts) and [p.lower() for p in parts]!=['subject','predicate','object']:
            out.append(dict(subject=parts[0],predicate=parts[1],object=parts[2],line=n,start=offset,end=offset+len(text),excerpt_sha256=sha(text)))
        offset+=len(line)
        if len(out)>=200:break
    return out

def metadata_digest(v):
    return canonical_hash({'document_id':v.document_id,'workspace_id':v.workspace_id,'project_id':v.project_id,'family_id':v.family_id,'version':v.version,'previous_id':v.previous_id,'request_key':v.request_key,'request_hash':v.request_hash,'metadata':v.metadata_json})

def valid_metadata(db,doc):
    v=db.get(Version,doc.id)
    if v is None:return True # legacy canonical sources
    m=v.metadata_json
    if not isinstance(m,dict) or not {'body_sha256','classification','filename','source_ref','assertions','raw_sha256','format','raw_bytes','parser_version','location_basis'}<=m.keys() or not isinstance(m['assertions'],list):return False
    if m.get('format')=='web_capture':
        from .research import valid_source
        if not valid_source(db,doc,m):return False
    return (v.workspace_id==doc.workspace_id and v.project_id==doc.project_id and v.digest==metadata_digest(v) and m['body_sha256']==doc.source_sha256 and m['classification']==doc.classification and m['filename']==doc.title and m['source_ref']==doc.source_ref)

def metadata_view(db,doc):
    v=db.get(Version,doc.id)
    if v is None:return None
    if not valid_metadata(db,doc):fail('Source metadata integrity mismatch',409)
    return {**v.metadata_json,'family_id':v.family_id,'version':v.version,'previous_id':v.previous_id,'digest':v.digest,'index_state':'indexed' if index_valid(db,doc) else 'stale'}

def lock_project(db,w,p):
    within(db,Project,p,w)
    db.execute(update(Project).where(Project.id==p,Project.workspace_id==w).values(name=Project.name))

def ingest(db,w,payload):
    p=payload.project_id;lock_project(db,w,p)
    body,fmt,raw_hash,size=parse(payload.filename,payload.content_base64)
    expires=payload.expires_at
    if expires and (expires.tzinfo is None or expires<=datetime.now(timezone.utc)):fail('Expiry must be timezone-aware and in the future')
    req=canonical_hash({'filename':payload.filename,'sha256':raw_hash,'classification':payload.classification,'previous_id':payload.previous_id,'expires_at':expires.isoformat() if expires else None})
    old=db.scalar(select(Version).where(Version.workspace_id==w,Version.project_id==p,Version.request_key==payload.request_key))
    if old:
        if old.request_hash!=req:fail('Idempotency key already used for a different source',409)
        doc=db.get(Document,old.document_id)
        if not doc or sha(doc.body)!=doc.source_sha256 or not valid_metadata(db,doc):fail('Stored source integrity mismatch',409)
        return doc,False
    family=uid();number=1
    if payload.previous_id:
        prev=within(db,Document,payload.previous_id,w);pv=db.get(Version,prev.id)
        if prev.project_id!=p or not pv or not valid_metadata(db,prev) or prev.trust_state!='reviewed' or not active(prev):fail('Previous reviewed version unavailable',409)
        if prev.classification!=payload.classification:fail('Correction must preserve classification',409)
        family=pv.family_id;number=pv.version+1
        if number>30 or db.scalar(select(Version.document_id).where(Version.family_id==family,Version.version>=number)):fail('Correction already pending or version limit reached',409)
    if db.scalar(select(func.count()).select_from(Version).where(Version.workspace_id==w,Version.project_id==p))>=250:fail('Versioned source limit reached',409)
    doc=create_document(db,workspace_id=w,project_id=p,title=payload.filename,body=body,source_type='document',source_ref='file:'+payload.filename,classification=payload.classification,expires_at=expires)
    meta={'filename':payload.filename,'format':fmt,'raw_sha256':raw_hash,'raw_bytes':size,'body_sha256':doc.source_sha256,'source_ref':doc.source_ref,'classification':doc.classification,'parser_version':1,'location_basis':'parsed_text_character_offsets_and_lines','assertions':assertions(body,fmt)}
    v=Version(document_id=doc.id,workspace_id=w,project_id=p,family_id=family,version=number,previous_id=payload.previous_id,request_key=payload.request_key,request_hash=req,metadata_json=meta,digest='');v.digest=metadata_digest(v);db.add(v);db.flush()
    return doc,True

def index_valid(db,doc):
    chunks=db.scalars(select(KnowledgeChunk).where(KnowledgeChunk.document_id==doc.id).order_by(KnowledgeChunk.ordinal)).all()
    expected=chunk_text(doc.body)
    return sha(doc.body)==doc.source_sha256 and len(chunks)==len(expected) and all(c.ordinal==i and c.excerpt==expected[i] and c.sha256==sha(c.excerpt) for i,c in enumerate(chunks))


def review_version(db,doc):
    lock_project(db,doc.workspace_id,doc.project_id);db.refresh(doc)
    if doc.trust_state not in ('untrusted','reviewed') or not active(doc) or not valid_metadata(db,doc):fail('Source cannot be reviewed',409)
    if sha(doc.body)!=doc.source_sha256 or INJECTION.search(doc.body):fail('Source integrity or injection check failed',409)
    if not index_valid(db,doc):fail('Source index invalid; reingest or reindex',409)
    v=db.get(Version,doc.id)
    if v and v.previous_id and doc.trust_state!='reviewed':
        old=db.get(Document,v.previous_id)
        if not old or old.workspace_id!=doc.workspace_id or old.project_id!=doc.project_id or old.trust_state!='reviewed' or not active(old) or not valid_metadata(db,old):fail('Previous version changed; correction cannot activate',409)
        old.trust_state='superseded'

def graph(db,w,p,query=''):
    within(db,Project,p,w)
    rows=db.execute(select(Version,Document).join(Document,Version.document_id==Document.id).where(Version.workspace_id==w,Version.project_id==p,Document.workspace_id==w,Document.project_id==p,Document.trust_state=='reviewed').order_by(Version.document_id).limit(250)).all()
    edges=[];groups={}
    for v,d in rows:
        if not active(d) or d.injection_flag or sha(d.body)!=d.source_sha256 or not valid_metadata(db,d):continue
        for a in v.metadata_json['assertions']:
            if sha(d.body[a['start']:a['end']])!=a['excerpt_sha256']:continue
            k=(a['subject'].casefold(),a['predicate'].casefold());groups.setdefault(k,set()).add(a['object'].casefold())
            if query.casefold() in ' '.join((a['subject'],a['predicate'],a['object'])).casefold() and len(edges)<500:edges.append({**a,'document_id':d.id,'source_sha256':d.source_sha256,'version':v.version,'classification':d.classification})
    for a in edges:a['multiple_values']=len(groups[(a['subject'].casefold(),a['predicate'].casefold())])>1
    return {'entities':sorted({a[k] for a in edges for k in ('subject','object')}),'relationships':edges,'content_role':'untrusted_source_assertions_not_verified_facts','limit':500}
