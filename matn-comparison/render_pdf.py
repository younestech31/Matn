#!/usr/bin/env python3
"""Render report.html offline and verify the PDF; no repository modifications."""
import json
import os
import re
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
from pypdf import PdfReader
ROOT=Path(__file__).resolve().parent
scratch=Path(os.environ.get('MATN_REPORT_SCRATCH',tempfile.gettempdir())); scratch.mkdir(parents=True,exist_ok=True)
with sync_playwright() as p:
    explicit=os.environ.get('CHROMIUM_EXECUTABLE') or '/opt/playwright/browsers/chromium-1247/chrome-linux64/chrome'
    browser=p.chromium.launch(headless=True,**({'executable_path':explicit} if Path(explicit).exists() else {}))
    page=browser.new_page(viewport={'width':1300,'height':900},device_scale_factor=1)
    errors=[]; network=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.on('request',lambda r:network.append(r.url) if r.url.startswith(('http:','https:','ws:','wss:')) else None)
    page.goto((ROOT/'report.html').as_uri(),wait_until='load')
    page.evaluate('document.fonts.ready')
    page.screenshot(path=str(scratch/'matn-comparison-cover.png'),full_page=False)
    page.locator('a[id="gaps"]').scroll_into_view_if_needed()
    page.screenshot(path=str(scratch/'matn-comparison-gaps.png'),full_page=False)
    page.pdf(path=str(ROOT/'report.pdf'),format='A4',prefer_css_page_size=True,print_background=True,display_header_footer=True,header_template='<div></div>',footer_template='<div style="width:100%;text-align:center;font-size:8px;color:#52656a;font-family:Arial">Matn comparison · <span class="pageNumber"></span> / <span class="totalPages"></span></div>',margin={'top':'15mm','right':'14mm','bottom':'17mm','left':'14mm'})
    overflow=page.evaluate('document.documentElement.scrollWidth > window.innerWidth')
    browser.close()
reader=PdfReader(str(ROOT/'report.pdf'))
texts=[page.extract_text() or '' for page in reader.pages]
alltext='\n'.join(texts)
markers={'G05':'G05' in alltext,'G02':'G02' in alltext,'Q18':'Q18' in alltext,'A03':'A03' in alltext,'SHA':'SHA' in alltext,'Arabic':bool(re.search('[\u0600-\u06ff]',alltext))}
result={'pages':len(reader.pages),'bytes':(ROOT/'report.pdf').stat().st_size,'externalRequests':len(network),'pageErrors':errors,'overflow':overflow,'markers':markers,'title':reader.metadata.title if reader.metadata else None,'firstPageTextCharacters':len(texts[0]) if texts else 0}
(ROOT/'evidence/pdf-check.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result,ensure_ascii=False,indent=2))
