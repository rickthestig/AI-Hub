"""Find a conversation, the part that reads the database (hub 1.280.0; hubweb/find_line.py has the rest, in memory; docs/find-a-conversation.md): which computers one may
search, and which of what they found is a conversation of Talk. No table: neither what somebody looked for nor what was found is written down."""
import time
from hubstore.db import connect
from hubstore.formats import _info, _pc
from hubstore.lookups import _key_person, _multi_user, _pc_clients, _pc_name

TF_CLIENT=(1,99); TF_AWAKE=150   # seconds since its last request in which a computer counts as on

def find_places(owner,listening):
 """The computers of this person (owner '': the hub's own account), one line each: {computer, name, device, state: ready, off (not on now), not_on (nobody typed
 find on there) or old, seen}. listening(key) says whether its waiting call is open."""
 from hubstore.prompt_handoffs import _client_version
 now=time.time(); out={}; rank=('ready','not_on','off','old')
 with connect() as c:
  multi=_multi_user(c)
  for t in c.execute('SELECT id,info,fingerprint,last_seen,expires FROM tokens').fetchall():
   if not t['fingerprint'] or t['id'].startswith(('oc_','ps_')) or (t['expires'] and t['expires']<=now) or (multi and _key_person(c,t['id'])!=owner): continue
   v=_client_version(_info(t['info']).get('client',''))
   if not v: continue
   pc=_pc(t['fingerprint']); state='old' if v<TF_CLIENT else 'ready' if listening(t['id']) else 'off' if now-(t['last_seen'] or 0)>TF_AWAKE else 'not_on'; had=out.get(pc)
   if had and (rank.index(had['state']),-(had['seen'] or 0))<=(rank.index(state),-(t['last_seen'] or 0)): continue
   out[pc]=dict(computer=pc,device=t['id'],state=state,seen=t['last_seen'],name=_pc_name(_pc_clients(c,pc),pc))
 return sorted(out.values(),key=lambda x:(rank.index(x['state']),x['name'].casefold(),x['computer']))
def find_talks(owner,tasks):
 """For work the hub gave: ({quick task: the Talk conversation of this person it is in}, the tasks that are not theirs to go on with here: board work, handed on
 work, somebody else's conversation). One the hub no longer knows is in neither."""
 from hubstore.talks import talk_ids
 tasks=sorted({t for t in tasks if isinstance(t,str) and t}); mine=talk_ids(owner,tasks); marks=','.join('?'*len(tasks))
 if not tasks: return {},set()
 with connect() as c: known={r[0] for r in c.execute(f'SELECT id FROM prompt_handoffs WHERE id IN ({marks})',tasks).fetchall()}
 return mine,known-set(mine)
