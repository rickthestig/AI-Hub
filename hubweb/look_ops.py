"""The operations of Waiting for you: at most N (hub 1.273.0; hubstore/look_limit.py, static/js/look-limit.js, static/js/me-look-limit.js, docs/waiting-for-you.md).

ADMIN: the portal's. The number and Send it now are an owner's (deny by default for the narrower admin roles, hubstore/admins.py); auditors and security admins read.
PERSON: a project's maintainers set its number on their own page. No key and no MCP tool: an agent does not decide how much waits for a person."""
import store
def me_look_limit(device_id: str,project_id: str=''):
 """The projects you maintain, and how many things of one of them (project_id, else the first) may wait for a person before agents start nothing new there."""
 return store.me_look_limit_of(device_id,project_id)
def me_look_limit_set(device_id: str,project_id: str,most: int | None=None):
 """Set that number for a project you maintain: 1 to 50, 0 for no limit, none to follow the hub."""
 return store.me_look_limit_set_of(device_id,project_id,most)
ADMIN={f.__name__:f for f in (store.look_limit_get,store.look_limit_set,store.look_waiting,store.board_task_go)}
UNAUDITED=('look_limit_get','look_waiting')
PERSON={f.__name__:f for f in (me_look_limit,me_look_limit_set)}
PERSON_READS=frozenset({'me_look_limit'})
