"""Skill and memory review before sync (hub 1.52.0; docs/pending/ai-context-content-review.md): the rules that make a new skill version or a
change to a hub-wide memory wait for a yes, and the queue it waits in. hubstore/reviews.py puts the queue in the approvals inbox, shows each
change's diff and applies it on a yes.

Why: a skill version and a hub-wide memory reach every project and, through skill sync, every computer. A change that waits is kept here,
apart from skill_versions and hub_memories, so nothing syncs, shows in a search or reaches a brief until someone approves it.

The rules (meta 'content_review', one mode for skills and one for hub-wide memories), chosen by the owner in Settings, Approvals:
- off: changes go straight through, as before 1.52.0. The default on a one-person hub.
- others (multi-user hubs only): changes from keys of people who are not hub maintainers wait. Members may then propose (before, they were
  refused: hubstore/users._person_gate); viewers stay refused. The owner's keys and hub maintainers' keys go straight. The default on a hub for
  more than one person, since it only adds what members may do.
- all: every key's change waits, the owner's own computers and apps too, except the keys the owner marks as trusted.
The portal ('web') and the hub itself never wait. Trusted keys (the owner picks them, on any hub) never wait. Nothing here names a computer.

A key that proposes the same skill or memory again replaces its earlier waiting change, so the queue holds the latest one. Project memories
never wait: they follow the project's own access rules. New tables only (content_reviews), so an older hub ignores it."""
import json, secrets, time
from hubstore.db import connect
from hubstore.lookups import _key_person, _multi_user

REVIEW_KINDS=('skills','memories')        # the two rules
REVIEW_MODES=('off','others','all')
ITEM_KINDS={'skill':'skills','memory':'memories'}   # an item's kind in the approvals inbox -> its rule
MAX_WAITING=500        # changes waiting on the whole hub
MAX_PER_KEY=50         # changes one key may have waiting
TRUST_MAX=100
REVIEW_HOOKS=[]        # fn(kind, id, name, key, replaced): told after a change starts waiting (hubstore/reviews.py sends the approvals alert)
with connect() as c:
 c.execute('CREATE TABLE IF NOT EXISTS content_reviews(id TEXT PRIMARY KEY,kind TEXT NOT NULL,name TEXT NOT NULL,action TEXT NOT NULL,'
           'body TEXT NOT NULL,base TEXT NOT NULL DEFAULT \'\',key TEXT NOT NULL,at REAL NOT NULL)')
 c.execute('CREATE INDEX IF NOT EXISTS content_reviews_name ON content_reviews(kind,name)')

# ---- the rules ---------------------------------------------------------------------------------------------------------------------------
def _rv_conf(c):
 r=c.execute("SELECT value FROM meta WHERE key='content_review'").fetchone()
 try: saved=json.loads(r[0]) if r else {}
 except ValueError: saved={}
 return saved if isinstance(saved,dict) else {}
def _rv_put(c,conf): c.execute("INSERT INTO meta VALUES('content_review',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(json.dumps(conf),))
def review_mode(c,kind):
 """The rule in force for skills or memories: off, others or all. others needs a multi-user hub (off on a one-person hub)."""
 multi=_multi_user(c); mode=_rv_conf(c).get(kind)
 if mode not in REVIEW_MODES: mode='others' if multi else 'off'
 return 'off' if mode=='others' and not multi else mode
def _rv_trusted(c):
 t=_rv_conf(c).get('trusted')
 return [k for k in t if isinstance(k,str)] if isinstance(t,list) else []
def review_waits(c,kind,key):
 """Whether a change by this key (skills or memories) waits for a yes. Never for the portal, the hub itself or a trusted key."""
 if not key or key=='web': return False
 mode=review_mode(c,kind)
 if mode=='off' or key in _rv_trusted(c): return False
 if mode=='all': return True
 person=_key_person(c,key)   # others: another person's key, unless they are a hub maintainer
 if not person: return False
 r=c.execute('SELECT role FROM users WHERE id=?',(person,)).fetchone()
 return not r or r[0]!='maintainer'
def review_settings_view(c):
 """What approvals_settings shows: each rule, the choices on this hub, the trusted keys and every key to pick from, and how many changes wait."""
 multi=_multi_user(c); trusted=set(_rv_trusted(c))
 people={r[0]:r[1] for r in c.execute('SELECT t.token,u.name FROM token_users t JOIN users u ON u.id=t.user')}
 keys=[dict(id=r['id'],label=r['label'],person=people.get(r['id'],''),trusted=r['id'] in trusted)
       for r in c.execute("SELECT id,label FROM tokens WHERE id NOT LIKE 'ps\\_%' ESCAPE '\\' AND id NOT LIKE 'req:%' ORDER BY label COLLATE NOCASE")]
 return dict(skills=review_mode(c,'skills'),memories=review_mode(c,'memories'),choices=list(REVIEW_MODES) if multi else ['off','all'],
             trusted=[k for k in keys if k['trusted']],keys=keys,waiting=review_count(c))
def review_rule_set(kind,mode):
 """approvals.approval_rule_set: the rule for skills or memories."""
 if kind not in REVIEW_KINDS: raise ValueError('kind must be skills or memories')
 if mode not in REVIEW_MODES: raise ValueError('The rule must be off, others or all')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if mode=='others' and not _multi_user(c): raise ValueError('"Changes from people who are not maintainers" is for a hub for more than one person: on this hub choose off or all')
  conf=_rv_conf(c); conf[kind]=mode; _rv_put(c,conf)
def review_trust_set(key,trusted):
 """approvals.approval_rule_set: a key whose skill and memory changes never wait (trusted true), or that follows the rules again."""
 if not isinstance(key,str) or not key or not isinstance(trusted,bool): raise ValueError('Name a key, and trusted true or false')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if trusted and not c.execute('SELECT 1 FROM tokens WHERE id=?',(key,)).fetchone(): raise ValueError('Unknown key')
  conf=_rv_conf(c); keep=[k for k in _rv_trusted(c) if k!=key]
  if trusted:
   if len(keep)>=TRUST_MAX: raise ValueError(f'At most {TRUST_MAX} trusted keys')
   keep.append(key)
  conf['trusted']=keep; _rv_put(c,conf)

# ---- the queue ---------------------------------------------------------------------------------------------------------------------------
def review_count(c):
 return c.execute('SELECT COUNT(*) FROM content_reviews').fetchone()[0]
def review_queue(c,kind,name,action,body,base,key):
 """Inside the caller's transaction: keep a change that waits (kind skill or memory; action publish, save or delete). The same key's earlier
 waiting change to the same name is replaced. Returns (item id, replaced)."""
 old=c.execute('SELECT id FROM content_reviews WHERE kind=? AND name=? AND key=?',(kind,name,key)).fetchone()
 now=time.time()
 if old:
  c.execute('UPDATE content_reviews SET action=?,body=?,base=?,at=? WHERE id=?',(action,body,str(base),now,old[0]))
  return old[0],True
 if review_count(c)>=MAX_WAITING: raise ValueError(f'{MAX_WAITING} skill and memory changes already wait for a yes on this hub: ask the owner to go through them (Settings, Approvals)')
 if c.execute('SELECT COUNT(*) FROM content_reviews WHERE key=?',(key,)).fetchone()[0]>=MAX_PER_KEY:
  raise ValueError(f'This key already has {MAX_PER_KEY} skill and memory changes waiting for a yes: wait for those to be decided')
 rid=secrets.token_hex(8)
 c.execute('INSERT INTO content_reviews(id,kind,name,action,body,base,key,at) VALUES(?,?,?,?,?,?,?,?)',(rid,kind,name,action,body,str(base),key,now))
 return rid,False
def review_queued(kind,rid,name,key,replaced=False):
 """After the change is stored (outside its transaction): tell the hooks. Never raises."""
 for fn in list(REVIEW_HOOKS):
  try: fn(kind,rid,name,key,replaced)
  except Exception: pass
def review_answer(kind,rid,name,replaced,**extra):
 """What the agent that proposed the change is told."""
 what='This skill version' if kind=='skill' else 'This change to a hub-wide memory'
 return dict(name=name,waiting=True,review=f'{kind}:{rid}',replaced=replaced,**extra,
  message=(extra['caution']+' ' if extra.get('caution') else '')+f'{what} waits for a yes before it reaches other projects and computers (the hub owner decides in Settings, Approvals). '
          +('It replaced your earlier change that was waiting. ' if replaced else '')+'Proposing it again replaces it.')
