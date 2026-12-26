"""Send it later (hub 1.242.0; docs/send-later.md): a quick task, or a saved prompt, that goes out once at a time you pick or when an agent's usage
limit resets, and board tasks that do not go out before a time.

- A quick task kept for later is an ordinary quick task from the portal (prompt_handoff_create) when its time comes, so the computer there asks its
  person as always; a saved prompt goes the way Send now sends it, with its words as they are then. Only owners make them, in the portal.
- One look every 30 seconds (later_tick, in the routines' background thread) takes what is due, each once: its row is marked before it is sent.
- When the hub was off at that time, it goes out when the hub is back, up to LATE_MAX later; after that it is not sent and waits for you, with one
  alert. The row says which it was. While every agent is stopped it waits the same way.
- "When the limit resets" is the time the board already knows (usage_levels and usage_reports: what each agent's own usage says). If the agent
  is still out of usage when that time comes, it moves on to the next reset, at most RESET_MAX in all.
- A board task or item with "not before" (board_not_before, made in hubstore/board.py beside board_paused) stays in To do until then; the board's hand-out asks not_before_wait beside a pause.
Own tables; plain SQL (SQLite and PostgreSQL). An older hub ignores them after a rollback: nothing is sent, and tasks go out as they come."""
import datetime, secrets, time
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.holds import rt_days
from hubstore.settings import NAME_RE

LATER_MAX=100; LATER_AHEAD=90*86400; LATE_MAX=12*3600; LATE_SAY=600; LATER_STUCK=900; RESET_MAX=8*86400; RESET_GRACE=60
LATER_KEEP=30*86400; LATER_SHOWN=7*86400; LATER_WORDS=400   # what a list shows of each one's words
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS later_sends(id TEXT PRIMARY KEY,kind TEXT NOT NULL DEFAULT 'at',at REAL NOT NULL,tz TEXT NOT NULL DEFAULT '',routine TEXT NOT NULL DEFAULT '',
  prompt TEXT NOT NULL DEFAULT '',target TEXT NOT NULL DEFAULT '',agent TEXT NOT NULL DEFAULT '',limit_agent TEXT NOT NULL DEFAULT '',state TEXT NOT NULL,detail TEXT NOT NULL DEFAULT '',
  held TEXT NOT NULL DEFAULT '',handoff TEXT NOT NULL DEFAULT '',by_name TEXT NOT NULL DEFAULT '',created REAL NOT NULL,updated REAL NOT NULL,sent REAL);
 CREATE INDEX IF NOT EXISTS later_sends_due ON later_sends(state,at);
 ''')

# ---- when a limit resets -----------------------------------------------------------------------------------------------------------------------
def _ls_resets(c,target,agent,now):
 """The usage resets the hub knows for a target and agent ('' for any): [{agent, at, out, left}], those out of usage first, then the soonest. out:
 the agent has too little left now, and `at` is when all of it is back; else `at` is when its first window resets."""
 from hubstore.board import _levels, _out_keys, _settings
 from hubstore.lookups import _multi_user
 keys={target,*_out_keys(c,target)} if target and not target.startswith('auto') else None; low=_settings(c)['min_left']; got={}
 def rows(only):
  for (t,a),vals in _levels(c,now).items():
   if (only is None or t in only) and (not agent or a==agent):
    for left,resets,_,_,_ in vals:
     if resets: got.setdefault(a,[]).append((left,resets))
  for r in c.execute('SELECT device,agent,resets FROM usage_reports WHERE resets>?',(now,)).fetchall():
   if (only is None or r['device'] in only) and (not agent or r['agent']==agent): got.setdefault(r['agent'],[]).append((0.0,r['resets']))
 rows(keys)
 if not got and keys is not None and not _multi_user(c): rows(None)   # one person, one plan: what another computer reported holds here too
 out=[]
 for a,vals in got.items():
  gone=[x for x in vals if x[0]<low]
  out.append(dict(agent=a,at=max(x[1] for x in gone) if gone else min(x[1] for x in vals),out=bool(gone),left=round(min(x[0] for x in vals))))
 return sorted(out,key=lambda x:(not x['out'],x['at']))
def later_options(to: str='',agent: str=''):
 """Admin (portal): the usage resets known for a quick task's target and agent, for "When its limit resets": [{agent, at, out, left}], those that are
 out of usage first."""
 from hubstore.prompt_handoffs import _auto, _target
 if not isinstance(to,str) or not isinstance(agent,str): raise ValueError('to and agent are text')
 with connect() as c: return dict(now=time.time(),resets=_ls_resets(c,'auto' if _auto(to) is not None else _target(c,to,'web'),agent.strip(),time.time())[:8])

# ---- keeping one ---------------------------------------------------------------------------------------------------------------------------------
def _ls_get(c,id):
 r=c.execute('SELECT * FROM later_sends WHERE id=?',(id,)).fetchone() if isinstance(id,str) and id else None
 if not r: raise ValueError('That is not kept for later any more')
 return r
def _ls_when(c,kind,at,target,agent,now):
 """(at, limit_agent) checked. kind at: a time from now to 90 days ahead; reset: the next reset known for the target and agent."""
 if kind=='reset':
  got=_ls_resets(c,target,agent,now)
  if not got: raise ValueError('The hub does not know when that limit resets: no computer reported it. Pick a time instead')
  return got[0]['at']+RESET_GRACE,got[0]['agent']
 if kind!='at': raise ValueError('kind is at (a time) or reset (when the limit resets)')
 if isinstance(at,bool) or not isinstance(at,(int,float)) or at!=at: raise ValueError('Pick a day and a time')
 if at<now-60: raise ValueError('That time has passed: pick a later one, or send it now')
 if at>now+LATER_AHEAD: raise ValueError('Pick a time in the next 90 days')
 return float(at),''
def _ls_task(c,prompt,to,agent):
 """A quick task's words and target as prompt_handoff_create will take them, checked now and not at 22:00."""
 from hubstore.prompt_handoffs import PROMPT_MAX, _auto, _target
 if not isinstance(prompt,str) or not prompt.strip(): raise ValueError('The prompt is empty')
 if len(prompt)>PROMPT_MAX: raise ValueError(f'The prompt is limited to {PROMPT_MAX} characters')
 if not isinstance(agent,str) or (agent.strip() and not NAME_RE.fullmatch(agent.strip())): raise ValueError('agent must be a short name such as codex')
 from hubstore.board import _LONE
 needs=_auto(to); return _LONE.sub(chr(0xfffd),prompt),('auto'+(':'+','.join(needs) if needs else '')) if needs is not None else _target(c,to,'web'),agent.strip()
def _ls_tz(tz):
 from hubstore.routines import TZ_RE
 if not isinstance(tz,str) or (tz and not TZ_RE.fullmatch(tz)): raise ValueError('tz is a time zone name such as Europe/Berlin')
 return tz
def _ls_view(c,r,now,whole=True):
 from hubstore.routines import _target_text
 t=c.execute('SELECT name,target,agent FROM routines WHERE id=?',(r['routine'],)).fetchone() if r['routine'] else None
 h=c.execute('SELECT status FROM prompt_handoffs WHERE id=?',(r['handoff'],)).fetchone() if r['handoff'] else None
 words=' '.join(r['prompt'].split()); target=t['target'] if t else r['target']
 return dict(id=r['id'],kind=r['kind'],at=r['at'],tz=r['tz'],routine=r['routine'],name=t['name'] if t else 'A saved prompt that was deleted' if r['routine'] else _cut(words,80),prompt=r['prompt'] if whole else _cut(r['prompt'],LATER_WORDS),prompt_length=len(r['prompt']),
  to=target,to_label=_target_text(c,target) if target else 'any computer or app',agent=t['agent'] if t else r['agent'],limit_agent=r['limit_agent'],state=r['state'],detail=r['detail'] or (r['held'] if r['state']=='waiting' else ''),
  handoff=r['handoff'],status=h['status'] if h else '',by=r['by_name'],created=r['created'],updated=r['updated'],sent=r['sent'],due=r['state']=='waiting' and r['at']<=now)
def send_later(prompt: str='',to: str='',agent: str='',routine: str='',kind: str='at',at: float | None=None,tz: str='',values: dict | None=None,_actor=None):
 """Admin (portal): keep a quick task (prompt, to, agent, as prompt_handoff_send takes them) or a saved prompt (routine: its id; its words are read
 when it goes) and send it once: kind at, at a time (at: seconds since 1970, up to 90 days ahead; tz: the zone you picked it in), or kind reset, when
 the usage limit of that agent there resets, as far as the hub knows it. values (1.244.0): the answers for a saved prompt with blanks: the finished text
 is kept, and that is what goes."""
 from hubstore.secret_checks import secret_gate, with_secrets
 found=secret_gate('handoffs','web',dict(prompt=prompt)) if isinstance(prompt,str) and prompt.strip() and not routine else {}   # your own words: warned only
 now=time.time(); tz=_ls_tz(tz)
 from hubstore.admins import admin_name
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if routine:
   t=c.execute('SELECT target,agent FROM routines WHERE id=?',(routine,)).fetchone()
   if not t: raise ValueError('No such routine')
   from hubstore.prompt_blanks import pb_later
   prompt,target,agent=pb_later(c,routine,values,_actor),t['target'],t['agent']   # '' unless it has blanks
  else: prompt,target,agent=_ls_task(c,prompt,to,agent)
  if c.execute("SELECT count(*) FROM later_sends WHERE state='waiting'").fetchone()[0]>=LATER_MAX: raise ValueError(f'The hub keeps up to {LATER_MAX} for later: cancel one first')
  at,limit=_ls_when(c,kind,at,target,agent,now); id='sl_'+secrets.token_hex(6)
  c.execute('INSERT INTO later_sends(id,kind,at,tz,routine,prompt,target,agent,limit_agent,state,by_name,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
   (id,kind,at,tz,routine,prompt,'' if routine else target,'' if routine else agent,limit,'waiting',_cut(admin_name(_actor) if _actor else 'You (portal)',120),now,now))
  return with_secrets(_ls_view(c,_ls_get(c,id),now),found)
def later_list():
 """Admin (portal): what is kept for later, soonest first, and what became of the ones of the last 7 days (sent, not sent and why, cancelled), each with the start of
 its words (later_read has them whole)."""
 now=time.time()
 with connect() as c:
  rows=[_ls_view(c,r,now,False) for r in c.execute("SELECT * FROM later_sends WHERE state IN ('waiting','sending') ORDER BY at,id").fetchall()]
  past=[_ls_view(c,r,now,False) for r in c.execute("SELECT * FROM later_sends WHERE state NOT IN ('waiting','sending') AND updated>? ORDER BY updated DESC LIMIT 20",(now-LATER_SHOWN,)).fetchall()]
 return dict(now=now,waiting=rows,past=past)
def later_read(id: str):
 """Admin (portal): one that is kept for later, with its whole words."""
 with connect() as c: return _ls_view(c,_ls_get(c,id),time.time())
def later_change(id: str,kind: str='',at: float | None=None,tz: str | None=None,prompt: str | None=None,to: str | None=None,agent: str | None=None):
 """Admin (portal): change what is kept for later: its time (kind and at, as send_later takes them), and for a quick task its words, target or agent.
 One that was cancelled or not sent waits again with its new time."""
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_ls_get(c,id)
  if r['state'] in ('sent','sending'): raise ValueError('It has gone out already')
  if r['routine'] and (prompt is not None or to is not None or agent is not None): raise ValueError('Change the saved prompt itself: this sends it as it is then')
  target=r['target']; words=r['prompt']; ag=r['agent']
  if not r['routine'] and (prompt is not None or to is not None or agent is not None): words,target,ag=_ls_task(c,words if prompt is None else prompt,target if to is None else to,ag if agent is None else agent)
  t=c.execute('SELECT target,agent FROM routines WHERE id=?',(r['routine'],)).fetchone() if r['routine'] else None
  if r['routine'] and not t: raise ValueError('That saved prompt was deleted')
  if kind or at is not None or r['state']!='waiting' or (r['kind']=='reset' and (target,ag)!=(r['target'],r['agent'])):
   kind=kind or ('at' if at is not None else r['kind']); when,limit=_ls_when(c,kind,at,t['target'] if t else target,t['agent'] if t else ag,now)
  else: kind,when,limit=r['kind'],r['at'],r['limit_agent']
  c.execute("UPDATE later_sends SET kind=?,at=?,tz=?,prompt=?,target=?,agent=?,limit_agent=?,state='waiting',detail='',held='',updated=? WHERE id=?",(kind,when,r['tz'] if tz is None else _ls_tz(tz),words,target,ag,limit,now,id))
  return _ls_view(c,_ls_get(c,id),now)
def later_cancel(id: str):
 """Admin (portal): do not send it. It stays in the list for a while, and later_change with a new time brings it back."""
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_ls_get(c,id)
  if r['state'] in ('sent','sending'): raise ValueError('It has gone out already: withdraw the quick task instead')
  c.execute("UPDATE later_sends SET state='cancelled',detail='Cancelled by you',held='',updated=? WHERE id=?",(now,id)); return _ls_view(c,_ls_get(c,id),now)
def later_now(id: str):
 """Admin (portal): send it now instead of waiting for its time (or after it was not sent)."""
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_ls_get(c,id)
  if r['state'] in ('sent','sending'): raise ValueError('It has gone out already')
  c.execute("UPDATE later_sends SET state='sending',updated=? WHERE id=?",(now,id))
 return _ls_send(r,now,'Sent now by you')

# ---- sending -------------------------------------------------------------------------------------------------------------------------------------
def _ls_send(r,now,said):
 """Send a row already marked 'sending'. A refusal is kept on it and told once; it is not tried again by itself."""
 try:
  if r['routine']:
   from hubstore.prompt_blanks import pb_run_later
   got=pb_run_later(r['routine'],r['prompt']); hid=got.get('handoff') or ''
   if got.get('outcome') in ('failed','skipped'): raise ValueError(got.get('detail') or 'The routine could not be sent')
   state,detail='sent',said+(' · '+got['detail'] if got.get('detail') else '')
  else:
   from hubstore.prompt_handoffs import prompt_handoff_create
   h=prompt_handoff_create('web',r['prompt'],r['target'],r['agent']); hid=h['id']; state,detail='sent',said+(' · '+h['warning'] if h.get('warning') else '')
 except Exception as e: state,detail,hid='failed',f'Not sent: {str(e) or type(e).__name__}',''
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  c.execute('UPDATE later_sends SET state=?,detail=?,held=?,handoff=?,sent=?,updated=? WHERE id=?',(state,_cut(detail,400),'',hid,now if state=='sent' else None,now,r['id'])); out=_ls_view(c,_ls_get(c,r['id']),now)
 if state!='sent': _ls_tell(out)
 return out
def _ls_tell(v):
 from hubstore.notify_send import notify_event
 from hubstore.places import place
 notify_event('handoffs','A task kept for later was not sent',f"To {v['to_label']}. Open the hub to see why and send it (Connect devices, Sent later)",open=place('connections','later',v['id']))   # never the prompt, as every alert
def _ls_span(s): return f'{max(1,int(s//60))} minutes' if s<7200 else f'{int(s//3600)} hours'
def later_tick(now=None):
 """Background (every 30 seconds): send what is due. Returns what it did: [the row's view]."""
 now=now or time.time(); out=[]; due=[]; gone=[]
 with connect() as c:
  if not c.execute('SELECT 1 FROM later_sends LIMIT 1').fetchone(): return out   # the usual case: one read
  keep=now-min(LATER_KEEP,rt_days(c,'prompts')*86400)   # words that went out, or did not, stay no longer than a quick task's (Settings, Data, Retention)
  old="state NOT IN ('waiting','sending') AND (updated<? OR (prompt<>'' AND updated<?))"
  from hubstore.guardrails import _stop
  if c.execute("SELECT 1 FROM later_sends WHERE (state='waiting' AND at<=?) OR (state='sending' AND updated<?) OR ("+old+") LIMIT 1",(now,now-LATER_STUCK,now-LATER_KEEP,keep)).fetchone():
   c.execute('BEGIN IMMEDIATE')
   c.execute("UPDATE later_sends SET state='unknown',detail='The hub stopped while it was being sent: look in the quick tasks list before you send it again',updated=? WHERE state='sending' AND updated<?",(now,now-LATER_STUCK))
   c.execute('DELETE FROM later_sends WHERE '+old,(now-LATER_KEEP,keep))
   stopped=_stop(c)
   for r in c.execute("SELECT * FROM later_sends WHERE state='waiting' AND at<=? ORDER BY at,id",(now,)).fetchall():
    late=now-r['at']
    if late>LATE_MAX:
     why=(r['held']+f' for more than {LATE_MAX//3600} hours' if r['held'] else f'The hub was off at that time, and came back more than {LATE_MAX//3600} hours later')+', so it was not sent. Send it now or pick another time'
     c.execute("UPDATE later_sends SET state='missed',detail=?,held='',updated=? WHERE id=?",(why,now,r['id'])); gone.append(r['id']); continue
    if stopped:
     if not r['held']: c.execute('UPDATE later_sends SET held=? WHERE id=?',('Every agent was stopped',r['id']))
     continue
    if r['kind']=='reset' and r['at']<r['created']+RESET_MAX:
     t=c.execute('SELECT target FROM routines WHERE id=?',(r['routine'],)).fetchone() if r['routine'] else None
     more=[x for x in _ls_resets(c,t['target'] if t else r['target'],r['limit_agent'],now) if x['out']]
     if more: c.execute('UPDATE later_sends SET at=?,held=? WHERE id=?',(more[0]['at']+RESET_GRACE,f"{r['limit_agent']} was still out of usage, so it waits for the next reset",r['id'])); continue
    c.execute("UPDATE later_sends SET state='sending',updated=? WHERE id=?",(now,r['id']))
    said='Sent when the limit reset' if r['kind']=='reset' else 'Sent at the time you picked'
    if late>LATE_SAY: said=f"{r['held'] or 'The hub was off at that time'}, so it went out {_ls_span(late)} later"
    due.append((r,said))
 for r,said in due: out.append(_ls_send(r,now,said))
 for id in gone:
  with connect() as c: v=_ls_view(c,_ls_get(c,id),now)
  out.append(v); _ls_tell(v)
 return out

# ---- board tasks that do not go out before a time ------------------------------------------------------------------------------------------------
def _nb_words(at,tz):
 from hubstore.routines import _zone
 z,name,_=_zone(tz,None); return datetime.datetime.fromtimestamp(at,z).strftime('%a %Y-%m-%d %H:%M')+f' ({name})'
def not_before_at(c,task,item,now):
 """(when, zone) this task may go out, its item's time included, or None when it may now."""
 rows=[r for x in dict.fromkeys((task,item or task)) for r in c.execute('SELECT at,tz FROM board_not_before WHERE task=?',(x,))]   # 1.275.0: one id at a time, so a list reads it in one set
 return max(((r['at'],r['tz']) for r in rows if r['at']>now),default=None)
def not_before_wait(c,t,now,group=()):
 """For the board's hand-out: why this task (or item) waits, or ''. A task group goes together, so it waits for the last of them."""
 got=max((x for x in (not_before_at(c,m['id'],m['product'],now) for m in (t,*group)) if x),default=None)
 return 'Not before '+_nb_words(*got) if got else ''
def not_before_put(c,task,at,tz,now):
 """Set (or, with None or 0, clear) a task's time, checked."""
 if at in (None,0): c.execute('DELETE FROM board_not_before WHERE task=?',(task,)); return ''
 if isinstance(at,bool) or not isinstance(at,(int,float)) or at!=at: raise ValueError('not_before is a time in seconds since 1970, or 0 for none')
 if at<=now: raise ValueError('That time has passed: pick a later one, or none')
 if at>now+366*86400: raise ValueError('Pick a time in the next year')
 c.execute('INSERT INTO board_not_before(task,at,tz) VALUES(?,?,?) ON CONFLICT(task) DO UPDATE SET at=excluded.at,tz=excluded.tz',(task,float(at),_ls_tz(tz)))
 return _nb_words(at,tz)
def board_not_before_set(id: str,at: float | None=None,tz: str=''):
 """Admin (portal): a board task or item still in To do does not go out before this time (at: seconds since 1970; none or 0: as soon as its turn comes).
 An item's time holds its tasks too. Everything else that decides when work goes out holds after it as before."""
 from hubstore import board
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=board._row(c,id)
  if r['status']!='todo' and not (r['kind']=='product' and r['status']=='underway'): raise ValueError('Only work that still waits in To do can go out later')
  had=not_before_at(c,id,'',now); said=not_before_put(c,id,at,tz,now)
  if said or had: board._event(c,id,'Not before '+said+': set by you' if said else 'Goes out as soon as its turn comes: set by you',now)
  board._set(c,id,now,**({'note':''} if r['note'].startswith('Not before ') else {})); out=board._view(c,board._row(c,id),True)
 board.BOARD_WAKE.set(); return out
