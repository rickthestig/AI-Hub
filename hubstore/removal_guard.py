"""Removals need the owner's yes (hub 1.36.0): a per-project setting the owner turns on in the portal (the project's Settings tab).

On a project with the setting on, a key (an agent, a computer's client, a connected app, another person's key) may not remove files or restore a
revision unless the owner has opened a window that allows it, for a set number of minutes, in the portal. Saving, patching and adding files are
not affected. The portal and callers inside the hub itself (no key) are the owner and are never stopped.

What counts as a removal: checkpoint with a non-empty `deleted`, patch_files with a {"delete": true} edit, and restore_revision (a restore can
take files away and puts old text back). A refused removal is recorded as an ask the owner sees beside the setting, with who asked and what, and
raises the 'removal_asked' alert when the owner has alerts on. A dry run is refused the same way but records nothing.

Nothing is off by default and nothing here names anyone's computers: a downloaded hub has no project set up this way until its owner turns it on.
The owner decides which projects need it, for how long each window stays open, and can end a window early.

Hub 1.43.0 (hubstore/approvals.py): the asks are listed in the approvals inbox (Settings, Approvals) with the key that asked; a yes there lets
that key alone remove in the project for an hour. On a multi-user hub the owner may also make one person's removals wait in every project."""
import json, time
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.holders import _key_label
from hubstore.lookups import _admin, project
from hubstore.save_hooks import APPROVED
from hubstore.notify_events import alert_removal_asked
from hubstore.policy import Forbidden
from hubstore.teamwork import hub_mode as _hub_mode

RG_WINDOWS=(15,60,240)   # the minutes the portal offers; removal_allow takes any whole number from 1 to RG_MAX_MINUTES
RG_MAX_MINUTES=24*60
RG_ASKS_KEPT=20           # asks kept per project, newest first
RG_ASK_TEXT=300
with connect() as c:
 c.execute('CREATE TABLE IF NOT EXISTS removal_guard(project TEXT PRIMARY KEY,since REAL NOT NULL,allow_until REAL)')
 c.execute('CREATE TABLE IF NOT EXISTS removal_asks(id INTEGER PRIMARY KEY,project TEXT NOT NULL,at REAL NOT NULL,who TEXT NOT NULL,what TEXT NOT NULL)')
 c.execute('CREATE INDEX IF NOT EXISTS removal_asks_project ON removal_asks(project,at)')
 if 'key' not in [r[1] for r in c.execute('PRAGMA table_info(removal_asks)')]: c.execute('ALTER TABLE removal_asks ADD COLUMN key TEXT')   # 1.43.0: which key asked (hubstore/approvals.py)

def _rg_files(paths):
 paths=[p for p in paths if isinstance(p,str)]
 shown=', '.join(paths[:3])+(f' and {len(paths)-3} more' if len(paths)>3 else '')
 return f"remove {len(paths)} file{'' if len(paths)==1 else 's'} ({shown})"
def _rg_state(c,project_id,now=None):
 row=c.execute('SELECT since,allow_until FROM removal_guard WHERE project=?',(project_id,)).fetchone()
 if not row: return {'on':False,'allowed_until':None}
 until=row['allow_until'] if row['allow_until'] and row['allow_until']>(now or time.time()) else None
 return {'on':True,'since':row['since'],'allowed_until':until}
def removal_gate(project_id,auth,what,dry_run=False):
 """Stop a removal on a project that needs the owner's yes, unless the caller is the owner or a window is open. `what` says what the caller
 tried ('' means it removes nothing, and the call passes). Called by checkpoint, patch_files and restore_revision before their save begins."""
 if not what or _admin(auth) or not isinstance(project_id,str): return
 if APPROVED.get()==project_id: return   # 1.93.0: a proposed change someone approved, removals shown (hubstore/proposals.py)
 from hubstore.approvals import person_waits, removal_pass   # here, not at the top: approvals comes later (store.py MODULES)
 with connect() as c:
  state=_rg_state(c,project_id)
  if not (state['on'] or person_waits(c,auth,'removals')) or state['allowed_until'] or removal_pass(c,project_id,auth): return   # 1.43.0: a person's own rule, a yes for this key
  who=_key_label(c,auth); ask_id=0   # 1.43.0: another person's key also names them ("Sam (Sam's laptop)")
  if not dry_run:
   ask_id=c.execute('INSERT INTO removal_asks(project,at,who,what,key) VALUES(?,?,?,?,?)',(project_id,time.time(),_cut(who,120),_cut(what,RG_ASK_TEXT),auth)).lastrowid or 0
   c.execute('DELETE FROM removal_asks WHERE project=? AND id NOT IN (SELECT id FROM removal_asks WHERE project=? ORDER BY at DESC,id DESC LIMIT ?)',(project_id,project_id,RG_ASKS_KEPT))
 if not dry_run: alert_removal_asked(project_id,who,auth,ask_id)   # 1.72.0: the ask, for the alert's Allow button (hubstore/allow_links.py)
 raise Forbidden(f'This project needs the owner\'s yes before files are removed or a revision is restored (you tried to {what}). '
                 'The owner can say yes in the portal (Settings, Approvals), then try again. Saving other changes still works.')
def removal_what_checkpoint(deleted):
 return _rg_files(deleted) if deleted else ''
def removal_what_patch(edits):
 from hubstore.textpatch import deletes_file   # 1.154.0: a diff to /dev/null removes the file too
 paths=[e.get('path') for e in edits or () if isinstance(e,dict) and (e.get('delete') is True or deletes_file(e.get('diff')))]
 return _rg_files(paths) if paths else ''
def removal_guard_set(project_id: str,on: bool=True):
 """Admin: make removals in this project (deleting files, restoring a revision) need the owner's yes, or stop needing it. Turning it off also
 forgets the project's asks."""
 if not isinstance(on,bool): raise ValueError('on must be true or false')
 with connect() as c:
  project(c,project_id)
  if on: c.execute('INSERT OR IGNORE INTO removal_guard(project,since,allow_until) VALUES(?,?,NULL)',(project_id,time.time()))
  else:
   c.execute('DELETE FROM removal_guard WHERE project=?',(project_id,)); c.execute('DELETE FROM removal_asks WHERE project=?',(project_id,))
  return _rg_state(c,project_id)
def removal_allow(project_id: str,minutes: int=15):
 """Admin: on a project whose removals need the owner's yes, allow them for `minutes` (1 to 1440) from now; 0 ends an open window now.
 The asks recorded so far are cleared when a window opens, since the owner has answered them."""
 if not isinstance(minutes,int) or isinstance(minutes,bool) or not 0<=minutes<=RG_MAX_MINUTES: raise ValueError(f'minutes must be a whole number from 0 to {RG_MAX_MINUTES}')
 with connect() as c:
  project(c,project_id)
  if not c.execute('SELECT 1 FROM removal_guard WHERE project=?',(project_id,)).fetchone(): raise ValueError('Removals in this project do not need your yes; turn that on first')
  c.execute('UPDATE removal_guard SET allow_until=? WHERE project=?',(time.time()+minutes*60 if minutes else None,project_id))
  if minutes: c.execute('DELETE FROM removal_asks WHERE project=?',(project_id,))
  return _rg_state(c,project_id)
def removal_guard_get(project_id: str):
 """Whether removals in this project need the owner's yes, whether a window is open (allowed_until), the window lengths the portal offers and
 the asks refused so far, newest first."""
 with connect() as c:
  project(c,project_id); state=_rg_state(c,project_id)
  asks=[dict(at=r['at'],who=r['who'],what=r['what']) for r in c.execute('SELECT at,who,what FROM removal_asks WHERE project=? ORDER BY at DESC,id DESC LIMIT ?',(project_id,RG_ASKS_KEPT))]
 return dict(state,windows=list(RG_WINDOWS),asks=asks)
RG_BULK_MAX=500   # projects one removal_guard_set_many call may name
def removal_guard_list():
 """Admin: every project with whether its removals need the owner's yes, an open window (allowed_until) and how many asks wait, for the
 Projects page's removal guard pop-up and Settings, Projects (hub 1.75.0). Newest project first, as the Projects page lists them."""
 now=time.time()
 with connect() as c:
  guard={r['project']:r for r in c.execute('SELECT project,since,allow_until FROM removal_guard')}
  asks={r[0]:r[1] for r in c.execute('SELECT project,COUNT(*) FROM removal_asks GROUP BY project')}
  out=[]
  for r in c.execute('SELECT p.id,p.name,f.archived AS flag FROM projects p LEFT JOIN project_flags f ON f.project=p.id ORDER BY p.updated DESC'):
   g=guard.get(r['id'])
   until=g['allow_until'] if g and g['allow_until'] and g['allow_until']>now else None
   out.append(dict(project_id=r['id'],name=r['name'],archived=bool(r['flag']),on=bool(g),since=g['since'] if g else None,allowed_until=until,
                   asks=asks.get(r['id'],0) if g else 0))
  mode=_hub_mode(c)
 return dict(projects=out,on=sum(1 for p in out if p['on']),multi_user=mode=='multi',max=RG_BULK_MAX)
def removal_guard_set_many(project_ids: list,on: bool=True):
 """Admin: turn "Removals need your yes" on, or off, for several projects in one go (hub 1.75.0, the Projects page). The same rights as
 removal_guard_set for each project (on a multi-user hub: owners and security admins). All or nothing: when one id is not a project, nothing
 changes. Turning it off forgets those projects' asks, as it does for one project. Answers which projects changed and which already were so."""
 if not isinstance(on,bool): raise ValueError('on must be true or false')
 if not isinstance(project_ids,list) or not all(isinstance(p,str) and p for p in project_ids): raise ValueError('project_ids must be a list of project ids')
 ids=list(dict.fromkeys(project_ids))
 if not ids: raise ValueError('Pick at least one project')
 if len(ids)>RG_BULK_MAX: raise ValueError(f'At most {RG_BULK_MAX} projects at once')
 changed,unchanged=[],[]
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  missing=[p for p in ids if not c.execute('SELECT 1 FROM projects WHERE id=?',(p,)).fetchone()]
  if missing: raise ValueError('Project not found: '+', '.join(_cut(p,60) for p in missing[:5])+(f' and {len(missing)-5} more' if len(missing)>5 else ''))
  now=time.time()
  for p in ids:
   was=bool(c.execute('SELECT 1 FROM removal_guard WHERE project=?',(p,)).fetchone())
   if was==on: unchanged.append(p); continue
   if on: c.execute('INSERT INTO removal_guard(project,since,allow_until) VALUES(?,?,NULL)',(p,now))
   else: c.execute('DELETE FROM removal_guard WHERE project=?',(p,)); c.execute('DELETE FROM removal_asks WHERE project=?',(p,))
   changed.append(p)
 return dict(on=on,changed=changed,unchanged=unchanged)
def _rg_rule(c,project_id):
 """For project_rule (hubstore/access.py): what a key may know about this setting before it tries a removal."""
 state=_rg_state(c,project_id)
 return {'removals_need_yes':state['on'],'removals_allowed_until':state['allowed_until']}
