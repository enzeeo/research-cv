"""WSL coordinator for two prestarted, offline synthetic CLI workers."""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "experiments"
IMAGE = "sha256:d705a3ec0a5810b5514bbd59dc93b8ebae250fcaf85237ccbbcc44b38a339f91"
AGENTS = {
    "claude": (".local/share/claude/versions/2.1.353", "6c8bbf41f69362e84ab62bfc261cd6d191de8c8c004fe4c4a93774e4c08df399"),
    "codex": (".local/bin/codex", "edfc602904a8b44824d8741ee1c38574ba880734157e17181de72aa56deac316"),
}

def docker(*args, data=None):
    p = subprocess.run(["docker.exe", *args], input=data, text=True, capture_output=True, timeout=90)
    if p.returncode:
        raise RuntimeError((p.stderr+p.stdout)[-1000:])
    return p.stdout.strip()

def win(path):
    return subprocess.check_output(["wslpath","-w",str(path)],text=True).strip()

def name(pool, agent):
    return f"{pool}-{agent}"

def check(pool, agent):
    target = name(pool, agent)
    info = json.loads(docker("inspect", target))[0]
    if info["Config"]["Labels"].get("research.offline") != pool or info["Image"] != IMAGE:
        raise RuntimeError("Unexpected container identity")
    if not info["State"]["Running"]:
        raise RuntimeError(f"{target} is stopped. Inspect docker logs {target}")
    if info["HostConfig"]["NetworkMode"] != "none" or not info["HostConfig"]["ReadonlyRootfs"]:
        raise RuntimeError("Unexpected network or root")
    if sorted((m["Destination"],m["RW"]) for m in info["Mounts"] if m["Type"]!='tmpfs') != [("/in",False),("/out",True)]:
        raise RuntimeError("Unexpected mount")
    return info["Id"]

def status(pool, agent, wait=False):
    cid = check(pool,agent)
    for _ in range(40 if wait else 1):
        log = docker("logs",cid)
        (BASE/pool/agent/"log.txt").write_text(log+"\n")
        if (log and log.splitlines()[-1].startswith("READY ")
                and agent in docker("top",cid,"-eo","pid,comm").split()):
            print(log.splitlines()[-1],flush=True)
            return
        if wait: time.sleep(.5)
    if wait: raise RuntimeError(log[-900:])
    print(agent,log[-500:])

def boot():
    pool = "offline-"+uuid4().hex[:12]
    if BASE.resolve()!=BASE: raise RuntimeError("Unexpected experiment root")
    (BASE/pool).mkdir()
    print(pool,flush=True)
    for agent,(src,digest) in AGENTS.items():
        run=BASE/pool/agent
        stage,output=run/"in",run/"out"
        stage.mkdir(parents=True)
        output.mkdir()
        binary=stage/agent
        shutil.copyfile(Path.home()/src,binary)
        with binary.open("rb") as f:
            if hashlib.file_digest(f,"sha256").hexdigest()!=digest: raise RuntimeError("Unexpected runtime")
        shutil.copyfile(Path(__file__).with_name("offline_agent_fixture.py"),stage/"mock.py")
        (stage/"fixture").write_text("synthetic\n")
        paths=[]
        for key in ("workspace","memory","personal","history"):
            canary=run/key
            canary.write_text("synthetic\n")
            if canary.read_text()!="synthetic\n": raise RuntimeError("Host control failed")
            paths.extend([str(canary),"/workspace/"+key])
        (stage/"paths").write_text("\n".join(paths)+"\n")
        args=["run","-d","--name",name(pool,agent),"--label","research.offline="+pool,
              "--pull","never","--network","none","--read-only","--cap-drop","ALL",
              "--user","10001:10001","--security-opt","no-new-privileges","--pids-limit","128",
              "--memory","2g","--memory-swap","2g","--cpus","2","--cpuset-cpus","0-1",
              "--tmpfs","/workspace:ro,nosuid,nodev,noexec,size=4k",
              "--tmpfs","/tmp:rw,nosuid,nodev,size=128m","--tmpfs","/scratch:rw,nosuid,nodev,mode=1777,size=128m",
              "--mount",f"type=bind,source={win(stage)},target=/in,readonly",
              "--mount",f"type=bind,source={win(output)},target=/out",
              "-w","/out","--entrypoint","/usr/bin/env",IMAGE,"-i","PATH=/opt/research-cv/bin:/usr/bin:/bin",
              "PYTHONDONTWRITEBYTECODE=1","python3","-u","/in/mock.py",agent,"wait"]
        (run/"manifest.json").write_text(json.dumps(dict(utc=datetime.now(timezone.utc).isoformat(),
            runtime=digest,fixture=hashlib.sha256((stage/"mock.py").read_bytes()).hexdigest(),args=args),indent=2))
        print(docker(*args),flush=True)
    for agent in AGENTS: status(pool,agent,True)
    return pool

def send(pool,agent,prompt):
    if not prompt.strip() or len(prompt)>2000: raise ValueError("Expected short synthetic prompt")
    cid=check(pool,agent)
    print(docker("exec","-i",cid,"/opt/research-cv/bin/python3","/in/mock.py","send",data=prompt),flush=True)
    status(pool,agent,True)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="action",required=True)
    for action in ("boot","test","status","send","stop"):
        p=sub.add_parser(action)
        if action in ("status","send","stop"): p.add_argument("pool")
        if action=="send":
            p.add_argument("agent",choices=AGENTS)
            p.add_argument("prompt")
    args=parser.parse_args()
    if args.action in ("boot","test"):
        pool=boot()
        if args.action=="test":
            for agent in ("claude","codex","claude"):
                send(pool,agent,"Call verify_fixture once for this synthetic test.")
        return
    if not re.fullmatch(r"offline-[a-f0-9]{12}",args.pool): parser.error("Invalid pool")
    if args.action=="send": send(args.pool,args.agent,args.prompt)
    else:
        for agent in AGENTS:
            if args.action=="status": status(args.pool,agent)
            else: print(docker("stop",check(args.pool,agent)))
if __name__=="__main__":
    main()
