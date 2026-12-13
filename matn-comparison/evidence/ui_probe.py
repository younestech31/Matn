"""Local file UI characterization with synthetic data only; no network, no repository writes."""
import hashlib,json,os,pathlib,re,sys,tempfile,zipfile
from xml.etree import ElementTree as ET
from playwright.sync_api import sync_playwright, expect
root=pathlib.Path(sys.argv[1] if len(sys.argv)>1 else '/home/user/Matn')
url=(root/'Matn-Editor.html').as_uri()
synthetic_type={'contractType':{'contractTypeId':'synthetic_type','title':'SYNTHETIC TYPE','clauseCodes':['SYNTHETIC.FIRST']},'clauses':[{'clauseCode':'SYNTHETIC.FIRST','sectionId':'first','title':'SYNTHETIC','text':'SYNTHETIC'}],'variables':[]}
project={'format':'matn-document','version':1,'document':{'title':'SYNTHETIC PROJECT','ref':'SYNTHETIC-001','sample':True,'fields':[{'id':'price','label':'SYNTHETIC PRICE','kind':'money','group':'SYNTHETIC','required':True,'value':'9000000'}],'sections':[{'id':'parties','title':'SYNTHETIC PARTIES','text':'SYNTHETIC-PARTIES {{price}}','align':'right'},{'id':'payment','title':'SYNTHETIC PAYMENT','text':'SYNTHETIC-PAYMENT {{price}}','align':'right'}]}}
def upload(page,selector,payload):
    page.locator(selector).set_input_files({'name':'synthetic.json','mimeType':'application/json','buffer':json.dumps(payload).encode()})
def click(page,action): page.locator(f'[data-act="{action}"]:visible').first.click()
def snapshot(page):
    return page.evaluate('''async () => {const db=await new Promise((ok,no)=>{const q=indexedDB.open('Matn_Studio_v1',3);q.onsuccess=()=>ok(q.result);q.onerror=()=>no(q.error)}); const rows=async n=>await new Promise((ok,no)=>{const q=db.transaction(n).objectStore(n).getAll();q.onsuccess=()=>ok(q.result);q.onerror=()=>no(q.error)}); const d=await rows('drafts'),j=await rows('exportJobs'),a=await rows('artifacts'); const active=d.find(x=>x.doc.ref==='SYNTHETIC-001'); db.close();return {jobs:j.map(x=>({id:x.id,copyRole:x.copyRole,status:x.status,sha256:x.sha256,documentRole:x.documentRole||null})),artifacts:a.map(x=>({id:x.id,copyRole:x.copyRole,sha256:x.sha256,documentRole:x.documentRole||null})),events:active?.events.map(x=>({copyRole:x.copyRole,sha256:x.sha256,documentRole:x.documentRole||null}))||[]};}''')
def mark_pending(page):
    page.evaluate('''async () => {const db=await new Promise((ok,no)=>{const q=indexedDB.open('Matn_Studio_v1',3);q.onsuccess=()=>ok(q.result);q.onerror=()=>no(q.error)}); await new Promise((ok,no)=>{const tx=db.transaction('exportJobs','readwrite');const s=tx.objectStore('exportJobs');const q=s.getAll();q.onsuccess=()=>{for(const x of q.result){if(x.key && x.copyRole==='extract'){x.status='pending';x.sha256='';s.put(x);}}};tx.oncomplete=()=>ok();tx.onerror=()=>no(tx.error)});db.close();}''')
def inspect(path):
    raw=path.read_bytes(); ns={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
    with zipfile.ZipFile(path) as z: root=ET.fromstring(z.read('word/document.xml'))
    text=''.join(t.text or '' for t in root.findall('.//w:t',ns)); compact=re.sub(r'\s+','',text)
    return {'sha256':hashlib.sha256(raw).hexdigest(),'paymentMarker':'SYNTHETIC-PAYMENT' in text,'priceValue':'9000000,00' in compact,'redactionMarker':'حقول محجوبة' in text,'extractTitle':'مستخرج مطابق' in text,'saleTitle':'شهادة بيع' in text}
def download(page,action,out):
    with page.expect_download() as pending: click(page,action)
    d=pending.value; d.save_as(out); return inspect(out)
with sync_playwright() as p, tempfile.TemporaryDirectory() as tmp:
    explicit=os.environ.get('CHROMIUM_EXECUTABLE') or '/opt/playwright/browsers/chromium-1247/chrome-linux64/chrome'
    browser=p.chromium.launch(headless=True,**({'executable_path':explicit} if pathlib.Path(explicit).exists() else {}))
    context=browser.new_context(accept_downloads=True); page=context.new_page(); network=[]
    page.on('request',lambda r: network.append(r.url) if r.url.startswith(('http:','https:','ws:','wss:')) else None)
    page.goto(url); page.wait_for_selector('html[data-ready=true]')
    upload(page,'#importContractTypeInput',synthetic_type)
    page.locator('[data-act=useTemplate][data-v="type:synthetic_type"]:visible').wait_for()
    before=page.locator('[data-act=useTemplate][data-v="type:synthetic_type"]:visible').count()==1
    page.reload(); page.wait_for_selector('html[data-ready=true]'); click(page,'new')
    after=page.locator('[data-act=useTemplate][data-v="type:synthetic_type"]:visible').count()==1
    page.keyboard.press('Escape')
    upload(page,'#import',project); expect(page.locator('#docName')).to_contain_text('SYNTHETIC PROJECT')
    click(page,'preview'); page.locator('#docRoleSelect').select_option('EXTRACT'); expect(page.locator('#previewPaper')).to_contain_text('حقول محجوبة')
    first=download(page,'previewWord',pathlib.Path(tmp)/'first.docx')
    page.locator('#docRoleSelect').select_option('SALE_CERT'); expect(page.locator('#previewPaper')).to_contain_text('شهادة بيع')
    second=download(page,'previewWord',pathlib.Path(tmp)/'second.docx')
    page.wait_for_timeout(200); state=snapshot(page)
    page.keyboard.press('Escape'); mark_pending(page); click(page,'history'); click(page,'receipts')
    resumed=download(page,'resumeJob',pathlib.Path(tmp)/'resumed.docx')
    page.wait_for_timeout(200); final=snapshot(page)
    result={'target':'b996cfe8fa240a3be9347b53b839c648d5016d58','kind':'local synthetic browser characterization; not an acceptance pass','probes':[{'id':'Q17','gap':'G01','result':{'importedTypeVisibleBeforeReload':before,'importedTypeVisibleAfterReload':after}},{'id':'Q18','gap':'G05','result':{'first':first,'second':second,'jobCount':len(state['jobs']),'artifactCount':len(state['artifacts']),'events':state['events'],'jobHasDocumentRole':bool(state['jobs'][0].get('documentRole')),'artifactHasDocumentRole':bool(state['artifacts'][0].get('documentRole')),'jobCopyRole':state['jobs'][0]['copyRole'],'artifactCopyRole':state['artifacts'][0]['copyRole'],'artifactHashEqualsFirst':state['artifacts'][0]['sha256']==first['sha256'],'artifactHashEqualsSecond':state['artifacts'][0]['sha256']==second['sha256'],'resumed':resumed,'artifactHashStillFirstAfterResume':final['artifacts'][0]['sha256']==first['sha256'],'jobHashEqualsResumed':final['jobs'][0]['sha256']==resumed['sha256'],'externalRequests':len(network)}}]}
    print(json.dumps(result,ensure_ascii=False,indent=2)); browser.close()
