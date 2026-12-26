"""The portal's code editor (hub 1.133.0, docs/file-editor.md, static/js/file-editor.js): whether the caller may change a project's files from
the portal, and how a save from there would land. The editor saves with the calls agents already use: patch_files (a dry run first for the
diff, then merge=true on the revision the file was opened at), check_interference, lock_files and unlock_files, and propose_change where the
project's change review makes the caller's changes wait. This module only answers before the editor opens, so a person who may not save sees
the file read-only and is told why. Every rule is checked again by the save itself (guard, roles, locks, secret checks, checks before going
live, audit). Nothing here changes or records anything."""
from hubstore.db import connect
from hubstore.lookups import _admin, project

EDIT_MAX=1024*1024   # the largest file the portal editor opens (bytes); bigger ones are changed from a computer
EDIT_PATH_MAX=1024

def file_edit_access(project_id: str,path: str='',auth: str=''):
 """Portal: may the caller change this project's files in the portal editor? Answers may_edit and why (the refusal a save would get, when it
 may not), review: save (a save lands as a new revision) or propose (the project's change review makes it wait for a yes in Approvals) and
 review_why, locks (the hub's lock mode: off, warn or enforce), locks_refuse (this caller's save over someone else's lock is
 refused; the portal's owner is only warned, hubstore/locks.py) and require_lock (on: saving a file needs your own lock on it), revision (the
 latest), edit_max (the largest file the editor opens, in bytes), archived and multi (a hub for more than one person). path: the file you mean
 (optional; some rules name paths). The hub names the caller (server._rpc_args): the portal itself may always edit."""
 if not isinstance(path,str) or len(path)>EDIT_PATH_MAX: raise ValueError(f'path must be text of at most {EDIT_PATH_MAX} characters')
 from hubstore.access import authorize
 from hubstore.holders import holder
 from hubstore.lookups import _multi_user
 from hubstore.proposals import _cr_may
 from hubstore.teamwork import teamwork_settings
 with connect() as c:
  p=project(c,project_id); multi=bool(_multi_user(c))
  flag=c.execute('SELECT archived FROM project_flags WHERE project=?',(project_id,)).fetchone()
  who=holder(auth,'',c=c)
  try: review,review_why=_cr_may(c,project_id,who)
  except Exception: review,review_why='save',''   # an older table or a missing setting: the save itself still decides
 may,why=True,''
 if not _admin(auth):
  try: authorize(auth,'patch_files',{'project_id':project_id,'base_revision':p['revision'],'summary':'Edit in the portal',
   'edits':[{'path':path.strip() or 'README.md','content':''}]})
  except PermissionError as e: may,why=False,str(e)   # Forbidden and the guardrails' refusals: read-only for this person
 settings=teamwork_settings().get('settings',{})
 return dict(project_id=project_id,revision=p['revision'],may_edit=may,why=why,review=review if may else 'save',review_why=review_why if may else '',
  locks=settings.get('locks','warn'),locks_refuse=settings.get('locks','warn')=='enforce' and not _admin(auth),require_lock=settings.get('require_lock','off'),edit_max=EDIT_MAX,archived=bool(flag and flag[0]),multi=multi)
