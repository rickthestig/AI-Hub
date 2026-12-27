"""Checks before a save goes live (hub 1.95.0; docs/live-checks.md): a project can name checks that each new revision must pass before what a save
sends to its home computers goes out. Off by default: a project with no checks (and a hub with no hub-wide checks) behaves exactly as before.

- The checks. Hub-side kinds run in the hub on the revision's files, so they need no computer: files_present, files_absent, size_limit,
  text_absent, text_present, syntax (JSON, Python, TOML, and YAML where the hub has a YAML reader), no_secrets (the secret checks' finder) and
  deps_clean (no open, unmuted issue at or above a severity in the project's dependency tracker, hubstore/deps.py). Kind new_packages (1.272.0,
  hubstore/new_packages.py) looks up packages that were not there before and waits for a yes. Kind computer runs a check
  the chosen computer defines itself: a named list of commands under "checks" in that computer's own agent.json (`aihub.py checks add NAME
  "COMMAND"` in the project folder there). The hub sends the check's name and the revision, never a command; the computer downloads that
  revision to a temporary folder, runs the commands there, reports, and removes the folder (client aihub-1.37.0 or newer).
- What a failing check does (on_fail): hold (the default: the save is kept, its deploy waits) or refuse (hub-side kinds only: a save from a key
  or an agent that fails it is refused with what failed; the portal and the hub itself are never refused, their deploy waits instead).
- The hold. A sync of a project with checks waits (tasks.GATES, the same hold the Git link's CI gate uses) until every check passed on that
  revision; then it goes on its own, unless the deploy setting holds it for a yes as well. When a check fails, the owner hears once per revision
  (alerts: deploys, and hub alerts) and the audit trail records it; the deploy keeps waiting in Settings, Approvals, where it can be sent anyway.
  Two gates on one deploy (checks and the Git link's CI) each release only their own hold (tasks.gate_release).
- A push offer from the Git link waits for the checks too (git_link.PASSED_GATES), so a revision that failed is never offered to Git.
- Hub-wide checks: the owner and security admins can set checks every project must pass; a project cannot remove them. On a hub for more than
  one person, send_anyway says who may send a held deploy anyway: approvers (whoever approves deploys there, maintainers included where they
  decide) or owner (the owner, co-owners and security admins only, in the portal), while the checks have not passed.
- deploy_status gains `live_checks` (each check's state on that revision), and a home waiting only for them says so.

Tables are new (an older hub ignores them after a rollback). Results are kept for the newest RUNS_KEPT revisions of each project."""
import fnmatch, hashlib, json, re, secrets, threading, time, tomllib
from hubstore import deploys as _deploys, git_link as _gl, tasks as _tasks
from hubstore.approvals import DEPLOY_NOTES, MINE_FILTERS
from hubstore.blobs import _sizes
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.lookups import _label, _manifest, _multi_user, project
from hubstore.notify_send import notify_event
from hubstore.places import place_project
from hubstore.save_hooks import APPROVED, Refused, register_after, register_check
from hubstore.secret_checks import _config_like, find as _secrets_in
from hubstore.settings import NAME_RE

LC_KINDS=('files_present','files_absent','size_limit','text_absent','text_present','syntax','no_secrets','deps_clean','computer','new_packages')
LC_HUB_KINDS=LC_KINDS[:-2]   # run in the hub itself; new_packages (1.272.0) asks public lists beside the save (hubstore/new_packages.py)
LC_ON_FAIL=('hold','refuse'); LC_SEND_ANYWAY=('approvers','owner')
LC_FORMATS={'json':('*.json',),'python':('*.py',),'toml':('*.toml',),'yaml':('*.yml','*.yaml')}
LC_SEVERITIES=('low','moderate','high','critical')
LC_MAX=20; LC_PATTERNS=20; LC_PATTERN_LEN=200; LC_TEXT_LEN=200; LC_NAME_LEN=60; LC_NOTE_LEN=200
LC_TIMEOUT=30; LC_TIMEOUT_MAX=240   # minutes a computer has to answer a check
FILE_MAX=1<<20; READ_BUDGET=32<<20   # text read per file, and per check on one revision
RUNS_KEPT=50; SHOWN=5
LC_DEFAULTS=dict(checks=[],send_anyway='approvers')
LC_WHERE="the project's Settings tab, Checks before going live"
LC_WAKE=threading.Event()   # a save, a computer's answer or Run again: hubweb/maintenance._live_checks looks at once
_LC_TICK=threading.Lock()
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS live_checks(project TEXT PRIMARY KEY,settings TEXT NOT NULL DEFAULT '{}',since REAL NOT NULL,by TEXT NOT NULL DEFAULT '');
 CREATE TABLE IF NOT EXISTS live_check_runs(project TEXT NOT NULL,revision INTEGER NOT NULL,state TEXT NOT NULL,started REAL NOT NULL,finished REAL,
  alerted INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(project,revision));
 CREATE TABLE IF NOT EXISTS live_check_results(project TEXT NOT NULL,revision INTEGER NOT NULL,check_id TEXT NOT NULL,fp TEXT NOT NULL,scope TEXT NOT NULL,
  name TEXT NOT NULL,kind TEXT NOT NULL,state TEXT NOT NULL,detail TEXT NOT NULL DEFAULT '',task TEXT NOT NULL DEFAULT '',started REAL NOT NULL,finished REAL,
  PRIMARY KEY(project,revision,check_id));
 CREATE INDEX IF NOT EXISTS live_check_results_task ON live_check_results(task);
 CREATE TABLE IF NOT EXISTS live_check_holds(task TEXT PRIMARY KEY,project TEXT NOT NULL,owner INTEGER NOT NULL DEFAULT 0,since REAL NOT NULL);
 ''')

# ---- settings ----------------------------------------------------------------------------------------------------------------------------
def _lc_row(c,project_id): return c.execute('SELECT * FROM live_checks WHERE project=?',(project_id,)).fetchone()
def _lc_settings(row):
 try: saved=json.loads(row['settings'] if row else '{}') or {}
 except (TypeError,ValueError): saved={}
 out=dict(LC_DEFAULTS,checks=[])
 if isinstance(saved.get('checks'),list): out['checks']=[x for x in saved['checks'] if isinstance(x,dict) and x.get('kind') in LC_KINDS]
 if saved.get('send_anyway') in LC_SEND_ANYWAY: out['send_anyway']=saved['send_anyway']
 return out
def _text(v,what,limit,empty=True):
 if v is None: v=''
 if not isinstance(v,str) or len(v)>limit or '\n' in v or (not empty and not v.strip()): raise ValueError(f'{what}: {"text" if empty else "one line"} of up to {limit} characters')
 return v.strip()
def _patterns(v,what='patterns'):
 if v is None: return []
 if not isinstance(v,list) or len(v)>LC_PATTERNS: raise ValueError(f'{what}: a list of up to {LC_PATTERNS} file patterns, such as "*.py" or "docs/*.md"')
 out=[]
 for p in v:
  if not isinstance(p,str) or not p.strip() or len(p)>LC_PATTERN_LEN or '\n' in p or '\x00' in p: raise ValueError(f'{what}: each pattern is text of up to {LC_PATTERN_LEN} characters')
  p=p.strip().lstrip('/').replace('\\','/')
  if p not in out: out.append(p)
 return out
def _whole(v,what,lo,hi):
 if v in (None,''): return None
 if isinstance(v,bool) or not isinstance(v,int) or not lo<=v<=hi: raise ValueError(f'{what} must be a whole number from {lo} to {hi}')
 return v
def _clean_check(c,given,old_ids,scope):
 """One check as the owner sent it, validated. Its id is kept when it names one of this list's checks, else a new one is made."""
 if not isinstance(given,dict): raise ValueError('checks: each check is an object with a name and a kind')
 known={'id','name','kind','on','on_fail','patterns','text','case','formats','max_file_kb','max_total_mb','max_files','severity','computer','check','timeout','note','days'}
 if set(given)-known: raise ValueError('checks: unknown field '+repr(sorted(set(given)-known)[0]))
 kind=given.get('kind')
 if kind not in LC_KINDS: raise ValueError('checks: kind must be one of '+', '.join(LC_KINDS))
 name=_text(given.get('name') or kind.replace('_',' '),'name',LC_NAME_LEN,False)
 on=given.get('on',True)
 if not isinstance(on,bool): raise ValueError('checks: on must be true or false')
 on_fail=given.get('on_fail') or 'hold'
 if kind=='new_packages':   # 1.272.0
  if on_fail not in ('hold','say'): raise ValueError(f'checks: {name}: on_fail must be hold or say, because public lists are asked beside the save')
 elif on_fail not in LC_ON_FAIL: raise ValueError('checks: on_fail must be hold or refuse')
 if on_fail=='refuse' and kind=='computer': raise ValueError(f'checks: {name}: a check on a computer cannot refuse a save (it runs after the save): use hold')
 cid=given.get('id') if isinstance(given.get('id'),str) and given.get('id') in old_ids else ('h-' if scope=='hub' else 'p-')+secrets.token_hex(4)
 out=dict(id=cid,name=name,kind=kind,on=on,on_fail=on_fail)
 note=_text(given.get('note'),'note',LC_NOTE_LEN)
 if note: out['note']=note
 pats=_patterns(given.get('patterns'))
 if kind in ('files_present','files_absent') and not pats: raise ValueError(f'checks: {name}: name at least one file pattern')
 if kind in ('files_present','files_absent','text_absent','text_present','syntax','no_secrets','size_limit') and pats: out['patterns']=pats
 if kind in ('text_absent','text_present'):
  out['text']=_text(given.get('text'),'text',LC_TEXT_LEN,False)
  if given.get('case') is not None and not isinstance(given.get('case'),bool): raise ValueError('checks: case must be true or false')
  out['case']=bool(given.get('case'))
 if kind=='syntax':
  f=given.get('formats') or list(LC_FORMATS)
  if not isinstance(f,list) or not f or any(x not in LC_FORMATS for x in f): raise ValueError('checks: formats is a list of '+', '.join(LC_FORMATS))
  out['formats']=[x for x in LC_FORMATS if x in f]
 if kind=='size_limit':
  for k,hi in (('max_file_kb',1<<22),('max_total_mb',1<<20),('max_files',1_000_000)):
   v=_whole(given.get(k),k,1,hi)
   if v is not None: out[k]=v
  if not any(k in out for k in ('max_file_kb','max_total_mb','max_files')): raise ValueError(f'checks: {name}: set max_file_kb, max_total_mb or max_files')
 if kind=='deps_clean':
  sev=given.get('severity') or 'high'
  if sev not in LC_SEVERITIES: raise ValueError('checks: severity must be one of '+', '.join(LC_SEVERITIES))
  out['severity']=sev
 if kind=='new_packages': out['days']=_whole(given.get('days'),'days',1,90) or 3
 if kind=='computer':
  who=given.get('computer') or 'home'
  if not isinstance(who,str) or len(who)>100: raise ValueError('checks: computer is a computer\'s key id, or home')
  if who!='home' and not c.execute('SELECT 1 FROM tokens WHERE id=?',(who,)).fetchone(): raise ValueError(f'checks: {name}: no such computer')
  out['computer']=who
  ck=given.get('check')
  if not isinstance(ck,str) or not NAME_RE.fullmatch(ck): raise ValueError(f'checks: {name}: check is the name of the check in that computer\'s agent.json (letters, digits, . _ -)')
  out['check']=ck
  out['timeout']=_whole(given.get('timeout'),'timeout',1,LC_TIMEOUT_MAX) or LC_TIMEOUT
 return out
def _clean(c,given,old,scope):
 """Validate the settings the owner sent (only the ones given change) and return them merged onto `old`."""
 if given is None: return old
 if not isinstance(given,dict): raise ValueError('settings must be an object')
 out=dict(old)
 for k,v in given.items():
  if k not in LC_DEFAULTS: raise ValueError(f'settings: unknown setting {k!r} (checks or send_anyway)')
  if k=='send_anyway':
   if v not in LC_SEND_ANYWAY: raise ValueError('settings: send_anyway must be approvers or owner')
   out[k]=v
  else:
   if not isinstance(v,list) or len(v)>LC_MAX: raise ValueError(f'settings: checks is a list of up to {LC_MAX} checks')
   ids={x['id'] for x in old['checks']}; got=[_clean_check(c,x,ids,scope) for x in v]
   if len({x['id'] for x in got})!=len(got): raise ValueError('checks: the same check is listed twice')
   out[k]=got
 return out
def _fp(check):
 """What a result was made for: a changed check runs again on the next look."""
 keep={k:v for k,v in check.items() if k not in ('name','note','on')+(() if check.get('kind')=='new_packages' else ('on_fail',))}
 return hashlib.sha256(json.dumps(keep,sort_keys=True).encode()).hexdigest()[:16]
def _effective(c,project_id):
 """[(scope, check)] that this project's revisions must pass: the hub-wide ones first, then the project's own; turned-off ones left out."""
 hub=_lc_settings(_lc_row(c,'')); own=_lc_settings(_lc_row(c,project_id)) if project_id else LC_DEFAULTS
 return [('hub',x) for x in hub['checks'] if x.get('on',True)]+[('project',x) for x in own['checks'] if x.get('on',True)]
def _owner_only(c,project_id):
 if not _multi_user(c): return False
 return 'owner' in (_lc_settings(_lc_row(c,'')).get('send_anyway'),_lc_settings(_lc_row(c,project_id)).get('send_anyway'))

# ---- the checks the hub runs ---------------------------------------------------------------------------------------------------------------
_CACHE={}; _CACHE_MAX=5000   # (what was asked, file hash) -> findings, so a refused save and its run read each file once
def _cached(key,fn):
 """fn() once per key; nothing is kept for a file that was not read (binary, large, or past the budget)."""
 if key in _CACHE: return _CACHE[key]
 got=fn()
 if got is None: return None
 if len(_CACHE)>=_CACHE_MAX: _CACHE.clear()
 _CACHE[key]=got; return got
def _match(path,pats):
 """A pattern without a slash matches the file's name in any folder; with one, the whole path (* also crosses folders)."""
 name=path.rsplit('/',1)[-1]
 return any(fnmatch.fnmatchcase(path if '/' in p else name,p) for p in pats)
def _text_of(c,h,budget):
 if not h or budget[0]<=0: return None
 row=c.execute('SELECT length(data) FROM blobs WHERE hash=?',(h,)).fetchone()
 if not row or row[0] is None or row[0]>FILE_MAX or row[0]>budget[0]: return None
 data=bytes(c.execute('SELECT data FROM blobs WHERE hash=?',(h,)).fetchone()[0])
 budget[0]-=len(data)
 if b'\x00' in data: return None
 try: return data.decode('utf-8')
 except UnicodeDecodeError: return None
def _yaml():
 try: import yaml; return yaml
 except Exception: return None
def _parse(fmt,path,text):
 """'' when the text parses as `fmt`, else the first error in a line."""
 try:
  if fmt=='json': json.loads(text)
  elif fmt=='python': compile(text,path,'exec',dont_inherit=True)
  elif fmt=='toml': tomllib.loads(text)
  elif fmt=='yaml':
   y=_yaml()
   if y is None: return ''
   list(y.safe_load_all(text))
  return ''
 except SyntaxError as e: return f'line {e.lineno}: {e.msg}'
 except json.JSONDecodeError as e: return f'line {e.lineno}: {e.msg}'
 except Exception as e: return _cut(str(e).splitlines()[0] if str(e) else e.__class__.__name__,160)
def _files(manifest,pats): return sorted(p for p in manifest if not pats or _match(p,pats))
def _run_hub(c,project_id,check,manifest):
 """(state, detail) of one hub-side check on a revision's files: passed or failed, detail saying what failed and where (never a secret)."""
 kind=check['kind']; pats=check.get('patterns') or []
 if kind=='files_present':
  missing=[p for p in pats if not any(_match(f,[p]) for f in manifest)]
  return ('failed','No file matches '+', '.join(missing[:SHOWN])) if missing else ('passed',f'{len(pats)} pattern{"s" if len(pats)>1 else ""} found')
 if kind=='files_absent':
  hits=_files(manifest,pats)
  return ('failed',f'{len(hits)} file{"s" if len(hits)>1 else ""} that must not be here: '+', '.join(hits[:SHOWN])) if hits else ('passed','None of those files are here')
 if kind=='size_limit':
  files=_files(manifest,pats); sizes=_sizes(c,[manifest[f] for f in files]); bad=[]
  if check.get('max_files') and len(files)>check['max_files']: bad.append(f"{len(files)} files (at most {check['max_files']})")
  total=sum(sizes.get(manifest[f]) or 0 for f in files)
  if check.get('max_total_mb') and total>check['max_total_mb']<<20: bad.append(f"{total/1048576:.1f} MB in all (at most {check['max_total_mb']} MB)")
  if check.get('max_file_kb'):
   big=[f for f in files if (sizes.get(manifest[f]) or 0)>check['max_file_kb']<<10]
   if big: bad.append(f"{len(big)} file{'s' if len(big)>1 else ''} over {check['max_file_kb']} KB: "+', '.join(big[:SHOWN]))
  return ('failed','; '.join(bad)) if bad else ('passed',f'{len(files)} files, {total/1048576:.1f} MB')
 if kind=='deps_clean':
  from hubstore.deps import SEV_RANK, _dp_open
  least=SEV_RANK[check['severity']]; hits=[]
  for e in c.execute("SELECT name,version,vulns,muted FROM dep_entries WHERE project=? AND vulns<>'[]' ORDER BY name",(project_id,)):
   try: opened=_dp_open(json.loads(e['vulns']),set(json.loads(e['muted'])))
   except (TypeError,ValueError): continue
   worst=[v for v in opened if SEV_RANK.get(v.get('severity'),0)>=least]
   if worst: hits.append(f"{e['name']} {e['version']}: "+', '.join(str(v.get('id')) for v in worst[:3]))
  return ('failed',f"{len(hits)} dependenc{'ies' if len(hits)>1 else 'y'} with open {check['severity']} or worse issues: "+'; '.join(hits[:SHOWN])) if hits else ('passed',f"No open {check['severity']} or worse issues in the dependency tracker")
 budget=[READ_BUDGET]; found=[]; read=skipped=0
 fp=_fp(check)
 for f in _files(manifest,pats):
  h=manifest[f]
  if kind=='syntax':
   fmt=next((x for x in check['formats'] if _match(f,list(LC_FORMATS[x]))),None)
   if not fmt: continue
   if fmt=='yaml' and _yaml() is None: skipped+=1; continue
  def look():
   text=_text_of(c,h,budget)
   if text is None: return None
   if kind=='syntax': return [e for e in [_parse(fmt,f,text)] if e]
   if kind=='no_secrets': return [f'line {line}: {what}' for what,line,_g,_v in _secrets_in(text,prose=_config_like(f))]
   needle=check['text'] if check['case'] else check['text'].casefold(); hay=text if check['case'] else text.casefold()
   if kind=='text_present': return [1] if needle in hay else []
   return [f'line {hay.count(chr(10),0,i)+1}' for i in [hay.find(needle)] if i>=0]
  got=_cached((fp,f if kind=='syntax' else '',h),look)
  if got is None: skipped+=1; continue
  read+=1
  if got: found.append((f,got))
  if kind=='text_present' and found: return 'passed',f'Found in {f}'
 note=f' ({skipped} binary or large file{"s" if skipped>1 else ""} not read)' if skipped else ''
 if kind=='text_present': return 'failed',f'"{_cut(check["text"],60)}" is in none of the {read} file{"s" if read!=1 else ""} it may be in'+note
 if not found: return 'passed',f'{read} file{"s" if read!=1 else ""} read'+note
 one=len(found)==1
 what=('does not parse' if one else 'do not parse') if kind=='syntax' else ('holds' if one else 'hold')+' what looks like a key or a password' if kind=='no_secrets' else ('contains' if one else 'contain')+f' "{_cut(check["text"],60)}"'
 return 'failed',f'{len(found)} file{"" if one else "s"} {what}: '+'; '.join(f'{f} {", ".join(str(x) for x in got[:2])}' for f,got in found[:SHOWN])

# ---- the save path -----------------------------------------------------------------------------------------------------------------------
@register_check
def _lc_refuse(c,project_id,base,new,holder,settings):
 """Before a save: a hub-side check set to refuse, failed by what this save makes, stops a save from a key or an agent."""
 key=(holder or {}).get('key') or ''
 if key in ('','web') or APPROVED.get()==project_id: return []
 failed=[]
 for scope,check in _effective(c,project_id):
  if check['on_fail']!='refuse' or check['kind'] not in LC_HUB_KINDS: continue
  state,detail=_run_hub(c,project_id,check,new)
  if state=='failed': failed.append(dict(name=check['name'],kind=check['kind'],scope=scope,detail=detail))
 if not failed: return []
 raise Refused('Checks before going live: nothing saved. '+' '.join(f"{f['name']} failed: {f['detail']}." for f in failed[:3])+
  f' Fix it and save again. This project refuses saves that fail {"these checks" if len(failed)>1 else "this check"} ({LC_WHERE}'+(', or hub-wide in Settings, Projects' if any(f['scope']=='hub' for f in failed) else '')+').',
  dict(live_checks=failed))
@register_after
def _lc_after(c,project_id,revision,old,new,holder):
 """After a save: a revision of a project with checks is queued for them (the background look runs them at once)."""
 if not _effective(c,project_id): return
 c.execute("INSERT OR IGNORE INTO live_check_runs(project,revision,state,started) VALUES(?,?,'queued',?)",(project_id,revision,time.time()))
 LC_WAKE.set()

# ---- the hold on deploys -----------------------------------------------------------------------------------------------------------------
def _lc_gate(c,project_id): return bool(_effective(c,project_id))
def _lc_gated(c,task_id,project_id,owner_hold,was_held,gate):
 if not _lc_gate(c,project_id): return
 r=c.execute('SELECT owner FROM live_check_holds WHERE task=?',(task_id,)).fetchone()
 if r is None:
  owner=owner_hold or (was_held and not _tasks.gate_others(c,task_id,'live_checks'))   # held before by the owner's rule, not by another gate
  c.execute('INSERT INTO live_check_holds(task,project,owner,since) VALUES(?,?,?,?)',(task_id,project_id,int(bool(owner)),time.time()))
 elif owner_hold and not r['owner']: c.execute('UPDATE live_check_holds SET owner=1 WHERE task=?',(task_id,))
_tasks.GATES.append(_lc_gate); _tasks.GATED.append(_lc_gated)
_tasks.GATE_HOLDS['live_checks']=lambda c,task_id:bool(c.execute('SELECT 1 FROM live_check_holds WHERE task=?',(task_id,)).fetchone())
def _lc_release(c,task_id):
 c.execute('DELETE FROM live_check_holds WHERE task=?',(task_id,))
 _tasks.gate_release(c,task_id,'live_checks')

# ---- a revision's state ------------------------------------------------------------------------------------------------------------------
def _lc_view(c,project_id,rev,checks=None):
 """{state, checks:[...]}: none (no checks), running, failed or passed, and each check's own state on that revision."""
 checks=_effective(c,project_id) if checks is None else checks
 if not checks: return dict(state='none',checks=[])
 rows={r['check_id']:r for r in c.execute('SELECT * FROM live_check_results WHERE project=? AND revision=?',(project_id,rev))}
 out=[]
 for scope,check in checks:
  r=rows.get(check['id'])
  st=r['state'] if r and r['fp']==_fp(check) else 'waiting'   # skipped: a newer revision took over its computer's task
  item=dict(id=check['id'],name=check['name'],kind=check['kind'],scope=scope,state=st,detail=r['detail'] if r and st!='waiting' else '',on_fail=check['on_fail'])
  if check['kind']=='computer': item['computer']=_where(c,project_id,check)[1]
  if r and st!='waiting': item.update(started=r['started'],finished=r['finished'])
  out.append(item)
 states={i['state'] for i in out}
 state='failed' if 'failed' in states else 'running' if states-{'passed','skipped'} else 'replaced' if 'skipped' in states else 'passed'
 return dict(state=state,checks=out)
def _where(c,project_id,check):
 """(computer key id or '', its name) a computer check runs on: the one chosen, or the project's first home computer."""
 who=check.get('computer') or 'home'
 if who=='home':
  r=c.execute('SELECT device FROM homes WHERE project=? ORDER BY device LIMIT 1',(project_id,)).fetchone()
  return (r[0],_label(c,r[0])) if r else ('','its home computer (it has none)')
 return (who,_label(c,who)) if c.execute('SELECT 1 FROM tokens WHERE id=?',(who,)).fetchone() else ('','a computer that was removed')
def _note(view,owner):
 st=view['state']
 failed=[i['name'] for i in view['checks'] if i['state']=='failed']
 text={'passed':'Checks before going live passed','failed':'Checks before going live failed: '+', '.join(failed[:SHOWN]),
       'running':'Checks before going live are running','replaced':'A newer revision replaced this one before its checks finished','none':''}[st]
 if st=='running': text+='. A yes now sends it without waiting for them' if owner else '; it goes on its own once they pass'   # 1.329.0: a yes while they ran sent a revision that then failed, and nothing had said so
 return text
def _lc_hold_view(c,task):
 h=c.execute('SELECT owner FROM live_check_holds WHERE task=?',(task['id'],)).fetchone()
 if not h: return {}
 v=_lc_view(c,task['project'],task['revision'] or 0)
 return dict(live_checks=dict(state=v['state'],ci_only=not h['owner'],note=_note(v,h['owner']),failed=[i['name'] for i in v['checks'] if i['state']=='failed']))
DEPLOY_NOTES.append(lambda c,item,task:_lc_hold_view(c,task)); _deploys.HELD_NOTES.append(_lc_hold_view)
def _lc_status(c,project_id,rev):
 v=_lc_view(c,project_id,rev)
 return dict(live_checks=v) if v['state']!='none' else {}
_deploys.STATUS_EXTRAS.append(_lc_status)
def _lc_passed(c,project_id,rev):
 """git_link: when this revision passed its checks (0 with none), None while it has not."""
 v=_lc_view(c,project_id,rev)
 if v['state']=='none': return 0.0
 if v['state']!='passed': return None
 return max((i.get('finished') or 0 for i in v['checks']),default=0.0)
_gl.PASSED_GATES.append(_lc_passed)
def _lc_mine(c,item):
 """approvals_mine: on a hub where only owners send anyway, a maintainer does not see a deploy whose checks have not passed."""
 task=item.get('_task')
 if item.get('kind')!='deploy' or task is None or not _owner_only(c,item.get('project') or ''): return True
 if not c.execute('SELECT 1 FROM live_check_holds WHERE task=?',(task['id'],)).fetchone(): return True
 return _lc_view(c,item['project'],task['revision'] or 0)['state']=='passed'
MINE_FILTERS.append(_lc_mine)
def _lc_reported(c,task,status,text):
 """tasks_report: a computer answered a check."""
 if task['kind']!='check': return None
 if status=='done': state,detail='passed','Passed on '+_label(c,task['target'])
 else:
  lines=[l.strip() for l in (text or '').splitlines() if l.strip()]
  why=' | '.join(lines[-3:]) or 'no output'
  state,detail='failed',(f'{_label(c,task["target"])} skipped it: ' if status=='skipped' else f'Failed on {_label(c,task["target"])}: ')+why
 c.execute("UPDATE live_check_results SET state=?,detail=?,finished=? WHERE task=? AND state='running'",(state,_cut(detail,400),time.time(),task['id']))
 return LC_WAKE.set
_tasks.REPORTED.append(_lc_reported)

# ---- the background look -----------------------------------------------------------------------------------------------------------------
def _start(c,project_id,rev,now):
 """Run what is missing for one revision: hub-side checks now, a computer's check queued for it. Inside the caller's transaction."""
 checks=_effective(c,project_id)
 have={r['check_id']:r for r in c.execute('SELECT check_id,fp FROM live_check_results WHERE project=? AND revision=?',(project_id,rev))}
 manifest=None
 for scope,check in checks:
  fp=_fp(check); r=have.get(check['id'])
  if r and r['fp']==fp: continue
  task=''
  if check['kind']=='computer':
   device,where=_where(c,project_id,check)
   if not device: state,detail='failed','Nowhere to run it: '+where
   else:
    task=_tasks._queue(c,project_id,device,'check',check['check'],rev,'checkpoint',None)
    c.execute("UPDATE live_check_results SET state='skipped',detail=?,finished=? WHERE task=? AND revision<? AND state='running'",(f'Replaced by revision {rev}',now,task,rev))
    state,detail='running',f'Waiting for {where}'
  else:
   if manifest is None:
    try: manifest=_manifest(c,project_id,rev)
    except ValueError as e: manifest=e
   if isinstance(manifest,ValueError): state,detail='failed',str(manifest)
   elif check['kind']=='new_packages':   # 1.272.0: running until its look ends, which writes its answer here
    from hubstore.new_packages import np_check
    try: state,detail=np_check(c,project_id,rev,check,manifest,now)
    except Exception as e: state,detail='failed','The check could not run: '+_cut(str(e) or e.__class__.__name__,200)
   else:
    try: state,detail=_run_hub(c,project_id,check,manifest)
    except Exception as e: state,detail='failed','The check could not run: '+_cut(str(e) or e.__class__.__name__,200)
  c.execute('INSERT OR REPLACE INTO live_check_results(project,revision,check_id,fp,scope,name,kind,state,detail,task,started,finished) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
            (project_id,rev,check['id'],fp,scope,check['name'],check['kind'],state,_cut(detail,400),task,now,None if state=='running' else now))
def _settle_run(c,project_id,rev,now):
 v=_lc_view(c,project_id,rev)
 state='queued' if v['state']=='running' and any(i['state']=='waiting' for i in v['checks']) else v['state']
 c.execute("INSERT INTO live_check_runs(project,revision,state,started) VALUES(?,?,?,?) ON CONFLICT(project,revision) DO UPDATE SET state=excluded.state",(project_id,rev,state,now))
 if state in ('passed','failed','none','replaced'): c.execute('UPDATE live_check_runs SET finished=coalesce(finished,?) WHERE project=? AND revision=?',(now,project_id,rev))
 if state=='failed' and not c.execute('SELECT alerted FROM live_check_runs WHERE project=? AND revision=?',(project_id,rev)).fetchone()[0]:
  c.execute('UPDATE live_check_runs SET alerted=1 WHERE project=? AND revision=?',(project_id,rev))
  return v
 return None
def live_checks_tick(now=None):
 """The background look: run the checks of new revisions, time out computers that did not answer, let deploys go once their checks passed,
 and alert once for each revision that failed. Returns how many revisions it looked at."""
 if not _LC_TICK.acquire(blocking=False): return 0
 try: return _tick(time.time() if now is None else now)
 finally: _LC_TICK.release()
def _tick(now):
 alerts=[]; seen=0
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  for h in c.execute('SELECT h.task,h.project,h.owner,t.status FROM live_check_holds h LEFT JOIN tasks t ON t.id=h.task').fetchall():
   if h['status']!='held': c.execute('DELETE FROM live_check_holds WHERE task=?',(h['task'],))   # sent anyway, declined or done meanwhile
  for r in c.execute("SELECT r.project,r.revision,r.started,r.task,r.check_id,r.name,t.status,t.target FROM live_check_results r LEFT JOIN tasks t ON t.id=r.task WHERE r.state='running' AND r.kind<>'new_packages'").fetchall():
   check=next((x for s,x in _effective(c,r['project']) if x['id']==r['check_id']),None)
   limit=(check or {}).get('timeout') or LC_TIMEOUT
   if r['status'] is None or now-r['started']>=limit*60:
    who=_label(c,r['target']) if r['target'] else 'the computer'
    why='its task is gone' if r['status'] is None else f'no answer from {who} in {limit} minutes (is its AI Hub agent running, with client aihub-1.37.0 or newer?)'
    c.execute("UPDATE live_check_results SET state='failed',detail=?,finished=? WHERE project=? AND revision=? AND check_id=?",('Failed: '+why,now,r['project'],r['revision'],r['check_id']))
    if r['status'] in ('pending','held'): c.execute("UPDATE tasks SET status='skipped',finished=?,result=? WHERE id=?",(now,'Timed out: the hub stopped waiting for this check',r['task']))
    c.execute("UPDATE live_check_runs SET state='queued' WHERE project=? AND revision=? AND state<>'queued'",(r['project'],r['revision']))
  wanted={(r['project'],r['revision']) for r in c.execute("SELECT project,revision FROM live_check_runs WHERE state IN ('queued','running')")}
  holds=c.execute('SELECT h.task,h.project,h.owner,t.revision FROM live_check_holds h JOIN tasks t ON t.id=h.task').fetchall()
  wanted|={(h['project'],h['revision'] or 0) for h in holds}
  for project_id,rev in sorted(wanted):
   if not c.execute('SELECT 1 FROM projects WHERE id=?',(project_id,)).fetchone(): c.execute('DELETE FROM live_check_runs WHERE project=?',(project_id,)); continue
   seen+=1
   if rev: _start(c,project_id,rev,now)
   v=_settle_run(c,project_id,rev,now) if rev else None
   if v: alerts.append((project_id,rev,v))
  for h in holds:
   v=_lc_view(c,h['project'],h['revision'] or 0)
   if v['state'] in ('passed','none') and not h['owner']: _lc_release(c,h['task'])
   elif v['state']=='none': c.execute('DELETE FROM live_check_holds WHERE task=?',(h['task'],))   # checks turned off: the owner's own hold stays
  for (p,) in c.execute('SELECT DISTINCT project FROM live_check_runs').fetchall():
   c.execute('DELETE FROM live_check_runs WHERE project=? AND revision NOT IN (SELECT revision FROM live_check_runs WHERE project=? ORDER BY revision DESC LIMIT ?)',(p,p,RUNS_KEPT))
  c.execute('DELETE FROM live_check_results WHERE NOT EXISTS (SELECT 1 FROM live_check_runs u WHERE u.project=live_check_results.project AND u.revision=live_check_results.revision) '
            'AND NOT EXISTS (SELECT 1 FROM tasks t JOIN live_check_holds h ON h.task=t.id WHERE t.project=live_check_results.project AND t.revision=live_check_results.revision)')
  c.execute("DELETE FROM live_checks WHERE project<>'' AND project NOT IN (SELECT id FROM projects)")
 for project_id,rev,v in alerts: _alert(project_id,rev,v)
 _alert_over()
 return seen
def _alert_over():
 """Hub 1.262.0: checks that failed and passed on that revision or a later one since: over, said once for a project when their failure was told."""
 from hubstore.alert_faults import fault_open, fault_passed
 over={}
 with connect() as c:
  opened=fault_open(c,'checks')
  if not opened: return
  c.execute('BEGIN IMMEDIATE')
  for project_id,check,rev in opened:
   r=c.execute("SELECT max(revision) FROM live_check_results WHERE project=? AND check_id=? AND state='passed' AND revision>=?",(project_id,check,rev)).fetchone()
   if r and r[0] is not None and (n:=fault_passed(c,'checks',project_id,check,r[0])): over.setdefault(project_id,[]).append((r[0],n))
  names={x[0]:x[1] for x in c.execute('SELECT id,name FROM projects').fetchall()} if over else {}
 for project_id,got in over.items():
  name=names.get(project_id,project_id); n=max(x[1] for x in got)
  try: notify_event('deploys',_cut(f'Works again: the checks of {name}',120),f'They pass on revision {max(x[0] for x in got)}'+(f', after {n} failed tries.' if n>1 else '.'),also=('alerts',),people=_lc_people(project_id),open=place_project(project_id))
  except Exception: pass
def _lc_people(project_id):
 with connect() as c:
  if not _multi_user(c): return set()
  from hubstore.notify_events import _nt_people_in
  return _nt_people_in(c,'deploys',project_id,'maintainer')
def _alert(project_id,rev,v):
 """Once per revision that failed: the owner's (and on a hub for more than one person, the project's maintainers') alert, and the audit trail."""
 failed=[i for i in v['checks'] if i['state']=='failed']
 try:
  with connect() as c:
   name=project(c,project_id)['name']; homes=bool(c.execute('SELECT 1 FROM homes WHERE project=?',(project_id,)).fetchone())
   people=set()
   if _multi_user(c):
    from hubstore.notify_events import _nt_people_in
    people=_nt_people_in(c,'deploys',project_id,'maintainer')
 except Exception: name,homes,people=project_id,False,set()
 what='; '.join(f"{i['name']}: {i['detail']}" for i in failed[:3])
 then=('What it sends to its home computers waits. Fix it and save again, or send it anyway in Settings, Approvals.' if homes else
       'Nothing deploys this project, and a Git link does not offer it for a push. Fix it and save again.')
 try:   # 1.262.0: each check that fails is a fault of its own; the same one again says nothing, but for the 5th and the 25th time (hubstore/alert_faults.py)
  from hubstore.alert_faults import fault_failed, fault_said
  with connect() as c: c.execute('BEGIN IMMEDIATE'); faults=[fault_failed(c,'checks',project_id,i['id'],i['detail'],rev,named='The check '+i['name']) for i in failed]
  still=max([f['times'] for f in faults if f['say']=='still'],default=0); new=any(f['say']=='new' for f in faults)
  title=f'Checks failed on {name} revision {rev}' if new else f'Still failing, {still} times: the checks of {name}' if still else ''
  if title and notify_event('deploys',_cut(title,120),_cut(what+'. '+then,600),also=('alerts',),people=people,open=place_project(project_id)):
   with connect() as c: [fault_said(c,f) for f in faults if f['say']]
 except Exception: pass
 try:
  from hubstore.audit_trail import audit_trail_problem
  audit_trail_problem('live_checks_failed','failed','checks',_cut(what,500),target=f'revision {rev}',project=project_id,via='hub',key_label='Checks before going live',
   detail=dict(revision=rev,failed=[dict(name=i['name'],kind=i['kind'],scope=i['scope']) for i in failed[:10]]))
 except Exception: pass

# ---- the owner's controls (portal) -------------------------------------------------------------------------------------------------------
def _choices(c):
 computers=[dict(id=r['id'],label=r['label']) for r in c.execute("SELECT id,label FROM tokens WHERE info IS NOT NULL AND info<>'' ORDER BY label")]
 return dict(kinds=list(LC_KINDS),hub_kinds=list(LC_HUB_KINDS),on_fail=list(LC_ON_FAIL),send_anyway=list(LC_SEND_ANYWAY),formats=list(LC_FORMATS),
             severities=list(LC_SEVERITIES),computers=computers,yaml=_yaml() is not None,max=LC_MAX,timeout=LC_TIMEOUT)
def _recent(c,project_id,limit=5):
 out=[]
 for r in c.execute('SELECT revision,state,started,finished FROM live_check_runs WHERE project=? ORDER BY revision DESC LIMIT ?',(project_id,limit)).fetchall():
  v=_lc_view(c,project_id,r['revision'])
  out.append(dict(revision=r['revision'],state=v['state'] if v['state']!='none' else r['state'],started=r['started'],finished=r['finished'],checks=v['checks']))
 return out
def live_checks_get(project_id: str):
 """Admin (portal): the checks this project's revisions must pass before they go live: its own (settings.checks), the hub-wide ones every
 project must pass (hub_checks, read only here), send_anyway (multi-user hubs), the latest revisions' results, and the deploys waiting for them."""
 with connect() as c:
  p=project(c,project_id); row=_lc_row(c,project_id); multi=_multi_user(c)
  hub=_lc_settings(_lc_row(c,''))
  waiting=[dict(task=r['task'],computer=_label(c,r['target']),revision=r['revision'],owner=bool(r['owner'])) for r in
           c.execute("SELECT h.task,h.owner,t.target,t.revision FROM live_check_holds h JOIN tasks t ON t.id=h.task WHERE h.project=? AND t.status='held'",(project_id,))]
  return dict(project=project_id,on=bool(_effective(c,project_id)),settings=_lc_settings(row),hub_checks=hub['checks'],hub_send_anyway=hub['send_anyway'],
              mode='multi' if multi else 'single',latest=p['revision'],latest_state=_lc_view(c,project_id,p['revision'])['state'] if p['revision'] else 'none',
              recent=_recent(c,project_id),waiting=waiting,choices=_choices(c),since=row['since'] if row else None)
def _set(scope_key,settings,by):
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if scope_key: project(c,scope_key)
  row=_lc_row(c,scope_key); before=_lc_settings(row)
  s=_clean(c,settings,before,'hub' if scope_key=='' else 'project')
  if isinstance(settings,dict) and 'send_anyway' in settings and settings['send_anyway']!='approvers' and not _multi_user(c): raise ValueError('settings: send_anyway is for a hub for more than one person')
  saved={k:v for k,v in s.items() if k in LC_DEFAULTS}
  if not saved['checks'] and saved['send_anyway']=='approvers': c.execute('DELETE FROM live_checks WHERE project=?',(scope_key,))
  elif row: c.execute('UPDATE live_checks SET settings=?,by=? WHERE project=?',(json.dumps(saved),by,scope_key))
  else: c.execute('INSERT INTO live_checks(project,settings,since,by) VALUES(?,?,?,?)',(scope_key,json.dumps(saved),time.time(),by))
  from hubstore.new_packages import np_switched
  np_switched(c,scope_key,before,saved)   # 1.272.0: what the project has when it is switched on counts as known
  # every waiting revision runs the new checks at once; a project's latest revision too, so its state is known
  if scope_key: c.execute("INSERT OR IGNORE INTO live_check_runs(project,revision,state,started) SELECT id,revision,'queued',? FROM projects WHERE id=? AND revision>0",(time.time(),scope_key))
  c.execute("UPDATE live_check_runs SET state='queued' WHERE state IN ('passed','failed','running','replaced') AND (?='' OR project=?) "
            "AND revision=(SELECT max(u.revision) FROM live_check_runs u WHERE u.project=live_check_runs.project)",(scope_key,scope_key))
 LC_WAKE.set()
 try:
  from hubstore.audit_trail import audit_trail_record
  audit_trail_record('live_checks_set',key='web',target='hub-wide' if not scope_key else scope_key,project=scope_key,via='portal',
   detail=dict(checks=[dict(name=x['name'],kind=x['kind'],on=x['on'],on_fail=x['on_fail']) for x in saved['checks']][:LC_MAX],send_anyway=saved['send_anyway']))
 except Exception: pass
def live_checks_set(project_id: str,settings: dict):
 """Admin (portal): this project's own checks and, on a hub for more than one person, send_anyway (approvers or owner). settings.checks
 replaces the whole list: each {name, kind, on, on_fail (hold or refuse), and what its kind needs: patterns, text and case, formats,
 max_file_kb / max_total_mb / max_files, severity, or computer (a computer's key id, or home) and check (the name in its agent.json) with
 timeout minutes}. Keep a check's id to keep its results. The latest revision runs the new checks at once. Returns live_checks_get."""
 if not isinstance(project_id,str) or not project_id: raise ValueError('Name the project')
 _set(project_id,settings,'portal')
 return live_checks_get(project_id)
def live_checks_hub_get():
 """Admin (portal): the checks every project must pass before its saves go live (hub-wide), and send_anyway for them."""
 with connect() as c:
  s=_lc_settings(_lc_row(c,''))
  n=c.execute("SELECT count(*) FROM live_checks WHERE project<>''").fetchone()[0]
  return dict(settings=s,mode='multi' if _multi_user(c) else 'single',projects_with_own=n,choices=_choices(c))
def live_checks_hub_set(settings: dict):
 """Admin (portal): the hub-wide checks (the same fields as live_checks_set; a computer check here runs on each project's home computer when
 its computer is home). Every project must pass them; a project cannot remove them. Returns live_checks_hub_get."""
 _set('',settings,'portal')
 return live_checks_hub_get()
def live_checks_run_now(project_id: str,revision: int=0):
 """Admin (portal): run this project's checks again on one revision (0: the latest), for example after a computer was off or a dependency
 issue was muted. Returns the revision's state once the hub-side checks ran (a computer's check answers later)."""
 if isinstance(revision,bool) or not isinstance(revision,int) or revision<0: raise ValueError('revision must be a whole number (0: the latest)')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); p=project(c,project_id); rev=revision or p['revision']
  if not 0<rev<=p['revision']: raise ValueError(f"revision must be 1 to {p['revision']}")
  if not _effective(c,project_id): raise ValueError('This project has no checks before going live')
  c.execute('DELETE FROM live_check_results WHERE project=? AND revision=?',(project_id,rev))
  c.execute("INSERT INTO live_check_runs(project,revision,state,started) VALUES(?,?,'queued',?) ON CONFLICT(project,revision) DO UPDATE SET state='queued',alerted=0,finished=NULL",(project_id,rev,time.time()))
 live_checks_tick()
 with connect() as c: v=_lc_view(c,project_id,rev)
 return dict(project=project_id,revision=rev,**v)
