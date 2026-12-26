"""Named revisions (hub 1.243.0, docs/reviewing-changes.md): a short label on one revision of a project, such as "sent to my professor".

It shows in the project's History, in the title of a comparison and in the search across everything, and pruning (by hand or weekly) leaves a
named revision whole: its files can still be opened, compared and restored. Taking the name away makes it an ordinary revision again. Nothing
else about the revision changes, so its signed record and its hash stay as they are. One table of its own; it goes with the project."""
import time
from hubstore.db import connect
from hubstore.lookups import project

REV_NAME_MAX=80; REV_NAMES_MAX=500
with connect() as c:
 c.execute('CREATE TABLE IF NOT EXISTS revision_names(project TEXT NOT NULL,revision INTEGER NOT NULL,name TEXT NOT NULL,by_whom TEXT NOT NULL DEFAULT \'\',at REAL NOT NULL,PRIMARY KEY(project,revision))')

def rev_names(c,project_id):
 """{revision: name} of a project's named revisions."""
 return {r['revision']:r['name'] for r in c.execute('SELECT revision,name FROM revision_names WHERE project=?',(project_id,))}
def _rev_name_clean(name):
 if not isinstance(name,str): raise ValueError('The name is text')
 from hubstore.board import _LONE   # here: board is loaded later
 name=' '.join(_LONE.sub(chr(0xfffd),name).replace('\x00','').split())
 if len(name)>REV_NAME_MAX: raise ValueError(f'A name is at most {REV_NAME_MAX} characters: this one has {len(name)}')
 return name
def revision_name_set(project_id: str,revision: int,name: str='',_actor=None):
 """Admin (portal): name one revision of a project, such as "sent to my professor" (up to 80 characters, one line), or take its name away
 (empty). A named revision is found by search and is never pruned. A pruned revision has no files left, so it cannot be named."""
 if not isinstance(revision,int) or isinstance(revision,bool) or revision<1: raise ValueError('Name a revision by its number')
 name=_rev_name_clean(name); who='You (portal)' if not _actor else str(_actor.get('name') or 'admin')[:120]
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); project(c,project_id)
  if not name: c.execute('DELETE FROM revision_names WHERE project=? AND revision=?',(project_id,revision)); return dict(project_id=project_id,revision=revision,name='')
  if not c.execute('SELECT 1 FROM checkpoints WHERE project=? AND revision=?',(project_id,revision)).fetchone():
   raise ValueError('That revision was pruned: only its summary is kept, so it cannot be named' if c.execute('SELECT 1 FROM pruned WHERE project=? AND revision=?',(project_id,revision)).fetchone() else 'Revision not found')
  revision_name_put(c,project_id,revision,name,who)
 return dict(project_id=project_id,revision=revision,name=name)
def revision_name_put(c,project_id,revision,name,who):
 """Inside a transaction: give one revision its name, or say why not."""
 same=c.execute('SELECT revision FROM revision_names WHERE project=? AND lower(name)=lower(?) AND revision<>?',(project_id,name,revision)).fetchone()
 if same: raise ValueError(f'Revision {same["revision"]} already has that name: pick another, or take it away there first')
 if c.execute('SELECT count(*) FROM revision_names WHERE project=? AND revision<>?',(project_id,revision)).fetchone()[0]>=REV_NAMES_MAX: raise ValueError(f'{REV_NAMES_MAX} revisions of this project have a name: take some away first')
 c.execute('INSERT OR REPLACE INTO revision_names(project,revision,name,by_whom,at) VALUES(?,?,?,?,?)',(project_id,revision,name,who,time.time()))
def rev_names_find(c,words,has):
 """Named revisions whose name holds every word (the search across everything): [row with project, revision, name, created, metadata]."""
 return [dict(r) for r in c.execute('SELECT n.project,n.revision,n.name,k.created,k.metadata FROM revision_names n JOIN checkpoints k ON k.project=n.project AND k.revision=n.revision ORDER BY k.created DESC') if has(r['name'],words)]
