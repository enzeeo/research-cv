"""Allow only canonical publication records. A source label is not a peer-review claim."""
import re
from urllib.parse import urlsplit

ID=r'[0-9]{2}(?:0[1-9]|1[0-2])\.[0-9]{4,5}(?:v[1-9][0-9]*)?'
CVF=r'/content(?:_|/)(?:CVPR|ICCV|WACV)(?:_)?20[0-9]{2}/html/[A-Za-z0-9_-]+_(?:CVPR|ICCV|WACV)_20[0-9]{2}_paper\.html'

def paper(url):
    if not isinstance(url,str) or len(url)>500 or not re.fullmatch(r'https://[a-z0-9.]+/[A-Za-z0-9./_-]+',url):
        return None
    u=urlsplit(url)
    if u.netloc=='arxiv.org':
        match=re.fullmatch(r'/(abs|pdf)/('+ID+r')(\.pdf)?',u.path)
        if match and (match[1]=='pdf' or not match[3]):
            return 'https://arxiv.org/abs/'+match[2],'arXiv preprint'
    if u.netloc=='huggingface.co' and re.fullmatch('/papers/'+ID,u.path):
        return url,'Hugging Face Papers listing'
    if u.netloc=='openaccess.thecvf.com' and re.fullmatch(CVF,u.path):
        return url,'CVF proceedings'
    return None

def venue(query):
    match=re.search(r'\b(CVPR|ICCV|WACV) ?(20[0-9]{2})\b',query.upper())
    return ''.join(match.groups()) if match else None

def approved(rows):
    result=[]
    for row in rows:
        entry=paper(row.get('url'))
        if not entry or entry[0]!=row['url'] or row.get('source')!=entry[1]:
            raise ValueError('Unexpected paper source')
        result.append(dict(url=entry[0],source=entry[1],title=row['title'][:240]))
    return result
