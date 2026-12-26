"""The operations of Not saved yet (hub 1.277.0; hubstore/unsaved.py, static/js/unsaved.js, docs/not-saved-yet.md).

DEVICE: what a computer says of its project folders, and what a request it took asks; refused to an agent's own key (server.py COMPUTER_ONLY). ADMIN: the
portal's, owners only (deny by default for the narrower admin roles), for every computer. PERSON: a person's own computers (me_...). There is no MCP tool and
no way for a key: an agent cannot have another computer save what somebody left there."""
import store
from hubstore import unsaved as uns
from hubstore.admins import _owner_actor, admin_name

def _by(actor): _owner_actor(actor); return admin_name(actor) if actor else ''
def unsaved_list(project_id: str='',_actor=None):
 """Admin (portal), owners: what is not saved yet in the project folders on computers (of this project): counts and since when, the revision each stands at,
 and which computers say nothing. No file's name. late: older than the time Home speaks of (hours, 0 for never)."""
 _by(_actor); return uns.unsaved_of(None,project_id)
def unsaved_save(device: str,folder: str,anyway: bool=False,_actor=None):
 """Admin (portal), owners: have a computer save a project folder now, as at the end of an agent's turn. anyway: also while an agent is in the middle of one."""
 return uns.unsaved_save_of(None,_by(_actor),device,folder,anyway)
def unsaved_cancel(id: str,_actor=None):
 """Admin (portal), owners: take back a request the computer did not take yet."""
 _by(_actor); return uns.unsaved_cancel_of(None,id)
def unsaved_switch(device: str,on: bool,_actor=None):
 """Admin (portal), owners: whether a computer says what is not saved on it."""
 _by(_actor); return uns.unsaved_switch_of(None,device,on)
def unsaved_hours_set(hours: int,_actor=None):
 """Admin (portal), owners: after how many hours Home says that something is not saved: 0 (never), 12, 24, 72 or 168."""
 _by(_actor); return uns.unsaved_hours_put(hours)
ADMIN={f.__name__:f for f in (unsaved_list,unsaved_save,unsaved_cancel,unsaved_switch,unsaved_hours_set)}
DEVICE=dict(unsaved_report=store.unsaved_report,unsaved_request=store.unsaved_request)
UNAUDITED=('unsaved_list','unsaved_report','unsaved_request')

def _me(device_id): u=store.sso_me(device_id); return u['user'],u.get('name') or ''
def me_unsaved(device_id: str):
 """What is not saved yet in the project folders on your own computers."""
 return uns.unsaved_of(_me(device_id)[0])
def me_unsaved_save(device_id: str,device: str,folder: str,anyway: bool=False):
 """Have one of your own computers save a project folder now."""
 user,name=_me(device_id); return uns.unsaved_save_of(user,name,device,folder,anyway)
def me_unsaved_cancel(device_id: str,id: str):
 """Take back a request your computer did not take yet."""
 return uns.unsaved_cancel_of(_me(device_id)[0],id)
def me_unsaved_switch(device_id: str,device: str,on: bool):
 """Whether one of your own computers says what is not saved on it."""
 return uns.unsaved_switch_of(_me(device_id)[0],device,on)
PERSON={f.__name__:f for f in (me_unsaved,me_unsaved_save,me_unsaved_cancel,me_unsaved_switch)}
PERSON_READS={'me_unsaved'}
