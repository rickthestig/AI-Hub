"""Chat actions (hub 1.59.0; docs/chat-and-webhooks.md): see what waits, say yes or no, send a quick task and get the daily digest from Slack
or Microsoft Teams. Off until the owner turns an app on in Settings, Integrations, Chat actions.

Slack: a Slack app of the owner's own with a slash command (/aihub) and interactivity, both pointing at https://<hub>/ai/chat/slack. Slack
signs every request with the app's signing secret (X-Slack-Signature: v0=HMAC-SHA256 of "v0:<timestamp>:<body>"); the hub refuses one that is
unsigned, badly signed, older than CHAT_WINDOW seconds or seen before. Answers are ephemeral: only the person who typed the command sees them.
Teams: an outgoing webhook in a team (the team's Manage team, Apps, Create an outgoing webhook) pointing at https://<hub>/ai/chat/teams. Teams
signs each message with the webhook's security token (Authorization: HMAC <base64 HMAC-SHA256 of the body>); the hub also refuses one older
than CHAT_WINDOW or seen before. Teams shows answers in the channel, and has no buttons that come back, so Teams users type the commands.

Who acts: a chat account does nothing but help and link until it is linked to a hub account. The person makes a link code in the portal (the
hub account and hub admins in Settings, Integrations; people on their own page, when the owner lets them), at a fresh sign-in, and types
"link <code>" in chat within CODE_MINUTES. The code is shown only in the portal and works once, so a chat account is linked only to the hub
account of the person who made the code. From then on each command acts as that account, with its rights as they are now:
 - the hub account (on a one-person hub, the only one): everything the owner allows chat to do (actions);
 - a hub admin (hubstore/admins.py): what waits and yes or no for every item if the role may (owners and security admins), the digest if the
   role reads the audit trail (also auditors), and quick tasks through their own portal key;
 - another person, only on a hub for more than one person and only what the owner lets people do from chat (people_may): what waits for them
   and their yes in projects they maintain (when maintainers decide, Settings, Approvals), and quick tasks through their own portal key, under
   every rule that key meets (access, guardrails and the stop switch, rates, secret checks). A disabled person or a paused key does nothing.
Which kinds of item chat may decide (approve_kinds) is the owner's choice; a computer's sign-in never. A deploy is approved only for the
revision named (the buttons carry it).

Every link (also a refused code), unlink, decision and quick task from chat is written to the audit trail: chat_link (a sign-in entry),
chat_unlink, chat_approve, chat_decline and chat_task, via slack or teams, with the key of the account it acted as ('web' for the hub account,
the person's portal key) and key_label "Slack: <chat name>". A refused signature is a refused sign-in entry, chat_signature (hubweb/chat_web.py).
Event webhooks (hubstore/webhooks.py) send them on. A new link also raises the 'keys' alert, like a newly connected app.

Daily digest: once a day at the owner's time, a short summary of the last 24 hours goes to every alert destination that chose the event
'digest' (Settings, Alerts), such as a Slack or Teams channel; "digest" in chat gives it now (hub admins only: it counts the whole hub).

The signing secrets are sealed (hubstore/sealed.py). New tables only (chat_links, chat_link_codes, chat_seen); the settings are the meta row
chat_actions."""
import base64, binascii, datetime, hashlib, hmac, html, json, re, secrets, threading, time, urllib.error, urllib.parse, urllib.request
from hubstore.access import authorize
from hubstore.admins import ROLE_LABELS, _role, admin_may
from hubstore.approvals import _approve, _decline, approvals_inbox, approvals_mine
from hubstore.audit_trail import audit_trail_record
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.guardrails import count_call, key_own_pause, key_turned_away, stopped_now
from hubstore.identity import hub_name
from hubstore.notify_send import NT_HINTS, notify_event
from hubstore.policy import Forbidden
from hubstore.prompt_handoffs import PROMPT_MAX, prompt_handoff_create
from hubstore.redact import redact
from hubstore.routines import _zone
from hubstore.sealed import SealError, seal, sealed_ok, unseal
from hubstore.teamwork import hub_mode
from hubstore.users import _key_turned_away

CHAT_APPS={'slack':'Slack','teams':'Teams'}
CHAT_ACTIONS={'waiting':'see what waits for a yes','approve':'approve or decline what waits','tasks':'send a quick task','digest':'get the daily digest'}
CHAT_KINDS={'deploy':'Deploys to a home computer','skill':'Skill versions','memory':'Hub-wide memory changes',
 'removal':'Removals (a yes lets that agent remove files and restore revisions in the project for an hour)','update':'Hub updates',
 'git':'Git pull requests and push offers (a yes merges it or sends it to Git)'}
CHAT_PEOPLE=('waiting','approve','tasks')   # what the owner may let people (not hub admins) do from chat on a hub for more than one person
CHAT_WINDOW=300                  # seconds a signed request stays good (Slack's own advice)
CODE_MINUTES=10; CODE_ALPHABET='ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
LINKS_PER_ACCOUNT=10
WRONG_PER_USER=5; WRONG_ALL=30; WRONG_WINDOW=600   # wrong link codes: per chat account, and from everyone, in ten minutes
LIST_MAX=10
TEAMS_NAME_MAX=40
SLACK_SECRET_RE=re.compile(r'[A-Za-z0-9]{16,128}')
TZ_RE=re.compile(r'[A-Za-z][A-Za-z0-9_+./-]{0,63}')
_WRONG={}; _WRONG_LOCK=threading.Lock()
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS chat_links(id TEXT PRIMARY KEY,app TEXT NOT NULL,workspace TEXT NOT NULL,chat_user TEXT NOT NULL,chat_name TEXT NOT NULL,
  account TEXT NOT NULL,created REAL NOT NULL,last_used REAL,UNIQUE(app,workspace,chat_user));
 CREATE TABLE IF NOT EXISTS chat_link_codes(hash TEXT PRIMARY KEY,account TEXT NOT NULL,name TEXT NOT NULL,app TEXT NOT NULL,expires REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS chat_seen(id TEXT PRIMARY KEY,at REAL NOT NULL);
 ''')

class ChatRefused(Exception):
 """A chat request the hub turns away: why (for the audit trail) and the HTTP status."""
 def __init__(self,why,status=401): super().__init__(why); self.why=why; self.status=status

# ---- settings --------------------------------------------------------------------------------------------------------------------------
def _defaults():
 return dict(slack=dict(on=False,secret='',seen=None),teams=dict(on=False,secret='',seen=None,name='AI Hub'),actions=list(CHAT_ACTIONS),
  approve_kinds=['deploy','skill','memory'],link_by='owner',people_may=['waiting','approve'],
  digest=dict(on=False,hour=9,minute=0,tz='UTC',utc_offset=None,last=0))
def _chat_conf(c):
 conf=_defaults()
 r=c.execute("SELECT value FROM meta WHERE key='chat_actions'").fetchone()
 try: saved=json.loads(r[0]) if r else {}
 except ValueError: saved={}
 if isinstance(saved,dict):
  for k,v in saved.items():
   if k in conf and isinstance(conf[k],dict) and isinstance(v,dict): conf[k].update({a:b for a,b in v.items() if a in conf[k]})
   elif k in conf and isinstance(v,type(conf[k])): conf[k]=v
 return conf
def _chat_conf_set(c,conf): c.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('chat_actions',?)",(json.dumps(conf,sort_keys=True),))
def _open(conf,app):
 try: return unseal(conf[app]['secret'],f'chat-{app}')
 except SealError: return ''
def _multi(c): return hub_mode(c)=='multi'
def _account_name(c,account):
 if account=='owner': return 'the hub account'
 r=c.execute('SELECT name FROM users WHERE id=?',(account[5:],)).fetchone()
 return r[0] if r else 'a removed person'
def _link_view(c,r):
 return dict(id=r['id'],app=r['app'],app_name=CHAT_APPS.get(r['app'],r['app']),workspace=r['workspace'],chat_name=r['chat_name'],
  account='owner' if r['account']=='owner' else 'person',user=r['account'][5:] if r['account'].startswith('user:') else '',
  name=_account_name(c,r['account']),created=r['created'],last_used=r['last_used'])
def chat_settings():
 """Admin (portal): chat actions in Slack and Teams: whether each app is on and has a signing secret that opens (never the secret), when it
 last sent a good request, what chat may do (actions), which kinds of item it may decide (approve_kinds), on a hub for more than one person who
 may link a chat account (link_by: owner, only the hub account and hub admins; people, also people from their own page) and what people may do
 (people_may), the daily digest (on, time and zone; it goes to alert destinations that chose 'digest'), and how many chat accounts are linked."""
 with connect() as c:
  conf=_chat_conf(c); multi=_multi(c)
  links=c.execute('SELECT count(*) FROM chat_links').fetchone()[0]
 apps={}
 for app in CHAT_APPS:
  a=conf[app]
  apps[app]=dict(on=a['on'],secret_set=bool(a['secret']),secret_ok=sealed_ok(a['secret'],f'chat-{app}') if a['secret'] else False,seen=a['seen'],path=f'chat/{app}',
   **({'name':a['name']} if app=='teams' else {}))
 d={k:conf['digest'][k] for k in ('on','hour','minute','tz','utc_offset')}
 d['next']=_digest_due(conf['digest'],time.time(),after=True)
 return dict(apps=apps,actions=conf['actions'],approve_kinds=conf['approve_kinds'],link_by=conf['link_by'],people_may=conf['people_may'],digest=d,
  multi=multi,links=links,choices=dict(actions=CHAT_ACTIONS,approve_kinds=CHAT_KINDS,people_may={k:CHAT_ACTIONS[k] for k in CHAT_PEOPLE}),window=CHAT_WINDOW)
def _subset(v,allowed,name):
 if not isinstance(v,list) or any(not isinstance(x,str) for x in v): raise ValueError(f'{name}: a list of '+', '.join(allowed))
 bad=[x for x in v if x not in allowed]
 if bad: raise ValueError(f'{name}: unknown '+', '.join(sorted(bad)[:3])+' (choose from '+', '.join(allowed)+')')
 return [x for x in allowed if x in v]
def _bool(v,name):
 if not isinstance(v,bool): raise ValueError(f'{name} must be true or false')
 return v
def _int(v,name,low,high):
 if isinstance(v,bool) or not isinstance(v,int) or not low<=v<=high: raise ValueError(f'{name}: a whole number from {low} to {high}')
 return v
def chat_settings_set(slack_on: bool | None=None,slack_secret: str | None=None,teams_on: bool | None=None,teams_secret: str | None=None,teams_name: str | None=None,
                      actions: list | None=None,approve_kinds: list | None=None,link_by: str | None=None,people_may: list | None=None,
                      digest_on: bool | None=None,digest_hour: int | None=None,digest_minute: int | None=None,digest_tz: str | None=None,digest_utc_offset: int | None=None):
 """Admin (portal), fresh sign-in: change chat actions. Leave out what stays. slack_secret: the Slack app's signing secret (Basic Information,
 App Credentials); teams_secret: the security token Teams showed when the outgoing webhook was made; teams_name: the webhook's name, as people
 type it after @. An empty secret removes it and turns that app off. An app turns on only with a secret that opens. actions: of waiting,
 approve, tasks, digest. approve_kinds: of deploy, skill, memory, removal, update (a computer's sign-in never). link_by (owner or people) and
 people_may (of waiting, approve, tasks): a hub for more than one person. digest_*: the daily digest's time (hour 0-23, minute 0-59), its zone
 (an IANA name such as America/Chicago; utc_offset in minutes, from the browser, for a hub without time zone data)."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); conf=_chat_conf(c)
  for app,secret in (('slack',slack_secret),('teams',teams_secret)):
   if secret is None: continue
   if not isinstance(secret,str): raise ValueError(f'{app}_secret must be text')
   secret=secret.strip()
   if not secret: conf[app]['secret']=''; conf[app]['on']=False; continue
   if app=='slack' and not SLACK_SECRET_RE.fullmatch(secret): raise ValueError('slack_secret: the signing secret from your Slack app (Basic Information, App Credentials, Signing Secret): letters and digits')
   if app=='teams':
    try: raw=base64.b64decode(secret,validate=True)
    except (binascii.Error,ValueError): raw=b''
    if len(raw)<16: raise ValueError('teams_secret: the security token Teams showed when you made the outgoing webhook (base64 text)')
   conf[app]['secret']=seal(secret,f'chat-{app}')
  for app,on in (('slack',slack_on),('teams',teams_on)):
   if on is None: continue
   if _bool(on,f'{app}_on') and not _open(conf,app): raise ValueError(f'Enter the {CHAT_APPS[app]} '+('signing secret' if app=='slack' else 'security token')+' first')
   conf[app]['on']=on
  if teams_name is not None:
   name=' '.join(teams_name.split()) if isinstance(teams_name,str) else ''
   if not name or len(name)>TEAMS_NAME_MAX or '<' in name or '>' in name: raise ValueError(f'teams_name: the outgoing webhook\'s name, up to {TEAMS_NAME_MAX} characters')
   conf['teams']['name']=name
  if actions is not None: conf['actions']=_subset(actions,list(CHAT_ACTIONS),'actions')
  if approve_kinds is not None: conf['approve_kinds']=_subset(approve_kinds,list(CHAT_KINDS),'approve_kinds')
  if link_by is not None:
   if link_by not in ('owner','people'): raise ValueError('link_by: owner (the hub account and hub admins) or people (also people, from their own page)')
   conf['link_by']=link_by
  if people_may is not None: conf['people_may']=_subset(people_may,list(CHAT_PEOPLE),'people_may')
  d=dict(conf['digest']); changed=False
  if digest_on is not None: d['on']=_bool(digest_on,'digest_on'); changed=True
  if digest_hour is not None: d['hour']=_int(digest_hour,'digest_hour',0,23); changed=True
  if digest_minute is not None: d['minute']=_int(digest_minute,'digest_minute',0,59); changed=True
  if digest_tz is not None:
   if not isinstance(digest_tz,str) or not TZ_RE.fullmatch(digest_tz): raise ValueError('digest_tz: a time zone name such as Europe/Berlin or America/New_York, or UTC')
   d['tz']=digest_tz; changed=True
  if digest_utc_offset is not None: d['utc_offset']=_int(digest_utc_offset,'digest_utc_offset',-840,840); changed=True
  if changed: d['last']=time.time()   # a new time starts tomorrow (or later today), never at once
  conf['digest']=d
  _chat_conf_set(c,conf)
 return chat_settings()

# ---- linking ---------------------------------------------------------------------------------------------------------------------------
def _code_new(): return ''.join(secrets.choice(CODE_ALPHABET) for _ in range(5))+'-'+''.join(secrets.choice(CODE_ALPHABET) for _ in range(5))
def _code_norm(text):
 t=re.sub(r'[\s-]','',str(text or '')).upper()
 return t[:5]+'-'+t[5:] if len(t)==10 and all(ch in CODE_ALPHABET for ch in t) else ''
def _code_hash(code): return hashlib.sha256(('aihub-chat-link:'+code).encode()).hexdigest()
def _code_make(account,name,app):
 if app not in ('',*CHAT_APPS): raise ValueError('app: slack, teams or empty for either')
 code=_code_new(); now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  conf=_chat_conf(c)
  if not any(conf[a]['on'] for a in CHAT_APPS): raise ValueError('Turn on Slack or Teams first (Settings, Integrations, Chat actions)')
  c.execute('DELETE FROM chat_link_codes WHERE expires<? OR account=?',(now,account))   # one code at a time for each account
  c.execute('INSERT INTO chat_link_codes(hash,account,name,app,expires) VALUES(?,?,?,?,?)',(_code_hash(code),account,_cut(name,120),app,now+CODE_MINUTES*60))
  teams=conf['teams']['name']
 apps=[a for a in CHAT_APPS if (not app or a==app) and conf[a]['on']]
 typed={'slack':f'/aihub link {code}','teams':f'@{teams} link {code}'}
 return dict(code=code,expires_in=CODE_MINUTES*60,type_in={a:typed[a] for a in apps},
  note='Type it in a direct message or a private channel: in Teams, everyone in the channel sees what you type. It works once, for '+f'{CODE_MINUTES} minutes.')
def chat_link_code(app: str='',_actor=None):
 """Admin (portal), fresh sign-in: a one-time code that links your own Slack or Teams account (app; empty for either) to the account you are
 signed in with here: the hub account, or a hub admin's own. Type "link <code>" in chat within ten minutes. Only you see the code."""
 if _actor: return _code_make('user:'+_actor['user'],_actor.get('name') or 'A hub admin',app)
 return _code_make('owner','the hub account',app)
def chat_links_list():
 """Admin (portal): every linked chat account (app, workspace, chat name, the hub account or person it acts as, when it was last used)."""
 with connect() as c: return dict(links=[_link_view(c,r) for r in c.execute('SELECT * FROM chat_links ORDER BY created')])
def chat_link_remove(id: str):
 """Admin (portal): unlink one chat account; it can do nothing more until linked again."""
 with connect() as c:
  r=c.execute('SELECT * FROM chat_links WHERE id=?',(id,)).fetchone() if isinstance(id,str) else None
  if not r: raise ValueError('No such chat link')
  c.execute('DELETE FROM chat_links WHERE id=?',(id,))
 return dict(removed=id)
def _me_user(c,key):
 r=c.execute('SELECT u.id,u.name,u.disabled FROM token_users t JOIN users u ON u.id=t.user WHERE t.token=?',(key,)).fetchone() if key and key!='web' else None
 if not r: raise Forbidden('This page is for a person signed in with team sign-in')
 return r
def me_chat_links(key):
 """A person's own linked chat accounts, and whether they may link one (the owner's choice, Settings, Integrations)."""
 with connect() as c:
  u=_me_user(c,key); conf=_chat_conf(c)
  rows=[_link_view(c,r) for r in c.execute('SELECT * FROM chat_links WHERE account=? ORDER BY created',('user:'+u['id'],))]
  role=_role(c,u['id']); on=[a for a in CHAT_APPS if conf[a]['on']]
  allowed=bool(on) and _multi(c) and (conf['link_by']=='people' or bool(role))
 why='' if allowed else ('Chat actions are off on this hub' if not on else 'The hub\'s owner links chat accounts on this hub')
 may=[a for a in conf['actions'] if a in conf['people_may'] or role]
 return dict(allowed=allowed,why=why,links=rows,apps=on,may=may,teams_name=conf['teams']['name'])
def me_chat_link_code(key,app=''):
 """Fresh sign-in: a one-time code that links your own Slack or Teams account to you here (see me_chat_links)."""
 mine=me_chat_links(key)
 if not mine['allowed']: raise Forbidden(mine['why'])
 with connect() as c: u=_me_user(c,key)
 return _code_make('user:'+u['id'],u['name'],app)
def me_chat_link_remove(key,id):
 """Unlink one of your own chat accounts."""
 with connect() as c:
  u=_me_user(c,key)
  if not isinstance(id,str) or not c.execute('DELETE FROM chat_links WHERE id=? AND account=?',(id,'user:'+u['id'])).rowcount: raise ValueError('No such chat link of yours')
 return dict(removed=id)

# ---- checking a request ----------------------------------------------------------------------------------------------------------------
def _seen(c,key,now):
 c.execute('DELETE FROM chat_seen WHERE at<?',(now-2*CHAT_WINDOW,))
 if c.execute('SELECT 1 FROM chat_seen WHERE id=?',(key,)).fetchone(): return True
 c.execute('INSERT INTO chat_seen(id,at) VALUES(?,?)',(key,now)); return False
def _accepted(app,replay_key,now):
 """Record a good request: False when it was seen before (a replay, or a retry of one already answered)."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if _seen(c,f'{app}:{replay_key}',now): return False
  conf=_chat_conf(c); conf[app]['seen']=now; _chat_conf_set(c,conf)
 return True
def _secret_for(app):
 with connect() as c: conf=_chat_conf(c)
 if not conf[app]['on']: return None
 secret=_open(conf,app)
 if not secret: raise ChatRefused(f'{CHAT_APPS[app]} is on but its secret does not open (the web token changed?): enter it again in Settings, Integrations',503)
 return secret
def chat_slack_verify(raw,timestamp,signature,now=None):
 """Check one request from Slack (the raw body and its X-Slack-Request-Timestamp and X-Slack-Signature) and read it. None when Slack is off;
 ChatRefused when the signature, the time or the body is wrong. A request seen before comes back as kind 'repeat'."""
 now=time.time() if now is None else now
 secret=_secret_for('slack')
 if secret is None: return None
 if not isinstance(timestamp,str) or not timestamp.isdigit() or abs(now-int(timestamp))>CHAT_WINDOW: raise ChatRefused('Slack request without a timestamp, or older than five minutes')
 want='v0='+hmac.new(secret.encode(),b'v0:'+timestamp.encode()+b':'+raw,hashlib.sha256).hexdigest()
 if not isinstance(signature,str) or not hmac.compare_digest(want.encode(),signature.encode('utf-8','replace')): raise ChatRefused('Slack request whose signature does not match the signing secret')
 try: form=urllib.parse.parse_qs(raw.decode('utf-8'),keep_blank_values=True)
 except UnicodeDecodeError: raise ChatRefused('Slack request that is not text',400) from None
 one=lambda k:(form.get(k) or [''])[0]
 if not _accepted('slack',hashlib.sha256(signature.encode()).hexdigest(),now): return dict(kind='repeat',app='slack')
 if one('payload'):
  try: p=json.loads(one('payload'))
  except ValueError: raise ChatRefused('Slack payload that is not JSON',400) from None
  if not isinstance(p,dict) or p.get('type')!='block_actions': return dict(kind='other',app='slack')
  user=p.get('user') if isinstance(p.get('user'),dict) else {}; team=p.get('team') if isinstance(p.get('team'),dict) else {}
  acts=p.get('actions') if isinstance(p.get('actions'),list) else []
  a=acts[0] if acts and isinstance(acts[0],dict) else {}
  return dict(kind='action',app='slack',workspace=str(team.get('id') or user.get('team_id') or ''),chat_user=str(user.get('id') or ''),
   chat_name=str(user.get('name') or user.get('username') or ''),action=str(a.get('action_id') or ''),value=str(a.get('value') or ''),response_url=str(p.get('response_url') or ''))
 return dict(kind='command',app='slack',workspace=one('team_id'),chat_user=one('user_id'),chat_name=one('user_name'),command=one('command') or '/aihub',
  text=html.unescape(one('text')))   # Slack sends & < > as entities
_TEAMS_TIME=re.compile(r'(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d):(\d\d)(?:\.\d+)?(Z|[+-]\d\d:\d\d)?$')
def _teams_time(text):
 m=_TEAMS_TIME.match(text or '') if isinstance(text,str) else None
 if not m: return None
 y,mo,d,h,mi,s,z=m.groups()
 tz=datetime.timezone.utc if z in (None,'Z') else datetime.timezone((1 if z[0]=='+' else -1)*datetime.timedelta(hours=int(z[1:3]),minutes=int(z[4:6])))
 try: return datetime.datetime(int(y),int(mo),int(d),int(h),int(mi),int(s),tzinfo=tz).timestamp()
 except ValueError: return None
def _teams_text(text):
 text=re.sub(r'<at>.*?</at>',' ',str(text or ''),flags=re.S)
 text=html.unescape(re.sub(r'<[^>]*>',' ',text)).replace('\xa0',' ')
 return ' '.join(text.split())
def chat_teams_verify(raw,authorization,now=None):
 """Check one message from a Teams outgoing webhook (the raw body and its Authorization header) and read it. None when Teams is off;
 ChatRefused when the signature, the time or the body is wrong. A message seen before comes back as kind 'repeat'."""
 now=time.time() if now is None else now
 secret=_secret_for('teams')
 if secret is None: return None
 try: key=base64.b64decode(secret,validate=True)
 except (binascii.Error,ValueError): raise ChatRefused('The Teams security token is not base64: enter it again in Settings, Integrations',503) from None
 auth=authorization if isinstance(authorization,str) else ''
 if auth[:5].upper()!='HMAC ': raise ChatRefused('Teams request without an HMAC signature')
 want=base64.b64encode(hmac.new(key,raw,hashlib.sha256).digest())
 if not hmac.compare_digest(want,auth[5:].strip().encode('utf-8','replace')): raise ChatRefused('Teams request whose signature does not match the security token')
 try: a=json.loads(raw.decode('utf-8'))
 except (UnicodeDecodeError,ValueError): raise ChatRefused('Teams request that is not JSON',400) from None
 if not isinstance(a,dict): raise ChatRefused('Teams request that is not a message',400)
 at=_teams_time(a.get('timestamp'))
 if at is None or abs(now-at)>CHAT_WINDOW: raise ChatRefused('Teams message without a time, or older than five minutes')
 if not _accepted('teams',str(a.get('id') or hashlib.sha256(raw).hexdigest())[:200],now): return dict(kind='repeat',app='teams')
 frm=a.get('from') if isinstance(a.get('from'),dict) else {}
 conv=a.get('conversation') if isinstance(a.get('conversation'),dict) else {}
 data=a.get('channelData') if isinstance(a.get('channelData'),dict) else {}
 tenant=conv.get('tenantId') or ''
 if not tenant and isinstance(data.get('tenant'),dict): tenant=data['tenant'].get('id') or ''
 return dict(kind='command',app='teams',workspace=str(tenant or ''),chat_user=str(frm.get('aadObjectId') or frm.get('id') or ''),chat_name=str(frm.get('name') or ''),
  text=_teams_text(a.get('text')))

# ---- who is asking ---------------------------------------------------------------------------------------------------------------------
def _portal_key_of(c,user):
 r=c.execute("SELECT t.id FROM tokens t JOIN token_users u ON u.token=t.id WHERE u.user=? AND t.id LIKE 'ps\\_%' ESCAPE '\\'",(user,)).fetchone()
 return r[0] if r else ''
def _label(req): return _cut(f"{CHAT_APPS[req['app']]}: {req.get('chat_name') or req.get('chat_user') or 'someone'}",120)
def _who(req):
 """The hub account a chat account acts as, with its rights now: a dict, None (not linked) or text saying why it may do nothing."""
 with connect() as c:
  r=c.execute('SELECT * FROM chat_links WHERE app=? AND workspace=? AND chat_user=?',(req['app'],req['workspace'],req['chat_user'])).fetchone()
  if not r: return None
  c.execute('UPDATE chat_links SET last_used=? WHERE id=?',(time.time(),r['id']))
  if r['account']=='owner': return dict(link=r['id'],owner=True,key='web',name='the hub account',role='owner',user='',admin=True)
  user=r['account'][5:]
  if not _multi(c): return 'This chat account is linked to a person, and this hub is now a one-person hub: only the hub account\'s link works here.'
  p=c.execute('SELECT id,name,disabled FROM users WHERE id=?',(user,)).fetchone()
  if not p: return 'This chat account was linked to a person who is no longer on this hub.'
  if p['disabled']: return f"{p['name']} is disabled on this hub, so nothing can be done from here."
  key=_portal_key_of(c,user)
  if not key: return 'Sign in to the hub\'s portal once first.'
  role=_role(c,user)
  why=key_own_pause(c,key) if role else (_key_turned_away(c,key) or key_turned_away(c,key))
  if why: return why
  return dict(link=r['id'],owner=False,key=key,name=p['name'],role=role,user=user,admin=bool(role))
def _admin_scope(who,op): return who['owner'] or bool(who['role'] and admin_may(who['role'],op))
def _may(who,conf,action):
 """'' when this account may do this from chat now, else why not."""
 if action not in conf['actions']: return f"The hub's owner has not allowed people to {CHAT_ACTIONS[action]} from chat."
 if who['owner']: return ''
 if action=='digest': return '' if _admin_scope(who,'audit_trail_list') else 'The digest counts the whole hub, so it is for hub admins who read the audit trail.'
 if action=='waiting' and _admin_scope(who,'approvals_inbox'): return ''
 if action=='approve' and _admin_scope(who,'approval_approve'): return ''
 if action=='tasks' and who['role']=='owner': return ''
 if action not in conf['people_may']: return f"The hub's owner has not allowed people to {CHAT_ACTIONS[action]} from chat."
 return ''
def _by(who,app):
 if who['owner']: return f'You ({CHAT_APPS[app]})'
 if _admin_scope(who,'approval_approve'): return _cut(f"{who['name']} ({ROLE_LABELS.get(who['role'],'admin').lower()}) via {CHAT_APPS[app]}",120)
 return _cut(f"{who['name']} (maintainer) via {CHAT_APPS[app]}",120)
def _record(op,outcome,req,who,address,target='',project='',detail=None,kind='change'):
 key=who['key'] if isinstance(who,dict) else ''
 try: audit_trail_record(op,outcome,kind,key=key,target=_cut(str(target),200),project=project or '',address=address or '',via=req['app'],detail=detail,key_label=_label(req))
 except Exception: pass   # recording never stops an answer

# ---- what chat can do ------------------------------------------------------------------------------------------------------------------
def _reply(text,items=None,title=''): return dict(text=text,items=items,title=title)
def _prefix(req):
 if req['app']=='slack': return (req.get('command') or '/aihub')+' '
 with connect() as c: return '@'+_chat_conf(c)['teams']['name']+' '
def _mine(who):
 """The ids of what waits for this person's yes as a project's maintainer, or None while they may decide nothing that way (also an admin
 whose role decides nothing, such as an auditor)."""
 try: m=approvals_mine(who['key'])
 except Exception: return None
 return {i['id'] for i in m['waiting']} if m.get('allowed') else None
def _help(req,who,conf):
 p=_prefix(req); app=CHAT_APPS[req['app']]
 if who is None:
  return (f"This {app} account is not linked to the hub yet. Make a link code in the hub's portal (Settings, Integrations, Chat actions; or "
          f"Chat accounts on your own page), then type {p}link <code> here. Commands: help, link <code>.")
 if isinstance(who,str): return who
 lines=[f"You act as {who['name']} here. Commands:"]
 decide=_admin_scope(who,'approval_approve'); mine=_mine(who) if not decide else None
 if (decide or _admin_scope(who,'approvals_inbox') or mine) and not _may(who,conf,'waiting'): lines.append(f'{p}waiting: what waits for a yes')
 if (decide or mine) and not _may(who,conf,'approve'): lines+= [f'{p}approve <id> [revision]: say yes (a deploy needs the revision you reviewed)',f'{p}decline <id>: say no']
 if not _may(who,conf,'tasks'): lines.append(f'{p}task <computer, auto or anyone> <what to do>: send a quick task')
 if not _may(who,conf,'digest'): lines.append(f'{p}digest: the last 24 hours')
 lines.append(f'{p}unlink: unlink this {app} account')
 return '\n'.join(lines)
def _item_line(i):
 bits=[str(i.get('kind') or '')]
 if i.get('project_name') or i.get('project'): bits.append(str(i.get('project_name') or i.get('project')))
 if i.get('revision'): bits.append(f"revision {i['revision']}")
 text=' · '.join(b for b in bits if b)+': '+_cut(redact(' '.join(str(i.get('what') or '').split())),160)
 if i.get('asked_by'): text+=f" (asked by {_cut(str(i['asked_by']),60)})"
 return text
def _waiting(req,who,conf):
 """What waits for a yes, and (1.262.0) how many tasks of their own are due: a number, since a channel may be reading."""
 out=_waiting_yes(req,who,conf)
 if _may(who,conf,'waiting'): return out
 from hubstore.people_tasks import people_due_count
 with connect() as c: n,late=people_due_count(c,time.time(),'' if who['owner'] else who['user'])
 if n: out['text']+=f" {_plural(n,'task','tasks')} for you {'is' if n==1 else 'are'} due"+(f' ({late} late)' if late else '')+': open the hub to read '+('it.' if n==1 else 'them.')
 return out
def _waiting_yes(req,who,conf):
 why=_may(who,conf,'waiting')
 if why: return _reply(why)
 decide=_admin_scope(who,'approval_approve')
 if _admin_scope(who,'approvals_inbox'): items=approvals_inbox()['waiting']; ours=None if decide else (_mine(who) or set())   # an auditor sees all, decides only their own
 else:
  mine=approvals_mine(who['key'])
  if not mine['allowed']: return _reply(mine['why'])
  items=mine['waiting']; ours=None
 items=[i for i in items if i.get('kind')!='signin']
 if not items: return _reply('Nothing waits for your yes.')
 may=not _may(who,conf,'approve') and (ours is None or bool(ours))
 shown=[dict(id=i['id'],line=_item_line(i),revision=i.get('revision') or 0,decide=may and i.get('kind') in conf['approve_kinds'] and (ours is None or i['id'] in ours)) for i in items[:LIST_MAX]]
 more=f' The first {LIST_MAX} are shown.' if len(items)>LIST_MAX else ''
 p=_prefix(req); n=len(items)
 return _reply(f"{n} {'item waits' if n==1 else 'items wait'} for a yes.{more}"+(f' Decide with {p}approve <id> [revision] or {p}decline <id>; the rest in the portal.' if may else ' Decide them in the portal.'),items=shown)
def _decide(req,who,conf,decision,rest,address):
 why=_may(who,conf,'approve')
 if why: return _reply(why)
 parts=rest.split()
 if not parts: return _reply(f"Name the item: {_prefix(req)}{decision} <id>{' [revision]' if decision=='approve' else ''} (see {_prefix(req)}waiting)")
 id=parts[0]; revision=0
 if len(parts)>1:
  if not parts[1].isdigit() or len(parts[1])>9: return _reply('The revision is a number, such as 305')
  revision=int(parts[1])
 kind=id.split(':',1)[0] if ':' in id else ''
 if kind not in CHAT_KINDS: return _reply('Name an item from the waiting list (its id, such as deploy:…)'+(', not a computer\'s sign-in: that is approved with the code its screen shows' if kind=='signin' else ''))
 if kind not in conf['approve_kinds']: return _reply(f"{CHAT_KINDS[kind]} are decided in the portal: the hub's owner has not allowed them from chat.")
 if decision=='approve' and kind=='deploy' and not revision: return _reply(f'Name the revision you reviewed: {_prefix(req)}approve {id} <revision> (the waiting list shows it).')
 op='chat_approve' if decision=='approve' else 'chat_decline'; by=_by(who,req['app'])
 try:
  if _admin_scope(who,'approval_approve'):
   actor=None if who['owner'] else dict(user=who['user'],name=who['name'],role=who['role'],key=who['key'])
   done=_approve(id,revision,by,actor) if decision=='approve' else _decline(id,by,actor)
  else:
   mine=approvals_mine(who['key'])
   if not mine['allowed']: raise Forbidden(mine['why'])
   if not any(i['id']==id for i in mine['waiting']): raise ValueError('No such request waiting for your yes: it may have been decided already, or it is not yours to decide')
   done=_approve(id,revision,by) if decision=='approve' else _decline(id,by)
 except (ValueError,Forbidden) as e:
  _record(op,'refused',req,who,address,id,'',dict(id=id,kind=kind,decision=decision,revision=revision or None,why=_cut(str(e),200)))
  return _reply(str(e))
 _record(op,'ok',req,who,address,id,done.get('project') or '',dict(id=id,kind=kind,decision=done.get('decision'),revision=revision or None))
 what=_cut(redact(' '.join(str(done.get('what') or '').split())),160)
 return _reply(('Approved' if decision=='approve' else 'Declined')+f": {what or id}"+(f' (revision {revision})' if revision else '')+'.')
def _task(req,who,conf,rest,address):
 why=_may(who,conf,'tasks')
 if why: return _reply(why)
 parts=rest.split(None,1)
 if len(parts)<2 or not parts[1].strip(): return _reply(f'Write {_prefix(req)}task <computer, auto or anyone> <what to do>.')
 to,prompt=parts[0],parts[1].strip()
 if len(prompt)>PROMPT_MAX: return _reply(f'A quick task is at most {PROMPT_MAX} characters.')
 to='' if to.lower() in ('anyone','any','-') else to
 try:
  if who['owner']: out=prompt_handoff_create('web',prompt,to)
  else:
   args=dict(prompt=prompt,to=to)
   authorize(who['key'],'prompt_handoff_create',args); count_call(who['key'],'prompt_handoff_create')
   out=prompt_handoff_create(who['key'],prompt,to)
 except (ValueError,Forbidden) as e:
  _record('chat_task','refused',req,who,address,to or 'anyone','',dict(to=to or 'anyone',why=_cut(str(e),200)))
  return _reply(str(e))
 _record('chat_task','ok',req,who,address,to or 'anyone','',dict(id=out.get('id'),to=to or 'anyone'))
 extra=' '+str(out.get('warning') or out.get('note') or '') if out.get('warning') or out.get('note') else ''
 where='the portal (Tasks)' if who['owner'] or who['role']=='owner' else 'the portal'
 return _reply(f"Sent quick task {out.get('id')} to {to or 'whichever computer takes it first'}. The answer shows in {where}; an alert says when it is done if your alerts include quick tasks.{extra}")
def _link(req,rest,address):
 code=_code_norm(rest); now=time.time(); who_key=(req['app'],req['workspace'],req['chat_user'])
 if not code: return _reply(f"Make a link code in the hub's portal, then type {_prefix(req)}link <code>.")
 with _WRONG_LOCK:
  for k in list(_WRONG):
   _WRONG[k]=[t for t in _WRONG[k] if t>now-WRONG_WINDOW]
   if not _WRONG[k]: del _WRONG[k]
  if len(_WRONG.get(who_key,()))>=WRONG_PER_USER or sum(len(v) for v in _WRONG.values())>=WRONG_ALL:
   return _reply('Too many wrong codes: wait ten minutes, then make a new code in the portal.')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  c.execute('DELETE FROM chat_link_codes WHERE expires<?',(now,))
  r=c.execute('SELECT * FROM chat_link_codes WHERE hash=?',(_code_hash(code),)).fetchone()
  why=''
  if not r or (r['app'] and r['app']!=req['app']): why='That code is wrong, used or older than ten minutes'
  else:
   account=r['account']
   if account.startswith('user:'):
    p=c.execute('SELECT name,disabled FROM users WHERE id=?',(account[5:],)).fetchone()
    if not p or p['disabled'] or not _multi(c): why='That code was made for a person who can no longer act here'
   if not why and c.execute('SELECT count(*) FROM chat_links WHERE account=? AND NOT (app=? AND workspace=? AND chat_user=?)',(account,*who_key)).fetchone()[0]>=LINKS_PER_ACCOUNT:
    why=f'That account already has {LINKS_PER_ACCOUNT} chat accounts linked: unlink one first'
  if why:
   if not r:
    with _WRONG_LOCK: _WRONG.setdefault(who_key,[]).append(now)
  else:
   c.execute('DELETE FROM chat_link_codes WHERE hash=?',(r['hash'],))
   c.execute('DELETE FROM chat_links WHERE app=? AND workspace=? AND chat_user=?',who_key)
   c.execute('INSERT INTO chat_links(id,app,workspace,chat_user,chat_name,account,created) VALUES(?,?,?,?,?,?,?)',
    ('cl_'+secrets.token_hex(6),*who_key,_cut(req.get('chat_name') or '',120),account,now))
   name=_account_name(c,account); key=_portal_key_of(c,account[5:]) if account.startswith('user:') else 'web'
 if why:
  _record('chat_link','refused',req,None,address,_label(req),'',dict(app=req['app'],why=why),kind='sign-in')
  return _reply(why+'.')
 _record('chat_link','ok',req,dict(key=key),address,_label(req),'',dict(app=req['app'],account='owner' if account=='owner' else 'person'),kind='sign-in')
 notify_event('keys',f"{CHAT_APPS[req['app']]} account linked",f"{req.get('chat_name') or 'A chat account'} now acts as {name} from {CHAT_APPS[req['app']]}. Unlink it in Settings, Integrations if that is not right.",
              people=[account[5:]] if account.startswith('user:') else (),open='#settings/integrations/chat')
 return _reply(f"Linked: you act as {name} here. Type {_prefix(req)}help to see what you may do, {_prefix(req)}unlink to undo.")
def _unlink(req,who,address):
 with connect() as c: c.execute('DELETE FROM chat_links WHERE id=?',(who['link'],))
 _record('chat_unlink','ok',req,who,address,_label(req),'',dict(app=req['app']))
 return _reply(f"Unlinked: this {CHAT_APPS[req['app']]} account no longer acts as {who['name']}.")
def chat_run(req,address=''):
 """Run one checked chat command (req from chat_slack_verify or chat_teams_verify): an answer {text, items, title}. Never raises for the
 caller's fault: what went wrong is the answer."""
 if req.get('kind')=='repeat': return _reply('That request was already answered.')
 words=str(req.get('text') or '').strip().split(None,1)
 cmd=words[0].lower() if words else 'help'; rest=words[1] if len(words)>1 else ''
 with connect() as c: conf=_chat_conf(c)
 if cmd=='link': return _link(req,rest,address)
 who=_who(req)
 if cmd in ('help','?','') or who is None or isinstance(who,str): return _reply(_help(req,who,conf))
 try:
  if cmd=='unlink': return _unlink(req,who,address)
  if cmd in ('waiting','list','inbox'): return _waiting(req,who,conf)
  if cmd in ('approve','yes'): return _decide(req,who,conf,'approve',rest,address)
  if cmd in ('decline','no'): return _decide(req,who,conf,'decline',rest,address)
  if cmd=='task': return _task(req,who,conf,rest,address)
  if cmd=='digest':
   why=_may(who,conf,'digest')
   if why: return _reply(why)
   title,body=chat_digest()[:2]
   return _reply(body,title=title)
 except Exception as e:   # a bug or a busy database: say so, never a trace
  return _reply('The hub could not do that just now'+(f': {e}' if isinstance(e,(ValueError,Forbidden)) else '')+'. Try again in a moment.')
 return _reply(f'Unknown command "{_cut(cmd,30)}". '+_help(req,who,conf))

# ---- answers in each app's shape -------------------------------------------------------------------------------------------------------
def _slack_esc(text): return str(text).replace('&','&amp;').replace('<','&lt;').replace('>','&gt;')
def _slack_body(answer,replace=None):
 text=(('*'+_slack_esc(answer['title'])+'*\n') if answer.get('title') else '')+_slack_esc(answer['text'])
 blocks=[{'type':'section','text':{'type':'mrkdwn','text':_cut(text,2900)}}]
 for n,i in enumerate(answer.get('items') or []):
  blocks.append({'type':'section','block_id':f'item{n}','text':{'type':'mrkdwn','text':_cut(_slack_esc(i['line'])+f"\n`{_slack_esc(i['id'])}`",2900)}})
  if i['decide']:
   value=f"{i['id']}|{i['revision'] or ''}"
   blocks.append({'type':'actions','block_id':f'act{n}','elements':[
    {'type':'button','action_id':'aihub_approve','text':{'type':'plain_text','text':'Approve'},'style':'primary','value':_cut(value,1900)},
    {'type':'button','action_id':'aihub_decline','text':{'type':'plain_text','text':'Decline'},'value':_cut(value,1900)}]})
 out={'response_type':'ephemeral','text':_cut(text,2900),'blocks':blocks}
 if replace is not None: out['replace_original']=replace
 return out
def chat_slack_answer(req,address=''):
 """(answer, follow): the JSON to answer Slack with now (None: an empty 200), and (response_url, JSON) to post afterwards for a button."""
 if req.get('kind')=='other': return None,None
 if req.get('kind')=='action':
  act=req.get('action'); id,_,rev=str(req.get('value') or '').partition('|')
  if act=='aihub_waiting': text='waiting'
  elif act in ('aihub_approve','aihub_decline'): text=('approve ' if act=='aihub_approve' else 'decline ')+id+(' '+rev if rev else '')
  else: return None,None
  answer=chat_run(dict(req,kind='command',text=text),address)
  url=req.get('response_url') or ''
  return None,((url,_slack_body(answer,replace=False)) if slack_response_url_ok(url) else None)
 return _slack_body(chat_run(req,address)),None
def chat_teams_answer(req,address=''):
 """The JSON a Teams outgoing webhook answers with (shown in the channel)."""
 answer=chat_run(req,address)
 lines=([f"**{answer['title']}**"] if answer.get('title') else [])+[answer['text']]
 for i in answer.get('items') or []: lines.append(f"- {i['line']} — {i['id']}"+(f" {i['revision']}" if i['revision'] and i['id'].startswith('deploy:') else ''))
 text='\n\n'.join(lines).replace('](','] (')
 return {'type':'message','text':_cut(text,20000)}
def slack_response_url_ok(url):
 """Whether a response_url is Slack's own (https://hooks.slack.com/actions/...): the only address a button's answer is posted to."""
 try: u=urllib.parse.urlsplit(url); port=u.port
 except ValueError: return False
 return u.scheme=='https' and u.hostname=='hooks.slack.com' and port in (None,443) and u.path.startswith('/actions/') and not u.username and not u.password and '@' not in u.netloc
class _NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*args,**kwargs): return None
_OPENER=urllib.request.build_opener(_NoRedirect)
def _chat_post(url,data,headers):
 """POST once and return the status (the tests replace this)."""
 request=urllib.request.Request(url,data=data,headers={**headers,'User-Agent':'AI-Hub-chat'},method='POST')
 try:
  with _OPENER.open(request,timeout=10) as response: return response.status
 except urllib.error.HTTPError as e: return e.code
def chat_slack_follow(url,body):
 """Post a button's answer to Slack's response_url. Never raises."""
 if not slack_response_url_ok(url): return False
 try: return 200<=_chat_post(url,json.dumps(body).encode(),{'Content-Type':'application/json'})<300
 except Exception: return False

# ---- the daily digest ------------------------------------------------------------------------------------------------------------------
def _plural(n,one,many=None): return f"{n} {one if n==1 else (many or one+'s')}"
def chat_digest(now=None):
 """(title, body, counts) for the last 24 hours: saves and the projects they were in, quick tasks and how they ended, decisions, refused
 sign-ins, broken locks, what waits for a yes now and whether the stop switch is on. Names and numbers only."""
 now=time.time() if now is None else now; since=now-86400
 saves=0; projects=set(); refused=0; broken=0
 with connect() as c:
  for r in c.execute("SELECT op,outcome,kind,project,detail FROM audit_trail WHERE at>=? AND (op IN ('checkpoint','patch_files','restore_revision','lock_break') OR kind='sign-in')",(since,)):
   if r['kind']=='sign-in':
    refused+=r['outcome']=='refused'; continue
   if r['outcome']!='ok': continue
   if r['op']=='lock_break': broken+=1; continue
   try: d=json.loads(r['detail']) if r['detail'] else {}
   except ValueError: d={}
   if isinstance(d,dict) and d.get('duplicate'): continue
   saves+=1
   if r['project']: projects.add(r['project'])
  tasks={r[0]:r[1] for r in c.execute('SELECT status,count(*) FROM prompt_handoffs WHERE created>=? GROUP BY status',(since,))}
  decided=c.execute('SELECT count(*) FROM approval_decisions WHERE at>=?',(since,)).fetchone()[0]
 try: waiting=len([i for i in approvals_inbox()['waiting'] if i.get('kind')!='signin'])
 except Exception: waiting=0
 from hubstore.people_tasks import people_due_count   # here, not at the top: people_tasks comes later (store.py MODULES)
 with connect() as c: people,people_late=people_due_count(c,now)   # 1.262.0: a number, never whose or what
 stop=stopped_now()
 sent=sum(tasks.values()); answered=tasks.get('answered',0); failed=sum(tasks.get(k,0) for k in ('failed','declined','expired')); open_=sum(tasks.get(k,0) for k in ('pending','claimed'))
 parts=[_plural(saves,'save')+(f" in {_plural(len(projects),'project')}" if saves else '')]
 if sent: parts.append(_plural(sent,'quick task')+' ('+', '.join(x for x in (f'{answered} answered' if answered else '',f'{failed} failed' if failed else '',f'{open_} still open' if open_ else '') if x)+')')
 if decided: parts.append(_plural(decided,'decision'))
 if refused: parts.append(_plural(refused,'refused sign-in'))
 if broken: parts.append(_plural(broken,'broken lock'))
 body='Last 24 hours: '+', '.join(parts)+'. '+(f"{_plural(waiting,'item waits','items wait')} for a yes." if waiting else 'Nothing waits for a yes.')
 if people: body+=f" {_plural(people,'task for a person is','tasks for people are')} due"+(f', {people_late} late.' if people_late else '.')
 if stop: body+=' The stop switch is on: agents are '+('paused' if stop.get('mode')=='pause' else 'read-only')+'.'
 counts=dict(saves=saves,projects=len(projects),tasks=sent,answered=answered,failed=failed,open=open_,decided=decided,refused_signins=refused,locks_broken=broken,waiting=waiting,people_due=people,people_late=people_late,stopped=bool(stop))
 return f'{hub_name()}: daily digest',body,counts
def _digest_due(d,now,after=False):
 """Today's digest time (or, with after, the next one from now) as a Unix time, in the digest's own zone."""
 zone=_zone(d.get('tz') or 'UTC',d.get('utc_offset'))[0]
 local=datetime.datetime.fromtimestamp(now,zone)
 for k in range(3):
  day=local.date()+datetime.timedelta(days=k)
  due=datetime.datetime(day.year,day.month,day.day,int(d.get('hour') or 0),int(d.get('minute') or 0),tzinfo=zone).timestamp()
  if not after or due>now: return due
 return None
def chat_digest_tick(now=None):
 """Background (hubweb/maintenance, every half minute): forget old replay marks and link codes, and send the daily digest once its time has
 come today. True when a digest was queued."""
 now=time.time() if now is None else now
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  c.execute('DELETE FROM chat_seen WHERE at<?',(now-2*CHAT_WINDOW,)); c.execute('DELETE FROM chat_link_codes WHERE expires<?',(now,))
  conf=_chat_conf(c); d=conf['digest']
  if not d['on']: return False
  due=_digest_due(d,now)
  if now<due or float(d.get('last') or 0)>=due: return False
  conf['digest']['last']=now; _chat_conf_set(c,conf)
 title,body,_counts=chat_digest(now)
 return notify_event('digest',title,body,open='#home')
def chat_digest_send_now():
 """Admin (portal): send the daily digest now to the alert destinations that chose it, and show it. sent is false when no destination that is
 on chose the digest (Settings, Alerts) or alerts are off."""
 title,body,counts=chat_digest()
 return dict(title=title,body=body,counts=counts,sent=notify_event('digest',title,body,open='#home'))

# ---- a line on approval alerts in Slack and Teams --------------------------------------------------------------------------------------
def _chat_hint(kind,msg):
 if msg.get('event')!='approvals' or kind not in CHAT_APPS: return ''
 with connect() as c: conf=_chat_conf(c)
 if not conf[kind]['on'] or 'waiting' not in conf['actions']: return ''
 return 'Answer from Slack: /aihub waiting' if kind=='slack' else f"Answer from Teams: @{conf['teams']['name']} waiting"
NT_HINTS.append(_chat_hint)
