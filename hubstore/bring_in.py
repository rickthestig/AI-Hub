"""Bring in (hub 1.250.0; docs/bring-in.md, static/js/bring-in.js, static/js/bring-in-read.js): rules and chats a person already has, picked one by one
and saved as memories.

The files are read in the person's browser and never come here whole. What comes is the pieces the person is checking, to compare them with the
memories that are there (bring_in_check, which writes nothing), and then the ones they ticked (bring_in_save). A piece can hold words planted by whoever wrote
the file, and a memory reaches every agent, so a piece is data until a person saves it: nothing here saves by itself, and each answer says what looks planted.

- bring_in_files: where rules may go for the caller, and the rule files (CLAUDE.md, AGENTS.md, .cursor/rules and so on) in the projects they may
  read, by name only. Their text comes through read_file.
- bring_in_check: for up to BI_CHECK_MAX pieces what saving each would do (memory_import's dry run) and the nearest memory in its place or hub-wide.
  Looking for planted words and comparing each have a time (BI_LOOK_SECONDS, BI_ALIKE_SECONDS); a piece it did not suffice for says so (a caution with
  unread, not_compared), so that the page never ticks it by itself.
- bring_in_save: up to MK_BATCH_MAX pieces through memory_save, as any save: secret checks, kept earlier versions, limits. Everything it wrote comes
  under one undo value (undo_kind 'bring_in'): added ones go, replaced ones get their text back, one changed since stays and is named.
- On a person's own page (hubweb/bring_ops.py me_bring_in_*) every piece is judged by access.authorize as their own memory_save would be: their role,
  protected projects, guardrails, and the review of hub-wide memories, so an answer can say that one waits for a yes.

No table. Undo is the person's who saved, for an hour, and asks again whether they may delete there now."""
import re, sqlite3, time
from hubstore.access import _readable, authorize
from hubstore.blobs import _sizes
from hubstore.db import connect
from hubstore.faults import db_answer
from hubstore.holds import hold_refuse
from hubstore.lookups import _admin, _manifest, _multi_user
from hubstore.memory import _memory_base, _memory_drop, _memory_row, _memory_write, memory_save
from hubstore.memory_keep import MK_BATCH_MAX, _mk_import_item, _mk_item, _mk_row
from hubstore import planted as _pt
from hubstore.planted_marks import planted_look, planted_plain
from hubstore.policy import Forbidden
from hubstore.review_rules import review_waits
from hubstore.secret_checks import secret_gate
from hubstore.undo import undo_keep, undo_kind

BI_CHECK_MAX=100      # pieces one bring_in_check looks at
BI_FILES_MAX=400      # rule files one answer names
BI_NEAR=0.5           # share of words two texts have in common to be shown as nearly the same
BI_MEANING=0.8        # similarity by meaning that counts as nearly the same (searching finds far looser ones)
BI_MEANING_SECONDS=1.0
BI_ALIKE_SECONDS=3.0  # CPU time one call gives to comparing words
BI_LOOK_SECONDS=8.0   # and to looking for planted words; one piece gets hubstore/planted.py LOOK_SECONDS of it
BI_BUSY=2             # pieces in a row the database may refuse before a save tries no more
BI_SHOWN=4000         # characters of the memory that is there shown beside a piece
_BI_NAMES={'claude.md','claude.local.md','agents.md','agents.override.md','gemini.md','.cursorrules','.windsurfrules','.clinerules','copilot-instructions.md'}
_BI_FOLDERS=re.compile(r'(?:^|/)(?:\.cursor/rules|\.windsurf/rules|\.clinerules|\.claude/rules|\.github/instructions)/(?:[^/]+/)*[^/]+\.(?:md|mdc)$',re.I)
_BI_WORD=re.compile(r'\w{3,}')

def bring_in_is_rules(path):
 """Whether a file of a project is one that an agent tool reads its rules from, by its name and place."""
 return path.rsplit('/',1)[-1].lower() in _BI_NAMES or path.lower().endswith('.mdc') or bool(_BI_FOLDERS.search(path))

def _bi_may(key,project_id,hub_wide):
 """Whether this key may save a memory there now (always for the portal)."""
 if _admin(key): return True
 try: authorize(key,'memory_save',dict(project_id=project_id,hub_wide=hub_wide)); return True
 except Forbidden: return False
def bring_in_files_of(key,project_id=''):
 if not isinstance(project_id,str): raise ValueError('Invalid project_id')
 with connect() as c:
  mine=None if _admin(key) else _readable(c,key)
  rows=[r for r in c.execute('SELECT p.id,p.name,p.revision FROM projects p LEFT JOIN project_flags f ON f.project=p.id WHERE coalesce(f.archived,0)=0 ORDER BY p.updated DESC').fetchall()
   if mine is None or r['id'] in mine]
  if project_id and project_id not in {r['id'] for r in rows}: raise ValueError('Project not found')
  found=[]
  for r in rows:
   if project_id and r['id']!=project_id: continue
   try: manifest=_manifest(c,r['id'],r['revision'])
   except ValueError: continue
   found+=[(r,path,h) for path,h in sorted(manifest.items()) if bring_in_is_rules(path)]
  sizes=_sizes(c,{h for _,_,h in found[:BI_FILES_MAX]}); team=_multi_user(c); waits=review_waits(c,'memories','' if _admin(key) else key)
 places=[dict(id=r['id'],name=r['name']) for r in rows if _bi_may(key,r['id'],False)]
 return dict(files=[dict(project=r['id'],project_name=r['name'],path=path,revision=r['revision'],bytes=sizes.get(h) or 0) for r,path,h in found[:BI_FILES_MAX]],
  more=max(0,len(found)-BI_FILES_MAX),places=places,hub_wide=('waits' if waits else 'yes') if _bi_may(key,'',True) else 'no',team=team,max=MK_BATCH_MAX,check_max=BI_CHECK_MAX)

# ---- comparing ------------------------------------------------------------------------------------------------------------------------------
def _bi_words(text): return frozenset(_BI_WORD.findall(text.casefold()))
def _bi_flat(text): return ' '.join(text.split()).casefold()
def _bi_memories(c,scope):
 """The memories of one place ('*' hub-wide) as (ref, body, its words, its flat text), and which of them hold a word."""
 rows=[(dict(name=r['name'],hub_wide=scope=='*',project_id='' if scope=='*' else scope),r['body'],_bi_words(r['name'].replace('-',' ')+' '+r['body']),_bi_flat(r['body']))
  for r in (c.execute('SELECT name,body FROM hub_memories') if scope=='*' else c.execute('SELECT name,body FROM memories WHERE project=?',(scope,))).fetchall()]
 index={}
 for i,(_,_,words,_) in enumerate(rows):
  for w in words: index.setdefault(w,[]).append(i)
 return rows,index,{flat:i for i,(_,_,_,flat) in reversed(list(enumerate(rows)))}
class _BiLate(Exception): """The time for comparing is over."""
def _bi_alike(pools,name,body,skip,until=float('inf')):
 """The memory nearest to a piece, or None: the same text under another name first, then the one sharing most of its words. skip: the memory of
 that very name and place, which the plan already speaks about. until: this thread's CPU time after which it finds nothing more (_BiLate);
 hubstore/session_lessons.py, with one text at a time, sets none.
 Nearly the same means that more than BI_NEAR of all their words are shared. So the two are of like length, and any set of this many words of the piece
 (`few`) holds a shared one: the rarest words lead to all that can be near, and a word that is in every memory is never followed."""
 flat=_bi_flat(body); best=None
 for rows,index,flats in pools:
  i=flats.get(flat)
  if i is not None and rows[i][0]!=skip: return rows[i],1.0,'same text'
 for words in {_bi_words(name.replace('-',' ')+' '+body),_bi_words(body)}:
  if len(words)<4: continue   # a few shared words prove nothing
  for rows,index,_ in pools:
   few=sorted(words,key=lambda w:len(index.get(w,())))[:len(words)-int(len(words)*BI_NEAR)]; found=set()
   for w in few: found.update(index.get(w,()))
   for i in sorted(found):
    there=rows[i][2]
    if not len(words)*BI_NEAR<len(there)<len(words)/BI_NEAR: continue
    if time.thread_time()>until:
     if best: return best   # one that is near is enough to say so
     raise _BiLate()
    n=len(words&there); near=n/(len(words)+len(there)-n)
    if near>BI_NEAR and rows[i][0]!=skip and (best is None or near>best[1]): best=(rows[i],near,'words')
 return best
def _bi_by_meaning(pools,scopes,name,body,skip):
 from hubstore.meaning import meaning_hits
 try: hits=meaning_hits('memory',name+'\n'+body[:2000],scopes,3,BI_MEANING)
 except Exception: return None   # search by meaning helps and is never needed
 for scope,key,_part,near in hits:
  ref=dict(name=key,hub_wide=scope=='*',project_id='' if scope=='*' else scope)
  if ref==skip: continue
  for rows,_,_ in pools:
   for r in rows:
    if r[0]==ref: return r,near,'meaning'
def bring_in_check_of(key,items):
 """For each piece {name, body, project_id, hub_wide}: what saving it would do, the nearest memory and what to look at. Writes nothing."""
 if not isinstance(items,list) or not items or len(items)>BI_CHECK_MAX: raise ValueError(f'Check 1 to {BI_CHECK_MAX} pieces at a time')
 out=[]; pools={}; seen=set(); clock=_pt.Clock(whole=BI_LOOK_SECONDS); until=time.monotonic()+BI_MEANING_SECONDS; left=BI_ALIKE_SECONDS   # clock: each piece has a time of its own, all of them BI_LOOK_SECONDS
 for i in items:
  try: pid,name,hub,body=_mk_import_item(i)
  except ValueError as e: out.append(dict(plan='refused',why=str(e))); continue
  if not _admin(key):
   try: authorize(key,'memory_save',dict(project_id=pid,name=name,hub_wide=hub))   # before anything is read there: a place they may not use tells them nothing
   except Forbidden as e: out.append(dict(plan='refused',why=str(e))); continue
  with connect() as c:
   if not hub and not c.execute('SELECT 1 FROM projects WHERE id=?',(pid,)).fetchone(): out.append(dict(plan='refused',why='This hub has no such project')); continue
   old=_mk_row(c,pid,name,hub)
   for scope in {'*','*' if hub else pid}-set(pools): pools[scope]=_bi_memories(c,scope)
   planted=planted_look(c,[('',name+'\n'+body)],'memory',clock,True)
  row=dict(plan='add' if not old else 'same' if old['body']==body else 'replace')
  if (pid,name,hub) in seen: row['twice']=True
  seen.add((pid,name,hub))
  if old and row['plan']=='replace': row.update(base=_memory_base((old['body'],)),there=old['body'][:BI_SHOWN])
  if row['plan']!='same':
   try:
    got=secret_gate('memories',key or 'web',dict(name=name,body=body),'' if hub else pid)
    if got: row['warnings']=got['warnings']
   except ValueError as e: row.update(plan='refused',why=str(e))   # the owner's setting refuses what looks like a secret
   scopes=['*'] if hub else [pid,'*']; mine=[pools[s] for s in scopes]; skip=dict(name=name,hub_wide=hub,project_id=pid)
   began=time.thread_time()
   try: near=_bi_alike(mine,name,body,skip,began+left)
   except _BiLate: near=None; row['not_compared']=True
   left=max(0,left-(time.thread_time()-began)); near=near or (_bi_by_meaning(mine,scopes,name,body,skip) if time.monotonic()<until else None)
   if near: row['alike']=dict(near[0][0],body=near[0][1][:BI_SHOWN],near=round(near[1],2),how=near[2])
  if planted: row['caution']=[dict(why='it could not be looked through',line=0,unread=True) if f['rule']==_pt.TOO_LARGE else dict(why=f['why'],line=max(0,f['line']-1)) for f in planted_plain(planted)]   # line 0: the name
  out.append(row)
 return dict(items=out)

# ---- saving, and taking it back ---------------------------------------------------------------------------------------------------------------
def bring_in_save_of(key,person,items,replace=None):
 """Save the ticked pieces as `key` ('web': the portal). A piece whose name is there with other text is saved only when `replace` names it, with the
 `base` the check answered. Each row says added, replaced, same, kept, waiting (a hub-wide one that needs a yes) or refused with why."""
 if not isinstance(items,list) or not items or len(items)>MK_BATCH_MAX: raise ValueError(f'Save 1 to {MK_BATCH_MAX} at a time')
 if replace is not None and (not isinstance(replace,list) or len(replace)>MK_BATCH_MAX): raise ValueError('replace is a list of the memories to replace')
 over={_mk_item(i):i.get('base') for i in (replace or [])}; key=key or 'web'
 rows=[]; seen=set(); wrote=[]; busy=0; broke=''
 for i in items:
  ref=dict(name=str(i.get('name') or '')[:160]) if isinstance(i,dict) else dict(name='')
  try:
   if busy>=BI_BUSY: raise ValueError(broke+' It was not tried for this one.')   # each try waits for the database: a hundred of them would keep the person waiting
   pid,name,hub,body=_mk_import_item(i); at=(pid,name,hub); ref=dict(name=name,project_id=pid,hub_wide=hub)
   if at in seen: raise ValueError('Two pieces have this name in one place: the first one counts')
   seen.add(at)
   if not _admin(key): authorize(key,'memory_save',dict(project_id=pid,name=name,hub_wide=hub))
   with connect() as c:
    if not hub and not c.execute('SELECT 1 FROM projects WHERE id=?',(pid,)).fetchone(): raise ValueError('This hub has no such project')
    old=_mk_row(c,pid,name,hub)
   if old and old['body']==body: rows.append(dict(ref,outcome='same')); continue   # also what a press sent twice finds
   if old and at not in over: rows.append(dict(ref,outcome='kept',why='A memory with this name is there with other text, and it was not ticked to be replaced')); continue
   base=over.get(at) if old else None
   got=memory_save(pid,name,body,hub,key,base=base if base is not None else _memory_base((old['body'],) if old else None))
   if got.get('waiting'): rows.append(dict(ref,outcome='waiting')); continue
   wrote.append(dict(project=pid,name=name,hub_wide=hub,base=_memory_base((body,)),version=got.get('previous') or ''))
   rows.append(dict(ref,outcome='replaced' if old else 'added',**({'warnings':got['warnings'],'secrets':got['secrets']} if got.get('secrets') else {})))
  except (ValueError,Forbidden) as e: rows.append(dict(ref,outcome='refused',why=str(e)))
  except sqlite3.Error as e:   # the pieces before it are saved, so the answer and their Undo still come (PostgreSQL's errors are these too, hubstore/pgdb.py)
   busy+=1; broke=db_answer(e,'bring_in_save','The hub could not save this one: its database is busy. Try again in a minute.')[1]; rows.append(dict(ref,outcome='refused',why=broke)); continue
  busy=0 if busy<BI_BUSY else busy
 token=_bi_undo(wrote,person,key) if wrote else ''
 counts={}
 for r in rows: counts[r['outcome']]=counts.get(r['outcome'],0)+1
 out=dict(items=rows,counts=counts,changed=f"brought in: added {counts.get('added',0)}, replaced {counts.get('replaced',0)}")
 secrets=[s for r in rows for s in r.pop('secrets',())]
 if secrets: out['secrets']=secrets[:20]; out['warnings']=[w for r in rows for w in r.get('warnings',())][:20]
 if token: out['undo']=token
 elif wrote: out['no_undo']=True
 return out
def _bi_undo(wrote,person,key):
 """One Undo for what was written, or '' when the database refuses it twice: the memories are there, and the answer has to say so."""
 for last in (False,True):
  try:
   token=''
   with connect() as c:
    c.execute('BEGIN IMMEDIATE')
    for w in wrote: token=undo_keep(c,'bring_in',w['name'],w,project=w['project'],person=person or '',who=key,token=token)
   return token
  except sqlite3.Error as e:
   if last: db_answer(e,'the Undo of bring_in_save')
 return ''
def _bi_take_back(c,w,ctx,row):
 """Inside undo_restore's transaction: one piece out again. ValueError, before anything is written, when it may not or should not go."""
 pid,name,hub=w['project'],w['name'],w['hub_wide']; key=ctx.get('key') or ''
 if key:
  try: authorize(key,'memory_delete',dict(project_id=pid,name=name,hub_wide=hub))   # their role may have changed since
  except Forbidden as e: raise ValueError(str(e))
 now=_memory_row(c,pid,name,hub)
 if not now: raise ValueError('it was deleted since')
 if _memory_base((now['body'],))!=w['base']: raise ValueError('it was changed since')
 if not w['version']:
  if not hub: hold_refuse(c,pid,'deleted')
  _memory_drop(c,pid,name,hub,row['who']); return
 old=c.execute('SELECT * FROM memory_versions WHERE id=? AND scope=? AND name=?',(w['version'],'*' if hub else pid,name)).fetchone()
 if not old: raise ValueError('the text it had before is no longer kept')
 _memory_write(c,pid,name,old['body'],hub,old['author'] or 'web',now,old['saved'])   # its own date and author again; what was brought in stays as an earlier version
undo_kind('bring_in',_bi_take_back,owner=False,noun=('memory','memories'))
