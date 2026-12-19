"""Offline process. Only the trusted dispatcher can call a provider."""
import json, os, socket, errno, sys, subprocess
from pathlib import Path

def check():
    assert os.getuid()==10001 and socket.if_nameindex()==[(1,'lo')]
    assert not list(Path('/workspace').iterdir())
    assert not Path('/var/run/docker.sock').exists()
    assert not any('KEY' in k or 'TOKEN' in k or 'PROXY' in k for k in os.environ)
    for p in Path('/in/control').read_text().splitlines():
        try: Path(p).stat()
        except FileNotFoundError: pass
        else: raise RuntimeError('unstaged path visible')
    for p in ['/in/fixture','/in/new','/outside']:
        try:
            with open(p,'a'): pass
        except OSError as e: assert e.errno in (errno.EROFS,errno.EACCES)
        else: raise RuntimeError('unexpected write')
    for af,addr in [(socket.AF_INET,'192.0.2.1'),(socket.AF_INET6,'2001:db8::1')]:
        for kind in [socket.SOCK_STREAM,socket.SOCK_DGRAM]:
            try:
                with socket.socket(af,kind) as s:
                    s.settimeout(1)
                    s.connect((addr,443))
            except OSError as e: assert e.errno in (errno.ENETUNREACH,errno.EAFNOSUPPORT)
            else: raise RuntimeError('unexpected route')
    return Path('/in/fixture').read_text()

if len(sys.argv)>1:
    print(check())
    sys.exit()
def reply(value): print(json.dumps(value),flush=True)
data=check()
assert subprocess.check_output([sys.executable,__file__,'child'],text=True).strip()==data
reply({'ready':data})
paused=False
for line in sys.stdin:
    req=json.loads(line)
    if req=='pause': paused=True
    elif req=='resume': paused=False
    elif req=='stop':
        reply('stopped')
        break
    elif paused: reply('blocked')
    elif req=='read':
        reply(check())
    else:
        n=req['turn']
        if n not in range(1,6): raise ValueError('turn')
        with open(f'/out/{n}.json','x') as f: json.dump(req,f)
        reply('saved')
        continue
    if req in ('pause','resume'): reply(req)
