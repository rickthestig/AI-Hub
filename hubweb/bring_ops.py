"""The operations of Bring in (hub 1.250.0; hubstore/bring_in.py, static/js/bring-in.js, docs/bring-in.md): rules and chats a person already has, picked
and saved as memories.

ADMIN: the portal's, owners only like the import beside it (deny by default for the narrower admin roles). PERSON: the same for a person on their own
page (me_…): the hub, never the caller, fills device_id with the portal key of their session, so what they may read and save is judged as their own
memory_search and memory_save. Listing and comparing write nothing and are not audited; saving is, with the names of what was brought in left out."""
import store
from hubstore import bring_in

def bring_in_files(project_id=''):
 """Admin (portal): where rules may go, and the rule files (CLAUDE.md, AGENTS.md, .cursor/rules and so on) in the projects, by name."""
 return bring_in.bring_in_files_of('web',project_id)
def bring_in_check(items: list):
 """Admin (portal): what saving each piece {name, body, project_id, hub_wide} would do, the memory nearest to it and what to look at in it. Up to
 100 a call. Writes nothing."""
 return bring_in.bring_in_check_of('web',items)
def bring_in_save(items: list,replace: list | None=None,_actor=None):
 """Admin (portal): save the pieces that were ticked as memories. replace: the ones whose name is there with other text ({project_id, name, hub_wide,
 base}). The answer's `undo` takes them all out again for an hour (undo_restore)."""
 return bring_in.bring_in_save_of('web',(_actor or {}).get('user') or '',items,replace)
ADMIN={f.__name__:f for f in (bring_in_files,bring_in_check,bring_in_save)}
UNAUDITED=('bring_in_files','bring_in_check')

def _me(device_id): return store.sso_me(device_id)['user']
def me_bring_in_files(device_id: str,project_id: str=''):
 """The rule files in your projects, and where you may save a memory."""
 _me(device_id); return bring_in.bring_in_files_of(device_id,project_id)
def me_bring_in_check(device_id: str,items: list):
 """What saving each piece would do in your projects, and what is there already."""
 _me(device_id); return bring_in.bring_in_check_of(device_id,items)
def me_bring_in_save(device_id: str,items: list,replace: list | None=None):
 """Save the pieces you ticked as memories, as you."""
 return bring_in.bring_in_save_of(device_id,_me(device_id),items,replace)
PERSON={f.__name__:f for f in (me_bring_in_files,me_bring_in_check,me_bring_in_save)}
PERSON_READS={'me_bring_in_files','me_bring_in_check'}
