"""The operations of Update by themselves (hub 1.265.0; hubstore/client_rounds.py, static/js/client-updates.js, docs/updates-by-themselves.md).

ADMIN: the portal's, for the hub's own computers; the switch needs what Update all computers needs (update_request). PERSON: a person's own computers on their own page
(me_...), with a switch of their own. What is asked of a computer is the update task it always knew; it can refuse it as before."""
import store
from hubstore import client_rounds as cr
from hubstore.admins import admin_name

def client_updates():
 """Admin (portal): whether the hub's own computers update by themselves, and how the round of the client that this hub carries stands, computer by computer."""
 return cr.client_updates_of('')
def client_updates_set(on: bool | None=None,first: str | None=None,_actor=None):
 """Admin (portal): switch Update by themselves on or off (off as installed), and say which computer goes first (pc-..., or empty: the hub picks one)."""
 return _done(cr.client_updates_set_of('',on,first,admin_name(_actor) if _actor else ''))
def client_updates_again(_actor=None):
 """Admin (portal): go on with a round that stopped: the same version is tried again."""
 return _done(cr.client_updates_again_of('',admin_name(_actor) if _actor else ''))
def client_updates_leave(_actor=None):
 """Admin (portal): leave a round that stopped as it is. The computers keep what they have until the hub carries a newer client."""
 return _done(cr.client_updates_leave_of('',admin_name(_actor) if _actor else ''))
def _done(out): store.hh_forget(); return out
ADMIN={f.__name__:f for f in (client_updates,client_updates_set,client_updates_again,client_updates_leave)}
UNAUDITED=('client_updates',)

def _me(device_id): u=store.sso_me(device_id); return u['user'],u.get('name') or ''
def me_client_updates(device_id: str):
 """Whether your own computers update by themselves, and how it stands."""
 return cr.client_updates_of(_me(device_id)[0])
def me_client_updates_set(device_id: str,on: bool | None=None,first: str | None=None):
 """Switch Update by themselves on or off for your own computers, and say which goes first."""
 user,name=_me(device_id); return cr.client_updates_set_of(user,on,first,name)
def me_client_updates_again(device_id: str):
 """Try the version again that stopped on one of your computers."""
 user,name=_me(device_id); return cr.client_updates_again_of(user,name)
def me_client_updates_leave(device_id: str):
 """Leave your computers as they are until the hub carries a newer client."""
 user,name=_me(device_id); return cr.client_updates_leave_of(user,name)
PERSON={f.__name__:f for f in (me_client_updates,me_client_updates_set,me_client_updates_again,me_client_updates_leave)}
PERSON_READS={'me_client_updates'}
