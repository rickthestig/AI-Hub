"""Keep a project's README current on each version rise (hub 1.84.0, docs/readme-refresh.md).

When a save raises the project's version past the step the owner chose (a new minor version by default), the hub puts a README refresh on the
agent board for the project: an available agent (a worker) brings the README up to date with what changed since the last refresh, and judges
whether it needs a more substantial rebuild. When it does, a supervisor-tier agent rebuilds it (or, if the owner prefers, the hub asks first).
While a refresh or a rebuild is open, the project's Git link holds its push: with *Ask me after it passes* no offer is made, and with *each
save* nothing is sent, until the README is saved. Commits made in Git still come in. The owner's yes to the push offer still decides the push.

The version is read from a file the owner names, or found among the usual ones (VERSION, package.json, pyproject.toml, Cargo.toml, setup.py,
and VERSION = '1.2.3' or __version__ = '1.2.3' in a top-level Python file such as server.py). It is read when that file changes, so a save that
does not touch it costs nothing. The first look only notes the version: nothing runs until it rises after that.

It is on for every project linked to Git unless the owner turns it off, and the owner can turn it on for any other project (Settings tab,
README refresh). Settings: trigger (minor: a new minor or major version; patch: any rise; major: only a new major version), version_file,
readmes (the README files to keep current), hold_push, rewrite (agent: a supervisor-tier agent rebuilds it when the refresh says so; ask: the
hub asks you first) and guidance (a few lines the agents read, such as how the README should describe the project)."""
import json, re, secrets, threading, time
from hubstore.blobs import iter_blob
from hubstore.db import connect
from hubstore.formats import _cut, clean_path
from hubstore.lookups import _manifest, project
from hubstore.notify_send import notify_event

TRIGGERS=('minor','patch','major'); REWRITES=('agent','ask')
DEFAULTS=dict(on=None,trigger='minor',version_file='',readmes=['README.md'],hold_push=True,rewrite='agent',guidance='')
READMES_MAX=10; GUIDANCE_MAX=1500; RUNS_SHOWN=10; RUNS_KEPT=50
OPEN=('waiting','pending','refreshing','asking','rewriting')   # runs that hold the push (waiting: queued behind another run)
ENDED=('done','skipped','cancelled','off')
WAIT_ALERT=3600        # seconds a refresh may wait for an agent before the owner hears that the push waits on it
VERSION_MAX=64*1024    # a version file larger than this is not read
CANDIDATES=('VERSION','version.txt','package.json','pyproject.toml','Cargo.toml','setup.cfg','setup.py','server.py','version.py','_version.py',
 '__init__.py','app.py','main.py')
SEMVER=r'(\d{1,6})\.(\d{1,6})\.(\d{1,6})'
PY_RE=re.compile(r'^[ \t]*(?:__version__|VERSION)[ \t]*(?::[ \t]*str[ \t]*)?=[ \t]*[\'"]v?'+SEMVER,re.M)
TOML_RE=re.compile(r'^[ \t]*version[ \t]*=[ \t]*[\'"]v?'+SEMVER,re.M)
SETUP_RE=re.compile(r'\bversion[ \t]*=[ \t]*[\'"]v?'+SEMVER)
WORD_RE=re.compile(r'version\W{0,6}v?'+SEMVER,re.I)
BARE_RE=re.compile(r'(?<![\d.])v?'+SEMVER+r'(?![\d])')
VERDICT=re.compile(r'^[\s>*_`#-]*README\s*:\s*(refreshed|rewritten|rewrite needed|needs a rewrite|rewrite)\b[\s*_`:.,-]*(.*)$',re.I|re.M)
_TICK=threading.Lock()

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS readme_refresh(project TEXT PRIMARY KEY,settings TEXT NOT NULL DEFAULT '{}',seen_path TEXT NOT NULL DEFAULT '',
  seen_hash TEXT NOT NULL DEFAULT '',seen_version TEXT NOT NULL DEFAULT '',seen_rev INTEGER NOT NULL DEFAULT 0,refreshed_rev INTEGER NOT NULL DEFAULT 0,
  refreshed_version TEXT NOT NULL DEFAULT '',updated REAL NOT NULL DEFAULT 0);
 CREATE TABLE IF NOT EXISTS readme_runs(id TEXT PRIMARY KEY,project TEXT NOT NULL,from_version TEXT NOT NULL DEFAULT '',to_version TEXT NOT NULL DEFAULT '',
  from_rev INTEGER NOT NULL DEFAULT 0,to_rev INTEGER NOT NULL DEFAULT 0,state TEXT NOT NULL,task TEXT NOT NULL DEFAULT '',rewrite_task TEXT NOT NULL DEFAULT '',
  why TEXT NOT NULL DEFAULT '',by TEXT NOT NULL DEFAULT '',alerted INTEGER NOT NULL DEFAULT 0,created REAL NOT NULL,updated REAL NOT NULL,finished REAL);
 CREATE INDEX IF NOT EXISTS readme_runs_project ON readme_runs(project,state);
 ''')

# ---- settings ------------------------------------------------------------------------------------------------------------------------
def _row(c,project_id): return c.execute('SELECT * FROM readme_refresh WHERE project=?',(project_id,)).fetchone()
def _settings(row):
 try: saved=json.loads(row['settings'] if row else '{}') or {}
 except (TypeError,ValueError): saved={}
 out=dict(DEFAULTS,readmes=list(DEFAULTS['readmes'])); out.update({k:v for k,v in saved.items() if k in DEFAULTS})
 return out
def _linked(c,project_id):
 try: return bool(c.execute('SELECT 1 FROM git_links WHERE project=?',(project_id,)).fetchone())
 except Exception: return False   # the Git link's tables are not there (a hub without hubstore.git_link)
def _enabled(c,project_id,s):
 """On when the owner turned it on, or, left to the hub (on None), when the project is linked to Git: what Git shows is what the README is for."""
 return bool(s['on']) if s['on'] is not None else _linked(c,project_id)
def _clean(given,old):
 if given is None: return old
 if not isinstance(given,dict): raise ValueError('settings must be an object')
 out=dict(old)
 for k,v in given.items():
  if k not in DEFAULTS: raise ValueError(f'settings: unknown setting {k!r}')
  if k=='on':
   if v is not None and not isinstance(v,bool): raise ValueError('settings: on is true, false, or null (on while the project is linked to Git)')
  elif k=='trigger':
   if v not in TRIGGERS: raise ValueError('settings: trigger is minor (a new minor or major version), patch (any rise) or major')
  elif k=='rewrite':
   if v not in REWRITES: raise ValueError('settings: rewrite is agent (a supervisor-tier agent rebuilds it) or ask (you are asked first)')
  elif k=='hold_push':
   if not isinstance(v,bool): raise ValueError('settings: hold_push must be true or false')
  elif k=='version_file':
   if not isinstance(v,str) or len(v)>300: raise ValueError('settings: version_file is a path in the project, or empty to find it')
   v=clean_path(v.strip()) if v.strip() else ''
  elif k=='readmes':
   if not isinstance(v,list) or not 0<len(v)<=READMES_MAX or not all(isinstance(p,str) and 0<len(p.strip())<=300 for p in v):
    raise ValueError(f'settings: readmes is a list of 1 to {READMES_MAX} paths in the project (README.md)')
   v=list(dict.fromkeys(clean_path(p.strip()) for p in v))
  elif k=='guidance':
   if not isinstance(v,str) or len(v)>GUIDANCE_MAX or '\x00' in v: raise ValueError(f'settings: guidance is up to {GUIDANCE_MAX} characters')
   v=v.strip()
  out[k]=v
 return out

# ---- the version -----------------------------------------------------------------------------------------------------------------------
def _parse(v):
 m=re.fullmatch(SEMVER,v or '')
 return tuple(int(x) for x in m.groups()) if m else None
def _version_in(path,text):
 """The x.y.z version a file states, or None. Each kind of file is read its own way; a file named by the owner falls back to a line that
 says version, then to the first x.y.z in it."""
 name=path.rsplit('/',1)[-1].lower()
 if name=='package.json':
  try: v=json.loads(text).get('version')
  except (ValueError,AttributeError): return None
  m=re.fullmatch(r'v?'+SEMVER+r'(?:[-+].*)?',v) if isinstance(v,str) else None
  return '.'.join(m.groups()[:3]) if m else None
 if name in ('pyproject.toml','cargo.toml','setup.cfg'): m=TOML_RE.search(text)
 elif name=='setup.py': m=SETUP_RE.search(text) or PY_RE.search(text)
 elif name.endswith('.py'): m=PY_RE.search(text)
 elif name in ('version','version.txt'): m=BARE_RE.search(text.strip()[:200])
 else: m=PY_RE.search(text) or TOML_RE.search(text) or WORD_RE.search(text) or BARE_RE.search(text)
 return '.'.join(m.groups()[:3]) if m else None
def _blob_text(h):
 data=b''
 for part in iter_blob(h):
  data+=part
  if len(data)>VERSION_MAX: return None
 try: return data.decode('utf-8')
 except UnicodeDecodeError: return None
def _find(man,s):
 """(path, hash, version) of the version file at this manifest: the one the owner named, else the first of CANDIDATES that states one."""
 paths=[s['version_file']] if s['version_file'] else [p for p in CANDIDATES if p in man]
 for p in paths:
  h=man.get(p)
  if not isinstance(h,str): continue
  text=_blob_text(h)
  v=_version_in(p,text) if text is not None else None
  if v: return p,h,v
 return '','',''
def _rises(old,new,trigger):
 a,b=_parse(old),_parse(new)
 if not a or not b or b<=a: return False
 if trigger=='major': return b[0]>a[0]
 if trigger=='minor': return b[:2]>a[:2]
 return True

# ---- runs --------------------------------------------------------------------------------------------------------------------------
def _runs(c,project_id,states=OPEN):
 q=','.join('?'*len(states))
 return c.execute(f'SELECT * FROM readme_runs WHERE project=? AND state IN ({q}) ORDER BY created',(project_id,*states)).fetchall()
def _add_run(c,project_id,old,new,from_rev,to_rev,now,by='version'):
 """A new run for a rise from `old` to `new`. A run that has not reached an agent yet (pending or waiting) takes the newer version instead;
 while another run is out, this one waits behind it, so the README is refreshed once more for what came after."""
 open_=_runs(c,project_id)
 for r in open_:
  if r['state'] in ('pending','waiting'):
   c.execute('UPDATE readme_runs SET to_version=?,to_rev=?,updated=? WHERE id=?',(new or r['to_version'],max(to_rev,r['to_rev']),now,r['id'])); return r['id']
 id='rr_'+secrets.token_hex(6)
 state='waiting' if open_ else 'pending'
 c.execute('INSERT INTO readme_runs(id,project,from_version,to_version,from_rev,to_rev,state,by,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?)',
  (id,project_id,old or '',new or '',from_rev,to_rev,state,_cut(by,80),now,now))
 c.execute('DELETE FROM readme_runs WHERE project=? AND id IN (SELECT id FROM (SELECT id,state,row_number() OVER (ORDER BY created DESC) AS n FROM readme_runs WHERE project=?) WHERE n>? AND state NOT IN (%s))'
  %','.join('?'*len(OPEN)),(project_id,project_id,RUNS_KEPT,*OPEN))
 return id
def _evaluate(c,project_id,now=None):
 """Look at the project's newest revision: note the version the first time, and open a run when it rose past the trigger. Cheap when the
 version file did not change (its hash is compared first). Called in the caller's transaction; returns True when a run was opened."""
 now=time.time() if now is None else now
 row=_row(c,project_id); s=_settings(row)
 if not _enabled(c,project_id,s): return False
 try: latest=project(c,project_id)['revision']
 except ValueError: return False
 if row and row['seen_rev']==latest: return False
 try: man=_manifest(c,project_id,latest) or {}
 except ValueError: return False
 if row and row['seen_path'] and man.get(row['seen_path'])==row['seen_hash'] and (not s['version_file'] or s['version_file']==row['seen_path']):
  c.execute('UPDATE readme_refresh SET seen_rev=?,updated=? WHERE project=?',(latest,now,project_id)); return False
 path,h,v=_find(man,s)
 if not row:
  c.execute('INSERT INTO readme_refresh(project,seen_path,seen_hash,seen_version,seen_rev,refreshed_rev,refreshed_version,updated) VALUES(?,?,?,?,?,?,?,?)',
   (project_id,path,h,v,latest,latest,v,now))
  return False
 old=row['seen_version']
 if path and row['seen_path'] and path!=row['seen_path']: old=''   # another version file: a first look again, not a rise
 c.execute('UPDATE readme_refresh SET seen_path=?,seen_hash=?,seen_version=?,seen_rev=?,updated=? WHERE project=?',
  (path,h,v or old,latest,now,project_id))
 if not old:   # the first version found (the row was made by the settings): the README counts as current for it
  if v: c.execute('UPDATE readme_refresh SET refreshed_rev=?,refreshed_version=? WHERE project=?',(latest,v,project_id))
  return False
 if v and _rises(old,v,s['trigger']):
  _add_run(c,project_id,row['refreshed_version'] or old,v,row['refreshed_rev'] or row['seen_rev'],latest,now)
  _wake(board=True)
  return True
 return False
def push_hold(c,project_id,now=None):
 """For the Git link: the run that holds this project's push (a dict), or None. Looks at the newest revision first, so a save that raised the
 version holds the push before the link could send it."""
 try:
  _evaluate(c,project_id,now)
  row=_row(c,project_id); s=_settings(row)
  if not row or not s['hold_push'] or not _enabled(c,project_id,s): return None
  r=_runs(c,project_id)
  return _run_view(c,r[0]) if r else None
 except Exception: return None   # a fault here must never stop the link: it then sends as before

# ---- the board -------------------------------------------------------------------------------------------------------------------------
def _readme_list(s): return ', '.join(s['readmes'])
def _refresh_detail(c,r,s,name):
 ver=f"version {r['to_version']}" if r['to_version'] else 'its current version'
 since=f"revision {r['from_rev']}" if r['from_rev'] else 'the start'
 parts=[f"Bring the README of {name} up to date for {ver}"+(f" (it was last brought up to date for {r['from_version']})." if r['from_version'] else '.'),'',
  f"What changed: revisions after {since} up to {r['to_rev']}. Read it with changes_since (since_revision={r['from_rev']}) and the project's own notes "
  '(its state page, change history and pending notes) rather than every file.',
  f"README files to keep current: {_readme_list(s)}. If the project keeps another copy of its main README for what it ships (such as a release "
  "template's README.md), keep that in step too.",'']
 if s['guidance']: parts+=["The owner's guidance for the README:",'---',s['guidance'],'---','']
 parts+=['1. Before you start, see what else is being saved (scratchpad_read, locks_list). If another agent is in the middle of changes the README '
  'should describe, pause: wait for their saves, then work from the newest revision. Claim the README files with lock_files while you edit them, '
  'and unlock them after.',
  "2. Refresh it: add what is new, change what changed, take out what is gone, and update version numbers. Keep the README's voice and layout. "
  'Describe only what the project does now; check a claim against the files when you are unsure.',
  '3. Judge whether it needs a more substantial rebuild: its structure no longer fits, most sections are out of date, or how the project '
  'describes itself has changed.',
  '4. Save with patch_files (merge=true, with your session), changing only README files.',
  '5. End your answer with exactly one line: "README: refreshed", or "README: rewrite needed - " and why, in one sentence.','',
  'The hub holds this project\'s push to Git until this is finished'+(', and until a rebuild is finished when you say one is needed.' if s['rewrite']=='agent' else '.')]
 return '\n'.join(parts)
def _rewrite_detail(c,r,s,name,result):
 parts=[f"Rebuild the README of {name}"+(f" for version {r['to_version']}" if r['to_version'] else '')+'. The agent that refreshed it judged that it '
  'needs a more substantial rebuild:','',r['why'] or '(no reason given)','',f"README files: {_readme_list(s)} (and any copy of the main README the "
  "project keeps for what it ships).",'']
 if s['guidance']: parts+=["The owner's guidance for the README:",'---',s['guidance'],'---','']
 parts+=['What the refresh said:','---',_cut(result,2500),'---','',
  "Restructure it so it fits the project as it is now: what it is and who it is for, how to start, what it does, and where the details are. "
  'Check every claim against the files, keep what is still right, and keep links to the docs that exist. Lock the README files while you work '
  '(lock_files), then save with patch_files (merge=true, with your session), changing only README files.',
  'End your answer with exactly one line: "README: rewritten".','',"The hub holds this project's push to Git until this is finished."]
 return '\n'.join(parts)
def _verdict(text):
 """(kind, why) from an agent's answer: rewrite when it says a rebuild is needed, else refreshed. The last README: line counts."""
 found=VERDICT.findall(text or '')
 if not found: return 'refreshed',''
 word,why=found[-1]
 return ('rewrite' if 'rewrite' in word.lower() and word.lower()!='rewritten' else 'refreshed'),_cut(why.strip(' -:.*_`'),300)
def _name(c,project_id):
 r=c.execute('SELECT name FROM projects WHERE id=?',(project_id,)).fetchone()
 return r[0] if r else project_id
def _wake(board=False,git=False):
 try:
  if board:
   from hubstore.board import BOARD_WAKE; BOARD_WAKE.set()
  if git:
   from hubstore.git_link import GL_WAKE; GL_WAKE.set()
 except Exception: pass
def _board_add(title,detail,project_id,size):
 from hubstore.board import board_add
 return board_add('readme-refresh',title,detail,project_id,size,2,None,'task')['id']
def _board_task(c,id):
 if not id: return None
 return c.execute('SELECT status,result,review FROM board_tasks WHERE id=?',(id,)).fetchone()
def _end(c,r,state,now,why=''):
 c.execute('UPDATE readme_runs SET state=?,why=CASE WHEN ?<>\'\' THEN ? ELSE why END,updated=?,finished=? WHERE id=?',(state,why,_cut(why,300),now,now,r['id']))
def _step(project_id,now):
 """One look at one project: open a run when the version rose, put pending runs on the board, and follow the runs out."""
 alerts=[]; add=[]; released=False
 with connect() as c:   # most looks find nothing new: no write lock for those
  row=_row(c,project_id)
  try: latest=project(c,project_id)['revision']
  except ValueError: return
  if row and not _runs(c,project_id) and (row['seen_rev']==latest or not _enabled(c,project_id,_settings(row))): return
  if not row and not _enabled(c,project_id,_settings(None)): return
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  _evaluate(c,project_id,now)
  row=_row(c,project_id); s=_settings(row); name=_name(c,project_id)
  if row and not _enabled(c,project_id,s):   # turned off, or the Git link went: nothing is held any more
   for r in _runs(c,project_id): _end(c,r,'off',now,'README refresh was turned off'); released=True
  for r in _runs(c,project_id,('refreshing','rewriting')):
   tid=r['task'] if r['state']=='refreshing' else r['rewrite_task']; t=_board_task(c,tid)
   if t is None or t['status']=='cancelled':
    _end(c,r,'cancelled',now,'The board task was cancelled' if t else 'The board task was removed'); released=True
    alerts.append(('README refresh cancelled: '+_cut(name,60),'Its board task was '+('cancelled' if t else 'removed')+'. The push to Git no longer waits for it.'))
   elif t['status']=='done':
    kind,why=_verdict(t['result'])
    if r['state']=='refreshing' and kind=='rewrite':
     c.execute("UPDATE readme_runs SET why=?,updated=? WHERE id=?",(why,now,r['id']))
     if s['rewrite']=='ask':
      c.execute("UPDATE readme_runs SET state='asking',updated=? WHERE id=?",(now,r['id']))
      alerts.append((f'README of {_cut(name,60)} needs a rebuild?',f"The refresh for {r['to_version'] or 'this version'} says: {why or 'a rebuild is needed'}. "
       "Decide in the project's Settings tab, README refresh. The push to Git waits for your answer."))
     else: add.append(('rewrite',r['id'],t['result']))
    else:
     _end(c,r,'done',now,why if kind=='rewrite' else ''); released=True
     latest=project(c,project_id)['revision']
     c.execute('UPDATE readme_refresh SET refreshed_rev=?,refreshed_version=? WHERE project=?',(latest,r['to_version'] or row['seen_version'],project_id))
   elif t['status']=='todo' and not r['alerted'] and now-r['updated']>=WAIT_ALERT and s['hold_push']:
    c.execute('UPDATE readme_runs SET alerted=1 WHERE id=?',(r['id'],))
    alerts.append((f'README refresh of {_cut(name,60)} waits for an agent','No agent on the board has taken it yet, so the push to Git waits too. '
     "Check the board's agents, or press Send without waiting in the project's Settings tab, README refresh."))
  if not [r for r in _runs(c,project_id) if r['state']!='waiting']:   # the next waiting run goes once nothing else is out
   nxt=_runs(c,project_id,('waiting',))
   if nxt:
    row=_row(c,project_id)
    c.execute("UPDATE readme_runs SET state='pending',from_rev=?,from_version=?,updated=? WHERE id=?",
     (row['refreshed_rev'] or nxt[0]['from_rev'],row['refreshed_version'] or nxt[0]['from_version'],now,nxt[0]['id']))
  for r in _runs(c,project_id,('pending',)): add.append(('refresh',r['id'],''))
 for what,rid,result in add:
  with connect() as c:
   r=c.execute('SELECT * FROM readme_runs WHERE id=?',(rid,)).fetchone(); row=_row(c,project_id); s=_settings(row); name=_name(c,project_id)
   if what=='refresh':
    title=f"Refresh the README for {r['to_version']}" if r['to_version'] else 'Refresh the README'
    detail,size=_refresh_detail(c,r,s,name),'small'
   else:
    title=f"Rebuild the README for {r['to_version']}" if r['to_version'] else 'Rebuild the README'
    detail,size=_rewrite_detail(c,r,s,name,result),'big'
  try: tid=_board_add(title,detail,project_id,size)
  except Exception as e:
   with connect() as c:
    if r['state']=='pending':
     c.execute('UPDATE readme_runs SET why=?,updated=? WHERE id=?',(_cut(f'Could not add it to the board: {e}',300),now,rid))
   continue
  with connect() as c:
   if what=='refresh': c.execute("UPDATE readme_runs SET state='refreshing',task=?,why='',updated=? WHERE id=?",(tid,now,rid))
   else: c.execute("UPDATE readme_runs SET state='rewriting',rewrite_task=?,updated=? WHERE id=?",(tid,now,rid))
 for title,body in alerts: notify_event('board',title,body)
 if released: _wake(git=True)
def readme_refresh_tick(now=None):
 """The background look (hubweb/maintenance._board, after the board's own; tests call it): every project where the README refresh is on."""
 if not _TICK.acquire(timeout=30): return 0
 try:
  now=time.time() if now is None else now
  with connect() as c:
   c.execute('DELETE FROM readme_refresh WHERE project NOT IN (SELECT id FROM projects)')
   c.execute('DELETE FROM readme_runs WHERE project NOT IN (SELECT id FROM projects)')
   pids={r[0] for r in c.execute('SELECT project FROM readme_refresh')}
   try: pids|={r[0] for r in c.execute('SELECT project FROM git_links')}
   except Exception: pass
  looked=0
  for pid in sorted(pids):
   try: _step(pid,now); looked+=1
   except Exception: pass   # tried again at the next tick
  return looked
 finally: _TICK.release()

# ---- views and the owner's controls ---------------------------------------------------------------------------------------------------------
STATE_WORDS=dict(waiting='waits for the run before it',pending='going on the board',refreshing='an agent refreshes it',asking='waits for your answer on a rebuild',
 rewriting='a supervisor-tier agent rebuilds it',done='done',skipped='sent without waiting',cancelled='cancelled',off='stopped when the refresh was turned off')
def _run_view(c,r):
 d=dict(id=r['id'],from_version=r['from_version'] or None,to_version=r['to_version'] or None,from_revision=r['from_rev'],to_revision=r['to_rev'],
  state=r['state'],words=STATE_WORDS.get(r['state'],r['state']),why=r['why'] or None,created=r['created'],finished=r['finished'],by=r['by'])
 for f,k in (('task','task'),('rewrite_task','rewrite_task')):
  t=_board_task(c,r[f])
  d[k]=dict(id=r[f],status=t['status']) if t else None
 return d
def readme_refresh_get(project_id: str):
 """Admin: the README refresh of one project: its settings, whether it is on (and why), the version file and version found, the last
 refresh, whether it holds the push to Git now, and the latest runs."""
 with connect() as c:
  project(c,project_id); row=_row(c,project_id); s=_settings(row)
  on=_enabled(c,project_id,s); runs=c.execute('SELECT * FROM readme_runs WHERE project=? ORDER BY created DESC LIMIT ?',(project_id,RUNS_SHOWN)).fetchall()
  open_=_runs(c,project_id)
  return dict(project=project_id,settings=s,on=on,linked=_linked(c,project_id),
   why=('on' if s['on'] else 'off') if s['on'] is not None else ('on while the project is linked to Git' if on else 'off until the project is linked to Git'),
   version_file=(row['seen_path'] or None) if row else None,version=(row['seen_version'] or None) if row else None,
   refreshed_version=(row['refreshed_version'] or None) if row else None,refreshed_revision=row['refreshed_rev'] if row else None,
   holds_push=bool(on and s['hold_push'] and open_),runs=[_run_view(c,r) for r in runs])
def readme_refresh_set(project_id: str,settings: dict):
 """Admin: change one project's README refresh. settings (only those given change): on (true, false, or null: on while linked to Git), trigger
 (minor, patch or major), version_file (a path, or empty to find it), readmes (paths), hold_push, rewrite (agent or ask) and guidance."""
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); project(c,project_id); row=_row(c,project_id)
  try: saved=json.loads(row['settings']) if row else {}
  except (TypeError,ValueError): saved={}
  new=_clean(settings,{k:v for k,v in (saved or {}).items() if k in DEFAULTS})
  if row: c.execute('UPDATE readme_refresh SET settings=?,updated=? WHERE project=?',(json.dumps(new,sort_keys=True),now,project_id))
  else: c.execute('INSERT INTO readme_refresh(project,settings,updated) VALUES(?,?,?)',(project_id,json.dumps(new,sort_keys=True),now))
  if 'version_file' in (settings or {}): c.execute("UPDATE readme_refresh SET seen_rev=0 WHERE project=?",(project_id,))   # read the version again
  _evaluate(c,project_id,now)
 _wake(board=True,git=True)
 return readme_refresh_get(project_id)
def readme_refresh_now(project_id: str):
 """Admin: refresh the README now, with what changed since the last refresh, whether or not the version rose. The push waits for it as for a
 rise (when the refresh holds the push)."""
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); latest=project(c,project_id)['revision']
  if not _row(c,project_id): c.execute('INSERT INTO readme_refresh(project,updated) VALUES(?,?)',(project_id,now))
  _evaluate(c,project_id,now); row=_row(c,project_id)
  if not _enabled(c,project_id,_settings(row)): raise ValueError('Turn the README refresh on for this project first')
  _add_run(c,project_id,row['refreshed_version'],row['seen_version'],row['refreshed_rev'] if row['refreshed_rev']<latest else 0,latest,now,'web')
 _step(project_id,now)
 return readme_refresh_get(project_id)
def readme_refresh_release(project_id: str):
 """Admin: stop holding the push for the open runs (Send without waiting). The board tasks go on; what they save goes to Git with the next push."""
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); project(c,project_id)
  n=0
  for r in _runs(c,project_id): _end(c,r,'skipped',now,'You sent the push without waiting'); n+=1
  if not n: raise ValueError('Nothing holds the push')
 _wake(git=True)
 return readme_refresh_get(project_id)
def readme_refresh_rewrite(project_id: str,run_id: str,rebuild: bool=True):
 """Admin: answer a refresh that says the README needs a rebuild (rewrite ask): rebuild=true puts the rebuild on the board, false leaves the
 README as the refresh saved it and lets the push go."""
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  r=c.execute('SELECT * FROM readme_runs WHERE id=? AND project=?',(run_id,project_id)).fetchone()
  if not r or r['state']!='asking': raise ValueError('That refresh is not waiting for an answer')
  if not rebuild:
   _end(c,r,'done',now,r['why']); latest=project(c,project_id)['revision']
   c.execute('UPDATE readme_refresh SET refreshed_rev=?,refreshed_version=? WHERE project=?',(latest,r['to_version'] or '',project_id))
  else:
   t=_board_task(c,r['task']); s=_settings(_row(c,project_id))
   detail=_rewrite_detail(c,r,s,_name(c,project_id),t['result'] if t else '')
 if not rebuild: _wake(git=True); return readme_refresh_get(project_id)
 tid=_board_add(f"Rebuild the README for {r['to_version']}" if r['to_version'] else 'Rebuild the README',detail,project_id,'big')
 with connect() as c: c.execute("UPDATE readme_runs SET state='rewriting',rewrite_task=?,updated=? WHERE id=?",(tid,now,run_id))
 return readme_refresh_get(project_id)
