"""The operations of Ask the hub (hub 1.252.0; storage and finding: hubstore/hub_answers.py; page: static/js/hub-answers.js).

ADMIN: the portal's, the hub's own account and each co-owner with questions of their own (_actor says whose). PERSON: the same for a person on their own page
(me_…): the hub, never the caller, fills device_id with the portal key of their session, so they find what they may read and their answers are written on
their own computers. Finding sources and reading are not audited; having an answer written, stopping it and forgetting are (never the words). No operation
for a computer or an agent: those have brief_me and memory_find."""
import store
from hubstore import hub_answers as ha

def _of(_actor): return (_actor or {}).get('user') or ''
def ask_sources(question='',project_id='',after='',again='',_actor=None):
 """Admin (portal): ask a question: what the hub holds about it, with no model. project_id: only there. after: the question of yours it follows up on. again:
 one of yours to look up afresh."""
 return ha.ask_sources(_of(_actor),'web',question,project_id,after,again)
def ask_write(id,writer: dict,_actor=None):
 """Admin (portal): have one writer ({computer, agent, model}, from the writers of ask_get) write an answer from the sources of this question."""
 return ha.ask_write(_of(_actor),'web',id,writer)
def ask_get(id,stamp='',_actor=None):
 """Admin (portal): one question of yours with its follow-ups, sources and answers, and who could write one now."""
 return ha.ask_get(_of(_actor),'web',id,stamp)
def ask_source(id,n: int,_actor=None):
 """Admin (portal): one numbered source of a question of yours, as it is now."""
 return ha.ask_source(_of(_actor),'web',id,n)
def asks_list(limit=50,_actor=None):
 """Admin (portal): your earlier questions, the newest first."""
 return ha.asks_list(_of(_actor),limit)
def ask_stop(id,_actor=None):
 """Admin (portal): stop the answer that is being written."""
 return ha.ask_stop(_of(_actor),'web',id)
def ask_forget(id,_actor=None):
 """Admin (portal): forget a question of yours with its follow-ups and answers."""
 return ha.ask_forget(_of(_actor),id)
ADMIN={f.__name__:f for f in (ask_sources,ask_write,ask_get,ask_source,asks_list,ask_stop,ask_forget)}
UNAUDITED=('ask_sources','ask_get','ask_source','asks_list')

def _me(device_id): return store.sso_me(device_id)['user']
def me_ask_sources(device_id: str,question: str='',project_id: str='',after: str='',again: str=''):
 """Ask a question: what the hub holds about it that you may read."""
 return ha.ask_sources(_me(device_id),device_id,question,project_id,after,again)
def me_ask_write(device_id: str,id: str,writer: dict):
 """Have an answer written on one of your own computers."""
 user=_me(device_id); store.authorize(device_id,'prompt_handoff_create',{})   # a key that may not hand work out may not here either
 return ha.ask_write(user,device_id,id,writer)
def me_ask_get(device_id: str,id: str,stamp: str=''):
 """One question of yours."""
 return ha.ask_get(_me(device_id),device_id,id,stamp)
def me_ask_source(device_id: str,id: str,n: int):
 """One source of a question of yours, as it is now."""
 return ha.ask_source(_me(device_id),device_id,id,n)
def me_asks_list(device_id: str,limit: int=50):
 """Your earlier questions."""
 return ha.asks_list(_me(device_id),limit)
def me_ask_stop(device_id: str,id: str):
 """Stop the answer that is being written for you."""
 return ha.ask_stop(_me(device_id),device_id,id)
def me_ask_forget(device_id: str,id: str):
 """Forget a question of yours."""
 return ha.ask_forget(_me(device_id),id)
PERSON={f.__name__:f for f in (me_ask_sources,me_ask_write,me_ask_get,me_ask_source,me_asks_list,me_ask_stop,me_ask_forget)}
PERSON_READS={'me_ask_sources','me_ask_get','me_ask_source','me_asks_list','me_ask_forget'}   # finding and reading; a list of one's own questions changes nothing anybody else sees
