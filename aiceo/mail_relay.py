"""Optional single-destination SMTP relay for Milestone 29. Run separately, on loopback.

Trusted operator configuration only. No inbound SMTP listener; authenticate and
normalize incoming mail at the mail provider before signing the channel callback.
"""
import hashlib,hmac,json,os,re,sqlite3,smtplib,ssl
from email.message import EmailMessage
from http.server import BaseHTTPRequestHandler,HTTPServer
from .external_transport import strict_json
from .channel_transport import MAX_BODY


def dispatch(payload,config,db,mailer=smtplib.SMTP_SSL):
    if not isinstance(payload,dict) or set(payload)!={'operation_id','channel','sender','recipient','thread','text'}:raise ValueError('invalid payload')
    op=payload['operation_id'];text=payload['text']
    if not isinstance(op,str) or not re.fullmatch(r'[a-f0-9-]{36}',op) or payload['channel']!='email' or any(payload[k]!=config[k] for k in ('sender','recipient','thread')):raise ValueError('invalid destination')
    if not isinstance(text,str) or not text.strip() or len(text)>1800 or len(text.encode('utf-8'))>7200:raise ValueError('invalid text')
    if any(v and v in text for v in (config['token'],config.get('password'))):raise ValueError('credential reflection')
    digest=hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(',',':')).encode()).hexdigest();message_id=f'<{op}@{config["sender"].rsplit("@",1)[1]}>'
    db.execute('CREATE TABLE IF NOT EXISTS receipts (id TEXT PRIMARY KEY, digest TEXT NOT NULL, state TEXT NOT NULL)')
    db.execute('BEGIN IMMEDIATE');row=db.execute('SELECT digest,state FROM receipts WHERE id=?',(op,)).fetchone()
    if row:
        db.commit()
        if row==(digest,'accepted'):return {'accepted':True,'operation_id':op,'message_id':message_id}
        raise ValueError('operation conflict or outcome unknown; never replay')
    db.execute('INSERT INTO receipts VALUES (?,?,?)',(op,digest,'started'));db.commit()
    msg=EmailMessage();msg['From']=config['sender'];msg['To']=config['recipient'];msg['Subject']='AI-CEO message';msg['Message-ID']=message_id;msg.set_content(text)
    # TLS from the first byte, normal certificate verification, no retry on uncertainty.
    with mailer(config['host'],config['port'],context=ssl.create_default_context(),timeout=8) as client:
        if config.get('username'):client.login(config['username'],config['password'])
        if client.send_message(msg,from_addr=config['sender'],to_addrs=[config['recipient']]):raise RuntimeError('SMTP recipient rejected')
    db.execute('UPDATE receipts SET state=? WHERE id=?',('accepted',op));db.commit()
    return {'accepted':True,'operation_id':op,'message_id':message_id}


def main():
    config={k:os.environ['AI_CEO_MAIL_RELAY_'+k.upper()] for k in ('host','sender','recipient','thread','token')}
    config.update(port=int(os.getenv('AI_CEO_MAIL_RELAY_PORT','465')),username=os.getenv('AI_CEO_MAIL_RELAY_USERNAME',''),password=os.getenv('AI_CEO_MAIL_RELAY_PASSWORD',''))
    mailbox=r'[A-Za-z0-9._+\-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}'
    if not all(re.fullmatch(mailbox,config[k]) for k in ('sender','recipient')) or len(config['token'])<24 or (config['username'] and not config['password']):raise ValueError('Invalid relay configuration')
    os.umask(0o077)
    path=os.environ['AI_CEO_MAIL_RELAY_DB'];db=sqlite3.connect(path,isolation_level=None)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*a):pass
        def do_POST(self):
            if self.path!='/send' or not hmac.compare_digest(self.headers.get('Authorization',''),'Bearer '+config['token']):self.send_error(403);return
            try:
                n=int(self.headers.get('Content-Length','0'))
                if not 1<=n<=MAX_BODY:raise ValueError()
                self.connection.settimeout(10);payload=strict_json(self.rfile.read(n));out=dispatch(payload,config,db)
            except Exception:self.send_error(409,'Mail operation rejected or uncertain; do not replay');return
            raw=json.dumps(out).encode();self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
    server=HTTPServer(('127.0.0.1',int(os.getenv('AI_CEO_MAIL_RELAY_HTTP_PORT','8795'))),Handler)
    try:server.serve_forever()
    finally:server.server_close();db.close()

if __name__=='__main__':main()
