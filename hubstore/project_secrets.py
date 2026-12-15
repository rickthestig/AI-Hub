"""Secrets stay on computers (hub 1.99.0, client aihub-1.39.0; docs/secrets.md).

Agents on several computers need the same keys (an API key a project's tests call, a deploy token), and copying keys around is how they leak.
So the hub never holds a value: a project lists the NAMES of the secrets it needs, and each computer fills them from its own store when an
agent or a command runs there for that project.

- The hub keeps, per project (scope = the project's id) or for every project (scope ''), each name with a note, the computers that may fill it
  ([] = any computer that may open the project), the agents it is for ([] = any) and what it is used for ([] = everything: board and prompt
  tasks, unattended handoffs, deploys and after-pull commands, checks before going live, actions, `aihub.py secrets run`). A project's own
  name wins over a hub-wide one with the same name. Nothing here takes a value: an entry that carries one is refused, a note that looks like a
  key is refused (hubstore/secret_checks.py), and the names feed the secret checks so `NAME=value` in a save, memory, post or handoff is found.
- Each computer's client (client/aihubclient/secrets_local.py) keeps its own list of where each value lives on that computer: the system's
  key store (Windows Credential Manager, macOS Keychain, the Secret Service on Linux), an environment variable, a file, a command such as a
  password manager's CLI, or a mode-600 file beside its settings. Its owner also says which projects (and agents) get each value, so a name a
  project lists reaches an agent only when both the hub and that computer's owner say so.
- A computer reports which names it can fill (secret_presence_report): never a value, only has / does not have and the kind of store. The
  portal shows, per name, which computers are ready and which are missing it.

Who may change the names: the hub's own account, its co-owners and security admins in the portal (auditors read them). Keys read the names of
projects they may open (project_secrets_get, also an MCP tool), and a computer asks which names it may fill for a run (secret_names_for).

The secrets the hub itself must hold to talk to other services (alert webhook addresses, the audit trail's forward header, a sign-in
provider's client secret, a backup bucket's secret) are sealed in the database since 1.99.0 (hubstore/sealed.py); plain_secrets_seal seals
the ones an older hub stored plain, once the hub has run healthy for a while, so a rollback right after the update still finds them plain.
New tables only: a rollback is safe."""
import json, re, time
from hubstore.db import connect
from hubstore.lookups import _label, project

SS_MAX=50                # names per project, and hub-wide
SS_NOTE=200              # characters in a note
SS_LIST=50               # computers or agents named on one entry
SS_REPORT=2000           # rows in one presence report
SS_USES=('tasks','board','handoffs','deploys','checks','actions','terminal')
SS_STORES=('keyring','env','file','command','stored')
SS_NAME_RE=re.compile(r'[A-Z_][A-Z0-9_]{0,63}')
SS_AGENT_RE=re.compile(r'[a-z0-9][a-z0-9._-]{0,39}')
SS_FIELDS=('name','note','computers','agents','uses','required')
SS_RESERVED=frozenset({'PATH','HOME','USER','USERNAME','SHELL','PWD','TMP','TEMP','TMPDIR','LANG','TERM','PYTHONPATH','PYTHONHOME','LD_PRELOAD',
 'LD_LIBRARY_PATH','DYLD_INSERT_LIBRARIES','DYLD_LIBRARY_PATH','SYSTEMROOT','COMSPEC','APPDATA','LOCALAPPDATA','USERPROFILE','PATHEXT','NODE_OPTIONS',
 'BASH_ENV','ENV','PS1','IFS','HTTP_PROXY','HTTPS_PROXY','NO_PROXY','SSL_CERT_FILE','REQUESTS_CA_BUNDLE','GIT_SSH_COMMAND'})
SS_SEAL_AFTER=900        # seconds the hub runs before it seals what an older hub stored plain (the rollback window)
_STARTED=time.time()
_SEALED_THIS_RUN=[False]
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS secret_names(scope TEXT NOT NULL,name TEXT NOT NULL,note TEXT NOT NULL DEFAULT '',computers TEXT NOT NULL DEFAULT '[]',
  agents TEXT NOT NULL DEFAULT '[]',uses TEXT NOT NULL DEFAULT '[]',required INTEGER NOT NULL DEFAULT 0,updated REAL NOT NULL,PRIMARY KEY(scope,name));
 CREATE TABLE IF NOT EXISTS secret_presence(device TEXT NOT NULL REFERENCES tokens(id) ON DELETE CASCADE,project TEXT NOT NULL,name TEXT NOT NULL,
  has INTEGER NOT NULL,store TEXT NOT NULL DEFAULT '',reported REAL NOT NULL,PRIMARY KEY(device,project,name));
 ''')

NO_VALUES=('The hub keeps only the names of secrets, never a value. Set the value on each computer that needs it: '
 'aihub.py secrets set NAME (it goes into that computer\'s own key store).')

# ---- checking what the portal sends ---------------------------------------------------------------------------------------------------
def _ss_list(v,what,check):
 if v is None: return []
 if not isinstance(v,list) or len(v)>SS_LIST: raise ValueError(f'{what}: a list of up to {SS_LIST}')
 out=[]
 for x in v:
  if not isinstance(x,str) or not check(x): raise ValueError(f'{what}: {str(x)[:40]!r} is not one')
  if x not in out: out.append(x)
 return out
def _ss_computer(c,x):
 if not x or x=='web' or x.startswith(('ps_','oc_')): return False
 return bool(c.execute('SELECT 1 FROM tokens WHERE id=?',(x,)).fetchone())
def _ss_note(note,name):
 if note is None: return ''
 if not isinstance(note,str) or len(note)>SS_NOTE: raise ValueError(f'{name}: the note is a line of up to {SS_NOTE} characters')
 note=' '.join(re.sub(r'[\x00-\x1f\x7f]',' ',note).split())
 from hubstore.secret_checks import find
 if find(note,prose=True,guesses=True,markers=False): raise ValueError(f'{name}: the note looks like it holds a key or a password. '+NO_VALUES)
 return note
def _ss_clean(c,names):
 """The entries the portal sent, checked: [dict(name, note, computers, agents, uses, required)]. Refuses anything that carries a value."""
 if not isinstance(names,list) or len(names)>SS_MAX: raise ValueError(f'names: a list of up to {SS_MAX} entries')
 out={}
 for e in names:
  if isinstance(e,str): e={'name':e}
  if not isinstance(e,dict): raise ValueError('names: each entry is {"name", "note", "computers", "agents", "uses", "required"}')
  extra=[k for k in e if k not in SS_FIELDS]
  if extra:
   if any(k.lower() in ('value','secret','password','token','key','default') for k in extra): raise ValueError(NO_VALUES)
   raise ValueError('names: unknown field '+', '.join(sorted(extra))[:80])
  name=e.get('name')
  if not isinstance(name,str) or not SS_NAME_RE.fullmatch(name.strip()):
   raise ValueError('names: a name is an environment variable name: capital letters, digits and _, not starting with a digit, up to 64 characters')
  name=name.strip()
  if name in SS_RESERVED or name.startswith(('AIHUB_','AI_HUB_')): raise ValueError(f'{name} is kept for the system or for AI Hub itself: pick another name')
  if name in out: raise ValueError(f'{name} is listed twice')
  uses=_ss_list(e.get('uses'),f'{name}: uses',lambda x:x in SS_USES)
  if not isinstance(e.get('required',False),bool): raise ValueError(f'{name}: required is true or false')
  out[name]=dict(name=name,note=_ss_note(e.get('note'),name),computers=_ss_list(e.get('computers'),f'{name}: computers',lambda x:_ss_computer(c,x)),
   agents=_ss_list([a.lower() if isinstance(a,str) else a for a in (e.get('agents') or [])],f'{name}: agents',lambda x:bool(SS_AGENT_RE.fullmatch(x))),
   uses=[u for u in SS_USES if u in uses],required=bool(e.get('required',False)))
 return list(out.values())
def _ss_rows(c,scope):
 return [dict(name=r['name'],note=r['note'],computers=json.loads(r['computers']),agents=json.loads(r['agents']),uses=json.loads(r['uses']),
  required=bool(r['required']),updated=r['updated']) for r in c.execute('SELECT * FROM secret_names WHERE scope=? ORDER BY name',(scope,))]
def _ss_write(c,scope,entries):
 now=time.time(); old={e['name']:e for e in _ss_rows(c,scope)}
 c.execute('DELETE FROM secret_names WHERE scope=?',(scope,))
 for e in entries:
  was=old.get(e['name']); same=was and all(was[k]==e[k] for k in ('note','computers','agents','uses','required'))
  c.execute('INSERT INTO secret_names(scope,name,note,computers,agents,uses,required,updated) VALUES(?,?,?,?,?,?,?,?)',
   (scope,e['name'],e['note'],json.dumps(e['computers']),json.dumps(e['agents']),json.dumps(e['uses']),int(e['required']),was['updated'] if same else now))
 gone=[n for n in old if n not in {e['name'] for e in entries}]
 if gone: c.execute(f"DELETE FROM secret_presence WHERE project=? AND name IN ({','.join('?'*len(gone))})",(scope,*gone))

# ---- what applies where ---------------------------------------------------------------------------------------------------------------
def _ss_merged(c,project_id):
 """A project's names with the hub-wide ones it does not list itself, each marked with its scope ('project' or 'hub')."""
 own=_ss_rows(c,project_id) if project_id else []
 have={e['name'] for e in own}
 return sorted([dict(e,scope='project') for e in own]+[dict(e,scope='hub') for e in _ss_rows(c,'') if e['name'] not in have],key=lambda e:e['name'])
def _ss_applies(e,device,use='',agent=''):
 if e['computers'] and device not in e['computers']: return False
 if use and e['uses'] and use not in e['uses']: return False
 if agent and e['agents'] and agent.lower() not in e['agents'] and agent.lower().split('-')[0] not in e['agents']: return False
 return True
def _ss_may_read(c,device_id,project_id):
 project(c,project_id)
 if device_id and device_id!='web':
  from hubstore.access import _readable
  mine=_readable(c,device_id)
  if mine is not None and project_id not in mine: raise ValueError('Project not found')
def _ss_device(device_id):
 if not isinstance(device_id,str) or not device_id or device_id=='web' or device_id.startswith(('ps_','oc_')):
  raise ValueError('Only a computer\'s own key reports or fills secrets (aihub.py on that computer)')
def _ss_computers(c):
 return [dict(id=r['id'],label=r['label']) for r in c.execute("SELECT id,label FROM tokens WHERE info IS NOT NULL AND info<>'' AND id NOT LIKE 'ps_%' AND id NOT LIKE 'oc_%' ORDER BY label")]
def _ss_presence(c,scope_ids):
 """{(project, name): [dict(computer, label, has, store, reported)]} for the given presence scopes (a project id and '' for hub-wide)."""
 out={}
 q=','.join('?'*len(scope_ids))
 for r in c.execute(f'SELECT p.*,t.label FROM secret_presence p JOIN tokens t ON t.id=p.device WHERE p.project IN ({q}) ORDER BY t.label',scope_ids):
  out.setdefault((r['project'],r['name']),[]).append(dict(computer=r['device'],label=r['label'],has=bool(r['has']),store=r['store'],reported=r['reported']))
 return out

# ---- operations -----------------------------------------------------------------------------------------------------------------------
def project_secrets_get(device_id='web',project_id: str=''):
 """The names of the secrets a project needs (its own and the hub-wide ones), never a value. In the portal each name also says which
 computers can fill it and which are missing it; for a computer's key, only the names that computer may fill and whether it has them."""
 if not isinstance(project_id,str) or not project_id: raise ValueError('Name the project')
 with connect() as c:
  _ss_may_read(c,device_id,project_id)
  names=_ss_merged(c,project_id)
  seen=_ss_presence(c,[project_id,''])
  if device_id and device_id!='web':
   mine=[e for e in names if _ss_applies(e,device_id)]
   out=[]
   for e in mine:
    here=next((p for p in seen.get((project_id if e['scope']=='project' else '',e['name']),[]) if p['computer']==device_id),None)
    out.append(dict(name=e['name'],note=e['note'],scope=e['scope'],agents=e['agents'],uses=e['uses'],required=e['required'],
     here=('has it' if here['has'] else 'missing') if here else 'not reported'))
   return dict(project=project_id,names=out,how='Set a value on this computer with: aihub.py secrets set NAME --project '+project_id+'. '+NO_VALUES)
  computers=_ss_computers(c); labels={x['id']:x['label'] for x in computers}
  for e in names:
   rows=seen.get((project_id if e['scope']=='project' else '',e['name']),[])
   reported={p['computer'] for p in rows}
   e['ready']=[p for p in rows if p['has']]
   e['missing']=[p for p in rows if not p['has']]+[dict(computer=x,label=labels.get(x) or _label(c,x),has=False,store='',reported=None) for x in e['computers'] if x not in reported]
  return dict(project=project_id,names=names,own=sum(e['scope']=='project' for e in names),most=SS_MAX,uses=list(SS_USES),computers=computers)
def project_secrets_set(project_id: str,names: list):
 """Admin (portal): replace a project's own list of secret names. Each entry: name (like OPENAI_API_KEY), note, computers (key ids; [] =
 any computer that may open the project), agents ([] = any), uses (tasks, board, handoffs, deploys, checks, actions, terminal; [] = all),
 required. Never a value: each computer keeps its own (aihub.py secrets set NAME)."""
 if not isinstance(project_id,str) or not project_id: raise ValueError('Name the project')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  project(c,project_id)
  _ss_write(c,project_id,_ss_clean(c,names))
 return project_secrets_get('web',project_id)
def hub_secrets_get():
 """Admin (portal): the secret names every project needs (hub-wide), with which computers can fill each."""
 with connect() as c:
  names=_ss_rows(c,''); seen=_ss_presence(c,[''])
  for e in names:
   rows=seen.get(('',e['name']),[]); e['ready']=[p for p in rows if p['has']]; e['missing']=[p for p in rows if not p['has']]
  projects=c.execute("SELECT COUNT(DISTINCT scope) FROM secret_names WHERE scope<>''").fetchone()[0]
  return dict(names=names,most=SS_MAX,uses=list(SS_USES),computers=_ss_computers(c),projects_with_own=projects)
def hub_secrets_set(names: list):
 """Admin (portal): replace the hub-wide list of secret names (every project needs them unless it lists the same name itself)."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  _ss_write(c,'',_ss_clean(c,names))
 return hub_secrets_get()
def secret_names_for(device_id,project_id: str,use: str='',agent: str=''):
 """A computer, before a run for a project (an agent's task, a deploy, a check): the names it may fill from its own store, and which of them
 the project marks required. use: tasks, board, handoffs, deploys, checks, actions or terminal; agent: the agent that runs (claude, codex...)."""
 _ss_device(device_id)
 if use and use not in SS_USES: raise ValueError('use is one of '+', '.join(SS_USES))
 if not isinstance(agent,str) or len(agent)>40: raise ValueError('agent is a short name such as claude')
 with connect() as c:
  _ss_may_read(c,device_id,project_id)
  names=[e for e in _ss_merged(c,project_id) if _ss_applies(e,device_id,use,agent)]
 return dict(project=project_id,names=[e['name'] for e in names],required=[e['name'] for e in names if e['required']])
def secret_presence_report(device_id,presence: list):
 """A computer says which secret names it can fill, never a value: [{project ('' for hub-wide names), name, has, store}]. The hub keeps only
 rows for names a project (or the hub) lists and that apply to this computer, and answers with every name this computer is asked to hold."""
 _ss_device(device_id)
 if not isinstance(presence,list) or len(presence)>SS_REPORT: raise ValueError(f'presence: a list of up to {SS_REPORT} {{"project", "name", "has", "store"}}')
 rows={}
 for x in presence:
  if not isinstance(x,dict): raise ValueError('presence: each is {"project", "name", "has", "store"}')
  if any(k not in ('project','name','has','store') for k in x): raise ValueError(NO_VALUES)
  pid=x.get('project') or ''; name=x.get('name'); store=x.get('store') or ''
  if not isinstance(pid,str) or len(pid)>200 or not isinstance(name,str) or not SS_NAME_RE.fullmatch(name): raise ValueError('presence: project is a project id and name a secret name')
  if not isinstance(x.get('has'),bool) or store not in ('',)+SS_STORES: raise ValueError('presence: has is true or false; store is '+', '.join(SS_STORES))
  rows[(pid,name)]=(bool(x['has']),store)
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  from hubstore.access import _readable
  mine=_readable(c,device_id)
  hub_wide=[e for e in _ss_rows(c,'') if _ss_applies(e,device_id)]
  scopes=[r[0] for r in c.execute("SELECT DISTINCT scope FROM secret_names WHERE scope<>''") if mine is None or r[0] in mine]
  wanted={}
  for pid in scopes:
   if not c.execute('SELECT 1 FROM projects WHERE id=?',(pid,)).fetchone(): continue
   own=[e['name'] for e in _ss_rows(c,pid) if _ss_applies(e,device_id)]
   if own: wanted[pid]=own
  ok={('',e['name']) for e in hub_wide}|{(p,n) for p,ns in wanted.items() for n in ns}
  c.execute('DELETE FROM secret_presence WHERE device=?',(device_id,))
  kept=0
  for (pid,name),(has,store) in rows.items():
   if (pid,name) not in ok: continue
   c.execute('INSERT INTO secret_presence(device,project,name,has,store,reported) VALUES(?,?,?,?,?,?)',(device_id,pid,name,int(has),store,now)); kept+=1
 return dict(kept=kept,hub=[e['name'] for e in hub_wide],projects=wanted)

# ---- sealing what an older hub kept plain -------------------------------------------------------------------------------------------------
def plain_secrets_seal(force=False):
 """Seal the secrets an older hub stored plain (alert webhook addresses, the audit trail's forward header, sign-in providers' client secrets,
 backup buckets' secrets). Runs from the hub's maintenance once this process has been up SS_SEAL_AFTER seconds (force: now), once per run.
 Returns how many it sealed. A value that cannot be sealed (no web token) stays as it was."""
 if _SEALED_THIS_RUN[0] and not force: return 0
 if not force and time.time()-_STARTED<SS_SEAL_AFTER: return 0
 from hubstore.sealed import SEAL_PREFIX, SealError, seal
 n=0
 try:
  with connect() as c:
   c.execute('BEGIN IMMEDIATE')
   for table in ('notify_targets','notify_person_targets'):
    for r in c.execute(f"SELECT id,endpoint FROM {table} WHERE kind NOT IN ('push','desktop')").fetchall():
     if r['endpoint'] and not r['endpoint'].startswith(SEAL_PREFIX):
      c.execute(f'UPDATE {table} SET endpoint=? WHERE id=?',(seal(r['endpoint'],'alert-hook:'+r['id']),r['id'])); n+=1
   r=c.execute("SELECT value FROM meta WHERE key='audit_trail'").fetchone()
   if r:
    s=json.loads(r[0]); w=s.get('webhook') or {}
    if w.get('header') and not w['header'].startswith(SEAL_PREFIX):
     w['header']=seal(w['header'],'audit-webhook-header'); s['webhook']=w
     c.execute("UPDATE meta SET value=? WHERE key='audit_trail'",(json.dumps(s,sort_keys=True),)); n+=1
   for r in c.execute('SELECT id,secret FROM sso_providers').fetchall():
    if r['secret'] and not r['secret'].startswith(SEAL_PREFIX):
     c.execute('UPDATE sso_providers SET secret=? WHERE id=?',(seal(r['secret'],'sso-client:'+r['id']),r['id'])); n+=1
   r=c.execute("SELECT value FROM meta WHERE key='offsite'").fetchone()
   if r:
    cfg=json.loads(r[0]); changed=False
    for t in cfg.get('targets') or []:
     if isinstance(t,dict) and t.get('kind')=='bucket' and t.get('secret') and not t['secret'].startswith(SEAL_PREFIX):
      t['secret']=seal(t['secret'],'offsite-bucket:'+t['id']); changed=True; n+=1
    if changed: c.execute("UPDATE meta SET value=? WHERE key='offsite'",(json.dumps(cfg),))
 except SealError: return 0
 _SEALED_THIS_RUN[0]=True
 return n
