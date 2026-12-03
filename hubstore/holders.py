"""Who is doing something (docs/design-teamwork.md, "Holder"): the key that called, the agent session on that key, the agent's name and, from
teamwork subtask 4, the person behind the key. Every teamwork feature records one: file versions (who saved), locks (who holds), the scratchpad
(who wrote). History, file history, locks and the scratchpad show another person's name before the key's label.

One key is often shared by many agents at once (every Claude Duet thread uses the same connector key; one computer key serves every agent on that
computer), so the session tells them apart. It is the same string agents already send to agent_status. Callers that send none keep working."""
from hubstore.db import connect
from hubstore.lookups import _multi_user, _teamwork_meta

MAX_HOLDER_TEXT=200
def _holder_text(name,value):
 """A session or agent name: text of at most MAX_HOLDER_TEXT characters; None counts as empty."""
 if value is None: return ''
 if not isinstance(value,str) or len(value)>MAX_HOLDER_TEXT: raise ValueError(f'{name} must be text of at most {MAX_HOLDER_TEXT} characters')
 return value.strip()
def _person_of(c,key):
 """(user id, name) of the person a key belongs to (hubstore/users.py), or (None, '') for the owner's keys, the portal and the hub itself."""
 if not key or key=='web': return None,''
 r=c.execute('SELECT u.id,u.name FROM token_users t JOIN users u ON u.id=t.user WHERE t.token=?',(key,)).fetchone()
 return (r[0],r[1]) if r else (None,'')
def _key_label(c,key):
 """How history, locks and the scratchpad name a key: its label, after the person's name for another person's key ("Sam (Sam's laptop)")."""
 if not key: return 'local'
 if key=='web': return 'web'
 r=c.execute('SELECT label FROM tokens WHERE id=?',(key,)).fetchone()
 if not r: return 'unknown key'
 name=_person_of(c,key)[1]
 return f'{name} ({r[0]})' if name else r[0]
def _holder_in(c,key,session,agent):
 user,name=_person_of(c,key)
 # Multi-user hubs with require_session on (the default there, hubstore/teamwork.py): another person's key is told apart by session strictly.
 strict=bool(user) and _multi_user(c) and _teamwork_meta(c).get('require_session','on')!='off'
 return dict(key=key,label=_key_label(c,key),session=session,agent=agent,user=user,**(dict(person=name) if name else {}),**(dict(strict=True) if strict else {}))
def holder(device_id,session='',agent='',c=None):
 """{key, label, session, agent, user}. key: the authenticated key id ('web' for the portal, '' for a caller inside the hub). user: the id of
 the person behind the key (hubstore/users.py), None for the owner's keys; another person's key also carries `person` (their name, also in
 label) and, on a multi-user hub with require_session on, strict=True (see same_holder). Pass `c` inside a transaction."""
 session=_holder_text('session',session); agent=_holder_text('agent',agent); key=device_id or ''
 if c is None:
  with connect() as own: return _holder_in(own,key,session,agent)
 return _holder_in(c,key,session,agent)
def same_holder(a,b):
 """(same, warning). Two holders are the same when their key and session match. The same key where either sent no session counts as the same,
 with a warning, because older clients and agents send none; unless either is strict (another person's key on a multi-user hub that requires a
 session): then only matching sessions are the same, so that person's agents and their own client pushes are told apart."""
 if (a or {}).get('key','')!=(b or {}).get('key',''): return False,''
 sa,sb=(a or {}).get('session',''),(b or {}).get('session','')
 if sa==sb: return True,''
 if (a or {}).get('strict') or (b or {}).get('strict'): return False,''
 if not sa or not sb: return True,'Same key, but one side sent no session: treated as the same holder. Pass session (the id you give agent_status) to tell agents apart.'
 return False,''
