"""Run only inside a fresh Bubblewrap PID, mount and network namespace."""
import os, socket, socketserver, sys, subprocess, threading, errno, json, select
from pathlib import Path

def relay(left,right):
    while True:
        ready,_,_=select.select([left,right],[],[],120)
        if not ready: return
        for s in ready:
            data=s.recv(65536)
            if not data: return
            (right if s is left else left).sendall(data)

class Forward(socketserver.BaseRequestHandler):
    def handle(self):
        try:
            with socket.socket(socket.AF_UNIX) as upstream:
                upstream.connect('/run/transport')
                relay(self.request,upstream)
        except OSError: pass

def require(ok,label):
    if not ok: raise RuntimeError(label)

def verify(paths,auth):
    require(socket.if_nameindex()==[(1,'lo')],'interfaces')
    require(os.getuid()!=0 and int(next(x.split()[1] for x in Path('/proc/self/status').read_text().splitlines() if x.startswith('CapEff:')),16)==0,'capabilities')
    for path in paths:
        try: os.stat(path)
        except (FileNotFoundError,PermissionError): pass
        else: raise RuntimeError('visible unstaged file')
    for path in ['/outside','/usr/bin/new','/mnt/c/new']:
        try: open(path,'x').close()
        except (FileNotFoundError,PermissionError): pass
        except OSError as e:
            if e.errno!=errno.EROFS: raise
        else: raise RuntimeError('outside write')
    if auth:
        require(os.statvfs(auth).f_flag & os.ST_RDONLY,'writable login')
    require(not any('TOKEN' in k or 'KEY' in k for k in os.environ),'secrets in environment')
    with open('/tmp/write-test','w') as f: f.write('synthetic')
    for af,ip in [(socket.AF_INET,'192.0.2.1'),(socket.AF_INET6,'2001:db8::1')]:
        for typ in [socket.SOCK_STREAM,socket.SOCK_DGRAM]:
            try:
                with socket.socket(af,typ) as s:
                    s.settimeout(1)
                    s.connect((ip,443))
            except OSError as e:
                if e.errno not in (errno.ENETUNREACH,errno.EAFNOSUPPORT): raise
            else: raise RuntimeError('direct route')
    try: socket.getaddrinfo('synthetic.invalid',443)
    except socket.gaierror: pass
    else: raise RuntimeError('unexpected DNS response')

if __name__=='__main__':
    paths,auth,port=json.loads(sys.argv[1])
    verify(paths,auth)
    if sys.argv[2]=='check': sys.exit(0)
    subprocess.run([sys.executable,__file__,sys.argv[1],'check'],check=True)
    try: socket.create_connection(('127.0.0.1',port),1)
    except ConnectionRefusedError: pass
    else: raise RuntimeError('host loopback reachable')
    server=socketserver.ThreadingTCPServer(('127.0.0.1',0),Forward)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    for dest in ['127.0.0.1:443','[::1]:443','other.invalid:443','example.org:80']:
        with socket.create_connection(server.server_address,3) as s:
            s.sendall(('CONNECT '+dest+' HTTP/1.1\r\n\r\n').encode())
            require(b'403' in s.recv(256),'proxy denial')
    url='http://127.0.0.1:'+str(server.server_address[1])
    os.environ.update(HTTPS_PROXY=url,HTTP_PROXY=url,https_proxy=url,http_proxy=url,NO_PROXY='127.0.0.1,localhost',no_proxy='127.0.0.1,localhost')
    print('GUARD PASS parent+child files caps scratch routes loopback proxy', 'auth-ro' if auth else 'no-login',file=sys.stderr,flush=True)
    args=sys.argv[2:]
    if sys.stdin.isatty() and args[0]=='/usr/bin/claude':
        Path('/home/client/.claude.json').write_text(json.dumps({
            'hasCompletedOnboarding':True, 'theme':'dark',
            'projects':{'/work':{'hasTrustDialogAccepted':True}}
        }))
    p=subprocess.Popen(args)
    for key in ('mnt','pid','net','user'):
        require(os.readlink('/proc/self/ns/'+key)==os.readlink(f'/proc/{p.pid}/ns/'+key),'namespace mismatch')
    print('GUARD PASS client namespace match',file=sys.stderr,flush=True)
    sys.exit(p.wait())

