"""What is wrong with this hub, and one button that fixes it (hub 1.248.0; docs/hub-health.md, static/js/hub-health.js).

Status opens with this list. It is worked out when it is asked for (kept HH_KEEP seconds), from two places:
- alerts() of hubstore/alerts.py: the same ids and facts, with plain words and a fix from one table here (HEALTH_WORDS, by the start of the id).
  Nothing about the alerts themselves changes: what is sent to phones, chat and the log is what it was. An id without words shows its own text.
- checks of its own (HH_CHECKS): an older client, a webhook, Git link, tracker or other hub that fails, a stored secret that no longer opens, a
  save that failed, a key that runs out, work that waits for a computer nobody turned on, backups that are off, small or on the hub's own disk, a
  disk that fills up, a hub update that failed. These show on this page only; none is sent out as an alert.

Each check runs apart from the others: one that raises becomes a line of its own ("The hub could not check ..."), never an empty page. No check
asks the network. health_tick (every 5 minutes, hubweb/maintenance.py) remembers since when a problem was seen, one size of the hub a day, and
when this hub first handed out its client.

A fix is a name from HH_FIXES, never an operation with arguments: health_fix(id) looks the problem up again and runs that fix's own function. Each
does what a button elsewhere does already, only for someone who may press that one (HH_FIX_OF names it; hubweb/health_ops.py checks the fresh
sign-in and writes the audit log under it). The answer says "Fixed" only when the hub has looked again and seen it work; until then it waits.
"Leave it" hides one line for 1, 7 or 30 days, and it comes back early when it gets worse, or when there is more under a line that stands for several
things (HH_COUNTS). A fix that the hub's restart cut off says so and gives its button back (_hh_cut).

Tables, all small and without personal data: hh_quiet (left lines), hh_asked (what a fix started, for a day), hh_seen (since when), hh_sizes (one
row a day). Rows that name a project go with it (hubstore/revisions.py)."""
import calendar, json, os, shutil, threading, time
from hubstore.admins import admin_may, admin_name
from hubstore.alerts import alerts
from hubstore.alert_faults import failed_open
from hubstore.atrest import _settings as _atrest_settings
from hubstore.backups import _backup_state, _meta, _meta_set, backup_now, backups_list
from hubstore.backup_full import _bf_json, backup_test
from hubstore.computers import update_request
from hubstore.db import PG, cache_token, connect
from hubstore.faults import loop_alert_id, loop_problems, loop_unsure
from hubstore.formats import _cut, _info, _pc
from hubstore.key_life import _hygiene_view
from hubstore.lookups import _pc_clients, _pc_name
from hubstore.offsite import _json_meta, _offsite_settings, offsite_copy_now, offsite_drill
from hubstore.offsite_targets import label as _hh_place, same_disk
from hubstore.policy import Forbidden
from hubstore.redact import redact
from hubstore.sealed import SEAL_PREFIX, sealed_ok
from hubstore.settings import BACKUP_DIR, BACKUP_HOURS, DATA, HANDOFF_DAYS, STARTED, UPDATE_SEEN_DAYS

HH_KEEP=30                      # seconds one look is kept
HH_TEXT=300                     # characters of an error that are shown
HH_HOUR,HH_DAY=3600,86400
HH_CLIENT_DAYS=7                # an older client counts only this long after the hub first handed out the new one
HH_KEY_DAYS=7                   # a key that runs out this soon
HH_FULL_DAYS=14                 # a disk that is full this soon, at the pace of the last HH_PACE_DAYS
HH_PACE_DAYS=7; HH_PACE_MIN=3
HH_SIZES_KEPT=60; HH_ASKED_KEPT=HH_DAY; HH_FIXED_SHOWN=HH_HOUR
HH_LEAVE=(1,7,30)
HH_RUNNING=600                  # seconds a fix may run before the hub takes it for cut off
HH_CUT='The hub stopped before it was done'
HH_RANK=dict(error=1,warn=0)
_HH_CACHE={}; _HH_LOCK=threading.Lock()
HH_JOBS={}                      # name of a background job -> what runs it again now (hubweb/maintenance.py fills it)
HH_MORE=[]                      # checks of the web layer: (key, name, fn(c, now) -> problems) (hubweb/health_ops.py)

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS hh_quiet(id TEXT PRIMARY KEY,until REAL NOT NULL,by_name TEXT NOT NULL DEFAULT '',level TEXT NOT NULL,project TEXT NOT NULL DEFAULT '',
  many INTEGER NOT NULL DEFAULT 0);
 CREATE TABLE IF NOT EXISTS hh_asked(id TEXT PRIMARY KEY,at REAL NOT NULL,by_name TEXT NOT NULL DEFAULT '',fix TEXT NOT NULL,ref TEXT NOT NULL DEFAULT '',title TEXT NOT NULL,
  what TEXT NOT NULL,state TEXT NOT NULL,note TEXT NOT NULL DEFAULT '',done REAL,project TEXT NOT NULL DEFAULT '');
 CREATE TABLE IF NOT EXISTS hh_seen(id TEXT PRIMARY KEY,since REAL NOT NULL,project TEXT NOT NULL DEFAULT '');
 CREATE TABLE IF NOT EXISTS hh_sizes(day TEXT PRIMARY KEY,db REAL NOT NULL,files REAL NOT NULL,free REAL NOT NULL);
 ''')

# ---- words -------------------------------------------------------------------------------------------------------------------------------
# By the start of an alert's id: check (its name under "Checked, and fine"), title ({name}: what the rest of the id is called), means (what it
# means for you), then a fix, or what only a person can do (steps), or where it is settled (open). hub_health_cases.py fails for an alert without.
HH_LOST='If the hub\'s disk broke now, the work since the last good copy would be lost.'
HEALTH_WORDS={
 'disk-low':dict(check='Room on the hub\'s disk',title='The hub\'s disk is almost full',means='New saves and backups stop when it is full.',open='#settings/data/storage'),
 'disk-full':dict(check='Room on the hub\'s disk',title='The hub\'s disk was full, so something was not saved',means='Make some room, then save it again.',open='#settings/data/storage'),
 'job-failing:':dict(check='Background jobs',title='A background job keeps failing: {name}',means='What this job does stands still until it works again.',fix='job',
  steps='The hub tries it again by itself. Its log says more.'),
 'backup-failed':dict(check='Database backups',title='The last database backup failed',means=HH_LOST,fix='backup'),
 'backup-stale':dict(check='Database backups',title='There is no recent database backup',means=HH_LOST,fix='backup'),
 'backup-test':dict(check='Restore test of a backup',title='A backup did not pass its restore test',means='A backup that does not open cannot bring the hub back.',fix='backup_test'),
 'offsite-failed':dict(check='Copies off the disk',title='The last copy off the disk failed',means='If the hub\'s computer broke now, the newest backups would go with it.',fix='offsite'),
 'offsite-stale':dict(check='Copies off the disk',title='There is no recent copy off the disk',means='If the hub\'s computer broke now, the newest backups would go with it.',fix='offsite'),
 'offsite-drill:':dict(check='Copies off the disk',title='A copy could not be opened again: {name}',means='A copy that does not open cannot bring the hub back.',fix='drill'),
 'offsite-same-disk:':dict(check='Copies off the disk',title='Copies go to the hub\'s own disk: {name}',means='One broken disk would take the hub and these copies.',
  steps='Check that the other disk is mounted, or choose another place.',open='#settings/data/storage'),
 'offsite-fetch:':dict(check='Copies off the disk',title='The newest copy was not fetched: {name}',means='That computer holds only older copies.',
  steps='Turn that computer on, then run on it: python aihub.py backups pull'),
 'offsite-held:':dict(check='Copies off the disk',title='Copies are damaged: {name}',means='These copies cannot be trusted for a restore.',
  steps='Check the disk of that computer, and choose another place for the copies until then.',open='#settings/data/storage'),
 'offsite-key':dict(check='Copies off the disk',title='Write down the recovery key for the copies',means='Without it no copy can be opened.',open='#settings/data/storage'),
 'atrest-locked':dict(check='Encryption of stored secrets',title='The hub cannot open its encrypted values',means='Secrets and encrypted backups stay closed until this is settled.',open='#settings/security'),
 'atrest-key':dict(check='Encryption of stored secrets',title='Write down the recovery key',means='It is the only way back in if the hub\'s token is lost.',open='#settings/security'),
 'audit-changed':dict(check='The audit trail',title='The audit trail was changed',means='What it says from that entry on cannot be trusted.',
  steps='Compare it with the copies on your syslog server or webhook, or with an older export or backup. Then find out who could reach the database.',open='#settings/security'),   # 1.284.0 (hubstore/audit_sign.py)
 'audit-cut':dict(check='The audit trail',title='Something other than the hub changed the audit trail',means='The hub goes on after an entry that says so.',
  steps='If you put a backup back or moved the hub, that is why. If not, find out who could reach the database. This line goes after a week.',open='#settings/security'),
 'audit-unsigned':dict(check='The audit trail',title='Some entries of the audit trail have no good signature',means='The hub cannot say that nobody changed them.',
  steps='An older version of the hub, one without its web token, or one that got a new token leaves such entries too. This line goes after a week.',open='#settings/security'),
 'transport-plain':dict(check='Encrypted connections',title='Some keys reach the hub without encryption',means='Anyone on that network could read them.',
  steps='Use the hub\'s https address on those computers.',open='#settings/security'),
 'notify-paused:':dict(check='Alert destinations',title='{name} gets no alerts',means='The hub stopped sending there after too many failures.',fix='notify'),
 'notify-failing:':dict(check='Alert destinations',title='Alerts do not reach {name}',means='What waits is kept for 3 days and sent when it works again.',fix='notify'),
 'tasks-failed':dict(check='Work sent to computers',title='Work sent to a computer still fails',means='A deploy, a sync or a run did not finish there, and has not worked since.',open='#status/tasks'),
 'deps-issues':dict(check='Dependencies',title='Known security issues in dependencies',means='These projects use versions with known holes.',steps='Open each project\'s Settings tab, Dependencies.',open='#projects'),
 'routine-skipped:':dict(check='Routines',title='The routine {name} stands still',means='It is skipped while its last run has not ended.',steps='End or cancel the run it waits for.',open='#connections'),
 'impact':dict(check='Changes from other projects',title='Changes in other projects may affect yours',means='Something these projects use was changed.',steps='Open each project\'s Overview, Impact map.',open='#projects'),
 'detections':dict(check='Detections',title='Detection cases are open',means='A rule saw something unusual in what keys or people did.',open='#settings/security/detect'),
 'deploys-held':dict(check='Deploys that wait',title='Deploys wait for your yes',means='The home computers keep the older version until you decide.',open='#settings/approvals'),
 'agents-stopped':dict(check='The stop switch',title='Every agent is stopped',means='Nobody\'s agents work until you let them go on.',open='#settings/security'),
 'home-silent:':dict(check='Home computers',title='{name} has not contacted the hub',means='It gets no new versions while it is away.',fix='sleeps',keep=True,
  steps='Turn on {name}. If it is on, check its network and that the AI Hub receiver runs there.'),
 'plan-signin:':dict(check='Sign-ins of the workers',title='{name}\'s sign-in for the workers has ended',means='Workers use the other models until somebody signs in again.',
  steps='Codex: press Sign in Codex with a device code. Claude Code: run claude setup-token and add the token it prints as a new version of the key file.',open='#settings/infrastructure'),   # 1.323.0 (hubstore/plan_signins.py)
 'client-update':dict(check='Computers that update by themselves',title='A computer could not take the new client',means='The other computers keep the version they have until you decide.',fix='client_again',
  steps='Try again goes on with the same version. To leave it until the next client: Computers, Update by themselves, Leave it.',open='#connections'),   # 1.265.0 (hubstore/client_rounds.py)
 'client-signature':dict(check='Clients that wait for a signature',title='A new client waits for your signature',means='The computers that ask for one keep the client they have, and go on working.',
  steps='On the computer with your key: aihub.py signed-updates sign. It shows what changed first.',open='#connections'),   # 1.283.0 (hubstore/client_signatures.py)
 'home-waits:':dict(check='Computers that come and go',title='Work waits for {name}, which is off',means='It starts when that computer asks the hub for work again.',steps='Turn on {name}, or send the work to another computer.')}   # 1.262.0 (hubstore/computer_use.py)
# What is offered to open: an address of the portal, and the words on the button.
HH_OPEN={'#settings/data/storage':'Copies and clean up','#settings/security':'Security settings','#settings/security/detect':'Detections','#settings/approvals':'Approvals','#status/tasks':'See the tasks',
 '#projects':'Projects','#connections':'Connect devices','#settings/integrations':'Integrations','#settings/integrations/trackers':'Issue trackers','#settings/updates':'Updates','#settings/infrastructure':'Infrastructure','static/alerts.html':'Alerts',
 '#settings/people/signin':'Team sign-in','#settings/account/signin':'Sign-in and passkeys'}
def _hh_words(id):
 key=next((k for k in HEALTH_WORDS if id==k or (k.endswith(':') and id.startswith(k))),'')
 return key,HEALTH_WORDS.get(key)
def _hh_said(text):
 """An error as it is shown: secrets out, one line, cut between characters."""
 return _cut(redact(' '.join(str(text or '').split())),HH_TEXT)
def _hh_n(n,one,many=''): return f'{n} {one if n==1 else many or one+"s"}'
def _hh_and(names,most=5): return ', '.join(names[:most])+(f' and {len(names)-most} more' if len(names)>most else '')
def _hh_soon(seconds):
 d=int(seconds//HH_DAY)
 return 'today' if d<1 else 'in '+_hh_n(d,'day')
def _hh_problem(id,level,title,means,since=None,detail='',steps='',open='',fix='',ref='',project=None,computer=None,held=0,many=0):
 """One line of the page. since None: from hh_seen (when the hub first saw it); held: seconds it must last before it is said; many: how many things
 it stands for (None: not known now)."""
 return dict(id=id,level=level,title=title,means=means,since=since,detail=_hh_said(detail),steps=steps,open=open,fix=fix,ref=ref,project=project,computer=computer,held=held,many=many)
def _hh_name(c,key,rest):
 """What the rest of an alert's id names, in words."""
 if key.startswith('notify-'): r=c.execute('SELECT name FROM notify_targets WHERE id=?',(rest,)).fetchone(); return r[0] if r else 'An alert destination'
 if key=='home-silent:': r=c.execute('SELECT label,info FROM tokens WHERE id=?',(rest,)).fetchone(); return (_info(r['info']).get('hostname') or r['label']) if r else 'A home computer'
 if key=='plan-signin:': from hubstore.plan_signins import ENGINES; return ENGINES.get(rest,{}).get('label') or 'A plan'   # 1.323.0
 if key=='home-waits:': return _pc_name(_pc_clients(c,rest),'') or 'A computer'
 if key=='routine-skipped:': r=c.execute('SELECT name FROM routines WHERE id=?',(rest,)).fetchone(); return _cut(r[0],80) if r else ''
 if key.startswith('offsite-'):
  t=next((t for t in _offsite_settings(c)['targets'] if t['id']==rest),None)
  return _hh_place(c,t) if t else 'a place'
 return rest

# ---- the checks --------------------------------------------------------------------------------------------------------------------------
def _hh_failed(c): return len(failed_open(c))   # 1.262.0: the same number as Home's and the alert's
def _hh_held(c): from hubstore.approvals import deploys_held_count; return deploys_held_count(c)   # 1.312.6: the same number as Approvals'
def _hh_deps_open(c): from hubstore.deps import deps_open_issues; return deps_open_issues(c)
def _hh_impact_open(c): from hubstore.impact import impact_alerts; return sum(n for _,n in impact_alerts(c))
def _hh_cases_open(c): from hubstore.detections import detection_alerts; return sum(detection_alerts(c).values())
# The alerts that stand for several things in one line, and how many there are: a line somebody left comes back when there are more.
HH_COUNTS={'tasks-failed':_hh_failed,'deploys-held':_hh_held,'deps-issues':_hh_deps_open,'impact':_hh_impact_open,
 'detections':_hh_cases_open,'transport-plain':lambda c: c.execute('SELECT count(*) FROM transport_seen WHERE last>?',(time.time()-7*HH_DAY,)).fetchone()[0]}
def _hh_many(c,id):
 try: return HH_COUNTS[id](c) if id in HH_COUNTS else 0
 except Exception: return None   # a count that fails hides and brings back nothing
def _hh_grown(c,q,many):
 """Whether there is more under a left line than when it was left: then the leave is over. The number kept sinks with what is settled meanwhile, so that
 as many new ones are seen as new."""
 if many is None: return False
 if many>q['many']: c.execute('DELETE FROM hh_quiet WHERE id=? AND until=?',(q['id'],q['until'])); return True
 if many<q['many']: c.execute('UPDATE hh_quiet SET many=? WHERE id=? AND until=? AND many>?',(many,q['id'],q['until'],many))
 return False
def _hh_alerts(c,now):
 """The hub's own alerts, in the words above."""
 out=[]
 for a in alerts():
  key,w=_hh_words(a['id']); rest=a['id'][len(key):] if w else ''
  if not w: out.append(_hh_problem(a['id'],a['level'],_hh_said(a['text']),'',a['since'])); continue
  name=_hh_name(c,key,rest) if rest else ''; fix=w.get('fix','')
  if fix=='job' and rest not in HH_JOBS: fix=''
  out.append(_hh_problem(a['id'],a['level'],w['title'].replace('{name}',name),w['means'],a['since'],a['text'],'' if fix and not w.get('keep') else w.get('steps','').replace('{name}',name),w.get('open',''),fix,rest,
   computer=dict(id=rest,name=name) if key in ('home-silent:','home-waits:') else None,many=_hh_many(c,a['id'])))
 said={p['id'] for p in out}
 for p in loop_problems():   # one that failed twice in a row is said here before it is an alert
  id='job-failing:'+p['name']
  if p['times']>1 and id not in said:
   w=HEALTH_WORDS['job-failing:']; fix='job' if p['name'] in HH_JOBS else ''
   out.append(_hh_problem(id,'warn','A background job failed: '+p['name'],w['means'],p['since'],p['error'],'' if fix else w['steps'],'',fix,p['name']))
 return out
def _hh_pc(r): return _pc(r['fingerprint']) if r['fingerprint'] else r['id']
def _hh_computer(c,r):
 """The computer behind a key: {id, name}."""
 pc=_pc(r['fingerprint']) if r['fingerprint'] else ''
 return dict(id=pc or r['id'],name=_pc_name(_pc_clients(c,pc),pc) if pc else _info(r['info']).get('hostname') or r['label'])
def _hh_mine(keys,col='id'):
 """SQL for one person's keys only, or for every key (None)."""
 return ('','') if keys is None else (f" AND {col} IN ({','.join('?'*len(keys))})" if keys else ' AND 1=0',tuple(keys))
def _hh_clients(c,now,keys=None):
 """Computers whose client is older than the one this hub has handed out for a week, seen in the last 30 days and not pinned."""
 from hubweb.clients import _version, client_version
 latest=client_version(); first=_json_meta(c,'hh_client',{})
 if not latest or first.get('client')!=latest or now-float(first.get('at') or now)<HH_CLIENT_DAYS*HH_DAY: return []
 where,args=_hh_mine(keys); pcs={}
 for r in c.execute('SELECT id,label,fingerprint,info,enrolled,restricted FROM tokens WHERE last_seen>=? AND (expires IS NULL OR expires=0 OR expires>?)'+where+' ORDER BY label',(now-UPDATE_SEEN_DAYS*HH_DAY,now,*args)).fetchall():
  info=_info(r['info']); mine=str(info.get('client') or '')
  if mine and _version(mine)<_version(latest) and not info.get('client_pin'): pcs.setdefault(_hh_pc(r),[]).append((r,mine))
 out=[]
 for pc,rows in pcs.items():
  r=rows[0][0]; me=_hh_computer(c,r); can=any(x['fingerprint'] and x['enrolled'] and not x['restricted'] for x,_ in rows)
  out.append(_hh_problem('client-old:'+pc,'warn',f"{me['name']} has an older AI Hub client",'Newer things may not work there.',float(first['at']),
   f"It has {min((m for _,m in rows),key=_version)}. The hub hands out {latest}.",'' if can and keys is None else f"On {me['name']}, run: python aihub.py update",'','update' if can else '',pc,computer=me))
 return out
def clients_late(c,now):
 """For the Checks list of Status (hub_status), so that it and What is wrong say the same: the names of computers whose older client counts by now, but for
 those somebody left alone for a while (1.307.0)."""
 left={r['id'] for r in c.execute('SELECT id FROM hh_quiet WHERE until>?',(now,)).fetchall()}
 return [p['computer'] for p in _hh_clients(c,now) if p['id'] not in left]
def _hh_webhooks(c,now):
 out=[]
 for r in c.execute('SELECT id,name,enabled,paused,fails,last_error,last_ok FROM webhooks').fetchall():
  if r['paused']=='Paused by you' or not (r['paused'] or (r['enabled'] and r['fails'])): continue
  out.append(_hh_problem('webhook:'+r['id'],'warn',f"The webhook {r['name']} "+('is paused' if r['paused'] else 'fails'),'What happens on the hub is not told there. Events wait for up to 3 days.',None,
   r['last_error'] or r['paused'],'','#settings/integrations','webhook',r['id'],held=0 if r['paused'] else HH_HOUR))
 return out
def _hh_link(c,r,kind,now):
 """A Git link or a link to another hub: paused by the hub itself, or failing for over an hour."""
 git=kind=='git'; p=dict(id=r['project'],name=r['pname'] or r['project']); what='The Git link of' if git else 'The link to another hub of'; to=f"#project/{p['id']}/settings"
 if r['state']=='paused':
  if r['why'] in ('owner',''): return None
  return _hh_problem(kind+'-link:'+p['id'],'warn',f"{what} {p['name']} waits for you",'Nothing crosses in either direction until you choose.',None,
   'The same files were changed on both sides.' if r['why']=='conflict' else r['last_error'] or '','Open it and choose which side to keep.',to,project=p)
 since=max(r['last_ok'] or 0,r['created'] or 0)
 if not r['fails'] or now-since<HH_HOUR: return None
 return _hh_problem(kind+'-link:'+p['id'],'warn',f"{what} {p['name']} fails",'Saves do not reach the other side, and nothing comes from there.',since,r['last_error'],'',to,kind,p['id'],project=p)
def _hh_git(c,now):
 return [x for r in c.execute('SELECT l.project,l.state,l.why,l.fails,l.last_error,l.last_ok,l.created,p.name AS pname FROM git_links l LEFT JOIN projects p ON p.id=l.project').fetchall() if (x:=_hh_link(c,r,'git',now))]
def _hh_peers(c,now):
 return [x for r in c.execute('SELECT l.project,l.state,l.why,l.fails,l.last_error,l.last_ok,l.created,p.name AS pname FROM peer_links l LEFT JOIN projects p ON p.id=l.project').fetchall() if (x:=_hh_link(c,r,'peer',now))]
def _hh_trackers(c,now):
 return [_hh_problem('tracker:'+r['id'],'warn',f"The issue tracker link {r['name']} fails",'Labelled issues do not become work, and results are not posted back.',None,r['error'],'','#settings/integrations/trackers','tracker',r['id'],
  held=HH_HOUR) for r in c.execute("SELECT id,name,state,error,settings FROM tracker_links WHERE error<>''").fetchall() if not _hh_json(r['settings']).get('paused')]
def _hh_json(text):
 try: v=json.loads(text or '{}')
 except ValueError: v={}
 return v if isinstance(v,dict) else {}
def _hh_sealed(c,now):
 """Stored secrets the hub can no longer open (its web token was replaced, or the database came from another hub). Never the secret itself."""
 out=[]
 def look(id,stored,purpose,name,open,project=None):
  if stored and str(stored).startswith(SEAL_PREFIX) and not sealed_ok(stored,purpose):
   out.append(_hh_problem('secret-locked:'+id,'error',f'A stored secret no longer opens: {name}','What needs it has stopped working.',None,'It was sealed with another web token of the hub.','Enter it again there.',open,project=project))
 for r in c.execute('SELECT id,name,url,secret FROM webhooks').fetchall():
  look('webhook:'+r['id'],r['url'],'webhook-url:'+r['id'],'the address of the webhook '+r['name'],'#settings/integrations')
  look('webhook-secret:'+r['id'],r['secret'],'webhook-secret:'+r['id'],'the signing secret of the webhook '+r['name'],'#settings/integrations')
 for r in c.execute("SELECT id,name,endpoint FROM notify_targets WHERE endpoint LIKE 'sealed:%'").fetchall(): look('alert:'+r['id'],r['endpoint'],'alert-hook:'+r['id'],'the address of '+r['name'],'static/alerts.html')
 for t,what in (('git_links','the Git token of '),('peer_links','the key to the other hub of ')):
  for r in c.execute(f'SELECT l.project,l.token,p.name FROM {t} l LEFT JOIN projects p ON p.id=l.project').fetchall():
   look(('git:' if t=='git_links' else 'peer:')+r['project'],r['token'],('git-token:' if t=='git_links' else 'peer-token:')+r['project'],what+(r['name'] or r['project']),f"#project/{r['project']}/settings",dict(id=r['project'],name=r['name'] or r['project']))
 for r in c.execute('SELECT id,name,token,hook_secret FROM tracker_links').fetchall():
  look('tracker:'+r['id'],r['token'],'tracker-token:'+r['id'],'the token of the issue tracker '+r['name'],'#settings/integrations/trackers')
  look('tracker-hook:'+r['id'],r['hook_secret'],'tracker-hook:'+r['id'],'the webhook secret of the issue tracker '+r['name'],'#settings/integrations/trackers')
 for r in c.execute('SELECT id,data,secret FROM sso_providers').fetchall(): look('sso:'+r['id'],r['secret'],'sso-client:'+r['id'],'the client secret of the sign-in provider '+str(_hh_json(r['data']).get('name') or r['id']),'#settings/people/signin')
 for t in _offsite_settings(c)['targets']: look('offsite:'+t['id'],t.get('secret'),'offsite-bucket:'+t['id'],'the key of the '+_hh_place(c,t),'#settings/data/storage')
 return out
def _hh_saves(c,now,keys=None):
 """Saves at the end of a turn that failed over an hour ago, with no later save of that project by the same computer."""
 where,args=_hh_mine(keys,'b.device'); found={}
 for r in c.execute("SELECT b.device,b.agent,b.project,b.text,b.at,p.name AS pname,t.label,t.info,t.fingerprint,t.id FROM agent_save_problems b JOIN tokens t ON t.id=b.device LEFT JOIN projects p ON p.id=b.project "
  "WHERE b.at<?"+where+' ORDER BY b.at DESC LIMIT 500',(now-HH_HOUR,*args)).fetchall():
  found.setdefault((r['project'],_hh_pc(r)),r)   # the newest of each computer and project
 out=[]
 for (project,pc),r in found.items():
  same={x['id'] for x in _pc_clients(c,pc)} if pc.startswith('pc-') else {r['device']}
  if project and same and c.execute(f"SELECT 1 FROM file_versions WHERE project=? AND revision IN (SELECT revision FROM checkpoints WHERE project=? AND created>?) AND key IN ({','.join('?'*len(same))}) LIMIT 1",(project,project,r['at'],*same)).fetchone(): continue
  me=_hh_computer(c,r); name=r['pname'] or 'a folder'
  out.append(_hh_problem(f'save-failed:{pc}:{project}','error',f"Work on {name} was not saved from {me['name']}",'It is only on that computer. The hub and your other computers do not have it.',r['at'],r['text'],
   f"On {me['name']}, open that folder and run: python aihub.py push",'',project=dict(id=project,name=name) if r['pname'] else None,computer=me))
 return out
def _hh_keys(c,now,keys=None):
 """Keys and apps that stop working within a week: their own end date, or the longest life the hub allows. One being replaced is left out.
 1.258.1: tokens.expires of a connected app is only its one-hour access token, which it renews by itself (hubweb/oauth_store.py); what counts is until when
 it may renew. An app that ran out was last seen a month ago, so apps are looked at however long they are quiet."""
 from hubweb import oauth_store   # here, not at the top: it is of the web layer, and makes the table
 where,args=_hh_mine(keys); soon=now+HH_KEY_DAYS*HH_DAY; renews={r['token_id']:r['refresh_expires'] for r in c.execute('SELECT token_id,refresh_expires FROM oauth_grants').fetchall()}
 rows=[r for r in c.execute("SELECT id,label,fingerprint,info,expires,last_seen FROM tokens WHERE (last_seen>=? OR (last_seen IS NOT NULL AND substr(id,1,3)='oc_'))"+where+' ORDER BY label',(now-UPDATE_SEEN_DAYS*HH_DAY,*args)).fetchall() if not r['id'].startswith('ps_')]
 view={}
 for i in range(0,len(rows),400): view.update(_hygiene_view(c,[r['id'] for r in rows[i:i+400]],now))
 out=[]
 for r in rows:
  v=view.get(r['id'],{}); own=renews.get(r['id'],r['expires']); ends=[t for t in (own,v.get('replace_by')) if t]
  if v.get('replaced') or not ends or not now-HH_DAY*HH_KEY_DAYS<min(ends)<soon: continue
  app=r['id'].startswith('oc_'); at=min(ends); gone=at<=now
  out.append(_hh_problem('key-ends:'+r['id'],'warn',f"{'The app '+_hh_app(r['label']) if app else 'The key of '+r['label']} "+('stopped working' if gone else 'stops working '+_hh_soon(at-now)),
   'It cannot use the hub after that.' if not gone else 'It cannot use the hub.',None,'','Replace the key, or give it more time.' if not app else 'Use it once before then: that renews it. If it does not, connect the app again.' if not gone and at==own and r['id'] in renews else 'Connect the app again.',
   '#connections' if keys is None else '',computer=None if app else _hh_computer(c,r)))
 return out+(_hh_apps_refused(c,now) if keys is None else [])
def _hh_app(label): return label[11:] if label.startswith('Connector: ') else label
def app_refused(c,key,app,why,now):
 """1.258.1, from hubweb/oauth_store.py: a connected app wanted to renew and was refused, which takes its key away. Kept a week, so that the page can say
 why the app stopped. Not for one somebody disconnected: its key is gone already."""
 r=c.execute('SELECT t.label,u.user FROM tokens t LEFT JOIN token_users u ON u.token=t.id WHERE t.id=?',(key,)).fetchone()
 if r: _meta_set(c,'hh_refused',json.dumps([*_hh_refused(c,now),dict(id=key,label=r['label'],app=app,user=r['user'] or '',why=why,at=now)][-50:],ensure_ascii=False))
def _hh_refused(c,now): return [x for x in _json_meta(c,'hh_refused',[]) if x['at']>now-HH_KEY_DAYS*HH_DAY]
def _hh_apps_refused(c,now,user=None):
 """Apps whose renewal was refused this week and that were not connected again since (user: one person's own)."""
 out=[]
 for x in _hh_refused(c,now):
  if user is not None and x['user']!=user or x['user'] and not c.execute('SELECT 1 FROM users WHERE id=? AND disabled IS NULL',(x['user'],)).fetchone(): continue
  if c.execute("SELECT 1 FROM tokens t LEFT JOIN token_users u ON u.token=t.id WHERE t.label IN (?,?) AND substr(t.id,1,3)='oc_' AND t.created>=? AND COALESCE(u.user,'')=?",(x['label'],('Connector: '+x['app'])[:100],x['at'],x['user'])).fetchone(): continue
  out.append(_hh_problem('key-ends:'+x['id'],'warn',f"The app {_hh_app(x['label'])} stopped working",'It cannot use the hub.',x['at'],x['why'],'Connect the app again.','#connections' if user is None else ''))
 return out
def _hh_waiting(c,now,keys=None):
 """Work that has waited a day for a computer that has not asked for a day."""
 where,args=_hh_mine(keys); old=now-HH_DAY; n={}
 for t,sql in (('task',"SELECT target,count(*),min(created) FROM tasks WHERE status='pending' AND created<? GROUP BY target"),
  ('request',"SELECT to_device,count(*),min(created) FROM prompt_handoffs WHERE status='pending' AND to_device<>'' AND created<? AND created>? GROUP BY to_device")):
  for to,k,at in c.execute(sql,(old,) if t=='task' else (old,now-HANDOFF_DAYS*HH_DAY)).fetchall(): was=n.get(to,(0,at)); n[to]=(was[0]+k,min(was[1],at))
 from hubstore.wake_up import WU_REASONS, _wu_target, wake_failed   # 1.258.0: a computer that may be woken gets a button, and one that did not wake up a line
 failed=dict(wake_failed(c,now,keys)); wakes=lambda pc: bool(keys is None and (x:=_wu_target(c,pc)) and not x['person'])
 if not n and not failed: return []
 pcs={}
 for r in c.execute('SELECT id,label,fingerprint,info,last_seen FROM tokens WHERE 1=1'+where,args).fetchall(): pcs.setdefault(_hh_pc(r),[]).append(r)
 out=[]
 for pc,rows in pcs.items():
  mine=[n[k] for k in {pc,*(r['id'] for r in rows)} if k in n]; seen=max((r['last_seen'] or 0 for r in rows),default=0); tried=failed.get(pc) or []
  if not tried and (not mine or seen>old): continue
  me=_hh_computer(c,rows[0]); k=sum(x[0] for x in mine)
  if not mine or seen>old:
   n_sent=sum(t['sent_at'] is not None for t in tried)
   out.append(_hh_problem('wake-failed:'+pc,'warn',f"{me['name']} did not wake up",'Work waits for it. The hub does not try again before it was awake or you press the button.',tried[0]['at'],
    f"{_hh_n(n_sent,'signal')} sent. The last try: {tried[-1]['note'] or 'sent, no answer within three minutes'}.",' '.join(WU_REASONS),'','wake' if wakes(pc) else '',pc if wakes(pc) else '',computer=me)); continue
  out.append(_hh_problem('work-waits:'+pc,'warn',f"{_hh_n(k,'thing')} to do {'waits' if k==1 else 'wait'} for {me['name']}",'It starts when that computer asks the hub for work again.',min(x[1] for x in mine),
   f"{me['name']} was last here {_hh_n(int((now-seen)//HH_DAY),'day')} ago." +(f" The hub tried to wake it {_hh_n(len(tried),'time')}." if tried else '') if seen else f"{me['name']} has never asked for work.",f"Turn on {me['name']}, or send the work to another computer.",'','wake' if wakes(pc) else '',pc if wakes(pc) else '',computer=me,many=k))
 return out
def _hh_demo():
 from hubstore import demo
 return demo.on()
def _hh_backups(c,now):
 """Backups that are switched off, much smaller than the one before, or only on the hub's own disk."""
 if _hh_demo(): return []   # it goes back to its starting state every night
 out=[]; kept=backups_list()
 if BACKUP_HOURS<=0: out.append(_hh_problem('backups-off','warn','Scheduled backups are switched off',HH_LOST,None,f"{_hh_n(len(kept),'backup')} kept.",'Set AI_BACKUP_HOURS to 24 in the hub\'s settings file and start it again.'))
 if len(kept)>1 and kept[0]['bytes']*2<kept[1]['bytes']:
  size=lambda b: f"{b/2**20:.1f} MiB"
  out.append(_hh_problem('backup-small','warn','The newest backup is less than half the size of the one before','That is right after a large clean up. Otherwise something may be missing in it.',kept[0]['created'],
   f"{size(kept[0]['bytes'])} now, {size(kept[1]['bytes'])} before.",'','','backup_test'))
 return out
def _hh_disk(path):
 while not path.exists() and path!=path.parent: path=path.parent
 return os.stat(path).st_dev
def _hh_one_disk(c,now):
 if PG or BACKUP_HOURS<=0 or _hh_demo(): return []
 cfg=_offsite_settings(c)
 if _hh_disk(BACKUP_DIR)!=_hh_disk(DATA) or (cfg['enabled'] and any(t['kind']!='folder' or not same_disk(t) for t in cfg['targets'])): return []
 return [_hh_problem('backups-one-disk','warn','The backups are only on the hub\'s own disk','One broken disk would take the hub and its backups.',None,'','Add a second place for them: another disk, a storage bucket or one of your computers.','#settings/data/storage')]
def _hh_filling(c,now):
 """A disk that is full within two weeks at the pace of the last seven days (hh_sizes, one row a day)."""
 rows=c.execute('SELECT day,free FROM hh_sizes ORDER BY day DESC LIMIT ?',(HH_PACE_DAYS+1,)).fetchall()
 if not rows: return []
 at=calendar.timegm(time.strptime(rows[-1]['day'],'%Y-%m-%d')); days=(now-at)/HH_DAY; free=shutil.disk_usage(DATA).free; pace=(rows[-1]['free']-free)/days if days>=HH_PACE_MIN and days<=HH_PACE_DAYS+3 else 0
 if pace<=0 or free/pace>HH_FULL_DAYS: return []
 left=free/pace
 return [_hh_problem('disk-filling','error' if left<3 else 'warn','The hub\'s disk will be full '+_hh_soon(left*HH_DAY),'New saves and backups stop when it is full.',None,
  f"{free/2**30:.1f} GiB free. It lost {pace/2**30:.2f} GiB a day over the last {_hh_n(round(days),'day')}.",'Make some room, or give the hub a larger disk.','#settings/data/storage')]
def _hh_update(c,now):
 """The newest hub update failed, and it is still the one on offer."""
 r=c.execute('SELECT id,target_key,target,result,state,updated FROM hub_update_requests ORDER BY created DESC LIMIT 1').fetchone()
 if not r or r['state']!='failed' or (_json_meta(c,'updates_state',{}).get('available') or {}).get('key')!=r['target_key']: return []
 bad=c.execute("SELECT 1 FROM hub_update_reports WHERE request=? AND event='rollback_failed'",(r['id'],)).fetchone()
 said=r['result'] or ''
 try: said=json.loads(said); said=said if isinstance(said,str) else ''
 except ValueError: pass
 return [_hh_problem('update-failed','error' if bad else 'warn','The last hub update failed'+(' and was not undone' if bad else ''),'UPDATING.md on the hub\'s computer says how to go back.' if bad else 'The older version runs again.',r['updated'],said,'','#settings/updates')]
HH_CHECKS=[('clients','AI Hub clients on your computers',_hh_clients),('webhooks','Webhooks',_hh_webhooks),('git','Git links',_hh_git),('trackers','Issue trackers',_hh_trackers),('peers','Links to other hubs',_hh_peers),
 ('sealed','Stored secrets open',_hh_sealed),('saves','Saves of your agents',_hh_saves),('keys','Keys that run out',_hh_keys),('waiting','Work that waits for a computer',_hh_waiting),
 ('backups','Backups are on and whole',_hh_backups),('one-disk','Backups on another disk',_hh_one_disk),('filling','How fast the disk fills',_hh_filling),('update','Hub updates',_hh_update)]

# ---- one look ----------------------------------------------------------------------------------------------------------------------------
def _hh_run(key,name,fn,now):
 """One check on its own connection: its problems, or the line that it could not be made."""
 try:
  with connect() as c: return fn(c,now),False
 except Exception as e:
  return [_hh_problem('not-checked:'+key,'warn','The hub could not check: '+name,'Something may be wrong there that this page does not show.',None,type(e).__name__+': '+str(e),'Look again in a minute. The hub tries it each time.')],True
def _hh_own(now):
 """What the checks beside the alerts find: ([(key, name, problems, failed)])."""
 return [(k,n,*_hh_run(k,n,fn,now)) for k,n,fn in (*HH_CHECKS,*HH_MORE)]
def _hh_off(c):
 """The checks that look at nothing because what they check is off (1.312.6: not only copies off the disk)."""
 rest=_atrest_settings(c); out=[]
 if not _offsite_settings(c)['enabled']: out.append('Copies off the disk')
 if not rest['on']: out.append('Encryption of stored secrets')
 if rest['plain_http']=='allow': out.append('Encrypted connections')
 if not _backup_state(c)['enabled']: out.append('Database backups')
 return out
def _hh_look(again=False):
 """What every check finds now: {at, problems, fine}. Kept HH_KEEP seconds."""
 now=time.time(); key=cache_token()
 with _HH_LOCK: hit=_HH_CACHE.get(key)
 if hit and not again and 0<=now-hit['at']<HH_KEEP: return hit
 found,broke=_hh_run('alerts','the hub\'s own alerts',_hh_alerts,now); own=_hh_own(now)
 with connect() as c: seen={r['id']:r['since'] for r in c.execute('SELECT id,since FROM hh_seen').fetchall()}
 problems=found+[p for _,_,ps,_ in own for p in ps]; out=[]
 silent={p['ref'] for p in found if p['id'].startswith(('home-silent:','home-waits:'))}
 for p in problems:
  if p['since'] is None: p['since']=seen.get(p['id'],now)
  if p.pop('held') and now-p['since']<HH_HOUR: continue
  if p['id'].startswith('work-waits:') and silent and _hh_is_home(p['id'][11:],silent): continue   # said once: that home computer is silent
  out.append(p)
 names={}
 for k,w in HEALTH_WORDS.items(): names.setdefault(w['check'],[]).append(k)
 bad=lambda keys: any(p['id']==k or (k.endswith(':') and p['id'].startswith(k)) for p in out for k in keys)
 with connect() as c: off=_hh_off(c)
 for n in off:
  if not bad(names[n]): del names[n]   # 1.307.0: what is off is not fine, it was not looked at
 fine=[dict(id='alerts:'+keys[0].rstrip(':'),name=n) for n,keys in names.items() if not broke and not bad(keys)]
 fine+=[dict(id=k,name=n) for k,n,ps,_ in own if not any(p in out for p in ps)]
 raw=dict(at=now,problems=out,fine=fine,count=len(names)+len(own))
 with _HH_LOCK: _HH_CACHE.clear(); _HH_CACHE[key]=raw
 return raw
def _hh_is_home(pc,silent):
 if pc in silent: return True
 with connect() as c: return any(r['id'] in silent for r in _pc_clients(c,pc))
def hh_forget():
 """The next look is a new one (after a fix, and in the tests)."""
 with _HH_LOCK: _HH_CACHE.clear()

# ---- fixes -------------------------------------------------------------------------------------------------------------------------------
# key: the operation of the button elsewhere that does the same (who may press that one may press this one), the words on it, and what it does.
HH_FIXES=dict(
 backup=('backup_now','Back up now','Copies the database now and checks that the copy opens.'),
 backup_test=('backup_test','Test it now','Opens the newest backup and checks it file by file.'),
 offsite=('offsite_copy_now','Copy now','Copies the newest backup to the places you chose.'),
 drill=('offsite_drill','Try it again','Fetches the newest copy back and opens it.'),
 notify=('notify_target_set','Try again','Switches it on again and sends what waits.'),
 webhook=('webhook_set','Try again','Switches it on again and sends what waits.'),
 git=('git_link_sync_now','Try again','Looks at the repository now.'),
 peer=('peer_link_sync_now','Try again','Looks at the other hub now.'),
 tracker=('tracker_link_check','Try again','Asks the issue tracker now.'),
 update=('update_request','Update it','Asks that computer to install the client this hub has.'),
 wake=('computer_wake','Wake it','Has another of your computers on its network send it a wake signal.'),   # 1.258.0 (hubstore/wake_up.py)
 sleeps=('computer_use_set','This computer comes and goes','Then the hub tells you only when work has waited an hour for it. You can change it in Computers, Details.'),   # 1.262.0
 client_again=('client_updates_again','Try again','Asks the computers for the same version once more, one first.'),   # 1.265.0
 job=('hub_health_fix','Run it now','Runs this job again now, as the hub does by itself every few minutes.'))
def health_fix_op(id):
 """The operation behind the fix of this problem: its rules are the ones that count ('' when there is no button). From the start of the id
 alone, so it is known before anything runs."""
 w=_hh_words(id)[1] if isinstance(id,str) else None
 key=w.get('fix','') if w else {'client-old':'update','webhook':'webhook','git-link':'git','peer-link':'peer','tracker':'tracker','backup-small':'backup_test','work-waits':'wake','wake-failed':'wake'}.get(str(id).split(':')[0],'')
 return HH_FIXES[key][0] if key else ''
def _hh_update_keys(c,ref):
 return [r['id'] for r in _pc_clients(c,ref)] if ref.startswith('pc-') else [ref]
def _hh_do(fix,ref,by=''):
 """Run one fix. The answer is what it waits for, or '' when it is done and the hub looks again at once. What goes wrong raises."""
 if fix=='backup': backup_now(); return ''
 if fix=='backup_test': backup_test(); return 'Testing the newest backup. This can take a few minutes.'
 if fix=='offsite': offsite_copy_now(); return 'Copying. This can take a few minutes.'
 if fix=='drill': offsite_drill(ref); return 'Opening the copy. This can take a few minutes.'
 if fix=='notify':
  from hubstore.notify import notify_target_set
  notify_target_set(ref,enabled=True)
  with connect() as c: n=c.execute('SELECT count(*) FROM notify_waiting WHERE target=?',(ref,)).fetchone()[0]
  return 'Switched on again. What waits goes in a few seconds.' if n else 'Switched on again. The next alert shows whether it arrives.'
 if fix=='webhook':
  from hubstore.webhooks import webhook_set
  return 'Switched on again. What waits goes in a few seconds.' if webhook_set(ref,enabled=True)['waiting'] else 'Switched on again. The next event shows whether it arrives.'
 if fix=='git':
  from hubstore.git_link import git_link_sync_now
  git_link_sync_now(ref); return ''
 if fix=='peer':
  from hubstore.peer_hubs import peer_link_sync_now
  peer_link_sync_now(ref); return ''
 if fix=='tracker':
  from hubstore.trackers import tracker_link_check
  tracker_link_check(ref); return ''
 if fix=='update':
  if not update_request(device=ref)['queued']: raise ValueError('That computer keeps its version (it is pinned), so nothing was asked')
  with connect() as c: name=_pc_name(_pc_clients(c,ref),ref) if ref.startswith('pc-') else 'the computer'
  return f'Asked {name} to update. Waiting for it.'
 if fix=='wake':   # 1.258.0: the hub account's computers; a co-owner's own are in Computers
  from hubstore.wake_up import computer_wake_of
  t=computer_wake_of(('',),ref,'What is wrong'); return f"{t['via']} is asked to wake {t['name']}. This can take a few minutes."
 if fix=='client_again':
  from hubstore.client_rounds import client_updates_again_of
  client_updates_again_of('',by); return ''
 if fix=='sleeps':
  from hubstore.computer_use import computer_use_set_of
  computer_use_set_of(None,ref,'sleeps',by); return ''
 if fix=='job':
  run=HH_JOBS.get(ref)
  if not run: raise ValueError('The hub runs this job by itself every few seconds')
  threading.Thread(target=run,daemon=True,name='aihub-job-again').start(); return 'Running it again.'
 raise ValueError('There is no button for this')
def _hh_cut(a,now):
 """Whether this fix ended without a word: the hub started again since, or it runs far longer than any does. Those that wait for a computer or
 for the next event go on across a restart; the ones the hub does itself, beside the page, do not."""
 return a['state']=='running' and (a['at']<STARTED or now-a['at']>HH_RUNNING) or a['state']=='asked' and a['fix'] in ('backup_test','offsite','drill') and a['at']<STARTED
def _hh_settle(c,a,here,now):
 """What became of a fix that waits: None (nothing yet), True (the hub saw it work) or the words for why it is still wrong."""
 fix,ref,at=a['fix'],a['ref'],a['at']
 if fix=='backup_test': t=_bf_json(c,'backup_test',{}); return None if t.get('at',0)<at else True if t.get('ok') else t.get('error') or 'It failed'
 if fix=='offsite': t=_json_meta(c,'offsite_run',{}); return None if t.get('attempt',0)<at else t.get('error') or True
 if fix=='drill': t=_json_meta(c,'offsite_drill:'+ref,{}); return None if t.get('at',0)<at or t.get('waiting') else True if t.get('ok') else t.get('error') or 'It failed'
 if fix=='notify':
  r=c.execute('SELECT enabled,last_ok,last_error FROM notify_targets WHERE id=?',(ref,)).fetchone()
  return True if not r or (r['last_ok'] or 0)>=at else r['last_error'] or None
 if fix=='webhook':
  r=c.execute('SELECT fails,last_ok,last_error FROM webhooks WHERE id=?',(ref,)).fetchone()
  return True if not r or (r['last_ok'] or 0)>=at else (r['last_error'] or 'It failed') if r['fails'] else None
 if fix=='update':
  if not here: return True   # the computer has said what it runs now
  keys=_hh_update_keys(c,ref); rows=c.execute(f"SELECT status,result,finished FROM tasks WHERE project='' AND kind='update' AND target IN ({','.join('?'*len(keys))}) ORDER BY created DESC,id LIMIT 20",keys).fetchall()
  if not rows or any(r['status'] in ('pending','running','held') for r in rows): return None
  last=max(rows,key=lambda r:r['finished'] or 0)
  if (last['finished'] or 0)<at: return None
  if last['status'] in ('failed','skipped'): return last['result'] or 'It did not do it'
  return None if now-last['finished']<600 else 'It says that it updated, but it still has the older client'
 if fix=='wake':
  t=c.execute('SELECT * FROM wake_tries WHERE pc=? AND at>=? ORDER BY at DESC LIMIT 1',(ref,at-5)).fetchone()
  return None if not t or t['state'] in ('asked','sent') else True if t['state']=='awake' else t['note'] or 'It did not answer within three minutes'
 if fix=='job':
  p=next((p for p in loop_problems() if p['name']==ref),None)
  if not p: return None if loop_unsure(loop_alert_id(ref)) else True   # after a restart it has not run yet
  return p['error'] if p['last']>=at else None
 return None
HH_WORKED={'':'It worked this time, but the hub still sees the problem.','backup_test':'The test passed: that backup opens and holds every project. Leave this line if you deleted a lot.'}
def _hh_find(raw,id): return next((p for p in raw['problems'] if p['id']==id),None)
def health_fix(id,_actor=None):
 """Fix one problem of the page (see the top of this file). The answer: {state: fixed | asked | wrong | gone, text, health}."""
 if not isinstance(id,str) or not id: raise ValueError('id: a problem of the page')
 op=health_fix_op(id); role=(_actor or {}).get('role') or 'owner'
 if op and op!='hub_health_fix' and _actor and not admin_may(role,op): raise Forbidden('You may not do this on this hub')
 p=_hh_find(_hh_look(True),id); now=time.time()
 if not p: return dict(state='gone',text='It was fixed meanwhile.',health=health_view())
 if not p['fix']: raise ValueError('There is no button for this: '+(p['steps'] or 'open it to settle it'))
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); a=c.execute('SELECT * FROM hh_asked WHERE id=?',(id,)).fetchone()
  if a and a['state'] in ('running','asked') and not _hh_cut(a,now) and now-a['at']<HH_ASKED_KEPT and _hh_settle(c,a,True,now) is None: busy=a['what']
  else:
   busy=None; c.execute('INSERT OR REPLACE INTO hh_asked(id,at,by_name,fix,ref,title,what,state,note,done,project) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
    (id,now,admin_name(_actor),p['fix'],p['ref'],p['title'],'Being fixed now.','running','',None,(p['project'] or {}).get('id','')))
 if busy is not None: return dict(state='asked',text=busy,health=health_view())   # pressed twice: once is enough
 try: what=_hh_do(p['fix'],p['ref'],admin_name(_actor)); why=''
 except Exception as e: what,why='',_hh_said(e) or type(e).__name__
 hh_forget()
 if what and not why:
  with connect() as c: c.execute("UPDATE hh_asked SET what=?,state='asked' WHERE id=? AND state='running'",(what,id))
  return dict(state='asked',text=what,health=health_view())
 if p['fix']=='sleeps' and not why:   # nothing was broken, so nothing was fixed
  with connect() as c: c.execute('DELETE FROM hh_asked WHERE id=?',(id,)); name=_hh_name(c,'home-silent:',p['ref'])
  return dict(state='gone',text=f'Noted: {name} comes and goes. The hub tells you only when work has waited an hour for it.',health=health_view(True))
 left=_hh_find(_hh_look(True),id); state='wrong' if why or left else 'fixed'
 note=why or (left or {}).get('detail') or ('It is still there.' if left else '')
 with connect() as c: c.execute('UPDATE hh_asked SET state=?,note=?,what=?,done=? WHERE id=?',(state,note,'',time.time(),id))
 return dict(state=state,text='Still wrong: '+note if state=='wrong' else 'Fixed.',health=health_view())
def health_leave(id,days,_actor=None):
 """Hide one line for 1, 7 or 30 days, or bring it back (0). It comes back early when it gets worse or there is more of it."""
 if not isinstance(id,str) or not id: raise ValueError('id: a problem of the page')
 if isinstance(days,bool) or days not in (0,*HH_LEAVE): raise ValueError('days: 1, 7 or 30, or 0 to bring it back')
 if not days:
  with connect() as c: c.execute('DELETE FROM hh_quiet WHERE id=?',(id,))
  return health_view()
 p=_hh_find(_hh_look(),id)
 if not p: raise ValueError('It is not on the list any more')
 with connect() as c: c.execute('INSERT OR REPLACE INTO hh_quiet(id,until,by_name,level,project,many) VALUES(?,?,?,?,?,?)',(id,time.time()+days*HH_DAY,admin_name(_actor),p['level'],(p['project'] or {}).get('id',''),p['many'] or 0))
 return health_view()

# ---- the page ----------------------------------------------------------------------------------------------------------------------------
def _hh_shown(p):
 """A problem as the page gets it: its fix as {key, label, does}, never what it runs."""
 f=HH_FIXES.get(p['fix']); out={k:p[k] for k in ('id','level','title','means','since','detail','steps','project','computer')}
 out['fix']=dict(key=p['fix'],label=f[1],does=f[2]) if f else None
 out['open']=dict(to=p['open'],label=HH_OPEN.get(p['open'],'Open the project\'s settings')) if p['open'] else None
 return out
def health_view(again=False):
 """Everything on the page: {checked, count, red, problems, asked, fixed, left, fine}. problems: worst first, each with asked ({text, at, wrong}) while
 a fix is under way or did not help. asked: fixes that wait to be seen working although the problem is gone from the list. fixed: seen working in
 the last hour. left: lines somebody left, with until when."""
 with connect() as c: waits=c.execute("SELECT 1 FROM hh_asked WHERE state='asked' LIMIT 1").fetchone()
 raw=_hh_look(bool(again) or bool(waits)); now=time.time(); here={p['id']:p for p in raw['problems']}; asks={}; asked=[]; fixed=[]
 with connect() as c:
  quiet={r['id']:r for r in c.execute('SELECT * FROM hh_quiet WHERE until>?',(now,)).fetchall() if r['id'] not in here or not _hh_grown(c,r,here[r['id']]['many'])}
  for a in c.execute('SELECT * FROM hh_asked WHERE at>? ORDER BY at DESC',(now-HH_ASKED_KEPT,)).fetchall():
   state,note,done=a['state'],a['note'],a['done']
   if state=='asked' and raw['at']>=a['at']:
    got=_hh_settle(c,a,a['id'] in here,now)
    if got is not None:
     state,note,done=('worked' if a['id'] in here else 'fixed','',now) if got is True else ('wrong',_hh_said(got),now)
     c.execute("UPDATE hh_asked SET state=?,note=?,done=? WHERE id=? AND at=? AND state='asked'",(state,note,done,a['id'],a['at']))
   if _hh_cut(a,now) and state==a['state']:   # nothing came of it and nothing will: say so, so that the button is there again
    if a['id'] not in here: continue
    state,note,done='wrong',HH_CUT,now
    c.execute("UPDATE hh_asked SET state=?,note=?,done=? WHERE id=? AND at=? AND state=?",(state,note,done,a['id'],a['at'],a['state']))
   if state=='worked' and a['id'] not in here: state='fixed'
   if state=='fixed':
    if a['id'] not in here and now-(done or now)<HH_FIXED_SHOWN: fixed.append(dict(id=a['id'],title=a['title'],at=done))
    continue
   say=dict(at=a['at'],text='Still wrong: '+note if state=='wrong' else HH_WORKED.get(a['fix'],HH_WORKED['']) if state=='worked' else a['what'],wrong=state=='wrong')
   if a['id'] in here: asks[a['id']]=say
   elif state!='wrong' or now-(done or now)<HH_FIXED_SHOWN: asked.append(dict(say,id=a['id'],title=a['title']))
 shown=[]; left=[]
 for p in sorted(raw['problems'],key=lambda p:(-HH_RANK.get(p['level'],0),-(p['since'] or 0),p['id'])):
  q=quiet.get(p['id'])
  if q and HH_RANK.get(p['level'],0)<=HH_RANK.get(q['level'],0): left.append(dict(id=p['id'],title=p['title'],level=p['level'],until=q['until'],by=q['by_name'])); continue
  shown.append(dict(_hh_shown(p),asked=asks.get(p['id'])))
 return dict(checked=raw['at'],count=raw['count'],red=sum(p['level']=='error' for p in shown),problems=shown,asked=asked,fixed=fixed,left=left,fine=[dict(f,checked=raw['at']) for f in raw['fine']])
def health_mine(user):
 """One person's own computers and keys (their own page): an older client, work that waits for one that is off, a save that failed, a key that runs
 out. Only their own keys are looked at; there are steps, no buttons."""
 now=time.time(); out=[]
 with connect() as c:
  keys=[r[0] for r in c.execute('SELECT token FROM token_users WHERE user=?',(user,)).fetchall()]; seen={r['id']:r['since'] for r in c.execute('SELECT id,since FROM hh_seen').fetchall()}
  if keys:
   for fn in (_hh_saves,_hh_keys,_hh_waiting,_hh_clients): out+=fn(c,now,keys)
  out+=_hh_apps_refused(c,now,user)
 for p in out: p['since']=p['since'] or seen.get(p['id'],now)
 return dict(checked=now,problems=[{k:p[k] for k in ('id','level','title','means','since','detail','steps')} for p in sorted(out,key=lambda p:(-HH_RANK.get(p['level'],0),-(p['since'] or 0),p['id']))])

# ---- background --------------------------------------------------------------------------------------------------------------------------
def health_tick(now=None):
 """Every few minutes (hubweb/maintenance.py): since when each problem of the checks above is there, today's sizes, when this hub first handed out its
 client, and what is over. Sends nothing and starts nothing."""
 from hubweb.clients import client_version
 now=time.time() if now is None else now; day=time.strftime('%Y-%m-%d',time.gmtime(now)); latest=client_version()
 with connect() as c:
  if latest and _json_meta(c,'hh_client',{}).get('client')!=latest: _meta_set(c,'hh_client',json.dumps(dict(client=latest,at=now)))
  sized=c.execute('SELECT 1 FROM hh_sizes WHERE day=?',(day,)).fetchone()
 if not sized:
  from hubstore.status import hub_status
  s=hub_status()
  with connect() as c: c.execute('INSERT OR IGNORE INTO hh_sizes(day,db,files,free) VALUES(?,?,?,?)',(day,s['db_bytes'],s.get('file_bytes') or 0,shutil.disk_usage(DATA).free))
 own=_hh_own(now); found={p['id']:p for _,_,ps,_ in own for p in ps if p['since'] is None}; blind=any(bad for *_,bad in own)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); had={r[0] for r in c.execute('SELECT id FROM hh_seen').fetchall()}
  c.executemany('INSERT OR IGNORE INTO hh_seen(id,since,project) VALUES(?,?,?)',[(id,now,(p['project'] or {}).get('id','')) for id,p in found.items() if id not in had])
  if not blind: c.executemany('DELETE FROM hh_seen WHERE id=?',[(id,) for id in had-found.keys()])   # a check that could not run says nothing about what is over
  if len(kept:=_hh_refused(c,now))<len(_json_meta(c,'hh_refused',[])): _meta_set(c,'hh_refused',json.dumps(kept,ensure_ascii=False))
  c.execute('DELETE FROM hh_quiet WHERE until<=?',(now,)); c.execute('DELETE FROM hh_asked WHERE at<?',(now-HH_ASKED_KEPT,))
  for t in ('hh_quiet','hh_asked','hh_seen'): c.execute(f"DELETE FROM {t} WHERE project<>'' AND project NOT IN (SELECT id FROM projects)")   # deleted by an older hub, which does not know these tables
  many={p['id']:p['many'] for _,_,ps,_ in own for p in ps}
  for q in c.execute('SELECT * FROM hh_quiet').fetchall():   # what is under a left line sinks here too, while nobody looks
   if q['id'] in HH_COUNTS or q['id'].startswith('work-waits:') and not blind: _hh_grown(c,q,_hh_many(c,q['id']) if q['id'] in HH_COUNTS else many.get(q['id'],0))
  c.execute('DELETE FROM hh_sizes WHERE day<?',(time.strftime('%Y-%m-%d',time.gmtime(now-HH_SIZES_KEPT*HH_DAY)),))
 hh_forget(); return len(found)
