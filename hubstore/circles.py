"""Stop a run that goes in circles (hub 1.267.0, client aihub-1.98.0; hubweb/circle_ops.py, static/js/circles.js, docs/going-in-circles.md): an agent on a
board task that repeats the same step without getting anywhere is paused, and its owner is asked before it uses up the week.

- The computer sees it, not the hub (client circles.py): the claim of a board task says `circles` (circle_claim), and what the client saw comes with its live
  call (circle_seen). What it sends is one line, cleaned there and here. The hub shows it as plain text and decides nothing by what it says.
- First only told: a line on the card and in the history. When it goes on the client says `ask`, and the hub answers that very call with a pause (the steer of
  hubstore/board_live.py with the text `circle`). Once the computer says that it is paused, the task needs you, with one alert.
- Four ways on (circle_answer): on, note, review and stop. A Go on, a note, Move to review, Take over or Cancel pressed elsewhere is as good an answer: every
  steer of the task passes circle_added. Nothing counts as answered until the computer said that it did it (circle_steered).
- With no answer the client stops the run when the pause ends (board_live.PAUSE_HOURS), like a stop at a price (hubstore/cost_stops.py): what the agent said
  last comes back and nothing unfinished goes in by itself. The same for a run that cannot be paused. Whatever ends while the question is open comes to you
  and is never sent out again by itself (circle_collect). A price stop at the same time wins. An answer without the client's words that it was stopped is finished
  work, unless the pause had begun and nobody pressed anything: the computer's last word may be lost, its answer is not.
- While it is paused the run is out, so the task stays `underway` in the database: caps, task groups, flows and evaluations count on that. A task's view
  (board._view) says `needs_you`, so it stands in that column, in the counts and on Home.
- The board's setting `circles`: ask (as installed), tell, off.

circle_runs, one row for each run that was seen to repeat itself. state: told; pausing (the computer was told); asked (paused, it waits for you); going, noting,
moving, stopping (answered, the computer has not said so yet); on; stopped (it came back, and the task needs you); over (none of this any more).
New table only; plain SQL."""
import re, time
from hubstore import board as _bd, board_fast, board_live, cost_stops
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.redact import redact

CIRCLE_MODES=('ask','tell','off')
CIRCLE_WHAT=200; CIRCLE_TIMES=100_000; CIRCLE_KEPT=30*86400
CIRCLE_KINDS=('same','error','cycle')
CIRCLE_ENDED='already finished'   # in the client's words when the run was over before it could be paused or stopped (task_live.FINISHED)
CIRCLE_SAID=re.compile(r'[Ss]topped (?:this run )?because it went in circles')   # in the answer of a run that the client stopped (run_cost.CIRCLE_NOTE, project_worker.py)
_CIRCLE_CUT=re.compile(r'\[reply cut at \d+ characters\]\s*$')   # its end, where those words stand, is gone
CIRCLE_AWAY=300                   # seconds without a call from the computer after which the page says so
_CIRCLE_OPEN=('pausing','asked','going','noting','stopping')   # a run that ends in one of these is not finished work
_CIRCLE_BY='the stop in circles'
_CIRCLE_ODD=re.compile(r'[\x00-\x1f\x7f-\x9f'+''.join(map(chr,(0x200b,0x200e,0x200f,0x2028,0x2029)))+chr(0x202a)+'-'+chr(0x202e)+chr(0x2060)+'-'+chr(0x2069)+chr(0xfeff)+chr(0xd800)+'-'+chr(0xdfff)+']+')

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS circle_runs(handoff TEXT PRIMARY KEY,task TEXT NOT NULL,state TEXT NOT NULL,kind TEXT NOT NULL,what TEXT NOT NULL DEFAULT '',times INTEGER NOT NULL DEFAULT 0,
  steps INTEGER NOT NULL DEFAULT 1,failing INTEGER NOT NULL DEFAULT 0,since REAL NOT NULL DEFAULT 0,at REAL NOT NULL,asked REAL NOT NULL DEFAULT 0,can_note INTEGER NOT NULL DEFAULT 1);
 CREATE INDEX IF NOT EXISTS circle_runs_task ON circle_runs(task,at);
 ''')

def _row(c,handoff): return c.execute('SELECT * FROM circle_runs WHERE handoff=?',(handoff,)).fetchone() if handoff and handoff!='api' else None
def _to(c,handoff,state,now,**more):
 sets=dict(state=state,at=now,**more); c.execute(f"UPDATE circle_runs SET {','.join(k+'=?' for k in sets)} WHERE handoff=?",(*sets.values(),handoff))
def circle_mode(c):
 m=_bd._settings(c)['circles']; return m if m in CIRCLE_MODES else 'ask'
def circle_says(r):
 """What repeats, for a person: "ran `npm test` 6 times with the same error"."""
 what,n=r['what'],r['times']; end='error' if r['failing'] else 'answer'
 if r['kind']=='error': return f"got the same error {n} times"+(': '+what if what else '')
 if r['kind']=='cycle': return f"went through the same {r['steps']} steps {n} times"+(': '+what if what else '')
 return f"{what or 'did the same step'} {n} times with the same {end}"

# ---- the computer ----
def circle_claim(c,task,device_id):
 """hubstore/prompt_handoffs.py, when a computer takes a hand-off: `circles` when its run is to be looked after. What an earlier run of the task had staged when it was
 stopped is taken back first, or it would clash with the whole change of this one."""
 t=c.execute("SELECT * FROM board_tasks WHERE handoff=? AND kind='task'",(task['id'],)).fetchone()
 if not t or t['stage'] not in ('','work','fix'): return
 for r in c.execute("SELECT handoff FROM circle_runs WHERE task=? AND state='stopped' AND handoff<>?",(t['id'],task['id'])).fetchall(): _take_back(c,t,r[0],time.time())
 mode=circle_mode(c)
 if mode!='off' and not task.get('cloud'): task['circles']=mode
def _take_back(c,t,handoff,now):
 _to(c,handoff,'over',now)
 p=c.execute("SELECT p.id,p.files FROM prompt_handoffs h JOIN change_proposals p ON p.id=h.worker_proposal WHERE h.id=? AND p.state='open'",(handoff,)).fetchone()
 if p and c.execute("UPDATE change_proposals SET state='withdrawn',decided_by=?,updated=? WHERE id=? AND state='open'",(_CIRCLE_BY,now,p['id'])).rowcount==1:
  _bd._event(c,t['id'],f"The unfinished change of the run that went in circles (change:{p['id']}, {p['files']} file{'' if p['files']==1 else 's'}) no longer waits for approval, so the next run can hand in the whole one",now)
def _one_line(text): return _cut(redact(' '.join(_CIRCLE_ODD.sub(' ',text).split())),CIRCLE_WHAT-1)
def circle_seen(c,handoff,seen,now):
 """hubstore/board_live.py, for a live call with `circle`: what the client saw. {over: true} takes a first sign back."""
 if not isinstance(seen,dict): raise ValueError('circle is an object')
 t=c.execute("SELECT * FROM board_tasks WHERE handoff=? AND kind='task' AND status='underway' AND stage IN ('','work','fix')",(handoff,)).fetchone()
 mode=circle_mode(c); had=_row(c,handoff); state=had['state'] if had else ''
 if not t or mode=='off': return
 if seen.get('over') is True:
  if state=='told': _to(c,handoff,'over',now); _bd._set(c,t['id'],now)
  return
 num=lambda k,least,most: min(most,max(least,seen[k])) if type(seen.get(k)) in (int,float) and seen[k]==seen[k] else least
 if seen.get('kind') not in CIRCLE_KINDS or state in ('pausing','asked','going','noting','moving','stopping','stopped'): return
 r=dict(kind=seen['kind'],what=_one_line(seen['what']) if isinstance(seen.get('what'),str) else '',times=int(num('times',1,CIRCLE_TIMES)),steps=int(num('steps',1,9)),failing=int(seen.get('end')=='error'),
  since=float(num('since',now-30*86400,now)),can_note=int(seen.get('note') is not False))
 if not had: c.execute("DELETE FROM circle_runs WHERE at<? AND state<>'stopped'",(now-CIRCLE_KEPT,))
 same=had and state=='told' and (had['kind'],had['what'])==(r['kind'],r['what'])
 c.execute('''INSERT INTO circle_runs(handoff,task,state,kind,what,times,steps,failing,since,at,can_note) VALUES(?,?,'told',?,?,?,?,?,?,?,?) ON CONFLICT(handoff) DO UPDATE SET state='told',kind=excluded.kind,
  what=excluded.what,times=excluded.times,steps=excluded.steps,failing=excluded.failing,since=excluded.since,at=excluded.at,can_note=excluded.can_note,asked=0''',
  (handoff,t['id'],r['kind'],r['what'],r['times'],r['steps'],r['failing'],r['since'],now,r['can_note']))
 if not same: _bd._event(c,t['id'],'May be going in circles: '+circle_says(r),now)
 _bd._set(c,t['id'],now)   # the board draws it again
 if seen.get('ask') is not True or mode!='ask' or _leaving(c,handoff): return
 board_live.add_steer(c,t,'pause',board_live.CIRCLE,'the hub',now); _to(c,handoff,'pausing',now)
def _leaving(c,handoff):
 """Whether the run is being stopped already: at its price, for Move to review, or for somebody who takes it over."""
 return bool(c.execute("SELECT 1 FROM board_steers WHERE handoff=? AND kind IN ('wrap','takeover') AND state IN ('waiting','sent') LIMIT 1",(handoff,)).fetchone())

# ---- the steers of such a run ----
def circle_added(c,handoff,kind,text,now):
 """board_live.add_steer, for every steer of a task: what a person pressed anywhere answers the question; a stop at a price ends it."""
 r=_row(c,handoff)
 if not r or r['state'] not in ('pausing','asked') or text==board_live.CIRCLE and kind=='pause': return
 state={'resume':'going','nudge':'noting','takeover':'over','wrap':{board_live.PRICE:'over',board_live.CIRCLE:'stopping'}.get(text,'moving')}.get(kind)
 if state: _to(c,handoff,state,now)
def circle_steered(c,s,result,detail,now):
 """board_live._steer_event: the computer said what became of a steer. True when the line in the history is written here."""
 r=_row(c,s['handoff']); mine=s['text']==board_live.CIRCLE and s['kind'] in ('pause','wrap'); failed=result=='failed'; over=failed and CIRCLE_ENDED in detail
 if not r: return mine
 t=_bd._row(c,s['task']); state=r['state']
 if not mine:   # Go on and a note: only now it does
  want={'resume':'going','nudge':'noting'}.get(s['kind'])
  if want and state==want: _to(c,r['handoff'],'over' if over else 'asked' if failed else 'on',now); _bd._set(c,t['id'],now)
  return False
 if over: _to(c,r['handoff'],'over',now); _bd._event(c,t['id'],'The agent had ended by itself before it could be '+('paused' if s['kind']=='pause' else 'stopped'),now)
 elif s['kind']=='wrap':
  _bd._event(c,t['id'],'The agent stopped' if not failed else 'The agent could not be stopped'+(': '+detail[:300] if detail else ''),now)
 elif not failed:
  if state!='pausing': return True   # answered before it was paused
  _to(c,r['handoff'],'asked',now,asked=now); why='Paused, because it goes in circles: '+circle_says(r)
  _bd._set(c,t['id'],now); _bd._event(c,t['id'],'Needs you: '+why,now); _bd.notify_event('board','A board task needs you',f"{t['title']}: {why}"); _bd._audit_problem(c,t,why)
 elif state=='pausing':   # some Docker workers: stopped, as at a price
  _bd._event(c,t['id'],'It goes in circles and cannot be paused there, so it is stopped'+(': '+detail[:300] if detail else ''),now); board_live.add_steer(c,t,'wrap',board_live.CIRCLE,'the hub',now); _bd._set(c,t['id'],now)
 return True

# ---- what comes back ----
def circle_collect(c,t,hs,reply,label,now):
 """hubstore/board.py _collect_rows, after the price stop: the hand-off of a run that waited for you, or was stopped, ended. True when that was dealt with here: the task
 needs you with what the agent said last, no try is counted and nobody else gets the work."""
 r=_row(c,t['handoff']) if hs!='claimed' else None
 if not r or r['state'] not in _CIRCLE_OPEN: return False
 if hs=='answered' and r['state'] in ('pausing','going','noting') and not CIRCLE_SAID.search(reply) and not _CIRCLE_CUT.search(reply):   # it ended by itself, and the word of it was lost
  _to(c,r['handoff'],'over',now)
  if r['state']=='pausing': _bd._event(c,t['id'],'The agent had ended by itself before it could be paused',now)
  return False
 if hs in ('answered','failed'): _bd.board_pickup.record_collect(c,t,now)
 _to(c,r['handoff'],'stopped',now); board_fast.early_done(c,t['id']); said=circle_says(r)
 if hs=='answered':
  if reply: _bd._set(c,t['id'],now,result=_cut(reply,_bd.RESULT_MAX))
  why=('Stopped, because it went in circles: ' if r['state']=='stopping' else 'Stopped, because it went in circles and nobody answered in time: ')+said
 else: why=f"It went in circles ({said}), and {'its run failed' if hs=='failed' else 'its computer was not heard of any more'} while it waited for you"+(': '+_cut(reply,150) if hs=='failed' and reply else '')
 t=_bd._row(c,t['id'])
 if r['asked']: _bd._set(c,t['id'],now,status='needs_you',handoff='',note=_cut(why,_bd.NOTE_MAX)); _bd._event(c,t['id'],'Needs you: '+why,now)   # you were told already
 else: _bd._needs_you(c,t,why,now)
 return True

# ---- a person ----
def circle_answer(task: str,how: str,note: str='',_actor=None):
 """Admin (portal, the owner's): how a paused run that went in circles goes on. how: on (it goes on, and is not asked again about this step), note (it goes on with
 `note`, up to 4000 characters), review (what it has so far is reviewed) or stop (it stops, and the task needs you with what it said last)."""
 from hubstore.admins import admin_name
 if how not in ('on','note','review','stop'): raise ValueError('how is on, note, review or stop')
 by=admin_name(_actor) if _actor else 'you'; now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); t=_bd._row(c,task); r=_row(c,t['handoff'])
  if not r or r['state'] not in ('pausing','asked'):
   raise ValueError('That was answered already: the computer has been told' if r and r['state'] in ('going','noting','moving','stopping') else 'It no longer waits for an answer: open it again to see where it is')
  if _leaving(c,t['handoff']): raise ValueError('It is being stopped already')
  if how=='note':
   if not r['can_note']: raise ValueError('A note cannot reach this kind of worker: let it go on, or stop it')
   board_live.add_steer(c,t,'nudge',board_live.steer_note(note),by,now)
  elif how=='on': board_live.add_steer(c,t,'resume','',by,now)
  elif how=='stop': board_live.add_steer(c,t,'wrap',board_live.CIRCLE,by,now)
  else: board_fast.to_review(c,t,now,by)
  _bd._set(c,t['id'],now); out=_bd._view(c,_bd._row(c,t['id']),True)
 return out

# ---- what a page shows ----
def circle_view(c,t,full=False):
 """For a card and a pop-up: None when there is nothing to say; else dict(state, says, waits: it is paused and waits for you, since, asked, until: when it is stopped without an
 answer, can_note, spent: dollars its task is known to have used or None, away: since when its computer was not heard of, kept: changes taken back when it went on)."""
 r=_row(c,t['handoff']) if t['status']=='underway' else None; r=r if r and r['state'] not in ('over','on','stopped') else None
 kept=['change:'+x[0] for x in c.execute('''SELECT p.id FROM circle_runs s JOIN prompt_handoffs h ON h.id=s.handoff JOIN change_proposals p ON p.id=h.worker_proposal WHERE s.task=? AND p.state='withdrawn'
  AND p.decided_by=? ORDER BY p.updated DESC LIMIT 5''',(t['id'],_CIRCLE_BY))] if full else []
 if not r: return dict(state='',says='',waits=False,kept=kept) if kept else None
 waits=r['state']=='asked' and not _leaving(c,t['handoff']); got=cost_stops._spent(c,[t['id']]) if waits else dict(at=None)
 live=c.execute('SELECT updated FROM board_live WHERE handoff=?',(t['handoff'],)).fetchone() if waits else None
 return dict(state=r['state'],says=circle_says(r),waits=waits,since=r['since'],asked=r['asked'] or None,until=r['asked']+board_live.PAUSE_HOURS*3600 if r['asked'] else None,can_note=bool(r['can_note']),
  spent=got['usd'] if got['at'] and got['usd'] else None,away=live['updated'] if live and live['updated']<time.time()-CIRCLE_AWAY else None,kept=kept)
def circle_note(v): return _cut('Paused, because it goes in circles: '+v['says'],_bd.NOTE_MAX)
def circle_paused(c,handoff):
 """hubstore/board_pickup.py: a run that waits for its owner prints nothing, and that is no reason for another alert."""
 r=_row(c,handoff); return bool(r and r['state'] in ('asked','going','noting'))
def circle_forget(c,task): c.execute('DELETE FROM circle_runs WHERE task=?',(task,))
