"""The operations of Find a conversation (hub 1.280.0; hubweb/find_line.py, hubstore/talk_find.py, static/js/talk-find.js, docs/find-a-conversation.md).

ADMIN: the portal's, signed-in owners only: the hub's own account searches its computers, a co-owner their own. No key, no MCP tool, not the admin API, and nobody
for somebody else. The audit trail says that somebody searched and how many computers were asked, never the words."""
from hubstore.admins import _owner_actor
from hubstore.policy import Forbidden
from hubweb import find_line as fl
from hubstore import talk_find as tf

def _of(actor): _owner_actor(actor); return (actor or {}).get('user') or ''
def find_computers(_actor=None):
 """Admin (portal), owners: your computers and whether their conversations can be searched now."""
 return dict(computers=tf.find_places(_of(_actor),fl.listening))
def find_start(words: str,_actor=None,_by_hand=False):
 """Admin (portal), owners: search the conversations with agents on your computers for these words, all of them. Returns {id, computers}; find_look gives what came."""
 who=_of(_actor)
 if _by_hand is not True: raise Forbidden('Only somebody who is signed in to the portal can search conversations, never a script with the web token')   # set by the hub (server.py rpc)
 return fl.start(who,words)
def find_look(id: str,have: list | None=None,_actor=None):
 """Admin (portal), owners: what the computers found so far. have: computers whose answer you have; the hub forgets those answers."""
 return fl.look(_of(_actor),id,have or [])
def find_stop(id: str,_actor=None):
 """Admin (portal), owners: forget a search."""
 return fl.stop(_of(_actor),id)
ADMIN={f.__name__:f for f in (find_computers,find_start,find_look,find_stop)}
UNAUDITED=('find_computers','find_look','find_stop')
