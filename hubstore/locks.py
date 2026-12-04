"""File and section locks, with who holds each (docs/design-teamwork.md, subtask 2).

A lock claims a whole file, a folder (a path ending in /: every file under it) or a section of a text file (start_line to end_line, or a
Markdown heading's section) for a while. It names its holder (hubstore/holders.py: the key, its agent session and agent) and ends when it is
released, when it expires, when the owner breaks it, or (setting release_on_stop) when its session reports stopped to agent_status.

Saves are checked here through hubstore/save_hooks.py (revisions._commit calls the check before writing a revision): only files whose hash
changes, and only locks held by someone else. The teamwork setting `locks` decides what a touched lock does: off (nothing, and no new locks),
warn (the save goes through and its answer says whose locks it touched) or enforce (the save is refused with the holder, note and expiry).
The portal owner's saves, and the hub's own (a notes merge), are never refused, only warned. After a save, sections are moved with their text (difflib opcodes) and the saver's
own locks on the files it changed are renewed; a section whose every line was removed becomes `lost`, and its holder hears about it (and
about a broken lock) on their next call. Expired locks end lazily on every call and in the background tick; ended ones are kept 7 days."""
import hashlib, json, os, re, time
from hubstore.briefing import register_source
from hubstore.db import connect
from hubstore.formats import _cut, clean_path
from hubstore.holds import HELD_PROJECTS, rt_days
from hubstore.holders import _key_label, holder as _holder, same_holder
from hubstore.lookups import project
from hubstore.notify_events import alert_lock_broken, alert_lock_refused
from hubstore.save_hooks import Refused, register_after, register_check
from hubstore.teamwork import _teamwork_values
from hubstore.textpatch import line_opcodes
from hubstore.users import _audit, _may_break
from hubstore import agent_status as _agent_status

MAX_PER_CALL=50; MAX_ACTIVE=1000; NOTE_MAX=300; REASON_MAX=300; KEEP_ENDED_DAYS=7; WAIT_MAX=45; WAIT_STEP=1.5
MAX_SECTION_TEXT=2*1024*1024   # larger files are not diffed: a section lock on one counts as a whole-file lock
ENDED=('released','expired','broken','lost')
HEADING_RE=re.compile(r'^(#{1,6})[ \t]+(.*?)[ \t#]*$')
FENCE_RE=re.compile(r'^\s*(```|~~~)')

def _now(): return time.time()
def _text(c,h):
 """A file's text, or None when it is absent, binary, too large or stored in parts."""
 if not h: return None
 r=c.execute('SELECT length(data) FROM blobs WHERE hash=?',(h,)).fetchone()
 if not r or r[0] is None or r[0]>MAX_SECTION_TEXT: return None
 data=c.execute('SELECT data FROM blobs WHERE hash=?',(h,)).fetchone()[0]
 if data is None or b'\x00' in bytes(data): return None   # a NUL byte: binary, as patch_files decides
 try: return bytes(data).decode('utf-8')
 except (UnicodeDecodeError,TypeError): return None
def _lines(text): return text.splitlines(keepends=True)
def _section_hash(lines,start,end): return hashlib.sha256(''.join(lines[start-1:end]).encode('utf-8')).hexdigest()
def _latest(c,project_id,p=None):
 p=p or project(c,project_id)
 r=c.execute('SELECT manifest FROM checkpoints WHERE project=? AND revision=?',(project_id,p['revision'])).fetchone()
 return p['revision'],(json.loads(r[0]) if r else {})

def _heading_section(lines,heading):
 """(start, end) of a Markdown heading's section: the heading line through the line before the next heading of the same or higher level.
 Headings inside fenced code blocks don't count. `heading` may be given with or without its #s; it must name exactly one heading."""
 want=HEADING_RE.match(heading.strip()); want_level=len(want.group(1)) if want else 0
 want_text=(want.group(2) if want else heading.strip().lstrip('#').strip()).casefold()
 found=[]; fenced=False; heads=[]
 for i,line in enumerate(lines,1):
  if FENCE_RE.match(line): fenced=not fenced; continue
  m=None if fenced else HEADING_RE.match(line.rstrip('\r\n'))
  if m: heads.append((i,len(m.group(1)),m.group(2).casefold()))
 for i,level,text in heads:
  if text==want_text and (not want_level or level==want_level): found.append((i,level))
 if not found: raise ValueError(f'No heading {heading.strip()!r} in this file')
 if len(found)>1: raise ValueError(f'The heading {heading.strip()!r} appears {len(found)} times: lock it by start_line and end_line instead')
 start,level=found[0]
 end=next((i-1 for i,lv,_ in heads if i>start and lv<=level),len(lines))
 return start,end

def _view(r,me=None):
 out=dict(id=r['id'],project=r['project'],path=r['path'],kind=r['kind'],folder=r['path'].endswith('/'),
  holder=dict(label=r['key_label'],session=r['session'],agent=r['agent'],user=r['user']),note=r['note'],minutes=r['minutes'],
  acquired=r['acquired'],expires=r['expires'],renewed=r['renewed'],state=r['state'])
 if r['kind']=='section': out.update(start_line=r['start_line'],end_line=r['end_line'],heading=r['heading'],anchor_revision=r['anchor_revision'])
 if r['state']!='active': out.update(ended=r['ended'],ended_by=r['ended_by'],end_reason=r['end_reason'])
 if me is not None: out['mine']=same_holder(_lock_holder(r),me)[0]
 return out
def _lock_holder(r): return dict(key=r['key'],session=r['session'])
def _where(r):
 if r['kind']=='section': return f"{r['path']} lines {r['start_line']}-{r['end_line']}"+(f" ({r['heading']})" if r['heading'] else '')
 return r['path']+(' (folder)' if r['path'].endswith('/') else '')
def _who(r):
 return r['key_label']+(f", {r['agent']}" if r['agent'] else '')+(f", session {r['session']}" if r['session'] else '')
def _until(ts): return time.strftime('%H:%M UTC',time.gmtime(ts))
def _expire(c,project_id=None,now=None):
 """End the locks whose time ran out (lazily, on every call, and in the background tick)."""
 now=now or _now()
 q="UPDATE locks SET state='expired',ended=expires,ended_by='expired' WHERE state='active' AND expires<=?"
 c.execute(q+(' AND project=?' if project_id else ''),(now,project_id) if project_id else (now,))
def _active(c,project_id):
 return c.execute("SELECT * FROM locks WHERE project=? AND state='active' ORDER BY path,start_line",(project_id,)).fetchall()
def _notices(c,project_id,me):
 """The caller's own locks that were lost or broken and they have not heard about yet: told once, then marked."""
 out=[]
 for r in c.execute("SELECT * FROM locks WHERE project=? AND state IN ('lost','broken') AND told=0",(project_id,)).fetchall():
  if not same_holder(_lock_holder(r),me)[0]: continue
  if r['state']=='lost': out.append(f"Your lock on {r['path']} (lines {r['start_line']}-{r['end_line']}) was lost: a save removed every line of that section.")
  else: out.append(f"Your lock on {_where(r)} was broken by "+('the owner' if r['ended_by'] in ('owner','') else r['ended_by'])+(f": {r['end_reason']}" if r['end_reason'] else '.'))
  c.execute('UPDATE locks SET told=1 WHERE id=?',(r['id'],))
 return out

# ---- Overlap: does one lock (or a change to a file) reach another? ----
def _paths_overlap(a,b):
 if a==b: return True
 if a.endswith('/') and b.startswith(a): return True
 if b.endswith('/') and a.startswith(b): return True
 return False
def _locks_overlap(a,b):
 """a and b are dicts with path, kind, start_line, end_line."""
 if not _paths_overlap(a['path'],b['path']): return False
 if a['kind']=='section' and b['kind']=='section' and a['path']==b['path']:
  return a['start_line']<=b['end_line'] and b['start_line']<=a['end_line']
 return True
def _covers(r,path): return r['path']==path or (r['path'].endswith('/') and path.startswith(r['path']))
def _opcodes(old,new): return line_opcodes(old,new)   # None: too repetitive to compare in time (hubstore/textpatch.py)
def _touches_section(ops,start,end):
 """A changed or deleted line inside lines start..end (1-based), or a line inserted strictly inside them."""
 s0,e0=start-1,end-1
 for tag,i1,i2,_,_ in ops:
  if tag=='equal': continue
  if tag=='insert':
   if s0<i1<=e0: return True
  elif i1<=e0 and i2-1>=s0: return True
 return False
def _moved_section(ops,start,end):
 """Where lines start..end (1-based) of the old text are in the new text, or None when every line of them was removed."""
 s0,e0=start-1,end-1; got=[]
 for tag,i1,i2,j1,j2 in ops:
  if tag=='equal':
   lo,hi=max(i1,s0),min(i2-1,e0)
   if lo<=hi: got+=[j1+(lo-i1),j1+(hi-i1)]
  elif tag=='replace':
   if i1<=e0 and i2-1>=s0 and j2>j1: got+=[j1,j2-1]
  elif tag=='insert':
   if s0<i1<=e0 and j2>j1: got+=[j1,j2-1]
 return (min(got)+1,max(got)+1) if got else None

# ---- The save check and the after-save hook (hubstore/save_hooks.py) ----
@register_check
def _check(c,project_id,base,new,holder,settings):
 """Before a save: the locks of others on the files it changes. Warn or refuse, by the `locks` setting; the portal owner and the hub itself are only warned."""
 mode=settings.get('locks','warn')
 changed=sorted(p for p in set(base)|set(new) if base.get(p)!=new.get(p))
 notes=_notices(c,project_id,holder) if holder and holder.get('key') else []
 if mode=='off' or not changed: return notes
 _expire(c,project_id); rows=_active(c,project_id)
 if not rows: return notes
 touched=[]; same_warn=''; texts={}
 for r in rows:
  paths=[p for p in changed if _covers(r,p)]
  if not paths: continue
  same,warn=same_holder(_lock_holder(r),holder)
  if same: same_warn=same_warn or warn; continue
  for path in paths:
   if r['kind']=='section' and path in base and path in new:
    if path not in texts: texts[path]=(_text(c,base[path]),_text(c,new[path]))
    old,now_=texts[path]
    ops=_opcodes(_lines(old),_lines(now_)) if old is not None and now_ is not None else None
    if ops is not None and not _touches_section(ops,r['start_line'],r['end_line']): continue
   touched.append((r,path)); break
 if same_warn: notes.append(same_warn)
 if not touched: return notes
 lines=[f"{_where(r)} is locked by {_who(r)} until {_until(r['expires'])}"+(f": {r['note']}" if r['note'] else '') for r,_ in touched]
 if mode=='enforce' and (holder or {}).get('key') not in ('web',''):   # the portal owner and the hub's own saves (notes merges) are only warned
  r,path=touched[0]; alert_lock_refused(c,project_id,path,r['key_label'])
  raise Refused(f'Locked: nothing saved. {len(touched)} lock(s) held by others cover what this save changes: '+'; '.join(lines)+
   '. Wait for them to be released (locks_list shows when they expire), ask their holder, or save only the other files.',
   {'locks':[dict(_view(r),touched_path=path) for r,path in touched]})
 return notes+['Touches a lock held by someone else: '+line for line in lines]
@register_after
def _after(c,project_id,revision,old,new,holder):
 """After a save: move each section with its text, mark sections whose lines were all removed as lost, renew the saver's locks it used."""
 changed={p for p in set(old)|set(new) if old.get(p)!=new.get(p)}
 if not changed: return
 now=_now(); texts={}
 for r in c.execute("SELECT * FROM locks WHERE project=? AND state='active'",(project_id,)).fetchall():
  paths=[p for p in changed if _covers(r,p)]
  if not paths: continue
  if holder and same_holder(_lock_holder(r),holder)[0] and r['expires']>now:
   c.execute('UPDATE locks SET expires=?,renewed=? WHERE id=?',(max(r['expires'],now+r['minutes']*60),now,r['id']))
  if r['kind']!='section': continue
  path=r['path']
  if path not in new:
   c.execute("UPDATE locks SET state='lost',ended=?,ended_by='save',end_reason='the file was deleted' WHERE id=?",(now,r['id'])); continue
  if path not in old: continue
  if path not in texts: texts[path]=(_text(c,old[path]),_text(c,new[path]))
  a,b=texts[path]
  if a is None or b is None: continue   # binary or too large now: the section keeps its lines
  la,lb=_lines(a),_lines(b)
  ops=_opcodes(la,lb)
  if ops is None: continue   # too repetitive to follow the lines in time: the section keeps its lines
  moved=_moved_section(ops,r['start_line'],r['end_line'])
  if moved is None:
   c.execute("UPDATE locks SET state='lost',ended=?,ended_by='save',end_reason='a save removed every line of the section' WHERE id=?",(now,r['id'])); continue
  c.execute('UPDATE locks SET start_line=?,end_line=?,anchor_revision=?,anchor_hash=? WHERE id=?',(moved[0],moved[1],revision,_section_hash(lb,*moved),r['id']))

# ---- Tools ----
def _wanted(c,item,manifest,revision):
 """One requested lock, checked: dict(path, kind, start_line, end_line, heading, note, anchor_hash)."""
 if not isinstance(item,dict): raise ValueError('Each lock is an object with a path')
 path=item.get('path')
 if not isinstance(path,str) or not path.strip(): raise ValueError('Each lock needs a path')
 note=item.get('note','') or ''
 if not isinstance(note,str): raise ValueError('note must be text')
 note=_cut(' '.join(note.split()),NOTE_MAX)
 start,end,heading=item.get('start_line'),item.get('end_line'),item.get('heading') or ''
 for name,v in (('start_line',start),('end_line',end)):
  if v is not None and (isinstance(v,bool) or not isinstance(v,int) or v<1): raise ValueError(f'{name} must be a whole number of at least 1')
 if not isinstance(heading,str): raise ValueError('heading must be text')
 if path.endswith('/'):
  if start is not None or end is not None or heading: raise ValueError('A folder is locked as a whole: no lines or heading')
  return dict(path=clean_path(path.rstrip('/'))+'/',kind='file',start_line=None,end_line=None,heading='',note=note,anchor_hash='')
 path=clean_path(path)
 if start is None and end is None and not heading: return dict(path=path,kind='file',start_line=None,end_line=None,heading='',note=note,anchor_hash='')
 if heading and (start is not None or end is not None): raise ValueError('Lock a section by its heading or by its lines, not both')
 if start is None and not heading: raise ValueError('A section lock needs start_line (end_line defaults to it)')
 text=_text(c,manifest.get(path))
 if text is None: raise ValueError(f'{path}: a section lock needs an existing text file; lock the whole file instead' if path not in manifest else f'{path} is binary, very large or stored in parts: lock the whole file instead')
 lines=_lines(text)
 if heading: start,end=_heading_section(lines,_cut(heading,200))
 end=start if end is None else end
 if end<start: raise ValueError('end_line comes before start_line')
 if end>len(lines): raise ValueError(f'{path} has {len(lines)} lines: end_line {end} is past its end')
 return dict(path=path,kind='section',start_line=start,end_line=end,heading=_cut(heading.strip(),200),note=note,anchor_hash=_section_hash(lines,start,end))
def _minutes(minutes,settings):
 longest=settings['lock_max']
 if minutes is None: return min(settings['lock_minutes'],longest),''
 if isinstance(minutes,bool) or not isinstance(minutes,(int,float)) or minutes<=0: raise ValueError('minutes must be a number above 0')
 if minutes>longest: return longest,f'A lock lasts at most {longest} minutes on this hub: yours lasts {longest}.'
 return max(1,int(round(minutes))),''
def _try(project_id,locks,minutes,me):
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); p=project(c,project_id); settings=_teamwork_values(c)
  if settings['locks']=='off': raise ValueError('Locks are off on this hub (Settings, Teamwork): nothing to lock')
  length,warn=_minutes(minutes,settings)
  revision,manifest=_latest(c,project_id,p); now=_now(); _expire(c,project_id,now)
  wanted=[_wanted(c,item,manifest,revision) for item in locks]
  for i,a in enumerate(wanted):
   for b in wanted[i+1:]:
    if _locks_overlap(a,b): raise ValueError(f"Two of the locks asked for overlap ({_where(a)} and {_where(b)}): ask for each part once")
  rows=_active(c,project_id); blocked=[]; renew=[]; warnings=[warn] if warn else []
  for w in wanted:
   for r in rows:
    if not _locks_overlap(w,r): continue
    same,why=same_holder(_lock_holder(r),me)
    if same:
     if why and why not in warnings: warnings.append(why)
     if (r['path'],r['kind'],r['start_line'],r['end_line'])==(w['path'],w['kind'],w['start_line'],w['end_line']): renew.append((w,r))
     continue
    blocked.append(dict(path=w['path'],**({'start_line':w['start_line'],'end_line':w['end_line']} if w['kind']=='section' else {}),
     held_by=_view(r)['holder'],lock_id=r['id'],where=_where(r),note=r['note'],expires=r['expires']))
  notices=_notices(c,project_id,me)
  if blocked: return dict(ok=False,blocked=blocked,**({'notices':notices} if notices else {}))
  renewed={id(w):r for w,r in renew}
  if len(rows)+len(wanted)-len(renewed)>MAX_ACTIVE: raise ValueError(f'This project already has {len(rows)} active locks: release some first')
  out=[]
  for w in wanted:
   r=renewed.get(id(w)); expires=now+length*60
   if r:
    c.execute('UPDATE locks SET expires=?,renewed=?,minutes=?,note=CASE WHEN ?<>\'\' THEN ? ELSE note END,session=CASE WHEN session=\'\' THEN ? ELSE session END WHERE id=?',
     (expires,now,length,w['note'],w['note'],me['session'],r['id']))
    lock_id=r['id']
   else:
    lock_id='lk_'+os.urandom(9).hex()
    c.execute('INSERT INTO locks(id,project,path,kind,start_line,end_line,heading,anchor_revision,anchor_hash,key,key_label,session,agent,user,note,minutes,acquired,expires) '
     'VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(lock_id,project_id,w['path'],w['kind'],w['start_line'],w['end_line'],w['heading'],
     revision if w['kind']=='section' else None,w['anchor_hash'],me['key'],me['label'],me['session'],me['agent'],me['user'],w['note'],length,now,expires))
   out.append(_view(c.execute('SELECT * FROM locks WHERE id=?',(lock_id,)).fetchone()) | {'renewed_lock':bool(r)})
  return dict(ok=True,locks=out,expires=now+length*60,minutes=length,revision=revision,**({'warnings':warnings} if warnings else {}),**({'notices':notices} if notices else {}))
def lock_files(project_id: str,locks: list[dict],minutes: float | None=None,session: str='',agent: str='',wait_seconds: float=0,auth: str=''):
 """Claim files, folders or sections of a project so others don't change them while you work. All or nothing. Each lock: {path} for a whole
 file (it may not exist yet: that claims a new file), {path ending in /} for every file under a folder, {path, start_line, end_line} (1-based,
 inclusive) or {path, heading} (a Markdown heading's section) for part of a text file, each with an optional note saying what you are doing.
 minutes: how long (default and longest are hub settings, 15 and 120 unless the owner changed them). Taking a lock you already hold renews it,
 and a save of yours that changes a locked file renews its lock. Pass session (your agent_status id) and agent, so your locks are yours alone
 and end when you report stopped. Returns ok=true with each lock's id and expiry, or ok=false with what is in the way: who holds it, their note
 and when it expires; wait_seconds (0 to 45) keeps trying meanwhile. Release them with unlock_files when you are done. Sections follow their
 text when others save; notices tells you once when one of yours was lost (all its lines removed) or broken by the owner."""
 if not isinstance(locks,list) or not locks: raise ValueError('locks is a list of at least one {path, ...}')
 if len(locks)>MAX_PER_CALL: raise ValueError(f'At most {MAX_PER_CALL} locks per call')
 if isinstance(wait_seconds,bool) or not isinstance(wait_seconds,(int,float)): raise ValueError('wait_seconds must be a number')
 me=_holder(auth,session,agent); deadline=time.monotonic()+max(0.0,min(float(wait_seconds),WAIT_MAX))
 while True:
  got=_try(project_id,locks,minutes,me)
  if got['ok'] or time.monotonic()+WAIT_STEP>deadline: return got
  time.sleep(WAIT_STEP)
def unlock_files(project_id: str,lock_ids: list[str] | None=None,paths: list[str] | None=None,session: str='',auth: str=''):
 """Release your own locks in a project: by lock_ids, by paths (a file, or a folder ending in /: the locks on exactly that path), or, with
 neither, every lock you hold there. Locks held by others are left alone and listed in not_yours (the owner can break them in the portal)."""
 for name,v in (('lock_ids',lock_ids),('paths',paths)):
  if v is not None and (not isinstance(v,list) or len(v)>MAX_ACTIVE or any(not isinstance(x,str) for x in v)): raise ValueError(f'{name} is a list of text')
 me=_holder(auth,session); now=_now()
 want_paths=[clean_path(p.rstrip('/'))+'/' if p.endswith('/') else clean_path(p) for p in paths or []]
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); project(c,project_id); _expire(c,project_id,now)
  rows=_active(c,project_id); released=[]; not_yours=[]
  ids=set(lock_ids or []); found=set()
  for r in rows:
   if lock_ids or paths:
    if r['id'] not in ids and r['path'] not in want_paths: continue
    found.add(r['id']); found.add(r['path'])
   if not same_holder(_lock_holder(r),me)[0]:
    if lock_ids or paths: not_yours.append(dict(id=r['id'],where=_where(r),held_by=_who(r)))
    continue
   c.execute("UPDATE locks SET state='released',ended=?,ended_by='holder' WHERE id=?",(now,r['id'])); released.append(r['id'])
  missing=sorted((ids|set(want_paths))-found)
  notices=_notices(c,project_id,me)
 return dict(released=released,**({'not_yours':not_yours} if not_yours else {}),**({'not_found':missing} if missing else {}),**({'notices':notices} if notices else {}))
def locks_list(project_id: str,include_ended: bool=False,session: str='',auth: str=''):
 """The locks in a project, newest first: what each covers (path, or lines of a section, with its heading), who holds it (key label, agent,
 session), its note and when it expires. include_ended adds the locks that ended in the last 7 days (released, expired, broken or lost).
 Pass session to have yours marked mine=true and to hear once about your locks that were lost or broken."""
 if not isinstance(include_ended,bool): raise ValueError('include_ended must be true or false')
 me=_holder(auth,session)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); project(c,project_id); _expire(c,project_id)
  q="SELECT * FROM locks WHERE project=?"+('' if include_ended else " AND state='active'")+" ORDER BY state='active' DESC,COALESCE(ended,acquired) DESC LIMIT 500"
  rows=[_view(r,me) for r in c.execute(q,(project_id,)).fetchall()]
  notices=_notices(c,project_id,me) if session else []
  settings=_teamwork_values(c)
 return dict(project=project_id,mode=settings['locks'],locks=rows,**({'notices':notices} if notices else {}))
def lock_break(project_id: str,lock_id: str,reason: str='',auth: str=''):
 """End someone's lock now, for example when its agent was closed without releasing it. The portal may always. On a multi-user hub whose
 owner chose "project maintainers too" (lock_break_by), a project maintainer's key may too (the hub names the caller); the owner's own keys and
 agents break locks only in the portal. Audit-logged; its holder is told on their next call, and the "lock broken" alert goes out when the
 owner turned it on."""
 if not isinstance(reason,str): raise ValueError('reason must be text')
 reason=_cut(' '.join(reason.split()),REASON_MAX)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); project(c,project_id); _may_break(c,auth,project_id); _expire(c,project_id)
  r=c.execute('SELECT * FROM locks WHERE id=? AND project=?',(lock_id,project_id)).fetchone()
  if not r: raise ValueError('No such lock in this project')
  if r['state']!='active': raise ValueError(f"This lock already ended ({r['state']})")
  by='owner' if not auth or auth=='web' else _key_label(c,auth)[:120]
  c.execute("UPDATE locks SET state='broken',ended=?,ended_by=?,end_reason=? WHERE id=?",(_now(),by,reason,lock_id))
  if by!='owner': _audit(c,'lock_break',f"{project_id}: {r['path']}",by)   # the portal's own breaks are logged by the server
  out=_view(c.execute('SELECT * FROM locks WHERE id=?',(lock_id,)).fetchone())
 alert_lock_broken(project_id,r['path'],r['key_label'])
 return out
def locks_tick():
 """Background: end expired locks, forget ended ones after 7 days and those of deleted projects."""
 with connect() as c:
  _expire(c)
  c.execute(f"DELETE FROM locks WHERE state<>'active' AND ended<? AND project NOT IN {HELD_PROJECTS}",(_now()-rt_days(c,'activity')*86400,))   # 1.55.0: activity retention, legal holds
  c.execute('DELETE FROM locks WHERE project NOT IN (SELECT id FROM projects)')

# ---- Agents now and agent_status: a stopped session's locks end; the list shows how many each session holds ----
def _release_stopped(device_id,session):
 if not session: return   # a session that sent no id can't be told apart from the others on its key
 with connect() as c:
  if _teamwork_values(c)['release_on_stop']!='on': return
  c.execute("UPDATE locks SET state='released',ended=?,ended_by='agent stopped' WHERE state='active' AND key=? AND session=?",(_now(),device_id,session))
def _count_listed(c,rows):
 counts={(k,s):n for k,s,n in c.execute("SELECT key,session,count(*) FROM locks WHERE state='active' AND expires>? GROUP BY key,session",(_now(),))}
 for row in rows: row['locks']=counts.get((row['client'],row['session']),0)
_agent_status.STOPPED.append(_release_stopped); _agent_status.LISTED.append(_count_listed)

# ---- brief_me: the project's active locks, so an agent sees them in its first brief ----
def _brief_locks(c,project_id,q,item_max):
 if not project_id: return []
 now=_now()
 rows=c.execute("SELECT * FROM locks WHERE project=? AND state='active' AND expires>? ORDER BY path,start_line LIMIT 40",(project_id,now)).fetchall()
 if not rows: return []
 text='\n'.join(f"{_where(r)}: {_who(r)}, until {_until(r['expires'])}"+(f" ({r['note']})" if r['note'] else '') for r in rows)
 return [dict(title=f'Locks held now ({len(rows)}{"+" if len(rows)==40 else ""})',text=text+'\nAsk for your own with lock_files; a save that touches these is '+
  {'warn':'answered with a warning','enforce':'refused'}.get(_teamwork_values(c)['locks'],'not checked')+'.',ref='locks_list',score=1,pinned=True)]
register_source('teamwork','Teamwork',0.1,_brief_locks,before='skills')
