"""Credential-free keyword searches. Queries are never interpreted as URLs."""
import http.client, html, json, os, re, ssl, sys
from urllib.parse import urlsplit, urlencode
from xml.etree import ElementTree
from paper_sources import paper, venue

def get(host,path):
    proxy=urlsplit(os.environ['HTTPS_PROXY'])
    c=http.client.HTTPSConnection(proxy.hostname,proxy.port,timeout=10,context=ssl.create_default_context())
    c.set_tunnel(host,443)
    try:
        c.request('GET',path,headers={'User-Agent':'PublicReferenceLookup/1.0','Accept-Language':'en-US,en;q=0.9','Accept':'application/json,application/atom+xml,text/html'})
        r=c.getresponse()
        print(host,'HTTP',r.status,file=sys.stderr)
        if r.status!=200: raise RuntimeError('index unavailable')
        limit=16777216 if host=='openaccess.thecvf.com' else 2097152
        body=r.read(limit+1)
        if len(body)>limit: raise ValueError('Index response too large')
        print('bounded bytes',len(body),file=sys.stderr)
        return body.decode('utf8','replace')
    finally: c.close()

def clean(text):
    return ' '.join(html.unescape(re.sub('<[^>]*>',' ',text)).split())[:240]

def arxiv(query):
    body=get('export.arxiv.org','/api/query?'+urlencode({'search_query':'all:'+query,'max_results':8}))
    if '<!DOCTYPE' in body: raise ValueError('unexpected document')
    for item in ElementTree.fromstring(body).findall('{*}entry'):
        yield (item.findtext('{*}id','').replace('http://arxiv.org/','https://arxiv.org/'),
               clean(item.findtext('{*}title','')), ' '.join(item.findtext('{*}summary','').split())[:5000])

def huggingface(query):
    items=json.loads(get('huggingface.co','/api/papers/search?'+urlencode({'q':query,'limit':8})))
    if isinstance(items,dict): items=items['papers']
    for item in items:
        record=item.get('paper',item)
        yield 'https://huggingface.co/papers/'+record['id'],clean(record['title']),str(record.get('summary',''))[:5000]

def cvf(query):
    event=venue(query)
    if not event: return
    body=get('openaccess.thecvf.com','/'+event+'?day=all')
    for m in re.finditer(r'<a\s+href="(/content[^"]+_paper\.html)"[^>]*>(.*?)</a>',body,re.S):
        yield 'https://openaccess.thecvf.com'+m[1],clean(m[2]),''

def search(query):
    rows=[]
    completed=0
    topic=re.sub(r'\b(?:CVPR|ICCV|WACV) ?20[0-9]{2}\b','',query,flags=re.I).strip()
    tokens=set(topic.lower().split())
    for engine in ([cvf] if venue(query) else [arxiv,huggingface]):
        try:
            candidates={}
            for url,title,abstract in engine(query):
                entry=paper(url)
                if not entry: continue
                url,source=entry
                text=title.lower()
                hits=sum(word in text for word in tokens)
                if any(num not in text for num in re.findall('[0-9]+',topic)): continue
                if hits<(len(tokens)+1)//2 or not title: continue
                score=(topic.lower() in text,hits)
                candidates[url]=(score,dict(url=url,title=title,source=source,abstract=abstract))
            rows.extend(row for _,row in sorted(candidates.values(),key=lambda x:x[0],reverse=True)[:6])
            completed+=1
        except Exception as exc: print(engine.__name__,type(exc).__name__,file=sys.stderr)
    if not completed: raise RuntimeError('All paper indexes failed')
    return rows

if __name__=='__main__':
    query=sys.stdin.readline(200).strip()
    if not re.fullmatch('[A-Za-z0-9][ A-Za-z0-9-]{3,100}',query): sys.exit(2)
    print(json.dumps(search(query)))
