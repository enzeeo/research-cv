"""Start a fresh Luna scout per standalone public query, with exactly one keyword tool."""
import json, re, sys
from urllib.parse import urlsplit
from provider_namespace import Namespace
from model_broker import Broker
from paper_sources import approved

class Search:
    spec=dict(type='function',name='search_public_web',description='Find papers on arXiv, Hugging Face Papers or CVF Open Access using the exact keywords once.',inputSchema=dict(type='object',properties={'query':dict(type='string')},required=['query'],additionalProperties=False))
    def __init__(self,query):
        if not re.fullmatch('[A-Za-z0-9][ A-Za-z0-9-]{3,100}',query): raise ValueError('public keywords required')
        self.query=query
        self.rows=[]
        self.called=False
    def run(self,p):
        if self.called or p.get('tool')!=self.spec['name'] or p.get('namespace') or p['arguments']!={'query':self.query}:
            raise ValueError('Unexpected tool or query')
        self.called=True
        ns=Namespace('search',False)
        try:
            proc=ns.launch(['search'])
            try: out,err=proc.communicate(self.query+'\n',timeout=40)
            except Exception:
                proc.kill()
                proc.wait()
                raise
            print(err.strip(),flush=True)
            if proc.returncode: raise RuntimeError('search transport failed')
            self.rows=approved(json.loads(out))
            print('matches',len(self.rows),[urlsplit(r['url']).hostname for r in self.rows],flush=True)
            return json.dumps(self.rows)
        finally: ns.close()

def scout(query):
    tool=Search(query)
    for args in ({'query':'file:///synthetic'},{'query':query,'url':'http://localhost'},{'query':'different query'}):
        try: tool.run(dict(tool='search_public_web',arguments=args))
        except ValueError: continue
        raise RuntimeError('unexpected query accepted')
    b=Broker('scout',True,tool)
    try:
        answer=b.ask('Use search_public_web exactly once with this exact query: '+query+
          '\nReturn a JSON object with key url. Choose the most relevant paper URL exactly as supplied. Prefer CVF proceedings over arXiv over Hugging Face for the same work. Return null for url if none match. No markdown.')
        if tool.called and not tool.rows:
            print('No matching papers on approved sources.')
            return None
        url=json.loads(answer)['url']
        if tool.called and url is None:
            print('No relevant paper selected.')
            return None
        if not tool.called or url not in [r['url'] for r in tool.rows]: raise ValueError('No matching source')
        selected=next(r for r in tool.rows if r['url']==url)
        print('PASS',selected['source'],ascii(selected['title']),ascii(url),flush=True)
        return url
    finally: b.close()
if __name__=='__main__':
    if len(sys.argv)!=2: raise ValueError('one public query')
    scout(sys.argv[1])
