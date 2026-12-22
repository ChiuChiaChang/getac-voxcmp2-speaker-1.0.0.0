#!/usr/bin/env python3
"""Run on the Docker host. No changes until --apply."""
import ast, subprocess as sp, sys, pathlib, time, json, os, hashlib
os.umask(0o077)
root=pathlib.Path(__file__).resolve().parent
c=os.getenv("VOX_CONTAINER","getac-voxcpm2-api")
def docker(*args,data=None):
    return sp.check_output(["docker",*args],input=data)
def run(code,data=None):
    return docker("exec","-i",c,"python","-c",code,data=data)
def read():
    return run("import sys;sys.stdout.buffer.write(open('/app/server.py','rb').read())")
def put(content,path):
    run("import os,sys,tempfile;f=tempfile.NamedTemporaryFile(dir='/app',delete=False);f.write(sys.stdin.buffer.read());f.close();os.replace(f.name,"+repr(path)+")",content)
def patch(src):
    tree=ast.parse(src)
    def single(values,label):
        if len(values)!=1: raise SystemExit("Cannot identify "+label+" safely. No change. Inspect /app/server.py.")
        return values[0]
    marker=single([x.lineno for x in tree.body if isinstance(x,ast.If) and '__main__' in ast.unparse(x.test)],"main")
    calls=[n for n in ast.walk(tree) if isinstance(n,ast.Call)]
    models={n.func.value.id for n in calls if isinstance(n.func,ast.Attribute) and n.func.attr=='generate' and isinstance(n.func.value,ast.Name)}
    engine=single(list(models),"VoxCPM model")
    def names(kinds):
        return [n.targets[0].id for n in tree.body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and isinstance(n.value,ast.Call) and ast.unparse(n.value.func).split('.')[-1] in kinds]
    locks=names(['Lock','RLock'])
    app=single(names(['FastAPI']),"API")
    functions={n.name:n for n in tree.body if isinstance(n,ast.FunctionDef)}
    def generates(node, seen):
        for call in ast.walk(node):
            if not isinstance(call,ast.Call):continue
            name=ast.unparse(call.func)
            if name==engine+'.generate':return True
            if name in functions and name not in seen and generates(functions[name],seen|{name}):return True
        return False
    guarded={ast.unparse(i.context_expr) for n in ast.walk(tree) if isinstance(n,ast.With)
             for i in n.items if ast.unparse(i.context_expr) in locks and generates(n,set())}
    lock=single(list(guarded),"shared generation lock")
    if not any(isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id==engine for t in n.targets) for n in tree.body):
        raise SystemExit("Model is not global. No change.")
    lines=src.splitlines(True)
    lines.insert(marker-1,(root/'extension.py').read_text()+'\n_install_speaker_api('+app+','+engine+','+lock+')\n')
    return ''.join(lines).encode()
def main(mode):
    mounts=json.loads(docker("inspect","--format","{{json .Mounts}}",c)) or []
    if any(m["Destination"].rstrip("/") in ("","/app","/app/server.py") for m in mounts):
        raise SystemExit("Server path is mounted. No change.")
    original=read()
    backup=root/'original.py.bak'
    digest=root/'patched.sha256'
    if mode=='--rollback':
        if hashlib.sha256(original).hexdigest()!=digest.read_text(): raise SystemExit('Different server file. Aborted.')
        put(backup.read_bytes(),'/app/server.py')
        docker('restart',c)
        print('Original restored')
        return
    if b'GETAC_SPEAKER_V1' in original: raise SystemExit('Already installed')
    code=patch(original.decode())
    run("import sys; compile(sys.stdin.buffer.read(),'server.py','exec')",code)
    print("Source layout and syntax OK")
    if mode=='--check':return
    if mode!='--apply':raise SystemExit('Use --check, --apply or --rollback')
    if backup.exists() and backup.read_bytes()!=original:raise SystemExit('Backup differs. Use a fresh directory.')
    backup.write_bytes(original)
    digest.write_text(hashlib.sha256(code).hexdigest())
    if read()!=original:raise SystemExit("Server changed since check")
    put(code,'/app/server.py')
    try:
        docker('restart',c)
        for i in range(120):
            time.sleep(2)
            try:
                output=run("""import sys
sys.tracebacklimit=0
import urllib.request as u,json,os
h={'Authorization':'Bearer '+os.getenv('API_KEY','')}
for url in ('/health','/v1/getac/speaker'):
 r=u.urlopen(u.Request('http://127.0.0.1:8080'+url,headers=h),timeout=4)
 if url!='/health': assert json.load(r)['protocol']=='getac-reference-v1'
print('OK')""")
                if b'OK' in output:
                    print('Ready. No separate Speaker Key.');return
            except sp.CalledProcessError:pass
        raise RuntimeError("Startup timed out")
    except BaseException:
        print("Startup failed. Restoring original")
        try: put(original,'/app/server.py')
        except sp.CalledProcessError:
            docker('cp',str(backup),c+':/app/server.py')
        docker('restart',c)
        raise
if __name__=='__main__':main(sys.argv[1] if len(sys.argv)>1 else '--check')
