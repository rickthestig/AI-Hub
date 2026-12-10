"""Secret checks on every save, memory, scratchpad post and handoff (hub 1.41.0; docs/design.md, "Secret checks").

Agents paste keys into files, memories and prompts. hubstore/redact.py already strips them from task output and deploy logs; this module looks
for the same known key formats (redact.KNOWN_FORMATS) wherever the hub stores what a key sends, and warns or refuses by the owner's setting:
- saves: every way of saving goes through revisions._commit, so one save check (hubstore/save_hooks.py) covers checkpoint, patch_files,
  restore_revision and the sync client. Only what a save adds counts: secrets in the text files it adds or changes, less those the files it
  changed or removed already held (a move, a rename or an edit next to an old key is not flagged again). Binary files, files stored in parts,
  files over SC_FILE_MAX and paths matching skip_paths are not read; a save reads at most SC_SAVE_MAX of text.
- memories (memory_save), the scratchpad (scratchpad_post) and handoffs (handoff notes, quick task prompts and replies, routine prompts).
Besides the known formats it finds bearer tokens, passwords in URLs and, with `guesses` on, name=value settings whose name says password,
secret, token or key and whose value looks like one. A line that holds aihub:allow-secret, pragma: allowlist secret or gitleaks:allow is skipped
while `markers` is on.

Settings (meta 'secret_checks'; the owner's, in Settings > Security > Secret checks): mode off, warn (the default) or refuse; each area may use
its own; a project may have its own mode (the project's Settings tab; it wins over the hub's for every area in that project); on a multi-user
hub, `people` holds other people's keys to at least warn or refuse. The portal and the hub itself are warned, never refused, like locks.
A finding names its kind, where it is (file or field) and its line; the value itself is never stored, returned or logged. A refusal raises
SecretRefused, a ValueError whose message starts "Secret:", so nothing is saved; hubweb/audit_web.py records warnings and refusals in the audit
trail, with what was found. Nothing new is a column: one new table and a meta row, so a rollback is safe."""
import fnmatch, json, math, re, time
from collections import Counter
from hubstore.db import connect
from hubstore.holders import _person_of
from hubstore.lookups import _multi_user, project
from hubstore.redact import KNOWN_FORMATS, MARK
from hubstore.save_hooks import Refused, register_check

SC_MODES=('off','warn','refuse')
SC_AREAS=('saves','memories','scratchpad','handoffs')
SC_CHOICES=dict(mode=SC_MODES,**{a:('same',)+SC_MODES for a in SC_AREAS},guesses=('on','off'),markers=('on','off'),people=('same','warn','refuse'))
SC_MULTI_ONLY=('people',)   # a one-person hub neither shows nor applies it, and refuses to save it
SC_DEFAULTS=dict(mode='warn',saves='same',memories='same',scratchpad='same',handoffs='same',guesses='on',markers='on',people='same')
SC_SKIP_MAX=50; SC_SKIP_LEN=200   # skip_paths: at most this many patterns of at most this many characters
SC_FILE_MAX=1<<20; SC_SAVE_MAX=8<<20   # text read per file, and per save (new and old text together)
SC_SHOWN=20   # findings listed in one answer; the count says how many there were
MARKERS=('aihub:allow-secret','pragma: allowlist secret','gitleaks:allow')
_RANK={'off':0,'warn':1,'refuse':2}
with connect() as c:
 c.execute('CREATE TABLE IF NOT EXISTS secret_check_projects(project TEXT PRIMARY KEY,mode TEXT NOT NULL,since REAL NOT NULL)')

class SecretRefused(Refused):
 """Nothing was stored because it holds what looks like a secret and the setting says refuse. details: {"secrets": [...]}, no values."""

# ---- finding secrets in text (pure) ---------------------------------------------------------------------------------------------------
_PLACEHOLDER=re.compile(r'(?i)example|sample|placeholder|change[-_ ]?(?:me|it)|your[-_ ]|dummy|fake|redacted|xxxx|\*\*\*|\.\.\.|todo|tbd|insert[-_ ]|replace[-_ ]|not[-_ ]?a[-_ ]?real')
_HEADER=re.compile(r'(?i)\b(?:authorization|proxy-authorization)["\']?\s*[:=]\s*["\']?(?:bearer|basic|token|digest)\s+([A-Za-z0-9._~+/=-]{16,})')
_BEARER=re.compile(r'(?i)\bbearer\s+([A-Za-z0-9._~+/=-]{20,})')
_URL=re.compile(r'(?i)\b[a-z][a-z0-9+.-]*://([^/\s:@"\'<>]+):([^/\s@"\'<>]+)@[A-Za-z0-9.[\]-]')
_URL_PLACEHOLDERS={'password','pass','passwd','pwd','secret','changeme','token','user','username','x','xxx','****','***','pw'}
# name = value, name: value, name => value, "name": "value", name is value (prose). The name is tested word by word in _secret_name.
_ASSIGN=re.compile(r'''(?<![A-Za-z0-9_.-])(["']?)([A-Za-z_][A-Za-z0-9_.-]{0,80})\1[ \t]*(?::=|=>|:|=|[ \t]is(?=[ \t]))[ \t]*'''
 r'''(?:[rRbBuU]{0,2}(["'`])([^\s"'`]{8,300})\3|([^\s"'`,;)}\]<>|]{8,300}))''')
_NAME_WORDS={'password','passwd','pwd','passphrase','secret','token','apikey','credential','credentials','secretkey','privatekey','accesskey','authkey','clientsecret'}
_NAME_PAIRS={('api','key'),('access','key'),('private','key'),('auth','key'),('master','key'),('signing','key'),('encryption','key')}
_NOT_SECRET={'url','uri','endpoint','path','file','filename','name','type','id','ids','hint','length','len','count','limit','field','label','header',
 'prefix','suffix','policy','pattern','regex','env','var','ttl','expiry','expires','expiration','seconds','minutes','hours','days','mode','setting',
 'settings','kind','format','style','column','table','help','text','words','required','min','max','enabled','set','store','manager','page','link',
 'host','port','user','username','email','domain','region','bucket','scope','scopes','audience','issuer','algorithm','alg','method','version',
 'provider','cache','dir','folder','location','key','keys','list','map','command','cmd','script','source','sources','arg','args','param','params',
 'option','options','flag','flags','reset','rotation','strength','check','checks','error','message','prompt','input','placeholder','visible','shown',
 'autocomplete','autofill'}
_CONFIG=('.env','.ini','.cfg','.conf','.config','.properties','.toml','.yaml','.yml','.tfvars','.npmrc','.pypirc','.netrc','.sh','.bash','.zsh',
 '.ps1','.bat','.cmd','.txt','.md','.rst','.json5')   # unquoted values count here; in code only quoted ones do
def _words(name):
 return [w.lower() for w in re.findall(r'[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+',name)]
def _secret_name(name):
 words=_words(name)
 if not words or words[-1] in _NOT_SECRET and not (len(words)>1 and (words[-2],words[-1]) in _NAME_PAIRS): return False
 return any(w in _NAME_WORDS for w in words) or any(p in _NAME_PAIRS for p in zip(words,words[1:]))
def _entropy(s):
 n=len(s); return -sum(k/n*math.log2(k/n) for k in Counter(s).values()) if n else 0.0
def _random_enough(value,least=3.0):
 return len(set(value))>=6 and _entropy(value)>=least and not _PLACEHOLDER.search(value)
def _guess_value(v):
 """Whether a name=value setting's value looks like a real password or key rather than code, a reference, a placeholder or a word."""
 if v[0] in '$%{<@&*\\/#~.' or v[-1] in '-_/:.' or v.startswith(('http://','https://')) or any(x in v for x in ('${','{{','}}','%(','(',')','[',']','<','>')): return False
 if re.fullmatch(r'[A-Z][A-Z0-9_]*',v) and '_' in v: return False   # the name of an environment variable
 if re.fullmatch(r'[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+',v): return False   # an attribute: settings.SECRET_KEY
 if v.lower() in ('true','false','none','null','undefined','required','optional') or _PLACEHOLDER.search(v): return False
 classes=sum(bool(re.search(p,v)) for p in ('[a-z]','[A-Z]','[0-9]','[^A-Za-z0-9]')); e=_entropy(v)
 return (classes>=3 and len(v)>=8 and e>=2.5) or (classes>=2 and len(v)>=12 and e>=3.0) or (len(v)>=20 and e>=3.5)
def _config_like(path):
 base=path.rsplit('/',1)[-1].lower()
 return base.startswith('.env') or base.endswith(_CONFIG) or base in ('dockerfile','containerfile','procfile','makefile','credentials','config')
def _declared_re(names):
 alts='|'.join(sorted({re.escape(n) for n in names},key=len,reverse=True))
 return re.compile(r'''(?<![A-Za-z0-9_])(?:export[ \t]+)?(?:'''+alts+r''')(?![A-Za-z0-9_])["']?[ \t]*(?::=|=>|:|=)[ \t]*'''
  r'''(?:[rRbBuU]{0,2}(["'`])([^\s"'`]{6,300})\1|([^\s"'`,;)}\]<>|]{6,300}))''')
def find(text,prose=True,guesses=True,markers=True,names=()):
 """[(kind, line, guess, value)] for the secrets in `text`, in order. prose: unquoted name=value settings count (memories, posts, prompts,
 config files); otherwise only quoted values do (code). names: the secret names the project or the hub lists (hubstore/project_secrets.py,
 1.99.0): a value set for one of them counts whatever the other settings say, since the hub never holds those values. The value is for the
 caller's own comparison only: never store or return it."""
 if not isinstance(text,str) or not text: return []
 out=[]; seen=set()
 def add(kind,start,value,guess=False):
  if (start,kind) in seen: return
  ls=text.rfind('\n',0,start)+1; le=text.find('\n',start); le=len(text) if le<0 else le
  if markers and any(m in text[ls:le].lower() for m in MARKERS): return
  seen.add((start,kind)); out.append((kind,text.count('\n',0,start)+1,guess,value,start))
 for kind,needles,pattern in KNOWN_FORMATS:
  if not any(n in text for n in needles): continue
  for m in pattern.finditer(text):
   v=m.group(0)
   if kind=='private key':
    body=re.sub(r'-----[^-]*-----|\s','',v)
    if len(body)<64 or _entropy(body)<4.0: continue
   elif not _random_enough(v,2.5 if kind in ('AWS access key',) else 3.0): continue
   add(kind,m.start(),v)
 low=text.lower()
 if 'authorization' in low or 'bearer' in low:
  for pattern in (_HEADER,_BEARER):
   for m in pattern.finditer(text):
    v=m.group(1)
    if _random_enough(v) and not any(o[4]<=m.start(1)<o[4]+len(o[3]) for o in out): add('bearer token',m.start(1),v)
 if '://' in text and '@' in text:
  for m in _URL.finditer(text):
   user,pw=m.group(1),m.group(2)
   if pw.lower() in _URL_PLACEHOLDERS or pw==user or pw[0] in '$%{<*' or _PLACEHOLDER.search(pw) or len(pw)<4: continue
   add('password in a URL',m.start(2),pw)
 if guesses and any(w in low for w in ('pass','pwd','secret','token','key','credential')):
  for m in _ASSIGN.finditer(text):
   quoted=m.group(4) is not None; v=m.group(4) if quoted else m.group(5)
   if not quoted and not prose: continue
   if not _secret_name(m.group(2)) or not _guess_value(v): continue
   start=m.start(4) if quoted else m.start(5)
   if any(o[4]<=start<o[4]+max(len(o[3]),1) or start<=o[4]<start+len(v) for o in out): continue   # already found as a known format
   add('password or key setting',start,v,guess=True)
 if names and any(n in text for n in names):
  for m in _declared_re(names).finditer(text):
   v=m.group(2) if m.group(2) is not None else m.group(3); start=m.start(2) if m.group(2) is not None else m.start(3)
   if not _guess_value(v) or any(o[4]<=start<o[4]+max(len(o[3]),1) or start<=o[4]<start+len(v) for o in out): continue
   name=re.match(r'(?:export[ \t]+)?([A-Z_][A-Z0-9_]*)',m.group(0)).group(1)
   add(f'value of the listed secret {name}',start,v)
 out.sort(key=lambda o:o[4])
 return [o[:4] for o in out]

def _declared(c,project_id=''):
 """The secret names the project and the hub list (hubstore/project_secrets.py, 1.99.0); () before that table exists."""
 try: return tuple(r[0] for r in c.execute("SELECT DISTINCT name FROM secret_names WHERE scope='' OR scope=?",(project_id or '',)))
 except Exception: return ()

# ---- settings -----------------------------------------------------------------------------------------------------------------------
def _saved(c):
 r=c.execute("SELECT value FROM meta WHERE key='secret_checks'").fetchone()
 try: got=json.loads(r[0]) if r else {}
 except ValueError: got={}
 return got if isinstance(got,dict) else {}
def _skip_ok(v): return isinstance(v,list) and len(v)<=SC_SKIP_MAX and all(isinstance(p,str) and 0<len(p.strip())<=SC_SKIP_LEN for p in v)
def _values(c):
 """The settings in force: the defaults overlaid with what the owner saved (people only on a multi-user hub)."""
 saved=_saved(c); out=dict(SC_DEFAULTS,skip_paths=[])
 out.update({k:v for k,v in saved.items() if k in SC_CHOICES and v in SC_CHOICES[k]})
 if isinstance(saved.get('skip_paths'),list) and _skip_ok(saved['skip_paths']): out['skip_paths']=[p.strip() for p in saved['skip_paths']]
 if not _multi_user(c): out['people']='same'
 return out
def _project_modes(c):
 return {r['project']:r['mode'] for r in c.execute('SELECT project,mode FROM secret_check_projects') if r['mode'] in SC_MODES}
def secret_check_settings():
 """The hub's secret checks: what saves, memories, scratchpad posts and handoffs are checked for, and what happens when a possible secret is
 found. mode: off, warn (the default: it is stored and the answer's warnings and `secrets` say what was found and where) or refuse (nothing is
 stored). saves, memories, scratchpad, handoffs: same (follow mode) or that area's own mode. guesses: on (also name=value settings whose name
 says password, secret, token or key and whose value looks like one) or off (known key formats, bearer tokens and passwords in URLs only).
 markers: on (a line holding aihub:allow-secret, pragma: allowlist secret or gitleaks:allow is skipped) or off. skip_paths: file patterns never
 read (* matches any characters, including /). projects: projects with their own mode, which wins for that project. Multi-user hubs only:
 people same, warn or refuse (other people's keys meet at least that). The portal and the hub itself are only ever warned. Any key may read
 these, so an agent knows what its saves will meet."""
 with connect() as c:
  multi=_multi_user(c); saved=_saved(c)
  projects=[dict(project=r['project'],name=r['name'] or r['project'],mode=r['mode']) for r in
   c.execute('SELECT s.project,s.mode,p.name FROM secret_check_projects s LEFT JOIN projects p ON p.id=s.project ORDER BY p.name,s.project')]
  return dict(settings=_values(c),choices={k:list(v) for k,v in SC_CHOICES.items() if multi or k not in SC_MULTI_ONLY},areas=list(SC_AREAS),
   multi_only=list(SC_MULTI_ONLY),own=sorted(k for k in saved if (k in SC_CHOICES or k=='skip_paths') and (multi or k not in SC_MULTI_ONLY)),
   projects=projects,markers=list(MARKERS),limits=dict(file_bytes=SC_FILE_MAX,save_bytes=SC_SAVE_MAX,skip_paths=SC_SKIP_MAX))
def secret_check_settings_set(settings: dict):
 """Admin (portal): change some secret check settings, e.g. {"mode": "refuse"}, {"memories": "warn"}, {"guesses": "off"} or
 {"skip_paths": ["tests/fixtures/*"]}. Settings not named keep their value; null goes back to the default."""
 if not isinstance(settings,dict) or not settings: raise ValueError('Name at least one setting to change')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); saved=_saved(c); multi=_multi_user(c)
  for k,v in settings.items():
   if k=='skip_paths':
    if v is None or v==[]: saved.pop(k,None); continue
    if not _skip_ok(v): raise ValueError(f'skip_paths is a list of at most {SC_SKIP_MAX} file patterns of at most {SC_SKIP_LEN} characters')
    saved[k]=list(dict.fromkeys(p.strip() for p in v)); continue
   if k not in SC_CHOICES: raise ValueError(f'Unknown secret check setting: {k}')
   if v is None: saved.pop(k,None); continue
   if v not in SC_CHOICES[k]: raise ValueError(f"{k} must be one of: {', '.join(SC_CHOICES[k])}")
   if k in SC_MULTI_ONLY and not multi: raise ValueError(f'{k} is a multi-user setting: switch the hub to multi-user first (Settings, Teamwork, Hub mode)')
   saved[k]=v
  if saved: c.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('secret_checks',?)",(json.dumps(saved,sort_keys=True),))
  else: c.execute("DELETE FROM meta WHERE key='secret_checks'")
 return secret_check_settings()
def secret_check_project_set(project_id: str,mode: str=''):
 """Admin (portal): give a project its own secret check mode (off, warn or refuse), which wins over the hub's for every area in that project;
 '' goes back to the hub's settings."""
 if mode not in ('',)+SC_MODES: raise ValueError('mode is off, warn, refuse, or empty to follow the hub')
 with connect() as c:
  project(c,project_id)
  if mode: c.execute('INSERT OR REPLACE INTO secret_check_projects(project,mode,since) VALUES(?,?,?)',(project_id,mode,time.time()))
  else: c.execute('DELETE FROM secret_check_projects WHERE project=?',(project_id,))
  return _project_view(c,project_id)
def secret_check_project_get(project_id: str):
 """Admin (portal): a project's own secret check mode (own: empty when it follows the hub), the hub's mode for saves (hub) and the mode an
 agent's saves to it meet now (saves)."""
 with connect() as c: return _project_view(c,project_id)
def _project_view(c,project_id):
 project(c,project_id); values=_values(c)
 r=c.execute('SELECT mode FROM secret_check_projects WHERE project=?',(project_id,)).fetchone()
 return dict(own=r['mode'] if r and r['mode'] in SC_MODES else '',saves=_mode(c,values,'saves',project_id,'agent'),hub=_area_mode(values,'saves'))
def _sc_rule(c,project_id):
 """For project_rule (hubstore/access.py): the secret check mode a key's saves to this project meet."""
 return {'secret_checks':_mode(c,_values(c),'saves',project_id,'agent')}

def _area_mode(values,area):
 m=values.get(area,'same'); return values['mode'] if m=='same' else m
def _mode(c,values,area,project_id,key):
 """What happens to a possible secret from `key` in `area` (of `project_id`, if any): off, warn or refuse. The portal ('web') and the hub
 itself ('') are warned at most; 'agent' stands for any owner's key (project_rule)."""
 m=_area_mode(values,area)
 if project_id:
  r=c.execute('SELECT mode FROM secret_check_projects WHERE project=?',(project_id,)).fetchone()
  if r and r['mode'] in SC_MODES: m=r['mode']
 if key in ('','web'): return 'warn' if m=='refuse' else m
 people=values.get('people','same')
 if people!='same' and key!='agent' and _person_of(c,key)[0] is not None and _RANK[people]>_RANK[m]: m=people
 return m

# ---- what a finding looks like to the caller ----------------------------------------------------------------------------------------
def _place(f): return (f.get('path') or f.get('field') or '')+(f" line {f['line']}" if f.get('line') else '')
def _listed(found):
 shown='; '.join(f"{_place(f)} ({f['kind']})" for f in found[:5])
 return shown+(f' and {len(found)-5} more' if len(found)>5 else '')
def _what(area):
 return {'saves':'This save adds','memories':'This memory holds','scratchpad':'This post holds','handoffs':'This handoff holds'}[area]
def _answer(area,mode,found):
 """(warnings, secrets) for a warned finding, or raise SecretRefused."""
 n=len(found); shown=[dict(f,area=area) for f in found[:SC_SHOWN]]
 what=f"{_what(area)} {n} possible secret{'' if n==1 else 's'}: {_listed(found)}"
 how=('Keep keys in a file the hub does not store (.env, *.key and *.pem are never synced) or in a password manager'
      +('' if area!='saves' else ', or move them out of the files you save')+'. If one is not a secret, add aihub:allow-secret to its line'
      +(' or a skip pattern in Settings, Security, Secret checks' if area=='saves' else '')+'.')
 if mode=='refuse':
  raise SecretRefused(f'Secret: nothing {"saved" if area in ("saves","memories") else "posted" if area=="scratchpad" else "sent"}. {what}. '
   f'The hub refuses possible secrets here (the owner\'s setting). {how}',dict(secrets=shown,count=n,area=area))
 return [f'{what}. It was stored, but the hub\'s secret checks warn about it. {how}'],shown

# ---- checking text: memories, the scratchpad, handoffs --------------------------------------------------------------------------------
def secret_gate(area,key,fields,project_id='',redact_refused=False):
 """Check the text `fields` ({"name": text}) a key sends to `area`. Returns {} when nothing was found or checks are off, else {"warnings":
 [...], "secrets": [...]} to add to the answer. When the mode is refuse it raises SecretRefused, unless redact_refused: then the answer
 also carries "text" ({field: text with each value replaced by [redacted]}) for the caller to store instead (a handoff's reply, whose work is
 already done). Callers run it before their own transaction."""
 if area not in SC_AREAS: raise ValueError(f'Unknown area {area}')
 with connect() as c:
  values=_values(c); mode=_mode(c,values,area,project_id if isinstance(project_id,str) else '',key or '')
  names=_declared(c,project_id if isinstance(project_id,str) else '')
 if mode=='off': return {}
 found=[]; spans={}
 for name,text in fields.items():
  if not isinstance(text,str) or not text: continue
  for kind,line,guess,value in find(text[:SC_FILE_MAX],prose=True,guesses=values['guesses']=='on',markers=values['markers']=='on',names=names):
   found.append(dict(field=name,line=line,kind=kind,**({'guess':True} if guess else {}))); spans.setdefault(name,set()).add(value)
 if not found: return {}
 if mode=='refuse' and redact_refused:
  texts={}
  for name,vals in spans.items():
   t=fields[name]
   for v in sorted(vals,key=len,reverse=True): t=t.replace(v,MARK)
   texts[name]=t
  n=len(found)
  return dict(warnings=[f"{_what(area)} {n} possible secret{'' if n==1 else 's'} ({_listed(found)}): {'it was' if n==1 else 'they were'} replaced by {MARK} before it was stored (the owner's setting)."],
   secrets=[dict(f,area=area,redacted=True) for f in found[:SC_SHOWN]],text=texts)
 warnings,shown=_answer(area,mode,found)
 return dict(warnings=warnings,secrets=shown)
def with_secrets(out,gate):
 """An operation's answer with a gate's warnings and secrets added (warnings joins an existing list)."""
 if not gate: return out
 out=dict(out); out['warnings']=list(out.get('warnings') or [])+gate['warnings']; out['secrets']=list(out.get('secrets') or [])+gate['secrets']
 return out

# ---- the save check (hubstore/save_hooks.py) ------------------------------------------------------------------------------------------
def _skipped(path,patterns):
 return any(fnmatch.fnmatchcase(path,p) or (p.endswith('/') and path.startswith(p)) for p in patterns)
def _blob_text(c,h,budget):
 """A stored file's text, or None when it is binary, stored in parts, over SC_FILE_MAX or past the save's budget ([bytes left])."""
 if not h: return None
 row=c.execute('SELECT length(data) FROM blobs WHERE hash=?',(h,)).fetchone()
 if not row or row[0] is None or row[0]>SC_FILE_MAX or row[0]>budget[0]: return None
 data=bytes(c.execute('SELECT data FROM blobs WHERE hash=?',(h,)).fetchone()[0])
 if b'\x00' in data: return None
 try: text=data.decode('utf-8')
 except UnicodeDecodeError: return None
 budget[0]-=len(data); return text
@register_check
def _check(c,project_id,base,new,holder,settings):
 """Before a save: possible secrets in what it adds. Warn or refuse, by the secret check settings; the hub's own saves are not checked."""
 key=(holder or {}).get('key','')
 if not key: return []
 values=_values(c); mode=_mode(c,values,'saves',project_id,key)
 if mode=='off': return []
 skip=values['skip_paths']; guesses=values['guesses']=='on'; markers=values['markers']=='on'; names=_declared(c,project_id)
 added=sorted(p for p,h in new.items() if base.get(p)!=h and not _skipped(p,skip))
 if not added: return []
 budget=[SC_SAVE_MAX]; found=[]
 for path in added:
  text=_blob_text(c,new[path],budget)
  if text is None: continue
  hits=find(text,prose=_config_like(path),guesses=guesses,markers=markers,names=names)
  if hits: found.append((path,hits))
 if not found: return []
 # What the files this save changed or removed already held is not new (a move, a rename, an edit next to an old key).
 old=set()
 for p,h in base.items():
  if new.get(p)!=h:
   text=_blob_text(c,h,budget)
   if text: old|={v for _k,_l,_g,v in find(text,prose=True,guesses=guesses,markers=False,names=names)}
 fresh=[dict(path=path,line=line,kind=kind,**({'guess':True} if guess else {})) for path,hits in found for kind,line,guess,value in hits if value not in old]
 if not fresh: return []
 warnings,shown=_answer('saves',mode,fresh)
 return [SecretWarning(warnings[0],shown)]
class SecretWarning(str):
 """A save check warning that carries what was found, so the save's answer can list it as `secrets` (save_hooks.answer_details)."""
 def __new__(cls,text,secrets):
  s=super().__new__(cls,text); s.details={'secrets':secrets}; return s
