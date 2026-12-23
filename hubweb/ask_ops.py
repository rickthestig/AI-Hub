"""Answering a waiting agent from the portal or a phone (hub 1.251.0; storage and rules: hubstore/agent_asks.py, docs/answer-an-agent.md).

ADMIN: the portal's: the hub's own account and each co-owner see and answer the questions of their own computers. PERSON: a person's own page (me_…): the
hub, never the caller, fills device_id with the portal key of their session. DEVICE: what the computer that asked says and hears: it opens a
question, looks for the answer and closes it. There is no way to answer for a computer's key, a connected app or a tool, and allowing is a call of
its own that needs a sign-in from the last few minutes (portal_login.STEPUP, sso_ops.PERSON_STEPUP). Kept apart from operations.py, which imports this."""
import store
from hubstore import agent_asks

def _of(_actor): return (_actor or {}).get('user') or ''
def agent_asks_list(_actor=None):
 """Admin (portal): what your agents ask you now, those answered in the last minutes, and that other people's agents wait (no words)."""
 return agent_asks.agent_asks_list(_of(_actor))
def agent_ask_get(id,_actor=None):
 """Admin (portal): one question of an agent of yours, whole, and whether it may be allowed from here."""
 return agent_asks.agent_ask_get(_of(_actor),id)
def agent_ask_answer(id,fp,action,choices=None,words='',_actor=None):
 """Admin (portal): answer an agent of yours without allowing anything: deny (words: what to do instead), answer (choices), go_on (words, for a
 turn that ended with a question) or dismiss. fp: the fingerprint of what was shown."""
 return agent_asks.agent_ask_answer(_of(_actor),'web',id,fp,action,choices,words)
def agent_ask_allow(id,fp,_session_fresh=False,_actor=None):
 """Admin (portal), fresh sign-in: allow the one command or plan that was shown, once. Needs a signed-in browser: the web token that scripts on
 the hub's own computer use, or a login in front of the hub alone, is not enough."""
 if _session_fresh is not True: raise store.Forbidden('Allowing something from here needs the portal\'s own sign-in: turn on portal sign-in (Settings, Account, Sign-in and passkeys), or answer on the computer')
 return agent_asks.agent_ask_allow(_of(_actor),id,fp)
ADMIN={f.__name__:f for f in (agent_asks_list,agent_ask_get,agent_ask_answer,agent_ask_allow)}
UNAUDITED=('agent_asks_list','agent_ask_get')
DEVICE={f.__name__:f for f in (agent_asks.agent_ask_open,agent_asks.agent_ask_look,agent_asks.agent_ask_close)}

# ---- a person on their own page ------------------------------------------------------------------------------------------------------------
def _me(device_id): return store.sso_me(device_id)['user']
def me_agent_asks_list(device_id: str):
 """What the agents on your own computers ask you now."""
 return agent_asks.agent_asks_list(_me(device_id))
def me_agent_ask_get(device_id: str,id: str):
 """One question of an agent of yours, whole."""
 return agent_asks.agent_ask_get(_me(device_id),id)
def me_agent_ask_answer(device_id: str,id: str,fp: str,action: str,choices: list | None=None,words: str=''):
 """Answer an agent of yours without allowing anything, as agent_ask_answer does in the portal."""
 user=_me(device_id)
 if action=='go_on': store.authorize(device_id,'prompt_handoff_create',dict(prompt=words))   # a key that may not hand work out may not here either
 return agent_asks.agent_ask_answer(user,device_id,id,fp,action,choices,words)
def me_agent_ask_allow(device_id: str,id: str,fp: str):
 """Fresh sign-in: allow the one command or plan of an agent of yours that was shown, once."""
 return agent_asks.agent_ask_allow(_me(device_id),id,fp)
PERSON={f.__name__:f for f in (me_agent_asks_list,me_agent_ask_get,me_agent_ask_answer,me_agent_ask_allow)}
PERSON_READS={'me_agent_asks_list','me_agent_ask_get'}
PERSON_STEPUP={'me_agent_ask_allow'}
