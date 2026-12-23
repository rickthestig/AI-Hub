"""The operations of tasks for people (hub 1.259.0; hubstore/people_tasks.py, static/js/people-tasks.js, docs/tasks-for-people.md).

ADMIN: the portal's, owners only (the hub's own account and co-owners; deny by default for the narrower admin roles, since these are personal words).
server.py passes _actor, so "You" is who is asking. PERSON: a person's own page (me_…): only what was given to them; the hub, never the caller, fills device_id with
the portal key of their session. There is no operation for a computer's key, an app or an agent, and no MCP tool.
What a person writes is in arguments whose names the trail never keeps (audit_web.SECRET_WORDS: ..._text and answer); it says who did what to which id."""
import store
from hubstore import people_tasks as pt
from hubstore.admins import _owner_actor, admin_name

def _who(actor): _owner_actor(actor); return (actor or {}).get('user') or ''
def people_tasks_list(project_id: str='',done: int=20,_actor=None):
 """Admin (portal), owners: the open tasks for people (late first, then by date), those cancelled that work still waits for, the last `done` finished ones, and the
 people who can be given one. project_id: only a project's."""
 return pt.people_tasks_list_of(_who(_actor),project_id,done)
def people_task_get(id: str,_actor=None):
 """Admin (portal), owners: one task for a person, with the work that waits for it."""
 return pt.people_task_get_of(_who(_actor),id)
def people_task_add(text: str,more_text: str='',who_text: str='me',name_text: str='',due_text: str='',tz: str='',utc_offset: int | None=None,project_id: str='',remind: bool=True,
 waits: list | None=None,_actor=None):
 """Admin (portal), owners: give a person a task. who_text: 'me' (you), '' (the hub's own account), a person's id, or 'name' with name_text for somebody without an account,
 whom the hub never writes to: it reminds you. due_text: '2027-01-08' or '2027-01-08T14:00' in tz. waits: board tasks and items still in To do that go on when it is done."""
 return pt.people_task_add_of(_who(_actor),text,more_text,who_text,name_text,due_text,tz,utc_offset,project_id,remind,waits)
def people_task_set(id: str,text: str | None=None,more_text: str | None=None,who_text: str | None=None,name_text: str | None=None,due_text: str | None=None,tz: str | None=None,
 utc_offset: int | None=None,project_id: str | None=None,remind: bool | None=None,waits: list | None=None,seen: float | None=None,_actor=None):
 """Admin (portal), owners: change an open task, or give one that came back to someone else. What is left out stays; waits is the whole list. seen: its `updated` as you
 saw it, so a change somebody made meanwhile is not lost."""
 return pt.people_task_set_of(_who(_actor),id,text,more_text,who_text,name_text,due_text,tz,utc_offset,project_id,remind,waits,seen)
def people_task_done(id: str,answer: str='',_actor=None):
 """Admin (portal), owners: a task for a person is done. The work that waited goes on, and its agents read answer (what came of it) as quoted text."""
 return pt.people_task_done_of(_who(_actor),id,answer)
def people_task_back(id: str,_actor=None):
 """Admin (portal), owners: put a finished or cancelled task back. Work that has not gone out since waits again (held); the rest is on its way (gone_on)."""
 return pt.people_task_back_of(_who(_actor),id)
def people_task_cancel(id: str,let_go: bool=False,_actor=None):
 """Admin (portal), owners: cancel a task for a person. Work that waits stays waiting, unless let_go says that it goes on without it."""
 return pt.people_task_cancel_of(_who(_actor),id,let_go)
def people_task_let_go(id: str,_actor=None):
 """Admin (portal), owners: the work that waits for this task goes on without it. The task itself stays as it is."""
 return pt.people_task_let_go_of(_who(_actor),id)
def people_task_remove(id: str,undo: bool=False,_actor=None):
 """Admin (portal), owners: delete a finished or cancelled task. undo: keep it for an hour and answer with `undo`, the value undo_restore takes."""
 return pt.people_task_remove_of(_who(_actor),id,undo,admin_name(_actor) if _actor else '')
ADMIN={f.__name__:f for f in (people_tasks_list,people_task_get,people_task_add,people_task_set,people_task_done,people_task_back,people_task_cancel,people_task_let_go,people_task_remove)}
UNAUDITED=('people_tasks_list','people_task_get')

# ---- a person on their own page ------------------------------------------------------------------------------------------------------------
def _me(device_id): return store.sso_me(device_id)['user']
def me_people_tasks(device_id: str):
 """The tasks you were given: what, by when, from whom, in which project, and whether work waits for it; and the last ones you finished."""
 return pt.me_people_tasks_of(_me(device_id))
def me_people_done(device_id: str,id: str,answer: str=''):
 """A task you were given is done. answer: what came of it; when agents wait for it, they read these words."""
 return pt.me_people_done_of(_me(device_id),device_id,id,answer)
def me_people_cant(device_id: str,id: str,why_text: str=''):
 """You can't do a task you were given: it goes back to who gave it, with why_text."""
 return pt.me_people_cant_of(_me(device_id),id,why_text)
PERSON={f.__name__:f for f in (me_people_tasks,me_people_done,me_people_cant)}
PERSON_READS={'me_people_tasks'}
