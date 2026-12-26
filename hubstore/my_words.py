"""My words (hub 1.305.0; docs/my-words.md, hubweb/words_ops.py, static/js/my-words.js): short texts a person writes often, kept under a name and put into any
box where they write to an agent or a person by typing /.

What must hold here:
- They belong to one person: '' the hub's own account, else a hub admin's or a person's id. Every read and every change names its owner, and another's are "not
  here any more". No key, no MCP tool and no model gets them; the search across everything, Ask the hub, digests and alerts never look here.
- A name is one of a kind for its person, whatever its case. Keeping the same name and text again gives the row that is there, so a lost answer makes no second.
- {{blanks}} are asked for by the page each time (static/js/prompt-blanks.js); what was answered last is kept in blank_answers as 'words:' and the id.
- They stay until their person deletes them (Undo for an hour), and go with the person's data.

Also here: copies of a request's files for one like it (Use again).

New table only; plain SQL (SQLite and PostgreSQL)."""
import json, re, secrets, time
from hubstore import ask_files as _af
from hubstore.db import connect
from hubstore.prompt_blanks import pb_forget, pb_remember
from hubstore.secret_checks import secret_gate, with_secrets
from hubstore.undo import undo_keep, undo_kind, undo_put

MW_NAME=60; MW_TEXT=8000; MW_MOST=300; MW_BLANKS=12; MW_ANSWER=4000
MW_GONE='Those words are not here any more'
_MW_HALF=re.compile('['+chr(0)+chr(0xD800)+'-'+chr(0xDFFF)+']')   # half of a character, or a null: no database keeps one
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS my_words(id TEXT PRIMARY KEY,owner TEXT NOT NULL DEFAULT '',name TEXT NOT NULL,text TEXT NOT NULL,used REAL,made REAL NOT NULL,updated REAL NOT NULL);
 CREATE INDEX IF NOT EXISTS my_words_owner ON my_words(owner);
 ''')

def _mw_text(v,most,what):
 if not isinstance(v,str): raise ValueError(f'{what} is text')
 v=_MW_HALF.sub(chr(0xFFFD),v).replace('\r\n','\n').replace('\r','\n').strip()
 if len(v)>most: raise ValueError(f'{what} is at most {most} characters: this one has {len(v)}')
 return v
def _mw_row(c,owner,id):
 r=c.execute('SELECT * FROM my_words WHERE id=? AND owner=?',(id,owner)).fetchone() if isinstance(id,str) else None
 if not r: raise ValueError(MW_GONE)
 return dict(r)
def _mw_view(r,last=None): return dict(id=r['id'],name=r['name'],text=r['text'],used=r['used'],updated=r['updated'],**({'last':last} if last else {}))
def _mw_same(c,owner,name,but=''):
 """The words of this name, whatever its case: compared here, since a database lowers only some letters."""
 return next((dict(r) for r in c.execute('SELECT * FROM my_words WHERE owner=?',(owner,)).fetchall() if r['id']!=but and r['name'].casefold()==name.casefold()),None)

def my_words_list_of(owner):
 """All of this person's words: the ones used last first, then the newest. last: what they answered for the blanks the time before."""
 with connect() as c:
  rows=[dict(r) for r in c.execute('SELECT * FROM my_words WHERE owner=? ORDER BY COALESCE(used,made) DESC,id',(owner,)).fetchall()]
  last={r['what'][6:]:json.loads(r['answers']) for r in c.execute("SELECT what,answers FROM blank_answers WHERE person=? AND substr(what,1,6)='words:'",(owner,)).fetchall()} if rows else {}
 return dict(words=[_mw_view(r,last.get(r['id'])) for r in rows],most=MW_MOST)
def my_words_save_of(owner,name,text,id='',who='web'):
 """Keep a text under a name, or change the one with this id."""
 name=' '.join(_mw_text(name,MW_NAME*4,'A name').split()); text=_mw_text(text,MW_TEXT,'The text'); now=time.time()
 if not name: raise ValueError('Give it a name')
 if len(name)>MW_NAME: raise ValueError(f'A name is at most {MW_NAME} characters: this one has {len(name)}')
 if not text: raise ValueError('Write the text to keep')
 found=secret_gate('handoffs',who,dict(words=text))   # as a quick task's words (hubstore/secret_checks.py)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); same=_mw_same(c,owner,name,id if isinstance(id,str) else '')
  if id: _mw_row(c,owner,id)
  if same and (id or same['text']!=text): raise ValueError(f'You have words named "{same["name"]}" already: choose another name')
  if same: return with_secrets(dict(_mw_view(same),already=True),found)
  if id: c.execute('UPDATE my_words SET name=?,text=?,updated=? WHERE id=?',(name,text,now,id))
  else:
   if c.execute('SELECT count(*) FROM my_words WHERE owner=?',(owner,)).fetchone()[0]>=MW_MOST: raise ValueError(f'You keep {MW_MOST} texts, which is the most: delete some first')
   id='mw_'+secrets.token_hex(8); c.execute('INSERT INTO my_words(id,owner,name,text,made,updated) VALUES(?,?,?,?,?,?)',(id,owner,name,text,now,now))
  out=_mw_view(_mw_row(c,owner,id))
 return with_secrets(out,found)
def my_words_used_of(owner,id,values=None):
 """They went into a box: they stand first the next time. values: what was answered for their blanks, kept but for what looks like a password or key."""
 values=values or {}
 if not isinstance(values,dict) or len(values)>MW_BLANKS or any(not isinstance(k,str) or not isinstance(v,str) or len(k)>40 or len(v)>MW_ANSWER for k,v in values.items()): raise ValueError('values: a short answer for each blank')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _mw_row(c,owner,id); c.execute('UPDATE my_words SET used=? WHERE id=?',(time.time(),id))
  if values: pb_remember(c,owner,'words:'+id,[dict(name=_MW_HALF.sub('',k)) for k in values],{_MW_HALF.sub('',k):_MW_HALF.sub('',v) for k,v in values.items()})
 return dict(id=id,used=True)
def my_words_remove_of(owner,id):
 """Delete them; the answer's undo brings them back for an hour (hubstore/undo.py)."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_mw_row(c,owner,id); token=undo_keep(c,'my_words','words of yours',r,person=owner)   # a name without its words: the trail may say what came back
  c.execute('DELETE FROM my_words WHERE id=?',(id,)); pb_forget(c,'words:'+id)
 return dict(id=id,removed=True,undo=token)
def _mw_restore(c,payload,ctx,row):
 if c.execute('SELECT 1 FROM my_words WHERE id=?',(payload['id'],)).fetchone(): raise ValueError('it is back already')
 if _mw_same(c,payload['owner'],payload['name']): raise ValueError('you kept other words under that name meanwhile')
 undo_put(c,'my_words',payload)
undo_kind('my_words',_mw_restore,owner=False,noun=('text of yours','texts of yours'))
def mw_forget_person(c,user):
 """A person's data is deleted (hubstore/data_rules.py; what they answered for blanks goes there too)."""
 c.execute('DELETE FROM my_words WHERE owner=?',(user,))

# ---- Use again: the files of an earlier request ----
def request_files_again_of(owner,files):
 """Copies of these files, waiting for a new request as if they were added now: {files: [{id, name, size, mime}], gone: how many are no longer here}. Only
 files this account sent, or that came with a board item, as talk_file_read shows them."""
 files=_af.files_check(files); out=[]; now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _af.files_tidy(c,now); rows=[]
  for x in files:
   r=c.execute('SELECT id,owner,place,name,size,mime,sha FROM ask_files WHERE id=?',(x,)).fetchone()
   if r and (r['owner']==owner or r['place'].startswith('b:')): rows.append(r)
  n,size=c.execute("SELECT count(*),COALESCE(sum(size),0) FROM ask_files WHERE owner=? AND place=''",(owner,)).fetchone()
  if n+len(rows)>_af.WAIT_FILES or size+sum(r['size'] for r in rows)>_af.WAIT_BYTES: raise ValueError('Too many files wait to be sent: send or remove some first')
  for i,r in enumerate(rows):
   new='af_'+secrets.token_hex(12)
   c.execute('INSERT INTO ask_files(id,owner,place,name,mime,size,sha,data,created) SELECT ?,?,?,name,mime,size,sha,data,? FROM ask_files WHERE id=?',(new,owner,'',now+i/1000,r['id']))
   out.append(dict(_af._file_view(r),id=new))
 return dict(files=out,gone=len(files)-len(rows))
