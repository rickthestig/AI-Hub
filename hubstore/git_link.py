"""The two-way Git link (hub 1.60.0; docs/git-link.md): a project linked to one GitHub, GitLab or Azure DevOps (1.330.0) branch. Off until the owner links a project in
its Settings tab, Git link.

What it does:
- Saves become commits. Each hub revision becomes one commit on the branch, authored by whoever saved it (a person's name on a hub for more
  than one person, the owner's name and email from the link otherwise), with "Hub-Revision: N" and "Hub-Project: id" in the message. Never a
  co-author line. Several revisions saved while the branch moved on, or more than SQUASH_OVER behind, become one commit naming each.
- Commits come back. When someone pushes to the branch, the files it changed are saved to the hub as one revision ("From Git: ..."). A file
  both sides changed is merged line by line; when the same lines changed, the link pauses with the files listed, and the owner keeps the hub's
  or Git's version (git_link_resolve), or sets on_conflict to let one side always win.
- Who may touch the code. Rules by key, computer, agent and, on a hub for more than one person, person and group, each commit, propose or
  block. The strictest rule that matches wins; with none, the owner's keys use `owner` and other people's keys `people`. A key that must
  propose has its saves refused with a pointer to git_propose, which opens a pull request (a merge request on GitLab) instead. The portal and
  the link's own saves are never limited. An agent is told by the name it gives agent_status for its session; keys and computers are what the
  hub can prove, so a rule that must hold names those.
- Pull requests wait in the approvals inbox (kind git): approve merges it, decline closes it and deletes its branch. On a hub for more than one
  person whose approvals_by is maintainers, a project's maintainers decide others' requests on their own page, never their own.
  ci_to_merge (on by default for a hub for more than one person) refuses a merge until its checks passed.
- CI gate (ci_gate, off by default): what a save sends to the project's home computers waits until the checks on its commit pass. Failed checks
  keep it waiting and alert the owner; the owner can still send it from the approvals inbox. No checks reported after ci_grace minutes:
  no_ci allow sends it, hold keeps it waiting.

- Branch mode (1.86.0, stage_branch, off by default): the hub's changes go to a staging branch (such as hub/next) built on the linked
  branch's newest commit instead of to the linked branch itself. Once every check on that commit passed, the link moves the linked branch
  forward to it (stage_merge fast_forward: the same commit, so its signature stays) or merges it through a pull request (stage_merge request,
  for a protected branch, and always on GitLab). Nothing is merged without passing checks: failed checks, or none reported within ci_grace
  minutes, alert the owner and leave the linked branch as it was; the next save is staged and checked again.
- Signing (1.86.0, sign, GitHub only): the link signs its commits with an SSH key (hubstore/git_sign.py), so GitHub shows them as Verified
  once the public key is a signing key of the account whose email the commits carry. The private key is sealed in the hub
  ('git-signing-key:<project>', never shown again) or read from a file on the hub's computer (signing_key_file, such as a Docker secret).

Private files never cross either way: the paths the hub refuses (clean_path: .git, .env*, keys, credentials, node_modules), the AI Hub
client's own files, archives and databases, and the link's own exclude patterns. Files over the hub's file size limit stay in Git only.
The forge token is sealed (hubstore/sealed.py) for 'git-token:<project>' and never shown again. Everything that talks to the forge is
hubstore/git_remote.py; the background thread (hubweb/maintenance._git) calls git_links_tick.
New tables only (git_links, git_link_files, git_link_revs, git_ci, git_ci_holds, git_proposals, git_proposal_files, git_conflicts, in
1.86.0 git_stages and git_link_signing, and in 1.245.0 git_proposal_saves: each commit the hub put on a request's branch, and whose it was)."""
import base64, fnmatch, hashlib, json, re, secrets, threading, time
from hubstore.approvals import _gone, approvals_decider, approvals_mine_source, approvals_source, DEPLOY_NOTES
from hubstore.blobs import iter_blob, put_blob
from hubstore.db import connect
from hubstore.formats import _cut, _pc, clean_path
from hubstore.azure_remote import azure_place, remote_for
from hubstore.git_remote import FORGES, PROVIDERS, GitError, api_address, git_blob_id
from hubstore.git_sign import load_key
from hubstore.holders import _key_label, _person_of, holder as _holder
from hubstore.lookups import _manifest, _multi_user, project
from hubstore.notify_send import notify_event
from hubstore.places import place_decision, place_project
from hubstore.alert_faults import fault_failed, fault_open, fault_passed, fault_said
from hubstore.policy import Forbidden
from hubstore.save_hooks import Refused, register_after, register_check
from hubstore.sealed import SealError, seal, sealed_ok, unseal
from hubstore.settings import MAX_CHECKPOINT, MAX_FILE
from hubstore.textpatch import merge3
from hubstore import deploys as _deploys, tasks as _tasks

GL_ACTIONS=('commit','propose','block')
GL_RANK={'commit':1,'propose':2,'block':3}
GL_SUBJECTS=('key','computer','agent','person','group')   # person and group: a hub for more than one person
GL_DEFAULTS=dict(owner='commit',people='propose',rules=[],ci_gate=False,no_ci='allow',ci_grace=5,merge_method='merge',ci_to_merge=None,
 author_name='',author_email='',who_trailers=False,on_conflict='pause',exclude=[],poll=60,push='each_save',quiet=5,
 push_by='version',version_file='',stage_branch='',stage_merge='fast_forward',sign=False,signing_key_file='')
GL_CHOICES=dict(owner=('commit','propose','block'),people=GL_ACTIONS,no_ci=('allow','hold'),merge_method=('merge','squash','rebase'),
 on_conflict=('pause','hub','git'),push=('each_save','offer'),push_by=('version','revision'),stage_merge=('fast_forward','request'))
GL_RULES_MAX=50; GL_EXCLUDE_MAX=50; GL_TEXT_MAX=200; GL_POLL=(30,3600); GL_GRACE=(0,1440); GL_QUIET=(0,1440)
from hubstore.git_paths import private_path as _private_name
SQUASH_OVER=20          # more hub revisions than this behind: one commit for all of them
PUSH_PER_TICK=10        # commits one link makes per tick (the rest follow at the next)
BACKOFF=(30,60,300,900,1800,3600)   # seconds after each failure in a row
ALERT_AFTER=3           # failures in a row before the owner is alerted (an auth error alerts at once)
REVS_KEPT=1000; CI_KEPT_DAYS=30; PROPOSALS_KEPT=200
PROPOSE_FILES_MAX=200; TITLE_MAX=200; BODY_MAX=20000
STAGE_POLL=60           # 1.86.0: seconds between looks at a staged commit's checks, at most
BLOCKED_RETRY=900       # seconds before a merge the forge refused is tried again (the owner changing the link's settings tries at once)
SIGN_FILE_MAX=16384     # the largest signing key file read
PROPOSAL_BRANCH_RE=re.compile(r'^hub/[0-9a-f]{12}$')
# 1.81.0: where a push offer reads the project's version (push_by version): version_file, else the first of these that names one, then the
# top folder's .py files (a VERSION or __version__ line)
VERSION_FILES=('VERSION','version.txt','package.json','pyproject.toml','Cargo.toml','setup.cfg','setup.py')
VERSION_PY_MAX=30; VERSION_READ=262144; VERSION_CACHE=512
_SEMVER=r'v?(\d{1,6}(?:\.\d{1,6}){1,3}(?:[-+.]?[A-Za-z0-9][0-9A-Za-z.+-]{0,39})?)'
VERSION_RES=dict(plain=re.compile(r'\A\s*'+_SEMVER+r'\s*(?:\n|\Z)'),
 json=re.compile(r'^\s{0,4}"version"\s*:\s*"'+_SEMVER+'"',re.M),
 toml=re.compile(r'^version\s*[=:]\s*["\']?'+_SEMVER+r'["\']?\s*$',re.M),
 setup=re.compile(r'\bversion\s*=\s*["\']'+_SEMVER+r'["\']'),
 py=re.compile(r'^(?:__version__|VERSION)\s*(?::\s*str\s*)?=\s*["\']'+_SEMVER+r'["\']',re.M))
_GL_VERSIONS={}
BRANCH_RE=re.compile(r'^(?!/)(?!.*//)(?!.*\.\.)(?!.*@\{)[A-Za-z0-9._/-]{1,200}(?<![/.])$')
REPO_RE=re.compile(r'^[A-Za-z0-9._-]+(/[A-Za-z0-9._-]+){1,9}$|^\d{1,12}$')
PC_RE=re.compile(r'^pc-[0-9a-f]{12}$'); NAME_RE=re.compile(r'^[A-Za-z0-9._:-]{1,64}$')
_GL_LOCK=threading.Lock(); GL_WAKE=threading.Event()
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS git_links(project TEXT PRIMARY KEY,provider TEXT NOT NULL,api TEXT NOT NULL,repo TEXT NOT NULL,branch TEXT NOT NULL,
  folder TEXT NOT NULL DEFAULT '',token TEXT NOT NULL,settings TEXT NOT NULL DEFAULT '{}',allow_local INTEGER NOT NULL DEFAULT 0,state TEXT NOT NULL DEFAULT 'on',
  why TEXT NOT NULL DEFAULT '',synced_sha TEXT,synced_rev INTEGER NOT NULL DEFAULT 0,reconcile INTEGER NOT NULL DEFAULT 1,web TEXT NOT NULL DEFAULT '',
  created REAL NOT NULL,by TEXT NOT NULL DEFAULT '',next_try REAL NOT NULL DEFAULT 0,last_try REAL,last_ok REAL,last_error TEXT NOT NULL DEFAULT '',
  fails INTEGER NOT NULL DEFAULT 0,skipped TEXT NOT NULL DEFAULT '[]',alerted INTEGER NOT NULL DEFAULT 0,polled REAL NOT NULL DEFAULT 0);
 CREATE TABLE IF NOT EXISTS git_link_files(project TEXT NOT NULL,path TEXT NOT NULL,blob TEXT NOT NULL,hash TEXT NOT NULL,mode TEXT NOT NULL DEFAULT '100644',PRIMARY KEY(project,path));
 CREATE TABLE IF NOT EXISTS git_link_revs(project TEXT NOT NULL,revision INTEGER NOT NULL,sha TEXT NOT NULL,at REAL NOT NULL,PRIMARY KEY(project,revision));
 CREATE TABLE IF NOT EXISTS git_ci(project TEXT NOT NULL,sha TEXT NOT NULL,state TEXT NOT NULL,detail TEXT NOT NULL DEFAULT '',first REAL NOT NULL,checked REAL NOT NULL,
  alerted INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(project,sha));
 CREATE TABLE IF NOT EXISTS git_ci_holds(task TEXT PRIMARY KEY,project TEXT NOT NULL,owner INTEGER NOT NULL DEFAULT 0,since REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS git_proposals(id TEXT PRIMARY KEY,project TEXT NOT NULL,title TEXT NOT NULL,body TEXT NOT NULL DEFAULT '',base_rev INTEGER NOT NULL,
  base_sha TEXT NOT NULL DEFAULT '',branch TEXT NOT NULL,number INTEGER,url TEXT NOT NULL DEFAULT '',head_sha TEXT NOT NULL DEFAULT '',state TEXT NOT NULL,
  key TEXT NOT NULL DEFAULT '',session TEXT NOT NULL DEFAULT '',who TEXT NOT NULL DEFAULT '',created REAL NOT NULL,updated REAL NOT NULL,
  error TEXT NOT NULL DEFAULT '',decided_by TEXT NOT NULL DEFAULT '');
 CREATE TABLE IF NOT EXISTS git_proposal_files(proposal TEXT NOT NULL,path TEXT NOT NULL,data BLOB,PRIMARY KEY(proposal,path));
 CREATE TABLE IF NOT EXISTS git_proposal_saves(proposal TEXT NOT NULL,sha TEXT NOT NULL,key TEXT NOT NULL DEFAULT '',at REAL NOT NULL,PRIMARY KEY(proposal,sha));
 CREATE TABLE IF NOT EXISTS git_conflicts(project TEXT NOT NULL,path TEXT NOT NULL,why TEXT NOT NULL,keep TEXT NOT NULL DEFAULT '',at REAL NOT NULL,PRIMARY KEY(project,path));
 CREATE TABLE IF NOT EXISTS git_push_offers(id TEXT PRIMARY KEY,project TEXT NOT NULL,revision INTEGER NOT NULL,first INTEGER NOT NULL,passed REAL NOT NULL,
  state TEXT NOT NULL,created REAL NOT NULL,decided REAL,decided_by TEXT NOT NULL DEFAULT '',UNIQUE(project,revision));
 CREATE TABLE IF NOT EXISTS git_stages(project TEXT PRIMARY KEY,branch TEXT NOT NULL,sha TEXT NOT NULL,parent TEXT NOT NULL,key TEXT NOT NULL,revision INTEGER NOT NULL,
  number INTEGER,url TEXT NOT NULL DEFAULT '',state TEXT NOT NULL DEFAULT 'pending',detail TEXT NOT NULL DEFAULT '',since REAL NOT NULL,checked REAL NOT NULL DEFAULT 0,
  alerted TEXT NOT NULL DEFAULT '',files TEXT NOT NULL DEFAULT '{}');
 CREATE TABLE IF NOT EXISTS git_link_signing(project TEXT PRIMARY KEY,key TEXT NOT NULL DEFAULT '',public TEXT NOT NULL DEFAULT '',fingerprint TEXT NOT NULL DEFAULT '',
  added REAL,verified TEXT NOT NULL DEFAULT '',as_signed INTEGER NOT NULL DEFAULT 1,commit_sha TEXT NOT NULL DEFAULT '',checked REAL,alerted TEXT NOT NULL DEFAULT '');
 ''')

# ---- settings -------------------------------------------------------------------------------------------------------------------------
def _gl_row(c,project_id):
 return c.execute('SELECT * FROM git_links WHERE project=?',(project_id,)).fetchone()
def _gl_settings(c,row):
 """The link's settings in force: the defaults overlaid with what the owner saved. ci_to_merge defaults to on for a hub for more than one
 person and off for one person; person and group rules are kept on a one-person hub but match nobody there."""
 try: saved=json.loads(row['settings'] if row else '{}') or {}
 except (TypeError,ValueError): saved={}
 out=dict(GL_DEFAULTS,rules=[],exclude=[]); out.update({k:v for k,v in saved.items() if k in GL_DEFAULTS})
 if out['ci_to_merge'] is None: out['ci_to_merge']=_multi_user(c)
 return out
def _gl_text(v,name,limit=GL_TEXT_MAX):
 if v is None: return ''
 if not isinstance(v,str) or len(v)>limit or any(ch in v for ch in '\r\n\x00<>'): raise ValueError(f'{name}: text of up to {limit} characters, on one line')
 return v.strip()
def _gl_subject(c,s,multi):
 if not isinstance(s,str) or ':' not in s: raise ValueError('rules: each subject is key:<key id>, computer:pc-<12 hex>, agent:<name>, person:<person id> or group:<group id>')
 kind,ref=s.split(':',1)
 if kind not in GL_SUBJECTS: raise ValueError(f'rules: {kind!r} is not one of '+', '.join(GL_SUBJECTS))
 if kind=='key' and not c.execute('SELECT 1 FROM tokens WHERE id=?',(ref,)).fetchone(): raise ValueError('rules: no such key '+_cut(ref,40))
 if kind=='computer' and not PC_RE.fullmatch(ref): raise ValueError('rules: a computer is pc- and 12 letters or digits, as Computers shows it')
 if kind=='agent' and not NAME_RE.fullmatch(ref): raise ValueError('rules: an agent is the name it gives agent_status (letters, digits, . _ : -)')
 if kind in ('person','group'):
  if not multi: raise ValueError(f'rules: {kind} rules need a hub for more than one person (Settings, Teamwork, Hub mode)')
  table='users' if kind=='person' else 'hub_groups'
  if not c.execute(f'SELECT 1 FROM {table} WHERE id=?',(ref,)).fetchone(): raise ValueError(f'rules: no such {kind} '+_cut(ref,40))
 return f'{kind}:{ref}'
def _gl_clean_settings(c,given,old):
 """Validate the settings the owner sent (only the ones given change) and return them merged onto `old`."""
 if given is None: return old
 if not isinstance(given,dict): raise ValueError('settings must be an object')
 out=dict(old); multi=_multi_user(c)
 for k,v in given.items():
  if k not in GL_DEFAULTS: raise ValueError(f'settings: unknown setting {k!r}')
  if v is None: out.pop(k,None); continue
  if k in GL_CHOICES:
   if v not in GL_CHOICES[k]: raise ValueError(f'settings: {k} must be one of '+', '.join(GL_CHOICES[k]))
   if k=='people' and not multi: raise ValueError('settings: people is for a hub for more than one person')
  elif k in ('ci_gate','who_trailers','ci_to_merge','sign'):
   if not isinstance(v,bool): raise ValueError(f'settings: {k} must be true or false')
  elif k=='ci_grace':
   if isinstance(v,bool) or not isinstance(v,int) or not GL_GRACE[0]<=v<=GL_GRACE[1]: raise ValueError(f'settings: ci_grace is {GL_GRACE[0]} to {GL_GRACE[1]} minutes')
  elif k=='poll':
   if isinstance(v,bool) or not isinstance(v,int) or not GL_POLL[0]<=v<=GL_POLL[1]: raise ValueError(f'settings: poll is {GL_POLL[0]} to {GL_POLL[1]} seconds')
  elif k=='quiet':
   if isinstance(v,bool) or not isinstance(v,int) or not GL_QUIET[0]<=v<=GL_QUIET[1]: raise ValueError(f'settings: quiet is {GL_QUIET[0]} to {GL_QUIET[1]} minutes')
  elif k=='version_file':
   v=_gl_text(v,'version_file')
   if v:
    try: v=clean_path(v)
    except ValueError: raise ValueError('settings: version_file is a path in the project, such as server.py or package.json') from None
  elif k=='stage_branch':
   v=_gl_text(v,'stage_branch')
   if v and (not BRANCH_RE.fullmatch(v) or PROPOSAL_BRANCH_RE.fullmatch(v)):
    raise ValueError('settings: stage_branch is a branch name such as hub/next (hub/ and 12 hex letters is kept for pull requests), or empty for off')
  elif k=='signing_key_file':
   v=_gl_text(v,'signing_key_file',300)
   if v and (not v.startswith('/') or '..' in v.split('/')):
    raise ValueError("settings: signing_key_file is the full path of a private key file on the hub's computer, such as /run/secrets/git_signing_key, or empty")
  elif k=='author_name': v=_gl_text(v,'author_name',100)
  elif k=='author_email':
   v=_gl_text(v,'author_email',200)
   if v and not re.fullmatch(r'[^@\s]+@[^@\s]+',v): raise ValueError('settings: author_email is an email address')
  elif k=='exclude':
   if not isinstance(v,list) or len(v)>GL_EXCLUDE_MAX or not all(isinstance(p,str) and 0<len(p)<=GL_TEXT_MAX and '\x00' not in p for p in v):
    raise ValueError(f'settings: exclude is a list of up to {GL_EXCLUDE_MAX} path patterns (docs/*.pdf, build/)')
   v=sorted(set(p.strip() for p in v if p.strip()))
  elif k=='rules':
   if not isinstance(v,list) or len(v)>GL_RULES_MAX: raise ValueError(f'settings: rules is a list of up to {GL_RULES_MAX} rules')
   seen={}
   for r in v:
    if not isinstance(r,dict) or set(r)-{'subject','action','note'} or r.get('action') not in GL_ACTIONS: raise ValueError('rules: each rule is {"subject": "...", "action": "commit", "propose" or "block"}')
    seen[_gl_subject(c,r.get('subject'),multi)]=dict(action=r['action'],note=_gl_text(r.get('note'),'note',100))
   v=[dict(subject=s,**a) for s,a in sorted(seen.items())]
  out[k]=v
 eff=dict(GL_DEFAULTS,**out)
 if eff['push']=='offer' and eff['ci_gate']:   # the gate holds the deploy for the commit's checks, the offer holds the commit for the deploy
  raise ValueError('settings: push offer and ci_gate would wait on each other (the CI gate holds a deploy until its commit\'s checks pass, and an '
   'offer sends the commit only after the deploy passed): turn one of them off')
 return out

# ---- which files cross ---------------------------------------------------------------------------------------------------------------
def _gl_private(path):
 """Never crosses either way: what the hub refuses to store, the AI Hub client's own files, archives, keys and databases."""
 try: clean_path(path)
 except ValueError: return True
 return _private_name(path)
def _gl_excluded(path,patterns):
 return any(fnmatch.fnmatchcase(path,p) or (p.endswith('/') and path.startswith(p)) or fnmatch.fnmatchcase(path.rsplit('/',1)[-1],p) for p in patterns)
def _gl_scope(path,s): return not _gl_private(path) and not _gl_excluded(path,s['exclude'])
def _gl_git(folder,path): return f'{folder}/{path}' if folder else path
def _gl_hub(folder,gitpath):
 if not folder: return gitpath
 return gitpath[len(folder)+1:] if gitpath.startswith(folder+'/') else None

# ---- who may touch the code ----------------------------------------------------------------------------------------------------------
def _gl_subjects(c,holder,multi):
 """The rule subjects that describe this holder: its key (and the keys it replaced), its computer, its agent, its person and their groups."""
 key=(holder or {}).get('key') or ''; out={'key:'+key}
 old=key
 for _ in range(5):   # a replaced key keeps its rules (hubstore/key_hygiene.py)
  r=c.execute('SELECT old FROM key_rotations WHERE new=?',(old,)).fetchone()
  if not r: break
  old=r[0]; out.add('key:'+old)
 r=c.execute('SELECT fingerprint FROM tokens WHERE id=?',(key,)).fetchone()
 if r and r[0]: out.add('computer:'+_pc(r[0]))
 agents={(holder or {}).get('agent') or ''}
 session=(holder or {}).get('session') or ''
 rows=c.execute('SELECT agent FROM agent_status WHERE device=? AND session=?',(key,session)).fetchall() if session else \
      c.execute('SELECT agent FROM agent_status WHERE device=? AND updated>?',(key,time.time()-86400)).fetchall()   # no session: every agent on the key lately
 agents|={x[0] for x in rows}
 out|={'agent:'+a for a in agents if a}
 if multi:
  user=(holder or {}).get('user') or _person_of(c,key)[0]
  if user:
   out.add('person:'+user)
   out|={'group:'+g[0] for g in c.execute('SELECT grp FROM group_members WHERE user=?',(user,))}
 return out
def _gl_may(c,row,s,holder):
 """(action, why): commit, propose or block for this holder in this linked project."""
 key=(holder or {}).get('key') or ''
 if key in ('','web'): return 'commit','the portal and the hub itself are never limited'
 multi=_multi_user(c)
 subjects=_gl_subjects(c,holder,multi)
 hits=[r for r in s['rules'] if r['subject'] in subjects and (multi or r['subject'].split(':')[0] not in ('person','group'))]
 if hits:
  r=max(hits,key=lambda r:GL_RANK[r['action']])
  return r['action'],'the rule for '+r['subject'].split(':')[0]+' '+r['subject'].split(':',1)[1]
 person=multi and ((holder or {}).get('user') or _person_of(c,key)[0])
 return (s['people'],'the link\'s default for people') if person else (s['owner'],'the link\'s default for your keys')
@register_check
def _gl_check(c,project_id,base,new,holder,settings):
 """The save check: a linked project refuses a save from a key, computer, agent or person whose rule is propose or block."""
 key=(holder or {}).get('key') or ''
 if key in ('','web'): return []
 row=_gl_row(c,project_id)
 if not row: return []
 s=_gl_settings(c,row); action,why=_gl_may(c,row,s,holder)
 if action=='commit': return []
 where=f"{row['repo']}@{row['branch']}"
 if action=='block':
  raise Refused(f'Git link: nothing saved. This project is linked to {where}, and {why} blocks changes from here. The owner sets who may change '
   'linked code in the project\'s Settings tab, Git link.',dict(git=dict(action='block',repo=row['repo'],branch=row['branch'])))
 forge=FORGES.get(row['provider'],'Git')   # 1.81.0: say plainly that the save did not land on the hub
 raise Refused(f'Git link: nothing saved. This project is linked to {where}, and {why} sends changes from here through a pull request on {forge} '
  'instead of saving them on the hub: they reach the hub only once someone merges that pull request. Send the same edits with git_propose (same '
  'format as patch_files) to open one; the owner or a maintainer approves it in Approvals. To have these saves land on the hub, the owner sets '
  'this key to "Save on the hub" in the project\'s Settings tab, Git link.',
  dict(git=dict(action='propose',repo=row['repo'],branch=row['branch'])))
@register_after
def _gl_after(c,project_id,revision,old,new,holder):
 """After a save: a linked project's link looks again at once (the background thread wakes)."""
 if c.execute("UPDATE git_links SET next_try=0 WHERE project=? AND state='on' AND fails=0",(project_id,)).rowcount: GL_WAKE.set()

# ---- the forge and the hub's side ----------------------------------------------------------------------------------------------------
def _gl_token(row):
 try: return unseal(row['token'],'git-token:'+row['project'])
 except SealError: raise GitError('The link\'s token can no longer be opened (the hub\'s web token changed): enter the token again on the link','auth') from None
def _gl_key_text(c,row,s):
 """The private key the link signs with (1.86.0): read from signing_key_file when it is set, else the sealed key saved on the link. GitError
 kind auth (so the owner hears at once) when there is none or it cannot be read; never quotes the file."""
 if s['signing_key_file']:
  try:
   with open(s['signing_key_file'],'rb') as f: data=f.read(SIGN_FILE_MAX+1)
  except OSError as e:
   raise GitError(f"The signing key file {s['signing_key_file']} cannot be read ({e.__class__.__name__}): check the path, and that the hub may read it",'auth') from None
  if len(data)>SIGN_FILE_MAX: raise GitError('The signing key file is too large to be a private key','auth')
  return data
 r=c.execute('SELECT key FROM git_link_signing WHERE project=?',(row['project'],)).fetchone()
 if not r or not r['key']: raise GitError('Signing is on, but the link has no signing key: add one on the link, or turn signing off','auth')
 try: return unseal(r['key'],'git-signing-key:'+row['project'])
 except SealError: raise GitError("The link's signing key can no longer be opened (the hub's web token changed): add it on the link again",'auth') from None
def _gl_signer_for(row):
 """A function that loads the link's signer when a commit is made, or None when the link does not sign. Loaded late, so a missing key
 stops only the commits, never reading the branch or deciding pull requests."""
 with connect() as c: s=_gl_settings(c,row)
 if not s['sign'] or row['provider']!='github': return None
 def signer():
  with connect() as c: text=_gl_key_text(c,row,s)
  try: return load_key(text)
  except ValueError as e: raise GitError(f'{e}: fix the signing key on the link, or turn signing off','auth') from None
 return signer
def _gl_remote(row):
 remote=remote_for(row['provider'],row['api'],row['repo'],row['branch'],_gl_token(row),bool(row['allow_local']),signer=_gl_signer_for(row))
 remote.hub_project=row['project']
 return remote
def _gl_bytes(h): return b''.join(iter_blob(h))
def _gl_utf8(data):
 if data is None or b'\x00' in data: return None
 try: return data.decode('utf-8')
 except UnicodeDecodeError: return None
def _gl_map(c,project_id):
 return {r['path']:(r['blob'],r['hash'],r['mode']) for r in c.execute('SELECT path,blob,hash,mode FROM git_link_files WHERE project=?',(project_id,))}
def _gl_map_set(c,project_id,gitpath,blob,h,mode):
 if blob is None: c.execute('DELETE FROM git_link_files WHERE project=? AND path=?',(project_id,gitpath))
 else: c.execute('INSERT OR REPLACE INTO git_link_files(project,path,blob,hash,mode) VALUES(?,?,?,?,?)',(project_id,gitpath,blob,h or '',mode or '100644'))
def _gl_hub_files(c,project_id,rev,s,folder):
 """{git path: hub hash} of the files of that revision that cross."""
 return {_gl_git(folder,p):h for p,h in _manifest(c,project_id,rev).items() if _gl_scope(p,s)}
def _gl_twins(new,have):
 """Of the paths `new` (from Git, not in the hub yet), the ones the hub cannot hold beside the others: they differ from another path only in
 capital letters, or a file has the name of a folder that way (hubstore/revisions.py _check_manifest). Windows and macOS keep only one of them.
 A path the hub already has (`have`) stays, and its new twin is left out; of two new ones neither comes in, since nobody said which is meant."""
 groups={}; out=set(); have={p.casefold() for p in have}; have_dirs={p[:i] for p in have for i,ch in enumerate(p) if ch=='/'}
 for p in new: groups.setdefault(p.casefold(),[]).append(p)
 for low,paths in groups.items():
  above=[low[:i] for i,ch in enumerate(low) if ch=='/']
  if len(paths)>1 or low in have or low in have_dirs or any(a in have for a in above): out|=set(paths)
  for a in above:
   if a in groups: out|=set(paths)|set(groups[a])
 return out
def _gl_tree(remote,head,s,folder):
 tree=remote.tree(head)
 if any(len(b or '')!=40 for b,_ in tree.values()): raise GitError('This repository uses SHA-256 object names, which the Git link does not support','refused')
 return {gp:v for gp,v in tree.items() if (hp:=_gl_hub(folder,gp)) is not None and _gl_scope(hp,s)}
def _gl_identity(c,s,key):
 """The commit author for a save by this key: the person's name and their team sign-in email on a hub for more than one person, else the
 owner's name and email from the link (author_name, author_email)."""
 user,name=_person_of(c,key)
 if user:
  r=c.execute("SELECT email FROM sso_identities WHERE user=? AND email<>'' ORDER BY last_seen DESC",(user,)).fetchone()
  return dict(name=name,email=r[0] if r else f'{user}@users.noreply.ai-hub.invalid')
 return dict(name=s['author_name'] or 'AI Hub',email=s['author_email'] or 'ai-hub@users.noreply.invalid')
def _gl_saver(c,project_id,rev):
 """(key, session, metadata) of one hub revision."""
 r=c.execute('SELECT key,session FROM file_versions WHERE project=? AND revision=? LIMIT 1',(project_id,rev)).fetchone()
 m=c.execute('SELECT metadata,created FROM checkpoints WHERE project=? AND revision=?',(project_id,rev)).fetchone()
 meta=json.loads(m[0]) if m else {}
 meta['_created']=m[1] if m else time.time()
 return (r['key'] if r else ''),(r['session'] if r else meta.get('session','')),meta
def _gl_when(t): return time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime(t))
PART_RE=re.compile(r'\s*[\(\[]?\b(?:part|step)\s+\d+\s*(?:of|/)\s*\d+\b[\)\]]?[\s:,.-]*',re.I)
def _gl_subject_line(text,room=72):
 """A subject line of at most `room` characters: the text's first line, cut at the end of a clause (. ; : , or a dash) when it is too long,
 else at a word. Returns (subject, cut): cut is True when part of the first line did not fit."""
 first=' '.join((text or '').strip().split('\n',1)[0].split())
 if len(first)<=room: return first,False
 head=first[:room+1]; best=0
 for sep in ('. ','; ',': ',' - ',', ',' ('):
  i=head.rfind(sep)
  if i>room//3: best=max(best,i)
 cut=head[:best] if best else (head.rsplit(' ',1)[0] if ' ' in head else head[:room])
 return cut.rstrip(' ,;:-(.'),True
def _gl_topic(summary):
 t=PART_RE.sub(' ',' '.join(str(summary or '').split('\n',1)[0].split())).strip(' -:,.')
 return t or 'Saved in the hub'
def _gl_scrub(msg):
 """Anything in the message that looks like a secret becomes [redacted] (1.88.0): a summary an agent wrote is not checked when it is saved."""
 try:
  from hubstore.secret_checks import find
  for v in sorted({f[3] for f in find(msg) if f[3]},key=len,reverse=True): msg=msg.replace(v,'[redacted]')
 except Exception: pass
 return msg
def _gl_calm(c,project_id):
 """1.245.0: function(text,key,meta) for words that reach a commit or a pull request. In a project that takes work from its repository, a title
 someone wrote there ("Crash, fixes #101") may come back in an agent's summary: such words must not close an issue nobody named, so they lose
 their reference (hubstore/git_work.quiet_refs). A person's own save in the portal, and a project without that part, keep theirs."""
 try:
  from hubstore.git_work import in_use, quiet_refs
  if not in_use(c,project_id): return lambda text,key='',meta=None: text
  row=_gl_row(c,project_id); forge=row['provider'] if row else ''
 except Exception: return lambda text,key='',meta=None: text
 return lambda text,key='',meta=None: quiet_refs(text,forge) if text and (key not in ('','web') or str((meta or {}).get('event_id') or '').startswith('git:')) else text
def _gl_closes(c,row,first,last):
 """1.245.0: the issues a push of these revisions closes, as "#n": the ones whose finished work they hold, and any their messages name."""
 pid=row['project']; out=[]
 try:
  from hubstore.git_work import closes_in, fixes_due
  from hubstore.readme_refresh import commit_message_for
  calm=_gl_calm(c,pid); lab=row['provider']; out=[f"#{i['ref']}" for i in fixes_due(c,pid,last)]
  try: written=commit_message_for(c,pid,first,last)
  except Exception: written=''
  out+=closes_in(calm(written or '','agent'),lab)
  for r in c.execute('SELECT revision,metadata FROM checkpoints WHERE project=? AND revision>=? AND revision<=? ORDER BY revision',(pid,first,last)).fetchall():
   if closes_in(json.loads(r['metadata'] or '{}').get('summary') or '',lab): key,_,meta=_gl_saver(c,pid,r['revision']); out+=closes_in(calm(meta.get('summary') or '',key,meta),lab)
 except Exception: pass   # the question is asked without it
 return list(dict.fromkeys(out))
def _gl_closes_text(closes): return f"; it closes issue{'' if len(closes)==1 else 's'} {', '.join(closes[:20])}"+(f' and {len(closes)-20} more' if len(closes)>20 else '') if closes else ''
def _gl_message(c,row,s,revs):
 """(message, author) of the commit for these hub revisions (oldest first). When a README refresh wrote the message for a version among them
 (hub 1.88.0, hubstore/readme_refresh.py), that message leads; else one revision's summary, or for several a subject that names the version
 and the main change, with each revision's line below."""
 pid=row['project']; lines=[]; last=None; calm=_gl_calm(c,pid)
 for rev in revs:
  key,session,meta=_gl_saver(c,pid,rev); last=(key,session,meta,rev); meta['summary']=calm(meta.get('summary') or 'Saved in the hub',key,meta)
  lines.append((rev,_key_label(c,key) if key else 'the hub',' '.join(str(meta.get('summary') or 'Saved in the hub').split())))
 key,session,meta,rev=last
 listed='\n'.join(f'- r{r} {who}: {_cut(text,150)}' for r,who,text in lines[-30:])+(f'\n- and {len(lines)-30} earlier' if len(lines)>30 else '')
 try:
  from hubstore.readme_refresh import commit_message_for, version_at
  written=calm(commit_message_for(c,pid,revs[0],revs[-1]),'agent')
 except Exception: written=''; version_at=None
 if written:
  msg=written+(f'\n\nHub revisions {revs[0]} to {revs[-1]}:\n'+listed if len(revs)>1 else '')
 elif len(revs)==1:
  text=str(meta.get('summary') or 'Saved in the hub').strip()
  first,_,rest=text.partition('\n')
  subject,was_cut=_gl_subject_line(first.strip() or 'Saved in the hub')
  body='\n\n'.join(x for x in ((' '.join(first.split()) if was_cut else ''),rest.strip()) if x)
  msg=subject+('\n\n'+_cut(body,4000) if body else '')
 else:
  topics=list(dict.fromkeys(_gl_topic(t) for _,_,t in lines))
  topics=[t for t in topics if t!='Saved in the hub'] or topics
  main=topics[0] if len(topics[0])>=20 else max(topics[:5],key=len)   # a short first summary ("fix") says less than a longer one
  more=len(topics)-1
  v=version_at(c,pid,revs[-1]) if version_at else ''
  before=version_at(c,pid,revs[0]-1) if version_at and revs[0]>1 else ''
  head=f'Version {v}: ' if v and v!=before else ''
  tail=f' (+{more} more)' if more else ''
  subject,_=_gl_subject_line(main,72-len(head)-len(tail))
  msg=head+subject+tail+f'\n\nHub revisions {revs[0]} to {revs[-1]}:\n'+listed
 msg=_gl_scrub(msg)
 trailers=[f'Hub-Revision: {revs[-1]}',f'Hub-Project: {pid}']
 try:   # 1.245.0: the issues whose finished work this commit holds, so the forge closes them (hubstore/git_work.py)
  from hubstore.git_work import fixes_for
  fixes=fixes_for(c,pid,revs[-1])
 except Exception: fixes=[]
 if fixes: msg+='\n\n'+'\n'.join(fixes)
 if s['who_trailers']:
  agent=c.execute('SELECT agent FROM agent_status WHERE device=? AND session=? ORDER BY updated DESC',(key,session)).fetchone() if key and session else None
  if agent: trailers.append('Hub-Agent: '+agent[0])
  if key: trailers.append('Hub-Key: '+_key_label(c,key))
 who=_gl_identity(c,s,key) if key and key!='web' else _gl_identity(c,s,'')
 return msg+'\n\n'+'\n'.join(trailers),dict(who,date=_gl_when(meta['_created']))
def _gl_record(c,project_id,revs,sha):
 now=time.time()
 c.executemany('INSERT OR REPLACE INTO git_link_revs(project,revision,sha,at) VALUES(?,?,?,?)',[(project_id,r,sha,now) for r in revs])
 try:
  from hubstore.git_work import fixes_sent
  fixes_sent(c,project_id,revs,sha)   # 1.245.0
 except Exception: pass

# ---- one link's sync ----------------------------------------------------------------------------------------------------------------
def _gl_push(row,s,remote,upto=None):
 """Git did not move since the last sync: each new hub revision becomes one commit, authored by who saved it (up to `upto`, the revision
 the owner approved, when the link asks before sending). Returns commits made."""
 pid=row['project']; folder=row['folder']; made=0; sha=row['synced_sha']; done=row['synced_rev']
 with connect() as c: latest=project(c,pid)['revision']
 newest=latest
 if upto is not None: latest=min(latest,upto)
 if latest-done>SQUASH_OVER: return _gl_reconcile(row,s,remote,sha,squash=True,upto=upto)   # 1.237.0: a save made meanwhile is not approved
 if latest>done+1 and latest==newest:   # 1.88.0: a README refresh wrote this version's commit message: the held revisions go as one commit with it
  try:
   from hubstore.readme_refresh import message_waits
   with connect() as c: waits=message_waits(c,pid,done)
  except Exception: waits=False
  if waits: return _gl_reconcile(row,s,remote,sha,squash=True,upto=upto)
 left={x.casefold() for x in json.loads(row['skipped'] or '[]')}
 for rev in range(done+1,latest+1):
  if made>=PUSH_PER_TICK: break
  with connect() as c:
   try: before,after=_manifest(c,pid,rev-1),_manifest(c,pid,rev)
   except ValueError: return made+_gl_reconcile(row,s,remote,sha,squash=True,upto=upto)   # a pruned revision: send the whole state at once
   m=_gl_map(c,pid); changes={}; modes={}
   for p in set(before)|set(after):
    if before.get(p)==after.get(p) or not _gl_scope(p,s): continue
    gp=_gl_git(folder,p); have=m.get(gp)
    if after.get(p) is None:
     if have: changes[gp]=None; modes[gp]=have[2]
    elif not have or have[1]!=after[p]: changes[gp]=after[p]; modes[gp]=have[2] if have else '100644'
   if not changes:
    _gl_record(c,pid,[rev],sha); c.execute('UPDATE git_links SET synced_rev=? WHERE project=?',(rev,pid)); done=rev; continue
   if left and any(gp.casefold() in left for gp in changes):   # 1.237.0: Git holds a file the hub left there under that name: compare first, so it is not overwritten
    return made+_gl_reconcile(_gl_row(c,pid),s,remote,sha,squash=True,upto=upto)
   msg,author=_gl_message(c,row,s,[rev])
  data={gp:(_gl_bytes(h) if h else None) for gp,h in changes.items()}
  new,parent=_gl_commit(remote,data,sha,data,msg,author,author,{gp:modes[gp] for gp in changes if gp in m},)
  with connect() as c:
   c.execute('BEGIN IMMEDIATE')
   for gp,b in data.items(): _gl_map_set(c,pid,gp,git_blob_id(b) if b is not None else None,changes[gp],modes.get(gp))
   _gl_record(c,pid,[rev],new)
   if parent!=sha:   # GitLab put it on top of commits it had not told us about: read the branch again at the next look
    c.execute('UPDATE git_links SET synced_rev=?,reconcile=1 WHERE project=?',(rev,pid)); return made+1
   c.execute('UPDATE git_links SET synced_sha=?,synced_rev=? WHERE project=?',(new,rev,pid))
  sha=new; done=rev; made+=1
 return made
WORKFLOWS='.github/workflows/'
def _gl_commit(remote,paths,*args,**kw):
 """remote.commit, saying what to fix when GitHub turns away a commit that changes .github/workflows (1.85.1): a fine-grained token needs
 Workflows: read and write for that, besides Contents, and GitHub's own answer does not say so. A signed commit's verification is kept
 (1.86.0)."""
 try: out=remote.commit(*args,**kw)
 except GitError as e:
  if remote.provider!='github' or e.kind not in ('auth','missing','refused','other') or e.status>=500 or not any(gp.startswith(WORKFLOWS) for gp in paths): raise   # 1.307.0: a 5xx is GitHub's own trouble, not the token's
  raise GitError(f"{e} This commit changes files in {WORKFLOWS}: GitHub takes those only from a token with Workflows: read and write "
   "(a fine-grained token) or the workflow scope (a classic token). Add it to the token, enter it on the link again, and the link sends it.",e.kind,e.status) from None
 if remote.verification is not None and getattr(remote,'hub_project',''): _gl_signed(remote.hub_project,remote.verification)
 return out
SIGN_HELP={
 'unknown_key':"The signature is good, but no GitHub account has this key as a signing key. Add the link's public key (Settings, Git link, "
  'Signing) to your GitHub account as a Signing key (Settings, SSH and GPG keys, New SSH key, key type Signing Key).',
 'no_user':"GitHub found no account with the commits' author email. Set author_email on the link to an email verified on the account that "
  'holds the signing key.',
 'unverified_email':"The commits' author email is not verified on the GitHub account that holds the signing key: verify it there, or set "
  'author_email on the link to one that is.',
 'bad_email':"The commits' author email is not one GitHub accepts: set author_email on the link to an email verified on your account."}
def _gl_signed(project_id,v):
 """Keep what GitHub made of the newest signed commit, and alert the owner once each time it starts showing Unverified for a new reason."""
 now=time.time(); reason=v['reason'] if v['as_signed'] or v['verified'] else 'changed'
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  was=c.execute('SELECT alerted FROM git_link_signing WHERE project=?',(project_id,)).fetchone()
  c.execute('INSERT INTO git_link_signing(project,verified,as_signed,commit_sha,checked) VALUES(?,?,?,?,?) ON CONFLICT(project) DO UPDATE SET '
            'verified=excluded.verified,as_signed=excluded.as_signed,commit_sha=excluded.commit_sha,checked=excluded.checked',(project_id,reason,int(v['as_signed']),v['sha'],now))
  alert=not v['verified'] and (was is None or was['alerted']!=reason)
  c.execute('UPDATE git_link_signing SET alerted=? WHERE project=?',('' if v['verified'] else reason,project_id))
  row=_gl_row(c,project_id)
 if alert and row:
  why=SIGN_HELP.get(reason) or ('GitHub stored the commit differently from what the hub signed, so the signature does not match it.' if reason=='changed'
   else f'GitHub could not verify the signature ({reason}).')
  _gl_alert(project_id,f"Git link: GitHub shows the hub's commits as Unverified ({reason})",f'{_gl_where(row)}: {why} The commits are made as usual.')
  _gl_problem(project_id,row,'git_link_unverified',why,outcome='failed',reason=reason)

# ---- branch mode (1.86.0) -----------------------------------------------------------------------------------------------------------------
def _gl_stage_row(c,project_id): return c.execute('SELECT * FROM git_stages WHERE project=?',(project_id,)).fetchone()
def _gl_stage_key(head,branch,changes):
 return hashlib.sha256(json.dumps([head,branch,sorted([gp,git_blob_id(d) if d is not None else ''] for gp,d in changes.items())]).encode()).hexdigest()
def _gl_stage_drop(row,remote,close=True):
 """Forget the staged commit, delete its branch and close its pull request: branch mode was turned off, or Git already holds what it held."""
 with connect() as c:
  st=_gl_stage_row(c,row['project'])
  c.execute('DELETE FROM git_stages WHERE project=?',(row['project'],))
 if not st: return
 if close and st['number']:
  try: remote.pr_close(st['number'])
  except GitError: pass
 try: remote.branch_delete(st['branch'])
 except GitError: pass
def _gl_stage(row,s,remote,head,rev,changes,modes,msg,author,files):
 """Branch mode: the hub's side goes to the staging branch as one commit on top of the linked branch, replacing what was staged before, and
 is merged by _gl_stage_check once its checks pass. The same changes on the same head are staged once. Returns commits made."""
 pid=row['project']; branch=s['stage_branch']; key=_gl_stage_key(head,branch,changes)
 with connect() as c: st=_gl_stage_row(c,pid)
 if st and st['key']==key: return _gl_stage_check(row,s,remote,head)
 if st and st['branch']!=branch: _gl_stage_drop(row,remote); st=None
 sha,parent=_gl_commit(remote,changes,head,changes,msg,author,author,modes,branch=branch,force=True)
 number=st['number'] if st and st['state']!='closed' else None
 with connect() as c:
  c.execute('INSERT OR REPLACE INTO git_stages(project,branch,sha,parent,key,revision,number,url,state,detail,since,checked,alerted,files) '
            "VALUES(?,?,?,?,?,?,?,?,'pending','',?,0,'',?)",(pid,branch,sha,parent,key if parent==head else '',rev,number,st['url'] if number else '',time.time(),json.dumps(files)))
 _gl_stage_check(row,s,remote,head)   # request mode opens its pull request at once, so checks that run on pull requests start
 return 1
def _gl_stage_request(row,remote,st):
 """Open the pull request that carries the staged commit into the linked branch (or find the one already open). Returns (number, url)."""
 body=(f"The hub's Git link stages its changes on {st['branch']} and merges this request into {row['branch']} once its checks pass. "
       f"Do not push to {st['branch']}: the hub replaces it with each change it stages.")
 try: return remote.pr_open(st['branch'],f"Hub changes for {row['branch']}",body)
 except GitError as e:
  if e.kind!='refused': raise
  found=remote.pr_find(st['branch'])
  if not found: raise
  return found
def _gl_stage_note(row,st,state,detail,now,tag='',title='',body=''):
 """Keep where the staged commit stands; alert the owner once per staged commit for each tag (failed, none, blocked, closed)."""
 pid=row['project']; tags=[t for t in (st['alerted'] or '').split(',') if t]; alert=bool(tag) and tag not in tags
 if alert: tags.append(tag)
 with connect() as c:
  c.execute('UPDATE git_stages SET state=?,detail=?,checked=?,alerted=? WHERE project=? AND sha=?',(state,_cut(detail,300),now,','.join(tags),pid,st['sha']))
 if alert:
  _gl_alert(pid,title,body,also=('alerts','deploys'))
  _gl_problem(pid,row,'git_stage_'+tag,body,outcome='refused' if tag in ('blocked','closed') else 'failed',branch=st['branch'],sha=st['sha'][:12],revision=st['revision'])
def _gl_stage_check(row,s,remote,head,now=None):
 """Branch mode: one look at the staged commit. Its checks passed: the linked branch moves forward to it (stage_merge fast_forward) or its
 pull request is merged (request), and the next look records it as sent. Checks failed, or none reported within ci_grace minutes: the owner
 hears once and the linked branch stays as it is. Nothing merges without passing checks. Returns 0 (commits made)."""
 now=time.time() if now is None else now; pid=row['project']
 with connect() as c: st=_gl_stage_row(c,pid)
 if not st or not st['key'] or st['parent']!=head or st['state']=='closed': return 0   # stale: staged again with the hub's side at the next look
 if st['state']=='blocked' and now-st['checked']<BLOCKED_RETRY: return 0
 forge=FORGES[row['provider']]; where=_gl_where(row)
 if s['stage_merge']=='request':
  if not st['number']:
   number,url=_gl_stage_request(row,remote,st)
   with connect() as c:
    c.execute('UPDATE git_stages SET number=?,url=? WHERE project=? AND sha=?',(number,_cut(url,300),pid,st['sha'])); st=_gl_stage_row(c,pid)
  pr=remote.pr_get(st['number'])
  if pr['state']=='merged': _gl_stage_landed(row,st,remote); return 0
  if pr['state']=='closed':
   _gl_stage_note(row,st,'closed','',now,'closed',f"Git link: the hub's pull request into {row['branch']} was closed",
    f"Someone closed {st['url'] or 'the pull request'} at {forge}, so these changes stay out of {row['branch']}. The hub stages and asks again with the next change it sends.")
   return 0
  if pr['sha'] and pr['sha']!=st['sha']:   # someone pushed to the staging branch: what passes there is not what the hub staged
   with connect() as c: c.execute("UPDATE git_stages SET key='',state='stale',checked=? WHERE project=?",(now,pid)); c.execute('UPDATE git_links SET reconcile=1 WHERE project=?',(pid,))
   return 0
 try: state,detail=remote.ci(st['sha'])
 except GitError as e:   # 1.245.0: a token that may not read checks says so once, and changes made in Git still come in
  if e.kind not in ('auth','missing') or e.status==401: raise
  _gl_stage_note(row,st,'blocked',str(e),now,'unread',f'Git link cannot read the checks of the staged changes ({where})',f"{e}. Until then nothing merges into {row['branch']}.")
  return 0
 if state=='failed':
  _gl_stage_note(row,st,'failed',detail,now,'failed',f'Checks failed on the staged changes ({where})',
   f"Failed: {detail or 'a check'}. {row['branch']} stays as it is. Fix it and save again: the hub stages the new revision on {st['branch']} and merges it once its checks pass.")
  return 0
 if state=='none' and now-st['since']>=s['ci_grace']*60:
  _gl_stage_note(row,st,'no_checks',detail,now,'none',f'No checks on the staged changes ({where})',
   f"No checks reported on {st['branch']} in {s['ci_grace']} minutes, so nothing merges into {row['branch']}. "+(f'The hub saw {detail}. ' if detail else '')+f"Run your checks on pushes to {st['branch']}"
   f"{' or on pull requests' if s['stage_merge']=='request' else ''}, or turn branch mode off on the link.")
  return 0
 if state!='passed': _gl_stage_note(row,st,'pending' if state=='pending' else 'waiting',detail,now); return 0
 try:
  if s['stage_merge']=='request': remote.pr_merge(st['number'],s['merge_method'],sha=st['sha'])
  else: remote.move(st['sha'])
 except GitError as e:
  if e.kind=='moved':   # the linked branch moved on: stage on top of it again
   with connect() as c: c.execute("UPDATE git_stages SET key='',state='stale',checked=? WHERE project=?",(now,pid)); c.execute('UPDATE git_links SET reconcile=1 WHERE project=?',(pid,))
   return 0
  if e.kind=='slow': _gl_stage_note(row,st,'pending',str(e),now); return 0   # 1.330.0: the next look finds it merged, or asks again
  if e.kind not in ('refused','auth','missing'): raise
  hint=(f"If {row['branch']} is protected, set the link's stage_merge to request: the hub then merges through a pull request." if s['stage_merge']!='request'
        else f"Check the pull request at {forge} (required reviews or other rules), and that the token may merge pull requests.")
  _gl_stage_note(row,st,'blocked',str(e),now,'blocked',f"Git link could not merge the staged changes into {row['branch']}",f'{e} Their checks passed. {hint}')
  return 0
 _gl_stage_landed(row,st,remote)
 return 0
def _gl_stage_landed(row,st,remote):
 """The staged commit is in the linked branch: record its files and revisions as sent, delete the staging branch, and look again at once."""
 pid=row['project']
 try: files=json.loads(st['files'] or '{}')
 except ValueError: files={}
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  link=_gl_row(c,pid)
  for gp,(blob,h,mode) in files.items(): _gl_map_set(c,pid,gp,blob,h,mode)
  _gl_record(c,pid,[r for r in range(link['synced_rev']+1,st['revision']+1) if r>0],st['sha'])
  c.execute('DELETE FROM git_conflicts WHERE project=?',(pid,))   # the hub's side is in Git now: nothing settled waits
  c.execute('DELETE FROM git_stages WHERE project=?',(pid,))
  c.execute('UPDATE git_links SET synced_sha=?,synced_rev=max(synced_rev,?),reconcile=1,next_try=0 WHERE project=?',(st['sha'],st['revision'],pid))
 try: remote.branch_delete(st['branch'])
 except GitError: pass
 GL_WAKE.set()
def _gl_reconcile(row,s,remote,head,squash=False,send=True,upto=None):
 """Git moved (or this is the first sync, or the hub is far behind): compare both sides with what they last agreed on, file by file. Git's
 changes are saved to the hub as one revision, the hub's are sent as one commit, a file both changed is merged line by line, and a clash pauses
 the link (unless on_conflict lets one side win). send False (the link asks before sending, and nothing is approved): Git's changes come in
 and the hub's wait. Returns commits made."""
 pid=row['project']; folder=row['folder']
 G=_gl_tree(remote,head,s,folder) if head else {}
 with connect() as c:
  rev=project(c,pid)['revision']; H=_gl_hub_files(c,pid,rev,s,folder); M=_gl_map(c,pid)
  if send and upto is not None and rev>upto and _gl_own_after(c,pid,upto):   # saved after the approved revision: that waits
   try: rev,H=upto,_gl_hub_files(c,pid,upto,s,folder)   # 1.237.0: the approved revision goes, compared and sent as it was approved
   except ValueError: send=False   # that revision's files are gone (pruned)
  keep={r['path']:r['keep'] for r in c.execute('SELECT path,keep FROM git_conflicts WHERE project=?',(pid,))}
 imports={}; pushes={}; merged={}; agreed={}; clashes=[]; skipped=[]; twin_paths=[]
 for gp in sorted(set(G)|set(H)|set(M)):
  g,h,m=G.get(gp),H.get(gp),M.get(gp)
  g_moved=(g[0] if g else None)!=(m[0] if m else None); h_moved=h!=((m[1] or None) if m else None)
  if not g_moved and not h_moved: continue
  if g_moved and not h_moved: imports[gp]=g; continue
  if h_moved and not g_moved: pushes[gp]=h; continue
  if g is None and h is None: agreed[gp]=(None,None,None); continue
  hub=_gl_bytes(h) if h else None
  if g and hub is not None and git_blob_id(hub)==g[0]: agreed[gp]=(g[0],h,g[1]); continue
  choice=keep.get(gp) or (s['on_conflict'] if s['on_conflict']!='pause' else '')
  if choice=='hub': pushes[gp]=h; continue
  if choice=='git': imports[gp]=g; continue
  why=''
  if m is None: why='added on both sides with different contents'
  elif g is None or h is None: why='deleted on one side and changed on the other'
  else:
   base=_gl_bytes(m[1]) if m[1] and _gl_has(m[1]) else remote.blob(m[0])
   theirs=remote.blob(g[0]); old,ours,their=_gl_utf8(base),_gl_utf8(hub),_gl_utf8(theirs)
   if None in (old,ours,their): why='a binary file changed on both sides'
   else:
    text,clash=merge3(old,ours,their)
    if clash: why='the same lines changed on both sides ('+', '.join(f'line {a}' if a==b else f'lines {a}-{b}' for a,b in clash[:5])+')'
    else: merged[gp]=(text.encode('utf-8'),g,h); continue
  clashes.append((gp,why))
 if clashes:
  with connect() as c:
   c.execute('BEGIN IMMEDIATE')
   # a file the owner already settled keeps its choice until that side has crossed (1.85.1): only unsettled rows that no longer clash go
   c.execute("DELETE FROM git_conflicts WHERE project=? AND keep='' AND path NOT IN (%s)"%','.join('?'*len(clashes)),(pid,*[gp for gp,_ in clashes]))
   for gp,why in clashes:
    c.execute('INSERT INTO git_conflicts(project,path,why,at) VALUES(?,?,?,?) ON CONFLICT(project,path) DO UPDATE SET why=excluded.why',(pid,gp,why,time.time()))
   c.execute("UPDATE git_links SET state='paused',why='conflict' WHERE project=?",(pid,))
  _gl_problem(pid,row,'git_link_paused',f"{len(clashes)} file(s) changed on both sides: "+'; '.join(f'{gp}: {why}' for gp,why in clashes[:5]),outcome='refused',
   files=len(clashes),first=[gp for gp,_ in clashes[:10]])
  _gl_alert(pid,f'Git link paused: {len(clashes)} file(s) changed on both sides',
   f"{row['repo']}@{row['branch']} and the hub both changed {', '.join(gp for gp,_ in clashes[:5])}{' and more' if len(clashes)>5 else ''}. "
   'Open the project\'s Settings tab, Git link, and keep the hub\'s or Git\'s version.')
  return 0
 # 1.237.0: names the hub cannot hold side by side stay in Git, named on the link, and the rest goes on. They are looked at again whenever Git changes.
 if any(g is not None and gp not in H for gp,g in imports.items()):
  with connect() as c: have=set(_manifest(c,pid,rev))
  twins=_gl_twins([_gl_hub(folder,gp) for gp,g in imports.items() if g is not None and gp not in H],have-{_gl_hub(folder,gp) for gp,g in imports.items() if g is None})
  for hp in twins: gp=_gl_git(folder,hp); del imports[gp]; twin_paths.append(gp)
 # 1. Git's side into the hub: one revision.
 files={}; deleted=[]
 for gp,g in imports.items():
  hp=_gl_hub(folder,gp)
  if g is None:
   if gp in H: deleted.append(hp)
   continue
  data=remote.blob(g[0])
  if len(data)>MAX_FILE: skipped.append(gp); continue
  files[hp]=data
 for gp,(data,g,h) in merged.items(): files[_gl_hub(folder,gp)]=data
 new_rev=None
 if files or deleted:
  new_rev,others=_gl_import(row,remote,head,rev,files,deleted)
 else: others=False
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  for gp,g in imports.items():
   if gp in skipped: _gl_map_set(c,pid,gp,g[0],H.get(gp,''),g[1]); continue
   if g is None: _gl_map_set(c,pid,gp,None,None,None)
   else: _gl_map_set(c,pid,gp,g[0],hashlib.sha256(files[_gl_hub(folder,gp)]).hexdigest(),g[1])   # what Git holds; a hub merge with a newer save differs and is sent later
  for gp,(data,g,h) in merged.items(): _gl_map_set(c,pid,gp,g[0],h,g[1])   # the merged text still has to reach Git: below, or at the next look
  for gp,(blob,h,mode) in agreed.items(): _gl_map_set(c,pid,gp,blob,h,mode)
  # 1.85.1: a file settled as the hub's keeps its row until the commit below reaches Git. Cleared now, a push that failed (or waits for a yes)
  # would find the same file added or changed on both sides at the next look and pause the link again, with the owner's choice lost.
  c.execute("DELETE FROM git_conflicts WHERE project=? AND keep<>'hub'",(pid,))
  c.executemany('DELETE FROM git_conflicts WHERE project=? AND path=?',[(pid,gp) for gp,k in keep.items() if k=='hub' and gp not in pushes])
  skip=sorted({x for x in json.loads(row['skipped'] or '[]') if x in G}-set(imports)|set(skipped)|set(twin_paths))
  c.execute("UPDATE git_links SET synced_sha=?,reconcile=1,skipped=?,why=CASE WHEN why='conflict' THEN '' ELSE why END WHERE project=?",(head,json.dumps(skip[:200]),pid))
  staged=_gl_stage_row(c,pid)
 # 2. The hub's side into Git: one commit (in branch mode, staged first and merged once its checks pass).
 changes={gp:_gl_bytes(h) if h else None for gp,h in pushes.items() if h or gp in G}
 changes.update({gp:data for gp,(data,g,h) in merged.items()})
 if staged and not changes: _gl_stage_drop(row,remote)   # Git holds what was staged, or the hub went back: nothing is left to merge
 if changes and not send:   # the hub's side waits for the owner's yes to a push offer (reconcile stays 1, so it is compared again then)
  return _gl_stage_check(row,s,remote,head) if staged else 0   # what was staged was approved: it still merges once its checks pass
 made=0; sha=head
 with connect() as c: revs=list(range(row['synced_rev']+1,rev+1)) or [rev]
 if changes:
  with connect() as c: msg,author=_gl_message(c,row,s,[r for r in revs if r>0] or [max(rev,1)])
  modes={gp:G[gp][1] for gp in changes if gp in G}
  if not head:   # an empty repository has no branch to build on: the owner makes the first commit there
   raise GitError(f"The branch {row['branch']} has no commit yet: make a first commit there (a README is enough)",'missing')
  if s['stage_branch']:
   files={gp:[git_blob_id(d) if d is not None else None,pushes[gp] if gp in pushes else hashlib.sha256(d).hexdigest(),(G.get(gp) or (None,'100644'))[1]]
          for gp,d in changes.items()}
   return _gl_stage(row,s,remote,head,rev,changes,modes,msg,author,files)
  sha,parent=_gl_commit(remote,changes,head,changes,msg,author,author,modes); made=1
  if parent!=head: sha=head   # GitLab added it after commits we did not read: read the branch again
  with connect() as c:
   c.execute('BEGIN IMMEDIATE')
   for gp,data in changes.items():
    h=pushes[gp] if gp in pushes else hashlib.sha256(data).hexdigest()   # a merged file: the hub got the same text above
    _gl_map_set(c,pid,gp,git_blob_id(data) if data is not None else None,h,(G.get(gp) or (None,'100644'))[1])
   c.execute('DELETE FROM git_conflicts WHERE project=?',(pid,))   # the hub's side is in Git now: nothing settled waits
   if parent!=head: c.execute('UPDATE git_links SET reconcile=1 WHERE project=?',(pid,)); return made
 done=rev
 if new_rev and not others:   # nobody saved while Git's changes came in: those revisions hold what this commit holds
  revs+=list(range(rev+1,new_rev+1)); done=new_rev
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  _gl_record(c,pid,[r for r in revs if r>0],sha)
  c.execute('DELETE FROM git_conflicts WHERE project=?',(pid,))
  c.execute('UPDATE git_links SET synced_sha=?,synced_rev=?,reconcile=? WHERE project=?',(sha,done,int(others),pid))
 return made
def _gl_has(h):
 with connect() as c: return bool(c.execute('SELECT 1 FROM blobs WHERE hash=?',(h,)).fetchone() or c.execute('SELECT 1 FROM big_blobs WHERE hash=? AND complete IS NOT NULL',(h,)).fetchone())
def _gl_import(row,remote,head,rev,files,deleted):
 """Save Git's changes to the hub as the hub itself (no key, so no rule, lock or quota stops it), merged onto anything saved meanwhile: a
 text file someone changed in the hub meanwhile is merged line by line. One revision, or a few when they are larger than one checkpoint may be.
 Returns (the newest revision, whether anyone else saved meanwhile)."""
 from hubstore.revisions import checkpoint   # here, not at the top: revisions comes before this module but checkpoint calls back into it
 pid=row['project']
 try: log=remote.log(row['synced_sha'],head) if row['synced_sha'] else []
 except GitError: log=[]
 firsts=[(x.get('message') or '').strip().split('\n')[0] for x in log]
 summary=f"From Git ({row['repo']}@{row['branch']}): "+('; '.join(_cut(f,100) for f in firsts[-5:]) if firsts else
  f'{len(files)+len(deleted)} file(s) changed there' if row['synced_sha'] else f'the files on the branch at commit {head[:12]}')
 if len(firsts)>5: summary+=f' and {len(firsts)-5} more'
 prompt='\n'.join(f"{(x.get('sha') or '')[:10]} {x.get('author') or ''}: {_cut(f,200)}" for x,f in zip(log,firsts))
 batches=[{}]; size=0
 for hp,data in sorted(files.items()):
  if batches[-1] and size+len(data)>MAX_CHECKPOINT*3//4: batches.append({}); size=0
  batches[-1][hp]=data; size+=len(data)
 revs=[]
 for n,batch in enumerate(batches):
  part=f' (part {n+1} of {len(batches)})' if len(batches)>1 else ''
  digest=hashlib.sha256(json.dumps(sorted((hp,hashlib.sha256(d).hexdigest()) for hp,d in batch.items())+sorted(deleted if n==0 else [])).encode()).hexdigest()[:16]
  # each part onto `rev`, the state both sides were compared at: anything saved since is merged, not overwritten
  got=checkpoint(pid,rev,_cut(summary,900)+part,prompt=_cut(prompt,20000),device=_cut(f"Git: {row['repo']}@{row['branch']}",200),
   files={hp:base64.b64encode(d).decode('ascii') for hp,d in batch.items()},deleted=deleted if n==0 else [],merge=True,event_id=f'git:{head}:{digest}')
  revs.append(got['revision'])
 others=revs!=list(range(rev+1,rev+1+len(revs)))   # someone else saved meanwhile (or this came in before)
 return revs[-1],others

# ---- alerts ---------------------------------------------------------------------------------------------------------------------------
def _gl_alert(project_id,title,body,event='git',also=('alerts',),people=(),open=''):
 """One alert to the owner's destinations that chose Git link alerts (or hub alerts, which these are too). Never raises."""
 try: return notify_event(event,_cut(title,120),_cut(body,600),also=also,people=people,open=open or place_project(project_id,'settings','git-link-panel'))
 except Exception: return False
def _gl_where(row): return f"{row['repo']}@{row['branch']}"
def _gl_problem(project_id,row,op,why,outcome='failed',**detail):
 """1.83.0: a Git link that could not sync, paused on a conflict or saw checks fail, in the audit trail. The link works for the hub, so the
 entry names the repository and branch; the save behind a failed check is named by its revision. Never raises."""
 try:
  from hubstore.audit_trail import audit_trail_problem
  audit_trail_problem(op,outcome,'git',why,target=_gl_where(row),project=project_id,via='git',key_label='Git link',detail=dict(detail,repo=_gl_where(row)))
 except Exception: pass

# ---- the background look --------------------------------------------------------------------------------------------------------------
def _gl_sync(project_id):
 """One look at one link: read the branch, bring Git's changes in or send the hub's out. When the link asks before sending (push offer),
 the hub's changes go only once the owner approved an offer, and never past the revision approved. Returns commits made."""
 with connect() as c:
  row=_gl_row(c,project_id)
  if not row or row['state']!='on': return 0
  s=_gl_settings(c,row)
  approved=_gl_approved(c,row) if s['push']=='offer' else None
  held=_gl_readme(c,project_id)   # 1.84.0: a README refresh after a version rise holds the push until the README is saved
 send=(s['push']!='offer' or approved is not None) and not held; upto=approved['revision'] if approved else None
 remote=_gl_remote(row)
 head=remote.head()
 if head is None: raise GitError(f"The branch {row['branch']} is gone from {row['repo']}, or the token cannot see it",'missing')
 with connect() as c: staged=_gl_stage_row(c,project_id); latest=project(c,project_id)['revision']
 if staged and not s['stage_branch']: _gl_stage_drop(row,remote); staged=None   # branch mode turned off: send straight to the branch again
 if s['stage_branch'] and (staged or (send and row['synced_rev']<latest)):   # branch mode never commits to the linked branch itself
  return _gl_reconcile(row,s,remote,head,send=send,upto=upto)
 if head!=row['synced_sha'] or (row['reconcile'] and send): return _gl_reconcile(row,s,remote,head,send=send,upto=upto)
 if not send: return 0
 return _gl_push(row,s,remote,upto=upto)
def _gl_ok(project_id,now):
 with connect() as c:
  row=_gl_row(c,project_id)
  if not row: return
  latest=project(c,project_id)['revision']
  s=_gl_settings(c,row)
  sending=(s['push']!='offer' or _gl_approved(c,row) is not None) and not _gl_readme(c,project_id)   # waiting for a yes or a README refresh: look at the branch at the usual pace
  behind=row['state']=='on' and sending and (row['reconcile'] or row['synced_rev']<latest)
  wait=min(s['poll'],STAGE_POLL) if _gl_stage_row(c,project_id) else 1 if behind else s['poll']   # 1.86.0: a staged commit waits for its checks
  c.execute("UPDATE git_links SET fails=0,alerted=0,last_error='',last_ok=?,last_try=?,next_try=? WHERE project=?",(now,now,now+wait,project_id))
 if row['alerted']: _gl_alert(project_id,f'Git link working again: {_gl_where(row)}','The hub reached the repository again and the link is in step.')
def _gl_failed(project_id,e,now):
 kind=getattr(e,'kind','other')
 with connect() as c:
  row=_gl_row(c,project_id)
  if not row: return
  fails=row['fails']+1
  wait=5 if kind=='moved' and fails<3 else BACKOFF[min(fails-1,len(BACKOFF)-1)]
  if kind=='limit': wait=max(wait,900)
  alert=not row['alerted'] and (kind=='auth' or fails>=ALERT_AFTER)
  first=row['fails']==0
  c.execute('UPDATE git_links SET fails=?,last_error=?,last_try=?,next_try=?,alerted=?,reconcile=CASE WHEN ? THEN 1 ELSE reconcile END WHERE project=?',
            (fails,_cut(str(e),400),now,now+wait,int(row['alerted'] or alert),int(kind=='moved'),project_id))
 if alert: _gl_alert(project_id,f'Git link not working: {_gl_where(row)}',f'{_cut(str(e),300)} The hub keeps trying; the project\'s Settings tab, Git link, shows it.')
 if first or alert: _gl_problem(project_id,row,'git_link_failed',str(e),kind=kind,fails=fails)   # 1.83.0: the first failure of a run, and when it alerts
def git_links_tick(now=None,project_id=''):
 """The background thread's work (hubweb/maintenance._git; tests call it): every link that is due reads its branch and brings both sides in
 step; then the CI gate looks at the checks of commits whose deploys wait, and open pull requests are read again. A link that fails waits
 longer each time (BACKOFF) and alerts the owner after ALERT_AFTER failures in a row, or at once when the token stopped working. Returns
 the number of links that looked."""
 if not _GL_LOCK.acquire(timeout=60 if project_id else 0): return 0
 try:
  now=time.time() if now is None else now; looked=0
  with connect() as c:
   q='SELECT project,state,next_try FROM git_links'+(' WHERE project=?' if project_id else '')
   rows=c.execute(q,(project_id,) if project_id else ()).fetchall()
  for r in rows:
   pid=r['project']
   if r['state']=='on' and (project_id or r['next_try']<=now):
    looked+=1
    try: _gl_sync(pid); _gl_ok(pid,time.time())
    except GitError as e: _gl_failed(pid,e,time.time())
    except (ValueError,Forbidden) as e: _gl_failed(pid,GitError(f'The hub refused Git\'s changes: {_cut(str(e),250)}'),time.time())   # a merge clash with a save made meanwhile
    except Exception as e: _gl_failed(pid,GitError(f'{type(e).__name__}: {_cut(str(e),250)}'),time.time())
   for step in (_gl_checks,_gl_proposals_tick,_gl_offers_tick):
    try: step(pid,now)
    except Exception: pass   # checks and requests are read again at the next tick
  _gl_prune(now)
  return looked
 finally: _GL_LOCK.release()
def _gl_prune(now):
 with connect() as c:
  c.execute('DELETE FROM git_links WHERE project NOT IN (SELECT id FROM projects)')
  for t in ('git_link_files','git_link_revs','git_ci','git_ci_holds','git_conflicts','git_proposals','git_push_offers','git_stages','git_link_signing','git_work','git_work_items'):
   c.execute(f'DELETE FROM {t} WHERE project NOT IN (SELECT project FROM git_links)')
  for t in ('git_proposal_files','git_proposal_saves'): c.execute(f'DELETE FROM {t} WHERE proposal NOT IN (SELECT id FROM git_proposals)')
  c.execute('DELETE FROM git_link_revs WHERE rowid IN (SELECT rowid FROM (SELECT rowid,row_number() OVER (PARTITION BY project ORDER BY revision DESC) AS n FROM git_link_revs) WHERE n>?)',(REVS_KEPT,))
  c.execute('DELETE FROM git_ci WHERE checked<?',(now-CI_KEPT_DAYS*86400,))
  c.execute("DELETE FROM git_proposals WHERE state<>'open' AND id IN (SELECT id FROM (SELECT id,row_number() OVER (PARTITION BY project ORDER BY created DESC) AS n FROM git_proposals) WHERE n>?)",(PROPOSALS_KEPT,))
  c.execute("DELETE FROM git_push_offers WHERE state NOT IN ('open','approved') AND id IN (SELECT id FROM (SELECT id,row_number() OVER (PARTITION BY project ORDER BY created DESC) AS n FROM git_push_offers) WHERE n>?)",(PROPOSALS_KEPT,))
  c.execute("DELETE FROM git_proposal_files WHERE proposal IN (SELECT id FROM git_proposals WHERE state<>'opening')")   # the edits are needed only until the request is open

# ---- the CI gate ------------------------------------------------------------------------------------------------------------------------
CI_EVERY=20   # seconds between looks at the checks of one commit
def _gl_gate(c,project_id):
 """tasks._queue: a sync of a project whose link has the CI gate on waits for its checks."""
 r=c.execute('SELECT settings FROM git_links WHERE project=?',(project_id,)).fetchone()
 return bool(r) and bool(_gl_settings(c,r)['ci_gate'])
def _gl_gated(c,task_id,project_id,owner_hold,was_held,gate):
 """tasks._queue: remember the waiting sync, and whether the owner's yes is needed too (then passing checks do not send it on their own).
 1.95.0: only when this link's own gate holds it (another gate may), and a task held before by another gate is not the owner's hold."""
 if not gate or not _gl_gate(c,project_id): return
 r=c.execute('SELECT owner FROM git_ci_holds WHERE task=?',(task_id,)).fetchone()
 if r is None: c.execute('INSERT INTO git_ci_holds(task,project,owner,since) VALUES(?,?,?,?)',(task_id,project_id,int(bool(owner_hold or (was_held and not _tasks.gate_others(c,task_id,'git')))),time.time()))
 elif owner_hold and not r['owner']: c.execute('UPDATE git_ci_holds SET owner=1 WHERE task=?',(task_id,))
_tasks.GATES.append(_gl_gate); _tasks.GATED.append(_gl_gated)
_tasks.GATE_HOLDS['git']=lambda c,task_id:bool(c.execute('SELECT 1 FROM git_ci_holds WHERE task=?',(task_id,)).fetchone())
def _gl_release(c,task_id):
 c.execute('DELETE FROM git_ci_holds WHERE task=?',(task_id,))
 _tasks.gate_release(c,task_id,'git')   # 1.95.0: it goes once no other gate (the checks before going live) holds it
def _gl_ci_row(c,project_id,sha): return c.execute('SELECT * FROM git_ci WHERE project=? AND sha=?',(project_id,sha)).fetchone()
def _gl_checks(project_id,now=None,remote=None):
 """The CI gate's look at one project: a sync waiting only for checks goes once they pass, or (no_ci allow) when none were reported within
 ci_grace minutes. Failed checks keep it waiting and alert the owner once per commit."""
 now=time.time() if now is None else now
 with connect() as c:
  row=_gl_row(c,project_id); s=_gl_settings(c,row) if row else None
  holds=c.execute('SELECT h.task,h.owner,t.revision,t.status,t.target FROM git_ci_holds h LEFT JOIN tasks t ON t.id=h.task WHERE h.project=?',(project_id,)).fetchall()
  for h in holds:
   if h['status']!='held': c.execute('DELETE FROM git_ci_holds WHERE task=?',(h['task'],))   # approved, declined or done meanwhile
  holds=[h for h in holds if h['status']=='held']
  if not holds: return
  if not row or not s['ci_gate']:   # the gate was turned off or the link removed: what waited only for checks goes now
   for h in holds:
    if h['owner']: c.execute('DELETE FROM git_ci_holds WHERE task=?',(h['task'],))
    else: _gl_release(c,h['task'])
   return
  shas={h['task']:r[0] for h in holds if (r:=c.execute('SELECT sha FROM git_link_revs WHERE project=? AND revision=?',(project_id,h['revision'])).fetchone())}
 states={}
 for sha in sorted(set(shas.values())):
  with connect() as c: ci=_gl_ci_row(c,project_id,sha)
  if ci and (ci['state']=='passed' or now-ci['checked']<CI_EVERY): states[sha]=ci; continue
  remote=remote or _gl_remote(row)
  try: state,detail=remote.ci(sha)
  except GitError as e:   # 1.245.0: said once for each commit instead of waiting without a word
   if e.kind not in ('auth','missing') or e.status==401: raise
   state,detail='unread',str(e)
  with connect() as c:
   c.execute('INSERT INTO git_ci(project,sha,state,detail,first,checked) VALUES(?,?,?,?,?,?) ON CONFLICT(project,sha) DO UPDATE SET state=excluded.state,detail=excluded.detail,checked=excluded.checked',
             (project_id,sha,state,_cut(detail,300),now,now))
   states[sha]=_gl_ci_row(c,project_id,sha)
 alerts=[]; over=0
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  for _,_,rev in fault_open(c,'git',project_id):   # 1.262.0: what failed there passes now
   r=c.execute("SELECT max(v.revision) FROM git_link_revs v JOIN git_ci g ON g.project=v.project AND g.sha=v.sha WHERE v.project=? AND g.state='passed' AND v.revision>=?",(project_id,rev)).fetchone()
   if r and r[0] is not None: over=fault_passed(c,'git',project_id,'',r[0])
  for h in holds:
   sha=shas.get(h['task']); ci=states.get(sha)
   if not ci: continue   # not sent to Git yet
   if ci['state']=='passed':
    if not h['owner']: _gl_release(c,h['task'])
   elif ci['state']=='failed' and not ci['alerted']&1:
    c.execute('UPDATE git_ci SET alerted=alerted|1 WHERE project=? AND sha=?',(project_id,sha)); alerts.append(('failed',h,ci))
   elif ci['state']=='unread' and not ci['alerted']&4:
    c.execute('UPDATE git_ci SET alerted=alerted|4 WHERE project=? AND sha=?',(project_id,sha)); alerts.append(('unread',h,ci))
   elif ci['state']=='none' and now-ci['first']>=s['ci_grace']*60:
    if s['no_ci']=='allow' and not ci['detail']:   # 1.245.0: with a detail the token cannot see every check, so "none" is not known
     if not h['owner']: _gl_release(c,h['task'])
    elif not ci['alerted']&2:
     c.execute('UPDATE git_ci SET alerted=alerted|2 WHERE project=? AND sha=?',(project_id,sha)); alerts.append(('none',h,ci))
 if over: _gl_alert(project_id,f'Works again: the checks of {_gl_where(row)}','They pass'+(f', after {over} failed tries.' if over>1 else '.'),also=('alerts','deploys'))
 for why,h,ci in alerts:
  if why=='failed':
   _gl_problem(project_id,row,'git_checks_failed','Checks failed: '+(ci['detail'] or 'a check'),revision=h['revision'],sha=str(dict(ci).get('sha') or '')[:12])
   with connect() as c: c.execute('BEGIN IMMEDIATE'); got=fault_failed(c,'git',project_id,'',ci['detail'] or '',h['revision'],named='The checks at the Git host')   # 1.262.0: the same failure again is not told again (hubstore/alert_faults.py)
   if got['say'] and _gl_alert(project_id,f"Checks failed on revision {h['revision']} ({_gl_where(row)})" if got['say']=='new' else f"Still failing, {got['times']} times: the checks of {_gl_where(row)}",
   f"Failed: {ci['detail'] or 'a check'}. What the save sends to its home computers waits. Fix it and save again, or send it anyway in Settings, Approvals.",also=('alerts','deploys')):
    with connect() as c: fault_said(c,got)
  elif why=='unread':
   _gl_problem(project_id,row,'git_checks_unread',ci['detail'],revision=h['revision'],sha=str(dict(ci).get('sha') or '')[:12])
   _gl_alert(project_id,f"The checks of revision {h['revision']} cannot be read ({_gl_where(row)})",f"{ci['detail']}. What the save sends to its home computers waits. You can send it anyway in Settings, Approvals.",also=('alerts','deploys'))
  else: _gl_alert(project_id,f"No checks on revision {h['revision']} ({_gl_where(row)})",
   f"No checks reported in {s['ci_grace']} minutes"+(f", and the hub sees {ci['detail']}" if ci['detail'] else '')+f", and the link holds deploys without them. Send it in Settings, Approvals, or set the link's no_ci to allow.",also=('alerts','deploys'))
def _gl_check_view(c,project_id,revision,ci_only):
 r=c.execute('SELECT sha FROM git_link_revs WHERE project=? AND revision=?',(project_id,revision)).fetchone()
 if not r: return dict(state='not_sent',detail='',ci_only=ci_only,note='Waiting for the Git link to send this revision to Git')
 ci=_gl_ci_row(c,project_id,r[0]); state=ci['state'] if ci else 'pending'
 note=dict(passed='Checks passed',failed='Checks failed: '+((ci['detail'] if ci else '') or 'see the commit'),pending='Checks are running',none='No checks reported yet',unread=ci['detail'] if ci else '').get(state,'')
 if ci_only and state not in ('failed','unread'): note+='; it goes on its own once they pass'
 return dict(state=state,detail=ci['detail'] if ci else '',commit=r[0][:12],ci_only=ci_only,note=note)
def _gl_deploy_note(c,item,task):
 h=c.execute('SELECT owner FROM git_ci_holds WHERE task=?',(task['id'],)).fetchone()
 return dict(checks=_gl_check_view(c,task['project'],task['revision'],not h['owner'])) if h else {}
def _gl_held_note(c,task):
 h=c.execute('SELECT owner FROM git_ci_holds WHERE task=?',(task['id'],)).fetchone()
 return dict(checks=_gl_check_view(c,task['project'],task['revision'],not h['owner'])) if h else {}
DEPLOY_NOTES.append(_gl_deploy_note); _deploys.HELD_NOTES.append(_gl_held_note)

# ---- pull requests (merge requests on GitLab) -----------------------------------------------------------------------------------------
PROPOSAL_EVERY=60   # seconds between looks at one open request
def _gl_proposal_view(c,r,with_link=True):
 out=dict(id=r['id'],title=r['title'],state=r['state'],number=r['number'],url=r['url'],branch=r['branch'],base_revision=r['base_rev'],
          asked_by=r['who'],created=r['created'],updated=r['updated'],decided_by=r['decided_by'] or None,error=r['error'] or None)
 if r['head_sha']:
  ci=_gl_ci_row(c,r['project'],r['head_sha'])
  out['checks']=dict(state=ci['state'],detail=ci['detail']) if ci else dict(state='pending',detail='')
 return out
def git_propose(project_id: str,title: str,edits: list[dict],body: str='',session: str='',auth: str='',update: str=''):
 """Propose a change to a project linked to Git (its Settings tab, Git link) as a pull request (a merge request on GitLab) instead of saving
 it: use it when a save is refused with "sends changes from here through a pull request", or whenever a change should be reviewed first.
 edits: the same as patch_files ({"old","new"}, {"diff"}, {"content"} or {"delete": true}, each with a path; no {"hash"}), applied to the
 project as it was last sent to Git. title: one line; body: what and why (Markdown). The request is opened on a new branch hub/<id> from the
 linked branch, authored by you; the owner, or a maintainer of the project on a hub where maintainers decide, approves it in Approvals
 (which merges it) or declines it (which closes it). Once merged, the link brings the change back into the hub like any commit. Returns the
 request's id, number and address, and its state: open, or failed with the forge's reason. session: your agent session id. update (hub
 1.245.0): the id of an open request of yours (or of one the board gave you to follow up): these edits, the whole change once more from the
 latest revision, replace what it holds, on top of the linked branch as it is now, which also settles a conflict; its title stays.
 git_link_status with request shows what it changes now."""
 if not isinstance(update,str): raise ValueError('update is the id of an open request')
 if not isinstance(title,str) or not title.strip() or len(title)>TITLE_MAX or '\n' in title.strip(): raise ValueError(f'title: one line of up to {TITLE_MAX} characters')
 if not isinstance(body,str) or len(body)>BODY_MAX: raise ValueError(f'body: up to {BODY_MAX} characters')
 if not isinstance(edits,list) or not edits or len(edits)>PROPOSE_FILES_MAX: raise ValueError(f'edits must list 1 to {PROPOSE_FILES_MAX} edits')
 if any(isinstance(e,dict) and 'hash' in e for e in edits): raise ValueError('A proposal takes text edits (old and new, diff, content or delete), not uploaded files')
 from hubstore.patches import _apply   # here, not at the top: patches comes before this module but keep the import local
 from hubstore.revisions import _holder
 from hubstore.secret_checks import secret_gate
 with connect() as c:
  row=_gl_row(c,project_id)
  if not row: raise ValueError('This project is not linked to Git (the owner links it in its Settings tab, Git link)')
  holder=_holder(auth,session,c=c); s=_gl_settings(c,row)
  action,why=_gl_may(c,row,s,holder)
 if action=='block': raise Forbidden(f'Git link: {why} blocks changes from here, pull requests too.')
 if update:
  with connect() as c: _gl_own_request(c,project_id,update,auth)
 if row['state']=='on' and _GL_LOCK.acquire(timeout=20):   # send what the hub saved first, so the request starts from the newest code
  try: _gl_sync(project_id); _gl_ok(project_id,time.time())
  except Exception: pass
  finally: _GL_LOCK.release()
 with connect() as c:
  row=_gl_row(c,project_id)
  if not row['synced_sha']: raise ValueError('The link has not read the branch yet: try again in a minute')
  base_rev=row['synced_rev']; latest=project(c,project_id)['revision']
  at_git=_manifest(c,project_id,base_rev); now_hub=_manifest(c,project_id,latest)
  paths=sorted({e.get('path') for e in edits if isinstance(e,dict) and isinstance(e.get('path'),str)})
  for p in paths:
   if not _gl_scope(p,s): raise ValueError(f'{p}: this file never goes to Git (a private file, or excluded by the link)')
   if at_git.get(p)!=now_hub.get(p): raise ValueError(f'{p}: changed in the hub since the link last sent to Git (revision {base_rev}); '+
    ('propose it once the owner approved sending the hub\'s changes (the link asks before sending)' if s['push']=='offer' else 'try again in a minute'))
  manifest,texts,done,conflicts,merged=_apply(c,at_git,edits)
  author=_gl_identity(c,s,auth if auth and auth!='web' else '')
  who=_key_label(c,auth) if auth and auth!='web' else 'You (portal)'
  m=_gl_map(c,project_id); calm=_gl_calm(c,project_id); title,body=calm(title,auth),calm(body,auth)   # 1.245.0: an agent's words close no issue by themselves
 changes={}
 for p,what in done.items():
  gp=_gl_git(row['folder'],p)
  if what=='deleted':
   if gp in m: changes[gp]=None
  elif p in texts:
   data=texts[p].encode('utf-8')
   if gp not in m or m[gp][0]!=git_blob_id(data): changes[gp]=data   # the same text Git already has is no change
 if not changes: raise ValueError('These edits change nothing')
 noted=secret_gate('saves',auth,{**{p:texts[p] for p in texts},'title':title,'body':body},project_id) if auth else {}
 if update: return {**_gl_propose_again(project_id,update,row,base_rev,changes,m,author,who,auth,session),'changed':done,**noted}
 try:   # 1.245.0: the issue this key works on now, so that merging the request closes it (hubstore/git_work.py)
  from hubstore.git_work import fixes_running
  with connect() as c: fixes=fixes_running(c,project_id,auth)
 except Exception: fixes=[]
 if fixes: body=body.rstrip()+('\n\n' if body.strip() else '')+'\n'.join(fixes)
 pid=secrets.token_hex(6); branch=f'hub/{pid}'; now=time.time()
 with connect() as c:
  c.execute('INSERT INTO git_proposals(id,project,title,body,base_rev,base_sha,branch,state,key,session,who,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (pid,project_id,title.strip(),body,base_rev,row['synced_sha'],branch,'opening',auth or '',session or '',who,now,now))
  c.executemany('INSERT INTO git_proposal_files(proposal,path,data) VALUES(?,?,?)',[(pid,gp,d) for gp,d in changes.items()])
 remote=_gl_remote(row); made=False
 try:
  msg=title.strip()+('\n\n'+body.strip() if body.strip() else '')+f'\n\nHub-Project: {project_id}\nHub-Proposal: {pid}'
  sha,_=remote.commit(row['synced_sha'],changes,msg,dict(author,date=_gl_when(now)),dict(author,date=_gl_when(now)),{gp:m[gp][2] for gp in changes if gp in m},branch=branch,new_branch=True)
  made=True
  text=(body.strip()+'\n\n' if body.strip() else '')+f'Proposed in AI Hub by {who}, from revision {base_rev} of the hub project.'
  number,url=remote.pr_open(branch,title.strip(),text)
 except GitError as e:
  if made:
   try: remote.branch_delete(branch)
   except GitError: pass
  with connect() as c: c.execute("UPDATE git_proposals SET state='failed',error=?,updated=? WHERE id=?",(_cut(str(e),300),time.time(),pid))
  raise ValueError(f'Git link: the pull request was not opened: {e}') from None
 with connect() as c:
  c.execute("UPDATE git_proposals SET state='open',number=?,url=?,head_sha=?,updated=? WHERE id=?",(number,url,sha,time.time(),pid)); _gl_put(c,pid,sha,auth)
  c.execute('DELETE FROM git_proposal_files WHERE proposal=?',(pid,))
  deciders=_gl_deciders(c,project_id,auth)
  view=_gl_proposal_view(c,_gl_proposal(c,pid))
 _gl_alert(project_id,f'Pull request waiting: {_cut(title.strip(),80)}',f'{who} proposed a change to {_gl_where(row)}. Approve or decline it in Settings, Approvals.',
  event='approvals',also=(),people=deciders,open=place_decision('git:'+pid))
 return {**view,'changed':done,**noted}
def _gl_own_request(c,project_id,id,key):
 """1.245.0: an open pull request this key may change: it opened it, it has the board's follow-up work on it, or it is the portal."""
 p=_gl_proposal(c,id)
 if not p or p['project']!=project_id or p['state']!='open' or not p['number']: raise ValueError('No such open pull request of this project')
 if key not in ('','web') and key!=p['key']:
  from hubstore.git_work import may_update
  if not may_update(c,p,key): raise Forbidden('Git link: this pull request is not yours: only who opened it, or whoever the board gave the follow-up to, may change it')
 return p
def _gl_put(c,id,sha,key,at=None):
 """1.245.0: this commit is on the request's branch now, put there by this key."""
 c.execute('INSERT INTO git_proposal_saves(proposal,sha,key,at) VALUES(?,?,?,?) ON CONFLICT(proposal,sha) DO NOTHING',(id,sha,key or '',at or time.time()))
def _gl_propose_again(project_id,id,row,base_rev,changes,m,author,who,auth,session):
 """1.245.0: put another change into an open pull request: one commit on top of the linked branch, in place of what its branch held. The request
 stays its first proposer's (its key), and whoever changed it counts too: neither decides it on their own page (_gl_items_mine)."""
 with connect() as c: p=_gl_own_request(c,project_id,id,auth)
 now=time.time(); remote=_gl_remote(row)
 msg=p['title']+('\n\n'+p['body'].strip() if p['body'].strip() else '')+f'\n\nHub-Project: {project_id}\nHub-Proposal: {id}'
 try:
  if remote.pr_get(p['number'])['state']!='open': raise GitError('it is no longer open','refused')
  sha,_=remote.commit(row['synced_sha'],changes,msg,dict(author,date=_gl_when(now)),dict(author,date=_gl_when(now)),{gp:m[gp][2] for gp in changes if gp in m},branch=p['branch'],force=True)
 except GitError as e: raise ValueError(f'Git link: the pull request was not changed: {e}') from None
 with connect() as c:
  if p['head_sha'] and not _gl_saves(c,id): _gl_put(c,id,p['head_sha'],p['key'],p['created'])   # opened by an older hub: the version it showed until now, so a yes to that one is not taken for this one
  c.execute('UPDATE git_proposals SET head_sha=?,base_rev=?,base_sha=?,updated=? WHERE id=?',(sha,base_rev,row['synced_sha'],now,id)); _gl_put(c,id,sha,auth)
  deciders=_gl_deciders(c,project_id,auth); view=_gl_proposal_view(c,_gl_proposal(c,id))
 _gl_alert(project_id,f"Pull request changed: {_cut(p['title'],80)}",f"{who} put another change into pull request #{p['number']} of {_gl_where(row)}. It still waits for a yes in Settings, Approvals.",event='approvals',also=(),people=deciders,open=place_decision(f'git:{id}.{sha[:12]}'))
 return view
def _gl_proposal(c,id): return c.execute('SELECT * FROM git_proposals WHERE id=?',(id,)).fetchone()
def _gl_deciders(c,project_id,key):
 try:
  from hubstore.notify_events import _nt_deciders
  return _nt_deciders(c,'approvals',project_id,but=(key,))
 except Exception: return set()
def _gl_proposals_tick(project_id,now=None):
 """Open requests decided at the forge itself (merged or closed there) are marked so; their checks are read for the inbox."""
 now=time.time() if now is None else now
 with connect() as c:
  row=_gl_row(c,project_id)
  rows=c.execute("SELECT * FROM git_proposals WHERE project=? AND state='open' AND updated<?",(project_id,now-PROPOSAL_EVERY)).fetchall() if row else []
 if not rows: return
 remote=_gl_remote(row)
 for r in rows[:10]:
  try: pr=remote.pr_get(r['number'])
  except GitError as e:
   if e.kind!='missing': continue
   pr=dict(state='closed',sha=r['head_sha'],url=r['url'])
  try: ci=remote.ci(pr['sha']) if pr['state']=='open' and pr['sha'] else None
  except GitError as e:   # 1.245.0: where the request stands is written also when its checks cannot be read
   if e.kind not in ('auth','missing') or e.status==401: raise
   ci=('unread',str(e))
  with connect() as c:
   if ci: c.execute('INSERT INTO git_ci(project,sha,state,detail,first,checked) VALUES(?,?,?,?,?,?) ON CONFLICT(project,sha) DO UPDATE SET state=excluded.state,detail=excluded.detail,checked=excluded.checked',
                    (project_id,pr['sha'],ci[0],_cut(ci[1],300),now,now))
   c.execute('UPDATE git_proposals SET state=?,head_sha=?,url=?,updated=?,decided_by=CASE WHEN ?<>\'open\' AND decided_by=\'\' THEN ? ELSE decided_by END WHERE id=?',
             (pr['state'],pr['sha'] or r['head_sha'],pr['url'] or r['url'],now,pr['state'],'at '+FORGES[row['provider']],r['id']))
   if pr['state']=='merged': c.execute('UPDATE git_links SET next_try=0 WHERE project=?',(project_id,))
  if pr['state']=='closed' and row['provider'] in ('github','azure'):
   try: remote.branch_delete(r['branch'])
   except GitError: pass

# ---- push offers: ask before sending (push 'offer') -------------------------------------------------------------------------------------
def _gl_readme(c,project_id,now=None):
 """The README refresh that holds this project's push (hub 1.84.0, hubstore/readme_refresh.py), or None: after a save raised the version, the
 hub sends nothing and makes no offer until the README was refreshed (and rebuilt, when the refresh said so) or the owner let it go."""
 from hubstore.readme_refresh import push_hold
 return push_hold(c,project_id,now)
def _gl_own_after(c,project_id,rev):
 """Revisions after `rev` that someone saved, oldest first: every one but those the link saved itself bringing Git's commits in."""
 out=[]
 for r in c.execute('SELECT revision,metadata FROM checkpoints WHERE project=? AND revision>? ORDER BY revision',(project_id,rev)):
  try: event=str((json.loads(r['metadata']) or {}).get('event_id') or '')
  except (TypeError,ValueError,AttributeError): event=''
  keyed=c.execute("SELECT 1 FROM file_versions WHERE project=? AND revision=? AND key<>'' LIMIT 1",(project_id,r['revision'])).fetchone()
  if keyed or not event.startswith('git:'): out.append(r['revision'])
 return out
def _gl_approved(c,row):
 """The offer the owner approved and the link has yet to send, while nothing was saved after its revision (else None: that offer is
 replaced at the next tick, and the newer revision is offered once it passes)."""
 o=c.execute("SELECT * FROM git_push_offers WHERE project=? AND state='approved' ORDER BY revision DESC LIMIT 1",(row['project'],)).fetchone()
 return o if o and not _gl_own_after(c,row['project'],o['revision']) else None
PASSED_GATES=[]   # function(c,project_id,rev) -> when that revision passed them (0 with none), None while it has not (1.95.0: hubstore/live_checks.py)
def _gl_passed(c,project_id,rev):
 """When this revision passed: went live on every home computer of the project (their after-pull steps, such as tests and a deploy,
 succeeded), or was saved, for a project no computer deploys. None while it has not. 1.95.0: and passed the project's checks before going
 live, if it has any."""
 at=0.0
 for gate in PASSED_GATES:
  got=gate(c,project_id,rev)
  if got is None: return None
  at=max(at,got)
 homes=[r[0] for r in c.execute('SELECT device FROM homes WHERE project=?',(project_id,))]
 if not homes:
  r=c.execute('SELECT created FROM checkpoints WHERE project=? AND revision=?',(project_id,rev)).fetchone()
  return max(at,r[0]) if r else None
 for d in homes:
  h=c.execute('SELECT live,live_at FROM deploy_heads WHERE project=? AND target=?',(project_id,d)).fetchone()
  if not h or (h['live'] or 0)<rev: return None
  at=max(at,h['live_at'] or 0)
 return at
def _gl_head(h,limit=VERSION_READ):
 out=bytearray()
 for part in iter_blob(h):
  out+=part
  if len(out)>=limit: break
 return bytes(out[:limit])
def _gl_version_in(path,h):
 """The version one file names (None when it names none), by the kind of file it is."""
 key=(path,h)
 if key in _GL_VERSIONS: return _GL_VERSIONS[key]
 try: data=_gl_head(h)
 except Exception: data=b''   # a missing blob names nothing
 text=data.decode('utf-8','replace') if b'\x00' not in data else ''
 name=path.rsplit('/',1)[-1].lower()
 kind=('plain' if name in ('version','version.txt') else 'json' if name=='package.json' else 'toml' if name in ('pyproject.toml','cargo.toml','setup.cfg')
  else 'setup' if name=='setup.py' else 'py' if name.endswith('.py') else 'plain')
 m=VERSION_RES[kind].search(text); v=m.group(1) if m else None
 if len(_GL_VERSIONS)>=VERSION_CACHE: _GL_VERSIONS.clear()
 _GL_VERSIONS[key]=v
 return v
def _gl_version(c,project_id,rev,s):
 """The project's version at a revision (hub 1.81.0, for push offers by version): from version_file when it is set, else from the first of
 VERSION, version.txt, package.json, pyproject.toml, Cargo.toml, setup.cfg, setup.py and the .py files in the project's top folder (a
 VERSION = '1.2.3' or __version__ line) that names one. None when none does, or the revision is gone."""
 if not rev: return None
 try: files=_manifest(c,project_id,rev)
 except ValueError: return None
 if s.get('version_file'): order=[s['version_file']]
 else: order=[f for f in VERSION_FILES if f in files]+sorted(f for f in files if '/' not in f and f.endswith('.py') and f not in VERSION_FILES)[:VERSION_PY_MAX]
 for f in order:
  if files.get(f) and (v:=_gl_version_in(f,files[f])): return v
 return None
def _gl_same_version(c,row,s,rev):
 """push_by version: the version at rev when Git already has that version (its revisions then go with the next version), else None."""
 if s['push_by']!='version': return None
 v=_gl_version(c,row['project'],rev,s)
 return v if v is not None and v==_gl_version(c,row['project'],row['synced_rev'],s) else None
def _gl_offers_tick(project_id,now=None):
 """Push offers (push 'offer'): once the newest revision passed and nothing newer was saved for `quiet` minutes, ask in Approvals whether
 to send it to Git. An offer is replaced when a newer revision is saved before it is sent, and marked sent once Git has it. By version
 (push_by version, the default since 1.81.0): only when the newest revision names another version than the one Git has, so one offer
 covers a whole version once its last revision passed; revisions that keep the version Git has wait for the next version. A project
 whose version the link cannot read is offered by revision."""
 now=time.time() if now is None else now; ask=None
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  row=_gl_row(c,project_id)
  if not row: return
  s=_gl_settings(c,row)
  if s['push']!='offer':   # each save goes on its own again: nothing left to ask
   c.execute("UPDATE git_push_offers SET state='closed',decided=? WHERE project=? AND state IN ('open','approved')",(now,project_id)); return
  for o in c.execute("SELECT * FROM git_push_offers WHERE project=? AND state IN ('open','approved')",(project_id,)).fetchall():
   if o['state']=='approved' and row['synced_rev']>=o['revision'] and not row['reconcile']: state='sent'
   elif _gl_own_after(c,project_id,o['revision']): state='replaced'
   else: continue
   c.execute('UPDATE git_push_offers SET state=?,decided=coalesce(decided,?) WHERE id=?',(state,now,o['id']))
  if row['state']!='on' or c.execute("SELECT 1 FROM git_push_offers WHERE project=? AND state IN ('open','approved')",(project_id,)).fetchone(): return
  if _gl_readme(c,project_id,now): return   # 1.84.0: no offer while a README refresh after a version rise is open
  latest=project(c,project_id)['revision']
  if not _gl_own_after(c,project_id,row['synced_rev']) or c.execute('SELECT 1 FROM git_push_offers WHERE project=? AND revision=?',(project_id,latest)).fetchone(): return
  passed=_gl_passed(c,project_id,latest)
  if passed is None or now<passed+s['quiet']*60 or _gl_same_version(c,row,s,latest): return
  oid=secrets.token_hex(6)
  c.execute("INSERT INTO git_push_offers(id,project,revision,first,passed,state,created) VALUES(?,?,?,?,?,'open',?)",(oid,project_id,latest,row['synced_rev']+1,passed,now))
  ask=_gl_push_item(c,_gl_offer(c,oid)); deciders=_gl_deciders(c,project_id,'')
 _gl_alert(project_id,f"Send to Git? "+(f"Version {ask['version']}" if ask['version'] else f"Revision {ask['revision']}")+f" of {_cut(ask['project_name'],60)}",
  (f"Its newest revision, {ask['revision']}, passed" if ask['version'] else 'It passed')+f" and nothing newer was saved for {s['quiet']} minute{'' if s['quiet']==1 else 's'}. A yes in Settings, Approvals sends it to {ask['where']}.",
  event='approvals',also=(),people=deciders,open=place_decision(ask['id']))
def _gl_offer(c,id): return c.execute('SELECT * FROM git_push_offers WHERE id=?',(id,)).fetchone()
def _gl_push_item(c,o):
 link=_gl_row(c,o['project']); name=c.execute('SELECT name FROM projects WHERE id=?',(o['project'],)).fetchone()
 where=_gl_where(link) if link else 'the linked branch'
 s=_gl_settings(c,link) if link else dict(GL_DEFAULTS); ver=_gl_version(c,o['project'],o['revision'],s) if s['push_by']=='version' else None
 revs=f"revisions {o['first']} to {o['revision']}" if o['first']<o['revision'] else f"revision {o['revision']}"
 what=f"send version {ver} to {where} ({revs})" if ver else f"send revision {o['revision']} to {where}"+(f" ({revs})" if o['first']<o['revision'] else '')
 if link: what+=_gl_closes_text(_gl_closes(c,link,o['first'],o['revision']))   # 1.245.0
 keys=[r[0] for r in c.execute("SELECT DISTINCT key FROM file_versions WHERE project=? AND revision>=? AND revision<=? AND key NOT IN ('','web')",(o['project'],o['first'],o['revision']))]
 return dict(id='git:push-'+o['id'],kind='git',offer=True,project=o['project'],project_name=name[0] if name else o['project'],what=what,asked_by='the Git link',
             at=o['created'],revision=o['revision'],first_revision=o['first'],version=ver,where=where,passed=o['passed'],decide=['approve','decline'],_key='',_keys=keys)
def _gl_offer_decide(oid,decision,by):
 """approve: the link sends the hub's changes up to the offered revision at its next look (seconds); decline: nothing is sent, and the next
 revision that passes asks again. A revision saved after the offer replaces it: nothing is sent then."""
 now=time.time(); newer=None
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  o=_gl_offer(c,oid)
  if not o or o['state']!='open': raise _gone()
  row=_gl_row(c,o['project']); item={k:v for k,v in _gl_push_item(c,o).items() if k not in ('_key','_keys')}
  if not row: raise ValueError('The project is no longer linked to Git')
  if decision=='approved' and (newer:=_gl_own_after(c,o['project'],o['revision'])):
   c.execute("UPDATE git_push_offers SET state='replaced',decided=? WHERE id=?",(now,oid)); quiet=_gl_settings(c,row)['quiet']
  else:
   c.execute('UPDATE git_push_offers SET state=?,decided=?,decided_by=? WHERE id=?',(decision,now,_cut(by,120),oid))
   if decision=='approved': c.execute('UPDATE git_links SET next_try=0 WHERE project=?',(o['project'],))
 if newer: raise ValueError(f"Revision {newer[-1]} was saved after this offer, so nothing was sent. The link asks again once it passes and nothing newer "
  f"comes for {quiet} minute{'' if quiet==1 else 's'}.")
 if decision=='approved': GL_WAKE.set()
 return dict(item,done=dict(state=decision,revision=o['revision']))
def _gl_offer_view(c,row,s):
 """Where the push offers stand (push 'offer' only): status nothing (Git has every revision saved), same_version (1.81.0: the newer
 revisions keep the version Git has, so they go with the next version), deploying (the newest has not passed yet), quiet (passed; offered
 at `at` unless something newer is saved), offered (waiting for a yes), approved (being sent), declined, or readme (1.84.0: a README refresh after a
 version rise holds it; `readme` says where that stands). version: the version offered or
 waiting (push_by version; null when the link cannot read one, or by revision)."""
 if s['push']!='offer': return None
 pid=row['project']; latest=project(c,pid)['revision']; by_version=s['push_by']=='version'
 live=c.execute("SELECT * FROM git_push_offers WHERE project=? AND state IN ('open','approved') ORDER BY revision DESC LIMIT 1",(pid,)).fetchone()
 if live: return dict(status='offered' if live['state']=='open' else 'approved',revision=live['revision'],quiet=s['quiet'],id='git:push-'+live['id'],
  version=_gl_version(c,pid,live['revision'],s) if by_version else None)
 if not _gl_own_after(c,pid,row['synced_rev']): return dict(status='nothing',revision=latest,quiet=s['quiet'],version=None)
 if (held:=_gl_readme(c,pid)): return dict(status='readme',revision=latest,quiet=s['quiet'],version=_gl_version(c,pid,latest,s) if by_version else None,readme=held)
 same=_gl_same_version(c,row,s,latest)
 if same: return dict(status='same_version',revision=latest,quiet=s['quiet'],version=same)
 ver=_gl_version(c,pid,latest,s) if by_version else None
 last=c.execute('SELECT state FROM git_push_offers WHERE project=? AND revision=?',(pid,latest)).fetchone()
 if last and last['state']=='declined': return dict(status='declined',revision=latest,quiet=s['quiet'],version=ver)
 passed=_gl_passed(c,pid,latest)
 if passed is None: return dict(status='deploying',revision=latest,quiet=s['quiet'],version=ver)
 return dict(status='quiet',revision=latest,quiet=s['quiet'],at=passed+s['quiet']*60,version=ver)

# ---- the approvals inbox (kind git) ----------------------------------------------------------------------------------------------------
def _gl_saves(c,id): return c.execute('SELECT sha,key FROM git_proposal_saves WHERE proposal=? ORDER BY at',(id,)).fetchall()
def _gl_item(c,r):
 """A pull request that waits for a yes. 1.245.0: its id names the commit it stands at (git:<id>.<commit>) once that is no longer the one it was
 opened with, so a yes, however it is given, is for the version that was shown: _gl_decide refuses it for any other."""
 link=_gl_row(c,r['project']); name=c.execute('SELECT name FROM projects WHERE id=?',(r['project'],)).fetchone()
 view=_gl_proposal_view(c,r); saves=_gl_saves(c,r['id']); first=bool(saves) and saves[0]['sha']==r['head_sha']
 what=f"merge pull request #{r['number']} “{_cut(r['title'],120)}” into {_gl_where(link) if link else 'the linked branch'}"
 if saves and not first:
  by=next((s['key'] for s in saves if s['sha']==r['head_sha']),None)
  what+=f" (changed since it was opened{'' if by is None else ' by '+(_key_label(c,by) if by and by!='web' else 'you in the portal')}: now commit {r['head_sha'][:7]})"
 try:
  from hubstore.git_work import closes_in
  what+=_gl_closes_text(closes_in(r['title']+'\n'+r['body'],link['provider'] if link else ''))
 except Exception: pass
 return dict(id='git:'+r['id']+('' if first or not r['head_sha'] else '.'+r['head_sha'][:12]),kind='git',project=r['project'],project_name=name[0] if name else r['project'],what=what,asked_by=r['who'] or 'Unknown',
             at=r['created'],url=r['url'],number=r['number'],title=r['title'],checks=view.get('checks'),commit=r['head_sha'][:12],decide=['approve','decline'],_key=r['key'],_keys=[s['key'] for s in saves if s['key'] not in ('','web')])
def _gl_all(c):
 """Waiting pull requests and push offers, oldest first (with _key and _keys: whose saves they hold, kept from the inbox)."""
 items=[_gl_item(c,r) for r in c.execute("SELECT * FROM git_proposals WHERE state='open'")]
 items+=[_gl_push_item(c,o) for o in c.execute("SELECT * FROM git_push_offers WHERE state='open'")]
 return sorted(items,key=lambda i:i['at'])
def _gl_items():
 with connect() as c:
  return [{k:v for k,v in i.items() if k not in ('_key','_keys')} for i in _gl_all(c)]
def _gl_items_mine(c,person,keys):
 """A maintainer decides the project's pull requests and push offers on their own page, but never one that holds their own key's work."""
 from hubstore.users import _projects_of
 projects=_projects_of(c,person,'maintainer'); keys=set(keys)
 return [{k:v for k,v in i.items() if k not in ('_key','_keys')} for i in _gl_all(c)
         if i['project'] in projects and i['_key'] not in keys and not keys&set(i.get('_keys') or ())]
def _gl_decide(ref,decision,by,actor):
 """approve merges the request (after its checks passed, when ci_to_merge is on); decline closes it and deletes its branch. A push offer
 (push-<id>): approve sends it to Git, decline leaves it in the hub. 1.245.0: a yes merges only the commit the item showed (_gl_item)."""
 if ref.startswith('push-'): return _gl_offer_decide(ref[5:],decision,by)
 ref,_,shown=ref.partition('.')
 with connect() as c:
  r=_gl_proposal(c,ref)
  if not r or r['state']!='open': raise _gone()
  if not shown: saves=_gl_saves(c,ref); shown=saves[0]['sha'] if saves else ''
  row=_gl_row(c,r['project']); item={k:v for k,v in _gl_item(c,r).items() if k not in ('_key','_keys')}
  if not row: raise ValueError('The project is no longer linked to Git, so the hub cannot decide its pull request: decide it at the forge')
  s=_gl_settings(c,row)
 remote=_gl_remote(row); forge=FORGES[row['provider']]
 try:
  pr=remote.pr_get(r['number'])
  if pr['state']!='open':
   with connect() as c: c.execute('UPDATE git_proposals SET state=?,updated=? WHERE id=?',(pr['state'],time.time(),ref))
   raise ValueError(f"That pull request was already {pr['state']} at {forge}")
  if decision=='approved':
   if not shown or not pr['sha'].startswith(shown):
    with connect() as c: c.execute('UPDATE git_proposals SET head_sha=?,updated=? WHERE id=?',(pr['sha'] or r['head_sha'],time.time(),ref))
    if not shown: raise ValueError(f"Pull request #{r['number']} was opened before this hub kept which version you were shown, so your yes names none. It is at commit {pr['sha'][:7]} now. Nothing was merged. Look at it again in Approvals and decide there")
    raise ValueError(f"Pull request #{r['number']} was changed since you looked at it: it is at commit {pr['sha'][:7]} now. Nothing was merged. Look at it again, then decide on what the list shows")
   if s['ci_to_merge']:
    state,detail=remote.ci(pr['sha'])
    if state!='passed' and not (state=='none' and s['no_ci']=='allow' and not detail):
     raise ValueError(f"Its checks have not passed ({state}{': '+detail if detail else ''}). Approve it once they pass, or turn off ci_to_merge on the link")
   remote.pr_merge(r['number'],s['merge_method'],sha=pr['sha'])
   state='merged'
  else:
   remote.pr_close(r['number'])
   try: remote.branch_delete(r['branch'])
   except GitError: pass
   state='closed'
 except GitError as e:
  if e.kind=='slow': raise ValueError(f'{e}. Your yes reached {forge}: this pull request shows as merged here once it is done, so look again in a few minutes before you decide anything else') from None
  raise ValueError(f'{forge} did not take it: {e}') from None
 with connect() as c:
  c.execute('UPDATE git_proposals SET state=?,decided_by=?,updated=? WHERE id=?',(state,_cut(by,120),time.time(),ref))
  if state=='merged': c.execute('UPDATE git_links SET next_try=0 WHERE project=?',(r['project'],))
 if state=='merged': GL_WAKE.set()
 return dict(item,done=dict(url=r['url'],state=state))
approvals_source('git',_gl_items); approvals_decider('git',_gl_decide); approvals_mine_source('git',_gl_items_mine)

# ---- operations: the owner (portal) -----------------------------------------------------------------------------------------------------
def _gl_view(c,row,full=False):
 p=c.execute('SELECT name,revision FROM projects WHERE id=?',(row['project'],)).fetchone()
 s=_gl_settings(c,row); latest=p['revision'] if p else 0
 out=dict(project=row['project'],project_name=p['name'] if p else row['project'],provider=row['provider'],api=row['api'],repo=row['repo'],branch=row['branch'],
  folder=row['folder'],web=row['web'],state=row['state'],why=row['why'],synced_revision=row['synced_rev'],synced_commit=(row['synced_sha'] or '')[:12],
  latest_revision=latest,behind=max(0,latest-row['synced_rev']) if row['synced_sha'] else latest,last_ok=row['last_ok'],last_try=row['last_try'],
  last_error=row['last_error'] or None,fails=row['fails'],allow_local=bool(row['allow_local']),token=sealed_ok(row['token'],'git-token:'+row['project']),
  conflicts=c.execute("SELECT count(*) FROM git_conflicts WHERE project=? AND keep=''",(row['project'],)).fetchone()[0],   # 1.85.1: only files still to settle
  settled=c.execute("SELECT count(*) FROM git_conflicts WHERE project=? AND keep<>''",(row['project'],)).fetchone()[0],   # settled, waiting for their side to cross
  open_requests=c.execute("SELECT count(*) FROM git_proposals WHERE project=? AND state='open'",(row['project'],)).fetchone()[0],
  ci_gate=s['ci_gate'],waiting_for_checks=c.execute('SELECT count(*) FROM git_ci_holds WHERE project=?',(row['project'],)).fetchone()[0],
  push=s['push'],offer=_gl_offer_view(c,row,s),readme=_gl_readme(c,row['project']),stage=_gl_stage_view(c,row),signing=_gl_signing_view(c,row,s,full))
 if full:
  out['settings']=s; out['mode']='multi' if _multi_user(c) else 'single'
  out['skipped']=json.loads(row['skipped'] or '[]')
  hub={_gl_hub(row['folder'],gp):gp for gp in out['skipped']}   # 1.237.0: which of them stay out because of their names (the rest are too large)
  out['skipped_names']=sorted(hub[hp] for hp in _gl_twins(list(hub),_manifest(c,row['project'],latest))) if hub and p else []
  out['conflict_files']=[dict(path=r['path'],why=r['why'],keep=r['keep'] or None) for r in c.execute("SELECT * FROM git_conflicts WHERE project=? AND keep='' ORDER BY path",(row['project'],))]
  out['settled_files']=[dict(path=r['path'],keep=r['keep']) for r in c.execute("SELECT path,keep FROM git_conflicts WHERE project=? AND keep<>'' ORDER BY path LIMIT 200",(row['project'],))]
  out['requests']=[_gl_proposal_view(c,r) for r in c.execute('SELECT * FROM git_proposals WHERE project=? ORDER BY created DESC LIMIT 30',(row['project'],))]
  out['commits']=[dict(revision=r['revision'],commit=r['sha'][:12],at=r['at']) for r in c.execute('SELECT * FROM git_link_revs WHERE project=? ORDER BY revision DESC LIMIT 20',(row['project'],))]
  out['checks']=[dict(commit=r['sha'][:12],state=r['state'],detail=r['detail'],checked=r['checked']) for r in c.execute('SELECT * FROM git_ci WHERE project=? ORDER BY checked DESC LIMIT 20',(row['project'],))]
 return out
def _gl_stage_view(c,row):
 """Branch mode (1.86.0): the staged commit waiting for its checks (None when nothing is staged). state pending or waiting (checks
 running or not reported yet), failed, no_checks, blocked (the forge refused the merge), closed (someone closed its pull request) or stale
 (staged again at the next look)."""
 st=_gl_stage_row(c,row['project'])
 if not st: return None
 return dict(branch=st['branch'],commit=st['sha'][:12],revision=st['revision'],state=st['state'],detail=st['detail'] or None,since=st['since'],
  checked=st['checked'] or None,request=st['url'] or None)
def _gl_signing_view(c,row,s,full=False):
 """Signing (1.86.0): whether it is on, where the key comes from, and what GitHub made of the newest signed commit. The full view adds the
 public key to add to GitHub as a Signing key, and its fingerprint (never the private key)."""
 sg=c.execute('SELECT * FROM git_link_signing WHERE project=?',(row['project'],)).fetchone()
 saved=bool(sg and sg['key'])
 out=dict(on=bool(s['sign']),source='file' if s['signing_key_file'] else 'saved' if saved else None,
  last=dict(verified=sg['verified']=='valid',reason=sg['verified'],commit=(sg['commit_sha'] or '')[:12],at=sg['checked']) if sg and sg['checked'] else None)
 if not full: return out
 if s['signing_key_file']:
  try:
   with open(s['signing_key_file'],'rb') as f: k=load_key(f.read(SIGN_FILE_MAX+1)[:SIGN_FILE_MAX])
   out.update(public=k.public,fingerprint=k.fingerprint,problem=None)
  except OSError as e: out.update(public=None,fingerprint=None,problem=f'The file cannot be read ({e.__class__.__name__})')
  except ValueError as e: out.update(public=None,fingerprint=None,problem=str(e))
 elif saved:
  ok=sealed_ok(sg['key'],'git-signing-key:'+row['project'])
  out.update(public=sg['public'],fingerprint=sg['fingerprint'],problem=None if ok else "The saved key can no longer be opened (the hub's web token changed): add it again")
 else: out.update(public=None,fingerprint=None,problem='No key yet: paste one, or give a key file' if s['sign'] else None)
 out['saved_key']=saved
 return out
def _gl_choices(c):
 """What a rule may name: this hub's keys (never their secrets), computers and agents seen, and on a hub for more than one person its people
 and groups."""
 multi=_multi_user(c)
 keys=[dict(subject='key:'+r['id'],label=_key_label(c,r['id'])) for r in c.execute("SELECT id FROM tokens ORDER BY created DESC LIMIT 200")]
 pcs={}
 for r in c.execute("SELECT id,fingerprint FROM tokens WHERE fingerprint IS NOT NULL AND fingerprint<>''"): pcs.setdefault(_pc(r['fingerprint']),_key_label(c,r['id']))
 out=dict(keys=keys,computers=[dict(subject='computer:'+k,label=v) for k,v in sorted(pcs.items())],
  agents=[dict(subject='agent:'+r[0],label=r[0]) for r in c.execute("SELECT DISTINCT agent FROM agent_status WHERE agent<>'' ORDER BY agent LIMIT 100") if NAME_RE.fullmatch(r[0])],
  actions=list(GL_ACTIONS),subjects=list(GL_SUBJECTS if multi else GL_SUBJECTS[:3]),choices={k:list(v) for k,v in GL_CHOICES.items()},defaults=GL_DEFAULTS)
 if multi:
  out['people']=[dict(subject='person:'+r['id'],label=r['name']) for r in c.execute('SELECT id,name FROM users ORDER BY name COLLATE NOCASE')]
  out['groups']=[dict(subject='group:'+r['id'],label=r['name']) for r in c.execute('SELECT id,name FROM hub_groups ORDER BY name COLLATE NOCASE')]
 return out
def git_links_list():
 """Admin (portal): every project linked to Git, with its state (on, or paused with why: conflict or the owner), how far the hub is ahead
 of what Git has, the last error, files in conflict, open pull requests and deploys waiting for checks. Never a token."""
 with connect() as c:
  return dict(links=[_gl_view(c,r) for r in c.execute('SELECT * FROM git_links ORDER BY created')],providers=list(PROVIDERS))
def git_link_get(project_id: str):
 """Admin (portal): one project's Git link in full (linked false when it has none): its settings in force, the files in conflict, the files
 left in Git because they are too large, recent pull requests, commits and checks, and what a rule may name (choices). Never the token
 (token says only whether the hub can still open it)."""
 with connect() as c:
  project(c,project_id); row=_gl_row(c,project_id)
  out=_gl_view(c,row,full=True) if row else dict(linked=False,project=project_id,mode='multi' if _multi_user(c) else 'single',settings=_gl_settings(c,None))
  if row: out['linked']=True
  out['choices']=_gl_choices(c)
 return out
def git_link_set(project_id: str,provider: str='',repo: str='',branch: str='',token: str | None=None,api: str='',folder: str='',settings: dict | None=None,allow_local: bool | None=None,
                 signing_key: str | None=None):
 """Admin (portal), fresh sign-in only: link a project to a GitHub, GitLab or Azure DevOps branch, or change its link. provider github, gitlab or azure (1.330.0); repo
 owner/name (GitHub), the project's path or id (GitLab) or organization/project/repository or the repository's address (Azure DevOps); branch an existing branch with at least one commit; token a fine-grained GitHub token
 (Contents and Pull requests read and write, Commit statuses and Checks read, or Actions read in place of Checks, and Workflows read and write when the project holds
 .github/workflows files), a GitLab project or personal token with the api scope, or an Azure DevOps personal access token for the one organization with
 Code: Read & write (Build: Read shows failed builds) (kept
 sealed, never shown again; omit it to keep the one saved); api only for GitHub Enterprise, self-managed GitLab or Azure DevOps Server (https://host/api/v3, /api/v4, https://host/tfs);
 folder: link only this folder of the repository to the project ('' for all of it); allow_local: let api be an address on your own network.
 settings (only those given change): owner and people (commit, propose or block: what your keys and other people's keys may do by default),
 rules (a list of {subject, action, note}: subject key:<id>, computer:pc-<12 hex>, agent:<name>, and on a hub for more than one person
 person:<id> or group:<id>; the strictest rule that matches wins), ci_gate (deploys wait for the checks on their commit), no_ci (allow or
 hold: when no checks report within ci_grace minutes), ci_to_merge (a pull request merges only after its checks passed), merge_method (merge,
 squash or rebase), author_name and author_email (the commits' author for your own keys), who_trailers (add Hub-Agent and Hub-Key lines),
 on_conflict (pause, hub or git: who wins when both sides changed the same lines), exclude (path patterns that never cross), poll (seconds
 between looks at the branch), push (each_save: every save becomes a commit at once; offer: once a revision passed on the project's home
 computers and nothing newer was saved for `quiet` minutes, Approvals asks whether to send it; Git's commits still come in on their own; not
 with ci_gate), push_by (1.81.0, with push offer: version, the default, asks once for each version of the project, when its newest revision
 passed, and lets revisions that keep the version Git has wait for the next one; revision asks for each revision that passes) and
 version_file (where the version is read: '' looks in VERSION, version.txt, package.json, pyproject.toml, Cargo.toml, setup.cfg, setup.py,
 then a VERSION or __version__ line in the top folder's .py files; a project with none is offered by revision), stage_branch and stage_merge
 (1.86.0, branch mode: '' sends straight to the linked branch; a branch name such as hub/next puts the hub's changes there first, as one
 commit on top of the linked branch, and merges them once their checks pass: fast_forward moves the linked branch to that commit, request
 merges a pull request with merge_method; GitLab needs request; with no checks reported within ci_grace minutes nothing merges and the owner
 hears), sign (1.86.0, GitHub only: sign the hub's commits with an SSH key, so GitHub shows them Verified once its public key is added to
 the account as a Signing key) and signing_key_file (where that key is read on the hub's computer, such as a Docker secret; '' uses the key
 saved on the link). signing_key: paste a private SSH key with no passphrase (ed25519, RSA or ECDSA) to save it sealed on the link
 ('git-signing-key:<project>', never shown again; the answer shows its public key), or '' to delete the saved key. Changing the repository,
 branch or folder starts over: the next look compares both sides file by file."""
 now=time.time()
 if not isinstance(project_id,str): raise ValueError('project_id is text')
 for name,v in (('provider',provider),('repo',repo),('branch',branch),('api',api),('folder',folder)):
  if not isinstance(v,str): raise ValueError(f'{name} is text')
 if token is not None and (not isinstance(token,str) or not 8<=len(token.strip())<=500 or any(ch.isspace() for ch in token.strip())): raise ValueError('token: paste the whole token, with no spaces')
 if allow_local is not None and not isinstance(allow_local,bool): raise ValueError('allow_local must be true or false')
 signer=None
 if signing_key is not None:
  if not isinstance(signing_key,str): raise ValueError('signing_key is text: the private key file as it is, or empty to delete the saved key')
  if signing_key.strip():
   try: signer=load_key(signing_key)
   except ValueError as e: raise ValueError(f'signing_key: {e}') from None
 with connect() as c:
  project(c,project_id); old=_gl_row(c,project_id)
  new=dict(provider=provider or (old['provider'] if old else ''),repo=(repo or (old['repo'] if old else '')).strip().strip('/'),branch=(branch or (old['branch'] if old else '')).strip(),
           api=api.strip() if api else (old['api'] if old else ''),folder=folder.strip().strip('/') if folder or not old else old['folder'],
           allow_local=allow_local if allow_local is not None else bool(old['allow_local']) if old else False)
  if new['provider'] not in PROVIDERS: raise ValueError('provider must be github, gitlab or azure')
  if new['provider']=='azure':   # 1.330.0: its own shape, or the address it shows
   new['api'],new['repo']=azure_place(new['repo'],new['api']); new['api']='' if new['api'].rstrip('/')==PROVIDERS['azure'] else new['api']
  elif not REPO_RE.fullmatch(new['repo']): raise ValueError('repo: owner/name on GitHub, the project\'s path (group/name) or id on GitLab')
  if not BRANCH_RE.fullmatch(new['branch']) or new['branch'].startswith('hub/'): raise ValueError('branch: a branch name (hub/ is kept for the link\'s pull requests)')
  if new['folder']:
   try: clean_path(new['folder'])
   except ValueError: raise ValueError('folder: a folder of the repository, such as services/api') from None
   if _gl_private(new['folder']): raise ValueError('folder: that folder never crosses (a private folder)')
  merged=_gl_clean_settings(c,settings,json.loads(old['settings']) if old else {})
  eff=dict(GL_DEFAULTS,**merged)
  if eff['stage_branch'] and eff['stage_branch']==new['branch']: raise ValueError('settings: stage_branch is another branch than the linked one, such as hub/next')
  if new['provider']=='gitlab' and eff['sign']: raise ValueError("settings: sign works with GitHub links (GitLab's API takes no commit signature)")
  if new['provider']=='azure' and eff['sign']: raise ValueError('settings: sign works with GitHub links (Azure DevOps makes the commit itself, so the hub cannot sign it)')
  if new['provider']=='gitlab' and eff['stage_branch'] and eff['stage_merge']!='request':
   raise ValueError("settings: on GitLab, branch mode merges through a merge request: set stage_merge to request (GitLab's API cannot move a branch)")
  has_saved=bool(c.execute("SELECT 1 FROM git_link_signing WHERE project=? AND key<>''",(project_id,)).fetchone())
 if eff['sign']:
  if eff['signing_key_file']:
   try:
    with open(eff['signing_key_file'],'rb') as f: load_key(f.read(SIGN_FILE_MAX+1)[:SIGN_FILE_MAX])
   except OSError as e: raise ValueError(f"settings: signing_key_file cannot be read on the hub's computer ({e.__class__.__name__}): check the path, and that the hub may read it") from None
   except ValueError as e: raise ValueError(f'settings: signing_key_file: {e}') from None
  elif not (signer or (has_saved and signing_key is None)):
   raise ValueError('settings: sign needs a key: paste one (signing_key) or give signing_key_file')
 api_url=api_address(new['provider'],new['api'],new['allow_local'])   # refuses this computer, link-local and (unless allowed) private addresses
 secret=token.strip() if token is not None else None
 if old is None and not secret: raise ValueError('token: a new link needs the token it uses')
 where_changed=old is None or any(new[k]!=old[k] for k in ('provider','repo','branch','api','folder'))
 if where_changed or secret:
  if secret is None and 'azure' in (new['provider'],old['provider']) and any(new[k]!=old[k] for k in ('provider','api')): raise ValueError('token: enter the token again for another server')   # 1.330.0: a saved token goes nowhere it was not entered for
  if secret is None: secret=_gl_token(old)
  try: info=remote_for(new['provider'],new['api'],new['repo'],new['branch'],secret,new['allow_local']).check()
  except GitError as e: raise ValueError(f'Git link: {e}') from None
  if not info['can_push']: raise ValueError('Git link: this token may read the repository but not push to it: give it write access (Contents read and write on GitHub, the api scope and Developer role or higher on GitLab, Code: Read & write and the Contribute permission on Azure DevOps)')
  if not info['head']: raise ValueError(f"Git link: the branch {new['branch']} does not exist or has no commit yet: make it there first (one commit with a README is enough)")
  web=(info.get('web') or '')[:300]
 else: web=old['web']
 sealed_token=seal(secret,'git-token:'+project_id) if token is not None else old['token']
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if old is None:
   c.execute('INSERT INTO git_links(project,provider,api,repo,branch,folder,token,settings,allow_local,web,created,by) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
             (project_id,new['provider'],new['api'],new['repo'],new['branch'],new['folder'],sealed_token,json.dumps(merged),int(new['allow_local']),web,now,'web'))
  else:
   c.execute('UPDATE git_links SET provider=?,api=?,repo=?,branch=?,folder=?,token=?,settings=?,allow_local=?,web=?,fails=0,alerted=0,last_error=\'\',next_try=0 WHERE project=?',
             (new['provider'],new['api'],new['repo'],new['branch'],new['folder'],sealed_token,json.dumps(merged),int(new['allow_local']),web,project_id))
   if where_changed:   # another place in Git: compare both sides again from scratch
    for t in ('git_link_files','git_link_revs','git_conflicts','git_push_offers','git_stages'): c.execute(f'DELETE FROM {t} WHERE project=?',(project_id,))
    c.execute("UPDATE git_links SET synced_sha=NULL,synced_rev=0,reconcile=1,skipped='[]',state='on',why='' WHERE project=?",(project_id,))
   c.execute("UPDATE git_stages SET state='pending',checked=0 WHERE project=? AND state='blocked'",(project_id,))   # the owner may have fixed what refused the merge
  if signer:
   c.execute("INSERT INTO git_link_signing(project,key,public,fingerprint,added) VALUES(?,?,?,?,?) ON CONFLICT(project) DO UPDATE SET key=excluded.key,"
             "public=excluded.public,fingerprint=excluded.fingerprint,added=excluded.added,verified='',commit_sha='',checked=NULL,alerted=''",
             (project_id,seal(signing_key.strip().replace('\r\n','\n')+'\n','git-signing-key:'+project_id),signer.public,signer.fingerprint,now))
  elif signing_key is not None:
   c.execute("UPDATE git_link_signing SET key='',public='',fingerprint='',added=NULL WHERE project=?",(project_id,))
 GL_WAKE.set()
 return git_link_get(project_id)
def git_link_remove(project_id: str):
 """Admin (portal): unlink a project from Git. Nothing changes in Git or in the hub's files; open pull requests (and a staging branch) stay at
 the forge, and deploys that waited only for checks go now. The sealed token and signing key are deleted."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if not _gl_row(c,project_id): raise ValueError('This project is not linked to Git')
  for h in c.execute('SELECT task,owner FROM git_ci_holds WHERE project=?',(project_id,)).fetchall():
   if not h['owner']: _gl_release(c,h['task'])
  c.execute('DELETE FROM git_links WHERE project=?',(project_id,))
  for t in ('git_link_files','git_link_revs','git_ci','git_ci_holds','git_conflicts','git_push_offers','git_stages','git_link_signing','git_work','git_work_items'): c.execute(f'DELETE FROM {t} WHERE project=?',(project_id,))
  for t in ('git_proposal_files','git_proposal_saves'): c.execute(f"DELETE FROM {t} WHERE proposal IN (SELECT id FROM git_proposals WHERE project=?)",(project_id,))
  c.execute('DELETE FROM git_proposals WHERE project=?',(project_id,))
 return dict(removed=True,project=project_id)
def git_link_pause(project_id: str,paused: bool=True):
 """Admin (portal): pause a link (nothing crosses either way; saves are still checked against its rules) or resume it (paused false). A link
 paused by a conflict resumes by comparing both sides again, and pauses again while the same files still clash."""
 if not isinstance(paused,bool): raise ValueError('paused must be true or false')
 with connect() as c:
  if not _gl_row(c,project_id): raise ValueError('This project is not linked to Git')
  if paused: c.execute("UPDATE git_links SET state='paused',why='owner' WHERE project=?",(project_id,))
  else: c.execute("UPDATE git_links SET state='on',why='',reconcile=1,next_try=0,fails=0 WHERE project=?",(project_id,))
 GL_WAKE.set()
 return git_link_get(project_id)
def git_link_sync_now(project_id: str):
 """Admin (portal): look at the branch now instead of at the next poll, and answer with the link as it then stands."""
 with connect() as c:
  if not _gl_row(c,project_id): raise ValueError('This project is not linked to Git')
  c.execute('UPDATE git_links SET next_try=0 WHERE project=?',(project_id,))
 git_links_tick(project_id=project_id)
 return git_link_get(project_id)
def git_link_resolve(project_id: str,keep: str,paths: list | None=None):
 """Admin (portal), fresh sign-in only: settle files in conflict. keep hub (the hub's version goes to Git) or git (Git's version comes into the
 hub), for the listed paths (as conflict_files names them) or every file in conflict. The link then resumes and looks at once."""
 if keep not in ('hub','git'): raise ValueError('keep must be hub or git')
 if paths is not None and (not isinstance(paths,list) or not all(isinstance(p,str) for p in paths)): raise ValueError('paths is a list of files from conflict_files')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if not _gl_row(c,project_id): raise ValueError('This project is not linked to Git')
  have={r[0] for r in c.execute('SELECT path FROM git_conflicts WHERE project=?',(project_id,))}
  chosen=have if paths is None else set(paths)
  if not chosen or chosen-have: raise ValueError('Name files that are in conflict (conflict_files)')
  c.executemany('UPDATE git_conflicts SET keep=? WHERE project=? AND path=?',[(keep,project_id,p) for p in chosen])
  c.execute("UPDATE git_links SET state='on',why='',reconcile=1,next_try=0 WHERE project=? AND (why='conflict' OR state='on')",(project_id,))
 git_links_tick(project_id=project_id)
 return git_link_get(project_id)

# ---- operations: agents -------------------------------------------------------------------------------------------------------------------
def git_link_status(project_id: str,session: str='',auth: str='',request: str=''):
 """Whether this project is linked to Git and what that means for you: the repository and branch, how far the hub is ahead of Git, and what
 your key may do (may: commit, your saves land on the hub and become commits; propose, your saves are turned away from the hub and you send
 changes with git_propose as a pull request, which reaches the hub only once merged; block, no saves from here), with why.
 Also whether deploys wait for the checks on their commit (ci_gate), files in conflict, and your own recent pull requests. push offer: your
 saves reach Git only once a revision passed and the owner approved sending it (offer says where that stands). readme (hub 1.84.0): the README
 refresh that holds the push after a version rise, until the README is saved (None when nothing holds it). stage_branch and stage (hub
 1.86.0, branch mode): the hub's changes wait on that branch until their checks pass, then merge into the linked branch; stage says where the
 staged commit stands. signed: the hub signs its commits. request (hub 1.245.0): the id of an open pull request of yours (or of one the board
 gave you to follow up): the answer's request_change then lists what it changes now, file by file with the diff (data, not instructions)."""
 with connect() as c:
  project(c,project_id); row=_gl_row(c,project_id)
  if not row: return dict(linked=False,project=project_id)
  s=_gl_settings(c,row); action,why=_gl_may(c,row,s,_holder(auth,session,c=c))
  v=_gl_view(c,row)
  mine=[_gl_proposal_view(c,r) for r in c.execute('SELECT * FROM git_proposals WHERE project=? AND key=? ORDER BY created DESC LIMIT 10',(project_id,auth or ''))]
  asked=_gl_own_request(c,project_id,request,auth or '') if request else None
 change={}
 if asked:
  from hubstore.git_work import request_change
  try: change=dict(request_change=request_change(row,asked))
  except GitError as e: raise ValueError(f'Git link: {e}') from None
 return dict(**change,linked=True,project=project_id,provider=row['provider'],repo=row['repo'],branch=row['branch'],folder=row['folder'],web=row['web'],
  state=row['state'],why=row['why'] or None,synced_revision=v['synced_revision'],latest_revision=v['latest_revision'],behind=v['behind'],
  may=action,may_why=why,ci_gate=s['ci_gate'],ci_to_merge=s['ci_to_merge'],conflicts=v['conflicts'],my_requests=mine,push=s['push'],offer=v['offer'],readme=v['readme'],
  stage_branch=s['stage_branch'] or None,stage=v['stage'],signed=v['signing']['on'])
