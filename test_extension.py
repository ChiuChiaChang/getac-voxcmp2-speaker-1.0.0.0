"""CPU-only protocol tests. No real speech synthesis."""
import sys,types,contextlib,io,wave,threading,base64,tempfile,os,unittest
from pathlib import Path
from unittest.mock import patch
import fastapi,numpy as np
from fastapi.testclient import TestClient
class Model:
    tts_model=types.SimpleNamespace(sample_rate=48000)
    def generate(self, reference_wav_path, **kw):
        self.last=reference_wav_path
        with wave.open(self.last) as f:
            assert f.getframerate()==16000 and f.getnchannels()==1
        return np.zeros(4800)
class Tests(unittest.TestCase):
    def setUp(self):
        self.api=fastapi.FastAPI()
        self.ns=ns={'API_KEY':'old'}
        self.model=Model()
        code=Path(__file__).with_name('extension.py').read_text()
        exec(compile('from __future__ import annotations\n'+code,'extension','exec'),ns)
        torch=types.SimpleNamespace(manual_seed=lambda n:None,inference_mode=contextlib.nullcontext)
        with patch.dict(sys.modules,torch=torch):
            ns['_install_speaker_api'](self.api,self.model,threading.Lock())
        self.client=TestClient(self.api)
        self.url='/v1/getac/speaker'
        self.headers={'Authorization':'Bearer old'}
        self.body={'input':'大家好。Hello world!', 'pcm':base64.b64encode(b'\x00\x12'*48000).decode()}
    def test_get(self):
        assert self.client.get(self.url,headers=self.headers).json()['protocol']=='getac-reference-v1'
    def test_key(self):
        assert self.client.get(self.url).status_code==401
        assert self.client.post(self.url,json=self.body,headers={'Authorization':'Bearer wrong'}).status_code==401
    def test_no_key(self):
        self.ns['API_KEY']=''
        with patch.dict(os.environ,{'API_KEY':''}):
            assert self.client.get(self.url).status_code==200
            assert self.client.post(self.url,json=self.body).status_code==200
    def test_invalid(self):
        for bad in ['','bad','AA==']:
            self.body['pcm']=bad
            assert self.client.post(self.url,json=self.body,headers=self.headers).status_code==422
    def test_audio(self):
        resp=self.client.post(self.url,json=self.body,headers=self.headers)
        assert resp.status_code==200,resp.text[:180]
        with wave.open(io.BytesIO(resp.content)) as f:
            assert f.getframerate()==48000 and f.getnframes()==9600
        assert not os.path.exists(self.model.last)
if __name__=='__main__':unittest.main()
