"""The operations of the app tester (hub 1.322.0; hubstore/app_tester.py, static/js/app-tester.js, docs/app-tester.md).

DEVICE: what the computer that tries an app asks and tells: only about the run its own task names (_at_mine), and refused to an agent's own key (server.py
COMPUTER_ONLY). ADMIN: the portal's, owners only (deny by default for the narrower admin roles): a run spends what they pay for, runs the project on their
computer and puts tasks on their board. There is no MCP tool and no page of a person's own: like the board, it is the owner's."""
import store
from hubstore.admins import _owner_actor
from hubstore.app_tester import app_tester_find as _find, app_tester_get as _get, app_tester_run as _run, app_tester_set as _set, app_tester_stop as _stop

def app_tester_get(project_id: str,_actor=None): _owner_actor(_actor); return _get(project_id)
def app_tester_set(project_id: str,on: bool | None=None,settings: dict | None=None,_actor=None): _owner_actor(_actor); return _set(project_id,on,settings,_actor)
def app_tester_run(project_id: str,_actor=None): _owner_actor(_actor); return _run(project_id,_actor)
def app_tester_stop(id: str,_actor=None): _owner_actor(_actor); return _stop(id)
def app_tester_find(id: str,do: str,_actor=None): _owner_actor(_actor); return _find(id,do)
ADMIN={}
for _f,_g in ((app_tester_get,_get),(app_tester_set,_set),(app_tester_run,_run),(app_tester_stop,_stop),(app_tester_find,_find)): _f.__doc__=_g.__doc__; ADMIN[_f.__name__]=_f
DEVICE=dict(app_test_begin=store.app_test_begin,app_test_step=store.app_test_step,app_test_fault=store.app_test_fault,app_test_end=store.app_test_end)
UNAUDITED=('app_tester_get','app_test_begin','app_test_step','app_test_fault','app_test_end')
