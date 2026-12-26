"""The clash screen (hub 1.96.0; docs/clashes.md): when two agents change the same lines, a person sees both sides next to each other and picks
what to keep, instead of the second agent's work being refused and lost.

- Keeping: patch_files and checkpoint with merge=true refuse a save that changed lines someone else changed since its base (all or nothing, as
  before). The refusal now also keeps what that save meant to write (every file it touched, as it left them on top of its own base revision),
  unless the hub's teamwork setting clashes is off, the save came from the portal or the hub itself, or the save was a change being approved.
  The agent's answer names the kept clash (clash:<id>). A retry of the same save keeps no second copy. When that agent then saves the same files
  itself (same key and session), each leaves its kept clash (1.228.0), which is dropped as replaced when none is left, so a person never lands
  work the agent already redid. A proposed change
  (hubstore/proposals.py) that no longer applies when someone approves it is kept the same way, and lands as that proposal when settled.
- Seeing: clash_get compares each kept file with the project's latest revision. A file nobody else changed since the base goes in as kept; a
  file both changed that merges line by line needs nothing; a file both changed on the same lines is split into regions (textpatch.merge_regions),
  each with the base text, the project's text and the incoming text side by side; a binary or deleted file on either side is picked whole.
- Picking: clash_pick keeps, for one region (or every region of a file, or a whole file), the project's side, the incoming side, both (either
  order) or a text the person writes. Picks belong to the project's version they were made against: when the project moves on, that file's
  picks are asked again.
- Landing: the clash waits in Approvals (kind clash). A yes (a fresh sign-in, as every approval) lands the picked result as a new revision under
  the key and session that made the clash, with every save check (locks, secret checks) still on; the review rule and the removal guard let it
  through, because a person saw it. Refused until every region is picked. A no drops it. Decisions are kept in approval_decisions and the
  audit trail, and the agent reads the outcome with clashes_mine.
- Who settles: the owner, co-owners and security admins in the portal (Settings, Approvals, and the clash screen /clashes.html); on a hub for
  more than one person whose approvals_by is maintainers, a project's maintainers on their own page too, never for their own key's clash.
Limits: CLASH_BYTES of kept files per clash, CLASHES_OPEN waiting on the hub, CLASHES_PER_KEY per key; a clash waits clash_days (teamwork)
before it expires, and decided ones keep their outcome (not their files) for clashes_mine, the newest CLASHES_KEPT."""
import hashlib, json, secrets, time
from hubstore.approvals import _gone, approvals_decider, approvals_mine_source, approvals_source
from hubstore.db import connect
from hubstore.formats import _cut, clean_path
from hubstore.holders import _key_label, holder as _holder
from hubstore.lookups import _manifest, project
from hubstore.notify import notify_wanted
from hubstore.notify_send import notify_event
from hubstore.places import place_decision
from hubstore.policy import Forbidden
from hubstore.reviews import DIFF_SOURCES, _udiff
from hubstore.revisions import _check_manifest, _commit, _stored_text
from hubstore.save_hooks import APPROVED, Refused, register_after, register_keeper
from hubstore.teamwork import _teamwork_values
from hubstore.textpatch import join_regions, merge_regions, newline

CLASH_BYTES=10*1024*1024; CLASHES_OPEN=200; CLASHES_PER_KEY=50; CLASHES_KEPT=200
SHOW_BYTES=1024*1024    # a file larger than this is picked whole on the screen (its text is not sent)
TEXT_MAX=200000         # characters a person may write for one region
KEEPS=('project','incoming','both','both_incoming_first','text')
KEEP_NAMES=dict(project="the project's side",incoming='the incoming side',both='both, the project\'s first',both_incoming_first='both, the incoming first',text='your own text')
OPEN_STATES=('open','landing')

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS clashes(id TEXT PRIMARY KEY,project TEXT NOT NULL,base_rev INTEGER NOT NULL,against_rev INTEGER NOT NULL,key TEXT NOT NULL DEFAULT '',
  session TEXT NOT NULL DEFAULT '',who TEXT NOT NULL DEFAULT '',summary TEXT NOT NULL DEFAULT '',prompt TEXT NOT NULL DEFAULT '',source TEXT NOT NULL DEFAULT 'save',
  ref TEXT NOT NULL DEFAULT '',sig TEXT NOT NULL DEFAULT '',state TEXT NOT NULL,files INTEGER NOT NULL DEFAULT 0,picks TEXT NOT NULL DEFAULT '{}',created REAL NOT NULL,
  updated REAL NOT NULL,decided_by TEXT NOT NULL DEFAULT '',revision INTEGER,error TEXT NOT NULL DEFAULT '');
 CREATE INDEX IF NOT EXISTS clashes_state ON clashes(state,created);
 CREATE INDEX IF NOT EXISTS clashes_key ON clashes(key,state);
 CREATE TABLE IF NOT EXISTS clash_files(clash TEXT NOT NULL,path TEXT NOT NULL,base_hash TEXT,incoming_hash TEXT,data BLOB,PRIMARY KEY(clash,path));
 ''')

def _sha(b): return hashlib.sha256(b).hexdigest()
def _row(c,ref): return c.execute('SELECT * FROM clashes WHERE id=?',(ref,)).fetchone()
def _ref(id):
 ref=id[6:] if isinstance(id,str) and id.startswith('clash:') else id
 if not isinstance(ref,str) or not ref or len(ref)>40: raise ValueError('Name a clash by its id (clash:…)')
 return ref
def _brief(r):
 return dict(id='clash:'+r['id'],project=r['project'],summary=r['summary'],state=r['state'],base_revision=r['base_rev'],against_revision=r['against_rev'],
             files=r['files'],asked_by=r['who'],session=r['session'],source=r['source'],created=r['created'],updated=r['updated'],revision=r['revision'],
             decided_by=r['decided_by'],error=r['error'],**({'change':'change:'+r['ref']} if r['source']=='change' and r['ref'] else {}))
def _drop_files(c,ref): c.execute('DELETE FROM clash_files WHERE clash=?',(ref,))
def _tidy(c):
 """Expire clashes older than clash_days, and keep the outcome of only the newest CLASHES_KEPT decided ones."""
 days=_teamwork_values(c).get('clash_days',14); now=time.time()
 for (ref,) in c.execute("SELECT id FROM clashes WHERE state='open' AND created<?",(now-days*86400,)).fetchall():
  c.execute("UPDATE clashes SET state='expired',updated=? WHERE id=?",(now,ref)); _drop_files(c,ref)
 c.execute(f"DELETE FROM clashes WHERE state NOT IN {OPEN_STATES} AND id NOT IN (SELECT id FROM clashes WHERE state NOT IN {OPEN_STATES} ORDER BY updated DESC LIMIT ?)",(CLASHES_KEPT,))
 c.execute(f"DELETE FROM clash_files WHERE clash NOT IN (SELECT id FROM clashes WHERE state IN {OPEN_STATES})")

def _sig(project_id,base_rev,key,session,source,ref,files):
 """What tells one kept save from another, so a retry of the same one keeps no second copy: files is (path, incoming hash) pairs."""
 return _sha(json.dumps([project_id,base_rev,key,session,source,ref,sorted(files)]).encode())
# ---- keeping ------------------------------------------------------------------------------------------------------------------------------
def _keep(c,keep,why_off=None):
 """Store one clash from a save's keep payload (patches._clash_payload, revisions._clash_sent). Returns (id, '') or (None, why not)."""
 auth=keep.get('auth') or ''
 if auth in ('','web'): return None,''
 if _teamwork_values(c).get('clashes')=='off': return None,''
 files={clean_path(p):d for p,d in (keep.get('files') or {}).items() if (None if d is None else _sha(d))!=(keep.get('base') or {}).get(p)}
 if not files: return None,''
 size=sum(len(d) for d in files.values() if d is not None)
 if size>CLASH_BYTES: return None,f'it was not kept for a person to settle: more than {CLASH_BYTES>>20} MiB of files'
 meta=keep.get('metadata') or {}; project_id=keep['project']
 sig=_sig(project_id,keep['base_rev'],auth,keep.get('session') or '',keep.get('source'),keep.get('ref') or '',((p,None if d is None else _sha(d)) for p,d in files.items()))
 same=c.execute("SELECT id FROM clashes WHERE sig=? AND state='open'",(sig,)).fetchone()
 if same:
  c.execute('UPDATE clashes SET against_rev=?,updated=? WHERE id=?',(keep['against_rev'],time.time(),same[0])); return same[0],''
 _tidy(c)
 if c.execute("SELECT count(*) FROM clashes WHERE state='open'").fetchone()[0]>=CLASHES_OPEN: return None,f'it was not kept: {CLASHES_OPEN} clashes already wait on this hub'
 if c.execute("SELECT count(*) FROM clashes WHERE state='open' AND key=?",(auth,)).fetchone()[0]>=CLASHES_PER_KEY: return None,f'it was not kept: this key has {CLASHES_PER_KEY} clashes waiting already (clash_withdraw some)'
 ref=secrets.token_hex(6); now=time.time()
 c.execute('INSERT INTO clashes(id,project,base_rev,against_rev,key,session,who,summary,prompt,source,ref,sig,state,files,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
           (ref,project_id,keep['base_rev'],keep['against_rev'],auth,_cut(keep.get('session') or '',120),_key_label(c,auth),_cut(str(meta.get('summary') or '').strip(),300),
            _cut(str(meta.get('prompt') or ''),20000),keep.get('source') or 'save',keep.get('ref') or '',sig,'open',len(files),now,now))
 for path,d in sorted(files.items()):
  c.execute('INSERT INTO clash_files(clash,path,base_hash,incoming_hash,data) VALUES(?,?,?,?,?)',(ref,path,(keep.get('base') or {}).get(path),None if d is None else _sha(d),d))
 return ref,''
def _announce(ref):
 if not notify_wanted('approvals'): return
 try:
  with connect() as c:
   r=_row(c,ref); p=project(c,r['project']); deciders=_deciders(c,r['project'],r['key'])
  n=r['files']
  notify_event('approvals',f"Clash to settle in {_cut(p['name'],60)}",f"{r['who']} and another save changed the same lines ({n} file{'' if n==1 else 's'}). "
               'Open Settings, Approvals in the hub and pick what to keep on the clash screen.',people=deciders,open=place_decision('clash:'+ref))
 except Exception: pass
def _deciders(c,project_id,key):
 try:
  from hubstore.notify_events import _nt_deciders
  return _nt_deciders(c,'approvals',project_id,but=(key,))
 except Exception: return set()
@register_keeper
def _keeper(err,keep):
 """save_hooks.kept_clash: keep the clash and name it in the refusal. Never for a change being approved (APPROVED): that one is kept by
 clash_from_change, as the proposal it is."""
 if APPROVED.get()==keep.get('project'): return None
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); ref,why=_keep(c,keep)
 if not ref:
  return Refused(f'{err} ({why})',err.details) if why else None
 _announce(ref)
 return Refused(f"{err} It was also kept as clash:{ref}: a person can pick what to keep from both sides on the clash screen (Settings, Approvals), "
                'and it lands under your name then. If you redo the change yourself instead, each of those files you save again leaves the kept clash; it is dropped when none is left.',dict(err.details,clash='clash:'+ref))
def clash_from_change(r,err):
 """hubstore/proposals._cr_decide: an approved change that no longer applies is kept as a clash (source change). Returns the clash id or ''."""
 from hubstore.patches import _clash_payload
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  try: base=_manifest(c,r['project'],r['base_rev']); latest=project(c,r['project'])['revision']
  except ValueError: return ''
  keep=_clash_payload(c,base,json.loads(r['edits']),dict(project=r['project'],base_rev=r['base_rev'],against_rev=latest,auth=r['key'],session=r['session'],
                      metadata=dict(summary=r['title'],prompt=r['body']),source='change',ref=r['id']))
  if not keep: return ''
  if _teamwork_values(c).get('clashes')=='off': return ''
  ref,_=_keep(c,keep)
  if ref: c.execute("UPDATE change_proposals SET state='clash',error=?,updated=? WHERE id=?",('Kept as clash:'+ref,time.time(),r['id']))
 if ref: _announce(ref)
 return ref or ''
@register_after
def _replaced(c,project_id,revision,old,new,holder):
 """A save by the same key and session that changes a file of its own waiting clash: the agent redid that file itself, so it leaves the kept
 clash, and nobody lands the old one on top of it. Dropped (state replaced) once no file is left. Hub 1.228.0: until then the whole clash went
 with the first of its files, so a day's work was lost to a note saved in a shared file."""
 key=(holder or {}).get('key') or ''
 if key in ('','web') or APPROVED.get()==project_id: return
 changed={p for p in set(old)|set(new) if old.get(p)!=new.get(p)}
 if not changed: return
 for r in c.execute("SELECT * FROM clashes WHERE project=? AND key=? AND state='open' AND source='save'",(project_id,key)).fetchall():
  if (holder.get('session') or '')!=r['session']: continue
  paths={x[0] for x in c.execute('SELECT path FROM clash_files WHERE clash=?',(r['id'],))}
  if not paths&changed: continue
  if not paths-changed:
   c.execute("UPDATE clashes SET state='replaced',error=?,updated=? WHERE id=?",(f'Its key saved these files again in revision {revision}',time.time(),r['id'])); _drop_files(c,r['id']); continue
  for p in paths&changed: c.execute('DELETE FROM clash_files WHERE clash=? AND path=?',(r['id'],p))
  left=c.execute('SELECT path,incoming_hash FROM clash_files WHERE clash=?',(r['id'],)).fetchall()
  c.execute('UPDATE clashes SET files=?,picks=?,sig=?,updated=? WHERE id=?',(len(left),json.dumps({p:x for p,x in _picks(r).items() if p not in changed}),   # sig: of what is left, so the whole save sent once more is kept whole
            _sig(project_id,r['base_rev'],r['key'],r['session'],r['source'],r['ref'],((x['path'],x['incoming_hash']) for x in left)),time.time(),r['id']))

# ---- seeing -------------------------------------------------------------------------------------------------------------------------------
def _side_text(c,h,data=None):
 """('deleted'|'text'|'binary'|'large', text or None) for a stored hash, or for kept bytes."""
 if data is None and not h: return 'deleted',None
 if data is None:
  size=c.execute('SELECT length(data) FROM blobs WHERE hash=?',(h,)).fetchone()
  if not size: return 'large',None
  if size[0]>SHOW_BYTES: return 'large',None
  t=_stored_text(c,h)
  return ('text',t) if t is not None else ('binary',None)
 if len(data)>SHOW_BYTES: return 'large',None
 if b'\x00' in data: return 'binary',None
 try: return 'text',data.decode('utf-8')
 except UnicodeDecodeError: return 'binary',None
def _files(c,r,latest):
 """Each kept file against the latest manifest: path, status (clean, same, merges, clash or whole), and for clash its regions, for whole both
 sides. Also the inner pieces needed to land it (_segs, _incoming, _latest)."""
 out=[]
 for f in c.execute('SELECT * FROM clash_files WHERE clash=? ORDER BY path',(r['id'],)).fetchall():
  path,base,inc,data=f['path'],f['base_hash'],f['incoming_hash'],None if f['data'] is None else bytes(f['data'])
  now=latest.get(path); one=dict(path=path,base_hash=base,incoming_hash=inc,project_hash=now,_incoming=data,_latest=now)
  if now==base: one['status']='clean'   # nobody else changed it since the base: it goes in as kept
  elif now==inc: one['status']='same'   # both made the same change
  else:
   kinds=[_side_text(c,base),_side_text(c,now),_side_text(c,None,data) if data is not None else ('deleted',None)]
   if all(k=='text' for k,_ in kinds):
    segs=merge_regions(kinds[0][1],kinds[1][1],kinds[2][1])
    if segs is not None:
     clashes=[s for s in segs if 'clash' in s]
     one.update(status='clash' if clashes else 'merges',_segs=segs,_nl=newline(kinds[1][1]))
     if clashes: one['regions']=[dict(region=i,lines=s['clash'],base=s['base'],project=s['ours'],incoming=s['theirs']) for i,s in enumerate(clashes)]
     out.append(one); continue
   one.update(status='whole',project_side=kinds[1][0],incoming_side=kinds[2][0],base_side=kinds[0][0],
              project_text=kinds[1][1] if kinds[1][0]=='text' else None,incoming_text=kinds[2][1] if kinds[2][0]=='text' else None)
  out.append(one)
 return out
def _picks(r):
 try: got=json.loads(r['picks'] or '{}')
 except (TypeError,ValueError): got={}
 return got if isinstance(got,dict) else {}
def _apply_picks(files,picks):
 """Mark each region (or whole file) with the pick made against this project version; picks made against an older one are dropped. Returns
 how many choices are still open."""
 open_=0
 for f in files:
  p=picks.get(f['path']) or {}
  stale=bool(p) and p.get('against')!=f['project_hash']
  if stale: p={}; f['picks_dropped']=True   # the project changed this file since the pick: ask again
  if f['status']=='clash':
   for reg in f['regions']:
    got=(p.get('regions') or {}).get(str(reg['region']))
    if got: reg['pick']=got
    else: open_+=1
  elif f['status']=='whole':
   if p.get('whole'): f['pick']=p['whole']
   else: open_+=1
 return open_
def _view(c,r):
 p=project(c,r['project']); latest=_manifest(c,r['project'],p['revision'])
 files=_files(c,r,latest); open_=_apply_picks(files,_picks(r))
 return p,latest,files,open_
def _public(f): return {k:v for k,v in f.items() if not k.startswith('_')}
def _clash_view(ref):
 with connect() as c:
  _tidy(c); r=_row(c,ref)
  if not r: raise ValueError('No such clash: it may have been decided, replaced or expired')
  if r['state'] not in OPEN_STATES: return dict(_brief(r),files=[],open=0,ready=False,latest=None)
  p,latest,files,open_=_view(c,r)
  return dict(_brief(r),project_name=p['name'],latest=p['revision'],prompt=r['prompt'],files=[_public(f) for f in files],open=open_,ready=open_==0,
              keeps=[dict(keep=k,name=KEEP_NAMES[k]) for k in KEEPS])
def clashes_list(project_id: str='',state: str='open'):
 """Admin (portal): kept clashes, oldest first: state open (default: waiting for someone to pick and land them), or all (the latest decided
 too). Each names the project, the save's summary, who saved it, how many files it keeps and when. Open one with clash_get."""
 if state not in ('open','all'): raise ValueError('state is open or all')
 if not isinstance(project_id,str): raise ValueError('project_id is text')
 with connect() as c:
  _tidy(c)
  q='SELECT * FROM clashes WHERE 1=1'+(" AND state IN ('open','landing')" if state=='open' else '')+(' AND project=?' if project_id else '')+' ORDER BY created LIMIT 500'
  rows=c.execute(q,(project_id,) if project_id else ()).fetchall()
  names={r[0]:r[1] for r in c.execute('SELECT id,name FROM projects')}
  return dict(clashes=[dict(_brief(r),project_name=names.get(r['project'],r['project'])) for r in rows],settings=dict(clashes=_teamwork_values(c).get('clashes'),clash_days=_teamwork_values(c).get('clash_days')))
def clash_get(id: str):
 """Admin (portal): one kept clash, file by file against the project's latest revision: clean (goes in as kept), same, merges (line by line,
 nothing to pick), clash (regions with the base, the project's and the incoming text side by side, and each region's pick) or whole (a binary
 or deleted side: keep one whole). open counts the choices still to make; ready is true when it can land."""
 return _clash_view(_ref(id))
def _pick(ref,path,keep,region=None,text=''):
 if not isinstance(path,str) or not path: raise ValueError('Name the file (path)')
 if keep not in KEEPS: raise ValueError('keep is one of: '+', '.join(KEEPS))
 if region is not None and (not isinstance(region,int) or isinstance(region,bool) or region<0): raise ValueError('region is a region number from clash_get')
 if keep=='text':
  if not isinstance(text,str) or len(text)>TEXT_MAX: raise ValueError(f'text: up to {TEXT_MAX} characters')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_row(c,ref)
  if not r or r['state']!='open': raise ValueError('No such clash waiting: it may have been decided, replaced or expired')
  p,latest,files,_=_view(c,r)
  f=next((x for x in files if x['path']==path),None)
  if not f: raise ValueError('That file is not part of this clash')
  picks=_picks(r); mine=picks.get(path) or {}
  if mine.get('against')!=f['project_hash']: mine={}
  mine['against']=f['project_hash']
  choice=keep if keep!='text' else {'text':text}
  if f['status']=='clash':
   if keep=='text' and region is None: raise ValueError('Your own text is for one region at a time')
   regs=[x['region'] for x in f['regions']] if region is None else [region]
   if any(x not in [y['region'] for y in f['regions']] for x in regs): raise ValueError('No such region in this file (read the clash again)')
   mine['regions']=dict(mine.get('regions') or {},**{str(x):choice for x in regs})
  elif f['status']=='whole':
   if keep not in ('project','incoming'): raise ValueError('This file is binary or deleted on one side: keep the project\'s side or the incoming side whole')
   mine['whole']=keep
  else: raise ValueError('This file needs no pick: '+('it goes in as kept' if f['status']=='clean' else 'both sides agree' if f['status']=='same' else 'it merges line by line'))
  picks[path]=mine
  c.execute('UPDATE clashes SET picks=?,updated=? WHERE id=?',(json.dumps(picks),time.time(),ref))
 return _clash_view(ref)
def clash_pick(id: str,path: str,keep: str,region: int | None=None,text: str=''):
 """Admin (portal): pick what to keep in one file of a clash. keep: project (the project's side), incoming (the kept save's side), both (the
 project's first), both_incoming_first, or text (your own text for that region, in `text`). region: the region number from clash_get; leave
 it out to pick the same for every region of the file (not for text). A file picked whole (binary or deleted on one side) takes project or
 incoming. Returns the clash as clash_get shows it."""
 return _pick(_ref(id),path,keep,region,text)

# ---- landing ------------------------------------------------------------------------------------------------------------------------------
def _choose(reg_pick,s,nl):
 if isinstance(reg_pick,dict): return reg_pick.get('text','')
 if reg_pick=='project': return s['ours']
 if reg_pick=='incoming': return s['theirs']
 if reg_pick=='both': return join_regions([s['ours'],s['theirs']],nl) if s['ours'] or s['theirs'] else ''
 return join_regions([s['theirs'],s['ours']],nl) if s['ours'] or s['theirs'] else ''
def _result(files,picks):
 """{path: bytes or None (deleted)} for the files whose content changes from the latest revision."""
 out={}
 for f in files:
  p=picks.get(f['path']) or {}
  if f['status'] in ('clean',):
   out[f['path']]=f['_incoming']
  elif f['status']=='same': continue
  elif f['status']=='whole':
   if p.get('whole')=='incoming': out[f['path']]=f['_incoming']
  else:
   pieces=[]; i=0; regs=(p.get('regions') or {})
   for s in f['_segs']:
    if 'same' in s: pieces.append(s['same']); continue
    pieces.append(_choose(regs.get(str(i)),s,f['_nl'])); i+=1
   out[f['path']]=join_regions(pieces,f['_nl']).encode('utf-8')
 return out
def _clash_diff(ref):
 """review_diff for a clash: what a yes would change against the latest revision once every region is picked, or the choices still open."""
 with connect() as c:
  r=_row(c,ref)
  if not r or r['state']!='open': raise _gone()
  item=_item(c,r); p,latest,files,open_=_view(c,r)
  out=dict(added=[],removed=[],changed=[]); listed=[]
  if not open_:
   for path,data in sorted(_result(files,_picks(r)).items()):
    old=latest.get(path)
    if data is None:
     if not old: continue
     status='removed'; before=_stored_text(c,old); diff,cut=_udiff(before,'',path) if before is not None else (f'(binary file {path})\n',False)
    else:
     if old and _sha(data)==old: continue
     status='changed' if old else 'added'; before=_stored_text(c,old) if old else ''
     try: after=data.decode('utf-8')
     except UnicodeDecodeError: after=None
     diff,cut=_udiff(before,after,path) if before is not None and after is not None and b'\x00' not in data else (f'(binary file {path})\n',False)
    out[status].append(path); listed.append(dict(path=path,status=status,diff=diff,truncated=cut))
  return dict(item,**out,unchanged=0,files=listed,conflicts=[] if not open_ else [dict(path=f['path'],reason='pick what to keep on the clash screen first') for f in files if f['status'] in ('clash','whole')],
              body=r['prompt'],latest=p['revision'],changelog='')
def _land(ref,by):
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_row(c,ref)
  if not r or r['state']!='open': raise _gone()
  item=_item(c,r)
  if not c.execute('SELECT 1 FROM tokens WHERE id=?',(r['key'],)).fetchone(): raise ValueError('The key that made this clash was revoked, so it cannot land under its name: decline it')
  p,latest,files,open_=_view(c,r)
  if open_: raise ValueError(f"Pick what to keep first: {open_} choice{'' if open_==1 else 's'} still open on the clash screen (Settings, Approvals, Open the clash screen)")
  result=_result(files,_picks(r)); manifest=dict(latest)
  for path,data in result.items():
   if data is None: manifest.pop(path,None)
   else:
    h=_sha(data); manifest[path]=h
    c.execute('INSERT OR IGNORE INTO blobs(hash,data,created) VALUES(?,?,?)',(h,data,now))
  if manifest==latest:
   c.execute("UPDATE clashes SET state='landed',decided_by=?,revision=NULL,error='The project already had it: nothing changed',updated=? WHERE id=?",(_cut(by,120),now,ref)); _drop_files(c,ref)
   return dict(item,key=r['key'],done=dict(revision=None,unchanged=True))
  _check_manifest(manifest)
  metadata=dict(summary=r['summary'] or 'Settled clash',prompt=(r['prompt']+'\n\n' if r['prompt'].strip() else '')+f'Kept after a clash (clash:{ref}) and settled by {by} on the clash screen.',
                next_steps='',model='',device='',event_id='change-'+r['ref'] if r['source']=='change' and r['ref'] else '',merged_base=r['base_rev'],clash='clash:'+ref,settled_by=_cut(by,120))
  token=APPROVED.set(r['project'])
  try: rev=p['revision']+1; warnings=_commit(c,r['project'],rev,metadata,manifest,r['key'],holder=_holder(r['key'],r['session'],c=c))
  finally: APPROVED.reset(token)
  c.execute("UPDATE clashes SET state='landed',decided_by=?,revision=?,error='',updated=? WHERE id=?",(_cut(by,120),rev,time.time(),ref)); _drop_files(c,ref)
  if r['source']=='change' and r['ref']:
   c.execute("UPDATE change_proposals SET state='approved',edits='[]',revision=?,decided_by=?,error='',updated=? WHERE id=? AND state='clash'",(rev,_cut(by,120),time.time(),r['ref']))
   from hubstore.proposals import LANDED
   for fn in LANDED: fn(c,r['ref'],rev)   # 1.271.0
  _tidy(c)
 return dict(item,key=r['key'],done=dict(revision=rev,**({'warnings':[str(w) for w in warnings]} if warnings else {})))
def _decide(ref,decision,by,actor):
 if decision=='approved': return _land(ref,by)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_row(c,ref)
  if not r or r['state']!='open': raise _gone()
  item=_item(c,r)
  c.execute("UPDATE clashes SET state='dropped',decided_by=?,updated=? WHERE id=?",(_cut(by,120),time.time(),ref)); _drop_files(c,ref)
  if r['source']=='change' and r['ref']:
   c.execute("UPDATE change_proposals SET state='declined',edits='[]',decided_by=?,updated=? WHERE id=? AND state='clash'",(_cut(by,120),time.time(),r['ref']))
 return dict(item,key=r['key'],done=dict(state='dropped'))

# ---- the approvals inbox (kind clash) -----------------------------------------------------------------------------------------------------
def _item(c,r):
 p=c.execute('SELECT name,revision FROM projects WHERE id=?',(r['project'],)).fetchone()
 n=r['files']; what=f"settle the clash in “{_cut(r['summary'] or 'a save',120)}” ({n} file{'' if n==1 else 's'}): pick what to keep from both sides"
 return dict(id='clash:'+r['id'],kind='clash',project=r['project'],project_name=p['name'] if p else r['project'],what=what,asked_by=r['who'] or 'Unknown',
             at=r['created'],title=r['summary'],files=n,base_revision=r['base_rev'],latest=p['revision'] if p else 0,source=r['source'],
             screen='clashes.html#'+r['id'],decide=['approve','decline'],_key=r['key'])
def _all(c):
 _tidy(c)
 return [_item(c,r) for r in c.execute("SELECT * FROM clashes WHERE state='open' ORDER BY created")]
def _items():
 with connect() as c: return [{k:v for k,v in i.items() if k!='_key'} for i in _all(c)]
def _items_mine(c,person,keys):
 """A maintainer settles clashes in the projects they maintain, never their own key's."""
 from hubstore.users import _projects_of
 projects=_projects_of(c,person,'maintainer'); keys=set(keys)
 return [{k:v for k,v in i.items() if k!='_key'} for i in _all(c) if i['project'] in projects and i['_key'] not in keys]
approvals_source('clash',_items); approvals_decider('clash',_decide); approvals_mine_source('clash',_items_mine)
DIFF_SOURCES['clash']=_clash_diff

def _mine_check(key,id):
 from hubstore.approvals import approvals_mine
 mine=approvals_mine(key)
 if not mine['allowed']: raise Forbidden(mine['why'])
 if not any(i['id']==id for i in mine['waiting']): raise ValueError('No such clash waiting for you: it may have been decided already, or it is not yours to settle')
def clash_get_mine(key,id):
 """A maintainer's own page: clash_get for a clash they may settle (approvals_mine)."""
 ref=_ref(id); _mine_check(key,'clash:'+ref); return _clash_view(ref)
def clash_pick_mine(key,id,path,keep,region=None,text=''):
 """A maintainer's own page: clash_pick for a clash they may settle."""
 ref=_ref(id); _mine_check(key,'clash:'+ref); return _pick(ref,path,keep,region,text)

# ---- the agent's side ---------------------------------------------------------------------------------------------------------------------
def clashes_mine(project_id: str='',auth: str=''):
 """Your key's kept clashes, newest first: saves with merge=true that were refused because someone else changed the same lines, kept for a
 person to settle side by side. state open (waiting), landed (with the revision it landed as), dropped (with who dropped it), replaced (you
 saved all of its files again yourself; one you saved again alone has left it), withdrawn or expired. Also clashes: keep or off, whether this hub keeps them."""
 if not isinstance(project_id,str): raise ValueError('project_id is text')
 with connect() as c:
  _tidy(c)
  q='SELECT * FROM clashes WHERE key=?'+(' AND project=?' if project_id else '')+' ORDER BY created DESC LIMIT 100'
  return dict(clashes=[_brief(r) for r in c.execute(q,(auth or '',project_id) if project_id else (auth or '',))],keeping=_teamwork_values(c).get('clashes'))
def clash_withdraw(id: str,auth: str=''):
 """Take back one of your key's kept clashes that still waits (its id from a refused save's answer or clashes_mine), for example when you
 redid the change some other way."""
 ref=_ref(id)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  r=_row(c,ref)
  if not r or r['key']!=(auth or '') or r['state']!='open': raise ValueError('No such clash of yours waiting: it may have been decided already')
  c.execute("UPDATE clashes SET state='withdrawn',updated=? WHERE id=?",(time.time(),ref)); _drop_files(c,ref)
  if r['source']=='change' and r['ref']: c.execute("UPDATE change_proposals SET state='withdrawn',edits='[]',updated=? WHERE id=? AND state='clash'",(time.time(),r['ref']))
  return _brief(_row(c,ref))
