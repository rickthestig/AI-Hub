"""Alerts to the owner's phone, computer or chat: the settings and the destinations. Off until the owner turns them on in the portal
(Settings > Alerts and notifications), so a downloaded hub sends nothing to anyone until its own owner sets it up, and nothing here is tied to
one person's computers or accounts. A destination is a browser push subscription (a phone or computer, reached through its browser's own push
service, with this hub's own sender key) or a Discord or Slack webhook. Messages carry names and states only (a project, a computer, an
agent), never a prompt, a reply, a file or a key. hubstore/notify_send.py sends them; hubstore/notify_events.py words them.
Hub 1.49.0: a Microsoft Teams channel (a Workflows webhook), security events (keys, networks, mode, people) and, on a multi-user hub,
each person's own destinations (notify_person_targets, their page; hubstore/notify_people.py), as far as the owner's people setting allows.
Hub 1.111.0: the AI Hub desktop app (kind desktop, hubstore/notify_desktop.py), which fetches its alerts from the hub instead of being sent
them, since an app's window has no browser push service. Its address is the hash of the token the app holds, so it is never sealed."""
import hashlib, json, re, secrets, time
from urllib.parse import urlsplit
from hubstore.db import connect
from hubstore.teamwork import hub_mode
from hubstore.atrest import atrest_get, atrest_put, register
from hubstore.notify_retry import nr_again, nr_forget, nr_off, nr_seen
from hubstore.fips import refuse
from hubstore.webpush import WP_REFUSED, vapid_new, wp_unb64

NT_EVENTS={'handoffs':'A handoff or quick task you sent is done or failed','asking':'An agent is waiting for your answer',
 'deploys':'A deploy failed on a home computer','alerts':'A hub alert appears or clears (low disk, a failed backup, a silent home computer)',
 'lock_refused':'A save was refused because of a lock','lock_broken':'A lock was broken',
 'approvals':'Something new waits for your yes: a deploy, a removal, a clash, a skill version or a hub-wide memory change (Settings, Approvals)',
 'removal_asked':'An agent asked to remove files or restore a revision in a project that needs your yes',
 'planted':'A text agents share shows signs of planted instructions (Settings, Security, Texts to look at; only where you tick it)',   # hub 1.234.0 (hubstore/planted_marks.py)
 'secrets':'A possible secret was found in a save, memory, post or handoff',
 'admins':'A hub admin role changed, an admin can no longer sign in, or the break-glass account was used or tried (always on)',
 'people':'A person was added or offboarded, your identity provider added, turned off or brought back a person, or a group\'s projects changed',   # hub 1.46.0
 'updates':'A hub update is ready, needs your answer, installed or failed (Settings, Updates)',   # hub 1.48.0
 'keys':'A new key was made (a computer signed in, an app connected, a key made by hand), a key is due for replacement, or every key of someone was revoked',   # hub 1.49.0 (security)
 'networks':'A key was used from a network it had not used before',   # hub 1.49.0 (security, hubstore/key_networks.py)
 'mode':'The hub switched between one person and several people',   # hub 1.49.0 (security)
 'budgets':'A monthly budget is close to or past its limit (Status, Usage and cost)',   # hub 1.54.0 (hubstore/usage_cost.py)
 'storage':'A project, a person or the hub is close to or past its storage quota',   # hub 1.54.0
 'data':'A legal hold was placed or ended, the retention times changed, or a project\'s or person\'s data was exported or deleted (Settings, Data)',   # hub 1.55.0 (hubstore/data_rules.py)
 'digest':'Daily digest: the last 24 hours in a few lines, at the time set in Settings, Integrations (only where you tick it)',   # hub 1.59.0 (hubstore/chat_actions.py)
 'git':'A Git link paused on a conflict, cannot reach its repository, or a commit waiting to deploy failed its checks',   # hub 1.60.0 (hubstore/git_link.py)
 'board':'A task on the agent board needs you (Board)',   # hub 1.61.0 (hubstore/board.py); 1.109.0: an item done is board_done
 'board_done':'An item on the agent board is done (Board)',   # hub 1.109.0: apart from board, so a phone can buzz only for what needs you
 'usage':'A usage alert crossed its line: usage left low, tokens or cost over an amount, a computer gone quiet or a busy day (Status, Usage alerts)',   # hub 1.71.0 (hubstore/usage_alerts.py)
 'memories':'Weekly memory check: memories that may be stale, unused or doubled up, to keep, edit or delete (Settings, Skills and memories)',   # hub 1.80.0 (hubstore/memory_check.py)
 'dependencies':'Dependency checks: a new known security issue (or, where a project asks for it, a newer version) in a project\'s dependencies (its Settings tab, Dependencies)',   # hub 1.90.0 (hubstore/deps.py)
 'weekly':'Weekly digest: what every agent did across your projects this week, what looks stuck and what needs you (Status, Weekly digest)',   # hub 1.114.0 (hubstore/weekly_digest.py)
 'lessons':'A lesson from board reviews waits for you to keep or drop (Board, Lessons; only where you tick it)',   # hub 1.119.0 (hubstore/lessons.py)
 'impact':'Impact map: a change in one project may affect another project that uses it (the flagged project\'s Overview, Impact map)',   # hub 1.124.0 (hubstore/impact.py)
 'detections':'A detection rule opened a case: many files deleted, a key used from another computer or a new network, and the like (Settings, Security, Detections)',   # hub 1.126.0 (hubstore/detections.py)
 'rules':'A rule of a project sent an alert, or turned itself off after failing (a project\'s Settings tab, When this happens, do that)',   # hub 1.233.0 (hubstore/event_rules.py)
 'again':'The same failure keeps coming back, or is back after it was fixed (Status, Keeps coming back; only where you tick it)',   # hub 1.249.0 (hubstore/again.py)
 'person_tasks':'A task for a person is due, late, done or came back (Board, For people)'}   # hub 1.259.0 (hubstore/people_tasks.py)
NT_SECURITY=('keys','networks','mode','people')   # hub 1.49.0: given once to every destination made before them (meta notify_security), so nobody misses them
# Hub 1.49.0: what a person may get on their own page, about their own work. Never another person's, never the hub's own alerts.
NT_PERSON_EVENTS={'handoffs':'A handoff or quick task you sent is done or failed','asking':'One of your agents is waiting for your answer',
 'deploys':'A deploy failed in a project you work in','approvals':'Something new waits for your yes in a project you maintain (a hub maintainer: also skill versions and hub-wide memory changes)',
 'keys':'A new key of yours was made (a computer, an app or a key you made), or one of your keys is due for replacement','networks':'One of your keys was used from a network it had not used before',
 'budgets':'Your monthly budget, or one of your keys\' budgets, is close to or past its limit','storage':'Your storage is close to or past its quota',   # hub 1.54.0
 'usage':'One of your usage alerts crossed its line, or one about your usage (your own page, Your usage)',   # hub 1.71.0
 'memories':'Your weekly memory check: memories of your projects that may be stale, unused or doubled up (your own page, Memories to check)',   # hub 1.80.0
 'dependencies':'Dependency checks: a new known security issue (or a newer version) in a project you maintain',   # hub 1.90.0
 'impact':'Impact map: a change in a project you are in may affect another project you are in',   # hub 1.124.0
 'rules':'A rule in a project you maintain sent an alert, or turned itself off after failing',   # hub 1.233.0
 'updates':'Your computers update by themselves, and that stopped (your own page, Updates of your computers)',   # hub 1.265.0 (hubstore/client_rounds.py)
 'person_tasks':'You were given a task, or one of yours is due or late (your own page, Your tasks)'}   # hub 1.259.0
NT_PEOPLE=('off','push','all')   # the owner's choice for people's own alerts: none, their phones and computers, or also their chat channels
NT_OPT_IN=('lock_refused','lock_broken','secrets','digest','lessons','planted','again')   # teamwork locks (hubstore/locks.py), secret checks (secret_checks.py) and the daily digest (1.59.0): only for a destination that ticks them
NT_ALWAYS=('admins',)   # hub 1.45.0 (hubstore/admins.py): every destination that is on gets these, whatever events it chose, and no rate limit drops them
# Hub 1.109.0: ready-made choices of events for a destination, so a phone can be set to buzz only for what needs you. The portal shows them
# as a list above each destination's boxes; a destination whose events match none of them shows Custom. Opt-in events are never in one.
NT_PRESET_EVENTS={'needs_me':('asking','approvals','removal_asked','board','admins','person_tasks'),
 'problems':('asking','approvals','removal_asked','board','admins','person_tasks','deploys','alerts','git','peers','handoffs','keys','networks','updates','detections'),
 'security':('admins','keys','networks','mode','people','detections')}   # 1.126.0: detections (hubstore/detections.py adds it once to destinations that had keys or networks)
NT_PRESET_NAMES={'needs_me':'Only what needs me','problems':'What needs me and problems','everything':'Everything','security':'Security only'}
def _nt_presets(person=False):
 """The presets for the owner's destinations or (person) a person's own: [{id, name, events}], each limited to the events there are."""
 known=NT_PERSON_EVENTS if person else NT_EVENTS
 out=[]
 for pid,name in NT_PRESET_NAMES.items():
  events=[e for e in known if e not in NT_OPT_IN] if pid=='everything' else [e for e in known if e in NT_PRESET_EVENTS[pid]]
  if events and not any(o['events']==events for o in out): out.append({'id':pid,'name':name,'events':events})
 return out
# Hub 1.109.0: quiet hours on a phone or computer: HH:MM-HH:MM in that device's own time (it may cross midnight). Alerts still arrive, but
# silently (static/sw.js); an admin alert (NT_ALWAYS) still sounds.
NT_QUIET_RE=re.compile(r'([01]\d|2[0-3]):([0-5]\d)-([01]\d|2[0-3]):([0-5]\d)')
def _nt_quiet(quiet):
 if not isinstance(quiet,str): raise ValueError('quiet must be text: HH:MM-HH:MM, or empty for none')
 quiet=quiet.replace(' ','')
 if quiet and (not NT_QUIET_RE.fullmatch(quiet) or quiet[:5]==quiet[6:]): raise ValueError('Quiet hours must be HH:MM-HH:MM (24-hour, two different times), or empty for none')
 return quiet
NT_MAX=30; NT_PERSON_MAX=10; NT_NAME_MAX=60; NT_URL_MAX=2000
# Browser push services (Chrome and most others, Firefox, Edge, Safari): a subscription must point at one, never at any other address.
NT_PUSH_HOSTS=('fcm.googleapis.com','android.googleapis.com','push.services.mozilla.com','notify.windows.com','push.apple.com')
NT_HOOKS={'discord':(('discord.com','discordapp.com','ptb.discord.com','canary.discord.com'),'/api/webhooks/'),'slack':(('hooks.slack.com',),'/services/'),
 # Hub 1.49.0: a Teams channel's Workflows webhook ("Send webhook alerts to a channel"), on a Logic Apps or Power Platform host of Microsoft's.
 # The old Office 365 connector webhooks (webhook.office.com) were retired, so they are not offered.
 'teams':(('logic.azure.com','environment.api.powerplatform.com'),('/workflows/','/powerautomate/'))}
NT_HOOK_SUBDOMAINS=('teams',)   # its address is on a region's or a tenant's own subdomain
NT_KIND_NAMES={'discord':'Discord','slack':'Slack','teams':'Teams'}
NT_DEVICE_KINDS=('push','desktop')   # hub 1.111.0: a phone's or computer's browser, or the desktop app: no secret address to seal, quiet hours of their own
NT_CONTACT_RE=re.compile(r'mailto:[^\s@<>"]+@[^\s@<>"]+|https://[^\s<>"]+')
with connect() as c:
 c.execute('''CREATE TABLE IF NOT EXISTS notify_targets(id TEXT PRIMARY KEY,kind TEXT NOT NULL,name TEXT NOT NULL,endpoint TEXT UNIQUE NOT NULL,
  keys TEXT NOT NULL DEFAULT '{}',events TEXT NOT NULL,enabled INTEGER NOT NULL DEFAULT 1,created REAL NOT NULL,last_ok REAL,
  last_error TEXT NOT NULL DEFAULT '',failures INTEGER NOT NULL DEFAULT 0)''')
 # Hub 1.49.0: a person's own destinations, apart from the owner's, so an older hub that is brought back simply ignores them.
 c.execute('''CREATE TABLE IF NOT EXISTS notify_person_targets(id TEXT PRIMARY KEY,user TEXT NOT NULL,kind TEXT NOT NULL,name TEXT NOT NULL,endpoint TEXT UNIQUE NOT NULL,
  keys TEXT NOT NULL DEFAULT '{}',events TEXT NOT NULL,enabled INTEGER NOT NULL DEFAULT 1,created REAL NOT NULL,last_ok REAL,
  last_error TEXT NOT NULL DEFAULT '',failures INTEGER NOT NULL DEFAULT 0)''')
 c.execute('CREATE INDEX IF NOT EXISTS notify_person_targets_user ON notify_person_targets(user)')
 if not c.execute("SELECT 1 FROM meta WHERE key='notify_security'").fetchone():   # once: the security events reach every destination made before them
  c.execute('BEGIN IMMEDIATE')
  if not c.execute("SELECT 1 FROM meta WHERE key='notify_security'").fetchone():
   for r in c.execute('SELECT id,events FROM notify_targets').fetchall():
    try: had=json.loads(r['events'])
    except ValueError: continue
    c.execute('UPDATE notify_targets SET events=? WHERE id=?',(json.dumps(had+[e for e in NT_SECURITY if e not in had]),r['id']))
   c.execute("INSERT INTO meta(key,value) VALUES('notify_security',?)",(json.dumps(list(NT_SECURITY)),))
with connect() as c:
 for table in ('notify_targets','notify_person_targets'):   # hub 1.109.0: quiet hours (a phone's or computer's own time)
  if 'quiet' not in [r[1] for r in c.execute(f'PRAGMA table_info({table})')]:   # PostgreSQL too (hubstore/pgsql.py answers it)
   try: c.execute(f"ALTER TABLE {table} ADD COLUMN quiet TEXT NOT NULL DEFAULT ''")
   except Exception:   # another process added it first
    if 'quiet' not in [r[1] for r in c.execute(f'PRAGMA table_info({table})')]: raise
def _nt_person_updates(c):
 """Hub 1.265.0, once: a person's destinations keep the list of events they were made with. One that hears when their agents wait or a deploy fails hears when their computers stop
 updating by themselves too: that is said once, and nothing on the page stands in for it."""
 if c.execute("SELECT 1 FROM meta WHERE key='notify_person_updates'").fetchone(): return
 c.execute('BEGIN IMMEDIATE')
 if c.execute("SELECT 1 FROM meta WHERE key='notify_person_updates'").fetchone(): return
 for r in c.execute('SELECT id,events FROM notify_person_targets').fetchall():
  try: had=json.loads(r['events'])
  except ValueError: continue
  if 'updates' not in had and {'asking','deploys'}&set(had): c.execute('UPDATE notify_person_targets SET events=? WHERE id=?',(json.dumps(had+['updates']),r['id']))
 c.execute("INSERT INTO meta(key,value) VALUES('notify_person_updates','1')")
with connect() as c: _nt_person_updates(c)
def _nt_added_by(c):
 """Hub 1.251.0, once: who added one of the hub's own destinations: '' the hub's account, a co-owner's id, '?' nobody knows. Those that are there already are the
 hub account's only when nobody else is on the hub at that moment. That is asked here alone: later the last other person may have been deleted."""
 if 'added_by' in [r[1] for r in c.execute('PRAGMA table_info(notify_targets)')]: return
 try: c.execute("ALTER TABLE notify_targets ADD COLUMN added_by TEXT NOT NULL DEFAULT '?'")
 except Exception:   # another process added it first, and says whose they are
  if 'added_by' not in [r[1] for r in c.execute('PRAGMA table_info(notify_targets)')]: raise
  return
 if not c.execute('SELECT 1 FROM users LIMIT 1').fetchone(): c.execute("UPDATE notify_targets SET added_by='' WHERE added_by='?'")
with connect() as c: _nt_added_by(c)
def _nt_by(_actor):
 """For added_by: the person behind a portal call (server.py's _actor: None for the hub's own account)."""
 return '' if not _actor else '?' if _actor.get('role')=='api' else _actor.get('user') or '?'
def nt_private_to(r):
 """Hub 1.251.0: whose phone, computer or desktop app a destination (its row) is: a person's id, '' for the hub's own account, or None when that is not
 known: then an alert's private words (notify_send, private=) are not for it."""
 if 'user' in r.keys(): return r['user']
 return r['added_by'] if 'added_by' in r.keys() and r['added_by']!='?' else None
def _nt_board_done(c):
 """Hub 1.109.0, once: an item done on the board became its own event (board_done), so every destination that had board alerts keeps
 getting it."""
 if c.execute("SELECT 1 FROM meta WHERE key='notify_board_done'").fetchone(): return
 c.execute('BEGIN IMMEDIATE')
 if c.execute("SELECT 1 FROM meta WHERE key='notify_board_done'").fetchone(): return
 for r in c.execute('SELECT id,events FROM notify_targets').fetchall():
  try: had=json.loads(r['events'])
  except ValueError: continue
  if isinstance(had,list) and 'board' in had and 'board_done' not in had: c.execute('UPDATE notify_targets SET events=? WHERE id=?',(json.dumps(had+['board_done']),r['id']))
 c.execute("INSERT INTO meta(key,value) VALUES('notify_board_done','1')")
with connect() as c: _nt_board_done(c)

def _nt_conf(c):
 r=c.execute("SELECT value FROM meta WHERE key='notify'").fetchone()
 try: conf=json.loads(r['value']) if r else {}
 except ValueError: conf={}
 if not isinstance(conf,dict): conf={}
 contact=conf.get('contact'); people=conf.get('people')
 return {'enabled':conf.get('enabled') is True,'contact':contact if isinstance(contact,str) else '','people':people if people in NT_PEOPLE else 'push'}
def _nt_vapid(c):
 """This hub's own push sender key, made the first time it is needed (the first writer wins); browsers subscribe with its public half."""
 r=c.execute("SELECT value FROM meta WHERE key='notify_vapid'").fetchone()
 if not r:
  secret,public=vapid_new()
  c.execute("INSERT OR IGNORE INTO meta(key,value) VALUES('notify_vapid',?)",(json.dumps({'secret':atrest_put(secret,NT_VAPID_PURPOSE,c),'public':public}),))
  r=c.execute("SELECT value FROM meta WHERE key='notify_vapid'").fetchone()
 return json.loads(r['value'])
NT_VAPID_PURPOSE='notify-vapid'   # hubstore/atrest.py purpose (1.102.0)
def _nt_vapid_secret(vapid,c=None):
 """The push sender key's private half: kept encrypted when encryption at rest is on (hubstore/atrest.py), so the recovery key opens it too."""
 return atrest_get(vapid['secret'],NT_VAPID_PURPOSE,c)
def _nt_vapid_field(c,convert):
 """hubstore/atrest.py: the push sender key, rewritten encrypted or plain."""
 r=c.execute("SELECT value FROM meta WHERE key='notify_vapid'").fetchone()
 if r:
  v=json.loads(r['value']); new=convert(v.get('secret',''),NT_VAPID_PURPOSE)
  if new!=v.get('secret'): v['secret']=new; c.execute("UPDATE meta SET value=? WHERE key='notify_vapid'",(json.dumps(v),))
register('push sender key',_nt_vapid_field)
def _nt_events(events,person=False):
 known=NT_PERSON_EVENTS if person else NT_EVENTS
 if events is None or events=='': return [e for e in known if e not in NT_OPT_IN]
 if isinstance(events,str): events=[e.strip() for e in events.split(',') if e.strip()]
 if not isinstance(events,list) or not all(isinstance(e,str) for e in events): raise ValueError('events must be a list of: '+', '.join(known))
 bad=[e for e in events if e not in known]
 if bad: raise ValueError(f'Unknown event {bad[0]!r}: choose from '+', '.join(known))
 return [e for e in known if e in events]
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
 if not url or len(url)>NT_URL_MAX or any(ch.isspace() or ord(ch)<32 for ch in url) or p.scheme!='https' or p.username or p.password or port not in (None,443) or not known or not p.path.startswith(path):   # path: one prefix or a tuple of them
  raise ValueError(f'{what}: the address must be https on '+' or '.join(hosts))
 return url
def _nt_open(r):
 """A destination's address. A webhook address works like a password, so since 1.99.0 it is sealed in the database (hubstore/sealed.py,
 purpose alert-hook:<id>); one an older hub stored plain is read as it is until hubstore/project_secrets.plain_secrets_seal seals it.
 '' when it no longer opens (the hub's web token was replaced): the portal asks for it again."""
 from hubstore.sealed import SEAL_PREFIX, SealError, unseal
 e=r['endpoint'] or ''
 if r['kind'] in NT_DEVICE_KINDS or not e.startswith(SEAL_PREFIX): return e
 try: return unseal(e,'alert-hook:'+r['id'])
 except SealError: return ''
def _nt_where(kind,endpoint):
 if kind=='desktop': return 'the AI Hub app on that computer'
 if not endpoint: return 'enter the address again (the hub can no longer open it)'
 host=urlsplit(endpoint).hostname or ''
 return host if kind=='push' else host+'/…'+endpoint[-4:]   # a webhook address works like a password: show only its end
def _nt_view(r):
 return dict(id=r['id'],**({'user':r['user']} if 'user' in r.keys() else {}),kind=r['kind'],name=r['name'],where=_nt_where(r['kind'],_nt_open(r)),events=json.loads(r['events']),enabled=bool(r['enabled']),
  created=r['created'],last_ok=r['last_ok'],last_error=r['last_error'],failures=r['failures'],quiet=(r['quiet'] if 'quiet' in r.keys() else '') or '',
  fingerprint=_nt_fingerprint(r))
def _nt_fingerprint(r):
 """What a page compares with its own to mark "This device": its push address's, or (1.111.0) the desktop app's install id's."""
 if r['kind']=='push': return hashlib.sha256(r['endpoint'].encode()).hexdigest()[:16]
 if r['kind']=='desktop':
  try: install=json.loads(r['keys']).get('install') or ''
  except (ValueError,AttributeError): install=''
  return hashlib.sha256(install.encode()).hexdigest()[:16] if install else ''
 return ''
def _nt_with_seen(views):
 """Hub 1.111.0: each desktop app destination with when its app last looked for alerts (seen: at and app, or None when it never has). Hub
 1.238.0: every destination with what waits for it, its next try and why the hub paused it (notify_retry.nr_seen)."""
 views=nr_seen(views)
 ids=[v['id'] for v in views if v['kind']=='desktop']
 if ids:
  from hubstore.notify_desktop import nd_seen
  seen=nd_seen(ids)
  for v in views:
   if v['kind']=='desktop': v['seen']=seen.get(v['id'])
 return views
_NT_WANT=[0.0,frozenset(),frozenset()]   # [until, the events some destination of the owner's wants, the events some person's destination wants]
def _nt_forget(): _NT_WANT[0]=0.0
def _nt_people_on(c,conf):
 """Whether people's own destinations get anything now: alerts on, a multi-user hub and the owner's people setting not off. Which kinds:
 'push' (phones and computers) or 'all'."""
 return conf['people'] if conf['enabled'] and conf['people']!='off' and hub_mode(c)=='multi' else ''
def _nt_person_rows(c,people_on,where='',args=()):
 """The person destinations that may get alerts now: theirs, on, of people who are on the hub and not disabled, of the kinds allowed."""
 if not people_on: return []
 return c.execute('SELECT t.* FROM notify_person_targets t JOIN users u ON u.id=t.user WHERE t.enabled=1 AND u.disabled IS NULL'+
  (" AND t.kind IN ('push','desktop')" if people_on=='push' else '')+where+' ORDER BY t.created',args).fetchall()
def _nt_wants():
 now=time.monotonic()
 if now>=_NT_WANT[0]:
  owner,person=set(),set()
  try:
   with connect() as c:
    conf=_nt_conf(c)
    if conf['enabled']:
     for r in c.execute('SELECT events FROM notify_targets WHERE enabled=1'): owner.update(json.loads(r['events'])); owner.update(NT_ALWAYS)
     for r in _nt_person_rows(c,_nt_people_on(c,conf)): person.update(json.loads(r['events']))
  except Exception: owner,person=set(),set()
  _NT_WANT[:]=[now+30,frozenset(owner),frozenset(person)]
 return _NT_WANT
def notify_wanted(event):
 """Whether any destination wants this event now (alerts on, the destination on and choosing it): the owner's, or a person's own. Cached
 for 30 seconds; a settings change made in this process takes effect at once."""
 want=_nt_wants()
 return event in want[1] or event in want[2]
def notify_wanted_people(event):
 """Whether some person's own destination wants this event now (hub 1.49.0): only then is it worth working out whom an alert is about."""
 return event in _nt_wants()[2]
def _nt_add(kind,name,endpoint,keys,events,user='',by=''):
 """Add a destination, or update the one with this address. user: a person's own (notify_person_targets, hub 1.49.0); '' the owner's. by: who added one
 of the owner's (1.251.0, _nt_by)."""
 table='notify_person_targets' if user else 'notify_targets'
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  r=c.execute(f'SELECT id FROM {table} WHERE endpoint=?',(endpoint,)).fetchone()
  if not r and kind not in NT_DEVICE_KINDS:   # a sealed address differs each time it is sealed: compare what each opens to
   r=next((x for x in c.execute(f"SELECT id,kind,endpoint FROM {table} WHERE kind NOT IN ('push','desktop')").fetchall() if _nt_open(x)==endpoint),None)
  if r:   # the same phone, browser or webhook again: update it and turn it back on (a shared browser now alerts whoever subscribed it last)
   tid=r['id']
   c.execute(f"UPDATE {table} SET kind=?,name=?,keys=?,events=?,enabled=1,last_error='',failures=0 WHERE id=?",(kind,name,json.dumps(keys),json.dumps(events),tid)); nr_again(c,tid)
   if user: c.execute('UPDATE notify_person_targets SET user=? WHERE id=?',(user,tid))
   else: c.execute('UPDATE notify_targets SET added_by=? WHERE id=?',(by,tid))   # 1.251.0: whoever sits at it now
  else:
   most=NT_PERSON_MAX if user else NT_MAX
   if (c.execute('SELECT COUNT(*) FROM notify_person_targets WHERE user=?',(user,)) if user else c.execute('SELECT COUNT(*) FROM notify_targets')).fetchone()[0]>=most:
    raise ValueError(f'At most {most} alert destinations: remove one first')
   tid=('np_' if user else 'nt_')+secrets.token_hex(6)
   if kind not in NT_DEVICE_KINDS:
    from hubstore.sealed import seal
    endpoint=seal(endpoint,'alert-hook:'+tid)   # 1.99.0: never stored plain (SealError when the hub cannot read its web token)
   if user: c.execute('INSERT INTO notify_person_targets(id,user,kind,name,endpoint,keys,events,created) VALUES(?,?,?,?,?,?,?,?)',(tid,user,kind,name,endpoint,json.dumps(keys),json.dumps(events),time.time()))
   else: c.execute('INSERT INTO notify_targets(id,kind,name,endpoint,keys,events,created,added_by) VALUES(?,?,?,?,?,?,?,?)',(tid,kind,name,endpoint,json.dumps(keys),json.dumps(events),time.time(),by))
  r=c.execute(f'SELECT * FROM {table} WHERE id=?',(tid,)).fetchone()
 _nt_forget()
 return _nt_view(r)
def _nt_push_endpoint(subscription):
 """A browser push subscription, checked: (endpoint, keys)."""
 refuse(WP_REFUSED)   # 1.281.0: not in FIPS mode
 if not isinstance(subscription,dict): raise ValueError('subscription must be the browser push subscription')
 endpoint=_nt_url(subscription.get('endpoint'),NT_PUSH_HOSTS,'/','Push subscription',subdomains=True)
 keys=subscription.get('keys') if isinstance(subscription.get('keys'),dict) else {}
 p256dh,auth=keys.get('p256dh'),keys.get('auth')
 try: point,secret=wp_unb64(p256dh),wp_unb64(auth)
 except (ValueError,TypeError): point=secret=b''
 if not (isinstance(p256dh,str) and isinstance(auth,str) and len(point)==65 and point[:1]==b'\x04' and len(secret)==16):
  raise ValueError('That is not a browser push subscription (its keys are wrong)')
 return endpoint,{'p256dh':p256dh,'auth':auth}
def _nt_hook_url(kind,url):
 """A chat webhook's address, checked for its app (discord, slack or teams)."""
 if kind not in NT_HOOKS: raise ValueError('kind must be '+', '.join(list(NT_HOOKS)[:-1])+' or '+list(NT_HOOKS)[-1])
 hosts,path=NT_HOOKS[kind]
 return _nt_url(url,hosts,path,NT_KIND_NAMES[kind]+' webhook',subdomains=kind in NT_HOOK_SUBDOMAINS)

def notify_settings():
 """Admin (portal): the alert settings: whether alerts are on, the contact address push services may use, the events there are, this hub's
 public push key (a browser subscribes with it) and every destination (a phone or computer, or a Discord, Slack or Teams channel) with where
 it goes (masked), its events and how its last send went. Hub 1.49.0: people (what people's own alerts may reach: off, push or all), mode
 (single or multi; people's own alerts are for a multi-user hub) and how many destinations people have made on their own pages."""
 with connect() as c:
  conf=_nt_conf(c); key=_nt_vapid(c); mode=hub_mode(c)
  rows=c.execute('SELECT * FROM notify_targets ORDER BY created').fetchall()
  theirs=c.execute('SELECT COUNT(*),COUNT(DISTINCT user) FROM notify_person_targets').fetchone()
 return dict(enabled=conf['enabled'],contact=conf['contact'],events=[{'id':k,'label':v,**({'always':True} if k in NT_ALWAYS else {}),**({'security':True} if k in NT_SECURITY else {})} for k,v in NT_EVENTS.items()],
  push_key=key['public'],targets=_nt_with_seen([_nt_view(r) for r in rows]),kinds=NT_KIND_NAMES,presets=_nt_presets(),people=conf['people'],mode=mode,people_targets=dict(count=theirs[0],people=theirs[1]))
def notify_configure(enabled=None,contact=None,people=None):
 """Admin (portal): turn alerts on or off (off: nothing goes to any destination, people's included) and set the contact address push services
 may use to reach this hub's owner about its messages: mailto:you@example.com or an https page (empty: the hub's own address). people (hub
 1.49.0, a multi-user hub): what people's own alerts, set on their own pages, may reach: off, push (their phones and computers, the default)
 or all (also their own Discord, Slack or Teams channels)."""
 if enabled is not None and not isinstance(enabled,bool): raise ValueError('enabled must be true or false')
 if people is not None and people not in NT_PEOPLE: raise ValueError('people must be off, push or all')
 if contact is not None:
  if not isinstance(contact,str): raise ValueError('contact must be text')
  contact=contact.strip()
  if contact and (len(contact)>200 or not NT_CONTACT_RE.fullmatch(contact)): raise ValueError('contact must be mailto:you@example.com or an https address')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); conf=_nt_conf(c)
  if enabled is not None: conf['enabled']=enabled
  if contact is not None: conf['contact']=contact
  if people is not None: conf['people']=people
  if enabled is False: nr_off(c)   # 1.238.0
  c.execute("INSERT INTO meta(key,value) VALUES('notify',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(json.dumps(conf),))
 _nt_forget()
 return notify_settings()
def notify_push_add(subscription,name='',events=None,_actor=None):
 """Admin (portal): make this phone or computer an alert destination. subscription: what its browser's push subscription gives (endpoint, and
 keys p256dh and auth). The same subscription again updates its name and events. events: any of the events (all but the opt-in ones by default)."""
 endpoint,keys=_nt_push_endpoint(subscription)
 return _nt_add('push',_nt_name(name,'This device'),endpoint,keys,_nt_events(events),by=_nt_by(_actor))
def notify_webhook_add(kind,url,name='',events=None):
 """Admin (portal): send alerts to a Discord, Slack or Teams channel through a webhook address made there (kind: discord, slack or teams; for
 Teams, the channel's Workflows webhook). The address works like a password for posting in that channel, so the hub shows only its last four
 characters after this."""
 url=_nt_hook_url(kind,url)
 return _nt_add(kind,_nt_name(name,NT_KIND_NAMES[kind]),url,{},_nt_events(events))
def notify_target_set(id,name=None,events=None,enabled=None,quiet=None):
 """Admin (portal): rename an alert destination, choose its events, or pause it (enabled false) and turn it back on (which clears its failures
 and, hub 1.238.0, sends at once what waits for it: also Try again on one that is on).
 quiet (hub 1.109.0, a phone or computer): HH:MM-HH:MM in that device's own time, when its alerts arrive silently; empty for none."""
 if enabled is not None and not isinstance(enabled,bool): raise ValueError('enabled must be true or false')
 if quiet is not None: quiet=_nt_quiet(quiet)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  r=c.execute('SELECT * FROM notify_targets WHERE id=?',(id,)).fetchone()
  if not r: raise ValueError('No such alert destination')
  if name is not None: c.execute('UPDATE notify_targets SET name=? WHERE id=?',(_nt_name(name,r['name']),id))
  if events is not None: c.execute('UPDATE notify_targets SET events=? WHERE id=?',(json.dumps(_nt_events(events)),id))
  if quiet is not None:
   if quiet and r['kind'] not in NT_DEVICE_KINDS: raise ValueError('Quiet hours are for a phone or computer; a chat channel has its own')
   c.execute('UPDATE notify_targets SET quiet=? WHERE id=?',(quiet,id))
  if enabled is True: c.execute("UPDATE notify_targets SET enabled=1,failures=0,last_error='' WHERE id=?",(id,)); nr_again(c,id)   # 1.238.0: also Try again
  if enabled is False: c.execute('UPDATE notify_targets SET enabled=0,failures=0 WHERE id=?',(id,)); nr_forget(c,id)   # the owner's own pause is no failure
  r=c.execute('SELECT * FROM notify_targets WHERE id=?',(id,)).fetchone()
 _nt_forget()
 return _nt_view(r)
def notify_target_remove(id):
 """Admin (portal): remove an alert destination. A phone or computer removed here can be added again from its own browser."""
 with connect() as c:
  if not c.execute('DELETE FROM notify_targets WHERE id=?',(id,)).rowcount: raise ValueError('No such alert destination')
  nr_forget(c,id)
 _nt_forget()
 from hubstore.notify_desktop import nd_forget
 nd_forget(id)   # 1.111.0: a desktop app's kept alerts
 return {'removed':id}
