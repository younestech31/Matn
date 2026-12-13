"""Read-only synthetic characterization; no repository writes, in-memory SQLite only."""
import copy
import json
import pathlib
import sys
sys.dont_write_bytecode = True
root = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else '/home/user/Matn')
sys.path.insert(0, str(root / 'service'))
from engine import Actor, Engine, Refused

actor = Actor('SYNTHETIC-OFFICE', 'SYNTHETIC-WRITER')
project = json.loads((root / 'examples/sale.matn.json').read_text(encoding='utf-8'))
engine = Engine()
engine.db.execute("INSERT INTO member VALUES ('SYNTHETIC-OFFICE','SYNTHETIC-WRITER','writer')")
rows = []
def row(id, gap, **result): rows.append({'id':id,'gap':gap,'result':result})
def outcome(fn):
    try: return {'ok':True,'result':fn()}
    except Refused as e: return {'ok':False,'code':e.code,'details':e.details}

created=engine.handle(actor,'Q-CREATE',{'op':'create','draft':'SYNTHETIC','project':project})
row('Q12','G05', genericExportFromDraft=outcome(lambda:engine.handle(actor,'Q-EXPORT',{'op':'export','draft':'SYNTHETIC','expected':created['rev']}))['ok'], explicitEnforceableDraft=outcome(lambda:engine.export_check(actor,'SYNTHETIC','ENFORCEABLE_COPY','draft')))
validated=engine.transition(actor,'SYNTHETIC','VALIDATED',created['rev'])
row('Q13','G02', enforceableAtValidated=outcome(lambda:engine.export_check(actor,'SYNTHETIC','ENFORCEABLE_COPY','draft'))['ok'], signatureEvidenceParameter='signature' in __import__('inspect').signature(engine.transition).parameters)
signed=engine.transition(actor,'SYNTHETIC','SIGNED',validated['rev'])
new=copy.deepcopy(project); new['document']['ref']='SYNTHETIC-CHANGE'
replaced=engine.handle(actor,'Q-EDIT',{'op':'replace','draft':'SYNTHETIC','expected':signed['rev'],'project':new})
state=engine.db.execute("SELECT state FROM draft WHERE office=? AND draft=?",(actor.office,'SYNTHETIC')).fetchone()['state']
row('Q14','G02', editAfterSignedAccepted=replaced['rev']==4, revisionAfterEdit=replaced['rev'], stateAfterEdit=state, commandReceiptCount=engine.db.execute("SELECT count(*) FROM command_receipt").fetchone()[0], transitionReceipts=engine.db.execute("SELECT count(*) FROM command_receipt WHERE response_json LIKE '%transition%'").fetchone()[0])
row('Q15','G05', tables=[r[0] for r in engine.db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")], exportCommandSupportsRole=outcome(lambda:engine.handle(actor,'Q-ROLE',{'op':'export','draft':'SYNTHETIC','expected':replaced['rev'],'role':'EXTRACT'}))['ok'], exportCommandWithRole=outcome(lambda:engine.handle(actor,'Q-ROLE',{'op':'export','draft':'SYNTHETIC','expected':replaced['rev'],'role':'EXTRACT'})), exportPinFields=list(outcome(lambda:engine.handle(actor,'Q-EXPORT2',{'op':'export','draft':'SYNTHETIC','expected':replaced['rev']}))['result'].keys()))
row('Q16','G09', uiEntityAcceptedByEngine=outcome(lambda:engine.register_person(actor,'SYNTHETIC-P','entity','SYNTHETIC')), companyAcceptedByEngine=outcome(lambda:engine.register_person(actor,'SYNTHETIC-P','company','SYNTHETIC'))['ok'])
engine.close()
print(json.dumps({'target':'b996cfe8fa240a3be9347b53b839c648d5016d58','kind':'read-only characterization; not an acceptance pass','probes':rows},ensure_ascii=False,indent=2))
