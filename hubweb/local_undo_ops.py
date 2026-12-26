"""The operations of Undo on a computer (hub 1.266.0; hubstore/local_undo.py, static/js/local-undo.js, docs/undo-on-a-computer.md).

DEVICE: what a computer says of the moments it keeps, and what a request it took asks; refused to an agent's own key (server.py COMPUTER_ONLY).
ADMIN: the portal's, owners only (deny by default for the narrower admin roles), for every computer. PERSON: a person's own computers on their own page
(me_...). There is no MCP tool and no way for a key: an agent cannot ask a computer to write over files or to delete its moments."""
import store
from hubstore import local_undo as lu
from hubstore.admins import _owner_actor, admin_name

def _by(actor): _owner_actor(actor); return admin_name(actor) if actor else ''
def local_undo(project_id: str='',_actor=None):
 """Admin (portal), owners: the computers that keep moments of project folders (of this project), when and how many files, whether each is on, and what was
 asked of it lately. The hub has no name of a file or folder in them."""
 _by(_actor); return lu.local_undo_of(None,project_id)
def local_undo_ask(device: str,how: str,folder: str='',moment: int=0,count: str='',_actor=None):
 """Admin (portal), owners: ask a computer: on, off, clear (delete its moments), or for a moment of a folder: count (how many files bringing it back would
 change), beside (bring it back into a new folder next to it) or place (in place; count is the id of the count the yes was given to)."""
 return lu.local_undo_ask_of(None,_by(_actor),device,how,folder,moment,count)
def local_undo_cancel(id: str,_actor=None):
 """Admin (portal), owners: take back a request the computer did not take yet."""
 _by(_actor); return lu.local_undo_cancel_of(None,id)
ADMIN={f.__name__:f for f in (local_undo,local_undo_ask,local_undo_cancel)}
DEVICE=dict(undo_report=store.undo_report,undo_request=store.undo_request)
UNAUDITED=('local_undo','undo_report','undo_request')

def _me(device_id): u=store.sso_me(device_id); return u['user'],u.get('name') or ''
def me_local_undo(device_id: str):
 """The moments your own computers keep of project folders."""
 return lu.local_undo_of(_me(device_id)[0])
def me_local_undo_ask(device_id: str,device: str,how: str,folder: str='',moment: int=0,count: str=''):
 """Ask one of your own computers: on, off, clear, count, beside or place."""
 user,name=_me(device_id); return lu.local_undo_ask_of(user,name,device,how,folder,moment,count)
def me_local_undo_cancel(device_id: str,id: str):
 """Take back a request your computer did not take yet."""
 return lu.local_undo_cancel_of(_me(device_id)[0],id)
PERSON={f.__name__:f for f in (me_local_undo,me_local_undo_ask,me_local_undo_cancel)}
PERSON_READS={'me_local_undo'}
