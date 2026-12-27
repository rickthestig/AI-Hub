"""Opening a running preview on another device (hub 1.246.0 with client aihub-1.94.0; docs/open-previews.md): who may, for how long, and what
came of it. The page itself goes through hubweb/preview_relay.py and hubweb/preview_web.py; the preview is hubstore/previews.py's.

A preview still listens only on 127.0.0.1 of the computer that runs it. That computer's client, which only ever calls out, asks the hub for
requests to a preview that was switched on, gives them to the container and sends the answer back.

Three yeses are needed, each off as shipped: the hub's switch (here, an owner's, with a fresh sign-in), on a hub for more than one person also the
project's, and the computer's own (`aihub.py deploys previews on` there, which the hub cannot set). Then one person's press opens one preview for that
person until a time they chose: an hour unless they say so, never more than the owner's longest time (at most 8 hours), and never longer than the
preview runs.

po_check is asked again and again while a page is open, so an opening ends at once when its time is up, when someone closes it, when a switch
goes off, when the preview is taken down, when the person is turned off or leaves the project, and while the owner keeps their sign-in paused.

New tables only; plain SQL (SQLite and PostgreSQL). No address, token or cookie of an opened page is ever stored: those live in memory."""
import json, os, re, secrets, time
from urllib.parse import urlsplit
from hubstore.db import connect
from hubstore.formats import _cut, _info
from hubstore.holds import HELD_PROJECTS, rt_days
from hubstore.identity import ORIGIN
from hubstore.lookups import _multi_user
from hubstore.policy import Forbidden

PO_HOURS=(1,8)          # the choices, and the most an owner can allow
PO_DEFAULT=1
PO_CLIENT=(1,94)        # the client that can pass a preview on
PO_META='preview_open'
PO_CALLING=45           # seconds since the computer last asked for requests, for it to count as listening (it asks at least every 25)
_ADDRESS=re.compile(r'http://127\.0\.0\.1:(\d{1,5}) \(([^()]{1,80})\)')
_HOST_RE=re.compile(r'(?=.{4,200}(?::|$))[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+(?::\d{2,5})?')
# Names under which anyone can get their own, so two of them are different sites though they end alike.
_SHARED=frozenset({'duckdns.org','ddns.net','hopto.org','zapto.org','sytes.net','dynu.net','dedyn.io','mooo.com','freeddns.org','github.io','pages.dev','workers.dev','ngrok.app','ngrok.io','netlify.app','vercel.app'})

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS preview_openings(id TEXT PRIMARY KEY,preview TEXT NOT NULL,task TEXT NOT NULL,project TEXT NOT NULL,device TEXT NOT NULL,service TEXT NOT NULL,
  port INTEGER NOT NULL,person TEXT NOT NULL DEFAULT '',outside INTEGER NOT NULL DEFAULT 0,created REAL NOT NULL,expires REAL NOT NULL,closed REAL,why TEXT NOT NULL DEFAULT '',
  last_used REAL,requests INTEGER NOT NULL DEFAULT 0,bytes INTEGER NOT NULL DEFAULT 0,live INTEGER NOT NULL DEFAULT 0);
 CREATE INDEX IF NOT EXISTS preview_openings_preview ON preview_openings(preview,closed);
 CREATE TABLE IF NOT EXISTS preview_open_projects(project TEXT PRIMARY KEY,at REAL NOT NULL,by TEXT NOT NULL DEFAULT '');
 ''')

# ---- the switches ----
def _conf(c):
 r=c.execute('SELECT value FROM meta WHERE key=?',(PO_META,)).fetchone()
 try: d=json.loads(r[0]) if r else {}
 except ValueError: d={}
 longest=d.get('longest')
 return dict(on=d.get('on') is True,longest=longest if type(longest) is int and PO_HOURS[0]<=longest<=PO_HOURS[1] else PO_HOURS[1],host=d['host'] if isinstance(d.get('host'),str) else '')
_HOST=[None]
def po_host():
 """The address of its own for opened previews (previews.example.net), or ''. Kept in memory: every request asks."""
 if _HOST[0] is None:
  with connect() as c: _HOST[0]=_conf(c)['host']
 return _HOST[0]
def _site(host):
 """The part of a host name that cookies can be shared under, near enough: too short a guess refuses an address, never allows a bad one."""
 parts=host.split(':')[0].strip('.').lower().split('.')
 last='.'.join(parts[-2:])
 if last in _SHARED or (len(parts)>2 and len(parts[-1])==2 and len(parts[-2])<=3): return '.'.join(parts[-3:])
 return last
_ENDINGS=frozenset({'co','com','org','net','edu','gov','ac','or','ne','go','gob','gv','gouv','nom','mil','sch','ltd','plc','me','info','web'})
def _same_site(a,b):
 """Whether two hosts may share cookies: the same last two parts, unless those are an ending many people register under (co.uk, github.io). 1.333.0: not sure is yes."""
 a,b=(x.split(':')[0].strip('.').lower().split('.') for x in (a,b)); n=0
 while n<min(len(a),len(b)) and a[-1-n]==b[-1-n]: n+=1
 if n>=3 or n==2 and n==min(len(a),len(b)): return True
 return n==2 and not ('.'.join(a[-2:]) in _SHARED or len(a[-1])==2 and a[-2] in _ENDINGS)
def _host(value,pages=False):   # pages: the address for pages that are online itself (hubstore/online_pages.py)
 v=value.strip().lower().rstrip('.')
 v=v[2:] if v.startswith('*.') else v
 v=v[:-4].rstrip('.') if v.endswith(':443') else v   # what https means anyway
 if not v: return ''
 hub=urlsplit(ORIGIN); mine=(hub.hostname or '').lower()
 if not _HOST_RE.fullmatch(v): raise ValueError('Give a host name alone, like previews.example.net (no https://, no path)')
 name=v.split(':')[0]
 if re.fullmatch(r'[\d.]+',name): raise ValueError('That is an address of a computer. A preview needs a host name of its own')
 if hub.scheme!='https' and not name.endswith('.localhost'): raise ValueError('An address of its own needs https, and this hub is opened over plain http')
 if name==mine or _same_site(name,mine): raise ValueError(f'{name} is part of the same site as this hub ({mine}), so a page there could change the hub\'s sign-in cookies. Use a name under another domain, or leave this empty')
 for x in os.environ.get('AI_EXTRA_HOSTS','').split(','):   # other names this hub has (hubweb/extra_hosts.py)
  x=x.strip().lower().rsplit(':',1)[0] if re.search(r':\d+$',x.strip()) else x.strip().lower()
  if x and not x.startswith('[') and not re.fullmatch(r'[\d.:]+',x) and _same_site(name,x): raise ValueError(f'{name} is part of the same site as {x}, another name of this hub. Use a name under another domain')
 from hubstore.online_pages import online_host   # 1.333.0: a public page of the same site could send a preview requests that carry its cookie
 if not pages and online_host() and _same_site(v,online_host()): raise ValueError(f'{name} is part of the same site as the address for pages that are online ({online_host()}). Use a name under another domain')
 return v
def preview_open_settings():
 """Admin: whether running previews may be opened on other devices, the longest time, the address of their own, the projects (on a hub for more
 than one person) and what is open now."""
 with connect() as c:
  conf=_conf(c); multi=_multi_user(c); on={r['project'] for r in c.execute('SELECT project FROM preview_open_projects')}
  projects=[dict(id=r['id'],name=r['name'],on=r['id'] in on) for r in c.execute('SELECT id,name FROM projects ORDER BY name')
            if not c.execute('SELECT 1 FROM board_previews WHERE preview=?',(r['id'],)).fetchone()] if multi else []
  now=time.time(); rows=[_view(c,r,now) for r in c.execute('SELECT * FROM preview_openings WHERE closed IS NULL AND expires>? ORDER BY created DESC LIMIT 100',(now,))]
 return dict(conf,several=multi,projects=projects,open=rows,hours=list(PO_HOURS),client='aihub-1.94.0')
def preview_open_set(on: bool | None=None,longest: int | None=None,host: str | None=None):
 """Admin, fresh sign-in: let running previews be opened on other devices, or stop it (every open page closes at once). longest: the most hours
 one may stay open (1 to 8). host: a host name for previews alone, set up in your proxy with every name under it, or '' for none."""
 if on is not None and type(on) is not bool: raise ValueError('on is true or false')
 if longest is not None and (type(longest) is not int or not PO_HOURS[0]<=longest<=PO_HOURS[1]): raise ValueError('The longest time is 1 to 8 hours')
 if host is not None and not isinstance(host,str): raise ValueError('host must be text')
 name=None if host is None else _host(host)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); conf=_conf(c); now=time.time()
  if on is not None: conf['on']=on
  if longest is not None: conf['longest']=longest
  if name is not None: conf['host']=name
  c.execute('INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(PO_META,json.dumps(conf)))
  if not conf['on']: _end(c,'1=1',(),'Opening previews was turned off',now)
  _end(c,'expires>?',(now+conf['longest']*3600,),'The longest time was shortened',now)
 _HOST[0]=conf['host']
 return preview_open_settings()
def preview_open_project_set(project_id: str,on: bool):
 """Admin, fresh sign-in, a hub for more than one person: whether this project's previews may be opened on other devices by its members."""
 if type(on) is not bool: raise ValueError('on is true or false')
 with connect() as c:
  if not c.execute('SELECT 1 FROM projects WHERE id=?',(project_id,)).fetchone(): raise ValueError('No such project')
  if on: c.execute('INSERT INTO preview_open_projects(project,at) VALUES(?,?) ON CONFLICT(project) DO NOTHING',(project_id,time.time()))
  else:
   c.execute('DELETE FROM preview_open_projects WHERE project=?',(project_id,)); _end(c,'project=?',(project_id,),"The project's switch was turned off",time.time())
 return preview_open_settings()
def _allowed(c,project):
 """'' when this project's previews may be opened here, else why not."""
 if not _conf(c)['on']: return 'off'
 if _multi_user(c) and not c.execute('SELECT 1 FROM preview_open_projects WHERE project=?',(project,)).fetchone(): return 'project'
 return ''

# ---- one opening ----
def _end(c,where,args,why,now):
 return c.execute(f'UPDATE preview_openings SET closed=?,why=? WHERE closed IS NULL AND {where}',(now,_cut(why,200),*args)).rowcount
def _who(c,person):
 if not person: return 'the hub account'
 r=c.execute('SELECT name FROM users WHERE id=?',(person,)).fetchone(); return r['name'] if r else 'someone who left'
def _title(c,preview):
 from hubstore.previews import pv_title
 r=c.execute('SELECT task,project,candidate FROM board_previews WHERE id=?',(preview,)).fetchone(); return pv_title(c,*r) if r else ''
def _view(c,r,now):
 p=c.execute('SELECT name FROM projects WHERE id=?',(r['project'],)).fetchone()
 return dict(id=r['id'],preview=r['preview'],task=r['task'],title=_title(c,r['preview']),project=r['project'],project_name=p['name'] if p else '',by=_who(c,r['person']),person=r['person'],
  service=r['service'],outside=bool(r['outside']),created=r['created'],expires=r['expires'],closed=r['closed'],why=r['why'],requests=r['requests'],live=bool(r['live']),
  left_seconds=0 if r['closed'] else max(0,int(r['expires']-now)))
def _sees(c,person,project):
 """Whether this person ('' is the hub's own account) may see the board tasks of this project."""
 if not person: return True
 from hubstore.admins import _role
 from hubstore.users import _projects_of
 u=c.execute('SELECT * FROM users WHERE id=?',(person,)).fetchone()
 if not u or u['disabled'] or not _multi_user(c): return False
 return _role(c,person)=='owner' or project in _projects_of(c,dict(u))
def _paused(c,person):
 """Whether the owner paused this person's portal key, or took it away: their browser is signed out, so what they opened here stops too. As
 everywhere, the stop switch leaves a hub admin's own page alone (hubstore/admins.py)."""
 if not person: return False
 from hubstore.admins import _role
 from hubstore.guardrails import key_own_pause, key_turned_away
 r=c.execute("SELECT t.id FROM tokens t JOIN token_users u ON u.token=t.id WHERE u.user=? AND t.id LIKE 'ps\\_%' ESCAPE '\\'",(person,)).fetchone()
 return not r or bool((key_own_pause if _role(c,person) else key_turned_away)(c,r['id']))
def _preview(c,person,id):
 r=c.execute('SELECT * FROM board_previews WHERE id=?',(id,)).fetchone() if isinstance(id,str) else None
 if not r or not _sees(c,person,r['project']): raise ValueError('No such preview')
 return dict(r)
def _places(view):
 """[(service, port)] the computer named when it started the preview."""
 return [(m[2],int(m[1])) for m in (_ADDRESS.fullmatch(a) for a in view['addresses']) if m]
_CALLED={}   # device: when its client last asked for requests (memory only: a restarted hub hears from it within half a minute)
def po_called(device): _CALLED[device]=time.time()
def _computer(c,device,now):
 """The computer that runs it: its name, whether its client can pass a preview on and is asking for requests now, and when it last called."""
 r=c.execute('SELECT label,info,last_seen FROM tokens WHERE id=?',(device,)).fetchone()
 if not r: return dict(name='a computer that is gone',ready=False,why='gone')
 from hubstore.prompt_handoffs import _client_version
 has=_info(r['info']).get('client',''); v=_client_version(has); name=_info(r['info']).get('hostname') or r['label']; asked=_CALLED.get(device); last=r['last_seen'] or 0
 why='' if asked is not None and now-asked<PO_CALLING else 'old' if v and v<PO_CLIENT else 'away' if now-last>180 else 'switch'
 return dict(name=name,ready=not why,why=why,client=has,last_seen=last)
_SWEPT=[-60.0]
def po_fresh():
 """What ended, looked for now and then: an open page asks every few seconds."""
 from hubstore.previews import pv_sweep
 if time.monotonic()-_SWEPT[0]>15: _SWEPT[0]=time.monotonic(); pv_sweep()
 po_sweep()
def preview_page(person,id):
 """What the page of one preview shows: the preview, its computer, whether it may be opened, and this person's opening of it."""
 from hubstore.previews import _row_view
 po_fresh()
 with connect() as c:
  r=_preview(c,person,id); now=time.time(); v=_row_view(c,r); conf=_conf(c); places=_places(v)
  p=c.execute('SELECT name FROM projects WHERE id=?',(r['project'],)).fetchone()
  mine=c.execute('SELECT * FROM preview_openings WHERE preview=? AND person=? AND closed IS NULL AND expires>? ORDER BY created DESC LIMIT 1',(id,person,now)).fetchone()
  others=c.execute('SELECT * FROM preview_openings WHERE preview=? AND person<>? AND closed IS NULL AND expires>?',(id,person,now)).fetchall()
  last=c.execute('SELECT * FROM preview_openings WHERE preview=? AND person=? AND closed IS NOT NULL ORDER BY closed DESC LIMIT 1',(id,person)).fetchone()
  return dict(id=id,device=r['device'],task=r['task'],title=v['title'],project=r['project'],project_name=p['name'] if p else '',candidate=r['candidate'][:12],state=v['state'],why=v['why'],expires=r['expires'],
   services=[s for s,_ in places],allowed=_allowed(c,r['project']),longest=conf['longest'],default=PO_DEFAULT,own_address=bool(conf['host']),computer=_computer(c,r['device'],now),
   opening=_view(c,mine,now) if mine else None,others=[dict(by=x['by'],left_seconds=x['left_seconds']) for x in (_view(c,o,now) for o in others)],last=_view(c,last,now) if last else None)
PO_WORDS=dict(off='Opening previews on other devices is off on this hub. An owner turns it on in Settings, Projects, Open previews on other devices.',
 project="Opening previews on other devices is off for this project. An owner turns it on in Settings, Projects, Open previews on other devices.")
def preview_open(person,id,hours=PO_DEFAULT,service='',outside=False):
 """Open a running preview for this person until `hours` from now. Opening it again only sets the time anew; hours 0 then leaves the time as it is."""
 if type(hours) is not int or type(outside) is not bool or not isinstance(service,str): raise ValueError('hours is a whole number, outside true or false, service a name')
 from hubstore.previews import _row_view, pv_sweep
 pv_sweep()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_preview(c,person,id); now=time.time(); conf=_conf(c); no=_allowed(c,r['project'])
  if no: raise ValueError(PO_WORDS[no])
  old=c.execute('SELECT id,expires FROM preview_openings WHERE preview=? AND person=? AND closed IS NULL AND expires>?',(id,person,now)).fetchone()
  if not (old and hours==0) and not PO_HOURS[0]<=hours<=conf['longest']: raise ValueError(f"A preview can stay open for 1 to {conf['longest']} hours here" if conf['longest']>1 else 'A preview can stay open for one hour here')
  v=_row_view(c,r); places=_places(v)
  if r['state'] not in ('starting','running') or not places: raise ValueError('This preview is not running'+(': '+r['why'] if r['why'] else ''))
  at=next((x for x in places if x[0]==service),None) if service else places[0]
  if not at: raise ValueError('This preview has no part named '+_cut(service,80))
  ends=min(now+hours*3600,r['expires']) if hours else old['expires']
  oid=old['id'] if old else 'po_'+secrets.token_hex(8)
  if old: c.execute('UPDATE preview_openings SET expires=?,service=?,port=?,outside=? WHERE id=?',(ends,at[0],at[1],int(outside),oid))
  else: c.execute('INSERT INTO preview_openings(id,preview,task,project,device,service,port,person,outside,created,expires) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(oid,id,r['task'],r['project'],r['device'],at[0],at[1],person,int(outside),now,ends))
 return preview_page(person,id)
def preview_close(person,opening,any_of=False):
 """Close an opened preview now. A person closes their own; any_of: an owner closes anyone's."""
 with connect() as c:
  r=c.execute('SELECT * FROM preview_openings WHERE id=?',(opening,)).fetchone() if isinstance(opening,str) else None
  if not r or (r['person']!=person and not any_of): raise ValueError('No such open preview of yours')
  _end(c,'id=?',(opening,),'Closed by '+('you' if r['person']==person else _who(c,person)),time.time())
  return _view(c,c.execute('SELECT * FROM preview_openings WHERE id=?',(opening,)).fetchone(),time.time())
def preview_list(person):
 """The running previews this person may see, for their own page, and those that may be opened."""
 with connect() as c:
  if not _conf(c)['on']: return []
  now=time.time(); out=[]
  for r in c.execute("SELECT p.*,j.name AS project_name FROM board_previews p LEFT JOIN projects j ON j.id=p.project WHERE p.state IN ('starting','running') AND p.expires>? ORDER BY p.created DESC LIMIT 100",(now,)).fetchall():
   if _sees(c,person,r['project']) and not _allowed(c,r['project']):
    o=c.execute('SELECT * FROM preview_openings WHERE preview=? AND person=? AND closed IS NULL AND expires>?',(r['id'],person,now)).fetchone()
    out.append(dict(id=r['id'],title=_title(c,r['id']),project=r['project'],project_name=r['project_name'] or '',state=r['state'],expires=r['expires'],open_until=o['expires'] if o else None))
  return out

# ---- asked while a page is open ----
def po_check(opening):
 """(the opening's row, '') while it may be used, else (row or None, why not)."""
 with connect() as c:
  r=c.execute('SELECT * FROM preview_openings WHERE id=?',(opening,)).fetchone()
  if not r: return None,'It was closed'
  r=dict(r); now=time.time()
  if r['closed']: return r,r['why'] or 'It was closed'
  if r['expires']<=now: return r,'Its time was up'
  if _allowed(c,r['project']): return r,'Opening previews was turned off'
  if not _sees(c,r['person'],r['project']): return r,'You may no longer see this task'
  if _paused(c,r['person']): return r,'The hub\'s owner paused this sign-in'
  p=c.execute('SELECT state,device FROM board_previews WHERE id=?',(r['preview'],)).fetchone()
  if not p or p['state'] not in ('starting','running'): return r,'The preview was taken down'
  if not c.execute('SELECT 1 FROM tokens WHERE id=?',(p['device'],)).fetchone(): return r,'The computer that runs it is no longer connected to the hub'
  r['device']=p['device']   # a replaced key keeps its previews (hubstore/key_moves.py)
  r['preview_project']=c.execute('SELECT preview FROM board_previews WHERE id=?',(r['preview'],)).fetchone()['preview']
  return r,''
def po_used(opening,requests,size,live=False):
 """How much an open page was used, written now and then by the relay."""
 with connect() as c:
  c.execute('UPDATE preview_openings SET requests=requests+?,bytes=bytes+?,last_used=? WHERE id=?',(int(requests),int(size),time.time(),opening))
  if live: c.execute('UPDATE preview_openings SET live=1 WHERE id=?',(opening,))
def po_device(device):
 """For a computer that asks for requests: True when a preview it runs may be opened at all, so that waiting makes sense."""
 with connect() as c:
  if not _conf(c)['on']: return False
  return any(not _allowed(c,r['project']) for r in c.execute("SELECT project FROM board_previews WHERE device=? AND state IN ('starting','running')",(device,)))
def po_sweep(now=None):
 """End what ran out of time or lost its preview, and forget ended ones after the activity retention time. Returns how many ended."""
 now=now or time.time(); n=0; gone="preview NOT IN (SELECT id FROM board_previews WHERE state IN ('starting','running'))"
 with connect() as c:
  old=f'closed IS NOT NULL AND closed<? AND project NOT IN {HELD_PROJECTS}'; days=(now-rt_days(c,'activity')*86400,)
  if c.execute(f'SELECT 1 FROM preview_openings WHERE closed IS NULL AND (expires<=? OR {gone}) LIMIT 1',(now,)).fetchone():   # looked first: a write makes every cache start over
   n=_end(c,'expires<=?',(now,),'Its time was up',now)+_end(c,gone,(),'The preview was taken down',now)
  if c.execute(f'SELECT 1 FROM preview_openings WHERE {old} LIMIT 1',days).fetchone(): c.execute(f'DELETE FROM preview_openings WHERE {old}',days)
 return n
def po_openings(task=''):
 """Admin: the openings of a task's previews now, for the task's pop-up."""
 with connect() as c:
  now=time.time(); return [_view(c,r,now) for r in c.execute("SELECT * FROM preview_openings WHERE task=? AND closed IS NULL AND expires>? ORDER BY created",(task,now))]
def po_forget_person(c,user): c.execute('DELETE FROM preview_openings WHERE person=?',(user,))
