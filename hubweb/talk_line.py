"""What a person's computers say of their conversations with agents, for Talk (hub 1.337.0, client aihub-1.107.0; client/aihubclient/talk_here.py, hubweb/session_ops.py).

All of it is in this process's memory and nowhere else, as in find_line.py, whose waiting call carries it: no table, backup, export, log or audit entry has a word of it.
It goes after TL_KEEP seconds, at once when `talks` is switched off on the computer, and a restart forgets it. A page asks and gets what is here already; when that is
older than it wants, the computer is asked and the page looks again. One question of a kind is out at a time, however many pages look."""
import re, secrets, threading, time
from hubstore.formats import _cut
from hubstore.redact import redact
from hubweb import find_line as fl

TL_KEEP=600; TL_LATE=40; TL_AGAIN=20; TL_TALKS=60; TL_SAID=20000; TL_STEP=1200   # seconds; conversations kept; characters
_LOCK=threading.Lock(); KEPT={}; JOBS={}   # KEPT: (computer, kind, mark or words, before) -> {at, got, error, used}; JOBS: question -> {device, key, send, made, sent}

def _sweep(now):
 for k in [k for k,v in KEPT.items() if now-v['used']>TL_KEEP or now-v['at']>TL_KEEP]: del KEPT[k]
 for k in sorted((k for k in KEPT if k[1]=='talk'),key=lambda k:KEPT[k]['used'])[:-TL_TALKS]: del KEPT[k]
 for i in [i for i,j in JOBS.items() if now-j['made']>TL_LATE]:
  j=JOBS.pop(i); v=KEPT.get(j['key']) or dict(got=None,used=now); KEPT[j['key']]=dict(v,at=now,error='It did not answer in time')
def _tidy():
 with _LOCK: _sweep(time.monotonic())
def forget(device):
 with _LOCK:
  for k in [k for k in KEPT if k[0]==device]: del KEPT[k]
  for i in [i for i,j in JOBS.items() if j['device']==device]: del JOBS[i]
def on(device): return fl.listening(device,'talks')
def ask(device,kind,what='',before=0,fresh=30.0):
 """{got, error, waiting}: what is known, asking the computer when it is older than `fresh` seconds. kind: talks (the list, or with words those that hold them) or talk."""
 key=(device,kind,what,before); now=time.monotonic(); new=False
 with _LOCK:
  _sweep(now); v=KEPT.get(key); out=any(j['key']==key for j in JOBS.values())
  if v: v['used']=now
  if not out and on(device) and (not v or now-v['at']>fresh):
   send=dict(kind=kind,**(dict(words=what) if what and kind=='talks' else dict(mark=what,before=before,stamp=(v['got'] or {}).get('stamp','') if v else '') if kind=='talk' else {}))
   JOBS[secrets.token_urlsafe(12)]=dict(device=device,key=key,send=send,made=now,sent=0.0); new=out=True
  r=dict(got=v['got'] if v else None,error=v['error'] if v else '',waiting=out)
 if new: fl.wake([device]); t=threading.Timer(TL_KEEP+1,_tidy); t.daemon=True; t.start()   # also when nobody ever looks again
 return r
def stale(device,mark):
 """Something was sent into it: the next look asks the computer again."""
 with _LOCK:
  for k,v in KEPT.items():
   if k[0]==device and k[1]=='talk' and k[2]==mark: v['at']-=TL_KEEP/2
def mine(id):
 with _LOCK: return id in JOBS
def take(device):
 now=time.monotonic(); out=[]
 with _LOCK:
  for id,j in JOBS.items():
   if j['device']==device and now-j['made']<=TL_LATE and (not j['sent'] or now-j['sent']>TL_AGAIN): j['sent']=now; out.append(dict(j['send'],id=id))
 return out
def _long(v,most): return _cut(redact(''.join(ch if ch.isprintable() or ch in '\n\t' else ' ' for ch in v[:most+4000])).strip(),most) if isinstance(v,str) else ''
_project=lambda v: v if isinstance(v,str) and re.fullmatch(r'[\w.-]{1,200}',v) else ''
def _row(h,skew):
 if not isinstance(h,dict) or h.get('agent') not in ('claude','codex','opencode') or not isinstance(h.get('mark'),str) or not re.fullmatch('[0-9a-f]{12}',h['mark']): return None
 at=fl._number(h.get('at'),1e11)
 return dict(agent=h['agent'],mark=h['mark'],title=fl._text(h.get('title'),90),folder=fl._text(h.get('folder'),80),at=at and at+skew,messages=fl._number(h.get('messages'),10**7),line=fl._text(h.get('line'),170),project=_project(h.get('project')),task=h['task'][:80] if isinstance(h.get('task'),str) else '')
def _turn(t,skew):
 if not isinstance(t,dict): return None
 at,end=fl._number(t.get('at'),1e11),fl._number(t.get('end'),1e11); saves=t.get('saves') if isinstance(t.get('saves'),list) else []
 return dict(at=at+skew,end=max(at,end)+skew,key=at,said=_long(t.get('said'),TL_SAID),answer=_long(t.get('answer'),TL_SAID),steps=[_long(x,TL_STEP) for x in (t.get('steps') if isinstance(t.get('steps'),list) else [])[:12]],earlier=fl._number(t.get('earlier'),10**6),
  saves=[[_project(s[0]),s[1]] for s in saves[:50] if isinstance(s,list) and len(s)==2 and type(s[1]) is int and 0<s[1]<10**9])
def _clean(kind,d,now):
 """What a computer said, checked: nothing beyond these fields is kept, every text goes through the hub's own cleaning too, and its times are put on the hub's clock."""
 skew=now-d['now'] if type(d.get('now')) in (int,float) and abs(now-d['now'])<86400*366 else 0.0; skew=skew if abs(skew)>5 else 0.0
 if kind=='talks':
  rows=d.get('rows') if isinstance(d.get('rows'),list) else d.get('hits') if isinstance(d.get('hits'),list) else []
  return dict(rows=[r for r in (_row(h,skew) for h in rows[:200]) if r],all=d.get('all') is True)
 if d.get('gone') is True: return dict(gone=True)
 turns=[x for x in (_turn(t,skew) for t in (d.get('turns') if isinstance(d.get('turns'),list) else [])[:60]) if x]
 return dict(agent=d['agent'] if d.get('agent') in ('claude','codex','opencode') else '',title=fl._text(d.get('title'),90),folder=fl._text(d.get('folder'),80),project=_project(d.get('project')),state=d['state'] if d.get('state') in ('closed','open','busy') else 'unknown',
  turns=turns,more=d.get('more') is True,part=d.get('part') is True,stamp=d['stamp'][:32] if isinstance(d.get('stamp'),str) else '')
def settle(device,id,got):
 with _LOCK:
  j=JOBS.get(id)
  if not j or j['device']!=device: return False
 now=time.monotonic(); key=j['key']; error=fl._text(got['error'],200) if got.get('error') else ''; new=None if error or got.get('same') is True else _clean(key[1],got,time.time())
 with _LOCK:
  if JOBS.pop(id,None) is None: return False
  v=KEPT.get(key); had=v['got'] if v else None
  KEPT[key]=dict(at=now,got=had if new is None else new,error=error,used=v['used'] if v else now)
 return True
