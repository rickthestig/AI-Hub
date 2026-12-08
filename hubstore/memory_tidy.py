"""Memory tidy-up queue (hub 1.37.0): the memories worth a look, each with why, so the owner can keep, edit or delete them in the portal.

A memory joins the queue when it is stale (nobody saved, found or marked it still true for the stale period, hubstore/memory.py), when no agent's
search has ever found it since it was saved at least NEVER_DAYS ago, or when it may duplicate or contradict another memory: the same name in
another scope with different text, or text that shares most of its words with another memory. Keep is the existing memory_review: a memory
marked still true after it was last saved stays off the queue for the stale period (90 days when the stale flag is off). No new table.
Possible duplicates and contradictions are only hints: the queue says what it saw and the owner decides."""
import re, time
from hubstore.db import connect
from hubstore.memory import _fresh, _stale_days
from hubstore.formats import _cut

NEVER_DAYS=30        # a memory no search has found this long after it was saved is "never found"
QUIET_DAYS=90        # how long Keep holds a memory off the queue when the stale flag is off
SIMILAR=0.6          # share of words two memories have in common (Jaccard) to call them alike
MIN_WORDS=5          # shorter texts are never compared: a few shared words prove nothing
MAX_COMPARE=1500     # newest memories compared for likeness; the rest are still checked for stale and never found
TIDY_LIMIT=40
TIDY_REASONS=('same_name','similar','stale','never_found')   # the order the queue sorts them in
WORD=re.compile(r'\w{3,}')

def _words(text):
 return frozenset(WORD.findall(text.casefold()))
def _key(m): return ('*' if m['hub_wide'] else m['project_id'],m['name'])
def _ref(m,kind,why): return dict(name=m['name'],hub_wide=m['hub_wide'],project_id=m['project_id'],project_name=m['project_name'],kind=kind,why=why)
def _all_memories(c):
 rows=[dict(name=r['name'],body=r['body'],updated=r['updated'],hub_wide=True,project_id='',project_name='Hub-wide') for r in c.execute('SELECT name,body,updated FROM hub_memories')]
 rows+=[dict(name=r['name'],body=r['body'],updated=r['updated'],hub_wide=False,project_id=r['project'],project_name=r['pname'])
  for r in c.execute('SELECT m.name,m.body,m.updated,m.project,p.name AS pname FROM memories m JOIN projects p ON p.id=m.project')]
 return rows
def _pairs(rows):
 """(a, b, kind, why) for memories that may duplicate or contradict each other: the same name in two scopes with different text
 ('same_name'), or the same name and text, or texts that share at least SIMILAR of their words ('similar'). Only memories one agent could read
 together are paired: two hub-wide ones, a hub-wide one and a project one, or two in the same project."""
 out=[]; by_name={}
 for m in rows: by_name.setdefault(m['name'].casefold(),[]).append(m)
 named=set()
 for group in by_name.values():
  for i,a in enumerate(group):
   for b in group[i+1:]:
    if not (a['hub_wide'] or b['hub_wide'] or a['project_id']==b['project_id']): continue
    same=' '.join(a['body'].split())==' '.join(b['body'].split())
    out.append((a,b,'similar','Same name and text') if same else (a,b,'same_name','Same name, different text')); named.add((_key(a),_key(b)))
 newest=sorted(rows,key=lambda m:-(m['updated'] or 0))[:MAX_COMPARE]
 words=[(m,_words(m['name'].replace('-',' ')+' '+m['body'])) for m in newest]
 words=[(m,w) for m,w in words if len(w)>=MIN_WORDS]
 index={}
 for i,(m,w) in enumerate(words):
  for t in w: index.setdefault(t,[]).append(i)
 seen=set()
 for i,(a,wa) in enumerate(words):
  shared={}
  for t in wa:
   ids=index[t]
   if len(ids)>200: continue   # a word most memories use says nothing about two of them
   for j in ids:
    if j>i: shared[j]=shared.get(j,0)+1
  for j,n in shared.items():
   b,wb=words[j]
   if not (a['hub_wide'] or b['hub_wide'] or a['project_id']==b['project_id']): continue
   if n/len(wa|wb)<SIMILAR or (_key(a),_key(b)) in named or (_key(b),_key(a)) in named or (i,j) in seen: continue
   seen.add((i,j)); out.append((a,b,'similar','Mostly the same words'))
 return out
def memory_tidy(limit: int=TIDY_LIMIT):
 """Admin (portal): the memory tidy-up queue. Memories that are stale, that no agent's search has found since they were saved
 (at least NEVER_DAYS ago), or that may duplicate or contradict another memory (same name in another scope with other text, or mostly the same
 words), each with its reasons and the memories it is paired with. A memory marked still true (memory_review) after its last save stays off
 for the stale period. Possible duplicates and contradictions first, then most reasons, then the oldest touch. Returns {stale_days, never_days, items: [...], total, counts}."""
 limit=max(1,min(int(limit),200))
 with connect() as c:
  days=_stale_days(c); rows=_fresh(c,_all_memories(c),days)
 return tidy_queue(rows,days,limit)
def tidy_queue(rows,days,limit=TIDY_LIMIT):
 """The queue over some memories only (rows from _all_memories, after _fresh): memory_tidy's for every memory, and the weekly memory check's
 for one person's (hubstore/memory_check.py), so a pair is only ever made of memories that person may see."""
 now=time.time()
 quiet=(days or QUIET_DAYS)*86400
 kept=lambda m:bool(m['reviewed']) and m['reviewed']>=(m['updated'] or 0) and now-m['reviewed']<quiet
 items={}
 def add(m,reason,ref=None):
  if kept(m): return
  item=items.setdefault(_key(m),dict(name=m['name'],hub_wide=m['hub_wide'],project_id=m['project_id'],project_name=m['project_name'],
   updated=m['updated'],touched=m['touched'],used=m['used'],uses=m['uses'],reviewed=m['reviewed'],snippet=_cut(' '.join(m['body'].split()),220),
   reasons=[],related=[]))
  if reason not in item['reasons']: item['reasons'].append(reason)
  if ref: item['related'].append(ref)
 for m in rows:
  if m['stale']: add(m,'stale')
  if not m['uses'] and not m['used'] and now-(m['updated'] or now)>NEVER_DAYS*86400: add(m,'never_found')
 for a,b,kind,why in _pairs(rows):
  add(a,kind,_ref(b,kind,why)); add(b,kind,_ref(a,kind,why))
 order={r:i for i,r in enumerate(TIDY_REASONS)}
 queue=sorted(items.values(),key=lambda i:(min(order[r] for r in i['reasons'])>1,-len(i['reasons']),min(order[r] for r in i['reasons']),i['touched'] or 0))   # pairs first
 counts={r:sum(r in i['reasons'] for i in queue) for r in order}
 return dict(stale_days=days,never_days=NEVER_DAYS,items=queue[:limit],total=len(queue),counts=counts)
