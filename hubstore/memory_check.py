"""Weekly memory check (hub 1.80.0; docs/pending/weekly-memory-check-1.80.0.md): once a week, at the owner's day and time, the hub runs the
memory tidy-up queue (hubstore/memory_tidy.py: stale, never found by a search, the same name with other text, text that looks like another
memory's) and sends a short summary of what it found. It only proposes: it never keeps, changes or deletes a memory. The owner (or, on a hub for
more than one person, each person for their own) keeps, edits or deletes them from Memories to check.

Where the summary goes:
- the owner's alert destinations that chose the 'memories' event (Settings, Alerts: phones, computers, Slack, Teams, Discord), and the
  'memories' webhook category (memory.check: counts only, never a memory's name or text; hubstore/webhooks.py);
- every check, sent or not, is kept on the hub (memory_check_log, MC_LOG_DAYS) and shown in Settings, Skills and memories (Past checks) and on
  the Memories view's Memories to check.
One person or several (kept apart):
- a one-person hub: one check of every memory, for the owner. The people setting is not shown and not used.
- a hub for more than one person, with people on: each person also gets their own check, on their own alert destinations (the person event
  'memories') and their own page (/me, Memories to check), of the memories they may change and no others: the memories of the projects where
  they are at least a member, and the hub-wide ones only for a hub-wide maintainer. A pair (same name, looks alike) is only made of memories that
  person may see, so a check never names a memory of someone else's project. A person turns their own check off on their page; it is never sent
  when it finds nothing.
Settings (meta memory_check): on, weekday (0 Monday to 6 Sunday), hour, minute, tz (an IANA name; utc_offset is the browser's, used where the hub
has no time zone data), send_empty (also send a summary that found nothing) and people (off or on). A week whose time passed while the hub
was down is sent once when it is back. Changing the day, the time or turning it on starts from the next time, never a past one.
New tables only: memory_check_log, memory_check_people (a person's own off switch); the once-only meta row notify_memories."""
import datetime, json, secrets, time
from hubstore.db import connect
from hubstore.identity import hub_name
from hubstore.lookups import _key_person
from hubstore.memory import _fresh, _mark, _memory_name, _memory_scope, _stale_days
from hubstore.memory_tidy import TIDY_LIMIT, _all_memories, tidy_queue
from hubstore.notify_send import notify_event
from hubstore.policy import Forbidden
from hubstore.routines import _zone
from hubstore.teamwork import hub_mode
from hubstore.users import RANK, _effective, _projects_of
from hubstore.webhooks import _wh_wanted

MC_WEEKDAYS=('Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday')
MC_PEOPLE=('off','on')
MC_DEFAULT=dict(on=False,weekday=0,hour=9,minute=0,tz='UTC',utc_offset=None,send_empty=False,people='off',last=0.0)
MC_LOG_DAYS=180; MC_LOG_MAX=2000    # checks kept
MC_RECENT=12                         # checks shown
MC_NAMES=3                           # memory names a summary gives
MC_TZ_MAX=64
MC_WORDS=dict(same_name=('shares a name with other text','share a name with other text'),similar=('looks like another memory','look like another memory'),
 stale=('not touched lately','not touched lately'),never_found=('never found by a search','never found by a search'))

with connect() as c:
 c.execute('''CREATE TABLE IF NOT EXISTS memory_check_log(id INTEGER PRIMARY KEY,run TEXT NOT NULL,person TEXT NOT NULL DEFAULT '',at REAL NOT NULL,
  total INTEGER NOT NULL DEFAULT 0,counts TEXT NOT NULL DEFAULT '{}',names TEXT NOT NULL DEFAULT '[]',title TEXT NOT NULL,body TEXT NOT NULL,
  sent INTEGER NOT NULL DEFAULT 0,manual INTEGER NOT NULL DEFAULT 0)''')
 c.execute('CREATE INDEX IF NOT EXISTS memory_check_log_at ON memory_check_log(at)')
 c.execute('CREATE INDEX IF NOT EXISTS memory_check_log_person ON memory_check_log(person,at)')
 c.execute('CREATE TABLE IF NOT EXISTS memory_check_people(user TEXT PRIMARY KEY,enabled INTEGER NOT NULL,updated REAL NOT NULL)')
 c.execute('BEGIN IMMEDIATE')
 # Once: the 'memories' alert reaches every alert destination made before it, the owner's and people's own (as usage_alerts.py did for 'usage').
 # The check is off until the owner turns it on, so nobody gets it before then.
 if not c.execute("SELECT 1 FROM meta WHERE key='notify_memories'").fetchone():
  for _t in ('notify_targets','notify_person_targets'):
   for r in c.execute(f'SELECT id,events FROM {_t}').fetchall():
    try: had=json.loads(r['events'])
    except ValueError: continue
    if isinstance(had,list) and 'memories' not in had: c.execute(f'UPDATE {_t} SET events=? WHERE id=?',(json.dumps(had+['memories']),r['id']))
  c.execute("INSERT INTO meta(key,value) VALUES('notify_memories','[\"memories\"]')")
 c.execute('COMMIT')

# ---- settings ----------------------------------------------------------------------------------------------------------------------------
def _mc_conf(c):
 r=c.execute("SELECT value FROM meta WHERE key='memory_check'").fetchone()
 conf=dict(MC_DEFAULT)
 if r:
  try: saved=json.loads(r[0])
  except ValueError: saved={}
  if isinstance(saved,dict): conf.update({k:saved[k] for k in MC_DEFAULT if k in saved})
 return conf
def _mc_conf_set(c,conf):
 c.execute("INSERT INTO meta(key,value) VALUES('memory_check',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(json.dumps(conf,sort_keys=True),))
def _multi(c): return hub_mode(c)=='multi'
def _whole(v,name,low,high):
 if isinstance(v,bool) or not isinstance(v,int) or not low<=v<=high: raise ValueError(f'{name} must be a whole number from {low} to {high}')
 return v
def _flag(v,name):
 if not isinstance(v,bool): raise ValueError(f'{name} must be true or false')
 return v
def _slot(conf,zone,day):
 return datetime.datetime(day.year,day.month,day.day,int(conf['hour']),int(conf['minute']),tzinfo=zone).timestamp()
def _mc_due(conf,now):
 """The latest weekly time at or before now (a Unix time), in the check's own zone."""
 zone=_zone(conf.get('tz') or 'UTC',conf.get('utc_offset'))[0]
 today=datetime.datetime.fromtimestamp(now,zone).date()
 for k in range(15):
  day=today-datetime.timedelta(days=k)
  if day.weekday()==int(conf['weekday']):
   due=_slot(conf,zone,day)
   if due<=now: return due
 return None
def _mc_next(conf,now):
 """The next weekly time after now."""
 zone=_zone(conf.get('tz') or 'UTC',conf.get('utc_offset'))[0]
 today=datetime.datetime.fromtimestamp(now,zone).date()
 for k in range(15):
  day=today+datetime.timedelta(days=k)
  if day.weekday()==int(conf['weekday']):
   due=_slot(conf,zone,day)
   if due>now: return due
 return None
def _mc_when(conf):
 """The schedule in words: 'Mondays at 09:00 (America/Chicago)'."""
 return f"{MC_WEEKDAYS[int(conf['weekday'])]}s at {int(conf['hour']):02d}:{int(conf['minute']):02d} ({_zone(conf.get('tz') or 'UTC',conf.get('utc_offset'))[1]})"
def _mc_view(c,conf,now):
 multi=_multi(c)
 out={k:conf[k] for k in ('on','weekday','hour','minute','tz','utc_offset','send_empty','people')}
 out.update(when=_mc_when(conf),next=_mc_next(conf,now) if conf['on'] else None,multi=multi,weekdays=list(MC_WEEKDAYS),
  zone_note=_zone(conf.get('tz') or 'UTC',conf.get('utc_offset'))[2])
 if multi: out['people_getting']=len(_mc_people(c,conf)) if conf['on'] and conf['people']=='on' else 0
 return out
def memory_check_settings():
 """Admin (portal): the weekly memory check's settings (on, weekday 0 Monday to 6 Sunday, hour, minute, tz, send_empty and, on a hub for more
 than one person, people), when it runs next, its schedule in words, and the latest check. It only proposes: memories are kept, changed or
 deleted by people, never by the check."""
 now=time.time()
 with connect() as c:
  conf=_mc_conf(c); out=_mc_view(c,conf,now)
  r=c.execute("SELECT * FROM memory_check_log WHERE person='' ORDER BY at DESC,id DESC LIMIT 1").fetchone()
  out['latest']=_mc_row(c,r) if r else None
 return out
def memory_check_settings_set(on: bool | None=None,weekday: int | None=None,hour: int | None=None,minute: int | None=None,tz: str | None=None,
                              utc_offset: int | None=None,send_empty: bool | None=None,people: str | None=None):
 """Admin (portal): change the weekly memory check. on: run it every week. weekday 0 (Monday) to 6 (Sunday), hour 0-23, minute 0-59, tz: an
 IANA time zone name such as America/Chicago (utc_offset, minutes east of UTC, is used where the hub has no time zone data). send_empty: also
 send a summary when nothing is found. people (a hub for more than one person): on gives each person their own check of the memories they may
 change, on their own alert destinations and page. Turning it on or changing the day or time starts from the next time, never a past one."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  conf=_mc_conf(c); was=(conf['on'],conf['weekday'],conf['hour'],conf['minute'],conf['tz'],conf['utc_offset'])
  if on is not None: conf['on']=_flag(on,'on')
  if weekday is not None: conf['weekday']=_whole(weekday,'weekday',0,6)
  if hour is not None: conf['hour']=_whole(hour,'hour',0,23)
  if minute is not None: conf['minute']=_whole(minute,'minute',0,59)
  if tz is not None:
   if not isinstance(tz,str) or not tz.strip() or len(tz)>MC_TZ_MAX or not all(ch.isalnum() or ch in '_+-/' for ch in tz.strip()):
    raise ValueError('tz must be a time zone name such as Europe/Berlin or America/New_York, or UTC')
   conf['tz']=tz.strip()
  if utc_offset is not None: conf['utc_offset']=_whole(utc_offset,'utc_offset',-840,840)
  if send_empty is not None: conf['send_empty']=_flag(send_empty,'send_empty')
  if people is not None:
   if people not in MC_PEOPLE: raise ValueError('people must be off or on')
   conf['people']=people
  if (conf['on'],conf['weekday'],conf['hour'],conf['minute'],conf['tz'],conf['utc_offset'])!=was: conf['last']=time.time()   # never a past week's time
  _mc_conf_set(c,conf)
  c.execute('COMMIT')
 return memory_check_settings()

# ---- one check -----------------------------------------------------------------------------------------------------------------------------
def _plural(n,one,many=None): return f"{n} {one if n==1 else (many or one+'s')}"
def _mc_text(q,person=False):
 """(title, body, names) for a queue: the counts in words and the first few names, within an alert's length (notify_send NT_BODY_MAX)."""
 title=f'{hub_name()}: weekly memory check'
 total=q['total']; names=[i['name'] for i in q['items'][:MC_NAMES]]
 if not total:
  return title,('Nothing to check this week: none of your memories is stale, unused or doubled up.' if person else
   'Nothing to check this week: no memory is stale, unused or doubled up.'),names
 parts=[f"{n} {MC_WORDS[r][0 if n==1 else 1]}" for r in ('same_name','similar','stale','never_found') for n in (q['counts'].get(r,0),) if n]
 where='your page, Memories to check' if person else 'Memories, Memories to check'
 body=(f"{_plural(total,'memory','memories')} to check: {', '.join(parts)}. First: {', '.join(names)}. Keep, edit or delete them on {where}; "
       'nothing is removed until you do.')
 return title,body,names
def _mc_people(c,conf):
 """The people who get their own check now: a hub for more than one person, people on, the person enabled and not turned off by them."""
 if not (_multi(c) and conf['people']=='on'): return []
 off={r[0] for r in c.execute('SELECT user FROM memory_check_people WHERE enabled=0')}
 return [dict(r) for r in c.execute('SELECT * FROM users WHERE disabled IS NULL ORDER BY name') if r['id'] not in off]
def _mc_scope(c,person):
 """The memories a person may change, as _all_memories rows: their projects where they are at least a member, and the hub-wide ones for a
 hub-wide maintainer."""
 mine=_projects_of(c,person,'member'); maint=person['role']=='maintainer'
 return [m for m in _all_memories(c) if (m['hub_wide'] and maint) or (not m['hub_wide'] and m['project_id'] in mine)]
def _mc_queue(c,person=None,limit=TIDY_LIMIT):
 days=_stale_days(c)
 rows=_all_memories(c) if person is None else _mc_scope(c,person)
 return tidy_queue(_fresh(c,rows,days),days,limit)
def _mc_log(c,run,person,now,q,title,body,names,sent,manual):
 c.execute('INSERT INTO memory_check_log(run,person,at,total,counts,names,title,body,sent,manual) VALUES(?,?,?,?,?,?,?,?,?,?)',
  (run,person,now,q['total'],json.dumps(q['counts'],sort_keys=True),json.dumps(names),title,body,int(bool(sent)),int(bool(manual))))
def _mc_hook(c,now,q,title,manual):
 if 'memories' not in _wh_wanted(c): return
 d=dict(total=q['total'],counts=q['counts'],stale_days=q['stale_days'],never_days=q['never_days'],title=title,at=now,manual=bool(manual))
 c.execute('INSERT INTO webhook_events(at,type,project,data) VALUES(?,?,?,?)',(now,'memory.check','',json.dumps(d,sort_keys=True,ensure_ascii=False,default=str)))
def _mc_run(now,manual=False,people=True):
 """Run the check: the owner's (every memory) and, when on, each person's own. Alerts are queued after the rows are written."""
 run=secrets.token_hex(6); sends=[]
 with connect() as c:
  conf=_mc_conf(c); q=_mc_queue(c)
  title,body,names=_mc_text(q)
  send=bool(q['total']) or conf['send_empty'] or manual
  theirs=[]
  if people:
   for person in _mc_people(c,conf):
    pq=_mc_queue(c,person,MC_NAMES)
    if pq['total']: theirs.append((person,pq)+_mc_text(pq,True))
 sent=notify_event('memories',title,body,open='#settings/skills') if send else False
 for person,pq,pt,pb,pn in theirs: sends.append((person,pq,pt,pb,pn,notify_event('memories',pt,pb,people=(person['id'],),only_people=True,open='#settings/skills')))
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  _mc_log(c,run,'',now,q,title,body,names,sent,manual)
  for person,pq,pt,pb,pn,ok in sends: _mc_log(c,run,person['id'],now,pq,pt,pb,pn,ok,manual)
  if send: _mc_hook(c,now,q,title,manual)
  c.execute('COMMIT')
 return dict(run=run,title=title,body=body,total=q['total'],counts=q['counts'],names=names,sent=sent,people_sent=len(sends))
def _mc_tidy(c,now):
 c.execute('DELETE FROM memory_check_log WHERE at<?',(now-MC_LOG_DAYS*86400,))
 top=c.execute('SELECT coalesce(max(id),0) FROM memory_check_log').fetchone()[0]
 c.execute('DELETE FROM memory_check_log WHERE id<=?',(top-MC_LOG_MAX,))
def memory_check_tick(now=None):
 """Background (hubweb/maintenance.py, with the daily digest): run the weekly check once its time has come this week. Returns what was run,
 or None."""
 now=time.time() if now is None else now
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  _mc_tidy(c,now)
  conf=_mc_conf(c)
  if not conf['on']: c.execute('COMMIT'); return None
  due=_mc_due(conf,now)
  if due is None or float(conf.get('last') or 0)>=due: c.execute('COMMIT'); return None
  conf['last']=now; _mc_conf_set(c,conf)
  c.execute('COMMIT')
 return _mc_run(now)
def memory_check_now():
 """Admin (portal): run the check now and send the owner's summary to the alert destinations that chose 'memories' (even when it finds
 nothing), and show it. People's own checks wait for the weekly time. sent is false when alerts are off or no destination chose it."""
 return _mc_run(time.time(),manual=True,people=False)
def _mc_row(c,r,names=None):
 out=dict(at=r['at'],total=r['total'],counts=json.loads(r['counts'] or '{}'),names=json.loads(r['names'] or '[]'),title=r['title'],body=r['body'],
  sent=bool(r['sent']),manual=bool(r['manual']))
 if not r['person']: out['people_sent']=c.execute("SELECT count(*) FROM memory_check_log WHERE run=? AND person!='' AND sent=1",(r['run'],)).fetchone()[0]
 return out
def memory_check_log(limit: int=MC_RECENT):
 """Admin (portal): the latest checks, newest first: when, what was found (counts and the first names), the summary and whether it was sent,
 and on a hub for more than one person how many people got their own. Kept MC_LOG_DAYS days."""
 if isinstance(limit,bool) or not isinstance(limit,int): raise ValueError('limit must be a whole number')
 limit=max(1,min(limit,100))
 with connect() as c:
  return [_mc_row(c,r) for r in c.execute("SELECT * FROM memory_check_log WHERE person='' ORDER BY at DESC,id DESC LIMIT ?",(limit,)).fetchall()]

# ---- a person's own page (hubweb/sso_ops.py: me_memory_check, me_memory_check_set, me_memory_keep) ------------------------------------------
def _me(c,key):
 user=_key_person(c,key) if isinstance(key,str) and key and key!='web' else ''
 if not user: raise Forbidden('Your own memory check is for people signed in on their own page')
 r=c.execute('SELECT * FROM users WHERE id=?',(user,)).fetchone()
 if not r or r['disabled']: raise Forbidden('Your account is turned off on this hub')
 return dict(r)
def _me_shown(c,conf):
 if not _multi(c): return "Memories are checked on the owner's portal on a one-person hub."
 if not conf['on']: return "The hub's owner has not turned on the weekly memory check."
 if conf['people']!='on': return "The hub's owner checks the memories; people do not get their own check on this hub."
 return ''
def me_memory_check_of(key,limit=TIDY_LIMIT):
 """A person's own page: whether they get the weekly check, when it runs, their latest summaries, and their own queue now (the memories they
 may change: their projects where they are at least a member, and the hub-wide ones for a hub-wide maintainer)."""
 now=time.time()
 with connect() as c:
  me=_me(c,key); conf=_mc_conf(c); why=_me_shown(c,conf)
  if why: return dict(shown=False,why=why)
  row=c.execute('SELECT enabled FROM memory_check_people WHERE user=?',(me['id'],)).fetchone()
  q=_mc_queue(c,me,max(1,min(int(limit),200)))
  recent=[_mc_row(c,r) for r in c.execute('SELECT * FROM memory_check_log WHERE person=? ORDER BY at DESC,id DESC LIMIT ?',(me['id'],MC_RECENT)).fetchall()]
  for r in recent: r.pop('people_sent',None)
 return dict(shown=True,on=not row or bool(row['enabled']),when=_mc_when(conf),next=_mc_next(conf,now),queue=q,recent=recent,
  note='Only memories you may change are checked: those of your projects where you are a member or maintainer'+
   (', and the hub-wide ones.' if me['role']=='maintainer' else '.')+' It never deletes anything; you keep, edit or delete them.')
def me_memory_check_set_of(key,on):
 """A person turns their own weekly check off, or back on."""
 on=_flag(on,'on')
 with connect() as c:
  me=_me(c,key); why=_me_shown(c,_mc_conf(c))
  if why: raise Forbidden(why)
  c.execute('INSERT INTO memory_check_people(user,enabled,updated) VALUES(?,?,?) ON CONFLICT(user) DO UPDATE SET enabled=excluded.enabled,updated=excluded.updated',
   (me['id'],int(on),time.time()))
 return dict(on=on)
def me_memory_keep_of(key,project_id,name,hub_wide=False):
 """A person marks one of the memories they may change still true (the owner's Keep, memory_review): it leaves their check until it is saved
 again or the stale period passes."""
 name=_memory_name(name); _memory_scope(project_id,hub_wide)
 with connect() as c:
  me=_me(c,key)
  if not _multi(c): raise Forbidden("Memories are checked on the owner's portal on a one-person hub.")
  if hub_wide:
   if me['role']!='maintainer': raise Forbidden('Only the owner and hub-wide maintainers keep hub-wide memories')
   found=c.execute('SELECT 1 FROM hub_memories WHERE name=?',(name,)).fetchone()
  else:
   if RANK.get(_effective(c,me,project_id),0)<RANK['member']: raise Forbidden('You may keep memories only in projects where you are a member or maintainer')
   found=c.execute('SELECT 1 FROM memories WHERE project=? AND name=?',(project_id,name)).fetchone()
  if not found: raise ValueError('Memory not found')
  _mark(c,'*' if hub_wide else project_id,[name],'reviewed')
 return {'reviewed':True}
