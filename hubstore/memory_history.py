"""Memory history (hub 1.229.0; docs/memories.md): what a memory said before, and bringing it back. hubstore/memory_versions.py keeps the versions,
inside the saves and deletes themselves; this module, loaded after access, reads them and restores from them.

- memory_history (any key that may read the memory, and the MCP tool): the earlier versions of one memory, newest first, or one of them whole with
  what changed when it was replaced. For a key only while the memory is there, and only back to its last deletion: a deleted memory is for people
 to look at and bring back.
- memory_deleted, memory_version_restore and memory_history_clear are the owners' in the portal (deny by default for the narrower admin roles). A
  restore is a save like any other: the secret checks see it and the text it replaces becomes an earlier version, so a restore can be taken back.
  memory_history_clear removes the versions for good, for a text that must not stay (a password someone saved); a legal hold refuses it.
- me_memory_history, me_memory_deleted and me_memory_restore (hubweb/sso_ops.py) are the same for a person on their own page: they read what their
  role lets them read, see deleted memories only where they may save one, and a restore goes through access.authorize as their own memory_save
  would (project role, protected project, guardrails), so a hub-wide one may wait for a yes under the memory review rule."""
from hubstore.access import _readable, authorize
from hubstore.db import connect
from hubstore.holders import _key_label
from hubstore.holds import hold_refuse, project_held
from hubstore.lookups import _admin, project
from hubstore.memory import _memory_base, _memory_name, _memory_row, _memory_scope, memory_save
from hubstore.memory_versions import MV_DAYS, MV_GONE, MV_KEEP, mv_author
from hubstore.policy import Forbidden
from hubstore.textpatch import unified_lines

MH_START=200          # characters of a version's text in a list
MH_DELETED_MAX=200    # deleted memories one answer lists

def _mh_scope(project_id,hub_wide): return '*' if hub_wide else project_id
def _mh_who(c,key): return _key_label(c,key) if key else ''
def _mh_start(body):
 text=' '.join(body.split())
 return text if len(text)<=MH_START else text[:MH_START]+'…'
def _mh_diff(old,new):
 """What turns one text into the other, as the lines of a unified diff without its two file names ('' when nothing does)."""
 return '\n'.join(list(unified_lines(old.splitlines(),new.splitlines(),n=2,lineterm=''))[2:])
def _mh_view(c,r):
 return dict(id=r['id'],saved=r['saved'],author=_mh_who(c,r['author']),replaced=r['at'],by=_mh_who(c,r['who']),how=r['how'],chars=len(r['body']),start=_mh_start(r['body']))
def _mh_rows(c,scope,name): return c.execute('SELECT * FROM memory_versions WHERE scope=? AND name=? ORDER BY n DESC',(scope,name)).fetchall()
def _mh_read(c,project_id,name,hub_wide,version,gone):
 """One memory's versions. gone: whether the caller may see those of a memory that is no longer there. One who may not reads only what came after
 its last deletion (or move): a name used again must not open what was deleted under it."""
 scope=_mh_scope(project_id,hub_wide); live=_memory_row(c,project_id,name,hub_wide); rows=_mh_rows(c,scope,name)
 if not live and not (gone and rows): raise ValueError('Memory not found')
 if not gone: rows=rows[:next((i for i,r in enumerate(rows) if r['how'] in ('deleted','moved')),None)]
 out=dict(name=name,project_id=project_id,hub_wide=hub_wide,
  now=dict(saved=live['updated'],author=_mh_who(c,mv_author(c,scope,name,live)),base=_memory_base((live['body'],))) if live else None,keeps=MV_KEEP,days=MV_DAYS)
 if not version: return dict(out,versions=[_mh_view(c,r) for r in rows])
 at=next((i for i,r in enumerate(rows) if r['id']==version),None)
 if at is None: raise ValueError('That version is no longer kept: read the list again')
 r=rows[at]; after=rows[at-1]['body'] if at else live['body'] if live else None   # rows are newest first: the one before it in the list came after it
 out['version']=dict(_mh_view(c,r),body=r['body'],changed=_mh_diff(r['body'],after) if after is not None and r['how']!='deleted' else '')
 if live: out['version']['against_now']=_mh_diff(r['body'],live['body'])
 return out
def memory_history(project_id: str,name: str,hub_wide: bool=False,version: str='',auth: str=''):
 """What a memory said before: its earlier versions, newest first, each with its id, when it was saved and by whom, when and by whom it was
 replaced, and how its text starts. version: an id from that list (or `previous` from memory_save) for the whole text (`body`), what changed when
 it was replaced (`changed`, as diff lines) and what is different now (`against_now`). project_id="" and hub_wide=true for a hub-wide memory.
 The hub keeps the newest 20 of each. Reading only: to bring something back, save the memory again with memory_save."""
 name=_memory_name(name); _memory_scope(project_id,hub_wide)
 if not isinstance(version,str): raise ValueError('version is the id of one version')
 with connect() as c:
  if project_id: project(c,project_id)
  return _mh_read(c,project_id,name,hub_wide,version,_admin(auth))

# ---- recently deleted, restore and forget (portal) ------------------------------------------------------------------------------------------
def _mh_deleted(c,scopes=None):
 """Memories that are gone and still have versions, latest first; scopes: only these (None: all). The last text is what a restore brings back."""
 rows=[r for r in c.execute(f'''SELECT v.*,p.name AS pname,(SELECT count(*) FROM memory_versions x WHERE x.scope=v.scope AND x.name=v.name) AS kept FROM memory_versions v
  LEFT JOIN projects p ON p.id=v.scope WHERE v.n IN (SELECT MAX(n) FROM memory_versions GROUP BY scope,name) AND {MV_GONE} ORDER BY v.n DESC''').fetchall()
  if (r['scope']=='*' or r['pname'] is not None) and (scopes is None or r['scope'] in scopes)]
 return dict(days=MV_DAYS,total=len(rows),deleted=[dict(_mh_view(c,r),name=r['name'],hub_wide=r['scope']=='*',project_id='' if r['scope']=='*' else r['scope'],project_name=r['pname'] or '',
  versions=r['kept'],until=None if project_held(c,r['scope']) else r['at']+MV_DAYS*86400) for r in rows[:MH_DELETED_MAX]])
def memory_deleted():
 """Admin (portal): the memories deleted in the last 30 days, hub-wide and per project, newest first: name, how the text starts, who deleted it
 and when, how many versions are kept and until when, and the id memory_version_restore takes. A memory moved elsewhere that left earlier
 versions behind is listed too (how: moved)."""
 with connect() as c: return _mh_deleted(c)
def _mh_restore(project_id,name,id,hub_wide,author):
 name=_memory_name(name); _memory_scope(project_id,hub_wide)
 if not isinstance(id,str) or not id: raise ValueError('Name the version to bring back')
 with connect() as c:
  if project_id: project(c,project_id)
  r=c.execute('SELECT * FROM memory_versions WHERE id=? AND scope=? AND name=?',(id,_mh_scope(project_id,hub_wide),name)).fetchone()
  if not r: raise ValueError('That version is no longer kept: read the list again')
  live=_memory_row(c,project_id,name,hub_wide)
 out=dict(restored=name,project_id=project_id,hub_wide=hub_wide)
 if live and live['body']==r['body']: return dict(out,unchanged=True)
 got=memory_save(project_id,name,r['body'],hub_wide,author)
 return dict(got,**out) if got.get('saved') else got   # not saved: a hub-wide one that waits for a yes
def memory_version_restore(project_id: str,name: str,id: str,hub_wide: bool=False):
 """Admin (portal): make an earlier version of a memory its text again, or bring back a deleted memory. id from memory_history or
 memory_deleted. The text it replaces is kept as an earlier version, so this can be taken back the same way."""
 return _mh_restore(project_id,name,id,hub_wide,'web')
def memory_history_clear(project_id: str,name: str,hub_wide: bool=False):
 """Admin (portal): remove every earlier version of a memory for good, for a text that must not stay on the hub. The memory itself stays; one
 that was deleted can no longer be brought back. Backups made before still hold it. Refused while a legal hold covers the project."""
 name=_memory_name(name); _memory_scope(project_id,hub_wide)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if project_id: project(c,project_id); hold_refuse(c,project_id,'deleted')
  n=c.execute('DELETE FROM memory_versions WHERE scope=? AND name=?',(_mh_scope(project_id,hub_wide),name)).rowcount
  c.execute("DELETE FROM undo_bin WHERE kind='memory' AND label=? AND project=?",(name,project_id))   # what Undo still held of it (hubstore/undo.py)
 return dict(cleared=n,changed=f"{n} earlier version{'s' if n!=1 else ''} removed")

# ---- a person's own page (hubweb/sso_ops.py) ------------------------------------------------------------------------------------------------
def _mh_me(c,key):
 from hubstore.sso import _me
 return _me(c,key)
def _mh_may_save(key,project_id,hub_wide):
 try: authorize(key,'memory_save',dict(project_id=project_id,hub_wide=hub_wide)); return True
 except Forbidden: return False
def me_memory_history_of(key,project_id,name,hub_wide=False,version=''):
 name=_memory_name(name); _memory_scope(project_id,hub_wide)
 if not isinstance(version,str): raise ValueError('version is the id of one version')
 with connect() as c: _mh_me(c,key)
 authorize(key,'memory_history',dict(project_id=project_id)); may=_mh_may_save(key,project_id,hub_wide)
 with connect() as c: return dict(_mh_read(c,project_id,name,hub_wide,version,may),may_restore=may)
def me_memory_deleted_of(key):
 with connect() as c: _mh_me(c,key); mine=_readable(c,key) or set()
 scopes={p for p in mine if _mh_may_save(key,p,False)}|({'*'} if _mh_may_save(key,'',True) else set())
 with connect() as c: return _mh_deleted(c,scopes)
def me_memory_restore_of(key,project_id,name,id,hub_wide=False):
 _memory_scope(project_id,hub_wide)
 with connect() as c: _mh_me(c,key)
 authorize(key,'memory_save',dict(project_id=project_id,hub_wide=hub_wide))
 return _mh_restore(project_id,name,id,hub_wide,key)
