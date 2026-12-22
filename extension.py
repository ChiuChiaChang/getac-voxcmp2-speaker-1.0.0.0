# GETAC_SPEAKER_V1
def _install_speaker_api(api, engine, lock):
    import base64, io, os, secrets, tempfile, wave, re
    from fastapi import Header, HTTPException, Request
    from fastapi.responses import Response
    import torch
    import numpy as np
    from starlette.concurrency import run_in_threadpool
    import inspect
    params=inspect.signature(engine.generate).parameters
    if 'reference_wav_path' not in params and not any(p.kind==inspect.Parameter.VAR_KEYWORD for p in params.values()):
        raise RuntimeError("VoxCPM engine does not support reference_wav_path")
    globals()['_SpeakerRequest'] = Request
    def validate(authorization):
        existing = globals().get("API_KEY") or os.getenv("API_KEY")
        if existing and not secrets.compare_digest(authorization.encode(), ("Bearer "+existing).encode()):
            raise HTTPException(401, "Invalid TTS key")

    @api.get('/v1/getac/speaker')
    def capabilities(authorization: str=Header(default="")):
        validate(authorization)
        return {"protocol":"getac-reference-v1","model":globals().get("MODEL_ID","openbmb/VoxCPM2")}

    def segments(text):
        for line in re.split(r'(?<=[。！？!?])|(?<=\.)\s+|[\r\n]+', text):
            line=line.strip()
            while len(line)>160:
                pos=max(line.rfind(mark,0,160) for mark in (" ",",","，","、"))
                count=pos+1 if pos>=60 else 160
                yield line[:count]
                line=line[count:].lstrip()
            if line: yield line

    def synthesize(text, pcm):
        rate = int(engine.tts_model.sample_rate)
        out = io.BytesIO()
        with lock, tempfile.TemporaryDirectory(prefix="getac_speaker_") as folder:
            ref = os.path.join(folder,"ref.wav")
            with wave.open(ref,'wb') as w:
                w.setparams((1,2,16000,0,"NONE","not compressed"))
                w.writeframes(pcm)
            with wave.open(out,'wb') as w, torch.inference_mode():
                w.setparams((1,2,rate,0,"NONE","not compressed"))
                for segment in segments(text):
                    if not segment.strip(): continue
                    torch.manual_seed(217001)
                    audio = engine.generate(text=segment.strip(),reference_wav_path=ref,
                                            cfg_value=2.0,inference_timesteps=10)
                    samples=np.asarray(audio,dtype=np.float32).reshape(-1)
                    if samples.size==0 or not np.isfinite(samples).all():
                        raise HTTPException(502,"Invalid synthesis")
                    w.writeframes((np.clip(samples,-1,1)*32767).astype('<i2').tobytes())
        return Response(content=out.getvalue(),media_type="audio/wav")

    @api.post('/v1/getac/speaker')
    async def speech(request: '_SpeakerRequest', authorization: str=Header(default="")):
        validate(authorization)
        size = request.headers.get("content-length","")
        if not size.isdecimal() or int(size)>1700000:
            raise HTTPException(413,"Invalid body size")
        try:
            obj=await request.json()
            text=obj["input"]
            pcm=base64.b64decode(obj["pcm"],validate=True)
            if not isinstance(text,str) or not text.strip() or len(text)>50000 or len(pcm)%2 or not 96000<=len(pcm)<=960000:
                raise ValueError()
        except Exception:
            raise HTTPException(422,"Invalid input or 16 kHz mono PCM")
        return await run_in_threadpool(synthesize,text,pcm)
