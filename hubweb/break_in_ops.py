"""The operations of the Break-in test (hub 1.325.0; hubstore/break_in.py, static/js/break-in.js, docs/break-in-test.md).

ADMIN: the portal's, owners only (deny by default for the narrower admin roles): how to break into an app is for its owner until it is fixed. DEVICE: the computer that
runs a test takes it, asks whether to go on and hands in what it found; refused to an agent's own key (server.py COMPUTER_ONLY). There is no MCP tool, so no agent can
start one, read one or say that a hole is fixed. The words of a finding are never in the audit trail: an operation names its id."""
import store
from hubstore import break_in as bi
from hubstore.admins import _owner_actor

def break_in_get(project_id: str,_actor=None): _owner_actor(_actor); return bi.break_in_get(project_id)
def break_in_hole(id: str,_actor=None): _owner_actor(_actor); return bi.break_in_hole(id)
def break_in_set(project_id: str,on: bool,writer: dict | None=None,usd: float | None=None,minutes: int | None=None,_actor=None): _owner_actor(_actor); return bi.break_in_set(project_id,on,writer,usd,minutes,_actor)
def break_in_start(project_id: str,_actor=None): _owner_actor(_actor); return bi.break_in_start(project_id,_actor)
def break_in_check(project_id: str,_actor=None): _owner_actor(_actor); return bi.break_in_check(project_id,_actor)
def break_in_stop(project_id: str,_actor=None): _owner_actor(_actor); return bi.break_in_stop(project_id,_actor)
def break_in_hole_set(id: str,state: str,_actor=None): _owner_actor(_actor); return bi.break_in_hole_set(id,state)
def break_in_task(id: str,words: dict,_actor=None): _owner_actor(_actor); return bi.break_in_task(id,words,_actor)
ADMIN={}
for _f in (break_in_get,break_in_hole,break_in_set,break_in_start,break_in_check,break_in_stop,break_in_hole_set,break_in_task): _f.__doc__=getattr(bi,_f.__name__).__doc__; ADMIN[_f.__name__]=_f
DEVICE=dict(break_in_take=store.break_in_take,break_in_step=store.break_in_step,break_in_done=store.break_in_done)
UNAUDITED=('break_in_get','break_in_hole','break_in_take','break_in_step','break_in_done')
