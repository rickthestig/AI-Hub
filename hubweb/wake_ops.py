"""The operations of waking a sleeping computer (hub 1.258.0; hubstore/wake_up.py, static/js/wake-up.js, docs/other-computers.md).

DEVICE: what a computer reports while its owner allows it there, and what a sender asks for; refused to an agent's own key (server.py COMPUTER_ONLY).
ADMIN: the portal's, owners only (deny by default for the narrower admin roles): the hub account's computers, and a co-owner's own. On a hub for one person
every computer. PERSON: a person's own computers on their own page (me_...). What they let the hub do is only ever to wake a computer that says it may be
woken, through another one of the same person that says it may send."""
import store
from hubstore import wake_up as wu
from hubstore.admins import _owner_actor, admin_name

def _who(actor): _owner_actor(actor); return ('',(actor or {}).get('user') or '')
def _by(actor): return admin_name(actor) if actor else ''
def computer_wakes(_actor=None):
 """Admin (portal), owners: which of your computers may be woken or may wake others (they said so themselves, aihub.py wake on), whether each is awake, who
 could wake it now or why nobody can, whether the hub may do it by itself, and what became of the last try. A hardware address is shown as its last four characters."""
 return wu.computer_wakes_of(_who(_actor))
def computer_wake(id: str,_actor=None):
 """Admin (portal), owners: wake one of your computers (id: pc-...): another of your computers on its network sends the signal. The answer is the try; its
 state is asked, sent, awake, no_answer or failed (computer_wakes says how it goes on)."""
 return wu.computer_wake_of(_who(_actor),id,_by(_actor))
def computer_wake_set(id: str,by_itself: bool,quiet_from: str='',quiet_to: str='',tz: str='',_actor=None):
 """Admin (portal), owners: when work waits for this computer, may the hub wake it by itself (by_itself), and in which hours not (22:00 to 07:00 goes over
 midnight; both empty: any time), in the time zone tz. by_itself false needs no hours: the ones it had stay."""
 return wu.computer_wake_set_of(_who(_actor),id,by_itself,quiet_from,quiet_to,tz,_by(_actor))
ADMIN={f.__name__:f for f in (computer_wakes,computer_wake,computer_wake_set)}
DEVICE=dict(wake_report=store.wake_report,wake_target=store.wake_target)
UNAUDITED=('computer_wakes','wake_report','wake_target')

def _me(device_id): u=store.sso_me(device_id); return u['user'],u.get('name') or ''
def me_computer_wakes(device_id: str):
 """Your own computers that may be woken or may wake others, and how each is."""
 return wu.computer_wakes_of((_me(device_id)[0],))
def me_computer_wake(device_id: str,id: str):
 """Wake one of your own computers, through another one of yours on its network."""
 user,name=_me(device_id); return wu.computer_wake_of((user,),id,name)
def me_computer_wake_set(device_id: str,id: str,by_itself: bool,quiet_from: str='',quiet_to: str='',tz: str=''):
 """When work waits for this computer of yours: may the hub wake it by itself, and in which hours not."""
 user,name=_me(device_id); return wu.computer_wake_set_of((user,),id,by_itself,quiet_from,quiet_to,tz,name)
PERSON={f.__name__:f for f in (me_computer_wakes,me_computer_wake,me_computer_wake_set)}
PERSON_READS={'me_computer_wakes'}
