"""The operations of conversations that began at a computer, in Talk (hub 1.337.0; hubweb/talk_line.py, hubstore/talk_sessions.py, static/js/talk-sessions.js).

ADMIN: the portal's: the hub's own account and each co-owner, their own computers and apps alone. PERSON (me_…): the same on a person's own page. No key and no MCP tool
reads one, and in the portal a script with the web token does not either. DEVICE: what a computer says of a save it made. The audit trail has that a conversation was
closed, never a word of one."""
import store
from hubstore import talk_sessions as ts, talks
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.policy import Forbidden
from hubweb import talk_line as tl

LIST_FRESH=8.0; WORDS_FRESH=60.0; OLD_FRESH=300.0
def _hand(by):
 if by is not True: raise Forbidden('Only somebody who is signed in to the portal can read conversations, never a script with the web token')   # set by the hub (server.py rpc)
def _rows(owner,places):
 """Every conversation of this person that is known now: what their agents reported, and what their computers list."""
 out={}; waiting=False; notes=[]
 for r in ts.ts_reported([k for p in places.values() for k in p['keys']]):
  p=next(p for p in places.values() if r['device'] in p['keys']); k=(p['place'],r['mark'])
  if k not in out: out[k]=dict(place=p['place'],mark=r['mark'],agent=r['agent'],computer=p['name'],title='',task=r['task'],folder=r['folder'],project=r['project'],updated=max(r['updated'],r['result_at'] or 0),text=r['result'] or '',state=r['busy'],messages=0,session=r['session'],listed=False)
 for p in places.values():
  if not p['line']: continue
  a=tl.ask(p['line'],'talks',fresh=LIST_FRESH); waiting=waiting or a['waiting'] and not a['got']
  if a['error']: notes.append(f"{p['name']}: {a['error']}.")
  for h in (a['got'] or {}).get('rows',[]): _add(out,p,h)
 return out,waiting,notes
def _add(out,p,h):
 k=(p['place'],h['mark']); r=out.setdefault(k,dict(place=p['place'],mark=h['mark'],agent=h['agent'],computer=p['name'],task='',folder='',project='',updated=0,text='',state='',session=''))
 r.update(title=h['title'],folder=h['folder'] or r['folder'],project=h['project'] or r['project'],updated=max(r['updated'],h['at']),text=h['line'] or r['text'],messages=h['messages'],listed=True)
def _view(r,names,closed): return dict(id=ts.ts_id(r['place'],r['mark']),title=r['title'] or _cut(r['task'],90),agent=r['agent'],computer=r['computer'],folder=r['folder'],project=r['project'],project_name=names.get(r['project'],''),updated=r['updated'],text=_cut(' '.join(r['text'][:2000].split()),160),state={'working':'working','asking':'asking'}.get(r['state'],''),messages=r['messages'],closed=closed)
def _list(owner,q,closed,limit,reads):
 if not isinstance(q,str) or len(q)>200 or type(closed) is not bool: raise ValueError('q is up to 200 characters and closed is true or false')
 limit=max(1,min(int(limit),200)); places=ts.ts_places(owner,tl.on); rows,waiting,notes=_rows(owner,places); q=' '.join(q.split()); words=q.casefold().split(); found=set()
 if words:
  for p in places.values():
   if not p['line']: continue
   a=tl.ask(p['line'],'talks',q,fresh=WORDS_FRESH); waiting=waiting or a['waiting'] and not a['got']
   got=[h for h in (a['got'] or {}).get('rows',[]) if not h['task']]   # work the hub gave is in Talk or on the Board itself
   if a['got'] and not a['got']['all']: notes.append(f"{p['name']} did not get through all of its conversations in time. Rarer words are found faster.")
   for h in got:
    had=rows.get((p['place'],h['mark']),{}); _add(rows,p,dict(h,messages=had.get('messages') or h['messages'],project=h['project'] or had.get('project',''))); found.add((p['place'],h['mark']))
 shut=ts.ts_closed(owner,rows.values()); bound=ts.ts_bound(owner)
 with connect() as c: may={p:bool(reads(c,p)) for p in {r['project'] for r in rows.values()} if p}
 names=ts.ts_project_names(p for p,ok in may.items() if ok); out=[]; on={}
 for k,r in rows.items():
  if not may.get(r['project']): r['project']=''
  if words and k not in found and not all(w in ' '.join((r['title'],r['task'],r['text'],r['folder'],r['computer'],names.get(r['project'],''))).casefold() for w in words): continue
  v=_view(r,names,k in shut)
  if k in bound: on[bound[k]]=v   # it shows once, as the conversation of Talk that goes on in it
  elif words or (k in shut)==closed: out.append(v)
 out.sort(key=lambda r:-r['updated'])
 return dict(rows=out[:limit],more=len(out)>limit,on=on,waiting=waiting,notes=notes,places=[dict(name=p['name'],state=p['state'],client=p['client']) for p in sorted(places.values(),key=lambda p:p['name'].casefold()) if p['state'] in ('old','not_on','off') and p['client']])
def _place(owner,id):
 place,mark=ts.ts_parse(id); p=ts.ts_places(owner,tl.on).get(place)
 if not p: raise ValueError('No such conversation of yours')
 return p,mark
def _known(owner,p,mark):
 r=next((r for r in ts.ts_reported(p['keys']) if r['mark']==mark),None); h=None
 if p['line']: h=next((h for h in (tl.ask(p['line'],'talks',fresh=OLD_FRESH)['got'] or {}).get('rows',[]) if h['mark']==mark),None)
 return r,h
def _get(owner,id,before,stamp,reads):
 if type(before) not in (int,float) or before<0 or not isinstance(stamp,str): raise ValueError('before is the time of a message')
 p,mark=_place(owner,id); r,h=_known(owner,p,mark); a=tl.ask(p['line'],'talk',mark,before,fresh=OLD_FRESH if before else 2.0) if p['line'] else dict(got=None,error='',waiting=False); t=a['got']
 if not r and not h and not t and not p['line']: raise ValueError('No such conversation of yours, or its computer is not on now')
 agent=(t or {}).get('agent') or (h or r or {}).get('agent',''); gone=bool(t and t.get('gone')); turns=[]
 if t and not gone:
  got=ts.ts_saves(owner,p,agent,mark,t['project'],t['turns'],reads)
  turns=[dict({k:v for k,v in x.items() if k!='saves'},**s) for x,s in zip(t['turns'],got)]
 state='' if gone or not t else t['state']; busy=state=='busy' or not t and bool(r and r['busy'])
 out=dict(id=id,agent=agent,computer=p['name'],title=(t or {}).get('title') or (h or {}).get('title') or _cut((r or {}).get('task') or '',90),folder=(t or {}).get('folder') or (h or r or {}).get('folder',''),
  read=bool(t and not gone),waiting=a['waiting'] and not t,error=a['error'],state=state,busy=busy,turns=turns,more=bool(t and t.get('more')),part=bool(t and t.get('part')),
  cannot='' if a['waiting'] and not t else ts.ts_cannot(p,agent,gone),why=_why(p,gone),closed=(p['place'],mark) in ts.ts_closed(owner,[dict(place=p['place'],mark=mark,messages=(h or {}).get('messages',0),task=(r or {}).get('task',''))]),talk=ts.ts_bound(owner).get((p['place'],mark),''))
 project=(t or {}).get('project') or (h or r or {}).get('project','')
 with connect() as c: project=project if project and reads(c,project) else ''
 out.update(project=project,project_name=ts.ts_project_names([project]).get(project,''))
 if not out['read'] and r and not before: out['report']=dict(task=r['task'],text=r['result'] or '',at=r['result_at'] or r['updated'],busy=r['busy'],saves=ts.ts_report_saves(owner,p,mark,r['session'],reads))
 import hashlib, json
 now=hashlib.sha256(json.dumps(out,sort_keys=True).encode()).hexdigest()[:16]
 return dict(same=True,stamp=now) if stamp and stamp==now else dict(out,stamp=now)
def _why(p,gone):
 """Why what was said cannot be read, or ''."""
 if p['state']=='app': return f"{p['name']} is an app of its own: the hub has only what its agent reported."
 return ts.ts_cannot(p,'claude',gone)
def _close(owner,id,closed):
 if type(closed) is not bool: raise ValueError('closed is true or false')
 p,mark=_place(owner,id); r,h=_known(owner,p,mark); ts.ts_close(owner,p['place'],mark,closed,(h or {}).get('messages',0),(r or {}).get('task',''))
 return dict(id=id,closed=closed)
def close_with(owner,talk,closed):
 """Closing or opening a conversation of Talk that goes on in one of a computer: that one with it."""
 with connect() as c: on=ts.ts_of(c,talk)
 if on: 
  try: _close(owner,ts.ts_id(on['place'],on['mark']),closed)
  except ValueError: pass   # its computer is gone
def send(owner,sender,id,message,fresh,to,agent,model,files):
 """Write in a conversation that began at a computer: it goes on there (or in a copy of it), or, with fresh, a new one begins with what was said quoted."""
 p,mark=_place(owner,id); r,h=_known(owner,p,mark); a=tl.ask(p['line'],'talk',mark,fresh=OLD_FRESH) if p['line'] else dict(got=None); t=a['got'] or {}; who=t.get('agent') or (h or r or {}).get('agent','')
 if not fresh:
  if a.get('waiting') and not t: raise ValueError('The conversation is still opening. Send it again in a moment.')
  why=ts.ts_cannot(p,who,bool(t.get('gone')))
  if why: return dict(id=id,cannot=why)
  if t.get('state')=='busy': raise ValueError(f"{ts.ts_name(who)} is at work in this conversation on {p['name']}. Send this when it has finished.")
  if files: raise ValueError('A conversation that began at a computer goes on in its own folder there and takes no files from here. Leave them out, or start a new one with them.')
  had=ts.ts_bound(owner).get((p['place'],mark))
  got=talks.talk_send(owner,sender,message,had) if had else talks.talk_send(owner,sender,message,to=p['line'],agent=who,session=dict(place=p['place'],device=p['line'],agent=who,mark=mark,title=t.get('title') or (h or {}).get('title','')))
  tl.stale(p['line'],mark); return got
 turns=[dict(said=x['said'],answer=x['answer']) for x in t.get('turns') or []] or ([dict(said=r['task'],answer=r['result'] or '')] if r else [])
 return talks.talk_send(owner,sender,message,to=to,agent=agent,model=model,files=files,session=dict(turns=turns,title=t.get('title') or (h or {}).get('title') or (r or {}).get('task','')))

# ---- the portal ----
def _of(actor): return (actor or {}).get('user') or ''
def _reads(actor):
 from hubstore.admins import admin_reads
 return lambda c,p: admin_reads(c,actor,p)
def session_list(q='',closed=False,limit=100,_actor=None,_by_hand=False):
 """Admin (portal): your conversations with agents that began at your computers or in your connected apps, newest first. waiting: a computer has not answered yet, look
 again. on: what is new in those a conversation of Talk goes on in. closed: those you closed; q: with these words, closed ones too."""
 _hand(_by_hand); return _list(_of(_actor),q,closed,limit,_reads(_actor))
def session_get(id,before=0,stamp='',_actor=None,_by_hand=False):
 """Admin (portal): one of them: what was said, newest turns last (or those before the time `before`), the files each turn saved to the hub, and whether a reply can go on in it."""
 _hand(_by_hand); return _get(_of(_actor),id,before,stamp,_reads(_actor))
def session_close(id,closed=True,_actor=None):
 """Admin (portal): take one out of your ongoing conversations, or bring it back. Nothing that runs in it stops, and it is still found."""
 return _close(_of(_actor),id,closed)
ADMIN={f.__name__:f for f in (session_list,session_get,session_close)}
UNAUDITED=('session_list','session_get')
DEVICE=dict(talk_save=ts.talk_save)

# ---- a person on their own page ----
def _me(device_id): return store.sso_me(device_id)['user']
def _my_reads(user):
 from hubstore.users import _projects_of
 def reads(c,p):
  r=c.execute('SELECT * FROM users WHERE id=?',(user,)).fetchone(); return bool(r) and p in _projects_of(c,dict(r))
 return reads
def me_session_list(device_id: str,q: str='',closed: bool=False,limit: int=100):
 """Your conversations with agents that began at your computers or in your connected apps."""
 user=_me(device_id); return _list(user,q,closed,limit,_my_reads(user))
def me_session_get(device_id: str,id: str,before: float=0,stamp: str=''):
 """One of them, with what was said and the files it saved."""
 user=_me(device_id); return _get(user,id,before,stamp,_my_reads(user))
def me_session_close(device_id: str,id: str,closed: bool=True):
 """Close one of them, or open it again."""
 return _close(_me(device_id),id,closed)
PERSON={f.__name__:f for f in (me_session_list,me_session_get,me_session_close)}
PERSON_READS={'me_session_list','me_session_get'}
