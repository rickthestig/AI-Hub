"""The impact map (hub 1.124.0, docs/impact-map.md): when a library or an API changes in one project, the hub flags the other projects that
use it, so a change in one place does not quietly break another.

How the hub knows that one project uses another, without anyone typing it in:
- package: a project publishes a package (the name in its pyproject.toml, package.json, Cargo.toml, go.mod or composer.json) and another
  project lists that package among its dependencies (its own manifests, read the way the dependency tracker reads them, plus the entries in
  its Settings tab, Dependencies). A save that changes files under the package's folder flags the projects that use it, with the version
  change when there is one (a major one may break them).
- copy: a file a save changed or removed is also in another project, as the same file before the change (a shared module copied across).
  Small files (under IM_COPY_MIN bytes) and the usual per-project files (LICENSE, AI_CONTEXT.md and the like) never count.
- library: a save moves an outside library to a new major version (setting libraries: major, the default; any: every version change; off),
  and another project uses that library at an older version: worth a look when they share code or run side by side.
- declared: a person or an agent says "this project uses that one" (impact_use_set), optionally only for some of its paths (the files of an
  API, such as api/ or openapi.yaml). Any save that changes those paths flags it.

When: in the background (hubweb/maintenance._routines), once a project's newest real save (not the hub's own start page or notes merge
revisions) has been quiet for `quiet` minutes, so a save in parts is looked at once. The first time the hub sees a project it only notes
where it stands, so turning this on never flags old changes.

What it gives: each flag waits on the flagged project's Overview (Impact map: what it uses, what uses it, and changes in other projects to
check, with Checked, Drop and Check on the board), in impact_map for agents (and impact_check: who is affected if I change these paths, asked
before a change), in brief_me and the live start page, in the hub's alerts list and as the alert event impact. A board task made from a flag
marks it checked when it is done.

Who sees what: a flag names two projects, so it is shown only to a key or person who may read both; brief_me and the start page (which have no
caller) show it only when everyone who may read the flagged project may read the other one too. On a multi-user hub its alert goes to the
people who are members of both. New tables only; plain SQL that runs on SQLite and PostgreSQL."""
import fnmatch, json, secrets, time
from hubstore.access import _readable
from hubstore.blobs import iter_blob
from hubstore.briefing import register_source
from hubstore.db import connect
from hubstore.dep_remote import dep_pinned, dep_update_kind
from hubstore.deps import DEP_SKIP_DIRS, _dp_blob, _dp_entry, _dp_toml, dep_files_read
from hubstore.formats import _cut
from hubstore.lookups import _granted, _manifest, project
from hubstore.notify_send import notify_event
from hubstore.places import place_project
from hubstore.revisions import HOUSEKEEPING

IM_META='impact'
IM_DEFAULTS=dict(on=True,quiet=5,libraries='major',copies=True,alert=True)
IM_LIBRARIES=('major','any','off')
IM_KINDS=('package','copy','library','declared')
IM_STATES=('open','checked','dropped')
IM_COPY_MIN=256          # bytes: smaller files are too common to say anything
IM_CHANGED_MAX=2000      # changed paths looked at in one save (a bigger one is cut, and says so)
IM_PATHS_KEPT=20         # changed paths kept on one flag
IM_FLAGS_SAVE=200        # flags one save may raise
IM_OPEN_MAX=500          # open flags kept for one project (the oldest are dropped)
IM_CLOSED_DAYS=60        # checked and dropped flags are kept this long
IM_USES_MAX=200          # declared uses for one project
IM_PATTERNS_MAX=30
IM_BRIEF_MAX=8
IM_BOILERPLATE={'license','license.md','license.txt','copying','notice','notice.md','.gitignore','.gitattributes','.dockerignore','.aihubignore',
 '.editorconfig','agents.md','claude.md','gemini.md','ai_context.md','security.md','code_of_conduct.md','contributing.md','readme.md','changelog.md'}
_CACHE={}; _CACHE_MAX=400   # (project, revision) -> what its own files publish and use

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS impact_marks(project TEXT PRIMARY KEY,revision INTEGER NOT NULL,at REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS impact_uses(id TEXT PRIMARY KEY,project TEXT NOT NULL,source TEXT NOT NULL,what TEXT NOT NULL DEFAULT '',
  paths TEXT NOT NULL DEFAULT '[]',note TEXT NOT NULL DEFAULT '',by TEXT NOT NULL DEFAULT '',added REAL NOT NULL);
 CREATE INDEX IF NOT EXISTS impact_uses_source ON impact_uses(source);
 CREATE INDEX IF NOT EXISTS impact_uses_project ON impact_uses(project);
 CREATE TABLE IF NOT EXISTS impact_flags(id TEXT PRIMARY KEY,source TEXT NOT NULL,source_rev INTEGER NOT NULL,target TEXT NOT NULL,kind TEXT NOT NULL,
  what TEXT NOT NULL,detail TEXT NOT NULL DEFAULT '{}',created REAL NOT NULL,updated REAL NOT NULL,state TEXT NOT NULL DEFAULT 'open',
  closed_by TEXT NOT NULL DEFAULT '',closed_at REAL NOT NULL DEFAULT 0,board_task TEXT NOT NULL DEFAULT '');
 CREATE INDEX IF NOT EXISTS impact_flags_target ON impact_flags(target,state);
 CREATE INDEX IF NOT EXISTS impact_flags_source ON impact_flags(source,state);
 ''')

# ---- settings ---------------------------------------------------------------------------------------------------------------------------
def _settings(c):
 r=c.execute('SELECT value FROM meta WHERE key=?',(IM_META,)).fetchone()
 try: saved=json.loads(r[0]) if r else {}
 except (TypeError,ValueError): saved={}
 out=dict(IM_DEFAULTS); out.update({k:v for k,v in (saved or {}).items() if k in IM_DEFAULTS})
 return out
def impact_settings(settings: dict | None=None):
 """Admin (portal): the impact map's hub-wide settings, changed when `settings` is given. on (default true): look at new saves at all.
 quiet (minutes, 0 to 120, default 5): how long a project's newest save must be quiet before the hub looks at it. libraries (major, the
 default; any; off): flag other projects when a save moves an outside library they also use. copies (default true): flag files copied into
 other projects. alert (default true): send the impact alert for a new flag."""
 with connect() as c:
  s=_settings(c)
  if settings is None: return dict(settings=s,libraries_choices=list(IM_LIBRARIES))
  if not isinstance(settings,dict): raise ValueError('settings must be an object')
  bad=set(settings)-set(IM_DEFAULTS)
  if bad: raise ValueError('Unknown setting: '+', '.join(sorted(bad)))
  for k in ('on','copies','alert'):
   if k in settings:
    if not isinstance(settings[k],bool): raise ValueError(f'{k} is true or false')
    s[k]=settings[k]
  if 'quiet' in settings:
   q=settings['quiet']
   if isinstance(q,bool) or not isinstance(q,int) or not 0<=q<=120: raise ValueError('quiet is a whole number of minutes from 0 to 120')
   s['quiet']=q
  if 'libraries' in settings:
   if settings['libraries'] not in IM_LIBRARIES: raise ValueError('libraries is one of: '+', '.join(IM_LIBRARIES))
   s['libraries']=settings['libraries']
  c.execute('DELETE FROM meta WHERE key=?',(IM_META,)); c.execute('INSERT INTO meta(key,value) VALUES(?,?)',(IM_META,json.dumps(s,sort_keys=True)))
 return dict(settings=s,libraries_choices=list(IM_LIBRARIES))

# ---- what a project's own files publish and use ------------------------------------------------------------------------------------------
def _norm(eco,name):
 try: return _dp_entry(eco,name,'','')[:2]
 except ValueError: return None
def _skipped(path): return any(('/'+path).find('/'+d)>=0 for d in DEP_SKIP_DIRS)
def _boring(path): return path.rsplit('/',1)[-1].lower() in IM_BOILERPLATE or _skipped(path)
def _published(path,text):
 """(ecosystem, name, version) of the package a manifest publishes, or None."""
 base=path.rsplit('/',1)[-1]
 if base=='pyproject.toml':
  t=_dp_toml(text) or {}
  p=t.get('project') or {}; poetry=((t.get('tool') or {}).get('poetry') or {})
  name=p.get('name') or poetry.get('name'); ver=p.get('version') or poetry.get('version') or ''
  return ('pypi',name,str(ver)) if isinstance(name,str) and name else None
 if base in ('package.json','composer.json'):
  try: j=json.loads(text)
  except ValueError: return None
  if not isinstance(j,dict) or not isinstance(j.get('name'),str) or not j['name']: return None
  return ('npm' if base=='package.json' else 'composer',j['name'],str(j.get('version') or ''))
 if base=='Cargo.toml':
  t=_dp_toml(text) or {}; p=t.get('package') or {}
  return ('cargo',p['name'],str(p.get('version') if isinstance(p.get('version'),str) else '')) if isinstance(p.get('name'),str) and p['name'] else None
 if base=='go.mod':
  for line in text.splitlines():
   s=line.split('//',1)[0].strip()
   if s.startswith('module '):
    name=s[7:].strip().strip('"')
    return ('go',name,'') if name else None
 return None
def _reads(man,key=None):
 """What one manifest's files publish ([dict(eco, name, version, root, path)]) and use ({(eco, name): [dict(path, version)]})."""
 if key and key in _CACHE: return _CACHE[key]
 provides=[]
 for path in sorted(man):
  base=path.rsplit('/',1)[-1]
  if base not in ('pyproject.toml','package.json','composer.json','Cargo.toml','go.mod') or _skipped(path) or not isinstance(man[path],str): continue
  text=_dp_blob(man[path])
  if text is None: continue
  try: p=_published(path,text)
  except Exception: p=None
  n=p and _norm(p[0],p[1])
  if n: provides.append(dict(eco=n[0],name=n[1],version=p[2],root=path.rsplit('/',1)[0]+'/' if '/' in path else '',path=path))
 uses={}
 for path,found in dep_files_read(man).items():
  for eco,name,version in found:
   n=_norm(eco,name)
   if n: uses.setdefault(n,[]).append(dict(path=path,version=version))
 out=dict(provides=provides,uses=uses)
 if key:
  if len(_CACHE)>=_CACHE_MAX: _CACHE.clear()
  _CACHE[key]=out
 return out
def _current(c,pid,ctx=None):
 """(revision, manifest, reads) of a project's latest revision, with its typed and found dependency entries added to what it uses."""
 if ctx is not None and pid in ctx: return ctx[pid]
 rev=project(c,pid)['revision']; man=_manifest(c,pid,rev) if rev else {}
 r=_reads(man,(pid,rev)); uses={k:list(v) for k,v in r['uses'].items()}
 for e in c.execute("SELECT ecosystem,name,version,path FROM dep_entries WHERE project=? AND source<>'file'",(pid,)):
  uses.setdefault((e['ecosystem'],e['name']),[]).append(dict(path=e['path'] or '(Settings, Dependencies)',version=e['version']))
 out=(rev,man,dict(provides=r['provides'],uses=uses))
 if ctx is not None: ctx[pid]=out
 return out
def _projects(c):
 return [r['id'] for r in c.execute('SELECT p.id FROM projects p LEFT JOIN project_flags f ON f.project=p.id WHERE f.archived IS NULL AND p.revision>0 ORDER BY p.id')]
def _names(c): return {r['id']:r['name'] for r in c.execute('SELECT id,name FROM projects')}
def _big(h):
 n=0
 try:
  for part in iter_blob(h):
   n+=len(part)
   if n>=IM_COPY_MIN: return True
 except Exception: return False
 return False
def _match(path,patterns):
 return not patterns or any(path.startswith(p) if p.endswith('/') else (path==p or fnmatch.fnmatchcase(path,p)) for p in patterns)

# ---- who is affected by a change ---------------------------------------------------------------------------------------------------------
def _affected(c,pid,changed,old_reads,new_reads,s,ctx,others=None):
 """The flags one change raises: [dict(target, kind, what, detail)]. changed: {path: (old hash or None, new hash or None)}."""
 others=[p for p in (others if others is not None else _projects(c)) if p!=pid]
 out=[]; paths=[p for p in sorted(changed) if not _boring(p)]
 # package: files under a published package's folder changed
 pubs={(x['eco'],x['name']):x for x in old_reads['provides']}
 pubs.update({(x['eco'],x['name']):x for x in new_reads['provides']})
 for key,x in pubs.items():
  under=[p for p in paths if p.startswith(x['root'])]
  if not under: continue
  old=next((o for o in old_reads['provides'] if (o['eco'],o['name'])==key),None); new=next((o for o in new_reads['provides'] if (o['eco'],o['name'])==key),None)
  version=dict(old=(old or {}).get('version',''),new=(new or {}).get('version',''))
  version['kind']=dep_update_kind(dep_pinned(version['old']),dep_pinned(version['new'])) if version['old'] and version['new'] else ''
  for t in others:
   _,_,r=_current(c,t,ctx)
   if key in r['uses'] and key not in {(o['eco'],o['name']) for o in r['provides']}:
    out.append(dict(target=t,kind='package',what=f'{key[0]}:{key[1]}',detail=dict(eco=key[0],name=key[1],paths=under[:IM_PATHS_KEPT],more=max(0,len(under)-IM_PATHS_KEPT),
     version=version,removed=new is None,theirs=r['uses'][key][:5])))
 # copy: the file before the change is also in another project
 if s['copies']:
  olds={h:p for p,(h,n) in changed.items() if h and h!=n and p in paths}
  big={h for h in olds if _big(h)}
  for t in others if big else []:
   _,man,_=_current(c,t,ctx)
   hits={}
   for tp,h in man.items():
    if h in big: hits.setdefault(olds[h],[]).append(tp)
   for sp,tps in hits.items():
    out.append(dict(target=t,kind='copy',what=sp,detail=dict(path=sp,files=tps[:IM_PATHS_KEPT],removed=changed[sp][1] is None)))
 # library: an outside library moved to another version
 if s['libraries']!='off':
  provided={k for t in others for k in ((o['eco'],o['name']) for o in _current(c,t,ctx)[2]['provides'])}
  for key,now_list in new_reads['uses'].items():
   before=old_reads['uses'].get(key)
   if not before or key in provided: continue
   a,b=dep_pinned(before[0]['version']),dep_pinned(now_list[0]['version'])
   if not a or not b or a==b: continue
   kind=dep_update_kind(a,b)
   if not kind or (s['libraries']=='major' and kind!='major'): continue
   for t in others:
    theirs=_current(c,t,ctx)[2]['uses'].get(key)
    if not theirs or dep_pinned(theirs[0]['version'])==b: continue
    out.append(dict(target=t,kind='library',what=f'{key[0]}:{key[1]}',detail=dict(eco=key[0],name=key[1],old=a,new=b,change=kind,theirs=theirs[:5])))
 # declared: someone said a project uses this one (only for some of its paths, or any)
 for u in c.execute('SELECT * FROM impact_uses WHERE source=? ORDER BY added',(pid,)).fetchall():
  if u['project'] not in others: continue
  try: pats=json.loads(u['paths']) or []
  except ValueError: pats=[]
  hit=[p for p in paths if _match(p,pats)]
  if hit: out.append(dict(target=u['project'],kind='declared',what=u['what'] or 'the project',detail=dict(use=u['id'],patterns=pats,paths=hit[:IM_PATHS_KEPT],more=max(0,len(hit)-IM_PATHS_KEPT))))
 return out

# ---- the background look -----------------------------------------------------------------------------------------------------------------
def _work(c,pid):
 for r in c.execute('SELECT revision,created,metadata FROM checkpoints WHERE project=? ORDER BY revision DESC LIMIT 30',(pid,)):
  try: m=json.loads(r['metadata'])
  except ValueError: m={}
  if not (m.get('device')=='AI Hub' and str(m.get('event_id','')).startswith(HOUSEKEEPING)): return r['revision'],r['created']
 return None
def _mark(c,pid,rev): c.execute('INSERT INTO impact_marks(project,revision,at) VALUES(?,?,?) ON CONFLICT(project) DO UPDATE SET revision=excluded.revision,at=excluded.at',(pid,rev,time.time()))
def _diff(old,new):
 out={}
 for p in set(old)|set(new):
  if old.get(p)!=new.get(p): out[p]=(old.get(p),new.get(p))
 return out
def _raise(c,pid,rev,found,now):
 """Keep the flags: one open flag per (source, target, kind, what), brought up to date by a later save. Returns the new ones."""
 new=[]
 for f in found[:IM_FLAGS_SAVE]:
  old=c.execute("SELECT * FROM impact_flags WHERE source=? AND target=? AND kind=? AND what=? AND state='open'",(pid,f['target'],f['kind'],f['what'])).fetchone()
  if old:
   try: d=json.loads(old['detail'])
   except ValueError: d={}
   was=[p for p in d.get('paths',[]) if p not in f['detail'].get('paths',[])]
   if 'paths' in f['detail']: f['detail']['paths']=(f['detail']['paths']+was)[:IM_PATHS_KEPT]
   if f['kind']=='package' and d.get('version',{}).get('old'): f['detail']['version']['old']=d['version']['old']   # since the flag was raised
   c.execute('UPDATE impact_flags SET source_rev=?,detail=?,updated=? WHERE id=?',(rev,json.dumps(f['detail']),now,old['id']))
  else:
   fid='im_'+secrets.token_hex(8)
   c.execute('INSERT INTO impact_flags(id,source,source_rev,target,kind,what,detail,created,updated) VALUES(?,?,?,?,?,?,?,?,?)',
    (fid,pid,rev,f['target'],f['kind'],f['what'],json.dumps(f['detail']),now,now))
   new.append(fid)
 for t in {f['target'] for f in found}:
  ids=[r[0] for r in c.execute("SELECT id FROM impact_flags WHERE target=? AND state='open' ORDER BY updated DESC",(t,)).fetchall()][IM_OPEN_MAX:]
  for i in ids: c.execute("UPDATE impact_flags SET state='dropped',closed_by='hub (too many open)',closed_at=? WHERE id=?",(now,i))
 return new
def _people(c,a,b):
 """The people who are members of both projects (multi-user hubs; none on a single-user hub, where the owner's destinations get it)."""
 try:
  from hubstore.notify_events import _nt_people_in
  return _nt_people_in(c,'impact',a)&_nt_people_in(c,'impact',b)
 except Exception: return set()
def _alert(fids):
 try:
  with connect() as c:
   names=_names(c); out=[]
   for fid in fids:
    r=c.execute('SELECT * FROM impact_flags WHERE id=?',(fid,)).fetchone()
    if r: out.append((r,_people(c,r['target'],r['source'])))
  for r,people in out:
   v=_view(r,names)
   notify_event('impact',_cut(f"Check {v['target_name']}: {v['source_name']} changed",80),v['text'],people=people,open=place_project(r['target'],'overview','impact-panel'))
 except Exception: pass
def _tidy(c,now):
 c.execute("DELETE FROM impact_flags WHERE state<>'open' AND closed_at<?",(now-IM_CLOSED_DAYS*86400,))
 for r in c.execute("SELECT id,board_task FROM impact_flags WHERE state='open' AND board_task<>''").fetchall():
  try: t=c.execute('SELECT status FROM board_tasks WHERE id=?',(r['board_task'],)).fetchone()
  except Exception: t=None
  if t and t['status']=='done': c.execute("UPDATE impact_flags SET state='checked',closed_by='the board task',closed_at=? WHERE id=?",(now,r['id']))
def impact_tick(now=None):
 """Background (hubweb/maintenance._routines): look at each project whose newest real save is newer than the hub's last look and has been
 quiet for `quiet` minutes, and flag the other projects it affects. Returns {project: number of new flags}."""
 now=now or time.time(); done={}
 with connect() as c:
  s=_settings(c)
  try: _tidy(c,now)
  except Exception: pass
  if not s['on']: return done
  ids=_projects(c)
 ctx={}
 for pid in ids:
  try:
   with connect() as c:
    w=_work(c,pid)
    if not w: continue
    m=c.execute('SELECT revision FROM impact_marks WHERE project=?',(pid,)).fetchone()
    if m is None: _mark(c,pid,w[0]); continue   # first sight: where it stands now, never old changes
    if m['revision']>=w[0] or now-w[1]<s['quiet']*60: continue
    try: old=_manifest(c,pid,m['revision'])
    except ValueError: old={}   # the revision the hub last looked at was pruned: compare with nothing
    new=_manifest(c,pid,w[0]); changed=_diff(old,new)
    if len(changed)>IM_CHANGED_MAX: changed=dict(sorted(changed.items())[:IM_CHANGED_MAX])
    found=_affected(c,pid,changed,_reads(old,(pid,m['revision'])),_reads(new,(pid,w[0])),s,ctx,ids) if changed else []
    c.execute('BEGIN IMMEDIATE')
    fids=_raise(c,pid,w[0],found,now); _mark(c,pid,w[0])
   ctx.pop(pid,None)
   if fids:
    done[pid]=len(fids)
    if s['alert']: _alert(fids)
  except Exception: continue
 return done

# ---- views ---------------------------------------------------------------------------------------------------------------------------------
def _theirs(d):
 t=(d.get('theirs') or [{}])[0]
 return f"{t.get('path','')}"+(f" ({t['version']})" if t.get('version') else '')
def _text(kind,src,tgt,what,d):
 if kind=='package':
  v=d.get('version') or {}
  ver=f" (version {v['old']} to {v['new']}{', a major change that may break it' if v.get('kind')=='major' else ''})" if v.get('old') and v.get('new') and v['old']!=v['new'] else ''
  files=', '.join(d.get('paths',[])[:5])+(f" and {len(d['paths'])-5+d.get('more',0)} more" if len(d.get('paths',[]))>5 or d.get('more') else '')
  gone=' The package is no longer published there.' if d.get('removed') else ''
  return f"{src} changed its package {d.get('name')}{ver}, which {tgt} uses ({_theirs(d)}). Changed: {files}.{gone}"
 if kind=='copy':
  return f"{src} {'removed' if d.get('removed') else 'changed'} {d.get('path')}, and {tgt} has a copy of the earlier version ({', '.join(d.get('files',[])[:5])})."
 if kind=='library':
  return f"{src} moved {d.get('name')} from {d.get('old')} to {d.get('new')} (a {d.get('change')} change), and {tgt} uses {_theirs(d)}."
 files=', '.join(d.get('paths',[])[:5])+(f" and {len(d['paths'])-5+d.get('more',0)} more" if len(d.get('paths',[]))>5 or d.get('more') else '')
 return f"{tgt} uses {src} ({what}), and {src} changed {files}."
def _view(r,names):
 try: d=json.loads(r['detail'])
 except ValueError: d={}
 src=names.get(r['source'],r['source']); tgt=names.get(r['target'],r['target'])
 return dict(id=r['id'],kind=r['kind'],what=r['what'],source=r['source'],source_name=src,source_revision=r['source_rev'],target=r['target'],target_name=tgt,
  state=r['state'],created=r['created'],updated=r['updated'],closed_by=r['closed_by'],closed_at=r['closed_at'] or None,board_task=r['board_task'] or None,
  detail=d,text=_text(r['kind'],src,tgt,r['what'],d))
def _seen(c,auth):
 """The projects this caller may read: None for every project (the owner, the portal, local callers)."""
 return None if not auth or auth=='web' else _readable(c,auth)
def _ok(seen,pid): return seen is None or pid in seen
def _edges(c,pid,seen,ctx):
 """What this project uses from other projects and what uses it: packages and declared uses (copies are found per save, not mapped)."""
 names=_names(c); uses=[]; used_by=[]
 _,_,me=_current(c,pid,ctx); mine={(o['eco'],o['name']) for o in me['provides']}
 for t in _projects(c):
  if t==pid or not _ok(seen,t): continue
  _,_,r=_current(c,t,ctx)
  for o in r['provides']:
   k=(o['eco'],o['name'])
   if k in me['uses'] and k not in mine: uses.append(dict(project=t,name=names.get(t,t),how='package',what=f'{k[0]}:{k[1]}',where=me['uses'][k][0]['path'],version=me['uses'][k][0]['version']))
  for k in mine:
   if k in r['uses'] and k not in {(o['eco'],o['name']) for o in r['provides']}:
    used_by.append(dict(project=t,name=names.get(t,t),how='package',what=f'{k[0]}:{k[1]}',where=r['uses'][k][0]['path'],version=r['uses'][k][0]['version']))
 for u in c.execute('SELECT * FROM impact_uses WHERE project=? OR source=? ORDER BY added',(pid,pid)).fetchall():
  other=u['source'] if u['project']==pid else u['project']
  if not _ok(seen,other): continue
  try: pats=json.loads(u['paths'])
  except ValueError: pats=[]
  row=dict(project=other,name=names.get(other,other),how='declared',what=u['what'],paths=pats,note=u['note'],use=u['id'],by=u['by'])
  (uses if u['project']==pid else used_by).append(row)
 return uses,used_by
def impact_map(project_id: str,closed: bool=False,auth: str=''):
 """The impact map of a project: what it uses from other projects on this hub (uses: their packages, and uses someone declared), what uses
 it (used_by), and the changes in other projects to check here (to_check: open flags, newest first, each with a plain sentence in text;
 closed=true adds the ones checked or dropped lately), plus the flags this project's own changes raised elsewhere (raised). Only projects
 the caller may read are named."""
 with connect() as c:
  project(c,project_id); seen=_seen(c,auth); names=_names(c); ctx={}
  uses,used_by=_edges(c,project_id,seen,ctx)
  states=('open','checked','dropped') if closed else ('open',)
  q=','.join('?'*len(states))
  to=[_view(r,names) for r in c.execute(f'SELECT * FROM impact_flags WHERE target=? AND state IN ({q}) ORDER BY CASE WHEN state=\'open\' THEN 0 ELSE 1 END,updated DESC LIMIT 200',(project_id,*states)) if _ok(seen,r['source'])]
  raised=[_view(r,names) for r in c.execute("SELECT * FROM impact_flags WHERE source=? AND state='open' ORDER BY updated DESC LIMIT 100",(project_id,)) if _ok(seen,r['target'])]
  mark=c.execute('SELECT revision,at FROM impact_marks WHERE project=?',(project_id,)).fetchone()
  return dict(project_id=project_id,uses=uses,used_by=used_by,to_check=to,raised=raised,open=sum(1 for f in to if f['state']=='open'),
   looked_at=dict(revision=mark['revision'],at=mark['at']) if mark else None,settings=_settings(c))
def impact_check(project_id: str,paths: list,auth: str=''):
 """Before changing files: who on this hub would be affected if these paths of the project changed (or were removed). paths are files or
 folders ending in /. Answers affected: [{project, name, kind, what, text}] for the projects the caller may read; nothing is flagged or kept."""
 if not isinstance(paths,list) or not paths or not all(isinstance(p,str) and p.strip() for p in paths): raise ValueError('paths is a list of file paths or folders ending in /')
 if len(paths)>IM_CHANGED_MAX: raise ValueError(f'At most {IM_CHANGED_MAX} paths')
 with connect() as c:
  project(c,project_id); seen=_seen(c,auth); names=_names(c); ctx={}
  rev,man,reads=_current(c,project_id,ctx)
  want=[p.strip().lstrip('/') for p in paths]
  changed={}
  for w in want:
   hits=[p for p in man if p==w or (w.endswith('/') and p.startswith(w))]
   for p in hits or [w]: changed[p]=(man.get(p),'?')   # a different file in its place ('?' never matches a stored file)
  s=dict(_settings(c),libraries='off')   # a planned change names no versions
  found=_affected(c,project_id,changed,reads,reads,s,ctx)
  out=[]
  for f in found:
   if not _ok(seen,f['target']): continue
   out.append(dict(project=f['target'],name=names.get(f['target'],f['target']),kind=f['kind'],what=f['what'],
    text=_text(f['kind'],names.get(project_id,project_id),names.get(f['target'],f['target']),f['what'],f['detail']).replace(' changed ',' would change ',1).replace(f"{names.get(project_id,project_id)} removed",f"{names.get(project_id,project_id)} would change",1)))
  return dict(project_id=project_id,revision=rev,paths=want,affected=out)

# ---- people's and agents' changes -------------------------------------------------------------------------------------------------------
def _clean_patterns(paths):
 if paths is None: return []
 if not isinstance(paths,list) or len(paths)>IM_PATTERNS_MAX or not all(isinstance(p,str) for p in paths): raise ValueError(f'paths is a list of up to {IM_PATTERNS_MAX} files, folders ending in / or patterns like api/*.py')
 out=[]
 for p in paths:
  p=p.strip().lstrip('/')
  if not p: continue
  if '..' in p.split('/') or len(p)>300: raise ValueError('Each path is a file or folder in the project')
  if p not in out: out.append(p)
 return out
def impact_use_set(project_id: str,source_project_id: str,what: str='',paths: list | None=None,note: str='',use_id: str='',auth: str=''):
 """Say that project_id uses source_project_id (its API, a shared module, a service it calls), so the hub flags project_id when a save in
 source_project_id changes it. paths: only these files, folders ending in / or patterns of the source project count (empty: any change but
 the usual per-project files). what: a short name for what is used (such as "the REST API"). use_id changes an earlier one. The caller needs
 to be able to read the source project."""
 if not isinstance(source_project_id,str) or not source_project_id or source_project_id==project_id: raise ValueError('Name another project as the source')
 what=_cut(' '.join(str(what or '').split()),120); note=_cut(' '.join(str(note or '').split()),300); pats=_clean_patterns(paths)
 with connect() as c:
  project(c,project_id)
  try: project(c,source_project_id)
  except ValueError: raise ValueError('Source project not found')
  if not _ok(_seen(c,auth),source_project_id): raise ValueError('Source project not found')   # the same answer as a missing one
  now=time.time()
  if use_id:
   r=c.execute('SELECT id FROM impact_uses WHERE id=? AND project=?',(use_id,project_id)).fetchone()
   if not r: raise ValueError('Use not found')
   c.execute('UPDATE impact_uses SET source=?,what=?,paths=?,note=? WHERE id=?',(source_project_id,what,json.dumps(pats),note,use_id))
  else:
   if c.execute('SELECT count(*) FROM impact_uses WHERE project=?',(project_id,)).fetchone()[0]>=IM_USES_MAX: raise ValueError(f'A project declares at most {IM_USES_MAX} uses')
   use_id='iu_'+secrets.token_hex(8)
   c.execute('INSERT INTO impact_uses(id,project,source,what,paths,note,by,added) VALUES(?,?,?,?,?,?,?,?)',(use_id,project_id,source_project_id,what,json.dumps(pats),note,str(auth or 'web')[:64],now))
 return dict(id=use_id,project_id=project_id,source_project_id=source_project_id,what=what,paths=pats,note=note)
def impact_use_remove(project_id: str,use_id: str,auth: str=''):
 """Take back a declared use of this project (impact_use_set); its open flags stay until checked or dropped."""
 with connect() as c:
  n=c.execute('DELETE FROM impact_uses WHERE id=? AND project=?',(use_id,project_id)).rowcount
 if not n: raise ValueError('Use not found')
 return dict(removed=use_id)
def _flag(c,project_id,flag_id,auth):
 r=c.execute('SELECT * FROM impact_flags WHERE id=? AND target=?',(flag_id,project_id)).fetchone()
 if not r or not _ok(_seen(c,auth),r['source']): raise ValueError('Flag not found')
 return r
def impact_flag_set(project_id: str,flag_id: str,state: str,auth: str=''):
 """Mark a flag on this project checked (it was looked at and is fine, or fixed), dropped (not a real use) or open again."""
 if state not in IM_STATES: raise ValueError('state is one of: '+', '.join(IM_STATES))
 with connect() as c:
  _flag(c,project_id,flag_id,auth); now=time.time()
  if state=='open': c.execute("UPDATE impact_flags SET state='open',closed_by='',closed_at=0,updated=? WHERE id=?",(now,flag_id))
  else: c.execute('UPDATE impact_flags SET state=?,closed_by=?,closed_at=? WHERE id=?',(state,str(auth or 'web')[:64],now,flag_id))
  return _view(c.execute('SELECT * FROM impact_flags WHERE id=?',(flag_id,)).fetchone(),_names(c))
def impact_flag_board(project_id: str,flag_id: str,auth: str=''):
 """Put a task on the agent board to check this project against the change a flag names (and fix what it breaks). The flag is marked
 checked when that task is done."""
 with connect() as c:
  r=_flag(c,project_id,flag_id,auth)
  if r['board_task']:
   t=c.execute('SELECT status FROM board_tasks WHERE id=?',(r['board_task'],)).fetchone()
   if t and t['status'] not in ('done','cancelled'): raise ValueError('A board task for this flag is already open')
  v=_view(r,_names(c))
 detail=(f"{v['text']}\n\nCheck that the project {v['target_name']} (hub project {v['target']}) still works with this change in {v['source_name']} "
  f"(hub project {v['source']}, revision {v['source_revision']}): read what changed there, run this project's tests, and fix what it breaks here. "
  "If nothing needs to change, say so in your answer.")
 from hubstore.board import board_add
 t=board_add(auth or 'web',_cut(f"Check against the change in {v['source_name']}: {v['what']}",120),detail,project_id=project_id,size='small',kind='task')
 with connect() as c: c.execute('UPDATE impact_flags SET board_task=?,updated=? WHERE id=?',(t['id'],time.time(),flag_id))
 return dict(flag=flag_id,board_task=t['id'])

# ---- brief_me, the start page and the alerts list -----------------------------------------------------------------------------------------
def _shown_to_all(c,source,target):
 """True when everyone who may read the target project may read the source too (for answers that have no caller)."""
 for r in c.execute('SELECT g.device FROM grants g JOIN tokens t ON t.id=g.device WHERE g.project=? AND t.restricted IS NOT NULL AND t.restricted<>0',(target,)).fetchall():
  if source not in _granted(c,r[0]): return False
 try:
  from hubstore.teamwork import hub_mode
  if hub_mode(c)=='multi':
   from hubstore.users import _members
   them={m['user'] for m in _members(c,target) if not m['disabled']}
   return them<={m['user'] for m in _members(c,source) if not m['disabled']}
 except Exception: return False
 return True
def impact_lines(c,project_id,most=IM_BRIEF_MAX):
 """Plain lines for the open flags on a project that everyone who reads it may see."""
 names=_names(c); out=[]
 for r in c.execute("SELECT * FROM impact_flags WHERE target=? AND state='open' ORDER BY updated DESC LIMIT 100",(project_id,)).fetchall():
  if _shown_to_all(c,r['source'],project_id): out.append('- '+_view(r,names)['text'])
  if len(out)>=most: break
 return out
def _brief_impact(c,project_id,q,item_max):
 if not project_id: return []
 lines=impact_lines(c,project_id)
 if not lines: return []
 return [dict(title='Changes in other projects to check (impact map)',text='\n'.join(lines)+'\nimpact_map gives them all; mark each checked or dropped there.',ref='impact_map',score=1,pinned=True)]
register_source('impact','Impact map',0.08,_brief_impact,before='living')
def impact_alerts(c):
 """For the hub's alerts list (hubstore/alerts.py): the projects with changes in other projects waiting to be checked."""
 rows=c.execute("SELECT f.target,p.name,count(*) AS n FROM impact_flags f JOIN projects p ON p.id=f.target WHERE f.state='open' GROUP BY f.target,p.name ORDER BY p.name").fetchall()
 return [(r['name'],r['n']) for r in rows]
