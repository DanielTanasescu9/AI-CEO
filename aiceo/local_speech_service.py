"""Optional offline faster-whisper bridge. Run separately on literal loopback.
Install faster-whisper separately and supply an existing local CTranslate2 model directory.
Never download models implicitly. No API credentials, audio persistence, or network model route.
"""
import argparse,base64,io,threading,os
from pathlib import Path
from fastapi import FastAPI,Request,HTTPException
from starlette.concurrency import run_in_threadpool
from .voice import validate_wav,VoiceError,MAX_AUDIO
from .external_transport import strict_json

def create_service(model):
    app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
    lock=threading.Lock()
    @app.post('/transcribe')
    async def transcribe(request:Request):
        if request.client is None or request.client.host not in ('127.0.0.1','::1'):raise HTTPException(403,'Loopback only')
        raw=bytearray()
        async for part in request.stream():
            if len(raw)+len(part)>MAX_AUDIO*4//3+200:raise HTTPException(413,'Audio size limit')
            raw.extend(part)
        try:
            data=strict_json(raw)
            if not isinstance(data,dict) or set(data)!={'audio_wav_b64'}:raise ValueError('bad body')
            wav=base64.b64decode(data['audio_wav_b64'],validate=True);validate_wav(wav)
        except (ValueError,TypeError,VoiceError,RecursionError) as exc:raise HTTPException(422,'Invalid WAV request') from exc
        if not lock.acquire(False):raise HTTPException(429,'Local recognition busy')
        def recognize():
            try:
                segments,_=model.transcribe(io.BytesIO(wav),beam_size=1,condition_on_previous_text=False)
                result=' '.join(s.text.strip() for s in segments).strip()
                if not result or len(result)>4000 or len(result.encode('utf-8'))>8000:raise ValueError('Transcript outside limits')
                return {'text':result}
            finally:lock.release()
        try:return await run_in_threadpool(recognize)
        except Exception as exc:raise HTTPException(422,'Local recognition failed') from exc
    return app

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--model-dir',required=True);parser.add_argument('--port',type=int,default=8091);parser.add_argument('--device',choices=['cpu','cuda'],default='cpu');args=parser.parse_args()
    path=Path(args.model_dir).resolve()
    if not path.is_dir() or not all((path/name).is_file() for name in ('model.bin','config.json','tokenizer.json')):parser.error('Supply an existing local faster-whisper directory containing model.bin, config.json and tokenizer.json')
    # Missing tokenizer.json can otherwise invoke a library download fallback.
    os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1'
    from faster_whisper import WhisperModel
    import uvicorn
    model=WhisperModel(str(path),device=args.device,compute_type='int8' if args.device=='cpu' else 'float16',local_files_only=True)
    uvicorn.run(create_service(model),host='127.0.0.1',port=args.port,access_log=False,proxy_headers=False)
if __name__=='__main__':main()
