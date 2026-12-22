"""Installer checks using a throwaway server source. Does not use Docker."""
from pathlib import Path
import tempfile, unittest
from unittest.mock import patch
import install
SOURCE=b"""from fastapi import FastAPI
from threading import Lock
app=FastAPI()
lock=Lock()
cache_lock=Lock()
model=load()
def chunk():
    return model.generate(text='test')
def serve():
    with lock:
        return chunk()
if __name__=='__main__':
    start()
"""
class Installer(unittest.TestCase):
    def test_layout(self):
        out=install.patch(SOURCE.decode())
        compile(out,'server.py','exec')
        assert b'_install_speaker_api(app,model,lock)' in out
        with self.assertRaises(SystemExit): install.patch(SOURCE.decode().replace('with lock:', 'if True:'))
    def test_mount(self):
        with patch.object(install,'docker',return_value=b'[{"Destination":"/app"}]'),patch.object(install,'put') as change:
            with self.assertRaises(SystemExit):install.main('--apply')
            change.assert_not_called()
    def test_lifecycle(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/'extension.py').write_bytes((install.root/'extension.py').read_bytes())
            files={'/app/server.py':SOURCE}
            def put(data,path):files[path]=data
            with patch.object(install,'root',root), patch.object(install,'docker',return_value=b'[]'), patch.object(install,'read',side_effect=lambda:files['/app/server.py']), patch.object(install,'run',return_value=b'OK'), patch.object(install,'put',side_effect=put),patch.object(install.time,'sleep'):
                install.main('--check')
                assert files=={'/app/server.py':SOURCE}
                install.main('--apply')
                assert b'GETAC_SPEAKER_V1' in files['/app/server.py']
                assert list(files)==['/app/server.py']
                install.main('--rollback')
                assert files['/app/server.py']==SOURCE
                with patch.object(install,'run',return_value=b''):
                    with self.assertRaises(RuntimeError):install.main('--apply')
                assert files['/app/server.py']==SOURCE
if __name__=='__main__':unittest.main()
