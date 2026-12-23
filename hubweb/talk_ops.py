"""The operations of conversations with an agent and of files with a request (hub 1.241.0; storage: hubstore/talks.py, hubstore/ask_files.py;
pages: static/js/talk.js in the portal and on a person's own page).

ADMIN: the portal's. The hub's own account and each co-owner have their own conversations; the messages go out as the portal, as quick tasks do.
PERSON: the same for a person on their own page (me_…): the hub, never the caller, fills device_id with the portal key of their session, so
each call is theirs, their messages go only to their own computers, and what their key may not do (guardrails: hand-offs) stops them here too.
DEVICE: what a computer asks and says about a message it has taken. Kept apart from operations.py, which imports this."""
import store
from hubstore import ask_files, talks

def _of(_actor): return (_actor or {}).get('user') or ''
def talk_send(message,id='',to='',agent='',model='',fresh=False,files=None,about=None,again='',_actor=None):
 """Admin (portal): write to an agent: the first message of a new conversation, or the next one of `id`. to: a computer (pc-… id), a client's key,
 "auto" or '' (whichever takes it first); agent and model as for a quick task; files: ids talk_file_put gave; about: an agent's last result
 ({client, agent, session}) to begin with. When the conversation cannot go on where it was, nothing is sent and the answer says why (cannot):
 fresh=true then starts afresh with the earlier messages quoted. again: a message of this conversation whose files go along once more."""
 return talks.talk_send(_of(_actor),'web',message,id,to,agent,model,fresh,files,about,again)
def talk_from(handoff_id,_actor=None):
 """Admin (portal): go on from a finished quick task: the conversation it is in, or a new one that begins with it."""
 return talks.talk_from(_of(_actor),'web',handoff_id)
def talks_list(q='',archived=False,limit=50,_actor=None):
 """Admin (portal): your conversations with agents, the newest news first; q looks in titles, messages and answers."""
 return talks.talks_list(_of(_actor),q,archived,limit)
def talk_get(id,before=0,stamp='',_actor=None):
 """Admin (portal): one conversation of yours with its newest messages, where the last one stands, and whether it can go on."""
 return talks.talk_get(_of(_actor),id,before,stamp)
def talk_message(handoff_id,_actor=None):
 """Admin (portal): one message of yours with its answer whole."""
 return talks.talk_message(_of(_actor),handoff_id)
def talk_links(handoffs: list,_actor=None):
 """Admin (portal): {quick task: your conversation it is in}, for lists of quick tasks."""
 if not isinstance(handoffs,list) or len(handoffs)>400 or any(not isinstance(x,str) for x in handoffs): raise ValueError('handoffs: up to 400 ids')
 return talks.talk_ids(_of(_actor),handoffs)
def talk_places(_actor=None):
 """Admin (portal): the computers a message can go to, with their agents."""
 return talks.talk_places('')
def talk_set(id,title=None,archived=None,_actor=None):
 """Admin (portal): rename a conversation, put it away or bring it back."""
 return talks.talk_set(_of(_actor),id,title,archived)
def talk_stop(id,_actor=None):
 """Admin (portal): stop the message an agent works on now."""
 return talks.talk_stop(_of(_actor),id)
def talk_file_put(name,data,_actor=None):
 """Admin (portal): one picture or file (base64) for the next message, quick task or board item; its id goes in that call's files."""
 return ask_files.ask_file_put(_of(_actor),name,data)
def talk_file_drop(id,_actor=None):
 """Admin (portal): forget a file that was not sent yet."""
 return ask_files.ask_file_drop(_of(_actor),id)
def talk_file_read(id,_actor=None):
 """Admin (portal): one file you sent, or one that came with a board item: {name, mime, size, data (base64)}."""
 return ask_files.ask_file_read(_of(_actor),id,lambda c,r: r['place'].startswith('b:'))
ADMIN={f.__name__:f for f in (talk_send,talk_from,talks_list,talk_get,talk_message,talk_links,talk_places,talk_set,talk_stop,talk_file_put,talk_file_drop,talk_file_read)}
UNAUDITED=('talks_list','talk_get','talk_message','talk_links','talk_places','talk_file_read')
DEVICE=dict(prompt_handoff_file=ask_files.prompt_handoff_file,talk_report=talks.talk_report)

# ---- a person on their own page ------------------------------------------------------------------------------------------------------------
def _me(device_id): return store.sso_me(device_id)['user']
def me_talk_send(device_id: str,message: str,id: str='',to: str='',agent: str='',model: str='',fresh: bool=False,files: list | None=None,again: str=''):
 """Write to an agent on one of your own computers, as talk_send does in the portal."""
 user=_me(device_id); store.authorize(device_id,'prompt_handoff_create',dict(prompt=message,to=to))   # a key that may not hand work out may not here either
 return talks.talk_send(user,device_id,message,id,to,agent,model,fresh,files,None,again)
def me_talks_list(device_id: str,q: str='',archived: bool=False,limit: int=50):
 """Your conversations with agents."""
 return talks.talks_list(_me(device_id),q,archived,limit)
def me_talk_get(device_id: str,id: str,before: int=0,stamp: str=''):
 """One of your conversations."""
 return talks.talk_get(_me(device_id),id,before,stamp)
def me_talk_message(device_id: str,handoff_id: str):
 """One message of yours with its answer whole."""
 return talks.talk_message(_me(device_id),handoff_id)
def me_talk_places(device_id: str):
 """Your computers and their agents."""
 return talks.talk_places(_me(device_id))
def me_talk_set(device_id: str,id: str,title: str | None=None,archived: bool | None=None):
 """Rename one of your conversations, put it away or bring it back."""
 return talks.talk_set(_me(device_id),id,title,archived)
def me_talk_stop(device_id: str,id: str):
 """Stop the message an agent of yours works on now."""
 return talks.talk_stop(_me(device_id),id)
def me_talk_file_put(device_id: str,name: str,data: str):
 """One picture or file (base64) for your next message."""
 user=_me(device_id); store.authorize(device_id,'prompt_handoff_create',{})
 return ask_files.ask_file_put(user,name,data)
def me_talk_file_drop(device_id: str,id: str):
 """Forget a file of yours that was not sent yet."""
 return ask_files.ask_file_drop(_me(device_id),id)
def me_talk_file_read(device_id: str,id: str):
 """One file you sent."""
 return ask_files.ask_file_read(_me(device_id),id)
PERSON={f.__name__:f for f in (me_talk_send,me_talks_list,me_talk_get,me_talk_message,me_talk_places,me_talk_set,me_talk_stop,me_talk_file_put,me_talk_file_drop,me_talk_file_read)}
PERSON_READS={'me_talks_list','me_talk_get','me_talk_message','me_talk_places','me_talk_file_read'}
