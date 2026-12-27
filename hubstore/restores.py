"""Restore one project, or one person's place on the hub, from a backup, without rolling back the whole hub (hub 1.56.0). The portal's
Settings, Data, Restore from a backup (static/js/restores.js).

- restore_sources: the copies to restore from: the hub's verified backups (hubstore/backups.py) and the off-disk copies at each place
  (hubstore/offsite.py: the files in a folder, the hub's own copies in a bucket, the copy waiting on the hub for a computer), newest first.
- restore_open: what one copy holds: its projects and, on a multi-user hub, its people, each against the hub now (the same, changed since, or
  gone). An off-disk copy is fetched, opened with the hub's own key into <data>/restore-work and checked as the restore drill checks it; it
  stays there RS_KEEP seconds after its last use so the preview and the restore do not fetch it again (restore_tick removes it).
- project_restore: a preview without confirm, the restore with it. A project the hub still has gets the copy's files back as one new revision
  on top of its history, as restore_revision does: nothing is deleted, so a restore can itself be undone, and the save checks and after-save
  steps run as for any save. keep_new keeps the files made since the copy; only_by brings back only the files that one key, or on a multi-user
  hub one person's keys, changed since the copy and nobody else touched (per-file versions, hubstore/file_versions.py). memories puts back the
  copy's memories that are missing or differ; newer memories stay. A project the hub no longer has comes back whole: its history, memories,
  per-file versions and settings, and on a multi-user hub its members and groups that still exist; never its home computers, key grants,
  tasks, handoffs, locks or scratchpad. It keeps its id, and its name unless another project has it now (then "<name> (restored)").
  Stored files the hub no longer has are copied in from the copy, each checked against its hash.
- person_restore (multi-user hubs): a person's account, hub role, project memberships with their roles, group memberships and guardrail rule
  as the copy had them, for the projects and groups that still exist. Never their keys, sign-in links, sessions, admin role, alert
  destinations, budgets or quotas. A person who comes back is switched off: an owner switches them on and gives them a key or a sign-in on
  purpose. A person who is still here keeps whatever they have now on top (a restore only adds or changes back), and stays on or off.

Legal holds (hubstore/holds.py): a restore only adds. Under a hold a project's earlier revisions stay, and a memory the restore replaces is
copied to hold_copies first by the triggers in hubstore/data_rules.py; the preview says so. Who (hubstore/admins.py): the hub's own account,
and on a multi-user hub its co-owners; no narrower admin role restores. The preview and the restore need a fresh sign-in (STEPUP). Every
restore is an audit trail entry and the 'data' alert, which names the project or person, the copy and who acted. New tables: none."""
import calendar, hashlib, json, os, re, secrets, shutil, sqlite3, threading, time
from hubstore.backups import BACKUP_RE, _backup_check
from hubstore.data_rules import _alert, _keys_ever, _multi
from hubstore.db import connect
from hubstore.admins import admin_name
from hubstore.file_versions import _marks, _marks_set
from hubstore.holders import _key_label, _person_of
from hubstore.holds import project_held, person_held
from hubstore.memory import _memory_row, _memory_write
from hubstore.offsite import _copy_key, _offsite_settings, _sha
from hubstore.offsite_crypt import SUFFIX, decrypt_file
from hubstore.offsite_targets import COPY_RE, OUTBOX, _folder, bucket, label
from hubstore.revisions import _check_manifest, _commit
from hubstore.save_hooks import answer_details
from hubstore.search import _index_files
from hubstore.settings import BACKUP_DIR, DATA, LOW_DISK
from hubstore.users import MAX_PEOPLE

RS_WORK=DATA/'restore-work'   # off-disk copies opened for a restore
RS_KEEP=1800                  # seconds an opened copy stays after its last use
RS_SHOWN=200                  # names listed per kind of change in a preview
RS_PROJECT_SETTINGS=('project_flags','protected','project_limits','removal_guard','secret_check_projects','retention','revision_names','project_looks')   # a deleted project's own settings
_RS_LOCK=threading.Lock()

# ---- the copies -----------------------------------------------------------------------------------------------------------------------------
def _rs_made(name):
 m=re.match(r'hub-(\d{8}-\d{6})',name)
 try: return float(calendar.timegm(time.strptime(m.group(1),'%Y%m%d-%H%M%S'))) if m else None
 except ValueError: return None
def _rs_when(t): return time.strftime('%Y-%m-%d %H:%M UTC',time.gmtime(t)) if t else 'an unknown time'
def _rs_listing(c,t):
 """(name, bytes) of the copies at one off-disk place, newest first."""
 if t['kind']=='folder':
  folder=_folder(t)
  return sorted(((f.name,f.stat().st_size) for f in folder.iterdir() if COPY_RE.fullmatch(f.name) and f.is_file()),reverse=True)
 rows=c.execute('SELECT name,bytes,received FROM offsite_copies WHERE target=? ORDER BY name DESC',(t['id'],)).fetchall()
 if t['kind']=='bucket': return [(r['name'],r['bytes']) for r in rows]
 return [(r['name'],r['bytes']) for r in rows if (OUTBOX/r['name']).is_file()]   # a computer's copy: the one still on the hub
def restore_sources():
 """Admin (portal), owners: the copies a project or person can be restored from, newest first: the hub's verified backups and the off-disk
 copies at each place ({source, kind, where, name, made, bytes}; pass source to restore_open), each place with its count or why it could not
 be listed, whether the hub has the key that opens off-disk copies, and the hub mode."""
 out=[]
 try: files=[f for f in BACKUP_DIR.iterdir() if BACKUP_RE.fullmatch(f.name) and f.is_file()]
 except OSError: files=[]
 for f in files: out.append(dict(source='backup:'+f.name,kind='backup',where='Backups on the hub',name=f.name,made=_rs_made(f.name),bytes=f.stat().st_size))
 places=[]
 with connect() as c:
  key=bool(_copy_key(c)); multi=_multi(c)
  for t in _offsite_settings(c)['targets']:
   where=label(c,t); place=dict(id=t['id'],kind=t['kind'],where=where,copies=0,error='')
   try:
    for name,size in _rs_listing(c,t):
     out.append(dict(source=f"copy:{t['id']}:{name}",kind=t['kind'],where='Off-disk copy, '+where,name=name,made=_rs_made(name),bytes=size)); place['copies']+=1
   except (OSError,ValueError) as e: place['error']=(str(e) or type(e).__name__)[:300]
   places.append(place)
 out.sort(key=lambda s:(s['made'] or 0,s['kind']=='backup'),reverse=True)
 return dict(sources=out,places=places,key=key,mode='multi' if multi else 'single',keep_minutes=RS_KEEP//60)
def _rs_parse(source):
 if isinstance(source,str) and source.startswith('backup:') and BACKUP_RE.fullmatch(source[7:]): return 'backup','',source[7:]
 if isinstance(source,str) and source.startswith('copy:'):
  tid,_,name=source[5:].partition(':')
  if tid and COPY_RE.fullmatch(name): return 'copy',tid,name
 raise ValueError('Choose a backup or an off-disk copy to restore from (restore_sources lists them)')
def _rs_tidy(now=None):
 now=time.time() if now is None else now; gone=0
 try: files=list(RS_WORK.iterdir())
 except OSError: return 0
 for f in files:
  try:
   if now-f.stat().st_mtime>RS_KEEP or (f.name.startswith('.') and now-f.stat().st_mtime>3600*6): f.unlink(); gone+=1
  except OSError: pass
 return gone
def restore_tick(now=None):
 """Background (hubweb/maintenance.py): remove off-disk copies opened for a restore and not used for RS_KEEP seconds. Returns how many."""
 return _rs_tidy(now)
def _rs_room(size):
 if shutil.disk_usage(DATA).free<2*size+LOW_DISK: raise ValueError('Not enough free disk space on the hub to open that copy')
def _rs_open(source):
 """(path of the copy as a plain SQLite file, what it is). A backup is read where it is; an off-disk copy is fetched and opened once."""
 kind,tid,name=_rs_parse(source)
 if kind=='backup':
  path=BACKUP_DIR/name
  if not path.is_file(): raise ValueError('That backup is no longer kept (the hub keeps its newest AI_BACKUP_KEEP backups)')
  desc=dict(source=source,kind='backup',where='Backups on the hub',name=name,made=_rs_made(name))
  if not name.endswith(SUFFIX): return path,desc
  with connect() as c: key=_copy_key(c)   # 1.102.0: an encrypted backup (hubstore/atrest.py) is opened once into the work folder
  if not key: raise ValueError('This hub has no recovery key, so it cannot open that encrypted backup (open it with the recovery key and deploy/restore_backup.py)')
  out=RS_WORK/(hashlib.sha256(source.encode()).hexdigest()[:32]+'.sqlite3')
  with _RS_LOCK:
   _rs_tidy()
   if out.is_file(): os.utime(out); return out,desc
   RS_WORK.mkdir(parents=True,exist_ok=True); _rs_room(path.stat().st_size)
   part=RS_WORK/('.open-'+secrets.token_hex(6))
   try: decrypt_file(path,part,key); _backup_check(part,(0,0)); os.replace(part,out)
   except (OSError,sqlite3.Error) as e: raise ValueError('Could not open that backup: '+(str(e) or type(e).__name__)[:300])
   finally:
    if part.exists(): part.unlink()
  return out,desc
 with connect() as c:
  t=next((t for t in _offsite_settings(c)['targets'] if t['id']==tid),None)
  if not t: raise ValueError('That off-disk place is no longer set up (Settings, Data, Off-disk copies)')
  key=_copy_key(c); where=label(c,t)
  row=c.execute('SELECT * FROM offsite_copies WHERE target=? AND name=?',(tid,name)).fetchone(); row=dict(row) if row else None
 if not key: raise ValueError('This hub has no key for its off-disk copies, so it cannot open one (open it with the recovery key and deploy/restore_backup.py)')
 desc=dict(source=source,kind=t['kind'],where='Off-disk copy, '+where,name=name,made=_rs_made(name))
 out=RS_WORK/(hashlib.sha256(source.encode()).hexdigest()[:32]+'.sqlite3')
 with _RS_LOCK:
  _rs_tidy()
  if out.is_file(): os.utime(out); return out,desc
  RS_WORK.mkdir(parents=True,exist_ok=True)
  part=RS_WORK/('.open-'+secrets.token_hex(6)); fetched=None; fetched_here=False
  try:
   if t['kind']=='folder':
    fetched=_folder(t)/name
    if not fetched.is_file(): raise ValueError('That copy is no longer in the folder')
   elif t['kind']=='bucket':
    if not row: raise ValueError('The hub has no record of that copy in the bucket')
    _rs_room(row['bytes']); fetched=RS_WORK/('.fetch-'+secrets.token_hex(6)); fetched_here=True
    bucket(t).get_file(name,fetched)
   else:
    fetched=OUTBOX/name
    if not fetched.is_file(): raise ValueError('That copy is no longer on the hub (only the computer keeps it now)')
   _rs_room(fetched.stat().st_size)
   if row and _sha(fetched)!=row['sha256']: raise ValueError('the copy that came back is not the one that was sent')
   plain=decrypt_file(fetched,part,key)
   if row and plain!=row['plain']: raise ValueError('the backup inside the copy is not the one that was sent')
   _backup_check(part,(0,0))
   os.replace(part,out)
  except (OSError,sqlite3.Error) as e: raise ValueError('Could not open that copy: '+(str(e) or type(e).__name__)[:300])
  finally:
   for f in (part,fetched if fetched_here else None):
    if f is not None and f.exists(): f.unlink()
 return out,desc
def _rs_db(path):
 try:
  src=sqlite3.connect(path.as_uri()+'?mode=ro&immutable=1',uri=True); src.row_factory=sqlite3.Row
  src.execute('SELECT 1 FROM projects LIMIT 1'); return src
 except sqlite3.Error as e: raise ValueError('That copy cannot be read as a hub database: '+str(e)[:200])

# ---- reading a copy ---------------------------------------------------------------------------------------------------------------------
def _rs_rows(conn,sql,args=()):
 try: return [dict(r) for r in conn.execute(sql,args)]
 except sqlite3.OperationalError: return []   # a table an older hub did not have
def _rs_cols(c,table): return [r[1] for r in c.execute(f'PRAGMA table_info({table})')]
def _rs_insert(c,table,rows,how='OR IGNORE'):
 """Put rows read from the copy into the hub's own table, with the columns both have. Returns how many went in."""
 if not rows: return 0
 cols=[k for k in _rs_cols(c,table) if k in rows[0]]
 if not cols: return 0
 sql=f'INSERT {how} INTO {table}({",".join(cols)}) VALUES({",".join("?"*len(cols))})'; n=0
 for r in rows:
  try: n+=c.execute(sql,tuple(r[k] for k in cols)).rowcount
  except sqlite3.IntegrityError: pass   # a column this hub requires that the copy's hub did not have
 return n
def _rs_head(conn,pid):
 r=conn.execute('SELECT k.manifest FROM projects p JOIN checkpoints k ON k.project=p.id AND k.revision=p.revision WHERE p.id=?',(pid,)).fetchone()
 return json.loads(r[0]) if r else {}
def _rs_memories(conn,pid): return {r['name']:r['body'] for r in _rs_rows(conn,'SELECT name,body FROM memories WHERE project=?',(pid,))}
def _rs_access(conn,user):
 """A person's role, project memberships and groups, to compare a copy with the hub."""
 r=conn.execute('SELECT role FROM users WHERE id=?',(user,)).fetchone()
 return (r[0] if r else None,{m['project']:m['role'] for m in _rs_rows(conn,'SELECT project,role FROM project_members WHERE user=?',(user,))},
  {g['grp'] for g in _rs_rows(conn,'SELECT grp FROM group_members WHERE user=?',(user,))})
def restore_open(source: str):
 """Admin (portal), owners: what one copy holds (source from restore_sources): its projects ({id, name, revision, updated, state: same,
 changed or gone (the hub no longer has it), live_name, live_revision, held}) and, on a multi-user hub, its people ({id, name, role, state,
 disabled_now}). An off-disk copy is fetched and opened with the hub's key the first time, which can take a while for a big hub."""
 path,desc=_rs_open(source); src=_rs_db(path)
 try:
  with connect() as c:
   multi=_multi(c); projects=[]; people=[]
   for p in src.execute('SELECT id,name,revision,updated FROM projects ORDER BY name COLLATE NOCASE'):
    live=c.execute('SELECT name,revision FROM projects WHERE id=?',(p['id'],)).fetchone()
    state='gone' if not live else 'same' if _rs_head(src,p['id'])==_rs_head(c,p['id']) and _rs_memories(src,p['id'])==_rs_memories(c,p['id']) else 'changed'
    projects.append(dict(id=p['id'],name=p['name'],revision=p['revision'],updated=p['updated'],state=state,live_name=live['name'] if live else None,
     live_revision=live['revision'] if live else None,held=bool(live) and project_held(c,p['id'])))
   if multi:
    for u in _rs_rows(src,'SELECT id,name,role,disabled FROM users ORDER BY name COLLATE NOCASE'):
     live=c.execute('SELECT name,disabled FROM users WHERE id=?',(u['id'],)).fetchone()
     state='gone' if not live else 'same' if _rs_access(src,u['id'])==_rs_access(c,u['id']) else 'changed'
     people.append(dict(id=u['id'],name=u['name'],role=u['role'],state=state,disabled_now=bool(live and live['disabled']),held=bool(live) and person_held(c,u['id'])))
 finally: src.close()
 return dict(copy=desc,mode='multi' if multi else 'single',projects=projects,people=people)

# ---- stored files -----------------------------------------------------------------------------------------------------------------------
def _rs_sizes(conn,hashes):
 hashes=sorted(set(hashes)); out={}
 for i in range(0,len(hashes),500):
  part=hashes[i:i+500]; marks=','.join('?'*len(part))
  for q in (f'SELECT hash,length(data) AS n FROM blobs WHERE hash IN ({marks})',f'SELECT hash,size AS n FROM big_blobs WHERE complete IS NOT NULL AND hash IN ({marks})'):
   for r in _rs_rows(conn,q,part): out[r['hash']]=r['n']
 return out
def _rs_missing(c,src,hashes):
 """{hash: bytes} of the stored files the hub lacks, as the copy holds them. Raises when the copy lacks one too."""
 have=_rs_sizes(c,hashes); need=sorted(set(hashes)-set(have))
 there=_rs_sizes(src,need)
 lost=[h for h in need if h not in there]
 if lost: raise ValueError(f'The copy is missing {len(lost)} stored file{"s" if len(lost)!=1 else ""} this restore needs, so it cannot be restored from it')
 return {h:there[h] for h in need}
def _rs_stream(src,table,rowid,c,dst_table,dst_rowid,digest):
 with src.blobopen(table,'data',rowid,readonly=True) as a, c.blobopen(dst_table,'data',dst_rowid) as b:
  while block:=a.read(1<<20): digest.update(block); b.write(block)
def _rs_bring(c,src,h):
 """Copy one stored file from the copy into the hub (inside the caller's transaction), checked against its hash."""
 if c.execute('SELECT 1 FROM blobs WHERE hash=?',(h,)).fetchone() or c.execute('SELECT 1 FROM big_blobs WHERE hash=? AND complete IS NOT NULL',(h,)).fetchone(): return 0
 now=time.time(); digest=hashlib.sha256()
 r=src.execute('SELECT rowid,length(data) FROM blobs WHERE hash=?',(h,)).fetchone()
 if r:
  new=c.execute('INSERT INTO blobs(hash,data,created) VALUES(?,zeroblob(?),?)',(h,r[1],now)).lastrowid
  _rs_stream(src,'blobs',r[0],c,'blobs',new,digest); size=r[1]
 else:
  src_scoped='device_id' in _rs_cols(src,'big_blobs') and 'device_id' in _rs_cols(src,'big_parts')
  b=src.execute('SELECT device_id,size,parts FROM big_blobs WHERE hash=? AND complete IS NOT NULL ORDER BY complete LIMIT 1' if src_scoped else 'SELECT size,parts FROM big_blobs WHERE hash=? AND complete IS NOT NULL',(h,)).fetchone()
  if not b: raise ValueError('The copy is missing a stored file this restore needs')
  c.execute('DELETE FROM big_parts WHERE hash=?',(h,)); c.execute('DELETE FROM big_blobs WHERE hash=?',(h,))   # an unfinished upload of the same file
  c.execute('INSERT INTO big_blobs(hash,size,parts,created,complete,device) VALUES(?,?,?,?,?,NULL)',(h,b['size'],b['parts'],now,now))
  part_rows=src.execute('SELECT rowid,seq,length(data) FROM big_parts WHERE device_id=? AND hash=? ORDER BY seq',(b['device_id'],h)).fetchall() if src_scoped else src.execute('SELECT rowid,seq,length(data) FROM big_parts WHERE hash=? ORDER BY seq',(h,)).fetchall()
  for p in part_rows:
   new=c.execute('INSERT INTO big_parts(hash,seq,data) VALUES(?,?,zeroblob(?))',(h,p[1],p[2])).lastrowid
   _rs_stream(src,'big_parts',p[0],c,'big_parts',new,digest)
  size=b['size']
 if digest.hexdigest()!=h: raise ValueError('A stored file in the copy does not match its hash, so nothing was restored')
 return size
def _rs_bring_all(src,hashes):
 """Bring the files the hub lacks in small transactions before the restore itself, so the hub is not held up by one long write. They are
 new, so a garbage collection (which only removes files older than a day) leaves them until the restore uses them."""
 hashes=sorted(hashes); done=0
 for i in range(0,len(hashes),20):
  with connect() as c:
   c.execute('BEGIN IMMEDIATE')
   for h in hashes[i:i+20]: done+=_rs_bring(c,src,h)
 return done

# ---- one project ------------------------------------------------------------------------------------------------------------------------
def _rs_by(c,pid,since,paths):
 """{path: the keys that changed it after revision `since`} from the hub's per-file versions ('' where the hub does not know who)."""
 out={p:set() for p in paths}; paths=list(paths)
 for i in range(0,len(paths),500):
  part=paths[i:i+500]; marks=','.join('?'*len(part))
  for r in c.execute(f'SELECT path,key FROM file_versions WHERE project=? AND revision>? AND path IN ({marks})',(pid,since,*part)): out[r[0]].add(r[1] or '')
 return out
def _rs_who(c,src,only_by):
 """(keys, name) for only_by: a key's id, or on a multi-user hub a person's id (every key the hub or the copy ties to them)."""
 if not isinstance(only_by,str): raise ValueError('only_by must be a key id or a person id')
 if _multi(c) and c.execute('SELECT 1 FROM users WHERE id=?',(only_by,)).fetchone():
  keys=set(_keys_ever(c,only_by))|{r['token'] for r in _rs_rows(src,'SELECT token FROM token_users WHERE user=?',(only_by,))}
  return keys,c.execute('SELECT name FROM users WHERE id=?',(only_by,)).fetchone()[0]
 if only_by=='web' or c.execute('SELECT 1 FROM tokens WHERE id=?',(only_by,)).fetchone() or c.execute('SELECT 1 FROM file_versions WHERE key=? LIMIT 1',(only_by,)).fetchone():
  return {only_by},('the portal' if only_by=='web' else _key_label(c,only_by))
 raise ValueError('No such key or person: choose one from the preview')
def _rs_changers(c,touched):
 """Who changed the differing files since the copy: a person (multi-user hubs) or a key, with how many of those files each touched."""
 by={}
 for path,keys in touched.items():
  for k in keys:
   user,name=_person_of(c,k) if k else (None,'')
   ident=('person',user,name) if user else ('key',k,'someone the hub did not record' if not k else 'the portal' if k=='web' else _key_label(c,k))
   by.setdefault(ident,set()).add(path)
 return sorted((dict(kind=i[0],by=i[1],label=i[2],files=len(p)) for i,p in by.items()),key=lambda x:(-x['files'],x['label']))
def _rs_cap(names): return dict(count=len(names),names=sorted(names)[:RS_SHOWN])
def _rs_plan_live(c,src,p0,files,memories,keep_new,only):
 pid=p0['id']; head0=_rs_head(src,pid); head=_rs_head(c,pid)
 differ=[p for p in set(head0)|set(head) if head0.get(p)!=head.get(p)]
 touched=_rs_by(c,pid,p0['revision'],differ)
 chosen=[]
 if files:
  for path in differ:
   if keep_new and path not in head0: continue
   if only is not None and not (touched[path] and touched[path]<=only): continue
   chosen.append(path)
 new=dict(head)
 for path in chosen:
  if path in head0: new[path]=head0[path]
  else: new.pop(path,None)
 mem0=_rs_memories(src,pid) if memories and only is None else {}
 mem=_rs_memories(c,pid)
 return dict(head0=head0,new=new,changed_by=_rs_changers(c,touched),
  add=[p for p in chosen if p not in head],change=[p for p in chosen if p in head and p in head0],remove=[p for p in chosen if p not in head0],
  mem_add=sorted(n for n in mem0 if n not in mem),mem_replace=sorted(n for n in mem0 if n in mem and mem[n]!=mem0[n]),mem0=mem0)
def _rs_free_name(c,name):
 taken=lambda n: c.execute('SELECT 1 FROM projects WHERE lower(trim(name))=?',(' '.join(n.split()).casefold(),)).fetchone()
 if not taken(name): return name
 base=(name[:100]+' (restored')
 for i in range(1,100):
  n=base+(')' if i==1 else f' {i})')
  if not taken(n): return n
 raise ValueError('Rename the projects called '+name+' first')
def _rs_plan_gone(c,src,p0,memories):
 pid=p0['id']; multi=_multi(c)
 history=_rs_rows(src,'SELECT * FROM checkpoints WHERE project=? ORDER BY revision',(pid,))
 hashes=set()
 for r in history: hashes.update(json.loads(r['manifest']).values())
 members=[m for m in _rs_rows(src,'SELECT * FROM project_members WHERE project=?',(pid,)) if multi and c.execute('SELECT 1 FROM users WHERE id=?',(m['user'],)).fetchone()]
 groups=[g for g in _rs_rows(src,'SELECT * FROM group_projects WHERE project=?',(pid,)) if multi and c.execute('SELECT 1 FROM hub_groups WHERE id=?',(g['grp'],)).fetchone()]
 settings={t:_rs_rows(src,f'SELECT * FROM {t} WHERE project=?',(pid,)) for t in RS_PROJECT_SETTINGS}
 return dict(history=history,hashes=hashes,members=members,groups=groups,settings={t:r for t,r in settings.items() if r},
  memories=_rs_rows(src,'SELECT * FROM memories WHERE project=?',(pid,)) if memories else [],name=_rs_free_name(c,p0['name']),
  head0=_rs_head(src,pid))
def project_restore(source: str,project_id: str,files: bool=True,memories: bool=True,keep_new: bool=False,only_by: str='',confirm: bool=False,_actor=None):
 """Admin (portal), owners: restore one project from a copy (source from restore_sources) without rolling back the rest of the hub.
 Without confirm it changes nothing and says what would change (state preview): the files the restore would add, change back and remove,
 the memories it would add or replace, who changed those files since the copy (changed_by: a key, or a person on a multi-user hub), and
 for a project the hub no longer has, what comes back with it. With confirm=true it restores:
 - a project the hub has: files=true saves the copy's files as one new revision on top of its history (nothing is deleted: the newer
   revisions stay, so the restore can be undone); keep_new=true keeps files made since the copy; only_by (a key id or a person id from
   changed_by) brings back only the files that key or person changed since the copy and nobody else touched. memories=true puts back the
   copy's memories that are missing or differ (newer ones stay; left out with only_by).
 - a project the hub no longer has: it comes back with its history, memories (memories=true), per-file versions, settings and, on a
   multi-user hub, its members and groups that still exist; under its old name unless another project has it.
 A legal hold never stops a restore, because a restore only adds: a memory it replaces is kept as a copy under the hold."""
 for name,v in (('files',files),('memories',memories),('keep_new',keep_new),('confirm',confirm)):
  if not isinstance(v,bool): raise ValueError(f'{name} must be true or false')
 if not isinstance(project_id,str) or not project_id: raise ValueError('Choose the project to restore')
 if not files and not memories: raise ValueError('Choose files, memories or both')
 if not isinstance(only_by,str): raise ValueError('only_by must be a key id or a person id')
 path,desc=_rs_open(source); src=_rs_db(path); by=admin_name(_actor)
 try:
  p0=src.execute('SELECT * FROM projects WHERE id=?',(project_id,)).fetchone()
  if not p0: raise ValueError('That copy has no such project')
  p0=dict(p0); copy=dict(desc,revision=p0['revision'])
  with connect() as c: live=c.execute('SELECT * FROM projects WHERE id=?',(project_id,)).fetchone()
  if live: return _rs_restore_live(src,p0,dict(live),copy,files,memories,keep_new,only_by,confirm,by)
  if not files: raise ValueError('The hub no longer has this project: restore its files to bring it back with its history')
  if only_by or keep_new: raise ValueError('The hub no longer has this project: it comes back whole, so leave keep_new and only_by out')
  return _rs_restore_gone(src,p0,copy,memories,confirm,by)
 finally: src.close()
def _rs_view(p,plan,held,warnings):
 return dict(files=dict(add=_rs_cap(plan['add']),change=_rs_cap(plan['change']),remove=_rs_cap(plan['remove'])),
  memories=dict(add=_rs_cap(plan['mem_add']),replace=_rs_cap(plan['mem_replace'])),changed_by=plan['changed_by'],held=held,warnings=warnings)
def _rs_restore_live(src,p0,live,copy,files,memories,keep_new,only_by,confirm,by):
 pid=p0['id']
 with connect() as c:
  only,only_name=_rs_who(c,src,only_by) if only_by else (None,'')
  plan=_rs_plan_live(c,src,p0,files,memories,keep_new,only); held=project_held(c,pid)
  need=_rs_missing(c,src,[plan['new'][p] for p in plan['add']+plan['change']])
 warnings=[]
 if held and plan['mem_replace']: warnings.append('A legal hold covers this project: the memories the restore replaces are kept as copies under the hold.')
 if live['revision']<p0['revision']: warnings.append(f"The hub's history of this project is shorter than the copy's ({live['revision']} revisions, the copy has {p0['revision']}): check the copy is the one you mean.")
 if only_by and memories: warnings.append(f'Only files {only_name} changed are restored, so memories are left as they are.')
 n=len(plan['add'])+len(plan['change'])+len(plan['remove']); m=len(plan['mem_add'])+len(plan['mem_replace'])
 head=dict(id=pid,name=live['name'],live=True,copy=copy,revision=live['revision'],keep_new=keep_new,only_by=only_by,only_name=only_name,bring_bytes=sum(need.values()))
 if not confirm: return dict(head,state='preview',**_rs_view(live,plan,held,warnings))
 if not n and not m: return dict(head,state='unchanged',files_restored=0,memories_restored=0)
 _rs_bring_all(src,need)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  now=c.execute('SELECT revision FROM projects WHERE id=?',(pid,)).fetchone()
  if not now: raise ValueError('The project was deleted meanwhile: nothing was restored')
  if now[0]!=live['revision']: raise ValueError('Conflict: the project was saved while you looked at the preview. Look again, then restore')
  out=dict(head,state='restored',files_restored=n,memories_restored=m); warnings_out=[]
  if n:
   _check_manifest(plan['new']); _rs_missing(c,src,plan['new'].values())   # every file the new revision names is stored now
   what=', '.join(x for x in (f"{len(plan['add'])} added" if plan['add'] else '',f"{len(plan['change'])} changed back" if plan['change'] else '',
    f"{len(plan['remove'])} removed" if plan['remove'] else '') if x)
   summary=f"Restored files from {copy['name']} (made {_rs_when(copy['made'])}; the copy had revision {p0['revision']}): {what}"+(f', only what {only_name} changed' if only_by else '')
   metadata=dict(summary=summary,prompt='',next_steps='',model='',device='',event_id='',restored_from_copy=copy['name'],copy_revision=p0['revision'],restored_by=by)
   rev=live['revision']+1; warnings_out=_commit(c,pid,rev,metadata,plan['new'],'web'); out['revision']=rev
  ts=time.time()
  for name in plan['mem_add']+plan['mem_replace']: _memory_write(c,pid,name,plan['mem0'][name],False,'web',_memory_row(c,pid,name,False),ts)   # 1.229.0: what it replaces stays as an earlier version
 parts=[x for x in (f"{n} file{'s' if n!=1 else ''}" if n else '',f"{m} memor{'ies' if m!=1 else 'y'}" if m else '') if x]
 _alert('Project restored from a backup',f"{by} restored {' and '.join(parts)} of the project {live['name']} from {copy['where'].lower()} made {_rs_when(copy['made'])}.")
 return dict(out,**answer_details(warnings_out))
def _rs_restore_gone(src,p0,copy,memories,confirm,by):
 pid=p0['id']
 with connect() as c:
  if c.execute('SELECT 1 FROM project_bin WHERE project=?',(pid,)).fetchone(): raise ValueError('This project is in the bin (Projects, More, Bin): bring it back from there, or remove it there first')   # 1.328.0
  plan=_rs_plan_gone(c,src,p0,memories); need=_rs_missing(c,src,plan['hashes'])
 head=dict(id=pid,name=plan['name'],copy_name=p0['name'],live=False,copy=copy,revision=p0['revision'],bring_bytes=sum(need.values()))
 counts=dict(revisions=len(plan['history']),files=len(plan['head0']),memories=len(plan['memories']),members=len(plan['members']),groups=len(plan['groups']))
 warnings=['It comes back without its home computers, key grants, tasks, handoffs, locks or scratchpad: set its home again in its Settings tab if it deploys.']
 if plan['name']!=p0['name']: warnings.append(f"Another project is called {p0['name']} now, so it comes back as {plan['name']}.")
 if not confirm: return dict(head,state='preview',counts=counts,settings=sorted(plan['settings']),warnings=warnings)
 _rs_bring_all(src,need)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if c.execute('SELECT 1 FROM projects WHERE id=?',(pid,)).fetchone(): raise ValueError('The project is back already: look again, then restore')
  plan=_rs_plan_gone(c,src,p0,memories); _rs_missing(c,src,plan['hashes'])
  if c.execute('SELECT COUNT(*) FROM checkpoints WHERE project=?',(pid,)).fetchone()[0]: c.execute('DELETE FROM checkpoints WHERE project=?',(pid,))   # rows left with no project (never under a hold: the project could not have gone)
  c.execute('INSERT INTO projects(id,name,description,revision,updated) VALUES(?,?,?,?,?)',(pid,plan['name'],p0['description'],p0['revision'],time.time()))
  _rs_insert(c,'checkpoints',plan['history'],'OR REPLACE')
  _rs_insert(c,'pruned',_rs_rows(src,'SELECT * FROM pruned WHERE project=?',(pid,)),'OR REPLACE')
  _rs_insert(c,'memories',plan['memories'],'OR REPLACE')
  if memories:   # 1.229.0: with their earlier versions and who wrote them (hubstore/memory_versions.py), when the copy's hub kept them
   _rs_insert(c,'memory_versions',[{k:v for k,v in r.items() if k!='n'} for r in _rs_rows(src,'SELECT * FROM memory_versions WHERE scope=? ORDER BY n',(pid,))])
   _rs_insert(c,'memory_writers',_rs_rows(src,'SELECT * FROM memory_writers WHERE scope=?',(pid,)),'OR REPLACE')
  c.execute('DELETE FROM file_versions WHERE project=?',(pid,))
  _rs_insert(c,'file_versions',_rs_rows(src,'SELECT * FROM file_versions WHERE project=?',(pid,)))
  marks=_marks(c); marks.pop(pid,None); _marks_set(c,marks)   # the background backfill fills in any revision the copy had no versions for
  for t,rows in plan['settings'].items(): _rs_insert(c,t,rows,'OR REPLACE')
  _rs_insert(c,'project_members',plan['members']); _rs_insert(c,'group_projects',plan['groups'])
  _index_files(c,pid,p0['revision'],plan['head0'])
 _alert('Project brought back from a backup',f"{by} brought back the deleted project {plan['name']} ({counts['revisions']} revision{'s' if counts['revisions']!=1 else ''}) from {copy['where'].lower()} made {_rs_when(copy['made'])}.")
 return dict(head,state='restored',counts=counts)

# ---- one person -------------------------------------------------------------------------------------------------------------------------
def _rs_plan_person(c,src,u0):
 user=u0['id']; live=c.execute('SELECT * FROM users WHERE id=?',(user,)).fetchone(); live=dict(live) if live else None
 blocked=[]
 if not live:
  other=c.execute('SELECT 1 FROM users WHERE name=? COLLATE NOCASE',(u0['name'],)).fetchone()
  if other: blocked.append(f"Another person is called {u0['name']} on this hub now: rename them first (Settings, People).")
  if c.execute('SELECT COUNT(*) FROM users').fetchone()[0]>=MAX_PEOPLE: blocked.append(f'A hub holds up to {MAX_PEOPLE} people.')
 add,change,gone=[],[],[]
 for m in _rs_rows(src,'SELECT m.project,m.role,p.name FROM project_members m LEFT JOIN projects p ON p.id=m.project WHERE m.user=?',(user,)):
  p=c.execute('SELECT name FROM projects WHERE id=?',(m['project'],)).fetchone()
  if not p: gone.append(m['name'] or m['project']); continue
  now=c.execute('SELECT role FROM project_members WHERE project=? AND user=?',(m['project'],user)).fetchone() if live else None
  if not now: add.append(dict(project=m['project'],name=p[0],role=m['role']))
  elif now[0]!=m['role']: change.append(dict(project=m['project'],name=p[0],role=m['role'],was=now[0]))
 gadd,ggone=[],[]
 for g in _rs_rows(src,'SELECT g.grp,g.source,g.added,h.name FROM group_members g LEFT JOIN hub_groups h ON h.id=g.grp WHERE g.user=?',(user,)):
  h=c.execute('SELECT name FROM hub_groups WHERE id=?',(g['grp'],)).fetchone()
  if not h: ggone.append(g['name'] or g['grp']); continue
  if not live or not c.execute('SELECT 1 FROM group_members WHERE grp=? AND user=?',(g['grp'],user)).fetchone(): gadd.append(dict(group=g['grp'],name=h[0],source=g['source'],added=g['added']))
 rule=_rs_rows(src,'SELECT * FROM guardrail_rules WHERE subject=?',('person:'+user,))
 rule=rule if rule and not c.execute('SELECT 1 FROM guardrail_rules WHERE subject=?',('person:'+user,)).fetchone() else []
 role=u0['role'] if not live or live['role']!=u0['role'] else None
 provisioned=bool(_rs_rows(src,'SELECT 1 FROM scim_users WHERE user=?',(user,)) or _rs_rows(c,'SELECT 1 FROM scim_users WHERE user=?',(user,)))
 return dict(live=live,blocked=blocked,add=add,change=change,gone=gone,groups=gadd,groups_gone=ggone,rule=rule,role=role,provisioned=provisioned)
def person_restore(source: str,user: str,confirm: bool=False,_actor=None):
 """Admin (portal), multi-user hubs, owners: restore one person's place on the hub from a copy (source from restore_sources). Without
 confirm it changes nothing and says what would change (state preview) and what stops it (blocked). With confirm=true: their account if
 the hub no longer has it (it comes back switched off), their hub role, their project memberships and roles and their group memberships as
 the copy had them (for projects and groups the hub still has), and their guardrail rule if they have none now. Nothing they have now is
 taken away, and someone switched off stays off. Never brought back: keys, sign-in links and sessions, an admin role, alert destinations,
 budgets and quotas; an owner gives those again on purpose."""
 if not isinstance(confirm,bool): raise ValueError('confirm must be true or false')
 if not isinstance(user,str) or not user: raise ValueError('Choose the person to restore')
 with connect() as c:
  if not _multi(c): raise ValueError('Restoring a person is for a hub for more than one person (Settings, Teamwork, Hub mode)')
 path,desc=_rs_open(source); src=_rs_db(path); by=admin_name(_actor)
 try:
  u0=_rs_rows(src,'SELECT * FROM users WHERE id=?',(user,))
  if not u0: raise ValueError('That copy has no such person')
  u0=u0[0]
  with connect() as c: plan=_rs_plan_person(c,src,u0); held=person_held(c,user)
  live=plan['live']; name=live['name'] if live else u0['name']
  warnings=['Their keys, sign-in links, admin role, alert destinations, budgets and quotas are never restored: give them again in Settings, People if they need them.']
  if not live: warnings.insert(0,f'{name} comes back switched off: switch them on in Settings, People when you mean to.')
  elif live['disabled']: warnings.insert(0,f'{name} is switched off now and stays off.')
  if plan['provisioned']: warnings.append('Your identity provider provisions this person: its next sync may change their groups again.')
  if plan['gone'] or plan['groups_gone']: warnings.append('Projects and groups the hub no longer has are left out: '+', '.join((plan['gone']+plan['groups_gone'])[:20])+'.')
  head=dict(id=user,name=name,live=bool(live),copy=desc,held=held,role=dict(copy=u0['role'],now=live['role'] if live else None),
   memberships=dict(add=plan['add'][:RS_SHOWN],change=plan['change'][:RS_SHOWN],count=len(plan['add'])+len(plan['change'])),
   groups=plan['groups'][:RS_SHOWN],guardrail=bool(plan['rule']),blocked=plan['blocked'],warnings=warnings)
  if not confirm: return dict(head,state='preview')
  if plan['blocked']: raise ValueError(plan['blocked'][0])
  if live and not plan['role'] and not plan['add'] and not plan['change'] and not plan['groups'] and not plan['rule']: return dict(head,state='unchanged')
  with connect() as c:
   c.execute('BEGIN IMMEDIATE')
   plan=_rs_plan_person(c,src,u0)
   if plan['blocked']: raise ValueError(plan['blocked'][0])
   if bool(plan['live'])!=bool(live): raise ValueError('The person was added or deleted meanwhile: look again, then restore')
   now=time.time()
   if not live: c.execute('INSERT INTO users(id,name,role,disabled,created,note) VALUES(?,?,?,?,?,?)',(user,u0['name'],u0['role'],now,u0['created'],u0.get('note') or ''))
   elif plan['role']: c.execute('UPDATE users SET role=? WHERE id=?',(plan['role'],user))
   for m in plan['add']: c.execute('INSERT OR IGNORE INTO project_members(project,user,role,added) VALUES(?,?,?,?)',(m['project'],user,m['role'],now))
   for m in plan['change']: c.execute('UPDATE project_members SET role=? WHERE project=? AND user=?',(m['role'],m['project'],user))
   for g in plan['groups']: c.execute('INSERT OR IGNORE INTO group_members(grp,user,source,added) VALUES(?,?,?,?)',(g['group'],user,g['source'] or 'hand',now))
   _rs_insert(c,'guardrail_rules',plan['rule'])
 finally: src.close()
 _alert('Person restored from a backup',f"{by} restored {name}'s account and access from {desc['where'].lower()} made {_rs_when(desc['made'])}"+(' (they came back switched off).' if not live else '.'))
 return dict(head,state='restored')
