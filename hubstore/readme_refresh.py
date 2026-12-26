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
hub asks you first; never: only when the owner asks for one) and guidance (a few lines the agents read, such as how the README should
describe the project).

Hub 1.88.0 (docs/readme-refresh.md, "Depth, commit messages and release notes"): a refresh makes minor edits by default, and a full README run
(the README's fullest earlier version as the standard: a picture at the top, a diagram, screenshots and short animated tours) happens only
when the refresh judges that a big feature came in, or when the owner asks for one (full_next, the box for the next refresh, or Full README
run now). The refresh, or the full run, also writes the commit message for the version's push (commit_message; the Git link sends the
revisions it held as one commit with it, hubstore/git_link.py) and the release notes for the version (release_notes, a file such as
docs/releases/{version}.md that a release workflow can publish).

Hub 1.306.4 (docs/readme-refresh.md, "Condensing"): once condense_after versions have passed since the README was last condensed, the next refresh
also trims it (hubstore/readme_condense.py): per-version texts and long feature lists get shorter, the skeleton stays. The count is kept with the
project (since_condense), goes up with each version the hub sees, those that were saved together too, and starts again when a condense ends well."""
import hashlib, json, re, secrets, threading, time
from hubstore.blobs import _sizes, iter_blob
from hubstore.db import connect
from hubstore.formats import _cut, clean_path
from hubstore.lookups import _manifest, project
from hubstore.notify_send import notify_event
from hubstore.places import place_project, place_task
from hubstore import readme_condense as rc

TRIGGERS=('minor','patch','major'); REWRITES=('agent','ask','never')
DEFAULTS=dict(on=None,trigger='minor',version_file='',readmes=['README.md'],hold_push=True,rewrite='agent',guidance='',
 full_next=False,commit_message=True,release_notes='docs/releases/{version}.md',   # 1.88.0: the full-run box, the commit message, the release notes
 condense_after=20)   # 1.306.4: condense the README once this many versions have passed without it (0: only by hand)
CONDENSE_AFTER_MAX=1000
SUBJECT_MAX=72; BODY_MAX=4000   # a commit message's subject line and body (1.88.0)
READMES_MAX=10; GUIDANCE_MAX=1500; RUNS_SHOWN=10; RUNS_KEPT=50
OPEN=('waiting','pending','refreshing','asking','rewriting')   # runs that hold the push (waiting: queued behind another run)
ENDED=('done','skipped','cancelled','off')
WAIT_ALERT=3600        # seconds a refresh may wait for an agent before the owner hears that the push waits on it
VERSION_MAX=64*1024    # a version file larger than this is not read
EMPTY=hashlib.sha256(b'').hexdigest()
README_MAX=2*1024*1024  # a README larger than this is not compared after a condense
CANDIDATES=('VERSION','version.txt','package.json','pyproject.toml','Cargo.toml','setup.cfg','setup.py','server.py','version.py','_version.py',
 '__init__.py','app.py','main.py')
SEMVER=r'(\d{1,6})\.(\d{1,6})\.(\d{1,6})'
PY_RE=re.compile(r'^[ \t]*(?:__version__|VERSION)[ \t]*(?::[ \t]*str[ \t]*)?=[ \t]*[\'"]v?'+SEMVER,re.M)
TOML_RE=re.compile(r'^[ \t]*version[ \t]*=[ \t]*[\'"]v?'+SEMVER,re.M)
SETUP_RE=re.compile(r'\bversion[ \t]*=[ \t]*[\'"]v?'+SEMVER)
WORD_RE=re.compile(r'version\W{0,6}v?'+SEMVER,re.I)
BARE_RE=re.compile(r'(?<![\d.])v?'+SEMVER+r'(?![\d])')
VERDICT=re.compile(r'^[\s>*_`#-]*README\s*:\s*(refreshed|rewritten|rewrite needed|needs a rewrite|rewrite|full (?:readme )?run needed|full (?:readme )?run done)\b[\s*_`:.,-]*(.*)$',re.I|re.M)
COMMIT_BLOCK=re.compile(r'^[\s>*_`#-]*BEGIN COMMIT MESSAGE[\s*_`:]*$\n(.*?)\n[\s>*_`#-]*END COMMIT MESSAGE[\s*_`]*$',re.I|re.M|re.S)
NOT_IN_MESSAGE=re.compile(r'^\s*(?:co-authored-by|signed-off-by|hub-[a-z-]+)\s*:.*$',re.I|re.M)   # the hub adds its own trailers, and never a co-author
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
 _have=[r[1] for r in c.execute('PRAGMA table_info(readme_runs)')]
 for _col,_kind in (('commit_msg',"TEXT NOT NULL DEFAULT ''"),('full','INTEGER NOT NULL DEFAULT 0'),('saved_rev','INTEGER NOT NULL DEFAULT 0'),   # 1.88.0; saved_rev 1.154.0
  ('condense','INTEGER NOT NULL DEFAULT 0'),('size_from','INTEGER NOT NULL DEFAULT 0'),('size_to','INTEGER NOT NULL DEFAULT 0')):   # 1.306.4: condense 1 it was due, 2 asked for by hand
  if _col not in _have: c.execute(f'ALTER TABLE readme_runs ADD COLUMN {_col} {_kind}')
 _have=[r[1] for r in c.execute('PRAGMA table_info(readme_refresh)')]
 for _col,_kind in (('condensed_version',"TEXT NOT NULL DEFAULT ''"),('condensed_rev','INTEGER NOT NULL DEFAULT 0'),('since_condense','INTEGER NOT NULL DEFAULT -1')):   # 1.306.4; -1: not counted yet
  if _col not in _have: c.execute(f'ALTER TABLE readme_refresh ADD COLUMN {_col} {_kind}')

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
   if v not in REWRITES: raise ValueError('settings: rewrite is agent (a supervisor-tier agent does the full README run), ask (you are asked first) '
    'or never (a full run only when you ask for one)')
  elif k in ('hold_push','full_next','commit_message'):
   if not isinstance(v,bool): raise ValueError(f'settings: {k} must be true or false')
  elif k=='condense_after':
   if type(v) is not int or not 0<=v<=CONDENSE_AFTER_MAX: raise ValueError(f'settings: condense_after is how many versions may pass before the README is condensed, 1 to {CONDENSE_AFTER_MAX}, or 0 for only by hand')
  elif k=='release_notes':
   if not isinstance(v,str) or len(v)>300: raise ValueError('settings: release_notes is a path such as docs/releases/{version}.md, or empty for none')
   v=v.strip()
   if v:
    if v.count('{version}')>1 or re.search(r'\{(?!version\})',v): raise ValueError('settings: release_notes may hold {version} once, and no other {...}')
    clean_path(v.replace('{version}','1.0.0'))   # raises on a path the hub refuses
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
def _blob_text(h,most=VERSION_MAX):
 data=b''
 for part in iter_blob(h):
  data+=part
  if len(data)>most: return None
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
def _add_run(c,project_id,old,new,from_rev,to_rev,now,by='version',full=False,condense=0):
 """A new run for a rise from `old` to `new`. A run that has not reached an agent yet (pending or waiting) takes the newer version instead;
 while another run is out, this one waits behind it, so the README is refreshed once more for what came after."""
 open_=_runs(c,project_id)
 for r in open_:
  if r['state'] in ('pending','waiting'):
   c.execute('UPDATE readme_runs SET to_version=?,to_rev=?,full=MAX(full,?),condense=MAX(condense,?),updated=? WHERE id=?',(new or r['to_version'],max(to_rev,r['to_rev']),int(bool(full)),condense,now,r['id']))
   return r['id']
 id='rr_'+secrets.token_hex(6)
 state='waiting' if open_ else 'pending'
 c.execute('INSERT INTO readme_runs(id,project,from_version,to_version,from_rev,to_rev,state,by,full,condense,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
  (id,project_id,old or '',new or '',from_rev,to_rev,state,_cut(by,80),int(bool(full)),condense,now,now))
 c.execute('DELETE FROM readme_runs WHERE project=? AND id IN (SELECT id FROM (SELECT id,state,row_number() OVER (ORDER BY created DESC) AS n FROM readme_runs WHERE project=?) WHERE n>? AND state NOT IN (%s))'
  %','.join('?'*len(OPEN)),(project_id,project_id,RUNS_KEPT,*OPEN))
 return id
# ---- condensing (hub 1.306.4) ----------------------------------------------------------------------------------------------------------------------
def _since(c,row,s):
 """How many versions have passed since the README was last condensed. A project whose refreshes began before the hub counted starts from the
 oldest run it still knows: those versions went into its README too."""
 if not row: return 0
 if row['since_condense']>=0: return row['since_condense']
 r=c.execute("SELECT from_version FROM readme_runs WHERE project=? AND from_version<>'' ORDER BY created LIMIT 1",(row['project'],)).fetchone()
 return rc.steps(r[0],row['seen_version'],s['trigger']) if r else 0
def _readme_size(c,project_id,s):
 """The bytes of the README files at the newest revision, together, and of the longest one."""
 try: man=_manifest(c,project_id,project(c,project_id)['revision']) or {}
 except ValueError: return 0,0
 sizes=_sizes(c,[man[p] for p in s['readmes'] if isinstance(man.get(p),str)]).values()
 return sum(sizes),max(sizes,default=0)
def _due(c,project_id,row,s):
 """Whether the next refresh condenses too: enough versions passed, and the README is long enough for it to be worth an agent's time."""
 return bool(s['condense_after']) and _since(c,row,s)>=s['condense_after'] and _readme_size(c,project_id,s)[1]>=rc.CONDENSE_MIN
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
 if v: c.execute('UPDATE readme_refresh SET since_condense=? WHERE project=?',(_since(c,row,s)+rc.steps(old,v,s['trigger']),project_id))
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
def _notes_path(s,r):
 """Where the release notes for run r go, or '' (none asked for, or no version to name the file after)."""
 p=s.get('release_notes') or ''
 if not p: return ''
 if '{version}' in p:
  if not r['to_version']: return ''
  p=p.replace('{version}',r['to_version'])
 try: return clean_path(p)
 except ValueError: return ''
def _common_parts(r,s):
 """The release notes and the commit message: what both kinds of task write besides the README."""
 ver=r['to_version'] or 'this version'
 parts=[]
 notes=_notes_path(s,r)
 if notes:
  parts+=[f'Release notes: write {notes}, the notes for {ver} that a release on GitHub (or anywhere else) publishes. If it is already there, '
   'improve it rather than start over. Open with one plain sentence on what this version brings. Then short lists under "New", "Changed" '
   'and "Fixed" (leave out a list with nothing in it): each item says what people can now do, or what works better, and why it matters, in '
   'words a user of the project understands. No file lists, revision numbers, internal names or private details (no names of people, '
   'computers, keys or addresses). Save it in the same save as the README.','']
 if s.get('commit_message',True):
  parts+=['Commit message: the hub sends this version to Git as one commit, and you write its message. Put it in your answer between a line '
   '"BEGIN COMMIT MESSAGE" and a line "END COMMIT MESSAGE": first a subject line of at most 72 characters in the imperative ("Add ...", '
   '"Fix ...") that names the version and its main change, then a blank line, then a short body: what changed and why, as a few lines or '
   'a short list. No co-author or sign-off lines, no "Hub-" lines (the hub adds its own), no secrets, keys, addresses or private details. '
   'The hub checks it and makes one itself if yours is missing or holds anything that looks like a secret.','']
 return parts
def _saves_what(s,r):
 more=[x for x in (_notes_path(s,r),rc.ARCHIVE if r['condense'] else '') if x]
 return 'only README files'+(' and '+' and '.join(more) if more else '')
def _condense_part(c,r,s):
 n=_since(c,_row(c,r['project']),s)
 return [rc.detail(s['release_notes'],n if r['condense']==1 else 0),''] if r['condense'] else []
def _refresh_detail(c,r,s,name):
 ver=f"version {r['to_version']}" if r['to_version'] else 'its current version'
 since=f"revision {r['from_rev']}" if r['from_rev'] else 'the start'
 parts=[f"Bring the README of {name} up to date for {ver}"+(f" (it was last brought up to date for {r['from_version']})." if r['from_version'] else '.'),'',
  'What changed: nothing since then, so only condense it.' if r['condense'] and r['from_rev'] and r['from_rev']==r['to_rev'] else
  f"What changed: revisions after {since} up to {r['to_rev']}. Read it with changes_since (since_revision={r['from_rev']}) and the project's own notes "
  '(its state page, change history and pending notes) rather than every file.',
  f"README files to keep current: {_readme_list(s)}. If the project keeps another copy of its main README for what it ships (such as a release "
  "template's README.md), keep that in step too.",'']
 if s['guidance']: parts+=["The owner's guidance for the README:",'---',s['guidance'],'---','']
 parts+=_condense_part(c,r,s)+_common_parts(r,s)
 if s['rewrite']=='never':
  judge=('3. Judge whether this version brings a big feature (or the README no longer fits the project). The owner asks for a full README run '
   'themselves, so do not ask for one: say in your answer, in one sentence, if you think one is due.')
  last='5. End your answer with exactly one line: "README: refreshed".'
 else:
  judge=('3. Judge whether it needs a full README run instead: this version brings a big feature (a new main area, a new way of working, '
   'something the README\'s opening and pictures should show), its structure no longer fits, most sections are out of date, or how the project '
   'describes itself has changed. Small additions, fixes and version numbers are not reasons.')
  last='5. End your answer with exactly one line: "README: refreshed", or "README: full run needed - " and why, in one sentence.'
 parts+=['1. Before you start, see what else is being saved (scratchpad_read, locks_list). If another agent is in the middle of changes the README '
  'should describe, pause: wait for their saves, then work from the newest revision. Claim the files you change with lock_files while you edit them, '
  'and unlock them after.',
  "2. Make minor edits to keep it current: add what is new, change what changed, take out what is gone, and update version numbers. Keep the "
  "README's voice, layout"+(' and pictures' if r['condense'] else ', pictures and length')+"; do not rewrite sections that are still right. A new feature gets a row or a section "
  'of its own, or a few words in the one it belongs to: never add it to a sentence, paragraph or list item that sums up what the project does. The opening stays at '
  'a few main points; a version changes it only when one of those points changes. Describe only what the project does now; check a '
  'claim against the files when you are unsure.'+(' Then condense it, as described above.' if r['condense'] else ''),
  judge,
  f'4. Save with patch_files (merge=true, with your session), changing {_saves_what(s,r)}.',
  last,'',
  'The hub holds this project\'s push to Git until this is finished'+(', and until a full README run is finished when you say one is needed.' if s['rewrite']=='agent' else '.')]
 return '\n'.join(parts)
def _rewrite_detail(c,r,s,name,result):
 ver=f" for version {r['to_version']}" if r['to_version'] else ''
 if result:
  head=[f"Do a full README run for {name}{ver}. The agent that refreshed it judged that it needs one:",'',r['why'] or '(no reason given)','']
 else:
  since=f"revision {r['from_rev']}" if r['from_rev'] else 'the start'
  head=[f"Do a full README run for {name}{ver}: the owner asked for one. What changed: revisions after {since} up to {r['to_rev']} "
   f"(changes_since with since_revision={r['from_rev']}, and the project's own notes).",'']
 parts=head+[f"README files: {_readme_list(s)} (and any copy of the main README the project keeps for what it ships).",'']
 if s['guidance']: parts+=["The owner's guidance for the README:",'---',s['guidance'],'---','']
 if result: parts+=['What the refresh said:','---',_cut(result,1500 if r['condense'] else 2500),'---','']
 if result and r['condense']: parts+=['The refresh has condensed the README: keep it that short.','']
 elif r['condense']: parts+=_condense_part(c,r,s)
 parts+=['The standard: the fullest, best-made version this README has had (look back with file_history and file_versions, and at any copy the '
  'project ships), brought up to date. A full run means:',
  '- A picture at the top and links to the main sections; who the project is for and what it does, in a few lines; a quick start.',
  '- How it works, as a small diagram (an animated SVG where the README had one) or a short list.',
  '- What it does, as a table or short sections that link to the docs that exist.',
  '- Screenshots of the main screens, and short animated tours (animated WebP or GIF) where the README had them or where a flow is easier to '
  'show than to tell. Keep each picture small enough for a README.',
  "- What's new, troubleshooting and where to get help, kept as the project keeps them.",'',
  'Screenshots and tours: use the project\'s own screenshot or layout-check script when it has one, or a browser you can drive (such as '
  'Playwright with Chromium) on a throwaway copy of the project filled with made-up sample data only: never real names, keys, addresses or '
  'anyone\'s own data. Animated tours can be put together from a few screenshots (for example with Pillow). Send each picture with upload_part '
  'and save it with patch_files by its hash. If you cannot run a browser, keep the pictures the README has, say which ones are out of date '
  'in your answer, and do the rest.','',
  "Check every claim against the files, keep what is still right, and keep links to the docs that exist. Lock the files you change while you "
  f"work (lock_files), then save with patch_files (merge=true, with your session), changing {_saves_what(s,r)} and the README's pictures.",'']
 parts+=_common_parts(r,s)
 parts+=['End your answer with exactly one line: "README: full run done".','',"The hub holds this project's push to Git until this is finished."]
 return '\n'.join(parts)
def _verdict(text):
 """(kind, why) from an agent's answer: rewrite when it says a full README run (a rebuild) is needed, else refreshed. The last README: line
 counts."""
 found=VERDICT.findall(text or '')
 if not found: return 'refreshed',''
 word,why=found[-1]; w=' '.join(word.lower().split())
 return ('rewrite' if w in ('rewrite','rewrite needed','needs a rewrite') or w.endswith('run needed') else 'refreshed'),_cut(why.strip(' -:.*_`'),300)
def _commit_message(text):
 """The commit message an agent wrote between BEGIN COMMIT MESSAGE and END COMMIT MESSAGE (the last such block), cleaned: no code fences,
 no co-author, sign-off or Hub- lines, a subject of at most SUBJECT_MAX characters, a body of at most BODY_MAX. '' when there is none, or
 when anything in it looks like a secret (the Git link then makes its own)."""
 found=COMMIT_BLOCK.findall(text or '')
 if not found: return ''
 msg=found[-1].replace('\r','')
 msg=re.sub(r'^[ \t]*```[\w-]*[ \t]*$','',msg,flags=re.M)
 msg=NOT_IN_MESSAGE.sub('',msg)
 lines=[l.rstrip() for l in msg.split('\n')]
 while lines and not lines[0].strip(): lines.pop(0)
 if not lines: return ''
 subject=' '.join(lines[0].split()).strip('#*`"\' ')
 if len(subject)>SUBJECT_MAX:
  cut=subject[:SUBJECT_MAX+1]; subject=(cut.rsplit(' ',1)[0] if ' ' in cut else cut[:SUBJECT_MAX]).rstrip(' ,;:-')
 if not subject: return ''
 body=re.sub(r'\n{3,}','\n\n','\n'.join(lines[1:])).strip('\n')
 if len(body)>BODY_MAX: body=body[:BODY_MAX].rsplit('\n',1)[0]
 out=subject+('\n\n'+body if body.strip() else '')
 if '\x00' in out: return ''
 try:
  from hubstore.secret_checks import find
  if find(out): return ''
 except Exception: return ''
 return out
def commit_message_for(c,project_id,first,last):
 """For the Git link: the commit message a finished refresh (or full README run) wrote for a version whose rise is among revisions first to
 last, or ''. The newest one wins. '' when the owner turned commit_message off."""
 try:
  s=_settings(_row(c,project_id))
  if not s['commit_message']: return ''
  r=c.execute("SELECT commit_msg FROM readme_runs WHERE project=? AND state='done' AND commit_msg<>'' AND to_rev BETWEEN ? AND ? "
   'ORDER BY to_rev DESC,finished DESC LIMIT 1',(project_id,first,last)).fetchone()
  return r[0] if r else ''
 except Exception: return ''
def message_waits(c,project_id,after):
 """For the Git link: True when a finished run wrote a commit message for a version rise after revision `after` (one not sent yet)."""
 try:
  if not _settings(_row(c,project_id))['commit_message']: return False
  return bool(c.execute("SELECT 1 FROM readme_runs WHERE project=? AND state='done' AND commit_msg<>'' AND to_rev>?",(project_id,after)).fetchone())
 except Exception: return False
def version_at(c,project_id,rev):
 """For the Git link: the project's version at a revision ('' when none is found)."""
 try:
  s=_settings(_row(c,project_id))
  return _find(_manifest(c,project_id,rev) or {},s)[2] or ''
 except Exception: return ''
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
def _clear_full_next(c,project_id):
 row=_row(c,project_id)
 try: saved=json.loads(row['settings']) if row else {}
 except (TypeError,ValueError): saved={}
 if saved.get('full_next'):
  saved['full_next']=False
  c.execute('UPDATE readme_refresh SET settings=? WHERE project=?',(json.dumps(saved,sort_keys=True),project_id))
def _end(c,r,state,now,why=''):
 c.execute('UPDATE readme_runs SET state=?,why=CASE WHEN ?<>\'\' THEN ? ELSE why END,updated=?,finished=? WHERE id=?',(state,why,_cut(why,300),now,now,r['id']))
def _covered(c,project_id,r,now):
 """Hub 1.154.0 (Work Log P0, "keep README refreshes in order"): a finished run covers the revisions it was given (to_rev), not the revision
 the project had reached when it finished. The documentation save itself is kept apart (saved_rev), so a run queued behind it still covers
 what came after its own start, exactly once."""
 row=_row(c,project_id); latest=project(c,project_id)['revision']
 had=(row['refreshed_rev'] or 0) if row else 0
 if (r['to_rev'] or 0)>=had: covered,version=r['to_rev'] or had,r['to_version'] or (row['seen_version'] if row else '')
 else: covered,version=had,row['refreshed_version']   # an older run finishing late never moves the mark back
 c.execute('UPDATE readme_refresh SET refreshed_rev=?,refreshed_version=? WHERE project=?',(covered,version,project_id))
 c.execute('UPDATE readme_runs SET saved_rev=? WHERE id=?',(latest,r['id']))
 if r['condense'] and row:   # 1.306.4: the count starts again, with the versions that came while it was out
  s=_settings(row)
  c.execute('UPDATE readme_refresh SET condensed_version=?,condensed_rev=?,since_condense=? WHERE project=?',
   (r['to_version'],latest,rc.steps(r['to_version'],row['seen_version'],s['trigger']),project_id))
  c.execute('UPDATE readme_runs SET size_to=? WHERE id=?',(_readme_size(c,project_id,s)[0],r['id']))
def _bad_range(r):
 """Why run r must not go out (its range is reversed: revisions after to_rev were already covered), or ''."""
 if r['from_rev'] and r['to_rev'] and r['to_rev']<r['from_rev']:
  return f"Revisions up to {r['to_rev']} were already covered (the README was last brought up to date through revision {r['from_rev']})"
 return ''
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
    alerts.append(('README refresh cancelled: '+_cut(name,60),'Its board task was '+('cancelled' if t else 'removed')+'. The push to Git no longer waits for it.',place_project(project_id,'settings','readme-refresh-panel')))
   elif t['status']=='done':
    kind,why=_verdict(t['result'])
    msg=_commit_message(t['result']) if s['commit_message'] else ''
    if msg: c.execute('UPDATE readme_runs SET commit_msg=? WHERE id=?',(msg,r['id']))   # a full run's message takes the refresh's place
    if r['state']=='refreshing' and kind=='rewrite' and s['rewrite']!='never':
     c.execute("UPDATE readme_runs SET why=?,updated=? WHERE id=?",(why,now,r['id']))
     if s['rewrite']=='ask':
      c.execute("UPDATE readme_runs SET state='asking',updated=? WHERE id=?",(now,r['id']))
      alerts.append((f'README of {_cut(name,60)} needs a full run?',f"The refresh for {r['to_version'] or 'this version'} says: {why or 'a full README run is needed'}. "
       "Decide in the project's Settings tab, README refresh. The push to Git waits for your answer.",place_project(project_id,'settings','readme-refresh-panel')))
     else: add.append(('rewrite',r['id'],t['result']))
    else:
     _end(c,r,'done',now,why if kind=='rewrite' else ''); released=True
     _covered(c,project_id,r,now)
   elif t['status']=='todo' and not r['alerted'] and now-r['updated']>=WAIT_ALERT and s['hold_push']:
    c.execute('UPDATE readme_runs SET alerted=1 WHERE id=?',(r['id'],))
    alerts.append((f'README refresh of {_cut(name,60)} waits for an agent','No agent on the board has taken it yet, so the push to Git waits too. '
     "Check the board's agents, or press Send without waiting in the project's Settings tab, README refresh.",place_task(tid)))
  if not [r for r in _runs(c,project_id) if r['state']!='waiting']:   # the next waiting run goes once nothing else is out
   nxt=_runs(c,project_id,('waiting',))
   if nxt:
    row=_row(c,project_id)
    c.execute("UPDATE readme_runs SET state='pending',from_rev=?,from_version=?,updated=? WHERE id=?",
     (row['refreshed_rev'] or nxt[0]['from_rev'],row['refreshed_version'] or nxt[0]['from_version'],now,nxt[0]['id']))
  for r in _runs(c,project_id,('pending',)):
   bad=_bad_range(r)
   if bad: _end(c,r,'skipped',now,bad); released=True; continue   # 1.154.0: a reversed range is never sent
   full=bool(r['full'])
   if not full and s['full_next']:   # the owner ticked the box for the next refresh: this one is a full README run
    full=True; c.execute('UPDATE readme_runs SET full=1 WHERE id=?',(r['id'],))
   if full: _clear_full_next(c,project_id)
   how=r['condense'] or int(_due(c,project_id,_row(c,project_id),s))
   if how: c.execute('UPDATE readme_runs SET condense=?,size_from=? WHERE id=?',(how,_readme_size(c,project_id,s)[0],r['id']))
   add.append(('full' if full else 'refresh',r['id'],''))
 for what,rid,result in add:
  with connect() as c:
   r=c.execute('SELECT * FROM readme_runs WHERE id=?',(rid,)).fetchone(); row=_row(c,project_id); s=_settings(row); name=_name(c,project_id)
   if what=='refresh':
    title=('Refresh and condense the README' if r['condense'] else 'Refresh the README')+(f" for {r['to_version']}" if r['to_version'] else '')
    detail,size=_refresh_detail(c,r,s,name),'big' if r['condense'] else 'small'   # what may go from a README is a judgement: the supervisor's, when there is one
   else:
    title=f"Full README run for {r['to_version']}" if r['to_version'] else 'Full README run'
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
 for title,body,to in alerts: notify_event('board',title,body,open=to)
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
STATE_WORDS=dict(waiting='waits for the run before it',pending='going on the board',refreshing='an agent refreshes it',asking='waits for your answer on a full README run',
 rewriting='a supervisor-tier agent does a full README run',done='done',skipped='sent without waiting',cancelled='cancelled',off='stopped when the refresh was turned off')
def _run_view(c,r):
 d=dict(id=r['id'],from_version=r['from_version'] or None,to_version=r['to_version'] or None,from_revision=r['from_rev'],to_revision=r['to_rev'],
  state=r['state'],words='an agent refreshes and condenses it' if r['condense'] and r['state']=='refreshing' else STATE_WORDS.get(r['state'],r['state']),why=r['why'] or None,created=r['created'],finished=r['finished'],by=r['by'],
  full=bool(r['full']),condense=bool(r['condense']),size_from=r['size_from'] or None,size_to=r['size_to'] or None,commit_subject=(r['commit_msg'].split('\n',1)[0] if r['commit_msg'] else None),saved_revision=r['saved_rev'] or None)
 for f,k in (('task','task'),('rewrite_task','rewrite_task')):
  t=_board_task(c,r[f])
  d[k]=dict(id=r[f],status=t['status']) if t else None
 return d
def readme_refresh_get(project_id: str):
 """Admin: the README refresh of one project: its settings, whether it is on (and why), the version file and version found, the last
 refresh, how many versions passed since the README was condensed and whether that is due (condense), whether it holds the push to Git now, and
 the latest runs."""
 with connect() as c:
  project(c,project_id); row=_row(c,project_id); s=_settings(row)
  on=_enabled(c,project_id,s); runs=c.execute('SELECT * FROM readme_runs WHERE project=? ORDER BY created DESC LIMIT ?',(project_id,RUNS_SHOWN)).fetchall()
  open_=_runs(c,project_id)
  return dict(project=project_id,settings=s,on=on,linked=_linked(c,project_id),
   why=('on' if s['on'] else 'off') if s['on'] is not None else ('on while the project is linked to Git' if on else 'off until the project is linked to Git'),
   version_file=(row['seen_path'] or None) if row else None,version=(row['seen_version'] or None) if row else None,
   refreshed_version=(row['refreshed_version'] or None) if row else None,refreshed_revision=row['refreshed_rev'] if row else None,
   condense=dict(versions=_since(c,row,s),version=(row['condensed_version'] or None) if row else None,due=_due(c,project_id,row,s),
    size=_readme_size(c,project_id,s)[1],least=rc.CONDENSE_MIN),
   holds_push=bool(on and s['hold_push'] and open_),runs=[_run_view(c,r) for r in runs])
def readme_refresh_set(project_id: str,settings: dict):
 """Admin: change one project's README refresh. settings (only those given change): on (true, false, or null: on while linked to Git), trigger
 (minor, patch or major), version_file (a path, or empty to find it), readmes (paths), hold_push, rewrite (agent, ask or never), guidance,
 full_next (the next refresh is a full README run), commit_message (the refresh writes the push's commit message), release_notes (a path
 that may hold {version}, or empty for none) and condense_after (the refresh also condenses the README once this many versions have passed
 without it; 0: only by hand)."""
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
def readme_refresh_now(project_id: str,full: bool=False,condense: bool=False):
 """Admin: refresh the README now, with what changed since the last refresh, whether or not the version rose. The push waits for it as for a
 rise (when the refresh holds the push). full=true makes it a full README run (a supervisor-tier agent, pictures and all). condense=true has it
 condense the README too, however few versions have passed."""
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); latest=project(c,project_id)['revision']
  if not _row(c,project_id): c.execute('INSERT INTO readme_refresh(project,updated) VALUES(?,?)',(project_id,now))
  _evaluate(c,project_id,now); row=_row(c,project_id)
  if not _enabled(c,project_id,_settings(row)): raise ValueError('Turn the README refresh on for this project first')
  if condense and not _readme_size(c,project_id,_settings(row))[1]: raise ValueError('There is no README to condense: '+_readme_list(_settings(row)))
  _add_run(c,project_id,row['refreshed_version'],row['seen_version'],row['refreshed_rev'] if row['refreshed_rev']<latest or condense and not full else 0,latest,now,'web',bool(full),2 if condense else 0)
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
 """Admin: answer a refresh that says the README needs a full README run (rewrite ask): rebuild=true puts the full run on the board, false
 leaves the README as the refresh saved it and lets the push go."""
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  r=c.execute('SELECT * FROM readme_runs WHERE id=? AND project=?',(run_id,project_id)).fetchone()
  if not r or r['state']!='asking': raise ValueError('That refresh is not waiting for an answer')
  if rebuild: _clear_full_next(c,project_id)
  if not rebuild:
   _end(c,r,'done',now,r['why']); _covered(c,project_id,r,now)
  else:
   t=_board_task(c,r['task']); s=_settings(_row(c,project_id))
   detail=_rewrite_detail(c,r,s,_name(c,project_id),t['result'] if t else '')
 if not rebuild: _wake(git=True); return readme_refresh_get(project_id)
 tid=_board_add(f"Full README run for {r['to_version']}" if r['to_version'] else 'Full README run',detail,project_id,'big')
 with connect() as c: c.execute("UPDATE readme_runs SET state='rewriting',rewrite_task=?,updated=? WHERE id=?",(tid,now,run_id))
 return readme_refresh_get(project_id)

# ---- 1.154.0: what a README run may change, checked before its review (Work Log P0) ---------------------------------------------------------
PICTURE=re.compile(r'\.(?:png|jpe?g|gif|webp|svg)$',re.I)
def _rr_requirements(c,t,ev):
 """For hubstore/board_verify.py: a README refresh (or full run) changes only the README files and the release notes (a full run its
 pictures too), writes a commit subject of at most SUBJECT_MAX characters, and writes the release notes it was asked for."""
 if t['created_by']!='readme-refresh': return []
 r=c.execute('SELECT * FROM readme_runs WHERE task=? OR rewrite_task=? ORDER BY created DESC LIMIT 1',(t['id'],t['id'])).fetchone()
 if not r: return []
 s=_settings(_row(c,t['project'])); notes=_notes_path(s,r); full=t['id']==r['rewrite_task'] or bool(r['full'])
 allowed=set(s['readmes'])|({notes} if notes else set())
 out=[]
 if r['condense']: allowed.add(rc.ARCHIVE)
 stray=[p for p in ev.get('touched',[]) if p not in allowed and not (full and PICTURE.search(p)) and not p.endswith('/README.md')]
 if stray:
  out.append(dict(claim='changes only the README files'+(' and the release notes' if notes else '')+(' and the archive page' if r['condense'] else ''),kind='paths',state='mismatch',
   evidence='It also changed '+', '.join(stray[:5])+(f' and {len(stray)-5} more' if len(stray)>5 else ''),said=''))
 found=COMMIT_BLOCK.findall(t['result'] or '')
 if found and s.get('commit_message',True):
  first=next((l.strip().strip('#*`"\' ') for l in found[-1].replace('\r','').split('\n') if l.strip() and not l.strip().startswith('```')),'')
  if len(first)>SUBJECT_MAX:
   out.append(dict(claim='a commit subject of at most %d characters'%SUBJECT_MAX,kind='commit',state='mismatch',
    evidence=f'Its subject line is {len(first)} characters (the hub would cut it)',said=_cut(first,120)))
 if notes:
  after=ev.get('full_after') if ev.get('full_after') is not None else ev.get('after',{})
  h=after.get(notes) if after else None
  if not h and notes not in ev.get('touched',[]):
   out.append(dict(claim=f'release notes in {notes}',kind='notes',state='mismatch' if ev.get('touched') else 'unverified',
    evidence=f'{notes} is not in what it saved' if ev.get('touched') else 'No save from this run was found',said=''))
  elif h:
   text=_text_of(ev,notes,h)
   if text is not None and not text.strip():
    out.append(dict(claim=f'release notes in {notes}',kind='notes',state='mismatch',evidence=f'{notes} is empty',said=''))
 return out+(_condense_findings(s,ev) if r['condense'] else _grown_findings(s,ev))
def _text_of(ev,path,h,most=VERSION_MAX):
 """The text of a file a run touched, staged or saved, or None when it cannot be read. A staged text is not stored yet: until 1.306.4 it read as
 empty, and release notes that were there came back as missing."""
 staged=ev.get('staged') or {}
 if path in staged: return staged[path]
 try: text=_blob_text(h,most) if h else None
 except (ValueError,OSError): return None
 return None if text=='' and h!=EMPTY else text
def _readmes_touched(s,ev):
 """(path, text before, text after) of each README a run changed whose texts can be read."""
 for p in ev.get('touched',[]):
  if p not in s['readmes'] and p!='README.md' and not p.endswith('/README.md'): continue
  old=_text_of({},p,ev.get('before',{}).get(p),README_MAX); new=_text_of(ev,p,ev.get('after',{}).get(p),README_MAX)
  if old is not None and new is not None: yield p,old,new
def _grown_findings(s,ev):
 """1.312.4: an ordinary refresh that went on adding to a paragraph that is a long list already."""
 return [dict(claim=f'kept {p} as easy to read as it was',kind='readme',path=p,said='',state='mismatch',evidence=x) for p,old,new in _readmes_touched(s,ev) for x in rc.grown(old,new)]
def _condense_findings(s,ev):
 """1.306.4: each README this run condensed, before and after: how much shorter it is, and what a reader needs that went missing."""
 files=ev.get('full_after') or {**(ev.get('staged_files') or {}),**ev.get('after',{})}
 archive=_text_of(ev,rc.ARCHIVE,files.get(rc.ARCHIVE),README_MAX) or ''; path=s.get('release_notes') or ''
 older=path.rsplit('/',1)[0]+'/older.md' if '/' in path else ''; older=_text_of(ev,older,files.get(older),README_MAX) or '' if older in files else ''   # 1.326.0: versions folded to a line each (hubstore/docs_tidy.py)
 noted=lambda v: '{version}' in path and any(path.replace('{version}',x) in files or f'- **{x}** ' in older for x in (v,v+'.0'))
 out=[]
 for p,old,new in _readmes_touched(s,ev):
  a,b=len(old.encode()),len(new.encode()); f=dict(claim=f'condensed {p} and lost nothing a reader needs',kind='condense',path=p,said='')
  gone=rc.missing(old,new,archive,noted); size=f'{max(1,a//1024)} KB before, {max(1,b//1024)} KB after'
  out+=[dict(f,claim=f'condensed {p} and left no wall of text',state='mismatch',evidence=x) for x in rc.swollen(new)]
  if gone: out+=[dict(f,state='mismatch',evidence=x) for x in gone]
  else: out.append(dict(f,state='verified' if b<a else 'unverified',evidence=size+('' if b<a else ': it is no shorter')))
 return out
try:
 from hubstore.board_verify import BV_REQUIREMENTS
 BV_REQUIREMENTS.append(_rr_requirements)
except Exception: pass   # a hub without board_verify
