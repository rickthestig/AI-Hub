"""Quick notes (hub 1.292.0; docs/quick-notes.md, hubweb/note_ops.py, static/js/quick-notes.js): a thought, a link or a picture kept in two seconds, before
anybody knows where it belongs, and sorted later: into a task, a memory or a file of a project.

What must hold here:
- A note belongs to one person: '' the hub's own account, else a hub admin's or a person's id. Every read and every change here names its owner, and another's
  note is "not here any more". No key, no MCP tool and no model gets one; the search across everything, Ask the hub, digests and alerts never look here.
- Nothing is sent by itself. The page fills in the box a note is sorted with, and says here what became of it (quick_note_sorted_of).
- Its files are rows of ask_files with the place 'n:' and the note's id, which an older hub leaves alone. The files of a deleted note wait under 'nu:' and
  the Undo token for as long as the note itself can come back.
- `once` is made by the page for each note it writes, so a lost answer and a second press keep one note, not two.
- A note that became something is kept QN_KEEP and then goes, unless a legal hold covers its person.

New table only; plain SQL (SQLite and PostgreSQL)."""
import re, secrets, time
from hubstore import ask_files as _af
from hubstore.db import connect
from hubstore.holds import HELD_USERS
from hubstore.secret_checks import secret_gate, with_secrets
from hubstore.undo import undo_keep, undo_kind, undo_put, undo_token

QN_TEXT=8000; QN_MOST=2000; QN_BYTES=300*1024*1024; QN_SHOWN=200; QN_KEEP=30*86400; QN_NAME=300
QN_KINDS=('task','person','memory','file','proposal')   # what a note can become
QN_GONE='That note is not here any more'
_QN_HALF=re.compile('['+chr(0)+chr(0xD800)+'-'+chr(0xDFFF)+']')   # half of a character, or a null: no database keeps one
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS quick_notes(id TEXT PRIMARY KEY,owner TEXT NOT NULL DEFAULT '',text TEXT NOT NULL,project TEXT NOT NULL DEFAULT '',pinned INTEGER NOT NULL DEFAULT 0,
  state TEXT NOT NULL DEFAULT 'open',to_kind TEXT NOT NULL DEFAULT '',to_ref TEXT NOT NULL DEFAULT '',to_name TEXT NOT NULL DEFAULT '',to_project TEXT NOT NULL DEFAULT '',
  once TEXT NOT NULL DEFAULT '',made REAL NOT NULL,updated REAL NOT NULL,sorted_at REAL);
 CREATE INDEX IF NOT EXISTS quick_notes_owner ON quick_notes(owner,state,made);
 ''')

def _qn_text(v,most=QN_TEXT,name='A note'):
 if v is None: v=''
 if not isinstance(v,str): raise ValueError(f'{name} is text')
 v=_QN_HALF.sub(chr(0xFFFD),v).replace('\r\n','\n').replace('\r','\n').strip()
 if len(v)>most: raise ValueError(f'{name} is at most {most} characters: this one has {len(v)}')
 return v
def _qn_projects(c,owner,ids):
 """{id: name} of those of these projects that the owner may read now: the hub's own account and co-owners all, others where they are a member."""
 from hubstore.admins import _role
 from hubstore.users import _effective
 ids={i for i in ids if i}; u=c.execute('SELECT * FROM users WHERE id=?',(owner,)).fetchone() if owner and ids else None
 if owner and not u: return {}
 every=not owner or _role(c,owner)=='owner'; out={}
 for i in ids:
  p=c.execute('SELECT name FROM projects WHERE id=?',(i,)).fetchone()
  if p and (every or _effective(c,dict(u),i)): out[i]=p['name'] or i
 return out
def _qn_project(c,owner,project):
 """The project a note is about, one its person may read, or ''."""
 if not isinstance(project,str): raise ValueError('project_id is text')
 if project and project not in _qn_projects(c,owner,[project]): raise ValueError('Project not found')
 return project
def _qn_row(c,owner,id):
 r=c.execute('SELECT * FROM quick_notes WHERE id=? AND owner=?',(id,owner)).fetchone() if isinstance(id,str) else None
 if not r: raise ValueError(QN_GONE)
 return dict(r)
def _qn_files(c,owner,id,files,strict=True):
 """Make this list of file ids what the note has: those that wait for it come in, those left out go."""
 have={r['id']:r['size'] for r in _af.files_at(c,'n:'+id)}; total=0
 for i,x in enumerate(files):
  r=c.execute("SELECT size,place FROM ask_files WHERE id=? AND owner=? AND place IN ('',?)",(x,owner,'n:'+id)).fetchone()
  if not r:
   if strict: raise ValueError('One of the files is no longer here: remove it and add it again')
   continue
  total+=r['size']
  if total>_af.FILES_TOTAL: raise ValueError(f'These files are too large together: at most {_af.FILES_TOTAL//1048576} MB with one note')
  if x not in have: c.execute('UPDATE ask_files SET place=?,created=? WHERE id=?',('n:'+id,time.time()+i/1000,x))
 for x in have:
  if x not in files: c.execute('DELETE FROM ask_files WHERE id=?',(x,))
 if c.execute("SELECT COALESCE(sum(size),0) FROM ask_files WHERE owner=? AND substr(place,1,2)='n:'",(owner,)).fetchone()[0]>QN_BYTES:
  raise ValueError(f'Your notes hold {QN_BYTES//1048576} MB of files, which is the most: delete some first')
def _qn_views(c,owner,rows):
 names=_qn_projects(c,owner,[x for r in rows for x in (r['project'],r['to_project'])]); files={}; may=lambda i: i if i in names else ''   # a project somebody left is not named
 ids=['n:'+r['id'] for r in rows]
 for at in range(0,len(ids),400):
  for f in _af.files_at(c,*ids[at:at+400]): files.setdefault(f['place'],[]).append(_af._file_view(f))
 return [dict(id=r['id'],text=r['text'],project=may(r['project']),project_name=names.get(r['project'],''),pinned=bool(r['pinned']),state=r['state'],made=r['made'],updated=r['updated'],
  files=files.get('n:'+r['id'],[]),became=dict(kind=r['to_kind'],ref=r['to_ref'],name=r['to_name'],project=may(r['to_project']),project_name=names.get(r['to_project'],'')) if r['to_kind'] else None) for r in rows]
def _qn_view(c,owner,id): return _qn_views(c,owner,[_qn_row(c,owner,id)])[0]
def _qn_found(who,text): return secret_gate('handoffs',who,dict(note=text))   # as a quick task's words (hubstore/secret_checks.py)

def quick_notes_list_of(owner,q='',limit=50,done=0):
 """The person's open notes, pinned first, then the newest; with done, that many of the sorted ones. q: only notes with every word of it, the sorted ones among them."""
 if not isinstance(q,str): raise ValueError('q is text')
 for v in (limit,done):
  if isinstance(v,bool) or not isinstance(v,int): raise ValueError('limit and done are numbers')
 limit=max(1,min(limit,QN_SHOWN)); done=max(0,min(done,QN_SHOWN)); words=[w for w in q.casefold().split() if w][:16]
 with connect() as c:
  total,=c.execute("SELECT count(*) FROM quick_notes WHERE owner=? AND state='open'",(owner,)).fetchone(); put,=c.execute("SELECT count(*) FROM quick_notes WHERE owner=? AND state='sorted'",(owner,)).fetchone()
  if words:
   rows=[dict(r) for r in c.execute("SELECT * FROM quick_notes WHERE owner=? ORDER BY CASE state WHEN 'open' THEN 0 ELSE 1 END,pinned DESC,made DESC,id",(owner,)).fetchall()]
   files={}
   for f in c.execute("SELECT place,name FROM ask_files WHERE owner=? AND substr(place,1,2)='n:'",(owner,)).fetchall(): files[f['place']]=files.get(f['place'],'')+'\n'+f['name']
   rows=[r for r in rows if all(w in (r['text']+files.get('n:'+r['id'],'')).casefold() for w in words)]
   return dict(notes=_qn_views(c,owner,rows[:limit]),sorted=[],found=len(rows),total=total,sorted_total=put)
  rows=[dict(r) for r in c.execute("SELECT * FROM quick_notes WHERE owner=? AND state='open' ORDER BY pinned DESC,made DESC,id LIMIT ?",(owner,limit)).fetchall()]
  old=[dict(r) for r in c.execute("SELECT * FROM quick_notes WHERE owner=? AND state='sorted' ORDER BY sorted_at DESC,id LIMIT ?",(owner,done)).fetchall()] if done else []
  return dict(notes=_qn_views(c,owner,rows),sorted=_qn_views(c,owner,old),found=total,total=total,sorted_total=put)
def quick_note_add_of(owner,text,project='',files=None,once='',who='web',also=None):
 text=_qn_text(text); files=_af.files_check(files); now=time.time()
 if not text and not files: raise ValueError('Write something, or add a picture or a file')
 if not isinstance(once,str) or len(once)>64: raise ValueError('once is a short text')
 found=_qn_found(who,text)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); qn_tidy(c,now); project=_qn_project(c,owner,project)
  old=c.execute('SELECT id,text FROM quick_notes WHERE owner=? AND once=?',(owner,once)).fetchone() if once else None
  if old and old['text'] not in text: old,once=None,''   # another thought in the same form: a note of its own, so that nothing kept is written over
  if old:   # the answer got lost and it was pressed again, perhaps with a word more
   id=old['id']; c.execute('UPDATE quick_notes SET text=?,project=?,updated=? WHERE id=?',(text,project,now,id)); have=[f['id'] for f in _af.files_at(c,'n:'+id)]
   _qn_files(c,owner,id,(have+[x for x in files if x not in have])[:_af.FILES_MAX],strict=False)
  else:
   if c.execute('SELECT count(*) FROM quick_notes WHERE owner=?',(owner,)).fetchone()[0]>=QN_MOST: raise ValueError(f'You have {QN_MOST} notes, which is the most: delete some first')
   id='qn_'+secrets.token_hex(8)
   c.execute('INSERT INTO quick_notes(id,owner,text,project,once,made,updated) VALUES(?,?,?,?,?,?,?)',(id,owner,text,project,once,now,now)); _qn_files(c,owner,id,files)
   if also: also(c,id,now)   # 1.331.0: what goes with it, in the same transaction (hubstore/bring_work.py)
  out=dict(_qn_view(c,owner,id),**({'already':True} if old else {}))
 return with_secrets(out,found)
def quick_note_set_of(owner,id,text=None,project=None,pinned=None,files=None,who='web'):
 """Change a note. What is left out stays; files is the whole list."""
 found={}
 if text is not None: text=_qn_text(text); found=_qn_found(who,text)
 if pinned is not None and type(pinned) is not bool: raise ValueError('pinned is true or false')
 if files is not None: files=_af.files_check(files)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_qn_row(c,owner,id); f={}
  if files is not None: _qn_files(c,owner,id,files)
  if text is not None:
   if not text and not _af.files_at(c,'n:'+id): raise ValueError('Write something, or add a picture or a file')
   f['text']=text
  if project is not None and project!=r['project']: f['project']=_qn_project(c,owner,project)
  if pinned is not None: f['pinned']=int(pinned)
  f['updated']=time.time(); c.execute(f"UPDATE quick_notes SET {','.join(k+'=?' for k in f)} WHERE id=?",(*f.values(),id)); out=_qn_view(c,owner,id)
 return with_secrets(out,found)
def quick_note_sorted_of(owner,id,kind,ref='',name='',project='',keep=False):
 """What the note became. keep: it stays among the open ones, since something of it (its files) could not go along."""
 if kind not in QN_KINDS: raise ValueError('kind is one of '+', '.join(QN_KINDS))
 if type(keep) is not bool: raise ValueError('keep is true or false')
 ref=_qn_text(ref,2000,'ref')[:QN_NAME]; name=' '.join(_qn_text(name,20000,'The name').split())[:QN_NAME]
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _qn_row(c,owner,id); now=time.time()
  if not isinstance(project,str) or project not in _qn_projects(c,owner,[project]): project=''
  c.execute('UPDATE quick_notes SET to_kind=?,to_ref=?,to_name=?,to_project=?,state=?,sorted_at=?,updated=? WHERE id=?',(kind,ref,name,project,'open' if keep else 'sorted',None if keep else now,now,id))
  return _qn_view(c,owner,id)
def quick_note_back_of(owner,id):
 """A sorted note among the open ones again. What it became stays as it is."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _qn_row(c,owner,id); c.execute("UPDATE quick_notes SET state='open',sorted_at=NULL,updated=? WHERE id=?",(time.time(),id)); return _qn_view(c,owner,id)
def quick_note_remove_of(owner,id):
 """Delete a note; the answer's undo brings it back with its files, for an hour (hubstore/undo.py)."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_qn_row(c,owner,id); token=undo_keep(c,'quick_note','a quick note',r,person=owner,token=undo_token('quick_note'))   # a name without its words: the trail may say what came back
  c.execute('UPDATE ask_files SET place=? WHERE place=?',('nu:'+token,'n:'+id)); c.execute('DELETE FROM quick_notes WHERE id=?',(id,)); qn_tidy(c)
 return dict(id=id,removed=True,undo=token)
def _qn_restore(c,payload,ctx,row):
 if c.execute('SELECT 1 FROM quick_notes WHERE id=?',(payload['id'],)).fetchone(): raise ValueError('it is back already')
 for k in ('project','to_project'):
  if payload.get(k) and not c.execute('SELECT 1 FROM projects WHERE id=?',(payload[k],)).fetchone(): payload[k]=''   # the project went meanwhile
 undo_put(c,'quick_notes',payload); c.execute('UPDATE ask_files SET place=? WHERE place=?',('n:'+payload['id'],'nu:'+row['token']))
undo_kind('quick_note',_qn_restore,owner=False,noun=('quick note','quick notes'))

def quick_note_file_of(owner,id):
 """One file of a note of theirs, whole."""
 return _af.ask_file_read(owner,id)
def quick_note_files_out_of(owner,id):
 """Copies of the note's files that wait for a request, as if they were added there now (a board item takes them along): [{id, name, size, mime}]."""
 out=[]; now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _qn_row(c,owner,id); rows=_af.files_at(c,'n:'+id); _af.files_tidy(c,now)
  n,size=c.execute("SELECT count(*),COALESCE(sum(size),0) FROM ask_files WHERE owner=? AND place=''",(owner,)).fetchone()
  if n+len(rows)>_af.WAIT_FILES or size+sum(r['size'] for r in rows)>_af.WAIT_BYTES: raise ValueError('Too many files wait to be sent: send or remove some first')
  for i,r in enumerate(rows):
   new='af_'+secrets.token_hex(12)
   c.execute('INSERT INTO ask_files(id,owner,place,name,mime,size,sha,data,created) SELECT ?,owner,?,name,mime,size,sha,data,? FROM ask_files WHERE id=?',(new,'',now+i/1000,r['id']))
   out.append(dict(_af._file_view(r),id=new))
 return out

# ---- how long they stay ----
def qn_tidy(c,now=None):
 """Sorted notes after a month, and the files of what cannot come back any more."""
 now=now or time.time()
 c.execute(f"DELETE FROM quick_notes WHERE state='sorted' AND sorted_at<? AND owner NOT IN {HELD_USERS}",(now-QN_KEEP,))
 c.execute("DELETE FROM ask_files WHERE substr(place,1,2)='n:' AND NOT EXISTS (SELECT 1 FROM quick_notes q WHERE 'n:'||q.id=ask_files.place)")
 c.execute("DELETE FROM ask_files WHERE substr(place,1,3)='nu:' AND NOT EXISTS (SELECT 1 FROM undo_bin u WHERE 'nu:'||u.token=ask_files.place)")
def qn_project_gone(c,project):
 """A deleted project: the notes stay their person's, without it."""
 c.execute("UPDATE quick_notes SET project='' WHERE project=?",(project,)); c.execute("UPDATE quick_notes SET to_project='',to_ref='' WHERE to_project=?",(project,))
def qn_forget_person(c,user):
 """A person's data is deleted (hubstore/data_rules.py, which takes their files itself)."""
 c.execute('DELETE FROM quick_notes WHERE owner=?',(user,))
