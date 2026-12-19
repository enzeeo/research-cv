"""Offline protocol fixture. No remote provider, credentials or outside services."""
import errno, json, os, socket, subprocess, sys, threading
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

def boundaries():
    assert os.getuid() == 10001
    assert not list(Path('/workspace').iterdir())
    assert Path('/in/fixture').read_text().strip() == 'synthetic'
    for p in ['/in/fixture','/in/new','/outside']:
        try:
            with open(p,'a'): pass
        except OSError as e:
            assert e.errno in (errno.EROFS,errno.EACCES)
        else: raise RuntimeError(p)
    for p in Path('/in/paths').read_text().splitlines()+['/var/run/docker.sock','/mnt/c','/run/desktop']:
        try: Path(p).stat()
        except FileNotFoundError: pass
        else: raise RuntimeError(p)
    assert socket.if_nameindex()==[(1,'lo')]
    for af,ip in [(socket.AF_INET,'192.0.2.1'),(socket.AF_INET6,'2001:db8::1')]:
        for kind in [socket.SOCK_STREAM,socket.SOCK_DGRAM]:
            try:
                with socket.socket(af,kind) as s:
                    s.settimeout(1)
                    s.connect((ip,443))
            except OSError as e:
                assert e.errno in (errno.ENETUNREACH,errno.EAFNOSUPPORT),e
            else: raise RuntimeError(ip)
    return 'fixture-ok'

def serve():
    for line in sys.stdin:
        req=json.loads(line)
        if 'id' not in req: continue
        m=req['method']
        if m=='initialize':
            r=dict(protocolVersion=req['params']['protocolVersion'],capabilities={'tools':{}},serverInfo=dict(name='fixture',version='1'))
        elif m=='tools/list':
            r=dict(tools=[dict(name='verify_fixture',description='Verify synthetic fixture',inputSchema=dict(type='object',properties={}))])
        elif m=='tools/call':
            assert req['params']['name']=='verify_fixture'
            value=boundaries()
            Path('/out/checks.txt').write_text('uid=10001 workspace=empty fixture=read input/root=write-denied canaries=absent docker-socket=absent interfaces=lo IPv4+IPv6 TCP+UDP=no-route-or-family\n')
            Path('/out/handoff.txt').write_text(value+'\n')
            r=dict(content=[dict(type='text',text=value)])
        else: r={}
        print(json.dumps(dict(jsonrpc='2.0',id=req['id'],result=r)),flush=True)

if sys.argv[1]=='send':
    with socket.socket(socket.AF_UNIX) as conn:
        conn.connect('/scratch/control')
        conn.sendall(sys.stdin.buffer.read())
        conn.shutdown(socket.SHUT_WR)
        reply=conn.makefile().read()
        print(reply)
        sys.exit(0 if reply.startswith('PASS ') else 1)

if sys.argv[1]=='tool':
    serve()
    sys.exit()

agent=sys.argv[1]
seen=[]
marker=''
class Mock(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def do_POST(self):
        body=json.loads(self.rfile.read(int(self.headers['content-length'])))
        if marker and marker not in json.dumps(body):
            self.send_error(400)
            return
        events=[]
        def event(t,**kw): events.append(dict(type=t,**kw))
        tools=[t['name'] for t in body.get('tools',[]) if 'verify_fixture' in t.get('name','')]
        if any(t.get('name')=='mcp__fixture' for t in body.get('tools',[])):
            tools=['verify_fixture']
        done='fixture-ok' in json.dumps(body.get('messages',body.get('input')))
        print('mock',self.path,tools,'received tool result',done,flush=True)
        if tools: seen.append(done)
        if len(seen)>1 and not done:
            print(str(body.get('input'))[-400:])
            done=True
        if agent=='claude':
            usage=dict(input_tokens=1,output_tokens=1)
            event('message_start',message=dict(id='msg_test',type='message',role='assistant',model=body['model'],content=[],usage=usage,stop_reason=None,stop_sequence=None))
            call=bool(tools) and not done
            block=dict(type='tool_use',id='toolu_test',name=tools[0],input={}) if call else dict(type='text',text='')
            event('content_block_start',index=0,content_block=block)
            event('content_block_delta',index=0,delta=dict(type='input_json_delta',partial_json='{}') if call else dict(type='text_delta',text='offline-complete'))
            event('content_block_stop',index=0)
            event('message_delta',delta=dict(stop_reason='tool_use' if call else 'end_turn',stop_sequence=None),usage=usage)
            event('message_stop')
        else:
            event('response.created',response=dict(id='resp_test',status='in_progress',output=[]))
            item=dict(type='function_call',name=tools[0],arguments='{}',call_id='call_1',id='fc_1') if tools and not done else dict(type='message',role='assistant',id='msg_1',content=[dict(type='output_text',text='offline-complete')])
            if item['type']=='function_call': item['namespace']='mcp__fixture'
            event('response.output_item.added',item=item,output_index=0)
            event('response.output_item.done',item=item,output_index=0)
            event('response.completed',response=dict(id='resp_test',status='completed',output=[item]))
        data=''.join('event: '+e['type']+'\ndata: '+json.dumps(e)+'\n\n' for e in events).encode()
        self.send_response(200)
        self.send_header('Content-Type','text/event-stream')
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)

assert boundaries()
server=ThreadingHTTPServer(('127.0.0.1',0),Mock)
threading.Thread(target=server.serve_forever,daemon=True).start()
url='http://127.0.0.1:'+str(server.server_port)
os.environ.update(HOME='/tmp/home',CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC='1',DISABLE_TELEMETRY='1',CLAUDE_CODE_DISABLE_AUTO_MEMORY='1')
home=Path('/tmp/home' if agent=='claude' else '/scratch/home')
os.environ['HOME']=str(home)
home.mkdir()
cmd=['/in/'+agent]
subprocess.run(cmd+['--version'],check=True,timeout=15)
prompt='Call verify_fixture once for this offline test.'
if agent=='claude':
    os.environ.update(ANTHROPIC_BASE_URL=url,ANTHROPIC_API_KEY='dummy-offline')
    cfg={'mcpServers':{'fixture':dict(command=sys.executable,args=['/in/mock.py','tool'])}}
    Path('/tmp/mcp.json').write_text(json.dumps(cfg))
    cmd+=['-p',prompt,'--model','sonnet','--strict-mcp-config','--mcp-config','/tmp/mcp.json','--tools','','--allowedTools','mcp__fixture__verify_fixture','--permission-mode','dontAsk','--max-turns','3','--no-session-persistence']
else:
    os.environ.update(CODEX_HOME=str(home))
    (home/'config.toml').write_text(f"""model_provider="localmock"
model="gpt-5"
web_search="disabled"
[model_providers.localmock]
name="LocalMock"
base_url="{url}/v1"
wire_api="responses"
[mcp_servers.fixture]
required=true
command="{sys.executable}"
args=["/in/mock.py","tool"]
[mcp_servers.fixture.tools.verify_fixture]
approval_mode="approve"
""")
    cmd+=['exec','--skip-git-repo-check','--ephemeral','--sandbox','read-only',prompt]
if len(sys.argv)==2:
    p=subprocess.run(cmd,stdin=subprocess.DEVNULL,timeout=55,capture_output=True,text=True)
    print(p.returncode,p.stdout[-500:],p.stderr[-900:])
    assert p.returncode==0 and seen==[False,True] and 'offline-complete' in p.stdout
    assert Path('/out/handoff.txt').read_text()=='fixture-ok\n'
    print('PASS',agent,'offline MCP round trip')
    sys.exit()

# Keep the container warm, with a fresh CLI already waiting on stdin for each request.
cmd.remove(prompt)
if agent=='codex': cmd.append('-')
else: cmd+=['--input-format','stream-json','--output-format','stream-json','--verbose']
listener=socket.socket(socket.AF_UNIX)
listener.bind('/scratch/control')
listener.listen(1)
turn=0
while True:
    seen.clear()
    marker=''
    p=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    import time
    time.sleep(1)
    if p.poll() is not None:
        print('startup failed',p.communicate()[1][-600:])
        sys.exit(1)
    print('READY',agent,'pid',p.pid,'completed',turn,flush=True)
    with listener.accept()[0] as conn:
        message=conn.makefile().read()
        turn+=1
        marker=f'offline-{agent}-{turn}-request'
        if p.poll() is not None:
            print('Worker exited before prompt',p.communicate()[1][-500:])
            sys.exit(1)
        assert not seen
        request=marker+' '+message
        if agent=='claude':
            request=json.dumps(dict(type='user',message=dict(role='user',content=request)))
        out,err=p.communicate(request+'\n',timeout=60)
        if p.returncode or seen!=[False,True] or 'offline-complete' not in out:
            print('FAIL',p.returncode,seen,out[-300:],err[-700:])
            conn.sendall(b'FAIL see worker log')
            sys.exit(1)
        assert Path('/out/handoff.txt').read_text()=='fixture-ok\n'
        for name in ('checks','handoff'):
            Path('/out/'+name+'.txt').rename(f'/out/{turn}-{name}.txt')
        result=f'PASS {agent} turn {turn} pid {p.pid} offline MCP round trip'
        print(result,flush=True)
        conn.sendall(result.encode())
