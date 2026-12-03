"""Inbox rules: who may send work (project handoffs, prompt handoffs, queued tasks) to a computer, one client, or a connected app.

A rule belongs to a computer (its pc-… id), one key (its id) or an app by name (label:<name>, so it outlives the app being approved again).
A key follows its own rule first, then its computer's or its app name's. Without any rule anyone may send, as before. The portal may always send.
Checked when work is sent to a named receiver, and again when a receiver lists or takes work sent to anyone. New table only, so a rollback is safe.
On a multi-user hub (docs/design-teamwork.md, subtask 4) work also goes only between one person's own keys, whatever the rules say."""
import json, time
from hubstore.db import connect
from hubstore.formats import _pc
from hubstore.lookups import _key_person, _multi_user
from hubstore.policy import Forbidden

INBOX_MODES=('anyone','own','listed')
with connect() as c: c.execute('CREATE TABLE IF NOT EXISTS inbox_rules(receiver TEXT PRIMARY KEY,mode TEXT NOT NULL,allowed TEXT NOT NULL,updated REAL NOT NULL)')

def _receiver_id(id):
 if not isinstance(id,str) or not id.strip() or len(id)>200: raise ValueError('Name a computer (pc-…), a key id, or label:<app name>')
 id=id.strip()
 return 'label:'+id[6:].strip().casefold() if id.casefold().startswith('label:') else id.lower() if id.lower().startswith('pc-') else id
def inbox_set(id: str,mode: str='anyone',allowed: list[str] | None=None):
 """Admin: who may send work to `id` (a computer's pc-… id, a key id, or label:<app name>). mode anyone (the default: no rule), own (the portal
 and the clients on that same computer), or listed (also the keys, computers (pc-…) and key names in `allowed`)."""
 id=_receiver_id(id)
 if mode not in INBOX_MODES: raise ValueError('mode must be anyone, own or listed')
 allowed=[str(a).strip() for a in (allowed or []) if str(a).strip()]
 if len(allowed)>50 or any(len(a)>200 for a in allowed): raise ValueError('Up to 50 senders, each up to 200 characters')
 with connect() as c:
  if mode=='anyone': c.execute('DELETE FROM inbox_rules WHERE receiver=?',(id,))
  else: c.execute('INSERT OR REPLACE INTO inbox_rules VALUES(?,?,?,?)',(id,mode,json.dumps(allowed),time.time()))
 return {'id':id,'mode':mode,'allowed':allowed if mode=='listed' else []}
def inbox_list():
 """Admin: every inbox rule ({id, mode, allowed}). Receivers not listed take work from anyone."""
 with connect() as c: return [dict(id=r['receiver'],mode=r['mode'],allowed=json.loads(r['allowed'])) for r in c.execute('SELECT * FROM inbox_rules ORDER BY receiver')]
def _key(c,key_id):
 r=c.execute('SELECT label,fingerprint FROM tokens WHERE id=?',(key_id,)).fetchone()
 return (r['label'],_pc(r['fingerprint']) if r['fingerprint'] else '') if r else ('','')
def _rule(c,ids):
 for id in ids:
  r=c.execute('SELECT mode,allowed FROM inbox_rules WHERE receiver=?',(id,)).fetchone() if id else None
  if r: return r['mode'],json.loads(r['allowed'])
 return None
def _sender_ok(c,rule,sender,own_ids):
 """`own_ids`: the receiver's own key and computer. The portal, and keys without a rule against them, may send."""
 if not rule or sender in ('','web') or rule[0]=='anyone': return True
 label,pc=_key(c,sender)
 if sender in own_ids or (pc and pc in own_ids): return True
 if rule[0]=='own': return False
 allowed={a.casefold() for a in rule[1]}
 return sender.casefold() in allowed or bool(pc and pc in allowed) or bool(label and label.casefold() in allowed)
def _inbox_allows(c,key_id,sender):
 """May `sender` hand work to the receiving key `key_id`? On a multi-user hub only one person's own keys (the portal and keys with no person are
 the owner's). Then its own rule first, its computer's, then its app name's."""
 if _multi_user(c) and _key_person(c,key_id)!=_key_person(c,sender): return False
 if not c.execute('SELECT 1 FROM inbox_rules LIMIT 1').fetchone(): return True   # no rules at all: the common case costs one lookup
 label,pc=_key(c,key_id)
 rule=_rule(c,(key_id,pc,'label:'+label.casefold() if key_id.startswith('oc_') and label else ''))
 return _sender_ok(c,rule,sender,{key_id,pc}-{''})
def _same_person(c,target,sender):
 """Multi-user hubs: work goes only to the sender's own person's keys (the owner's: the portal, the owner's keys and connected apps)."""
 who=_key_person(c,sender)
 if target.startswith('pc-'):
  return any(_key_person(c,r[0])==who for r in c.execute("SELECT id FROM tokens WHERE fingerprint IS NOT NULL AND 'pc-'||substr(fingerprint,1,12)=?",(target,)))
 if target.startswith('label:'): return who==''
 return _key_person(c,target)==who
def _inbox_check(c,target,sender):
 """Raise Forbidden when work from `sender` may not go to `target` (a key id, pc-… id or label:<app name>; empty means anyone, checked on receipt)."""
 if target and _multi_user(c) and not _same_person(c,target,sender): raise Forbidden("That receiver is someone else's: on a multi-user hub work goes only to your own computers and apps")
 if not target or not c.execute('SELECT 1 FROM inbox_rules LIMIT 1').fetchone(): return
 if target.startswith('pc-'): ok=_sender_ok(c,_rule(c,(target,)),sender,{target})
 elif target.startswith('label:'): ok=_sender_ok(c,_rule(c,(target,)),sender,set())
 else: ok=_inbox_allows(c,target,sender)
 if not ok: raise Forbidden('That receiver does not take work from you: its owner limited who may send to it (Access settings)')
