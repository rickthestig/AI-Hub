"""The operations of Start from outside (hub 1.261.0; hubstore/outside.py, static/js/outside.js, docs/start-from-outside.md): a project's addresses that a
script or another service calls. Owners make, open and change them (server.py passes _actor); making one, a new way in, turning it on and letting more
through ask for a fresh sign-in (portal_login.STEPUP), since what they open answers without one. Closing never does, and a security admin may too. Auditors and
security admins see that an address exists and what became of its calls, never the words that came. No operation for a key, no MCP tool and not the admin API:
an agent that could make or read an address could start its own work. The token and the signing secret are in one answer only, and never in the trail."""
from hubstore import outside as od
from hubstore.admins import _owner_actor, admin_name

def _by(actor): return admin_name(actor) if actor else 'You (portal)'
def _who(actor): _owner_actor(actor); return (actor or {}).get('user') or ''
def _mine(actor): return not actor or actor.get('role')=='owner'
def outside_get(project_id: str,_actor=None):
 """Admin (portal): a project's addresses for work from outside: what each starts, whether it is on, what came lately and what became of it. Never the address
 or its secret. What came, and the names a message held, for owners alone."""
 return od.outside_list(project_id,_mine(_actor))
def outside_make(project_id: str,name: str,then: str='task',work: dict | None=None,proof: str='address',ask: bool=True,max_day: int=10,tools: bool=False,_actor=None):
 """Admin (portal), owners, fresh sign-in: make an address. It listens at first: it shows what comes and starts nothing. then: task (work: title, text, how item,
 small or big), person (words, more, who, who_name, days) or alert. proof: address (whoever knows it may call) or signed. ask: each start waits for a yes.
 The answer holds its path, and for signed the secret, this once."""
 return od.outside_make_of(_who(_actor),_by(_actor),project_id,name,then,work or {},proof,ask,max_day,tools)
def outside_set(project_id: str,id: str,name: str | None=None,work: dict | None=None,fields: list | None=None,only: dict | bool | None=False,ask: bool | None=None,
 max_day: int | None=None,tools: bool | None=None,seen: float | None=None,_actor=None):
 """Admin (portal), owners: change an address. fields: what of a message its work may use, each {path, name, kind words, list, number, yesno or day, choices}.
 only: {path, is}, null for none, left out as it is. Letting more through (ask off, tools, a higher max_day, and another work, fields or only
 while it is on without a yes) is outside_loosen's. seen: its `updated` as you saw it."""
 return od.outside_set_of(project_id,id,False,_who(_actor),name,work,fields,only,ask,max_day,tools,seen)
def outside_loosen(project_id: str,id: str,name: str | None=None,work: dict | None=None,fields: list | None=None,only: dict | bool | None=False,ask: bool | None=None,
 max_day: int | None=None,tools: bool | None=None,seen: float | None=None,_actor=None):
 """Admin (portal), owners, fresh sign-in: as outside_set, and it may let more through: start without a yes (then what it makes may land by itself too), use the
 project's tools, start more often, or start other work than before while it needs no yes."""
 return od.outside_set_of(project_id,id,True,_who(_actor),name,work,fields,only,ask,max_day,tools,seen)
def outside_renew(project_id: str,id: str,_actor=None):
 """Admin (portal), owners, fresh sign-in: a new address, or a new signing secret. The old one stops now."""
 _who(_actor); return od.outside_renew_of(project_id,id)
def outside_on(project_id: str,id: str,listen: bool=False,_actor=None):
 """Admin (portal), owners, fresh sign-in: turn an address on, or have it listen: it shows the next message and starts nothing."""
 return od.outside_on_of(_who(_actor),_by(_actor),project_id,id,listen)
def outside_off(project_id: str,id: str,_actor=None):
 """Admin (portal), owners and security admins: turn an address off. It answers nothing from now on."""
 return od.outside_off_of(project_id,id,admin_name(_actor))
def outside_remove(project_id: str,id: str,_actor=None):
 """Admin (portal), owners and security admins: remove an address and the list of what came. Work it started stays on the board."""
 return od.outside_remove_of(project_id,id)
def outside_look(project_id: str,id: str,_actor=None):
 """Admin (portal), owners: the task the last message would start, word for word. Starts nothing."""
 _who(_actor); return od.outside_look_of(project_id,id)
def outside_call_act(project_id: str,id: str,act: str,_actor=None):
 """Admin (portal), owners: a message that was held back: start (its work still asks for its yes on the board) or leave. leave_all: id is the address, and every
 message it holds back is left."""
 _who(_actor); return od.outside_call_act_of(project_id,id,act)
ADMIN={f.__name__:f for f in (outside_get,outside_make,outside_set,outside_loosen,outside_renew,outside_on,outside_off,outside_remove,outside_look,outside_call_act)}
UNAUDITED=('outside_get','outside_look')
