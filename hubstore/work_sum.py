"""What the Work Log keeps of finished work, so that a year of it reads as fast as a month (hub 1.275.0; docs/work-log.md). `wl_sums` has one row per finished task: its outcome,
the models, agents and computers it had, and what "How work went" counts. Search and How work went read those rows; everything else about a task is read fresh, in sets
(hubstore/read_sets.py), for the page that is shown.

A row is never trusted on its word. It counts only while the task is as it was (`upd`) and nothing was written about it since: `_ws_tail` asks the tables it was made from what
came after the mark up to which every row was made. A row made before this hub started does not count either: an older hub that ran in between tidies old hand-offs without a
word. A task without a row that counts is worked out on the spot, so the answer is right from the first moment, also right after an
update, after a time on an older hub, and while the rows are being made; it is only slower then.

`wl_settle` makes the rows, a piece at each look at the board: moves the marks on, drops the rows of what changed, makes the missing ones, newest first, and then looks again at
rows older than a day or than this start of the hub. A mark moves only to what was seen two minutes
before, so a save that was still under way is not missed. No words of a task are kept here: a failure is kept as the number of the line that says it."""
import json, time
from hubstore.db import connect
from hubstore.read_sets import ReadSets

WS_V=1; WS_PIECE=200; WS_LAG=120; WS_DAY=86400; WS_UNSETTLED=600; WS_META='wl_sums'; WS_IDS=500
_BORN=time.time()
WS_FROM=(('board_events','id'),('board_attempts','id'),('board_timings','id'),('board_verify','id'),('board_failure_causes','id'),('cl_attempts','updated'),('board_failures','at'))   # what a row is made from: the table, and what grows in it
# Its table wl_sums stands with the board's (hubstore/board.py), since a row goes with its task.

def _pieces(ids,n=WS_IDS):
 for k in range(0,len(ids),n): yield ids[k:k+n]
def _in(n): return ','.join('?'*n)

# ---- working out ----------------------------------------------------------------------------------------------------------------------------
def ws_sets(c,rows):
 """A ReadSets that knows these tasks and their hand-offs, so asking about each of them one after another is a few questions in all."""
 c=c if isinstance(c,ReadSets) else ReadSets(c); ids=[t['id'] for t in rows]; c.know(ids); hs=[t['handoff'] for t in rows]
 for q in ('SELECT handoff FROM board_attempts WHERE task=? ORDER BY id','SELECT DISTINCT handoff FROM board_timings WHERE task=?','SELECT DISTINCT handoff FROM board_verify WHERE task=?'):
  for t in ids: hs+=[r[0] for r in c.execute(q,(t,))]
 return c.know([h for h in hs if h!='api'])
def ws_models(c,handoffs):
 """{hand-off: the model its computer reported using most}, for those that asked for no model (work_log._model_of)."""
 best={}; ids=list(dict.fromkeys(handoffs))
 for part in _pieces(ids):
  for r in c.execute(f"SELECT a.handoff AS handoff,r.model AS model,sum(r.output) AS n FROM cl_reports r JOIN cl_attempts a ON a.id=r.attempt WHERE a.handoff IN ({_in(len(part))}) AND r.model<>'' GROUP BY a.handoff,r.model",part):
   k=(-(r['n'] or 0),r['model'])
   if r['handoff'] not in best or k<best[r['handoff']]: best[r['handoff']]=k
 return {h:k[1] for h,k in best.items()}
def _made(c,t,known,full=True):
 """One finished or open task's row: a dict with its columns; outcome leaves "partly done" out where it can change without the task (ws_partial). settled: no hand-off of it is out."""
 from hubstore import work_log as wl
 hs=wl._handoff_rows(c,t,wl.HAND_COLS); model=lambda h: h['model'] or known.get(h['id'],''); attempts=c.execute('SELECT * FROM board_attempts WHERE task=? ORDER BY id',(t['id'],)).fetchall(); meta={r['handoff']:r for r in attempts}
 ev=c.execute('SELECT id,text FROM board_events WHERE task=? ORDER BY id DESC',(t['id'],)).fetchall(); fail=-1 if c.execute('SELECT 1 FROM board_failures WHERE task=?',(t['id'],)).fetchone() else next((e['id'] for e in ev[:20] if wl.wl_kind(e['text'])=='failure'),0)
 cause=c.execute('SELECT cause FROM board_failure_causes WHERE task=? ORDER BY id DESC LIMIT 1',(t['id'],)).fetchone()
 out=dict(outcome=wl.wl_outcome(c,t,whole=True)['state'],models=sorted(wl._one_spelling({model(h) for h in hs}-{''}).values()),agents=sorted({r['label'] for r in attempts if r['label']}),hosts=sorted({h['claimed_by'] for h in hs if h['claimed_by']}),
  cause=cause[0] if cause else '',fail=fail,went='',settled=not any(h['status'] in ('pending','claimed') for h in hs))
 if full and t['kind']=='task': out['went']=wl.wl_went(t,hs,meta,[e['text'] for e in ev],model)
 return out
def ws_made(c,rows,full=True):
 """{task id: its row}, worked out now."""
 out={}
 for part in _pieces(rows):
  s=ws_sets(c,part); hs=[r['id'] for t in part for r in _bare(s,t)]; known=ws_models(c,hs)
  for t in part: out[t['id']]=_made(s,t,known,full)
 return out
def _bare(c,t):
 from hubstore.work_log import HAND_COLS, _handoff_rows
 return [h for h in _handoff_rows(c,t,HAND_COLS) if not h['model']]

# ---- which rows count -----------------------------------------------------------------------------------------------------------------------
def _marks(c):
 r=c.execute('SELECT value FROM meta WHERE key=?',(WS_META,)).fetchone()
 try: got=json.loads(r[0]) if r else {}
 except ValueError: got={}
 return got if isinstance(got,dict) and got.get('v')==WS_V and all(isinstance(got.get(t),list) and len(got[t])==3 for t,_ in WS_FROM) else None
def _ws_tail(c,marks):
 """The tasks something was written about after the marks: their rows do not count."""
 return {r[0] for table,grows in WS_FROM for r in c.execute(f'SELECT DISTINCT task FROM {table} WHERE {grows}>?',(marks[table][0],))}
WS_COLS='s.v AS v,s.made AS made,s.upd AS upd,s.outcome AS outcome,s.models AS models,s.agents AS agents,s.hosts AS hosts,s.cause AS cause,s.fail AS fail'
def ws_read(c,rows,full=False):
 """{task id: its row} for tasks read together with wl_sums (WS_COLS, went with it for full, board_tasks t LEFT JOIN wl_sums s): what is kept where it counts, else worked out
 now. The lists in models, agents and hosts are lists; hosts are keys."""
 marks=_marks(c); tail=_ws_tail(c,marks) if marks else None; out={}; missing=[]
 for r in rows:
  if tail is not None and r['v']==WS_V and r['made']>=_BORN and r['outcome'] and r['upd']==r['updated'] and r['status'] in ('done','cancelled') and r['id'] not in tail:
   out[r['id']]=dict(outcome=r['outcome'],models=_list(r['models']),agents=_list(r['agents']),hosts=_list(r['hosts']),cause=r['cause'],fail=r['fail'],went=json.loads(r['went']) if full and r['went'] else '')
  else: missing.append(r['id'])
 for part in _pieces(missing): out.update(ws_made(c,c.execute(f'SELECT * FROM board_tasks WHERE id IN ({_in(len(part))})',part).fetchall(),full))
 return out
_LISTS={}   # kept list -> what it says: the same few come again and again
def _list(s):
 got=_LISTS.get(s)
 if got is None:
  got=json.loads(s)
  if len(_LISTS)>5000: _LISTS.clear()
  _LISTS[s]=got
 return got
def ws_partial(c):
 """The tasks that count as partly done although their own rows do not say so: stopped early and not settled yet, and items with a cancelled task."""
 return {r[0] for r in c.execute('SELECT task FROM board_early')},{r[0] for r in c.execute("SELECT DISTINCT product FROM board_tasks WHERE status='cancelled' AND product<>''")}
def ws_state(t,row,partial):
 """The outcome, as wl_outcome says it."""
 early,cut=partial
 return 'partial' if row['outcome'] in ('verified','unverified') and t['status']=='done' and (t['kind']=='task' and t['id'] in early or t['kind']=='product' and t['id'] in cut) else row['outcome']

def ws_files(c,rows):
 """{task id: the files its last check of what it saved names}."""
 out={}
 for part in _pieces([t['id'] for t in rows]):
  for r in c.execute(f'SELECT task,evidence FROM board_verify WHERE id IN (SELECT max(id) FROM board_verify WHERE task IN ({_in(len(part))}) GROUP BY task)',part):
   try: out[r['task']]=(json.loads(r['evidence']).get('touched') or [])[:50]
   except (TypeError,ValueError,AttributeError): pass
 return out
def ws_failures(c,rows,kept):
 """{task id: what its last failure said}, not redacted yet."""
 out={}; ids=[t['id'] for t in rows if kept[t['id']]['fail']==-1]; lines={kept[t['id']]['fail']:t['id'] for t in rows if kept[t['id']]['fail']>0}
 for part in _pieces(ids): out.update((r['task'],r['text']) for r in c.execute(f'SELECT task,text FROM board_failures WHERE task IN ({_in(len(part))})',part))
 for part in _pieces(list(lines)): out.update((lines[r['id']],r['text']) for r in c.execute(f'SELECT id,text FROM board_events WHERE id IN ({_in(len(part))})',part))
 return out

# ---- making them ----------------------------------------------------------------------------------------------------------------------------
def ws_forget(c,where,args):
 """Before hand-offs are deleted (`where` over prompt_handoffs): the rows made from them are made again."""
 for t in ('board_attempts','board_timings','board_verify'): c.execute(f'DELETE FROM wl_sums WHERE task IN (SELECT task FROM {t} WHERE handoff IN (SELECT id FROM prompt_handoffs WHERE {where}))',args)
def _move_on(c,now):
 marks=_marks(c); top={t:(c.execute(f'SELECT max({g}) FROM {t}').fetchone()[0] or 0) for t,g in WS_FROM}; top={t:min(top[t],now) if g!='id' else top[t] for t,g in WS_FROM}   # a clock that ran ahead must not hide what comes after
 if marks is None:   # the first time, or rows of another kind: all of them are made anew
  c.execute('DELETE FROM wl_sums'); marks={'v':WS_V,**{t:[top[t],top[t],now] for t in top}}
 else:
  gone=set(); was=json.dumps(marks)
  for t,g in WS_FROM:
   at,seen,when=marks[t]
   if now-when<WS_LAG or at==seen and top[t]<=seen: continue
   if seen>at: gone|={r[0] for r in c.execute(f'SELECT DISTINCT task FROM {t} WHERE {g}>? AND {g}<=?',(at,seen))}
   marks[t]=[seen,max(seen,top[t]),now]
  for part in _pieces(sorted(gone)): c.execute(f'DELETE FROM wl_sums WHERE task IN ({_in(len(part))})',part)
  if json.dumps(marks)==was: return marks   # a quiet hub writes nothing
 c.execute('INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(WS_META,json.dumps(marks))); return marks
def wl_sweep():
 """At each look at the board: a few pieces while there is work, so a long history is ready some minutes after an update."""
 for _ in range(5):
  if wl_settle()<WS_PIECE: return
def wl_settle(now=None,piece=WS_PIECE):
 """One piece of the work (the background thread of the board, hubweb/maintenance.py). How many rows it made: 0 when there is nothing left to do."""
 global _BORN
 if now is None: now=time.time(); _BORN=min(_BORN,now)   # a clock that was ahead at the start and has been put right: else no row would count until it is that late
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); marks=_move_on(c,now); tail=_ws_tail(c,marks); ended="t.status IN ('done','cancelled') AND t.updated<?"
  want=[r[0] for r in c.execute(f'SELECT t.id FROM board_tasks t LEFT JOIN wl_sums s ON s.task=t.id WHERE {ended} AND (s.task IS NULL OR s.v<>? OR s.upd<>t.updated) ORDER BY COALESCE(t.finished,t.updated) DESC LIMIT ?',(now-WS_LAG,WS_V,piece+len(tail))) if r[0] not in tail][:piece]
  if len(want)<piece:
   seen=set(want); before=max(now-WS_DAY,min(_BORN,now-WS_LAG))
   want+=[r[0] for r in c.execute("SELECT task FROM wl_sums WHERE made<? OR (outcome='' AND made<?) ORDER BY made LIMIT ?",(before,now-WS_UNSETTLED,piece-len(want))) if r[0] not in seen and r[0] not in tail]
  if not want: return 0
  rows=c.execute(f"SELECT * FROM board_tasks WHERE status IN ('done','cancelled') AND id IN ({_in(len(want))})",want).fetchall()
  for t,m in ((t,m) for got in [ws_made(c,rows)] for t in rows for m in [got[t['id']]]):
   c.execute('''INSERT INTO wl_sums(task,v,made,upd,outcome,models,agents,hosts,cause,fail,went) VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(task) DO UPDATE SET v=excluded.v,made=excluded.made,upd=excluded.upd,
    outcome=excluded.outcome,models=excluded.models,agents=excluded.agents,hosts=excluded.hosts,cause=excluded.cause,fail=excluded.fail,went=excluded.went''',
    (t['id'],WS_V,now,t['updated'],m['outcome'] if m['settled'] else '',json.dumps(m['models']),json.dumps(m['agents']),json.dumps(m['hosts']),m['cause'],m['fail'],json.dumps(m['went'],separators=(',',':')) if m['went'] else ''))
  back=set(want)-{t['id'] for t in rows}   # opened again since
  for part in _pieces(sorted(back)): c.execute(f'DELETE FROM wl_sums WHERE task IN ({_in(len(part))})',part)
 return len(want)
def _marks_now():
 with connect() as c: return _marks(c)
