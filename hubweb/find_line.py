"""Find a conversation (hub 1.280.0, client aihub-1.99.0; docs/find-a-conversation.md, client/aihubclient/talk_find.py): an owner's words go to their own computers, each
looks through the conversations it keeps, and a few cleaned lines come back.

All of it is in this process's memory and nowhere else: no table, no backup, no export, no log, no audit entry has the words or what was found, and no search of
the hub finds them. A question goes after FL_KEEP seconds, an answer as soon as the page says that it has it, and a restart forgets everything.

A computer where somebody typed `aihub.py find on` keeps one call open here (hubweb/find_web.py: an idle connection and no thread, as in preview_relay.py) and gets a
question at once. Its answer comes in a call of its own, checked and cleaned again here. Only a computer's own key may do either, never an agent's; only a
signed-in owner asks (hubweb/find_ops.py)."""
import re, secrets, threading, time
from hubstore import talk_find as tf
from hubstore.formats import _cut
from hubstore.redact import redact

FL_HEARD=75.0; FL_KEEP=600; FL_ANSWER=40; FL_AGAIN=20; FL_EACH=4; FL_ALL=200; FL_HITS=20   # FL_ANSWER: seconds a page waits for a computer; FL_EACH: questions of one person kept at once
_LOCK=threading.Lock(); ASKS={}; HEARD={}; CALLS={}; WHAT={}   # WHAT: computer -> what is switched on there, {find, talks} (an older client says nothing: find); HEARD: computer -> when its call was open last; CALLS: computer -> the calls that wait now

def _sweep(now):
 for id in [i for i,a in ASKS.items() if now-a['made']>FL_KEEP]: del ASKS[id]
 for d in [d for d,t in HEARD.items() if now-t>86400]: del HEARD[d]
def _tidy():
 with _LOCK: _sweep(time.monotonic())
def listening(device,what='find'):
 """Whether this computer waits for questions of this kind: 'find' (words, for an owner), or 'talks' (hub 1.337.0, hubweb/talk_line.py)."""
 return (bool(CALLS.get(device)) or time.monotonic()-HEARD.get(device,-1e9)<=FL_HEARD) and WHAT.get(device,dict(find=True)).get(what) is True
def wake(devices):
 with _LOCK: calls=[x for d in devices for x in CALLS.get(d,())]
 for loop,event in calls:
  try: loop.call_soon_threadsafe(event.set)
  except RuntimeError: pass   # that call's loop is over
def start(owner,words):
 """Ask the computers of this person that listen. {id, computers}."""
 if not isinstance(words,str) or len(words)>200: raise ValueError('Up to 200 characters')
 words=' '.join(words.split())
 if len(words)<2: raise ValueError('Write a word or two of the conversation')
 places=tf.find_places(owner,listening); ready=[p for p in places if p['state']=='ready']; now=time.monotonic(); id=secrets.token_urlsafe(12)
 with _LOCK:
  _sweep(now); mine=sorted((i for i,a in ASKS.items() if a['owner']==owner),key=lambda i:ASKS[i]['made'])
  for i in [*mine[:max(0,len(mine)-FL_EACH+1)],*sorted(ASKS,key=lambda i:ASKS[i]['made'])[:max(0,len(ASKS)-FL_ALL+1)]]: ASKS.pop(i,None)
  if ready: ASKS[id]=dict(owner=owner,words=words,made=now,parts={p['device']:dict(name=p['name'],computer=p['computer'],state='waiting',sent=0.0,got=None) for p in ready})
 if ready: t=threading.Timer(FL_KEEP+1,_tidy); t.daemon=True; t.start()   # also when nobody ever looks again
 wake([p['device'] for p in ready])
 return dict(id=id if ready else '',computers=places,status=f"asked {len(ready)} computer{'' if len(ready)==1 else 's'}")
def look(owner,id,have=()):
 """{parts: [{computer, name, state: waiting, late or done, answer}], over}. have: the computers whose answer the page has: those are forgotten here."""
 if not isinstance(have,(list,tuple)): raise ValueError('have is a list of computers')
 now=time.monotonic(); out=[]
 with _LOCK:
  _sweep(now); a=ASKS.get(id) if isinstance(id,str) else None
  if not a or a['owner']!=owner: raise ValueError('That search is over. Search again')
  for d,p in list(a['parts'].items()):
   if p['computer'] in have: del a['parts'][d]; continue
   state='done' if p['got'] is not None else 'late' if now-a['made']>FL_ANSWER else 'waiting'
   out.append(dict(computer=p['computer'],name=p['name'],state=state,answer=p['got']))
  over=all(p['state']!='waiting' for p in out)
  if not a['parts']: del ASKS[id]
 return dict(parts=out,over=over)
def stop(owner,id):
 with _LOCK:
  if isinstance(id,str) and id in ASKS and ASKS[id]['owner']==owner: del ASKS[id]
 return dict(stopped=True)
def waits(device,call,on,what=None):
 """A call of this computer begins or ends to wait."""
 with _LOCK:
  if what: WHAT[device]=what
  HEARD[device]=time.monotonic(); calls=CALLS.setdefault(device,[])
  calls.append(call) if on else calls.remove(call)
  if not calls: del CALLS[device]
def take(device,now):
 """The questions that wait for this computer. One it got and never answered is given out once more: the connection may have dropped."""
 out=[]
 with _LOCK:
  for id,a in ASKS.items():
   p=a['parts'].get(device)
   if p and p['got'] is None and now-a['made']<=FL_ANSWER and (not p['sent'] or now-p['sent']>FL_AGAIN): p['sent']=now; out.append(dict(id=id,words=a['words']))
 return out
def _text(v,most): return _cut(' '.join(''.join(ch if ch.isprintable() else ' ' for ch in redact(v[:4000])).split()),most) if isinstance(v,str) else ''
def _number(v,most): return v if type(v) in (int,float) and 0<=v<=most else 0
def _clean(owner,d):
 """What a computer found, checked: nothing beyond these fields is kept, and every text goes through the hub's own cleaning too."""
 if d.get('error'): return dict(error=_text(d['error'],200),hits=[],all=True,back=None,looked=0)
 hits=[]; rows=[h for h in d['hits'][:FL_HITS] if isinstance(h,dict)] if isinstance(d.get('hits'),list) else []
 talks,other=tf.find_talks(owner,[h['task'] for h in rows if isinstance(h.get('task'),str)])
 for h in rows:
  task=h.get('task') if isinstance(h.get('task'),str) else ''
  if h.get('agent') not in ('claude','codex','opencode') or not isinstance(h.get('mark'),str) or not re.fullmatch(r'[0-9a-f]{12}',h['mark']) or task in other: continue
  hits.append(dict(agent=h['agent'],folder=_text(h.get('folder'),80),title=_text(h.get('title'),90),at=_number(h.get('at'),1e11),messages=_number(h.get('messages'),10**7),line=_text(h.get('line'),170),hid=h.get('hid') is True or redact(str(h.get('line')))!=str(h.get('line')),part=h.get('part') is True,mark=h['mark'],talk=talks.get(task,'')))
 return dict(error='',hits=hits,left=sum(1 for h in rows if isinstance(h.get('task'),str) and h['task'] in other),all=d.get('all') is True,back=_number(d.get('back'),1e11) or None,looked=_number(d.get('looked'),10**7))
def settle(device,id,got):
 with _LOCK:
  a=ASKS.get(id); p=a['parts'].get(device) if a else None
  if not p or p['got'] is not None: return False   # an older question, one that was stopped, or an answer that came twice
  owner=a['owner']
 got=_clean(owner,got)
 with _LOCK:
  a=ASKS.get(id); p=a['parts'].get(device) if a else None
  if p and p['got'] is None: p['got']=got; return True
 return False
