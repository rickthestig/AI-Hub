"""Pictures and files that go with a request (hub 1.241.0, client aihub-1.93.0; docs/talk-with-an-agent.md): with a quick task, a message of a
conversation (hubstore/talks.py) or an item of the board.

- The page sends each file first (ask_file_put): it waits here under the person who sent it, for WAIT_HOURS, until the request that names it
  goes out. Then it belongs to that request (place: 'h:' and the quick task's id, or 'b:' and the board item's id).
- Whoever has the task gets the files with it: the claim lists them (id, name, size, sha256) and the computer's client fetches each one with
  prompt_handoff_file while the task is its own, puts them in the folder `files` of the task's own folder and says their names in TASK.md.
  They are never saved into a project by the hub.
- A client older than FILES_CLIENT would not know of them, so it never sees or takes a task that has files: naming such a computer is refused
  with what to do about it, and "auto", "anyone" and the board pass it over. A connected app cannot take files either.
- Limits: FILES_MAX files, FILE_MAX bytes each and FILES_TOTAL together. A name is one file name, never a path, and the names the hub keeps
  out of projects (.env files, private keys) are refused here too. A text file goes through the secret checks as the prompt does.
- How long: a quick task's files go with it, or when its text goes (retention, legal holds: prompt_handoffs._tidy); a board item's go when it
  is removed, or BOARD_DAYS after it finished. They live in the database, so backups and their encryption cover them.

New table only; plain SQL (SQLite and PostgreSQL)."""
import base64, binascii, hashlib, re, secrets, time
from hubstore.db import connect
from hubstore.formats import _info, _pc, clean_path
from hubstore.holds import HELD_PROJECTS, RT_GONE
from hubstore.lookups import _pc_clients
from hubstore.secret_checks import secret_gate, with_secrets

FILE_MAX=10*1024*1024; FILES_MAX=10; FILES_TOTAL=25*1024*1024
WAIT_HOURS=24; WAIT_FILES=60; WAIT_BYTES=100*1024*1024   # sent and not used yet: for how long, and how much of one person's
BOARD_DAYS=30
FILES_CLIENT=(1,93)
NAME_MAX=120; RESERVED=re.compile(r'(?i)(con|prn|aux|nul|com[0-9]|lpt[0-9])(\..*)?')
PICTURES={'png':'image/png','jpg':'image/jpeg','jpeg':'image/jpeg','webp':'image/webp','gif':'image/gif'}
OLD_CLIENT='its AI Hub client needs an update to take files'
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS ask_files(id TEXT PRIMARY KEY,owner TEXT NOT NULL DEFAULT '',place TEXT NOT NULL DEFAULT '',name TEXT NOT NULL,mime TEXT NOT NULL DEFAULT '',
  size INTEGER NOT NULL,sha TEXT NOT NULL,data BLOB NOT NULL,created REAL NOT NULL);
 CREATE INDEX IF NOT EXISTS ask_files_place ON ask_files(place,created);
 ''')

def _picture(data):
 """The picture type a browser may show, from the first bytes ('' for anything else: SVG and HTML are files, never shown)."""
 if data[:8]==b'\x89PNG\r\n\x1a\n': return 'image/png'
 if data[:3]==b'\xff\xd8\xff': return 'image/jpeg'
 if data[:4]==b'RIFF' and data[8:12]==b'WEBP': return 'image/webp'
 if data[:6] in (b'GIF87a',b'GIF89a'): return 'image/gif'
 return ''
def _file_name(name):
 """One plain file name: what comes after the last slash, without control characters; ValueError for one the hub does not take."""
 if not isinstance(name,str): raise ValueError('Give the file a name')
 name=''.join(ch for ch in re.split(r'[\\/]',name)[-1] if ch.isprintable() and not 0xd800<=ord(ch)<=0xdfff).strip()
 name=re.sub(r'[<>:"|?*]','_',name).rstrip('. ')
 if len(name)>NAME_MAX:
  stem,dot,ext=name.rpartition('.')
  name=(stem[:NAME_MAX-len(ext)-1]+dot+ext) if dot and len(ext)<=12 else name[:NAME_MAX]
 if not name or RESERVED.fullmatch(name): raise ValueError('That file name cannot be used: give the file another name')
 try: clean_path('files/'+name)
 except ValueError as e: raise ValueError(f'{name} is not sent: '+('it looks like a file that holds secrets' if 'Credential' in str(e) else 'the hub keeps files of that name out')) from None
 return name
def _file_view(r): return dict(id=r['id'],name=r['name'],size=r['size'],mime=r['mime'],sha256=r['sha'])
COLS='id,owner,place,name,mime,size,sha,created'

def ask_file_put(owner,name,data):
 """Keep one file until the request that names it goes out. data: base64. Returns {id, name, size, mime} (and warnings of the secret checks)."""
 name=_file_name(name)
 if not isinstance(data,str): raise ValueError('data is the file in base64')
 if len(data)>FILE_MAX*4//3+8: raise ValueError(f'{name} is too large: at most {FILE_MAX//1048576} MB for one file')
 try: raw=base64.b64decode(data.encode('ascii'),validate=True)
 except (binascii.Error,ValueError,UnicodeEncodeError): raise ValueError('data is not base64') from None
 if not raw: raise ValueError(f'{name} is empty')
 if len(raw)>FILE_MAX: raise ValueError(f'{name} is too large: at most {FILE_MAX//1048576} MB for one file')
 found={}
 if b'\0' not in raw[:8192]:
  try: found=secret_gate('handoffs',owner or 'web',{name:raw.decode('utf-8')})
  except UnicodeDecodeError: pass
 now=time.time(); id='af_'+secrets.token_hex(12)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); files_tidy(c,now)
  n,size=c.execute("SELECT count(*),COALESCE(sum(size),0) FROM ask_files WHERE owner=? AND place=''",(owner,)).fetchone()
  if n>=WAIT_FILES or size+len(raw)>WAIT_BYTES: raise ValueError('Too many files wait to be sent: send or remove some first')
  c.execute('INSERT INTO ask_files(id,owner,place,name,mime,size,sha,data,created) VALUES(?,?,?,?,?,?,?,?,?)',(id,owner,'',name,_picture(raw),len(raw),hashlib.sha256(raw).hexdigest(),raw,now))
 return with_secrets(dict(id=id,name=name,size=len(raw),mime=_picture(raw)),found)
def ask_file_drop(owner,id):
 """Forget a file that was not sent yet."""
 with connect() as c: n=c.execute("DELETE FROM ask_files WHERE id=? AND owner=? AND place=''",(str(id),owner)).rowcount
 return {'removed':bool(n)}
def ask_file_read(owner,id,may=None):
 """One file whole, for the person who sent it, or whoever may(c, row) says: {id, name, mime, size, data (base64)}."""
 with connect() as c:
  r=c.execute('SELECT * FROM ask_files WHERE id=?',(str(id),)).fetchone()
  if not r or not (r['owner']==owner or (may and may(c,r))): raise ValueError('No such file: it may have been removed by now')
 return dict(_file_view(r),data=base64.b64encode(bytes(r['data'])).decode('ascii'))

def files_check(files):
 """The ids of a request's files, as sent by the page."""
 files=files or []
 if not isinstance(files,(list,tuple)) or any(not isinstance(x,str) for x in files): raise ValueError('files: a list of the ids ask_file_put gave')
 files=list(dict.fromkeys(files))
 if len(files)>FILES_MAX: raise ValueError(f'At most {FILES_MAX} files with one request')
 return files
def files_attach(c,owner,files,place,again=()):
 """In the caller's transaction: these waiting files of this person belong to a request now. again: files of an earlier message of theirs (talk_send
 looked whose), which go along once more as copies, before the others."""
 total=0; now=time.time()-1
 for i,x in enumerate(again):
  r=c.execute('SELECT * FROM ask_files WHERE id=?',(x,)).fetchone()
  if not r: raise ValueError('The files of that message are no longer here: add them again')
  total+=r['size']
  if total>FILES_TOTAL: raise ValueError(f'These files are too large together: at most {FILES_TOTAL//1048576} MB with one request')
  c.execute('INSERT INTO ask_files(id,owner,place,name,mime,size,sha,data,created) VALUES(?,?,?,?,?,?,?,?,?)',('af_'+secrets.token_hex(12),owner,place,r['name'],r['mime'],r['size'],r['sha'],bytes(r['data']),now+i/1000))
 for i,x in enumerate(files):
  r=c.execute("SELECT size FROM ask_files WHERE id=? AND owner=? AND place=''",(x,owner)).fetchone()
  if not r: raise ValueError('One of the files is no longer here: add it again')
  total+=r['size']
  if total>FILES_TOTAL: raise ValueError(f'These files are too large together: at most {FILES_TOTAL//1048576} MB with one request')
  c.execute('UPDATE ask_files SET place=?,created=? WHERE id=?',(place,time.time()+i/1000,x))   # in the order they were given
def files_at(c,*places):
 """What belongs to these requests, in order (no contents)."""
 places=[p for p in places if p]
 return [dict(r) for r in c.execute(f"SELECT {COLS} FROM ask_files WHERE place IN ({','.join('?'*len(places))}) ORDER BY created,id",places)] if places else []
def files_view(c,*places): return [_file_view(r) for r in files_at(c,*places)]
def _board_places(c,handoff):
 """The board items whose files go with a hand-off: its task or tasks (a task group goes out as one) and the item they are part of."""
 out=[]
 for r in c.execute('SELECT id,product FROM board_tasks WHERE handoff=?',(handoff,)).fetchall(): out+=['b:'+r['id']]+(['b:'+r['product']] if r['product'] else [])
 return list(dict.fromkeys(out))
def files_for(c,handoff):
 """Every file that goes with a hand-off: its own, those of the board work it is, and those of the earlier messages a conversation started
 afresh takes along (hubstore/talks.py)."""
 from hubstore.talks import talk_earlier
 rows=files_at(c,'h:'+handoff,*_board_places(c,handoff))
 size=sum(r['size'] for r in rows)
 for r in reversed(files_at(c,*['h:'+h for h in talk_earlier(c,handoff)])):   # the newest first, as far as they fit
  if any((r['name'],r['sha'])==(x['name'],x['sha']) for x in rows): continue   # one sent again: once is enough
  if len(rows)<FILES_MAX and size+r['size']<=FILES_TOTAL: rows.append(r); size+=r['size']
 return rows

# ---- who can take them ----
def _takes(info):
 from hubstore.prompt_handoffs import _client_version
 v=_client_version(_info(info).get('client',''))
 return bool(v and v>=FILES_CLIENT)
def files_key(c,device_id):
 """Whether this key's client can take a task that has files (a connected app never can)."""
 if not device_id or device_id.startswith(('oc_','ps_')): return False
 r=c.execute('SELECT info FROM tokens WHERE id=?',(device_id,)).fetchone()
 return bool(r and _takes(r['info']))
def files_target(c,target,sender='web'):
 """'' when the computer or key named (or, for '', any computer that may take work from this sender) can take files, else why not."""
 from hubstore.inbox import _inbox_allows
 from hubstore.prompt_handoffs import _target_label
 update='Update it (Update all computers in the portal, or aihub.py update there), or send without the files.'
 if target.startswith(('oc_','label:')): return 'A connected app cannot take files: choose a computer, or send without the files.'
 if target.startswith('pc-'): rows=_pc_clients(c,target)
 elif target: rows=c.execute('SELECT id,info FROM tokens WHERE id=?',(target,)).fetchall()
 else: rows=[r for r in c.execute("SELECT id,info FROM tokens WHERE substr(id,1,3) NOT IN ('oc_','ps_')").fetchall() if _inbox_allows(c,r['id'],sender)]
 if any(_takes(r['info']) for r in rows): return ''
 if target: return f'{_target_label(c,target)} cannot take files yet: its AI Hub client is older than aihub-1.93.0. {update}'
 return f'No computer can take files yet: their AI Hub clients are older than aihub-1.93.0. {update}'
def files_block(c,t,target):
 """hubstore/board.py: why this roster entry's computer cannot have this board task's files, or ''."""
 keys=t.keys()
 if 'id' not in keys: return ''
 if not files_at(c,'b:'+t['id'],'b:'+t['product'] if 'product' in keys and t['product'] else ''): return ''
 return OLD_CLIENT if target and files_target(c,target) else ''

# ---- a computer fetches them ----
def prompt_handoff_file(device_id,handoff_id: str,file_id: str):
 """Device (client aihub-1.93.0): one file of a task this computer has taken and not answered yet, as the claim lists it: {id, name, size,
 sha256, data (base64)}. It goes in the folder files of the task's own folder."""
 with connect() as c:
  h=c.execute('SELECT status,claimed_by,lease_until FROM prompt_handoffs WHERE id=?',(handoff_id,)).fetchone() if isinstance(handoff_id,str) else None
  if not h or h['status']!='claimed' or h['claimed_by']!=device_id or (h['lease_until'] and h['lease_until']<=time.time()): raise ValueError('That prompt handoff is not yours')
  if not any(r['id']==file_id for r in files_for(c,handoff_id)): raise ValueError('No such file with this task')
  r=c.execute('SELECT * FROM ask_files WHERE id=?',(file_id,)).fetchone()
 return dict(_file_view(r),data=base64.b64encode(bytes(r['data'])).decode('ascii'))

# ---- how long they stay ----
def files_tidy(c,now=None):
 """What was never sent, what lost its request, and what a finished board item no longer needs."""
 now=now or time.time()
 c.execute("DELETE FROM ask_files WHERE place='' AND created<?",(now-WAIT_HOURS*3600,))
 c.execute("DELETE FROM ask_files WHERE substr(place,1,2)='h:' AND NOT EXISTS (SELECT 1 FROM prompt_handoffs h WHERE 'h:'||h.id=ask_files.place AND h.prompt<>?)",(RT_GONE,))
 if c.execute("SELECT 1 FROM ask_files WHERE substr(place,1,2)='b:' LIMIT 1").fetchone():
  c.execute(f"""DELETE FROM ask_files WHERE substr(place,1,2)='b:' AND NOT EXISTS (SELECT 1 FROM board_tasks t WHERE 'b:'||t.id=ask_files.place
   AND (t.status NOT IN ('done','cancelled') OR t.updated>=? OR t.project IN {HELD_PROJECTS}))""",(now-BOARD_DAYS*86400,))
def files_board_lines(c,t,leader=False):
 """What the board's prompts say about an item's files (hubstore/board.py), or []. leader: for whoever breaks the item into tasks."""
 rows=files_at(c,'b:'+t['id'],'b:'+t['product'] if t['product'] else '')
 if not rows: return []
 if leader: return ['','Files that came with the item. Every agent that works on a task of it gets them in the folder "files" beside its task, so name the ones a task needs; '
  'you have them there too, or, when you run on no computer, the pictures among them are attached:']+[f"- {r['name']} ({_size(r['size'])})" for r in rows]
 return ['Files that came with this request, in the folder "files" of your working folder (TASK.md says where they are). They are for you to read: do not save them into '
  'the project unless the task says so.']+[f"- {r['name']} ({_size(r['size'])})" for r in rows]+['']
def files_images(c,t,most,room):
 """The pictures among an item's files for a leader that is asked over its API: [(mime, base64)]."""
 out=[]
 for r in files_at(c,'b:'+t['id']):
  if r['mime'] in ('image/png','image/jpeg','image/webp') and len(out)<most and r['size']<=room:
   room-=r['size']; out.append((r['mime'],base64.b64encode(bytes(c.execute('SELECT data FROM ask_files WHERE id=?',(r['id'],)).fetchone()[0])).decode('ascii')))
 return out
def _size(n): return f'{n} bytes' if n<1024 else f'{n/1024:.0f} KB' if n<1048576 else f'{n/1048576:.1f} MB'
