"""Read-only share links (hub 1.116.0; docs/share-links.md): a view-only page of one project for someone with no hub access, such as a recruiter.

- Off by default. The hub-wide switch (Settings, Security, Pages people outside can open; since 1.260.0 it holds for progress pages too, hubstore/progress_pages.py) must be on before a link can be made or opened; turning it off stops
  every link at once without removing them. Owners make, change and copy links (making and changing one asks for a fresh sign-in, like every
  other key); owners and security admins turn a link off or remove it; auditors and security admins read the list and its visits.
- A link is a random token (shr_..., 256 bits). The hub keeps its SHA-256 to find it, and a copy sealed with the web token
  (hubstore/sealed.py) so an owner can copy the link again; a database copy alone cannot open it. Each link ends: after 1, 7, 30 (default),
  90 or 365 days, or never when the owner picks that. It can show the latest revision (it follows new saves) or one fixed revision.
- What the page shows: the project's name and description, its files as of that revision (folders, text with line numbers, README.md as
  formatted text, pictures), and, only when the owner ticks it, the list of saves with their summaries (redacted, cut). Never the project's
  settings, members, secrets, memories, keys, agents, board, hand-offs, deploys or anything of the hub's own settings.
- What it never shows: private paths the Git link also keeps out (hubstore/git_paths.py: .git, .env*, keys, certificates, databases, ZIPs,
  web-token, KEY.txt, client-config.json, credentials.json, backups and the like) plus SL_PRIVATE_NAMES/SL_PRIVATE_ENDS below; files outside
  the folders the owner picked, or matching the patterns the owner left out; and every text file in which the secret checks
  (hubstore/secret_checks.py, with the secret names the project and hub list) find anything: such a file is held back whole, not shown
  redacted. A text file the hub cannot check (stored in parts, or over SL_SCAN_MAX) is held back too. Other binary files are listed by name
  and size only; pictures (PNG, JPEG, GIF, WebP; never SVG) are shown.
- Records: making, changing, copying, turning off and removing a link are portal operations, so they go in the audit trail. Each page view
  is counted on the link and the last SL_VISITS_KEEP views are kept (when and which page; no address, no browser). A wrong or ended link is a
  refused sign-in in the audit trail (capped per address by the Guard). New tables only; plain SQL for SQLite and PostgreSQL."""
import fnmatch, hashlib, json, re, secrets, threading, time
from hubstore.db import connect
from hubstore.policy import Forbidden
from hubstore.formats import _cut
from hubstore.redact import redact
from hubstore.admins import _owner_actor, admin_name
from hubstore.lookups import _manifest
from hubstore.git_paths import private_path
from hubstore import secret_checks as _sl_checks
from hubstore import sealed as _sl_sealed

SL_TOKEN='shr_'
SL_TOKEN_RE=re.compile(r'shr_[A-Za-z0-9_-]{40,64}')
SL_META='share_links_on'
SL_MAX=50                        # links kept on a hub (on or off)
SL_DAYS=(1,7,30,90,365)          # end choices; 0 is never
SL_DEFAULT_DAYS=30
SL_LABEL_MAX=80
SL_RULES_MAX=20                  # folders to include, patterns to leave out
SL_SCAN_MAX=1<<20                # a text file over 1 MiB is held back (not checked, so not shown)
SL_SHOW_MAX=512<<10              # text shown on the page at most (a bigger checked file is cut)
SL_PICTURE_MAX=8<<20             # pictures served at most
SL_VISITS_KEEP=200               # visits kept per link
SL_VIEW_EVERY=60                 # seconds between updates of a link's last view (the count goes up every view)
SL_FOLDER_MAX=1000               # entries listed in one folder
SL_HISTORY_MAX=50                # saves listed when history is shown
SL_PRIVATE_NAMES=frozenset({'.npmrc','.pypirc','.netrc','.htpasswd','.pgpass','.git-credentials','.dockercfg','id_ecdsa','id_dsa','authorized_keys',
 'known_hosts','secrets.json','secrets.yaml','secrets.yml','secrets.toml','agent.json','switch.json','token','token.txt'})
SL_PRIVATE_ENDS=('.kdbx','.jks','.keystore','.ovpn','.crt','.cer','.der','.p8','.gpg','.asc','.sql','.dump','.bak','.log','.har')
SL_PICTURES={'png':'image/png','jpg':'image/jpeg','jpeg':'image/jpeg','gif':'image/gif','webp':'image/webp'}

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS share_links(id TEXT PRIMARY KEY,hash TEXT NOT NULL UNIQUE,sealed TEXT NOT NULL DEFAULT '',project TEXT NOT NULL,
  label TEXT NOT NULL DEFAULT '',made REAL NOT NULL,by TEXT NOT NULL DEFAULT '',expires REAL,off REAL,off_by TEXT NOT NULL DEFAULT '',revision INTEGER,
  options TEXT NOT NULL DEFAULT '{}',views INTEGER NOT NULL DEFAULT 0,last_view REAL);
 CREATE TABLE IF NOT EXISTS share_visits(link TEXT NOT NULL,at REAL NOT NULL,kind TEXT NOT NULL,path TEXT NOT NULL DEFAULT '');
 CREATE INDEX IF NOT EXISTS share_visits_link ON share_visits(link,at);
 ''')

def _sl_hash(token): return 'share:'+hashlib.sha256(token.encode()).hexdigest()
def _sl_purpose(id): return 'share-link:'+id
def _sl_on(c):
 r=c.execute('SELECT value FROM meta WHERE key=?',(SL_META,)).fetchone()
 return bool(r) and r[0]=='1'
def _sl_by(actor): return admin_name(actor) if actor else 'the hub account'
def _sl_role(actor): return (actor or {}).get('role') or 'owner'
def _sl_owner_or_security(actor,what):
 if _sl_role(actor) not in ('owner','security'): raise Forbidden(f'Owners and security admins {what}')

# ---- what a link may show --------------------------------------------------------------------------------------------------------------------
def _sl_folder(p):
 p=(p or '').strip().strip('/')
 if not p: return ''
 if len(p)>300 or '\\' in p or '\x00' in p or any(x in ('','.','..') for x in p.split('/')): raise ValueError(f'Not a folder in the project: {p[:80]}')
 return p
def _sl_rules(include,exclude):
 def as_list(v,name):
  if v is None or v=='': return []
  if isinstance(v,str): v=[x for x in re.split(r'[\n,]',v)]
  if not isinstance(v,list): raise ValueError(f'{name} must be a list')
  out=[]
  for x in v:
   if not isinstance(x,str): raise ValueError(f'{name} must be text')
   x=x.strip()
   if x and x not in out: out.append(x)
  if len(out)>SL_RULES_MAX: raise ValueError(f'At most {SL_RULES_MAX} entries in {name}')
  return out
 inc=[_sl_folder(x) for x in as_list(include,'the folders to show')]
 exc=as_list(exclude,'the patterns to leave out')
 for x in exc:
  if len(x)>200 or '\x00' in x: raise ValueError('A pattern to leave out is too long')
 return [x for x in inc if x],exc
def _sl_private(path):
 if private_path(path): return True
 parts=path.lower().split('/')
 return bool(SL_PRIVATE_NAMES&set(parts)) or parts[-1].endswith(SL_PRIVATE_ENDS)
def _sl_ruled_out(opts,path):
 """Why the owner's rules keep this path off the page ('' when they let it through)."""
 if _sl_private(path): return 'private'
 inc=opts.get('include') or []
 if inc and not any(path==f or path.startswith(f+'/') for f in inc): return 'outside'
 base=path.rsplit('/',1)[-1]
 for pat in opts.get('exclude') or []:
  p=pat.strip('/')
  if fnmatch.fnmatchcase(path,p) or fnmatch.fnmatchcase(base,p) or path==p or path.startswith(p+'/'): return 'left out'
 return ''
def _sl_picture(path):
 ext=path.rsplit('.',1)[-1].lower() if '.' in path.rsplit('/',1)[-1] else ''
 return SL_PICTURES.get(ext,'')

_SL_SCANS={}            # (blob hash, secret names) -> True when the checks found something; small, cleared when it grows
_SL_SCAN_LOCK=threading.Lock()
def _sl_blob(c,h):
 r=c.execute('SELECT data FROM blobs WHERE hash=?',(h,)).fetchone()
 return bytes(r[0]) if r else None
def _sl_text(data):
 if data is None or b'\x00' in data[:8192]: return None
 try: return data.decode('utf-8')
 except UnicodeDecodeError: return None
def _sl_checked(c,path,h,names):
 """(kind, data): kind 'text' (checked, nothing found), 'picture', 'binary' (listed only), or 'held' (found something, or could not be
 checked). data is the file's bytes when they were read."""
 if _sl_picture(path):
  data=_sl_blob(c,h)
  if data is None: return 'binary',None
  return 'picture',data
 data=_sl_blob(c,h)
 if data is None: return 'held',None              # stored in parts: too large to check here
 text=_sl_text(data)
 if text is None: return 'binary',data
 if len(data)>SL_SCAN_MAX: return 'held',data
 key=(h,names)
 with _SL_SCAN_LOCK: hit=_SL_SCANS.get(key)
 if hit is None:   # stricter than a save's check: unquoted name=value settings count in code too
  try: hit=bool(_sl_checks.find(text,prose=True,guesses=True,markers=True,names=names))
  except Exception: hit=True                       # a check that fails holds the file back
  with _SL_SCAN_LOCK:
   if len(_SL_SCANS)>20000: _SL_SCANS.clear()
   _SL_SCANS[key]=hit
 return ('held' if hit else 'text'),data

# ---- the link itself -------------------------------------------------------------------------------------------------------------------------
def _sl_row(c,id):
 r=c.execute('SELECT * FROM share_links WHERE id=?',(id,)).fetchone()
 if not r: raise ValueError('No such share link')
 return r
def _sl_opts(r):
 try: o=json.loads(r['options'] or '{}')
 except ValueError: o={}
 return dict(include=list(o.get('include') or []),exclude=list(o.get('exclude') or []),history=bool(o.get('history')))
def _sl_state(r,now=None):
 now=now or time.time()
 if r['off']: return 'off'
 if r['expires'] and r['expires']<=now: return 'ended'
 return 'on'
def _sl_view(c,r,names=None):
 names=names if names is not None else {x[0]:x[1] for x in c.execute('SELECT id,name FROM projects')}
 return dict(id=r['id'],project=r['project'],project_name=names.get(r['project'],''),label=r['label'],made=r['made'],by=r['by'],expires=r['expires'],
  state=_sl_state(r),off=r['off'],off_by=r['off_by'],revision=r['revision'],options=_sl_opts(r),views=r['views'],last_view=r['last_view'],
  can_copy=bool(r['sealed']))
def _sl_days(v):
 if v is None or v=='': return SL_DEFAULT_DAYS
 if isinstance(v,bool): raise ValueError('expires_days must be a number of days')
 try: v=int(v)
 except (TypeError,ValueError): raise ValueError('expires_days must be a number of days') from None
 if v!=0 and v not in SL_DAYS: raise ValueError('A link ends after 1, 7, 30, 90 or 365 days, or never (0)')
 return v
def _sl_revision(c,project_id,revision):
 if revision in (None,'','latest',0): return None
 if isinstance(revision,bool): raise ValueError('revision must be a number, or empty for the latest')
 try: revision=int(revision)
 except (TypeError,ValueError): raise ValueError('revision must be a number, or empty for the latest') from None
 _manifest(c,project_id,revision)                 # says so when it was pruned or never was
 return revision

# ---- the portal's operations (server.py passes _actor) -------------------------------------------------------------------------------------
def share_links_get(project_id: str='',_actor=None):
 """Admin (portal): whether share links are on for this hub, and its links (for one project when project_id is given): what each shows,
 when it ends, whether it is on, and how often it was opened. Never the link itself: share_link_copy gives an owner that. reopens (1.260.0): how many
 links and progress pages of the whole hub open again when the switch goes on."""
 with connect() as c:
  names={x[0]:x[1] for x in c.execute('SELECT id,name FROM projects')}
  if project_id: rows=c.execute('SELECT * FROM share_links WHERE project=? ORDER BY made DESC',(project_id,)).fetchall()
  else: rows=c.execute('SELECT * FROM share_links ORDER BY made DESC').fetchall()
  now=time.time(); live="off IS NULL AND (expires IS NULL OR expires>?) AND project IN (SELECT id FROM projects)"; n=lambda t: c.execute(f'SELECT count(*) FROM {t} WHERE {live}',(now,)).fetchone()[0]
  return dict(on=_sl_on(c),reopens=dict(links=n('share_links'),pages=n('progress_pages')),links=[_sl_view(c,r,names) for r in rows],max=SL_MAX,days=list(SL_DAYS),default_days=SL_DEFAULT_DAYS,
   may_make=_sl_role(_actor)=='owner',may_stop=_sl_role(_actor) in ('owner','security'))
def share_links_hub_set(on: bool,_actor=None):
 """Admin (portal): turn share links and progress pages on or off for the whole hub. Owners turn them on, with a fresh sign-in (1.260.0, hubweb/progress_ops.opens), since each
 one that was not turned off by itself and has not ended opens again; owners and security admins turn them off, which stops every one at once, and pages online with them (1.333.0)."""
 if not isinstance(on,bool): raise ValueError('on must be true or false')
 if on: _owner_actor(_actor)
 else: _sl_owner_or_security(_actor,'turn share links off')
 with connect() as c:
  c.execute('INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(SL_META,'1' if on else '0'))
  if not on:   # 1.333.0: "every one" holds for pages online too; they have a switch of their own to come back by (hubstore/online_pages.py)
   from hubstore.online_pages import online_all_off
   online_all_off(c)
 return share_links_get('',_actor)
def share_link_create(project_id: str,label: str='',expires_days: int=SL_DEFAULT_DAYS,revision: int | None=None,include: list | str | None=None,
                      exclude: list | str | None=None,history: bool=False,_actor=None):
 """Admin (portal), owners: make a read-only link to one project (fresh sign-in). Share links must be on (share_links_hub_set). label says
 who it is for; expires_days 1, 7, 30 (default), 90, 365, or 0 for never; revision fixes it to one revision (empty: the latest, following
 new saves); include lists the folders to show (empty: the whole project); exclude lists names or patterns to leave out (e.g. drafts/,
 *.csv); history shows the list of saves with their summaries. Private files and any file the secret checks flag are never shown.
 The answer carries the link's path once (remote/share/<token>); share_link_copy gives it again."""
 _owner_actor(_actor)
 if not isinstance(history,bool): raise ValueError('history must be true or false')
 label=_cut(redact((label or '').strip()),SL_LABEL_MAX) if isinstance(label,str) else ''
 days=_sl_days(expires_days); inc,exc=_sl_rules(include,exclude)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if not _sl_on(c): raise Forbidden('Share links are off on this hub: an owner turns them on in Settings, Security, Pages people outside can open')
  p=c.execute('SELECT id FROM projects WHERE id=?',(project_id,)).fetchone()
  if not p: raise ValueError('Project not found')
  rev=_sl_revision(c,project_id,revision)
  if c.execute('SELECT COUNT(*) FROM share_links').fetchone()[0]>=SL_MAX: raise ValueError(f'This hub already has {SL_MAX} share links: remove some first')
  id='sl_'+secrets.token_hex(8); token=SL_TOKEN+secrets.token_urlsafe(32); now=time.time()
  try: kept=_sl_sealed.seal(token,_sl_purpose(id))
  except (ValueError,_sl_sealed.SealError): kept=''    # no web token file: the link works, but can only be copied now
  c.execute('INSERT INTO share_links(id,hash,sealed,project,label,made,by,expires,off,off_by,revision,options,views,last_view) VALUES(?,?,?,?,?,?,?,?,NULL,?,?,?,0,NULL)',
   (id,_sl_hash(token),kept,project_id,label,now,_sl_by(_actor)[:120],now+days*86400 if days else None,'',rev,json.dumps(dict(include=inc,exclude=exc,history=history))))
  return dict(link=_sl_view(c,_sl_row(c,id)),path='remote/share/'+token,
   note='Copy the link now. Anyone who has it can read what it shows until it ends or you turn it off.'+('' if kept else ' The hub could not keep a copy, so it cannot show this link again.'))
def share_link_set(id: str,label: str | None=None,expires_days: int | None=None,revision: int | str | None=None,include: list | str | None=None,
                   exclude: list | str | None=None,history: bool | None=None,on: bool | None=None,_actor=None):
 """Admin (portal), owners: change a share link (fresh sign-in). Leave out what stays. expires_days counts from now (0: never); revision ''
 or 'latest' follows new saves; on=true turns a link that was turned off back on (an ended link needs a new end date too)."""
 _owner_actor(_actor)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_sl_row(c,id); o=_sl_opts(r); sets={}
  if label is not None:
   if not isinstance(label,str): raise ValueError('label must be text')
   sets['label']=_cut(redact(label.strip()),SL_LABEL_MAX)
  if expires_days is not None:
   d=_sl_days(expires_days); sets['expires']=time.time()+d*86400 if d else None
  if revision is not None: sets['revision']=_sl_revision(c,r['project'],revision)
  if include is not None or exclude is not None:
   inc,exc=_sl_rules(include if include is not None else o['include'],exclude if exclude is not None else o['exclude'])
   o['include'],o['exclude']=inc,exc
  if history is not None:
   if not isinstance(history,bool): raise ValueError('history must be true or false')
   o['history']=history
  sets['options']=json.dumps(o)
  if on is not None:
   if not isinstance(on,bool): raise ValueError('on must be true or false')
   if on:
    if not _sl_on(c): raise Forbidden('Share links are off on this hub: an owner turns them on in Settings, Security, Pages people outside can open')
    sets['off']=None; sets['off_by']=''
   else: sets['off']=time.time(); sets['off_by']=_sl_by(_actor)[:120]
  cols=', '.join(f'{k}=?' for k in sets)
  c.execute(f'UPDATE share_links SET {cols} WHERE id=?',(*sets.values(),id))
  return dict(link=_sl_view(c,_sl_row(c,id)))
def share_link_off(id: str,_actor=None):
 """Admin (portal), owners and security admins: turn a share link off at once. It stays listed; an owner can turn it back on."""
 _sl_owner_or_security(_actor,'turn a share link off')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_sl_row(c,id)
  if not r['off']: c.execute('UPDATE share_links SET off=?,off_by=? WHERE id=?',(time.time(),_sl_by(_actor)[:120],id))
  return dict(link=_sl_view(c,_sl_row(c,id)))
def share_link_remove(id: str,_actor=None):
 """Admin (portal), owners and security admins: remove a share link and its record of views. The link stops working for good."""
 _sl_owner_or_security(_actor,'remove a share link')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _sl_row(c,id)
  c.execute('DELETE FROM share_visits WHERE link=?',(id,)); c.execute('DELETE FROM share_links WHERE id=?',(id,))
  return dict(removed=id)
def share_link_copy(id: str,_actor=None):
 """Admin (portal), owners: the link's path again (remote/share/<token>), from the copy the hub keeps sealed with its web token."""
 _owner_actor(_actor)
 with connect() as c:
  r=_sl_row(c,id)
  if not r['sealed']: raise ValueError('The hub kept no copy of this link: make a new one')
  try: token=_sl_sealed.unseal(r['sealed'],_sl_purpose(id))
  except _sl_sealed.SealError: raise ValueError("The hub's web token changed since this link was made, so it cannot show it again: make a new one") from None
  return dict(id=id,path='remote/share/'+token,state=_sl_state(r))
def share_link_visits(id: str,_actor=None):
 """Admin (portal): when this link was opened and which page (the last 200 views; no address or browser is kept)."""
 with connect() as c:
  r=_sl_row(c,id)
  rows=c.execute('SELECT at,kind,path FROM share_visits WHERE link=? ORDER BY at DESC LIMIT ?',(id,SL_VISITS_KEEP)).fetchall()
  return dict(id=id,views=r['views'],last_view=r['last_view'],visits=[dict(at=x['at'],kind=x['kind'],path=x['path']) for x in rows])
def share_link_preview(id: str='',project_id: str='',revision: int | str | None=None,include: list | str | None=None,exclude: list | str | None=None,_actor=None):
 """Admin (portal), owners: what a link would show, as its visitor would see it: the files shown, and how many are kept off and why
 (private, outside the folders picked, left out by a pattern, or held back because the secret checks found something or could not check
 it). Give a link's id, or a project with the settings you are about to use. Lists up to 200 names of each kind."""
 _owner_actor(_actor)
 with connect() as c:
  if id:
   r=_sl_row(c,id); project_id=r['project']; o=_sl_opts(r); rev=r['revision']
   if include is not None or exclude is not None:
    o['include'],o['exclude']=_sl_rules(include if include is not None else o['include'],exclude if exclude is not None else o['exclude'])
  else:
   if not c.execute('SELECT 1 FROM projects WHERE id=?',(project_id,)).fetchone(): raise ValueError('Project not found')
   inc,exc=_sl_rules(include,exclude); o=dict(include=inc,exclude=exc,history=False); rev=_sl_revision(c,project_id,revision)
  latest=c.execute('SELECT revision FROM projects WHERE id=?',(project_id,)).fetchone()[0]
  rev=rev or latest
  man=_manifest(c,project_id,rev) if rev else {}
  names=_sl_checks._declared(c,project_id)
  out=dict(project=project_id,revision=rev,shown=[],held=[],private=0,outside=0,left_out=0,listed_only=0,total=len(man))
  for path in sorted(man):
   why=_sl_ruled_out(o,path)
   if why=='private': out['private']+=1; continue
   if why=='outside': out['outside']+=1; continue
   if why: out['left_out']+=1; continue
   kind,_d=_sl_checked(c,path,man[path],names)
   if kind=='held':
    if len(out['held'])<200: out['held'].append(path)
    out.setdefault('held_count',0); out['held_count']+=1
    continue
   if kind=='binary': out['listed_only']+=1
   if len(out['shown'])<200: out['shown'].append(path)
   out.setdefault('shown_count',0); out['shown_count']+=1
  out.setdefault('held_count',0); out.setdefault('shown_count',0)
  return out

# ---- the public page (hubweb/share_web.py) ---------------------------------------------------------------------------------------------------
def _sl_find(c,token):
 """The link row for this token when it works now, else None (unknown, off, ended, share links off, or its project gone)."""
 if not isinstance(token,str) or not SL_TOKEN_RE.fullmatch(token): return None
 r=c.execute('SELECT * FROM share_links WHERE hash=?',(_sl_hash(token),)).fetchone()
 if not r or _sl_state(r)!='on' or not _sl_on(c): return None
 if not c.execute('SELECT 1 FROM projects WHERE id=?',(r['project'],)).fetchone(): return None
 return r
def _sl_seen(c,r,kind,path):
 now=time.time()
 if not r['last_view'] or now-r['last_view']>=SL_VIEW_EVERY: c.execute('UPDATE share_links SET views=views+1,last_view=? WHERE id=?',(now,r['id']))
 else: c.execute('UPDATE share_links SET views=views+1 WHERE id=?',(r['id'],))
 c.execute('INSERT INTO share_visits(link,at,kind,path) VALUES(?,?,?,?)',(r['id'],now,kind,(path or '')[:200]))
 n=c.execute('SELECT COUNT(*) FROM share_visits WHERE link=?',(r['id'],)).fetchone()[0]
 if n>SL_VISITS_KEEP+20:
  cut=c.execute('SELECT at FROM share_visits WHERE link=? ORDER BY at DESC LIMIT 1 OFFSET ?',(r['id'],SL_VISITS_KEEP-1)).fetchone()
  if cut: c.execute('DELETE FROM share_visits WHERE link=? AND at<?',(r['id'],cut[0]))
def share_view(token: str,folder: str='',file: str='',picture: str='',history: bool=False):
 """What the public share page shows (hubweb/share_web.py), or None when the link does not work now. Raises ValueError for a page that is
 not part of what the link shows (the page answers 'not found' without saying why)."""
 with connect() as c:
  r=_sl_find(c,token)                              # reads first; the view count is written at the end (no long write lock while files are checked)
  if not r: return None
  o=_sl_opts(r); pid=r['project']
  p=c.execute('SELECT name,description,revision FROM projects WHERE id=?',(pid,)).fetchone()
  rev=r['revision'] or p['revision']
  head=dict(name=p['name'],description=_cut(redact(p['description'] or ''),600),revision=rev,follows=not r['revision'],expires=r['expires'],
   history=o['history'],label=r['label'])
  meta=c.execute('SELECT created,metadata FROM checkpoints WHERE project=? AND revision=?',(pid,rev)).fetchone() if rev else None
  head['saved']=meta['created'] if meta else None
  if history:
   if not o['history']: raise ValueError('not shown')
   rows=c.execute('SELECT revision,created,metadata FROM checkpoints WHERE project=? AND revision<=? ORDER BY revision DESC LIMIT ?',(pid,rev,SL_HISTORY_MAX)).fetchall()
   saves=[]
   for x in rows:
    try: m=json.loads(x['metadata'] or '{}')
    except ValueError: m={}
    saves.append(dict(revision=x['revision'],created=x['created'],summary=_cut(redact(str(m.get('summary') or '')),300)))
   _sl_seen(c,r,'history','')
   return dict(head,kind='history',saves=saves)
  try: man=_manifest(c,pid,rev) if rev else {}
  except ValueError: man=None
  if man is None: raise ValueError('not shown')
  names=_sl_checks._declared(c,pid)
  if picture or file:
   path=picture or file
   if not isinstance(path,str) or len(path)>500 or path not in man or _sl_ruled_out(o,path): raise ValueError('not shown')
   kind,data=_sl_checked(c,path,man[path],names)
   if kind=='held': raise ValueError('not shown')
   if picture:
    if kind!='picture' or data is None or len(data)>SL_PICTURE_MAX: raise ValueError('not shown')
    _sl_seen(c,r,'picture',path)
    return dict(head,kind='picture',path=path,data=data,type=_sl_picture(path))
   _sl_seen(c,r,'file',path)
   out=dict(head,kind='file',path=path,size=len(data) if data is not None else None,shows=kind)
   if kind=='text':
    out['cut']=len(data)>SL_SHOW_MAX
    out['text']=data[:SL_SHOW_MAX].decode('utf-8','ignore') if out['cut'] else data.decode('utf-8')
   return out
  base=_sl_folder(folder) if folder else ''
  pre=base+'/' if base else ''
  files=[]; dirs={}; held=0
  for path in sorted(man):
   if pre and not path.startswith(pre): continue
   rest=path[len(pre):]
   if _sl_ruled_out(o,path): continue
   if '/' in rest:
    d=rest.split('/',1)[0]; dirs[d]=dirs.get(d,0)+1; continue
   files.append(path)
  if pre and not files and not dirs: raise ValueError('not shown')
  entries=[dict(name=d,path=pre+d,dir=True,count=n) for d,n in sorted(dirs.items(),key=lambda x:x[0].lower())]
  readme=None
  for path in sorted(files,key=lambda x:x.lower()):
   if len(entries)>=SL_FOLDER_MAX: break
   kind,data=_sl_checked(c,path,man[path],names)
   if kind=='held': held+=1; continue
   entries.append(dict(name=path[len(pre):],path=path,dir=False,size=len(data) if data is not None else None,shows=kind))
   if kind=='text' and readme is None and path[len(pre):].lower() in ('readme.md','readme.markdown','readme.txt','readme'):
    readme=dict(path=path,markdown=not path.lower().endswith(('.txt','readme')),text=data[:SL_SHOW_MAX].decode('utf-8','ignore'))
  _sl_seen(c,r,'folder',base)
  return dict(head,kind='folder',folder=base,entries=entries,held=held,more=len(files)+len(dirs)>len(entries)+held,readme=readme)
