"""Undo for deletes (hub 1.214.0; docs/pending/undo-1.214.0-2026-12-21.md): the portal no longer asks "Are you sure?" before it deletes a
memory, a routine, a widget or a lesson offer. The item goes at once and a message offers Undo for ten seconds.

How it is kept safe. The delete happens on the hub, in the same transaction as before and after the same checks (a legal hold, the memory
review rule, who owns a widget). What changes is that the delete, when the portal asks for it (undo=true), first puts everything it is about
to remove into the table undo_bin, as JSON with every column, and answers with a token. The item is then gone everywhere at once, for the
portal, for agents over MCP, for searches, counts, exports and the meaning index, because none of them reads undo_bin: no reader had to learn
a "deleted" mark. undo_restore(token) puts the rows back as they were (same id or name, text, dates, order, the rows that hang off it) in one
transaction and removes them from the bin. Nothing depends on the browser: a closed tab, a reload, a lost connection or an ended session
leaves a finished delete and a bin row that the hub clears by itself after UNDO_KEEP seconds (routines' background look, every 30 seconds,
and every keep and restore).

- Who may undo: whoever may delete. A widget is its maker's alone, so only the same person brings it back (the portal, or their own page).
  Memories, routines and lessons are the owners' in the portal (the hub's own account and co-owners), so only an owner restores them.
- A restore never overwrites: when something took the place meanwhile (a memory saved again under that name, the project deleted), that item
  stays in the bin and the answer says why; the rest of a batch comes back.
- Legal holds: a delete a hold refuses is still refused, before anything reaches the bin. When a hold is placed after the delete and before
  the bin is cleared, the bin row is copied to hold_copies (tbl undo_bin) as it is cleared, like every other row a hold covers.
- A deleted project or person takes its bin rows with it (hubstore/revisions.py, hubstore/data_rules.py).
- The bin holds what the live tables held, in the same database, so backups, encryption of backups and of the disk cover it the same way.
New table only; plain SQL that runs on SQLite and PostgreSQL."""
import json, secrets, time
from hubstore.db import connect
from hubstore.holds import HELD_PROJECTS, HELD_USERS
from hubstore.policy import Forbidden

UNDO_KEEP=3600          # seconds a deleted item can still be brought back; the portal's message offers it for ten
UNDO_BATCH_MAX=500      # items one token may cover
UNDO_LABEL_MAX=200
UNDO_KINDS={}           # kind -> dict(restore=fn(c,payload,ctx,row) -> None, owner=bool, noun=(one, many))
with connect() as c:
 c.execute('''CREATE TABLE IF NOT EXISTS undo_bin(n INTEGER PRIMARY KEY,token TEXT NOT NULL,kind TEXT NOT NULL,label TEXT NOT NULL DEFAULT '',
  project TEXT NOT NULL DEFAULT '',person TEXT NOT NULL DEFAULT '',who TEXT NOT NULL DEFAULT '',at REAL NOT NULL,payload TEXT NOT NULL)''')
 c.execute('CREATE INDEX IF NOT EXISTS undo_bin_token ON undo_bin(token)')
 c.execute('CREATE INDEX IF NOT EXISTS undo_bin_at ON undo_bin(at)')

def undo_kind(kind,restore,owner=True,noun=None):
 """Register how one kind of item comes back. restore(c,payload,ctx,row) puts it back inside the caller's transaction, or raises ValueError
 saying why it cannot, before it writes anything (the item then stays in the bin). owner: only an owner restores it; otherwise only the person who deleted it."""
 UNDO_KINDS[kind]=dict(restore=restore,owner=owner,noun=noun or (kind,kind+'s'))
def undo_token(kind): return f'{kind}-{secrets.token_hex(8)}'
def undo_keep(c,kind,label,payload,project='',person='',who='',token='',now=None):
 """Inside a delete's transaction, before its rows go: keep them. Returns the token (pass it again to add more items to one Undo)."""
 if kind not in UNDO_KINDS: raise ValueError(f'Unknown kind {kind}')
 now=now or time.time(); token=token or undo_token(kind)
 undo_purge(c,now)
 c.execute('INSERT INTO undo_bin(token,kind,label,project,person,who,at,payload) VALUES(?,?,?,?,?,?,?,?)',
  (token,kind,str(label or '')[:UNDO_LABEL_MAX],project or '',person or '',str(who or '')[:120],now,json.dumps(payload,ensure_ascii=False,default=str)))
 return token
def undo_rows(c,table,where,args):
 """Rows as plain dicts with every column, for a payload."""
 return [dict(r) for r in c.execute(f'SELECT * FROM {table} WHERE {where}',args).fetchall()]
def undo_put(c,table,row):
 """Put one kept row back as it was. Only the columns the table has now are written, so a row kept by an older hub version still fits."""
 cols=[r[1] for r in c.execute(f'PRAGMA table_info({table})')]
 keys=[k for k in row if k in cols]
 c.execute(f"INSERT INTO {table}({','.join(keys)}) VALUES({','.join('?'*len(keys))})",[row[k] for k in keys])
def undo_purge(c,now=None):
 """Clear what can no longer be brought back. A row a legal hold now covers is copied to hold_copies first. Returns how many went."""
 cut=(now or time.time())-UNDO_KEEP
 if not c.execute('SELECT 1 FROM undo_bin WHERE at<? LIMIT 1',(cut,)).fetchone(): return 0
 for r in c.execute(f'SELECT * FROM undo_bin WHERE at<? AND (project IN {HELD_PROJECTS} OR person IN {HELD_USERS})',(cut,)).fetchall():
  c.execute('INSERT INTO hold_copies(at,tbl,project,user,row) VALUES(?,?,?,?,?)',(time.time(),'undo_bin',r['project'],r['person'],json.dumps(dict(r),ensure_ascii=False,default=str)))
 return c.execute('DELETE FROM undo_bin WHERE at<?',(cut,)).rowcount
def undo_tick(now=None):
 """Background (routines' look, every 30 seconds): clear the bin's old rows. A read when there is nothing to clear."""
 with connect() as c:
  cut=(now or time.time())-UNDO_KEEP
  if not c.execute('SELECT 1 FROM undo_bin WHERE at<? LIMIT 1',(cut,)).fetchone(): return []
  c.execute('BEGIN IMMEDIATE'); undo_purge(c,now)
 return []
def undo_forget(c,project='',person=''):
 """A deleted project or person takes what the bin held of theirs."""
 if project: c.execute('DELETE FROM undo_bin WHERE project=?',(project,))
 if person: c.execute('DELETE FROM undo_bin WHERE person=?',(person,))
def _undo_words(kind,labels):
 one,many=UNDO_KINDS[kind]['noun'] if kind in UNDO_KINDS else (kind,kind+'s')
 return f'{one} "{labels[0]}"' if len(labels)==1 else f'{len(labels)} {many}'
def _undo_restore(token,ctx_of):
 if not isinstance(token,str) or not token or len(token)>80: raise ValueError('Name what to bring back (the undo value its delete answered with)')
 now=time.time(); back=[]; left=[]
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); undo_purge(c,now); ctx=ctx_of(c)
  rows=c.execute('SELECT * FROM undo_bin WHERE token=? ORDER BY n',(token,)).fetchall()
  if not rows: raise ValueError('It is too late to undo that: a deleted item can be brought back for an hour, and only once')
  kinds=list(dict.fromkeys(r['kind'] for r in rows)); kind=kinds[0]   # 1.263.0: lessons and suggestions dropped together share one Undo
  if any(x not in UNDO_KINDS for x in kinds): raise ValueError('This hub version cannot bring that back')
  for r in rows:
   k=UNDO_KINDS[r['kind']]
   if k['owner'] and not ctx['owner']: raise Forbidden('Only an owner brings this back: ask an owner (Settings, People, Admins)')
   if not k['owner'] and r['person']!=ctx['person']: raise Forbidden('Only the person who deleted it brings it back')
  for r in rows:
   try: payload=json.loads(r['payload'])
   except ValueError: left.append(dict(name=r['label'],why='What the hub kept of it cannot be read')); continue
   try: UNDO_KINDS[r['kind']]['restore'](c,payload,ctx,r)   # a restorer checks first and writes last, so a refusal leaves nothing half done
   except Forbidden: raise
   except ValueError as e: left.append(dict(name=r['label'],why=str(e))); continue
   c.execute('DELETE FROM undo_bin WHERE n=?',(r['n'],)); back.append(r['label'])
 if not back: raise ValueError('Could not bring it back: '+'; '.join(f"{x['name']}: {x['why']}" for x in left[:3]))
 return dict(id=token,kind=kind,names=back,count=len(back),left=left,restored=(_undo_words(kind,back) if len(kinds)==1 or len(back)==1 else f'{len(back)} items')[:80])
def _undo_portal(c,actor):
 """The portal's caller: the hub's own account (an owner, person '') or a hub admin signed in with team sign-in (server.py passes _actor)."""
 if not actor: return dict(person='',owner=True,name='You (portal)')
 return dict(person=actor.get('user') or '',owner=(actor.get('role') or '')=='owner',name=actor.get('name') or 'A hub admin')
def undo_restore(id: str,_actor=None):
 """Admin (portal): bring back what a delete with Undo just took away: a memory (or several deleted together), a routine with its runs, a
 widget on the pages it was on, or a dropped lesson. id is the undo value the delete answered with; it works once, for an hour. Each
 item comes back as it was. One whose place was taken meanwhile (a memory saved again under that name) is left out and named in `left`."""
 return _undo_restore(id,lambda c:_undo_portal(c,_actor))
def me_undo_restore_of(device_id,id):
 """A person's own page (hubweb/sso_ops.py me_undo_restore): bring back a widget they just deleted there."""
 def ctx(c):
  from hubstore.sso import _me
  p=_me(c,device_id)
  return dict(person=p['id'],owner=False,name=p['name'],key=device_id)   # key: 1.250.0, a restore that asks what they may do now (hubstore/bring_in.py)
 return _undo_restore(id,ctx)
