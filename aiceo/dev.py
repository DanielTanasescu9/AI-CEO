"""One-command local developer runtime with API + worker, no Docker required.

Private localhost-only use. Production uses separate Compose services.
"""
from __future__ import annotations
from pathlib import Path
from threading import Thread
import os
import secrets
import uvicorn


def ensure_environment():
    path=Path('.env')
    if not path.is_file():
        token=secrets.token_urlsafe(32)
        path.write_text(
            '# Generated private local AI-CEO development config. Never commit this file.\n'
            'AI_CEO_DATABASE_URL=sqlite:///./data/ai_ceo.db\n'
            'AI_CEO_ALLOW_SIGNUP=1\n'
            'AI_CEO_COOKIE_SECURE=0\n'
            f'AI_CEO_BOOTSTRAP_TOKEN={token}\n'
            'AI_CEO_ALLOWED_PROVIDER_HOSTS=api.openai.com,api.groq.com,openrouter.ai\n'
            'AI_CEO_LOCAL_MODEL_BASE_URL=http://127.0.0.1:8080/v1\n',encoding='utf-8')
        try: path.chmod(0o600)
        except OSError:pass
        os.environ.setdefault('AI_CEO_BOOTSTRAP_TOKEN', token)
        os.environ.setdefault('AI_CEO_ALLOW_SIGNUP', '1')
        os.environ.setdefault('AI_CEO_DATABASE_URL', 'sqlite:///./data/ai_ceo.db')
        print('\nFIRST OWNER SETUP TOKEN:',os.environ['AI_CEO_BOOTSTRAP_TOKEN'],flush=True)
    else:
        for raw in path.read_text(encoding='utf-8').splitlines():
            line=raw.strip()
            if not line or line.startswith('#') or '=' not in line:
                continue
            name,value=line.split('=',1)
            name=name.strip()
            if name and name not in os.environ:
                os.environ[name]=value.strip().strip('"').strip("'")
        if os.environ.get('AI_CEO_ALLOW_SIGNUP','1')=='1':
            print('Owner bootstrap token is in .env (AI_CEO_BOOTSTRAP_TOKEN).',flush=True)


def main():
    ensure_environment()
    from .initdb import initialize
    initialize(os.environ.get("AI_CEO_DATABASE_URL", "sqlite:///./data/ai_ceo.db"))
    from .api import app
    from .worker import main as worker_main
    t=Thread(target=worker_main,name='aiceo-private-worker',daemon=True)
    t.start()
    print('Open http://127.0.0.1:8000 (private local development installation)',flush=True)
    uvicorn.run(app,host='127.0.0.1',port=8000,log_level='info')


if __name__=='__main__':
    main()
