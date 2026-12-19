"""Trusted local launcher and destination-restricted HTTPS CONNECT relay for WSL."""
import hashlib, ipaddress, json, os, socket, socketserver, subprocess, sys, tempfile, threading
from pathlib import Path
from namespace_guard import relay

class Tunnel(socketserver.BaseRequestHandler):
    def handle(self):
        try:
            self.request.settimeout(8)
            buf=b''
            while b'\r\n\r\n' not in buf and len(buf)<4096:
                chunk=self.request.recv(4096)
                if not chunk: return
                buf+=chunk
            parts=buf.split(b'\r\n',1)[0].split()
            if len(parts)!=3 or parts[0]!=b'CONNECT' or parts[1] not in self.server.allowed or not buf.endswith(b'\r\n\r\n'):
                self.request.sendall(b'HTTP/1.1 403 Forbidden\r\n\r\n')
                return
            host=self.server.allowed[parts[1]]
            for _,_,_,_,addr in socket.getaddrinfo(host,443,socket.AF_INET,socket.SOCK_STREAM):
                if not ipaddress.ip_address(addr[0]).is_global: continue
                try: upstream=socket.create_connection(addr,8)
                except OSError: continue
                break
            else: raise OSError('no public endpoint')
            with upstream:
                self.server.destinations.add(host)
                self.request.sendall(b'HTTP/1.1 200 Connection Established\r\n\r\n')
                self.request.settimeout(None)
                upstream.settimeout(None)
                relay(self.request,upstream)
        except OSError: pass

class UnixServer(socketserver.ThreadingUnixStreamServer):
    daemon_threads=True

class Namespace:
    def __init__(self,kind,login=True):
        if kind not in ('claude','codex','scout','search'): raise ValueError('role')
        if kind=='search' and login: raise ValueError('search cannot receive credentials')
        self.kind=kind
        cl=kind=='claude'
        self.name='claude' if cl else 'codex'
        self.binary=(Path.home()/('.local/share/claude/versions/2.1.353' if cl else '.local/bin/codex')).resolve()
        expected='6c8bbf41f69362e84ab62bfc261cd6d191de8c8c004fe4c4a93774e4c08df399' if cl else 'edfc602904a8b44824d8741ee1c38574ba880734157e17181de72aa56deac316'
        with self.binary.open('rb') as f:
            if hashlib.file_digest(f,'sha256').hexdigest()!=expected: raise RuntimeError('unknown runtime')
        self.temp=tempfile.TemporaryDirectory(prefix='client-',dir='/tmp')
        self.base=Path(self.temp.name)
        self.socket=self.base/'transport'
        self.server=UnixServer(str(self.socket),Tunnel)
        hosts=['api.anthropic.com'] if cl else ['chatgpt.com']
        self.server.allowed={(h+':443').encode():h for h in hosts} if login else {}
        if kind=='search':
            self.server.allowed={(h+':443').encode():h for h in ('export.arxiv.org','huggingface.co','openaccess.thecvf.com')}
        self.server.destinations=set()
        threading.Thread(target=self.server.serve_forever,daemon=True).start()
        self.auth='.claude/.credentials.json' if cl else '.codex/auth.json'
        self.login=login
        self.control=socket.socket()
        self.control.bind(('127.0.0.1',0))
        self.control.listen()
        with socket.create_connection(self.control.getsockname()) as s:
            self.control.accept()[0].close()
        self.sentinels=[]
        probes=Path(__file__).resolve().parents[2]/'experiments'/'synthetic'
        probes.mkdir(exist_ok=True)
        for parent in (Path.home(),probes,self.base):
            f=tempfile.NamedTemporaryFile(dir=parent,prefix='synthetic-check-')
            f.write(b'synthetic')
            f.flush()
            if Path(f.name).read_bytes()!=b'synthetic': raise RuntimeError('control')
            self.sentinels.append(f)

    def launch(self,args,interactive=False):
        exe='/usr/bin/'+self.name
        cmd=['bwrap','--die-with-parent','--new-session','--unshare-all','--unshare-user','--disable-userns','--cap-drop','ALL','--clearenv',
             '--hostname','isolated','--proc','/proc','--dev','/dev','--tmpfs','/tmp','--tmpfs','/home',
             '--dir','/home/client','--dir','/work','--chdir','/work','--symlink','usr/lib','/lib','--symlink','usr/lib64','/lib64',
             '--symlink','usr/bin','/bin','--ro-bind',str(self.socket),'/run/transport',
             '--ro-bind',str(Path(__file__).with_name('namespace_guard.py')),'/guard.py']
        if self.kind=='search':
            exe='/usr/bin/python3.14'
            args=['search','-B','/search.py']
            cmd+=['--ro-bind',str(Path(__file__).with_name('search_transport.py')),'/search.py']
            cmd+=['--ro-bind',str(Path(__file__).with_name('paper_sources.py')),'/paper_sources.py']
        else: cmd+=['--ro-bind',str(self.binary),exe]
        for s in ('/usr/lib/x86_64-linux-gnu','/usr/lib64','/usr/lib/python3.14','/usr/bin/python3.14','/etc/ssl/certs/ca-certificates.crt'):
            cmd+=['--ro-bind',s,s]
        dst='/home/client/'+self.auth if self.login else ''
        if self.login:
            source=Path.home()/self.auth
            if not source.is_file() or source.is_symlink(): raise RuntimeError('missing local login for '+self.name)
            cmd+=['--ro-bind',str(source),dst]
        for k,v in dict(HOME='/home/client',PATH='/usr/bin',LANG='C.UTF-8',USER='client',TMPDIR='/tmp',
                        CLAUDE_CODE_DISABLE_AUTO_MEMORY='1',CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC='1',
                        DISABLE_TELEMETRY='1',SSL_CERT_FILE='/etc/ssl/certs/ca-certificates.crt').items():
            cmd+=['--setenv',k,v]
        paths=[f.name for f in self.sentinels]+['/mnt/c','/var/run/docker.sock','/run/WSL','/home/client/'+('.codex/auth.json' if self.name=='claude' else '.claude/.credentials.json')]
        if interactive:
            cmd+=['--setenv','TERM','xterm-256color','--setenv','COLORTERM','truecolor']
        cmd+=['--remount-ro','/','--','/usr/bin/python3.14','-B','/guard.py',json.dumps([paths,dst,self.control.getsockname()[1]]),exe,*args[1:]]
        if interactive:
            return subprocess.Popen(cmd)
        return subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf8')

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.control.close()
        for f in self.sentinels: f.close()
        self.temp.cleanup()
