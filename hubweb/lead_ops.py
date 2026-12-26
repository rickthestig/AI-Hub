"""The operations of the project lead (hub 1.320.0; hubstore/project_lead.py, static/js/lead.js, docs/project-lead.md).

ADMIN, owners only (no narrower admin role has them, deny by default). The one conversation of a project is shared by its owners, and each message says whose it
is (_actor). Reading is not audited; switching, writing, answering, Start, Stop and Go on are, without the words. None is for a key, and there is no MCP tool: an
agent cannot talk to a lead or answer for a person."""
from hubstore import project_lead as pl

def lead_get(project_id: str,before: int=0,_actor=None):
 """Admin (portal), owners: a project's lead: what it does, the conversation, its work, questions, decisions, money and turns."""
 return pl.lead_get(project_id,before)
def lead_writers(project_id: str,_actor=None):
 """Admin (portal), owners: who could think for it now, models on your own computers first."""
 return pl.lead_writers(project_id,(_actor or {}).get('user') or '')
def lead_set(project_id: str,on: bool | None=None,week: float | None=None,item: float | None=None,turns: int | None=None,start: str | None=None,first: dict | None=None,second: dict | None=None,_actor=None):
 """Admin (portal), owners: switch a project's lead on or off, or change its settings. week and item: about how many US dollars its work may use in seven days,
 and one piece of work. turns: how often it may think in 24 hours. start: self (work starts by itself) or ask (you start each piece). first and second: who
 thinks for it, {computer, agent, model} from lead_writers; {} for no second."""
 return pl.lead_set(_actor,project_id,on,week,item,turns,start,first,second)
def lead_say(project_id: str,text: str,once: str='',_actor=None):
 """Admin (portal), owners: write to a project's lead. "Stop" alone stops it at once."""
 return pl.lead_say(_actor,project_id,text,once)
def lead_answer(id: str,answer: str,_actor=None):
 """Admin (portal), owners: answer one of its questions."""
 return pl.lead_answer(_actor,id,answer)
def lead_work(id: str,yes: bool,_actor=None):
 """Admin (portal), owners: start a piece of work that waits for you, or leave it out."""
 return pl.lead_work(_actor,id,yes)
def lead_note_drop(id: str,_actor=None):
 """Admin (portal), owners: take away a decision that no longer holds."""
 return pl.lead_note_drop(_actor,id)
def lead_stop(project_id: str,_actor=None):
 """Admin (portal), owners: stop at once: its thinking ends, its waiting work is held and its agents pause."""
 return pl.lead_stop(_actor,project_id)
def lead_go(project_id: str,_actor=None):
 """Admin (portal), owners: let it go on."""
 return pl.lead_go(_actor,project_id)
def lead_now(project_id: str,_actor=None):
 """Admin (portal), owners: have it look at where things stand now (one turn)."""
 return pl.lead_now(_actor,project_id)
def lead_wipe(project_id: str,_actor=None):
 """Admin (portal), owners: delete everything a lead that is off was told, decided and planned. The board's work stays."""
 return pl.lead_wipe(_actor,project_id)
def leads_waiting():
 """Admin (portal), owners: the project leads that wait for a person."""
 return pl.leads_waiting()
ADMIN={f.__name__:f for f in (lead_get,lead_writers,lead_set,lead_say,lead_answer,lead_work,lead_note_drop,lead_stop,lead_go,lead_now,lead_wipe,leads_waiting)}
UNAUDITED=('lead_get','lead_writers','leads_waiting')
