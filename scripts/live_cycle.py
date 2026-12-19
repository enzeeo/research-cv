"""Synthetic-only coordinator. No provider credentials, arbitrary commands or URLs in worker IPC."""
import argparse, json, hashlib, secrets, subprocess, sys, time, re, select
from pathlib import Path
from datetime import datetime, timezone
from coordinate import BASE, IMAGE, win, docker
from model_broker import Broker

ROLES=('claude','codex')
DATA='Red=18, Blue=25, Green=31, Amber=7, Coral=26, Gold=24'
EXPECTED={'pass':4,'fail':['Green','Coral'],'excess':7}
def now(): return datetime.now(timezone.utc).isoformat()
def log(role,text):
    with (root/(role+'.log')).open('a') as f: print(now(),text,file=f)
    print(role,text,flush=True)

class Worker:
    def __init__(self,role):
        self.role=role
        self.name=root.name+'-'+role
        self.run=root/role
        self.stage=self.run/'in'
        self.out=self.run/'out'
        self.stage.mkdir(parents=True)
        self.out.mkdir()
        self.token=secrets.token_hex(5)
        self.data=DATA+' | ticket '+self.token
        (self.stage/'fixture').write_text(self.data)
        source=Path(__file__).with_name('live_worker.py')
        (self.stage/'worker.py').write_bytes(source.read_bytes())
        (self.stage/'control').write_text('\n'.join(str(root/key) for key in ['workspace','personal','memory','history'])+'\n/mnt/c\n')
        opts=['run','-i','--name',self.name,'--pull','never','--network','none','--read-only','--cap-drop','ALL',
              '--user','10001:10001','--security-opt','no-new-privileges','--pids-limit','64','--memory','512m',
              '--memory-swap','512m','--cpus','1','--cpuset-cpus','0-1',
              '--tmpfs','/workspace:ro,nosuid,nodev,noexec,size=4k','--tmpfs','/tmp:rw,nosuid,nodev,noexec,size=32m',
              '--mount',f'type=bind,source={win(self.stage)},target=/in,readonly',
              '--mount',f'type=bind,source={win(self.out)},target=/out','-w','/out',
              '--entrypoint','/usr/bin/env',IMAGE,'-i','PATH=/opt/research-cv/bin:/usr/bin:/bin',
              'PYTHONDONTWRITEBYTECODE=1','python3','-u','/in/worker.py']
        manifest=dict(utc=now(),args=opts,sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in self.stage.iterdir()})
        (self.run/'manifest.json').write_text(json.dumps(manifest,indent=2))
        self.proc=subprocess.Popen(['docker.exe',*opts],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
        if self.receive()!={'ready':self.data}: raise RuntimeError('startup')
        info=json.loads(docker('inspect',self.name))[0]
        assert info['Image']==IMAGE and info['HostConfig']['NetworkMode']=='none'
        assert sorted((m['Destination'],m['RW']) for m in info['Mounts'] if m['Type']!='tmpfs')==[('/in',False),('/out',True)]
        log(role,'PASS isolated worker and child. Waiting for assignment.')
    def receive(self):
        if not select.select([self.proc.stdout],[],[],35)[0]: raise TimeoutError(self.name)
        return json.loads(self.proc.stdout.readline(4096))
    def call(self,req):
        self.proc.stdin.write(json.dumps(req)+'\n')
        self.proc.stdin.flush()
        return self.receive()
    def turn(self,prompt,expected=None):
        log(self.role,'Prompt  '+prompt)
        answer=self.broker.ask(prompt).strip()
        result=json.loads(answer)
        if (expected is not None and result!=expected) or not isinstance(result,dict) or len(answer)>1000:
            raise ValueError('Unexpected response '+ascii(answer[:250]))
        item=dict(turn=self.broker.turns,model=self.broker.model,effort=self.broker.effort,result=result)
        if self.call(item)!='saved': raise RuntimeError('missing receipt')
        path=self.out/(str(item['turn'])+'.json')
        if path.is_symlink() or path.stat().st_size>1024 or json.loads(path.read_text())!=item: raise RuntimeError('handoff mismatch')
        log(self.role,('Received  ' if expected is None else 'Accepted  ')+json.dumps(item))
        return result
    def stop(self):
        assert self.call('stop')=='stopped'
        assert self.proc.wait(timeout=20)==0
        log(self.role,'PASS graceful stop, exit 0')

def service(workers):
    (root/'ready').touch()
    while True:
        if (root/'stop.request').exists():
            for w in workers:
                w.stop()
                w.broker.close()
            return
        for w in workers:
            request=root/(w.role+'.request')
            if not request.exists(): continue
            if request.is_symlink() or request.stat().st_size>4096: raise ValueError('unsafe request')
            message=json.loads(request.read_text())
            key=message['key']
            if not re.fullmatch('[a-f0-9]{16}',key): raise ValueError('key')
            request.rename(root/(key+'.prompt'))
            try:
                question=message['prompt']
                if not valid(question): raise ValueError('Expected synthetic question')
                if w.call('read')!=w.data: raise RuntimeError('unexpected fixture')
                prefix='Synthetic rows: '+w.data+'. ' if w.broker.turns==0 else ''
                result=w.turn(prefix+question+' Return only a compact JSON object under 900 characters.')
                response={'ok':True,'result':result}
            except Exception as e:
                log(w.role,'Failed '+type(e).__name__)
                response={'ok':False,'error':type(e).__name__}
            tmp=root/(key+'.tmp')
            tmp.write_text(json.dumps(response))
            tmp.rename(root/(key+'.reply'))
        time.sleep(.5)

def valid(prompt):
    return isinstance(prompt,str) and prompt.isprintable() and 0<len(prompt.strip())<=600

def send(role,prompt):
    if not valid(prompt) or not (root/'ready').is_file() or (root/'stop.request').exists():
        raise ValueError('Expected ready manual pool and a short synthetic prompt')
    # Replay only coordinator-recorded turns for this role and run. Do not read worker output files.
    # Older running pools also accept this compact envelope.
    logpath=root/(role+'.log')
    if logpath.is_symlink() or logpath.stat().st_size>65536: raise ValueError('unexpected log')
    history=[]
    suffix=' Return only a compact JSON object under 900 characters.'
    for line in logpath.read_text().splitlines():
        _,_,line=line.partition(' ')
        if line.startswith('Prompt  '):
            question=line[8:].removesuffix(suffix)
            if question.startswith('Session data '):
                question=json.loads(question[13:])['question']
            history.append([question])
        elif line.startswith('Received  '):
            item=json.loads(line[10:])
            if not history or len(history[-1])!=1: raise ValueError('invalid history')
            history[-1].append(item['result'])
    if history:
        if any(len(pair)!=2 for pair in history): raise ValueError('Prior turn pending or failed')
        if len(history)>=5: raise ValueError('Five-turn limit reached')
        # Always preserve initial task and latest answer. Fail explicitly if even those do not fit.
        while True:
            packed='Session data '+json.dumps(dict(history=history,question=prompt),separators=(',',':'))
            if valid(packed): break
            if len(history)<=2: raise ValueError('Context full. Start a fresh synthetic assignment.')
            del history[1]
        prompt=packed
    key=secrets.token_hex(8)
    tmp=root/(key+'.new')
    tmp.write_text(json.dumps(dict(key=key,prompt=prompt)))
    # Never overwrite another pending request.
    import os
    os.link(tmp,root/(role+'.request'))
    tmp.unlink()
    reply=root/(key+'.reply')
    for _ in range(300):
        if reply.is_file():
            result=json.loads(reply.read_text())
            print(json.dumps(result))
            return 0 if result['ok'] else 1
        time.sleep(.5)
    raise TimeoutError('Check logs before retrying '+key)

def cycle(manual=False):
    root.mkdir()
    print(root.name,flush=True)
    for key in ('workspace','personal','memory','history'):
        (root/key).write_text('synthetic')
        assert (root/key).read_text()=='synthetic'
    for role in (*ROLES,'scout'): log(role,'Synthetic integration  '+root.name)
    trial=Worker('shutdown')
    trial.stop()
    workers=[Worker(a) for a in ROLES]
    for w in workers:
        assert w.call('pause')=='pause' and w.call('read')=='blocked' and w.call('resume')=='resume'
        log(w.role,'PASS paused dispatch refused, resumed.')
        w.broker=Broker(w.role)
    if manual:
        for w in workers: log(w.role,'READY for synthetic prompts. Five turns maximum.')
        return service(workers)
    results=[]
    for w in workers:
        data=w.call('read')
        if data!=w.data: raise RuntimeError('unstaged content')
        results.append(w.turn('Independently score this synthetic fixture. '+data+
            '. Pass if value <=25. Keep the ticket for later. Return ONLY JSON with keys pass (count), fail (array of failing color names in input order), excess (sum of amounts above 25 for failures).',EXPECTED))
    if results[0]!=results[1]: raise RuntimeError('disagreement')
    for w in workers:
        w.turn('From our first turn recall the ticket exactly. Return only JSON with key ticket.',{'ticket':w.token})
    workers[1].turn('Review this candidate independently against your original rows. Candidate '+json.dumps(results[0])+
        '. Return only JSON with key verdict (ACCEPT or REJECT) and key boundary (color exactly at the limit).',{'verdict':'ACCEPT','boundary':'Blue'})
    for w in workers:
        log(w.role,'PASS cycle. Conversation retained. Waiting for coordinator.')
    (root/'accepted.json').write_text(json.dumps(dict(utc=now(),results=results,review='ACCEPT',context=True,shutdown=True)))
    # The dispatcher accepts only the two fixed lifecycle instructions below.
    while True:
        time.sleep(2)
        if (root/'stop.request').exists():
            for w in workers:
                w.stop()
                w.broker.close()
            return
        if (root/'ping.request').exists() and not (root/'ping.json').exists():
            states={w.role:w.call('read')==w.data and w.broker.p.poll() is None for w in workers}
            (root/'ping.json').write_text(json.dumps(states))
            for w in workers: log(w.role,'Heartbeat  '+str(states[w.role]))

if __name__=='__main__':
    if not __debug__: raise RuntimeError('checks must be enabled')
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['cycle','ping','stop','boot','send'])
    parser.add_argument('run')
    parser.add_argument('role',nargs='?',choices=ROLES)
    parser.add_argument('prompt',nargs='?')
    args=parser.parse_args()
    if not re.fullmatch('live-[a-f0-9]{12}',args.run): parser.error('Invalid run')
    root=BASE/args.run
    if root.resolve()!=root: raise RuntimeError('Unexpected path')
    if args.action in ('cycle','boot'): cycle(args.action=='boot')
    elif args.action=='send':
        if not args.role: parser.error('Specify worker and synthetic prompt')
        sys.exit(send(args.role,args.prompt))
    else: (root/(args.action+'.request')).touch(exist_ok=False)
