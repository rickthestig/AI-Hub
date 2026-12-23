"""Alerts in the AI Hub desktop app (hub 1.111.0; the app: desktop/, its guide: docs/desktop-apps.md). An app's window has no browser push
service, so the hub keeps each alert for the app, and the app fetches what is new every few seconds while it runs:

  GET <hub>/remote/desktop/alerts?after=<number>   Authorization: Bearer <the app's alert token>

(the hub's own path is /api/desktop/alerts; every proxy the hub ships maps /remote/ to /api/ without its login, as for computers' keys).

The app gets its token once, when someone presses "Get alerts in this app" on the Alerts page (or their own page) inside the app: the hub
makes a destination of kind desktop, keeps only the token's SHA-256 as its address, and shows the token once, to that window only. The same
app (its install id, a random name the app made, which is no secret) pressing it again gets a new token and keeps its choices; the old token
stops working. Removing the destination in the portal stops the app's alerts at once (it is told 401 and asks to be set up again).

What the app is given is what a phone is given (notify_send._nt_device_data): names and states, never a prompt, a reply or a file. Alerts are
kept for NT_TTL (a day) and at most ND_KEEP for each app, so an app that was off finds the newest ones, never a pile. New tables only."""
import hashlib, json, re, secrets, time
from hubstore.db import connect
from hubstore.identity import hub_name

ND_KEEP=50; ND_TTL=24*3600; ND_POLL=20; ND_TOKEN='aid_'
ND_INSTALL_RE=re.compile(r'[A-Za-z0-9_-]{8,64}')
ND_TOKEN_RE=re.compile(r'aid_[A-Za-z0-9_-]{32,64}')
ND_INFO_RE=re.compile(r'[A-Za-z0-9 ._()/+-]{0,60}')
with connect() as c:
 c.execute('CREATE TABLE IF NOT EXISTS notify_desktop_inbox(seq INTEGER PRIMARY KEY AUTOINCREMENT,target TEXT NOT NULL,at REAL NOT NULL,data TEXT NOT NULL)')
 c.execute('CREATE INDEX IF NOT EXISTS notify_desktop_inbox_target ON notify_desktop_inbox(target,seq)')
 c.execute("CREATE TABLE IF NOT EXISTS notify_desktop_seen(target TEXT PRIMARY KEY,at REAL NOT NULL,app TEXT NOT NULL DEFAULT '')")

def _nd_hash(token): return 'desktop:'+hashlib.sha256(token.encode()).hexdigest()
def _nd_install(install):
 if not (isinstance(install,str) and ND_INSTALL_RE.fullmatch(install)): raise ValueError('Open this page in the AI Hub desktop app to get alerts in it')
 return install
def nd_add(install,name,events,user='',by=''):
 """A destination for the desktop app with this install id: a new token each time; the app's earlier destination, if any, keeps its id,
 name and choices (events None) and gets the new token. Returns the destination's view and the token, which is never shown again."""
 from hubstore.notify import _nt_add, _nt_forget, _nt_view
 install=_nd_install(install); token=ND_TOKEN+secrets.token_urlsafe(32); endpoint=_nd_hash(token)
 table='notify_person_targets' if user else 'notify_targets'
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  old=next((r for r in c.execute(f"SELECT * FROM {table} WHERE kind='desktop'"+(' AND user=?' if user else ''),(user,) if user else ()).fetchall()
            if _nd_keys(r).get('install')==install),None)
  if old:
   c.execute(f"UPDATE {table} SET endpoint=?,name=?,enabled=1,failures=0,last_error=''"+(',events=?' if events is not None else '')+' WHERE id=?',
             (endpoint,name,*((json.dumps(events),) if events is not None else ()),old['id']))
   if not user: c.execute('UPDATE notify_targets SET added_by=? WHERE id=?',(by,old['id']))   # 1.251.0: whoever sits at it now
   c.execute('DELETE FROM notify_desktop_inbox WHERE target=?',(old['id'],))
   view=_nt_view(c.execute(f'SELECT * FROM {table} WHERE id=?',(old['id'],)).fetchone())
 if old: _nt_forget(); return dict(view,token=token)
 from hubstore.notify import _nt_events
 return dict(_nt_add('desktop',name,endpoint,{'install':install},events if events is not None else _nt_events(None,person=bool(user)),user=user,by=by),token=token)
def _nd_keys(r):
 try: k=json.loads(r['keys'])
 except (ValueError,TypeError): return {}
 return k if isinstance(k,dict) else {}

def nd_keep(r,table,data):
 """Keep one alert for the app (notify_send._nt_send): the newest ND_KEEP for each app, for a day. Answers 200 like a push service."""
 now=time.time()
 with connect() as c:
  c.execute('INSERT INTO notify_desktop_inbox(target,at,data) VALUES(?,?,?)',(r['id'],now,json.dumps(data)))
  c.execute('DELETE FROM notify_desktop_inbox WHERE target=? AND seq NOT IN (SELECT seq FROM notify_desktop_inbox WHERE target=? ORDER BY seq DESC LIMIT ?)',(r['id'],r['id'],ND_KEEP))
  c.execute('DELETE FROM notify_desktop_inbox WHERE at<?',(now-ND_TTL,))
 return 200

def _nd_row(c,token):
 """(table, the destination) for an app's token, or (None, None)."""
 if not (isinstance(token,str) and ND_TOKEN_RE.fullmatch(token)): return None,None
 endpoint=_nd_hash(token)
 for table in ('notify_targets','notify_person_targets'):
  r=c.execute(f"SELECT * FROM {table} WHERE endpoint=? AND kind='desktop'",(endpoint,)).fetchone()
  if r: return table,r
 return None,None
def desktop_alerts(token,after=None,app=''):
 """What the desktop app with this token fetches (GET /api/desktop/alerts): the alerts kept for it after `after` (oldest first; without
 after, only the number to start from, so a newly set up app shows nothing old), how often to look, its name, whether it is paused and whether the
 hub's alerts are on. None when the token is not a desktop app's (removed, replaced or made up). app: its version and system, shown in the
 portal as when it last looked."""
 from hubstore.notify import _nt_conf, _nt_people_on
 try: after=int(after) if after not in (None,'') else -1
 except (TypeError,ValueError): after=-1
 app=app if isinstance(app,str) and ND_INFO_RE.fullmatch(app) else ''
 now=time.time()
 with connect() as c:
  table,r=_nd_row(c,token)
  if r is None: return None
  conf=_nt_conf(c); on=conf['enabled']
  if table=='notify_person_targets':
   u=c.execute('SELECT disabled FROM users WHERE id=?',(r['user'],)).fetchone()
   if not u or u['disabled']: return None   # their account is off: as if the app had never been set up
   on=bool(_nt_people_on(c,conf))
  last=c.execute('SELECT MAX(seq) FROM notify_desktop_inbox WHERE target=?',(r['id'],)).fetchone()[0] or 0
  rows=c.execute('SELECT seq,at,data FROM notify_desktop_inbox WHERE target=? AND seq>? AND at>=? ORDER BY seq LIMIT ?',(r['id'],after,now-ND_TTL,ND_KEEP)).fetchall() if after>=0 else []
  seen=c.execute('SELECT at FROM notify_desktop_seen WHERE target=?',(r['id'],)).fetchone()
  if not seen or now-seen['at']>=60:   # when it last looked, at most once a minute (the portal shows it)
   c.execute('INSERT INTO notify_desktop_seen(target,at,app) VALUES(?,?,?) ON CONFLICT(target) DO UPDATE SET at=excluded.at,app=excluded.app',(r['id'],now,app))
 alerts=[]
 for x in rows:
  try: d=json.loads(x['data'])
  except ValueError: continue
  if isinstance(d,dict): alerts.append(dict(d,seq=x['seq'],at=x['at']))
 return dict(alerts=alerts,next=max(last,after,alerts[-1]['seq'] if alerts else 0),poll=ND_POLL,name=r['name'],paused=not r['enabled'],on=on,hub=hub_name(),
  person=table=='notify_person_targets')
def nd_forget(id):
 """A removed destination's kept alerts and last look go with it."""
 with connect() as c:
  c.execute('DELETE FROM notify_desktop_inbox WHERE target=?',(id,)); c.execute('DELETE FROM notify_desktop_seen WHERE target=?',(id,))
def nd_seen(ids):
 """{destination id: {'at': when its app last looked, 'app': its version and system}} for the portal's lists."""
 ids=[i for i in ids if isinstance(i,str)]
 if not ids: return {}
 with connect() as c:
  rows=c.execute(f"SELECT target,at,app FROM notify_desktop_seen WHERE target IN ({','.join('?'*len(ids))})",ids).fetchall()
 return {r['target']:{'at':r['at'],'app':r['app']} for r in rows}

def notify_desktop_add(install,name='',events=None,_actor=None):
 """Admin (portal, inside the AI Hub desktop app): get the hub's alerts in this desktop app. install: the app's install id (the app tells
 its page). The answer carries the app's alert token once, which the page hands straight to the app; the hub keeps only its hash. The same
 app again gets a new token and keeps its name and choices unless they are given."""
 from hubstore.notify import _nt_by, _nt_events, _nt_name
 chosen=_nt_events(events) if events is not None else None
 return nd_add(install,_nt_name(name,'Desktop app'),chosen,by=_nt_by(_actor))
def notify_mine_desktop_add(key,install,name='',events=None):
 """A person's own alerts in the AI Hub desktop app (their own page, inside the app), when the owner allows their phones and computers."""
 from hubstore.notify import _nt_events, _nt_name
 from hubstore.notify_people import _np_may
 chosen=_nt_events(events,person=True) if events is not None else None
 with connect() as c: user=_np_may(c,key,'desktop')
 return nd_add(install,_nt_name(name,'Desktop app'),chosen,user=user)
