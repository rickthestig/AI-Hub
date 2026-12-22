"""Contract rehearsal before approval (hub 1.177.0; P1 CONTRACTS of the ranked proposals, docs/orchestration-roadmap.md; docs/contracts.md).

A project that serves an API or a schema to other projects keeps its contract in `contracts/provides.json`: endpoints (or tables, messages) and
the fields each returns with their type. A project that uses it says so in `contracts/uses/<name>.json`: the provider (its project id), the
fields it relies on per endpoint, the test that relies on them, and optionally the name of one of its scheduled tests to rehearse with.

For a proposed change to the provider, the hub compares the candidate contract with the current one, and every consumer's expectations with
the candidate: a removed endpoint, a removed field or a changed type that a consumer uses names that consumer and its test before anyone
approves (Approvals shows it on the change). Consumers are found through the project graph's uses (hubstore/graph.py, impact map) and their
own uses files. A consumer without a uses file, one whose file cannot be read, or one whose rehearsal could not run is marked unverified,
never passed.

A rehearsal (contracts_rehearse) runs the consumer's scheduled test on its own computer in a disposable container without network (the
scheduled-test runner, hubstore/maint_tests.py), on its latest revision with the candidate contract laid over it at
contracts/candidate/<provider>.json. Nothing is sent to a running service: no production service receives test traffic.
New tables only; plain SQL."""
import hashlib, json, time
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.lookups import _manifest, project

CONTRACT='contracts/provides.json'
USES_DIR='contracts/uses/'
OVERLAY_DIR='contracts/candidate/'
FILE_MAX=256*1024
TYPES=('string','number','integer','boolean','object','array','null','any')

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS ct_runs(change TEXT NOT NULL,consumer TEXT NOT NULL,run TEXT NOT NULL,schedule TEXT NOT NULL,created REAL NOT NULL,
  PRIMARY KEY(change,consumer));
 ''')

def _text(c,h):
 if not h: return None
 from hubstore.deps import _dp_blob
 try: return _dp_blob(h)
 except Exception: return None
def _json(text):
 if text is None: return None,'missing'
 if len(text)>FILE_MAX: return None,'too large'
 try: d=json.loads(text)
 except ValueError as e: return None,'not JSON: '+_cut(str(e),80)
 return (d,'') if isinstance(d,dict) else (None,'not an object')
def _fields(contract):
 """{endpoint: {field: type}} from a contract (endpoints: {name: {response|fields: {field: type}}}); nested objects flatten to a.b."""
 out={}
 for name,spec in (contract.get('endpoints') or {}).items():
  if not isinstance(spec,dict): continue
  body=spec.get('response',spec.get('fields',{}))
  flat={}
  def walk(prefix,v):
   if isinstance(v,dict):
    for k,x in v.items(): walk(prefix+'.'+k if prefix else k,x)
   else: flat[prefix]=str(v).lower() if str(v).lower() in TYPES else 'any'
  if isinstance(body,dict): walk('',body)
  out[str(name)]=flat
 return out
def diff_contracts(old,new):
 """What changed from contract old to new: [{endpoint, field, change: endpoint_removed | removed | type_changed | added, before, after}]."""
 a,b=_fields(old or {}),_fields(new or {}); out=[]
 for ep in sorted(a):
  if ep not in b: out.append(dict(endpoint=ep,field='',change='endpoint_removed',before='',after='')); continue
  for f,t in sorted(a[ep].items()):
   if f not in b[ep]: out.append(dict(endpoint=ep,field=f,change='removed',before=t,after=''))
   elif b[ep][f]!=t and 'any' not in (t,b[ep][f]): out.append(dict(endpoint=ep,field=f,change='type_changed',before=t,after=b[ep][f]))
  for f in sorted(set(b[ep])-set(a[ep])): out.append(dict(endpoint=ep,field=f,change='added',before='',after=b[ep][f]))
 for ep in sorted(set(b)-set(a)): out.append(dict(endpoint=ep,field='',change='endpoint_added',before='',after=''))
 return out
def _breaks(uses,changes,new):
 """A consumer's broken expectations against the new contract."""
 nf=_fields(new or {}); out=[]
 for ep,spec in (uses.get('endpoints') or {}).items():
  if not isinstance(spec,dict): continue
  test=str(spec.get('test') or uses.get('test') or '')
  if ep not in nf:
   out.append(dict(endpoint=ep,field='',change='endpoint_removed',test=test)); continue
  for f in spec.get('fields') or []:
   f=str(f)
   ch=next((x for x in changes if x['endpoint']==ep and x['field']==f and x['change'] in ('removed','type_changed')),None)
   if ch or f not in nf[ep]: out.append(dict(endpoint=ep,field=f,change=ch['change'] if ch else 'removed',before=ch['before'] if ch else '',after=ch['after'] if ch else '',test=test))
 return out

def _candidate(c,pid,change):
 """(latest revision, current contract text, candidate contract text) for a proposed change, or for the latest revision when change is ''."""
 from hubstore import proposals as _cr
 p=project(c,pid); rev=p['revision']; man=_manifest(c,pid,rev) if rev else {}
 cur=_text(c,man.get(CONTRACT))
 if not change: return rev,cur,cur
 row=_cr._cr_proposal(c,change.removeprefix('change:'))
 if not row or row['project']!=pid: raise ValueError('No such proposed change for this project')
 latest,current,manifest,texts,done,conflicts=_cr._cr_try(c,pid,row['base_rev'],json.loads(row['edits']))
 if CONTRACT in texts: cand=texts[CONTRACT]
 elif CONTRACT in manifest: cand=_text(c,manifest[CONTRACT])
 else: cand=None
 return latest,cur,cand
def _consumers(c,pid,auth):
 """Projects that use this one: through the project graph's uses, or by a uses file naming it. Hidden projects are left out."""
 from hubstore import impact as _im
 seen=_im._seen(c,auth); names=_im._names(c); found={}
 try:
  ctx={}
  prov={(x.get('eco'),x.get('name')) for x in _im._current(c,pid,ctx)[2]['provides'] if isinstance(x,dict)}
  for other in _im._projects(c):
   if other==pid or not _im._ok(seen,other): continue
   uses=_im._current(c,other,ctx)[2]['uses']
   if any(k in uses for k in prov): found[other]='graph'
 except Exception: pass
 for r in c.execute('SELECT id,revision FROM projects'):
  if r['id']==pid or not _im._ok(seen,r['id']) or not r['revision']: continue
  man=_manifest(c,r['id'],r['revision'])
  for path,h in man.items():
   if path.startswith(USES_DIR) and path.endswith('.json'):
    d,_e=_json(_text(c,h))
    if d and str(d.get('provider') or '')==pid: found[r['id']]=found.get(r['id'],'uses file')
 return [(x,names.get(x,x),how) for x,how in sorted(found.items())]
def _uses_of(c,consumer,pid):
 r=project(c,consumer); man=_manifest(c,consumer,r['revision']) if r['revision'] else {}
 for path,h in sorted(man.items()):
  if path.startswith(USES_DIR) and path.endswith('.json'):
   d,err=_json(_text(c,h))
   if d and str(d.get('provider') or '')==pid: return d,path,''
   if err and path==USES_DIR+pid+'.json': return None,path,err
 return None,'',"it has no contracts/uses file naming this project"

def contracts_check(project_id: str,change: str='',auth: str=''):
 """Who a change to this project's contract would break, before approval: the contract's changes (candidate against current) and each
 consumer as breaks (with the endpoint, field and test), ok or unverified (with why). change: a proposed change (change:<id>); '' compares
 nothing and lists the consumers. Rehearsal results, when contracts_rehearse ran, are included."""
 with connect() as c:
  latest,cur,cand=_candidate(c,project_id,change)
  old,_e1=_json(cur); new,_e2=_json(cand)
  if cand is None and cur is None: return dict(project=project_id,change=change,contract=False,changes=[],consumers=[],note='This project has no contracts/provides.json')
  if new is None: return dict(project=project_id,change=change,contract=True,changes=[],consumers=[],note='The candidate contract cannot be read: '+(_e2 or 'missing'))
  changes=diff_contracts(old,new) if old else []
  runs={r['consumer']:dict(r) for r in c.execute('SELECT * FROM ct_runs WHERE change=?',(change,))} if change else {}
  out=[]
  for cid,name,how in _consumers(c,project_id,auth):
   uses,path,err=_uses_of(c,cid,project_id)
   if not uses: out.append(dict(project=cid,name=name,found_by=how,state='unverified',why=err,breaks=[])); continue
   br=_breaks(uses,changes,new)
   e=dict(project=cid,name=name,found_by=how,uses_file=path,state='breaks' if br else 'ok',breaks=br,why='',check=str(uses.get('check') or ''))
   x=runs.get(cid)
   if x:
    m=c.execute('SELECT state,detail FROM mt_runs WHERE id=?',(x['run'],)).fetchone()
    st=m['state'] if m else 'missing'
    e['rehearsal']=dict(state=st,detail=_cut(m['detail'] if m else '',200))
    if st=='failed': e['state']='breaks'; e['why']='Its rehearsal failed'+(f" ({uses.get('check')})" if uses.get('check') else '')
    elif st in ('infra','timed_out','skipped','changed','missed','cancelled'): e['state']='unverified' if not br else 'breaks'; e['why']=e['why'] or f'Its rehearsal could not run ({st})'
   elif not br and e['check']: e['why']='Not rehearsed yet: the fields it uses are still there'
   out.append(e)
 breaking=[x for x in changes if x['change'] in ('removed','type_changed','endpoint_removed')]
 return dict(project=project_id,change=change,contract=True,latest=latest,changes=changes,breaking=len(breaking),consumers=out,
             summary=dict(breaks=sum(1 for x in out if x['state']=='breaks'),ok=sum(1 for x in out if x['state']=='ok'),unverified=sum(1 for x in out if x['state']=='unverified')))

def contracts_rehearse(project_id: str,change: str,by: str='web'):
 """Admin: rehearse a proposed contract change with each consumer that names a scheduled test (check) in its uses file: that test runs on the
 consumer's computer, on its latest revision, in a disposable container without network, with the candidate contract at
 contracts/candidate/<provider>.json. Nothing reaches a running service. Consumers without such a test stay as the static check says."""
 from hubstore import maint_tests as _mt
 if not change: raise ValueError('Name a proposed change (change:<id>)')
 now=time.time(); sent=[]; skipped=[]
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  latest,cur,cand=_candidate(c,project_id,change)
  if cand is None: raise ValueError('The change leaves no contract to rehearse')
  data=cand.encode('utf-8'); h=hashlib.sha256(data).hexdigest()
  if not c.execute('SELECT 1 FROM blobs WHERE hash=?',(h,)).fetchone(): c.execute('INSERT OR IGNORE INTO blobs(hash,data,created) VALUES(?,?,?)',(h,data,now))
  for cid,name,_how in _consumers(c,project_id,''):
   uses,_p,err=_uses_of(c,cid,project_id)
   check=str((uses or {}).get('check') or '')
   if not check: skipped.append(dict(project=cid,name=name,why=err or 'its uses file names no scheduled test')); continue
   s=c.execute("SELECT * FROM mt_schedules WHERE project=? AND check_name=? AND state='on' ORDER BY created LIMIT 1",(cid,check)).fetchone()
   if not s: skipped.append(dict(project=cid,name=name,why=f"it has no scheduled test of {check} turned on")); continue
   s=_mt._row(s); seq=c.execute('SELECT count(*) FROM mt_runs WHERE schedule=?',(s['id'],)).fetchone()[0]
   run=_mt._plan(c,s,now+(seq+1)*1e-3,'contract',now,overlay={OVERLAY_DIR+project_id+'.json':h})
   if run:
    c.execute('INSERT OR REPLACE INTO ct_runs(change,consumer,run,schedule,created) VALUES(?,?,?,?,?)',(change,cid,run,s['id'],now))
    sent.append(dict(project=cid,name=name,run=run))
 return dict(sent=sent,skipped=skipped,report=contracts_check(project_id,change))

def _extras(c,row):
 """Approvals: a proposed change that touches a contract shows who it breaks."""
 try:
  edits=json.loads(row['edits'] or '[]')
  if not any(isinstance(e,dict) and e.get('path')==CONTRACT for e in edits): return {}
 except Exception: return {}
 try: v=contracts_check(row['project'],'change:'+row['id'])
 except Exception: return {}
 broke=[dict(project=x['name'],tests=sorted({b['test'] for b in x['breaks'] if b.get('test')}),fields=[f"{b['endpoint']} {b['field']}".strip() for b in x['breaks']][:5]) for x in v.get('consumers',[]) if x['state']=='breaks']
 return dict(contracts=dict(breaks=broke,unverified=[x['name'] for x in v.get('consumers',[]) if x['state']=='unverified'],ok=v.get('summary',{}).get('ok',0)))
def _hook():
 from hubstore import proposals as _cr, maint_tests as _mt
 if _extras not in _cr.ITEM_EXTRAS: _cr.ITEM_EXTRAS.append(_extras)
_hook()
