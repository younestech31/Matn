#!/usr/bin/env python3
"""Validate local links, source ranges, JSON and manifest hashes; read-only."""
import hashlib,json,re
from pathlib import Path
from urllib.parse import urlparse
from bs4 import BeautifulSoup
ROOT=Path(__file__).resolve().parent
REPO=Path('/home/user/Matn')
html=BeautifulSoup((ROOT/'report.html').read_text(encoding='utf-8'),'html.parser')
ids={x['id'] for x in html.find_all(id=True)}
links=html.find_all('a',href=True); broken=[]; sources=[]
for a in links:
    href=a['href']; parsed=urlparse(href)
    if href.startswith('#'):
        if href[1:] not in ids: broken.append(href)
    elif parsed.scheme:
        if parsed.netloc=='github.com' and '/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/' in parsed.path:
            path=parsed.path.split('/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/',1)[1]
            q=REPO/path
            if not q.exists(): broken.append(href); continue
            m=re.match(r'L(\d+)(?:-L(\d+))?$',parsed.fragment)
            if m:
                start=int(m.group(1)); end=int(m.group(2) or start); total=len(q.read_text(encoding='utf-8').splitlines())
                if start<1 or end<start or end>total: broken.append(href)
                sources.append({'path':path,'start':start,'end':end,'total':total})
    else:
        p=ROOT/parsed.path
        if not p.exists(): broken.append(href)
for f in ['comparison.json','output-mapping.json','field-mapping.json','evidence/probes.json','evidence/engine-probe.json','evidence/ui-probe.json','evidence/manifest-check.json','evidence/html-build.json','evidence/pdf-check.json','evidence/repository.json','evidence/published-page.json']:
    json.loads((ROOT/f).read_text(encoding='utf-8'))
c=json.loads((ROOT/'comparison.json').read_text(encoding='utf-8'))
assert len(c['gaps'])==12 and len(c['acceptance'])==12
assert len(json.loads((ROOT/'field-mapping.json').read_text()))==31
assert len(json.loads((ROOT/'output-mapping.json').read_text()))==38
assert sum(len(json.loads((ROOT/f).read_text())['probes']) for f in ['evidence/probes.json','evidence/engine-probe.json','evidence/ui-probe.json'])==18
manifest=json.loads((ROOT/'manifest.json').read_text(encoding='utf-8'))
for x in manifest['files']:
    p=ROOT/x['path']
    if not p.exists() or hashlib.sha256(p.read_bytes()).hexdigest()!=x['sha256'] or p.stat().st_size!=x['bytes']:
        broken.append('manifest:'+x['path'])
result={'links':len(links),'anchors':len(ids),'sourceLinks':len(sources),'broken':broken,'manifestFiles':len(manifest['files']),'json':'valid','counts':{'gaps':12,'acceptance':12,'fields':31,'outputs':38,'probes':18}}
print(json.dumps(result,ensure_ascii=False,indent=2))
if broken: raise SystemExit(1)
