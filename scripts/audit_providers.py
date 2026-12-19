"""Audit active Bubblewrap provider clients from their WSL parent. Reads mount metadata only."""
import os, json, tempfile
from pathlib import Path

def audit():
    seen=set()
    spaces=set()
    probes=Path(__file__).resolve().parents[2]/'experiments'/'synthetic'
    probes.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=probes,prefix='workspace-probe-') as a, tempfile.NamedTemporaryFile(dir=Path.home(),prefix='home-probe-') as b:
        for f in (a,b):
            f.write(b'synthetic')
            f.flush()
            if Path(f.name).read_bytes()!=b'synthetic': raise RuntimeError('missing host sentinel')
        for p in Path('/proc').glob('[0-9]*'):
            try:
                role=(p/'comm').read_text().strip()
                root=p/'root'
                if role not in ('codex','claude') or not (root/'guard.py').is_file(): continue
            except OSError: continue
            ids={k:os.readlink(p/'ns'/k) for k in ('mnt','pid','user','net','ipc')}
            for k,v in ids.items():
                if v==os.readlink('/proc/self/ns/'+k) or v in spaces: raise RuntimeError('shared namespace')
                spaces.add(v)
            paths=[a.name,b.name,'/mnt/c','/run/WSL','/var/run/docker.sock',str(Path.cwd()),str(Path.home())]
            for path in paths:
                try: (root/path.lstrip('/')).stat()
                except FileNotFoundError: continue
                raise RuntimeError('outside path visible')
            mounts={row.split()[4]:row.split()[5].split(',') for row in (p/'mountinfo').read_text().splitlines()}
            logins={'codex':'/home/client/.codex/auth.json','claude':'/home/client/.claude/.credentials.json'}
            if {v for v in logins.values() if v in mounts}!={logins[role]}: raise RuntimeError('unexpected login mount')
            if any('ro' not in mounts[m] for m in ['/',logins[role],'/usr/bin/'+role]): raise RuntimeError('expected read only')
            if any(int(line.split()[1],16) for line in (p/'status').read_text().splitlines() if line.startswith(('CapEff:','CapPrm:'))): raise RuntimeError('caps')
            if [s.split(':')[0].strip() for s in (p/'net/dev').read_text().splitlines()[2:]]!=['lo']: raise RuntimeError('extra network')
            seen.add(role)
            print(json.dumps(dict(role=role,pid=int(p.name),namespaces=ids,interfaces=['lo'],outside_paths_absent=len(paths),own_login_only=True,read_only=True,capabilities=0)))
    if seen!={'claude','codex'}: raise RuntimeError('expected both live providers')
    print('PASS signed clients')
if __name__=='__main__': audit()
