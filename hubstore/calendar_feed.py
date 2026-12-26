"""A calendar feed of what runs next (hub 1.255.0; docs/week.md): an address that a calendar app reads, with what the week shows (hubstore/week.py) as
events, for the next 14 days. hubweb/calendar_web.py answers it, hubweb/calendar_ops.py holds the portal's operations.

- Off until an owner makes one, each owner their own at most. The address holds a random token (cal_..., 256 bits) and opens without a sign-in, since a
  calendar's provider reads it. Only its SHA-256 is kept, so the address is shown once: a new one replaces it, and the old one stops at once.
- Without "show the names" an event says one of a few fixed words (CF_TITLES) and when, nothing else. With it, the names of routines, flows, scheduled tests
  and projects too, cleaned of what looks like a secret, of characters nobody sees and of text that reads like an instruction to an agent.
  Never, either way: the words of a quick task or of a task for a person ("A task is due"), a board task's title, a computer's name, a reason, a note, a link, the hub's own name or address.
  The week is read as someone who is no owner, so a change there cannot let the words of a quick task in here.
- It stops when it is turned off, when its owner is offboarded or is no owner any more, and on the demo hub. While the stop switch is on, it is empty:
  nothing starts then. The switch for share links is another thing and does not touch it.
- What it answers is worked out at most every 5 minutes. Reading it changes nothing but when it was last read. New table only."""
import datetime, hashlib, hmac, re, secrets, threading, time
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.redact import redact
from hubstore import planted as _pt

CF_TOKEN='cal_'
CF_TOKEN_RE=re.compile(r'cal_[A-Za-z0-9_-]{40,64}')
CF_DAYS=14
CF_MAX=500        # events in one answer, the nearest first
CF_EACH=8         # runs of one thing in one day shown one by one; more are one event with their number
CF_LONG=30*60     # how long an event is when nothing says how long it takes
CF_EVERY=300      # seconds an answer is kept
CF_READ_EVERY=60  # seconds between two notes of when it was read
CF_NAME=80
CF_TITLES=dict(routine='Routine',flow='Flow',test='Scheduled test',window='Work may start by itself',update='The hub may update',later='Sent later',task='Board task',person='A task is due')
CF_OTHER='Something planned'
_CF_KEPT={}; _CF_LOCK=threading.Lock()   # owner: (hash, names, tz, worked out at, text)

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS calendar_feeds(owner TEXT PRIMARY KEY,hash TEXT NOT NULL UNIQUE,salt TEXT NOT NULL,names INTEGER NOT NULL DEFAULT 0,
  tz TEXT NOT NULL DEFAULT '',utc_offset INTEGER,made REAL NOT NULL,read_at REAL);
 ''')

def _cf_hash(token): return 'calendar:'+hashlib.sha256(token.encode()).hexdigest()
def _cf_view(r): return dict(on=bool(r),names=bool(r and r['names']),made=r['made'] if r else None,read_at=r['read_at'] if r else None,tz=r['tz'] if r else '',titles=list(CF_TITLES.values()),days=CF_DAYS)
def _cf_zone(tz,utc_offset):
 from hubstore.routines import TZ_RE
 if not isinstance(tz,str) or (tz and not TZ_RE.fullmatch(tz)): raise ValueError('tz is a time zone name such as Europe/Berlin')
 if utc_offset is not None and (isinstance(utc_offset,bool) or not isinstance(utc_offset,int) or not -840<=utc_offset<=840): raise ValueError('utc_offset is minutes east of UTC')
 return tz,utc_offset
def _cf_names(v):
 if not isinstance(v,bool): raise ValueError('names must be true or false')
 return int(v)
def _cf_row(c,owner): return c.execute('SELECT * FROM calendar_feeds WHERE owner=?',(owner,)).fetchone()
def _cf_token(): return CF_TOKEN+secrets.token_urlsafe(32)
def _cf_made(r,token): return dict(_cf_view(r),path='remote/calendar/'+token+'.ics')

# ---- the owner's side (hubweb/calendar_ops.py); owner is '' for the hub's own account, else a co-owner's id ---------------------------------------
def calendar_feed_of(owner):
 with connect() as c: return _cf_view(_cf_row(c,owner))
def calendar_feed_make_of(owner,names,tz,utc_offset):
 names=_cf_names(names); tz,utc_offset=_cf_zone(tz,utc_offset); token=_cf_token()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if _cf_row(c,owner): raise ValueError('You already have a calendar address. Make a new address to replace it, or turn it off first')
  c.execute('INSERT INTO calendar_feeds(owner,hash,salt,names,tz,utc_offset,made,read_at) VALUES(?,?,?,?,?,?,?,NULL)',(owner,_cf_hash(token),secrets.token_hex(16),names,tz,utc_offset,time.time()))
  return _cf_made(_cf_row(c,owner),token)
def _cf_must(c,owner):
 c.execute('BEGIN IMMEDIATE'); r=_cf_row(c,owner)
 if not r: raise ValueError('There is no calendar address: make one first')
 return r
def calendar_feed_renew_of(owner):
 token=_cf_token()
 with connect() as c:
  _cf_must(c,owner); c.execute('UPDATE calendar_feeds SET hash=?,made=?,read_at=NULL WHERE owner=?',(_cf_hash(token),time.time(),owner))
  return _cf_made(_cf_row(c,owner),token)
def calendar_feed_names_of(owner,names):
 names=_cf_names(names)
 with connect() as c:
  _cf_must(c,owner); c.execute('UPDATE calendar_feeds SET names=? WHERE owner=?',(names,owner))
  return _cf_view(_cf_row(c,owner))
def calendar_feed_off_of(owner):
 with connect() as c: c.execute('DELETE FROM calendar_feeds WHERE owner=?',(owner,))
 _CF_KEPT.pop(owner,None)
 return _cf_view(None)
def cf_forget_person(c,user):
 """Inside offboarding and deleting a person: their address stops for good."""
 c.execute('DELETE FROM calendar_feeds WHERE owner=?',(user,)); _CF_KEPT.pop(user,None)

# ---- what the address answers (hubweb/calendar_web.py) ---------------------------------------------------------------------------------------------
def _cf_find(c,token):
 """The feed this token opens now, else None. An owner who is none any more loses it for good: making them owner again does not open it again."""
 if not isinstance(token,str) or not CF_TOKEN_RE.fullmatch(token): return None
 r=c.execute('SELECT * FROM calendar_feeds WHERE hash=?',(_cf_hash(token),)).fetchone()
 if not r or not r['owner']: return r
 from hubstore.admins import _role
 from hubstore.lookups import _multi_user
 from hubstore.preview_open import _paused
 if _role(c,r['owner'])=='owner': return None if _paused(c,r['owner']) else r
 if _multi_user(c): cf_forget_person(c,r['owner'])   # on a hub that is for one person right now it only waits
 return None
def calendar_text(token):
 """The calendar behind this address as text, or None when the address opens nothing."""
 from hubstore import demo
 from hubstore.guardrails import _stop
 if demo.on(): return None
 now=time.time()
 with connect() as c:
  r=_cf_find(c,token)
  if not r: return None
  r=dict(r); stopped=bool(_stop(c))
  if not r['read_at'] or now-r['read_at']>=CF_READ_EVERY: c.execute('UPDATE calendar_feeds SET read_at=? WHERE owner=? AND hash=?',(now,r['owner'],r['hash']))
 if stopped: return calendar_ics([],now)
 want=(r['hash'],r['names'],r['tz'])
 with _CF_LOCK:   # one at a time: two readers at once work it out once
  now=time.time(); kept=_CF_KEPT.get(r['owner'])
  if kept and kept[0]==want and 0<=now-kept[1]<CF_EVERY: return kept[2]
  text=calendar_ics(_cf_events(r,now),now)
  if len(_CF_KEPT)>50: _CF_KEPT.clear()
  _CF_KEPT[r['owner']]=(want,now,text)
 return text
def _cf_said(name):
 """A name somebody typed, as one short clean line, or '' when it is empty or reads like an instruction to an agent that looks at the calendar."""
 s=' '.join(''.join(ch if ch.isprintable() and not _pt._UNSEEN.match(ch) else ' ' for ch in redact(str(name or '')[:400])).split())
 if not s or _pt.find(s,'memory'): return ''
 return _cut(s,CF_NAME)
def _cf_title(i,names):
 """The words of an event. Only what this returns, and a number of runs, ever goes in the feed as text."""
 kind=CF_TITLES.get(i['kind'],CF_OTHER)
 if not names or i['kind']=='person': return kind   # 1.262.0: a task for a person says no more than that, with the names shown too
 name=_cf_said(i['name']) if i['kind'] in ('routine','flow','test') or (i['kind']=='later' and i.get('saved')) else ''   # never a quick task's words or a board task's title
 project=_cf_said(i['project_name']); return kind+(': '+name if name else '')+(' ('+project+')' if project else '')
def _cf_events(r,now):
 """[(steady id, starts, ends, words)] of the next days, the nearest first."""
 from hubstore.week import week_runs
 w=week_runs(tz=r['tz'],utc_offset=r['utc_offset'],days=CF_DAYS,_actor=dict(role='auditor',user='',feed=True))   # as someone who sees no words of a quick task
 key=r['salt'].encode(); names=bool(r['names']); out={}
 uid=lambda *a: hmac.new(key,'\n'.join(str(x) for x in a).encode(),hashlib.sha256).hexdigest()[:40]
 for day in w['days']:
  for i in day['items']:
   k,words=i['kind'],_cf_title(i,names)
   if i['count']>CF_EACH:
    out[uid(k,i['id'],day['date'],'many')]=(i['at'],i['at']+CF_LONG,f"{words}, {i['count']} {'more times today' if day['date']==w['today'] else 'times that day'}"); continue
   for t in i['times']:
    if i.get('all_day'): t+=9*3600   # a day without a time: at nine, when its person is reminded
    until=i.get('until')
    # What has one time (sent later, not before) keeps its id when that time is moved; a window that is open now starts "now" at every reading
    id=uid(k,i['id']) if k in ('later','task','person') else uid(k,i['id'],'until',int(until)) if until else uid(k,i['id'],'due') if t<=w['now']+1 else uid(k,i['id'],int(t))
    out[id]=(t,until if until and until>t else t+CF_LONG,words)
 return sorted(((id,*v) for id,v in out.items()),key=lambda e:(e[1],e[0]))[:CF_MAX]
def _cf_time(t): return datetime.datetime.fromtimestamp(int(t),datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
def _cf_escaped(s): return s.replace('\\','\\\\').replace(';','\\;').replace(',','\\,').replace('\r\n','\\n').replace('\n','\\n').replace('\r','\\n')
def _cf_fold(line):
 """A line as RFC 5545 has it: at most 75 bytes, the rest on lines that start with a space, never cut inside a character."""
 out=[]; now=''; size=0
 for ch in line:
  n=len(ch.encode('utf-8','replace'))
  if size+n>75: out.append(now); now=' '; size=1
  now+=ch; size+=n
 return '\r\n'.join(out+[now])
def calendar_ics(events,now):
 """The text of a calendar. Times are in UTC, so a clock change needs no rule here: each run was worked out in its own time zone."""
 lines=['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//AI Workspace Hub//What runs next//EN','CALSCALE:GREGORIAN','METHOD:PUBLISH','X-WR-CALNAME:What runs next',
  'REFRESH-INTERVAL;VALUE=DURATION:PT1H','X-PUBLISHED-TTL:PT1H']
 if not events: lines+=['BEGIN:VTIMEZONE','TZID:Etc/UTC','BEGIN:STANDARD','DTSTART:19700101T000000','TZOFFSETFROM:+0000','TZOFFSETTO:+0000','END:STANDARD','END:VTIMEZONE']   # a calendar holds at least one part
 for id,start,end,words in events:
  lines+=['BEGIN:VEVENT',f'UID:{id}',f'DTSTAMP:{_cf_time(now)}',f'DTSTART:{_cf_time(start)}',f'DTEND:{_cf_time(max(end,start+60))}','SUMMARY:'+_cf_escaped(words),'TRANSP:TRANSPARENT','END:VEVENT']
 return '\r\n'.join(_cf_fold(x) for x in lines+['END:VCALENDAR'])+'\r\n'
