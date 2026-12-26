"""The operations of how a computer is used: Always on, or Comes and goes (hub 1.262.0; hubstore/computer_use.py, static/js/computer-use.js, docs/other-computers.md).

ADMIN: the portal's, owners only (deny by default for the narrower admin roles): it decides what the hub tells its owners about any computer. PERSON: a person's
own computers on their own page (me_...). It changes no permission and sends nothing to a computer."""
import store
from hubstore import computer_use as cu
from hubstore.admins import _owner_actor, admin_name

def computer_uses(_actor=None):
 """Admin (portal), owners: every computer with how it is used (uses: on, Always on, or sleeps, Comes and goes) and how it stands now, in words (state)."""
 _owner_actor(_actor); return cu.computer_uses_of()
def computer_use_set(id: str,uses: str,_actor=None):
 """Admin (portal), owners: say how a computer (id: pc-..., or a key's id) is used. sleeps: no alert when it is off, only when work has waited an hour for it."""
 _owner_actor(_actor); out=cu.computer_use_set_of(None,id,uses,admin_name(_actor) if _actor else ''); store.hh_forget(); return out
ADMIN={f.__name__:f for f in (computer_uses,computer_use_set)}
UNAUDITED=('computer_uses',)

def _me(device_id): u=store.sso_me(device_id); return u['user'],u.get('name') or ''
def me_computer_uses(device_id: str):
 """Your own computers: how each is used, and how it stands now."""
 return cu.computer_uses_of(_me(device_id)[0])
def me_computer_use_set(device_id: str,id: str,uses: str):
 """Say whether one of your own computers is always on, or comes and goes."""
 user,name=_me(device_id); out=cu.computer_use_set_of(user,id,uses,name); store.hh_forget(); return out
PERSON={f.__name__:f for f in (me_computer_uses,me_computer_use_set)}
PERSON_READS={'me_computer_uses'}
