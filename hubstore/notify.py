"""Alerts to the owner's phone, computer or chat: the settings and the destinations. Off until the owner turns them on in the portal
(Settings > Alerts and notifications), so a downloaded hub sends nothing to anyone until its own owner sets it up, and nothing here is tied to
one person's computers or accounts. A destination is a browser push subscription (a phone or computer, reached through its browser's own push
service, with this hub's own sender key) or a Discord or Slack webhook. Messages carry names and states only (a project, a computer, an
agent), never a prompt, a reply, a file or a key. hubstore/notify_send.py sends them; hubstore/notify_events.py words them."""
import hashlib, json, re, secrets, time
from urllib.parse import urlsplit
from hubstore.db import connect
from hubstore.webpush import vapid_new, wp_unb64

NT_EVENTS={'handoffs':'A handoff or quick task you sent is done or failed','asking':'An agent is waiting for your answer',
 'deploys':'A deploy failed on a home computer','alerts':'A hub alert appears or clears (low disk, a failed backup, a silent home computer)',
 'lock_refused':'A save was refused because of a lock','lock_broken':'A lock was broken'}
NT_OPT_IN=('lock_refused','lock_broken')   # teamwork locks (hubstore/locks.py): only for a destination that ticks them, never by default
NT_MAX=30; NT_NAME_MAX=60; NT_URL_MAX=2000
# Browser push services (Chrome and most others, Firefox, Edge, Safari): a subscription must point at one, never at any other address.
NT_PUSH_HOSTS=('fcm.googleapis.com','android.googleapis.com','push.services.mozilla.com','notify.windows.com','push.apple.com')
NT_HOOKS={'discord':(('discord.com','discordapp.com','ptb.discord.com','canary.discord.com'),'/api/webhooks/'),'slack':(('hooks.slack.com',),'/services/')}
NT_CONTACT_RE=re.compile(r'mailto:[^\s@<>"]+@[^\s@<>"]+|https://[^\s<>"]+')
with connect() as c:
 c.execute('''CREATE TABLE IF NOT EXISTS notify_targets(id TEXT PRIMARY KEY,kind TEXT NOT NULL,name TEXT NOT NULL,endpoint TEXT UNIQUE NOT NULL,
  keys TEXT NOT NULL DEFAULT '{}',events TEXT NOT NULL,enabled INTEGER NOT NULL DEFAULT 1,created REAL NOT NULL,last_ok REAL,
  last_error TEXT NOT NULL DEFAULT '',failures INTEGER NOT NULL DEFAULT 0)''')

def _nt_conf(c):
 r=c.execute("SELECT value FROM meta WHERE key='notify'").fetchone()
 try: conf=json.loads(r['value']) if r else {}
 except ValueError: conf={}
 contact=conf.get('contact') if isinstance(conf,dict) else ''
 return {'enabled':isinstance(conf,dict) and conf.get('enabled') is True,'contact':contact if isinstance(contact,str) else ''}
def _nt_vapid(c):
 """This hub's own push sender key, made the first time it is needed (the first writer wins); browsers subscribe with its public half."""
 r=c.execute("SELECT value FROM meta WHERE key='notify_vapid'").fetchone()
 if not r:
  secret,public=vapid_new()
  c.execute("INSERT OR IGNORE INTO meta(key,value) VALUES('notify_vapid',?)",(json.dumps({'secret':secret,'public':public}),))
  r=c.execute("SELECT value FROM meta WHERE key='notify_vapid'").fetchone()
 return json.loads(r['value'])
def _nt_events(events):
 if events is None or events=='': return [e for e in NT_EVENTS if e not in NT_OPT_IN]
 if isinstance(events,str): events=[e.strip() for e in events.split(',') if e.strip()]
 if not isinstance(events,list) or not all(isinstance(e,str) for e in events): raise ValueError('events must be a list of: '+', '.join(NT_EVENTS))
 bad=[e for e in events if e not in NT_EVENTS]
 if bad: raise ValueError(f'Unknown event {bad[0]!r}: choose from '+', '.join(NT_EVENTS))
 return [e for e in NT_EVENTS if e in events]
def _nt_name(name,default):
 if not isinstance(name,str): raise ValueError('name must be text')
 return ' '.join(name.split())[:NT_NAME_MAX] or default
def _nt_url(url,hosts,path,what,subdomains=False):
 """A destination address: https on one of `hosts` (or, for push services, a subdomain of one), port 443, no user name, under `path`."""
 url=url.strip() if isinstance(url,str) else ''
 p=urlsplit(url)
 try: port=p.port
 except ValueError: port=-1
 host=(p.hostname or '').lower()
 known=host in hosts or (subdomains and any(host.endswith('.'+h) for h in hosts))
 if not url or len(url)>NT_URL_MAX or any(ch.isspace() or ord(ch)<32 for ch in url) or p.scheme!='https' or p.username or p.password or port not in (None,443) or not known or not p.path.startswith(path):
  raise ValueError(f'{what}: the address must be https on '+' or '.join(hosts))
 return url
def _nt_where(kind,endpoint):
 host=urlsplit(endpoint).hostname or ''
 return host if kind=='push' else host+'/…'+endpoint[-4:]   # a webhook address works like a password: show only its end
def _nt_view(r):
 return dict(id=r['id'],kind=r['kind'],name=r['name'],where=_nt_where(r['kind'],r['endpoint']),events=json.loads(r['events']),enabled=bool(r['enabled']),
  created=r['created'],last_ok=r['last_ok'],last_error=r['last_error'],failures=r['failures'],
  fingerprint=hashlib.sha256(r['endpoint'].encode()).hexdigest()[:16] if r['kind']=='push' else '')
_NT_WANT=[0.0,frozenset()]   # [until, the events some destination wants]
def _nt_forget(): _NT_WANT[0]=0.0
def notify_wanted(event):
 """Whether any destination wants this event now (alerts on, the destination on and choosing it). Cached for 30 seconds; a settings
 change made in this process takes effect at once."""
 now=time.monotonic()
 if now>=_NT_WANT[0]:
  wanted=set()
  try:
   with connect() as c:
    if _nt_conf(c)['enabled']:
     for r in c.execute('SELECT events FROM notify_targets WHERE enabled=1'): wanted.update(json.loads(r['events']))
  except Exception: wanted=set()
  _NT_WANT[:]=[now+30,frozenset(wanted)]
 return event in _NT_WANT[1]
def _nt_add(kind,name,endpoint,keys,events):
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  r=c.execute('SELECT id FROM notify_targets WHERE endpoint=?',(endpoint,)).fetchone()
  if r:   # the same phone, browser or webhook again: update it and turn it back on
   tid=r['id']
   c.execute("UPDATE notify_targets SET kind=?,name=?,keys=?,events=?,enabled=1,last_error='',failures=0 WHERE id=?",(kind,name,json.dumps(keys),json.dumps(events),tid))
  else:
   if c.execute('SELECT COUNT(*) FROM notify_targets').fetchone()[0]>=NT_MAX: raise ValueError(f'At most {NT_MAX} alert destinations: remove one first')
   tid='nt_'+secrets.token_hex(6)
   c.execute('INSERT INTO notify_targets(id,kind,name,endpoint,keys,events,created) VALUES(?,?,?,?,?,?,?)',(tid,kind,name,endpoint,json.dumps(keys),json.dumps(events),time.time()))
  r=c.execute('SELECT * FROM notify_targets WHERE id=?',(tid,)).fetchone()
 _nt_forget()
 return _nt_view(r)

def notify_settings():
 """Admin (portal): the alert settings: whether alerts are on, the contact address push services may use, the events there are, this hub's
 public push key (a browser subscribes with it) and every destination (a phone or computer, or a Discord or Slack channel) with where it goes
 (masked), its events and how its last send went."""
 with connect() as c:
  conf=_nt_conf(c); key=_nt_vapid(c)
  rows=c.execute('SELECT * FROM notify_targets ORDER BY created').fetchall()
 return dict(enabled=conf['enabled'],contact=conf['contact'],events=[{'id':k,'label':v} for k,v in NT_EVENTS.items()],push_key=key['public'],
  targets=[_nt_view(r) for r in rows])
def notify_configure(enabled=None,contact=None):
 """Admin (portal): turn alerts on or off (off: nothing goes to any destination) and set the contact address push services may use to reach
 this hub's owner about its messages: mailto:you@example.com or an https page (empty: the hub's own address)."""
 if enabled is not None and not isinstance(enabled,bool): raise ValueError('enabled must be true or false')
 if contact is not None:
  if not isinstance(contact,str): raise ValueError('contact must be text')
  contact=contact.strip()
  if contact and (len(contact)>200 or not NT_CONTACT_RE.fullmatch(contact)): raise ValueError('contact must be mailto:you@example.com or an https address')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); conf=_nt_conf(c)
  if enabled is not None: conf['enabled']=enabled
  if contact is not None: conf['contact']=contact
  c.execute("INSERT INTO meta(key,value) VALUES('notify',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(json.dumps(conf),))
 _nt_forget()
 return notify_settings()
def notify_push_add(subscription,name='',events=None):
 """Admin (portal): make this phone or computer an alert destination. subscription: what its browser's push subscription gives (endpoint, and
 keys p256dh and auth). The same subscription again updates its name and events. events: any of handoffs, asking, deploys, alerts (all by default)."""
 if not isinstance(subscription,dict): raise ValueError('subscription must be the browser push subscription')
 endpoint=_nt_url(subscription.get('endpoint'),NT_PUSH_HOSTS,'/','Push subscription',subdomains=True)
 keys=subscription.get('keys') if isinstance(subscription.get('keys'),dict) else {}
 p256dh,auth=keys.get('p256dh'),keys.get('auth')
 try: point,secret=wp_unb64(p256dh),wp_unb64(auth)
 except (ValueError,TypeError): point=secret=b''
 if not (isinstance(p256dh,str) and isinstance(auth,str) and len(point)==65 and point[:1]==b'\x04' and len(secret)==16):
  raise ValueError('That is not a browser push subscription (its keys are wrong)')
 return _nt_add('push',_nt_name(name,'This device'),endpoint,{'p256dh':p256dh,'auth':auth},_nt_events(events))
def notify_webhook_add(kind,url,name='',events=None):
 """Admin (portal): send alerts to a Discord or Slack channel through a webhook address made there (kind: discord or slack). The address works
 like a password for posting in that channel, so the hub shows only its last four characters after this."""
 if kind not in NT_HOOKS: raise ValueError('kind must be discord or slack')
 hosts,path=NT_HOOKS[kind]
 return _nt_add(kind,_nt_name(name,kind.capitalize()),_nt_url(url,hosts,path,kind.capitalize()+' webhook'),{},_nt_events(events))
def notify_target_set(id,name=None,events=None,enabled=None):
 """Admin (portal): rename an alert destination, choose its events, or pause it (enabled false) and turn it back on (which clears its failures)."""
 if enabled is not None and not isinstance(enabled,bool): raise ValueError('enabled must be true or false')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  r=c.execute('SELECT * FROM notify_targets WHERE id=?',(id,)).fetchone()
  if not r: raise ValueError('No such alert destination')
  if name is not None: c.execute('UPDATE notify_targets SET name=? WHERE id=?',(_nt_name(name,r['name']),id))
  if events is not None: c.execute('UPDATE notify_targets SET events=? WHERE id=?',(json.dumps(_nt_events(events)),id))
  if enabled is True: c.execute("UPDATE notify_targets SET enabled=1,failures=0,last_error='' WHERE id=?",(id,))
  if enabled is False: c.execute('UPDATE notify_targets SET enabled=0 WHERE id=?',(id,))
  r=c.execute('SELECT * FROM notify_targets WHERE id=?',(id,)).fetchone()
 _nt_forget()
 return _nt_view(r)
def notify_target_remove(id):
 """Admin (portal): remove an alert destination. A phone or computer removed here can be added again from its own browser."""
 with connect() as c:
  if not c.execute('DELETE FROM notify_targets WHERE id=?',(id,)).rowcount: raise ValueError('No such alert destination')
 _nt_forget()
 return {'removed':id}
