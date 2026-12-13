#!/usr/bin/env python3
"""Build a dry RTL report from report.md; no repository modifications."""
import base64
import hashlib
import html
import json
import re
from pathlib import Path
import mistune
from bs4 import BeautifulSoup

ROOT=Path(__file__).resolve().parent
REPO=Path('/home/user/Matn')
COMMIT='b996cfe8fa240a3be9347b53b839c648d5016d58'
MD=ROOT/'report.md'
raw=MD.read_text(encoding='utf-8')
def source(match):
    path,first,last=match.group(1),match.group(2),match.group(3)
    anchor=f'L{first}'+(f'-L{last}' if last else '')
    label=f'{path}:{first}'+(f'–{last}' if last else '')
    return f'[{label}](https://github.com/younestech31/Matn/blob/{COMMIT}/{path}#{anchor})'
expanded=re.sub(r'\[\[([^\]:]+):(\d+)(?:-(\d+))?\]\]',source,raw)
if expanded!=raw: MD.write_text(expanded,encoding='utf-8')
body=mistune.create_markdown(plugins=['table'],escape=False)(expanded)
soup=BeautifulSoup(body,'html.parser')
for tag in soup.find_all('code'):
    if tag.parent.name=='pre': continue
    tag['dir']='ltr'; tag['class']=tag.get('class',[])+['ltr']
for tag in soup.find_all('pre'):
    tag['dir']='ltr'; tag['class']=tag.get('class',[])+['codeblock']
for tag in soup.find_all('a',href=True):
    href=tag['href']
    if href.startswith('https://github.com/younestech31/Matn/blob/'):
        tag['class']=tag.get('class',[])+['source-link']; tag['dir']='ltr'
        tag['target']='_blank'; tag['rel']='noopener noreferrer'
    elif href.startswith('https://'):
        tag['target']='_blank'; tag['rel']='noopener noreferrer'
    elif href.startswith('#'):
        tag['class']=tag.get('class',[])+['internal']
    elif href.startswith('reference/'):
        tag['class']=tag.get('class',[])+['reference-link']
    elif href.startswith('evidence/'):
        tag['class']=tag.get('class',[])+['evidence-link']
for i,tag in enumerate(soup.find_all('h2')):
    if i>0: tag['class']=tag.get('class',[])+['section-start']
for tag in soup.find_all('table'):
    wrapper=soup.new_tag('div',attrs={'class':'table-wrap'}); tag.wrap(wrapper)
    for tr in tag.find_all('tr'):
        for td in tr.find_all('td'):
            if td.get_text(strip=True) in {'P0','P1','Observed','Inferred','Unknown','جزئي','غير موجود','موجود'}:
                td['class']=td.get('class',[])+['status']
for tag in soup.find_all('h3'):
    text=tag.get_text(strip=True)
    if re.match(r'^G\d{2}',text): tag['class']=tag.get('class',[])+['gap']

fontdir=ROOT/'assets'
fontfiles=[(400,'Qw3CZRtWPQCuHme67tEYUIx3Kh0PHR9N6Ys43PWrfQ.woff2','U+0600-06FF, U+0750-077F, U+0870-0891, U+0897-08E1, U+08E3-08FF, U+200C-200E, U+2010-2011, U+204F, U+2E41, U+FB50-FDFF, U+FE70-FE74, U+FE76-FEFC'),(400,'Qw3CZRtWPQCuHme67tEYUIx3Kh0PHR9N6Ys93PU.woff2','U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, U+0308, U+0329, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD'),(700,'Qw3NZRtWPQCuHme67tEYUIx3Kh0PHR9N6YOG-eCRXMR5Kw.woff2','U+0600-06FF, U+0750-077F, U+0870-0891, U+0897-08E1, U+08E3-08FF, U+200C-200E, U+2010-2011, U+204F, U+2E41, U+FB50-FDFF, U+FE70-FE74, U+FE76-FEFC'),(700,'Qw3NZRtWPQCuHme67tEYUIx3Kh0PHR9N6YOG-eCUXMQ.woff2','U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, U+0308, U+0329, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD')]
fontcss=''
for weight,name,unicode in fontfiles:
    data=base64.b64encode((fontdir/name).read_bytes()).decode('ascii')
    fontcss+=f"@font-face{{font-family:'IBM Plex Sans Arabic';font-style:normal;font-weight:{weight};font-display:swap;src:url(data:font/woff2;base64,{data}) format('woff2');unicode-range:{unicode};}}\n"
license=(ROOT/'FONT-LICENSE.txt').read_text(encoding='utf-8')
(ROOT/'FONT-LICENSE.txt').write_text(license,encoding='utf-8')
css='''
:root{color-scheme:light;--ink:#172b34;--muted:#53646b;--line:#d9e1e3;--soft:#f4f7f7;--accent:#0c655f;--warning:#8b4b22}
*{box-sizing:border-box}html{background:#edf1f1;scroll-behavior:smooth}body{margin:0;color:var(--ink);font-family:'IBM Plex Sans Arabic','DejaVu Sans',Tahoma,Arial,sans-serif;font-size:15px;line-height:1.85;direction:rtl;unicode-bidi:plaintext}main{max-width:1060px;margin:30px auto;background:#fff;padding:42px 48px 38px;border:1px solid #dce3e3;box-shadow:0 6px 28px #203b3b0a}h1,h2,h3{line-height:1.45;color:#153c3c;font-weight:700;letter-spacing:0}h1{margin:0 0 18px;font-size:30px;max-width:920px}h2{font-size:23px;margin:42px 0 18px;padding-bottom:8px;border-bottom:2px solid var(--accent)}h3{font-size:18px;margin:25px 0 10px}h3.gap{border-right:4px solid var(--accent);padding-right:11px}p{margin:11px 0}strong{font-weight:700}ul,ol{padding-right:24px;margin:11px 0}li{margin:4px 0}a{color:var(--accent);text-decoration:underline;text-underline-offset:3px}a:hover{color:#073d39}blockquote{margin:18px 0;padding:14px 18px;background:#edf6f4;border-right:4px solid var(--accent);color:#24433f}blockquote p{margin:0}code{font-family:'DejaVu Sans Mono',monospace;font-size:.88em;background:#edf2f2;border:1px solid #e0e8e8;border-radius:3px;padding:1px 4px;white-space:normal;overflow-wrap:anywhere;unicode-bidi:isolate}code.ltr{direction:ltr}pre{background:#172b34;color:#edf6f5;padding:15px 18px;overflow:auto;border-radius:4px;font-size:12px;line-height:1.6;white-space:pre;unicode-bidi:plaintext}pre code{background:none;border:none;color:inherit;padding:0;white-space:pre}table{border-collapse:collapse;width:100%;margin:14px 0 18px;table-layout:fixed;font-size:13px;line-height:1.65}th,td{border:1px solid var(--line);padding:8px 10px;vertical-align:top;text-align:right;overflow-wrap:anywhere}th{background:#e9f1f0;color:#153c3c;font-weight:700}tbody tr:nth-child(even){background:#f8faf9}td.status{font-weight:700;color:var(--warning)}.table-wrap{overflow:auto}.source-link{direction:ltr;unicode-bidi:isolate;font-family:'DejaVu Sans Mono',monospace;font-size:.85em;overflow-wrap:anywhere}.footer{margin-top:35px;border-top:1px solid var(--line);padding-top:12px;color:var(--muted);font-size:12px}a[id]{scroll-margin-top:20px}.codeblock{direction:ltr;text-align:left}
@media(max-width:760px){html{background:white}main{margin:0;padding:22px 18px;border:0;box-shadow:none}h1{font-size:25px}h2{font-size:21px}h3{font-size:17px}body{font-size:14px}table{font-size:12px}th,td{padding:6px 7px}}
@page{size:A4;margin:15mm 14mm 17mm} @media print{html,body{background:white}body{font-size:10.2pt;line-height:1.55}main{max-width:none;margin:0;padding:0;border:0;box-shadow:none}h1{font-size:23pt;margin-bottom:12pt}h2{font-size:17pt;margin:24pt 0 10pt}h2.section-start{break-before:page}h3{font-size:13pt;margin:15pt 0 7pt;break-after:avoid}h3.gap{break-after:avoid}p,li{orphans:3;widows:3}table{font-size:8.6pt;margin:8pt 0 10pt;line-height:1.45}th,td{padding:5pt 6pt}thead{display:table-header-group}tr{break-inside:avoid}.table-wrap{overflow:visible}blockquote{margin:12pt 0;padding:8pt 11pt}pre{font-size:8pt;white-space:pre-wrap;overflow-wrap:anywhere}a{color:#0c655f;text-decoration:none}.footer{font-size:8pt}a[id]{scroll-margin-top:0}}
'''
license_comment=html.escape(license).replace('--','—')
html_doc=f'''<!doctype html><html lang="ar-DZ" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light"><title>مَتْن — مقارنة فعلية بالدراسة السلوكية</title><style>{fontcss}{css}</style></head><body><main>{soup}</main><footer class="footer" style="max-width:1060px;margin:0 auto 24px;text-align:center">مقارنة فنية جافة · بيانات اصطناعية فقط · الالتزام b996cfe8 · 13 ديسمبر 2026</footer><!-- Embedded IBM Plex Sans Arabic font license:\n{license_comment}\n--></body></html>'''
(ROOT/'report.html').write_text(html_doc,encoding='utf-8')
(ROOT/'evidence/html-build.json').write_text(json.dumps({'target':COMMIT,'html':'report.html','markdown':'report.md','embeddedFonts':4,'externalAssets':0,'sourceLinks':len(soup.find_all('a',class_='source-link')),'anchors':len(soup.find_all('a',id=True))},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print('HTML',len(html_doc),'source links',len(soup.find_all('a',class_='source-link')))
