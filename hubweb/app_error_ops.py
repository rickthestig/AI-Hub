"""The operations of New errors after a deploy (hub 1.278.0; hubstore/app_errors.py, static/js/app-errors.js, docs/new-errors-after-a-deploy.md).

DEVICE: for which projects a computer is to look at its app's log, and what it found; refused to an agent's own key (server.py COMPUTER_ONLY). ADMIN: the
portal's, owners only (deny by default for the narrower admin roles): a log may say what only an owner should read, and switching it on sends text from it here.
There is no MCP tool and no page of a person's own: like the board, it is the owner's."""
import store
from hubstore.admins import _owner_actor
from hubstore.app_errors import app_errors_get as _get, app_errors_list as _list, app_errors_set as _set, app_errors_task as _task, app_errors_watch as _watch

def app_errors_list(project_id: str,_actor=None): _owner_actor(_actor); return _list(project_id)
def app_errors_get(id: str,_actor=None): _owner_actor(_actor); return _get(id)
def app_errors_set(id: str,state: str,_actor=None): _owner_actor(_actor); return _set(id,state)
def app_errors_task(id: str,title: str,detail: str='',add: dict | None=None,_actor=None): _owner_actor(_actor); return _task(id,title,detail,add,_actor)
def app_errors_watch(project_id: str,on: bool,_actor=None): _owner_actor(_actor); return _watch(project_id,on,_actor)
ADMIN={}
for _f,_g in ((app_errors_list,_list),(app_errors_get,_get),(app_errors_set,_set),(app_errors_task,_task),(app_errors_watch,_watch)): _f.__doc__=_g.__doc__; ADMIN[_f.__name__]=_f
DEVICE=dict(app_errors_want=store.app_errors_want,app_errors_report=store.app_errors_report)
UNAUDITED=('app_errors_list','app_errors_get','app_errors_want','app_errors_report')
