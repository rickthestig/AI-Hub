"""Stop at a price (hub 1.257.0, client aihub-1.97.0; hubweb/price_ops.py, static/js/cost-stop.js, docs/stop-at-a-price.md): a board task or item may
use about so many dollars at list prices, then its agent is stopped between two of its answers and it waits for a person.

- A limit (cost_limits) is a task's own, or an item's for all its tasks together, planning and reviews by computers included. Both hold. The tasks of a
  task group are done in one run, so the limit of any of them holds for the whole group.
- Counting: a computer that takes such a task is told `count` (cost_claim) and reports the tokens of the run while it goes on, under its hand-off
  (hubstore/cost_ledger.py). With Count board work on (cost_count_set, off as installed) it does so for all board work. Nothing else is counted.
- The hub decides, never the computer: after each report (cost_reported) it adds up what the limit covers, at the prices of the list now. At the limit, or
  with tokens of a model that has no price, every run the limit covers gets one steer (`wrap` with the text `price`, hubstore/board_live.py), and work
  that was offered and not taken yet is taken back.
- What comes back (cost_collect, before anything else of hubstore/board.py _collect_rows): the task needs you with what the agent said last. A staged
  change stays staged, no review starts, no try and no failure is counted. A run that ended by itself before the steer reached it goes on as any
  finished work, but no reviewer starts on it while the limit is reached (cost_hold).
- A limit set while a run is out (cost_live): the client is asked in the answer of its live call to count from here on, with what the run used already. A
  client or an agent that can't is named on the page and in the history (_loose): the limit then holds from the next run.
- cost_go_on allows so many dollars more and sends it on: to the same place when the same computer and agent take it (carry_on), else from its last answer.
  What the stopped run itself had staged is taken back first (_take_back), or the next run's whole change would clash with the half one; the hub keeps it.
- Tokens without a price that only a limit made the hub hear of are not held against the spending caps (_apart): one limited task must not stop all others.
- Only an agent whose tokens can be read while it works takes a task with a limit (cost_entry_block): Claude Code and Codex with client aihub-1.97.0, and
  OpenCode in a project's Docker environment. Nobody can: the task waits in To do and says why. A leader through its API reports nothing: it works, and
  what it costs is not in the figure.

"About", never "at most": one long answer can cost more than what was left. New tables only; plain SQL. cost_stops.state: run (a computer has it, folder
says where), out (told to stop), over (passed, and it ended by itself or cannot be stopped), stopped (it waits for you), on (you let it go on), and held
(finished work whose review waits for you, one row for each task under held:<task>)."""
import json, re, time
from hubstore import board as _bd, board_live, cost_ledger, environments, route_rules as _rr
from hubstore.agent_catalog import is_cloud
from hubstore.db import connect
from hubstore.formats import _cut, _info
from hubstore.usage_cost import _cost_of, _money, _norm_model, _price_for, _prices, _sums

COST_CLIENT=(1,97)                 # the first client that counts while a run goes on and stops at a price
COST_MIN,COST_MAX=0.10,1000.0      # what a person can set
COST_TOP=100_000.0                 # a limit raised many times
COST_AGENTS=('claude','codex')     # their transcripts can be read during a run; opencode only in Docker, through the task's gateway
COST_APART_KEPT=70*86400   # the caps look back a month
COST_TAKEN_BACK='the price stop'
COST_ALIAS=re.compile(r'[a-z]+')   # opus, sonnet: a model named by its family alone
COST_GO_ON=('You were stopped because this task had used the amount it was allowed, not because something was wrong. It may use more now: go on from where you '
 'were. Look first at what is there already: your earlier answer is what you had said until then, and part of the work may be done and part of it half done. '
 'Nothing of a change you had not handed back yet was saved, and what was handed back unfinished is no longer waiting. So hand in the whole change this time. '
 'If there is a hub-changes.stopped.patch, it is what you had written down before: use what is right in it, in a new hub-changes.patch.')

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS cost_limits(task TEXT PRIMARY KEY,usd REAL NOT NULL,at REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS cost_stops(handoff TEXT PRIMARY KEY,task TEXT NOT NULL,whose TEXT NOT NULL DEFAULT '',usd REAL NOT NULL DEFAULT 0,
  spent REAL NOT NULL DEFAULT 0,state TEXT NOT NULL,at REAL NOT NULL,said TEXT NOT NULL DEFAULT '',folder TEXT NOT NULL DEFAULT '');
 CREATE INDEX IF NOT EXISTS cost_stops_task ON cost_stops(task,at);
 CREATE TABLE IF NOT EXISTS cost_gone(task TEXT PRIMARY KEY,item TEXT NOT NULL);
 CREATE INDEX IF NOT EXISTS cost_gone_item ON cost_gone(item);
 CREATE TABLE IF NOT EXISTS cost_apart(handoff TEXT PRIMARY KEY,at REAL NOT NULL);
 ''')

# ---- limits, and what they cover ----
def _limit(c,id):
 r=c.execute('SELECT usd FROM cost_limits WHERE task=?',(id,)).fetchone() if id else None
 return r[0] if r else None
def _limits(c,t):
 """[(task or item id, dollars)] of every limit that holds task or item t: its own, its item's, and its task group's."""
 if not {'id','kind','product'}<=set(t.keys()) or not c.execute('SELECT 1 FROM cost_limits LIMIT 1').fetchone(): return []
 ids=[t['id'],t['product']]+([m['id'] for m in _bd._group_members(c,t)] if t['kind']=='task' else [])
 return [(i,usd) for i in dict.fromkeys(ids) if (usd:=_limit(c,i)) is not None]
def _covers(c,id):
 """The ids whose runs count toward the limit of task or item id, tasks of an item that were removed since included."""
 t=c.execute('SELECT * FROM board_tasks WHERE id=?',(id,)).fetchone()
 if not t: return [id]
 more=[r[0] for r in c.execute('SELECT id FROM board_tasks WHERE product=? UNION SELECT task FROM cost_gone WHERE item=?',(id,id))] if t['kind']=='product' else [m['id'] for m in _bd._group_members(c,t)]
 return list(dict.fromkeys([id,*more]))
def _marks(xs): return ','.join('?'*len(xs))
def _spent(c,ids,since=0):
 """What the runs of these tasks were reported to use, at the prices now: dict(usd, tokens without a price per model, at: the newest report). since (1.320.0): only reports from then on."""
 prices=_prices(c); cache={}; usd=0.0; bare={}; at=None
 for r in c.execute(f'''SELECT p.* FROM cl_reports p JOIN cl_attempts a ON a.id=p.attempt WHERE a.task IN ({_marks(ids)}) AND p.updated>=?''',(*ids,since)):
  at=max(at or 0,r['updated'])
  if r['cost'] is not None: usd+=r['cost']; continue
  p=_price_for(prices,r['model'],cache); n=r['input']+r['output']+r['cache_read']+r['cache_write']
  if not p:
   if n: bare[r['model'] or '']=bare.get(r['model'] or '',0)+n
   continue
  i,o,cr,cw=p[1]; usd+=(r['input']*i+r['output']*o+r['cache_read']*cr+r['cache_write']*cw)/1e6
 return dict(usd=round(usd,6),bare=bare,at=at)
def _worst(bare): return max(bare,key=bare.get) or 'a model it did not name'
def _why(c,id,usd,got,mine):
 """Why this limit keeps work from starting, or ''. mine: the limit is the task's own, not its item's."""
 if got['usd']>=usd-1e-9: return f"about {_money(got['usd'])} of {'its' if mine else 'its item' + chr(39) + 's'} limit of {_money(usd)} is used"
 if got['bare']: return f"{_worst(got['bare'])} has no price, so {'its' if mine else 'its item' + chr(39) + 's'} limit of {_money(usd)} can't be kept"
 return ''
def _own_limit(t,id): return id!=t['product']
def _reached(c,t):
 """[(id, dollars, what was used, why)] of the limits of t that are reached now, or cannot be kept."""
 out=[]
 for id,usd in _limits(c,t):
  got=_spent(c,_covers(c,id)); why=_why(c,id,usd,got,_own_limit(t,id))
  if why: out.append((id,usd,got,why))
 return out
def cost_hold(c,t,now):
 """hubstore/board.py: why nothing of this task or item starts now, or ''."""
 got=_reached(c,t)
 return _cut('Stopped at its price: '+'; '.join(x[3] for x in got)+(". Set a price, or take the limit off" if all(x[2]['usd']<x[1] for x in got) else '. Open it to let it go on'),_bd.NOTE_MAX) if got else ''
def _cost_block(c,t,now):
 """route_rules.BLOCK_HOOKS: the same for every way of handing work out, just before it goes too."""
 return '; '.join(x[3] for x in _reached(c,t))
_rr.BLOCK_HOOKS.append(_cost_block)
def _set_apart(c,handoff,now):
 """This run is reported only because of its limit, not because the owner counts all board work."""
 if cost_counting(c): return
 c.execute('DELETE FROM cost_apart WHERE at<?',(now-COST_APART_KEPT,)); c.execute('INSERT OR IGNORE INTO cost_apart(handoff,at) VALUES(?,?)',(handoff,now))
def _apart(c,start,end,where,args):
 """route_rules.UNPRICED_HOOKS: the tokens without a price that such runs used in this time. Without the limit nobody would have reported them."""
 if not c.execute('SELECT 1 FROM cost_apart LIMIT 1').fetchone(): return 0
 prices=_prices(c); cache={}
 return sum(_cost_of(r,prices,cache)[1] for r in _sums(c,start,end,(),where+' AND session IN (SELECT handoff FROM cost_apart)',args))
_rr.UNPRICED_HOOKS.append(_apart)
def _keep(c,kids,whose,usd,spent,said,now):
 """Finished tasks whose review waits for you: remembered, so each of them, and the item, can be let go on."""
 for k in kids:
  c.execute('''INSERT INTO cost_stops(handoff,task,whose,usd,spent,state,at,said) VALUES(?,?,?,?,?,'held',?,?) ON CONFLICT(handoff) DO UPDATE SET whose=excluded.whose,
   usd=excluded.usd,spent=excluded.spent,state=excluded.state,at=excluded.at,said=excluded.said''',('held:'+k['id'],k['id'],whose,usd,spent,now,said))
def _batch(c,p): return c.execute("SELECT * FROM board_tasks WHERE product=? AND status='review' AND stage='batch' ORDER BY created",(p['id'],)).fetchall()
def cost_held(c,t,now):
 """hubstore/board.py, where cost_hold kept finished work from its review: that work needs you now (all the finished tasks of an item together)."""
 id,usd,got,_=_reached(c,t)[0]; item=t['kind']=='product'; rows=_batch(c,t) if item else [t]; why=cost_hold(c,t,now)
 _keep(c,rows,id,usd,got['usd'],'' if got['usd']>=usd-1e-9 else _worst(got['bare']),now)
 if item: _bd._batch_needs_you(c,t,why.replace('its limit',"the item's limit"),now,rows)
 else: _bd._needs_you(c,t,why,now)

# ---- who can keep a limit ----
def cost_client(c,key):
 """Whether this key's client counts during a run and stops at a price."""
 from hubstore.prompt_handoffs import _client_version
 r=c.execute('SELECT info FROM tokens WHERE id=?',(key,)).fetchone() if key else None
 v=_client_version(str(_info(r['info']).get('client') or '')) if r else None
 return bool(v and v>=COST_CLIENT)
def _docker(c,project):
 try: return environments.describe(c,project) if project else None
 except (ValueError,KeyError): return None
def _known(prices,agent,model):
 """Whether a named model has a price, or may turn out to have one: a family name such as opus stands for whichever version the agent runs."""
 if _price_for(prices,model,{}): return True
 name=_norm_model(model)
 if name in ('','default'): return True
 return (agent=='claude' or model.startswith('claude/')) and bool(COST_ALIAS.fullmatch(name)) and any(p.startswith('claude-') and name in p for p in prices)
def cost_entry_block(c,t,e,now):
 """route_rules.ENTRY_HOOKS: why this agent cannot keep the task's price limit, or ''. A task without one: always ''."""
 if t is None or not _limits(c,t): return ''
 agent=str(_rr._f(e,'agent')); model=str(_rr._f(e,'model')); target=str(_rr._f(e,'target'))
 if is_cloud(agent): return 'a cloud agent says nothing of its cost until it is done, and it has a price limit'
 if target.startswith(('oc_','label:')): return 'the cost of a connected app can\'t be counted, and it has a price limit'
 if not agent: return 'it is not said which agent works there, so its cost can\'t be counted for the price limit'
 env=_docker(c,t['project']); docker=bool(env and env.get('active'))
 if agent not in COST_AGENTS and not (agent=='opencode' and docker): return f'the cost of {agent} can\'t be counted while it works, and it has a price limit'
 prices=_prices(c)
 if model and not _known(prices,agent,model): return f'{model} has no price, and it has a price limit'
 if agent=='opencode' and not model:
  tiers=[m for k in ('medium','low') if isinstance(m:=env.get(k),str) and m and m!='receiver']
  if tiers and not any(_known(prices,agent,m) for m in tiers): return f'{tiers[0]} has no price, and it has a price limit'
 if target and target!=_bd.ANY:
  keys=[k for k in _bd._out_keys(c,target) if not k.startswith(('oc_','ps_'))]
  if keys and not any(cost_client(c,k) for k in keys): return f"{_bd._target_label(c,target).replace(' (computer)','')} needs aihub-1.97.0 to keep its price limit"
 return ''
_rr.ENTRY_HOOKS.append(cost_entry_block)
def cost_receivers(c,t,receivers):
 """hubstore/board.py _pick: for a task with a limit, the computers whose client can keep it, so that one of those is picked where any may take it. All of
 them when none can: each then says why."""
 if not _limits(c,t): return receivers
 return [x for x in receivers if cost_client(c,x['id'])] or receivers
def _board_task(c,handoff): return c.execute('SELECT * FROM board_tasks WHERE handoff=?',(handoff,)).fetchone() if handoff and handoff!='api' else None
def cost_not_for(c,handoff,device_id):
 """hubstore/prompt_handoffs.py: an older client on that computer neither sees nor takes work with a price limit."""
 if not c.execute('SELECT 1 FROM cost_limits LIMIT 1').fetchone(): return False
 t=_board_task(c,handoff)
 return bool(t and _limits(c,t) and not cost_client(c,device_id))
def cost_counting(c):
 """Whether all board work is counted (off as installed)."""
 r=c.execute("SELECT value FROM meta WHERE key='cost_count'").fetchone()
 return bool(r and r[0]=='on')
def cost_claim(c,task,device_id):
 """hubstore/prompt_handoffs.py, when a computer takes a hand-off: `count` when its tokens are wanted during the run, `count_must` when it has a limit (then
 only an agent that can be counted may do it), and `carry_on` {folder, agent} when it goes on where it was stopped on that same computer."""
 t=_board_task(c,task['id'])
 if not t or task.get('cloud'): return
 now=time.time(); last=c.execute("SELECT * FROM cost_stops WHERE task=? AND handoff<>? ORDER BY at DESC,CASE state WHEN 'held' THEN 0 ELSE 1 END LIMIT 1",(t['id'],task['id'])).fetchone()
 if last and t['stage'] in ('','work','fix'):   # sent back to work, by Go on or by hand: what a stopped run had staged would clash with what this one stages
  for r in c.execute("SELECT handoff FROM cost_stops WHERE task=? AND state IN ('stopped','on') AND handoff<>?",(t['id'],task['id'])).fetchall(): _take_back(c,t,r[0],now)
 if last: c.execute("UPDATE cost_stops SET state='on' WHERE task=? AND state IN ('stopped','held') AND handoff<>?",(t['id'],task['id']))
 limited=bool(_limits(c,t))
 if not limited and not cost_counting(c): return
 if not cost_client(c,device_id): return
 task['count']=True
 if not limited: return
 task['count_must']=True; folder=''; _set_apart(c,task['id'],now)
 if last and last['state']=='on' and t['stage'] in ('','work','fix') and not task.get('environment'):
  h=c.execute('SELECT claimed_by,agent FROM prompt_handoffs WHERE id=?',(last['handoff'],)).fetchone()
  if h and h['claimed_by']==device_id and h['agent']==task.get('agent'):
   folder=last['folder'] or last['handoff']; task['carry_on']=dict(folder=folder,agent=h['agent'])
 new=c.execute("INSERT OR IGNORE INTO cost_stops(handoff,task,state,at,folder) VALUES(?,?,'run',?,?)",(task['id'],t['id'],now,folder or task['id'])).rowcount==1
 if folder and new: _bd._event(c,t['id'],'The same computer has it: it goes on in the conversation it was stopped in, or from its last answer if that is gone')
def _take_back(c,t,handoff,now):
 """The change a stopped run itself had staged, while nobody has decided it: withdrawn, with its edits kept (review_diff shows it)."""
 p=c.execute("SELECT p.id,p.files FROM prompt_handoffs h JOIN change_proposals p ON p.id=h.worker_proposal WHERE h.id=? AND p.state='open'",(handoff,)).fetchone()
 if not p or c.execute("UPDATE change_proposals SET state='withdrawn',decided_by=?,updated=? WHERE id=? AND state='open'",(COST_TAKEN_BACK,now,p['id'])).rowcount!=1: return
 _bd._event(c,t['id'],f"The unfinished change of the stopped run (change:{p['id']}, {p['files']} file{'' if p['files']==1 else 's'}) no longer waits for approval, so the next run can hand in the whole one. A copy is kept under Stop at a price",now)
def _kept(c,ids):
 """The changes taken back that way, newest first."""
 return ['change:'+r[0] for r in c.execute(f'''SELECT p.id FROM cost_stops s JOIN prompt_handoffs h ON h.id=s.handoff JOIN change_proposals p ON p.id=h.worker_proposal
  WHERE s.task IN ({_marks(ids)}) AND p.state='withdrawn' AND p.decided_by=? ORDER BY p.updated DESC LIMIT 5''',(*ids,COST_TAKEN_BACK))]

# ---- a limit set while the work runs ----
def cost_live(c,handoff,now):
 """hubstore/board_live.py, for each live call of a run: what its client is told beside the steers. count and count_must when the task has a limit (a client
 that did not count yet starts now), count_must false once the limit is off again, nothing for any other run."""
 r=c.execute('SELECT state FROM cost_stops WHERE handoff=?',(handoff,)).fetchone()
 if not r and not c.execute('SELECT 1 FROM cost_limits LIMIT 1').fetchone(): return {}
 t=_board_task(c,handoff); limited=bool(t and _limits(c,t))
 if not limited: return dict(count_must=False) if r else {}
 if not r:
  if not board_live.can(c,handoff,'count'): return {}   # _loose says so
  c.execute("INSERT INTO cost_stops(handoff,task,state,at,folder) VALUES(?,?,'run',?,?)",(handoff,t['id'],now,handoff)); _set_apart(c,handoff,now)
  _bd._event(c,t['id'],'The run that is out is counted from here on, with what it used already',now)
 return dict(count=True,count_must=True)
def _loose(c,ids):
 """Why each run that is out now for these tasks is not counted and will not be, though they have a limit: an older client, or an agent whose tokens can't be read
 in the middle of a run."""
 from hubstore.cloud_agents import cloud_handoff
 out=[]
 for t in c.execute(f"SELECT t.id,h.id AS h,h.claimed_by FROM board_tasks t JOIN prompt_handoffs h ON h.id=t.handoff WHERE t.id IN ({_marks(ids)}) AND t.status IN ('underway','review') AND h.status='claimed' "
  "AND NOT EXISTS(SELECT 1 FROM cost_stops s WHERE s.handoff=h.id AND s.state<>'over')",ids).fetchall():
  if cloud_handoff(c,t['h']): out.append('it works in the cloud')
  elif not cost_client(c,t['claimed_by']): out.append('a connected app works on it' if str(t['claimed_by'] or '').startswith('oc_') else _bd._target_label(c,t['claimed_by']).replace(' (computer)','')+' needs aihub-1.97.0')
  elif c.execute('SELECT 1 FROM board_live_can WHERE handoff=?',(t['h'],)).fetchone() and not board_live.can(c,t['h'],'count'): out.append("what its agent uses can't be read in the middle of a run")
 return out

# ---- reached: every run it covers is told to stop ----
def cost_reported(c,attempt,now):
 """cost_ledger.CL_HOOKS: a report on this attempt was kept."""
 t=c.execute('SELECT * FROM board_tasks WHERE id=?',(attempt['task'],)).fetchone()
 if t: _cost_check(c,t,now)
cost_ledger.CL_HOOKS.append(cost_reported)
def _cost_check(c,t,now):
 for id,usd,got,why in _reached(c,t): _stop(c,id,usd,got,now)
def _stop(c,id,usd,got,now):
 ids=_covers(c,id)
 for t in c.execute(f"SELECT * FROM board_tasks WHERE id IN ({_marks(ids)}) AND status IN ('underway','review') AND handoff NOT IN ('','api')",ids).fetchall():
  h=c.execute('SELECT * FROM prompt_handoffs WHERE id=?',(t['handoff'],)).fetchone()
  if not h: continue
  if h['status']=='pending':   # offered, not taken yet: it would start with nothing left
   if c.execute("UPDATE prompt_handoffs SET status='cancelled',finished=? WHERE id=? AND status='pending'",(now,h['id'])).rowcount==1:
    _bd._set(c,t['id'],now,**_bd._again(t)); _bd._event(c,t['id'],'Taken back before a computer started it: the price limit is reached',now)
   continue
  if h['status']!='claimed': continue
  had=c.execute('SELECT state FROM cost_stops WHERE handoff=?',(h['id'],)).fetchone()
  if had and had['state']!='run': continue   # told once
  can=board_live.can(c,h['id'],'price') or not c.execute('SELECT 1 FROM board_live_can WHERE handoff=?',(h['id'],)).fetchone() and cost_client(c,h['claimed_by'])
  over=got['usd']>=usd-1e-9
  c.execute('''INSERT INTO cost_stops(handoff,task,whose,usd,spent,state,at,said,folder) VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(handoff) DO UPDATE SET whose=excluded.whose,
   usd=excluded.usd,spent=excluded.spent,state=excluded.state,at=excluded.at,said=excluded.said''',(h['id'],t['id'],id,usd,got['usd'],'out' if can else 'over',now,'' if over else _worst(got['bare']),h['id']))
  if can: board_live.add_steer(c,t,'wrap',board_live.PRICE,'the hub',now)
  else: _bd._event(c,t['id'],'Its price limit is reached, but the AI Hub client there cannot stop a run: it goes on until it is done',now)
def _unstop(c,ids,now):
 """The limit was raised or taken off: a run whose computer has not been told to stop yet goes on."""
 for t in c.execute(f"SELECT * FROM board_tasks WHERE id IN ({_marks(ids)}) AND status IN ('underway','review') AND handoff NOT IN ('','api')",ids).fetchall():
  r=c.execute("SELECT * FROM cost_stops WHERE handoff=? AND state IN ('out','over')",(t['handoff'],)).fetchone()
  if not r or _reached(c,t): continue
  if r['state']=='out':
   if c.execute("DELETE FROM board_steers WHERE handoff=? AND kind='wrap' AND text=? AND state='waiting'",(t['handoff'],board_live.PRICE)).rowcount!=1: continue
   _bd._event(c,t['id'],'It goes on after all: its computer had not been told to stop yet',now)
   c.execute("UPDATE cost_stops SET state='run' WHERE handoff=?",(t['handoff'],))
  else: c.execute('DELETE FROM cost_stops WHERE handoff=?',(t['handoff'],))   # one that could not be stopped: whether it is counted is asked anew (_loose)

# ---- what comes back ----
def _stop_note(r,t):
 whose='your limit was' if r['whose']!=t['product'] else "the item's limit was"
 if r['said']: return f"Stopped: {r['said']} has no price, so its limit of {_money(r['usd'])} can't be kept. Set a price, then let it go on"
 return f"Stopped at about {_money(r['spent'])}, {whose} {_money(r['usd'])}"
def cost_collect(c,t,hs,reply,label,now):
 """hubstore/board.py _collect_rows, before a staged change or an answer is looked at: the hand-off of a run that was told to stop at its price ended. True
 when that was dealt with here: the task needs you, and nothing it left goes anywhere by itself."""
 if hs=='claimed': return False
 r=c.execute("SELECT * FROM cost_stops WHERE handoff=? AND state='out'",(t['handoff'],)).fetchone()
 if not r: return False
 s=c.execute("SELECT state FROM board_steers WHERE handoff=? AND kind='wrap' AND text=?",(t['handoff'],board_live.PRICE)).fetchone()
 if s and s['state']=='failed':   # it had ended by itself: finished work, as any other
  c.execute("UPDATE cost_stops SET state='over',at=? WHERE handoff=?",(now,r['handoff'])); return False
 if hs in ('answered','failed'): _bd.board_pickup.record_collect(c,t,now)
 spent=max(r['spent'],_spent(c,_covers(c,r['whose']))['usd'])
 c.execute("UPDATE cost_stops SET state='stopped',spent=?,at=? WHERE handoff=?",(spent,now,r['handoff'])); r=dict(r,spent=spent); note=_stop_note(r,t)
 _bd.board_fast.early_done(c,t['id']); stage=t['stage']
 if t['kind']=='product' and stage=='review':
  kids=_batch(c,t); _keep(c,kids,r['whose'],r['usd'],spent,r['said'],now); _bd._set(c,t['id'],now,stage='',handoff='',tries=0,note=''); _bd._batch_needs_you(c,_bd._row(c,t['id']),note+'. Their review was not finished',now,kids); return True
 if stage=='review': note+='. Its review was not finished'
 elif stage!='breakdown' and hs=='answered' and reply: _bd._set(c,t['id'],now,result=_cut(reply,_bd.RESULT_MAX))
 _bd._needs_you(c,_bd._row(c,t['id']),note,now); return True

# ---- a person: set, raise, go on ----
def _dollars(usd,most=COST_MAX,least=COST_MIN):
 if isinstance(usd,bool) or not isinstance(usd,(int,float)) or not least<=usd<=most: raise ValueError(f'Give an amount from {_money(least)} to {_money(most)}')
 return round(float(usd),2)
def cost_put(c,t,usd,now):
 """Inside the caller's transaction: set the limit of a task or item, 0 to take it off, with a line in its history. Work out now that passed it is stopped."""
 usd=0 if usd==0 and not isinstance(usd,bool) else _dollars(usd); was=_limit(c,t['id'])
 if usd==(was or 0): return
 if not usd: c.execute('DELETE FROM cost_limits WHERE task=?',(t['id'],)); _bd._event(c,t['id'],'No price limit any more: set by you',now); _unstop(c,_covers(c,t['id']),now); return
 if t['status'] in ('done','cancelled'): raise ValueError('That is already finished')
 c.execute('INSERT INTO cost_limits(task,usd,at) VALUES(?,?,?) ON CONFLICT(task) DO UPDATE SET usd=excluded.usd,at=excluded.at',(t['id'],usd,now))
 ids=_covers(c,t['id']); loose=_loose(c,ids)
 _bd._event(c,t['id'],f"Stops at about {_money(usd)}"+(', all its tasks together' if t['kind']=='product' else '')+': set by you'+(f". Not the run that is out now ({'; '.join(dict.fromkeys(loose))}): from the next one on" if loose else ''),now)
 _unstop(c,ids,now); _cost_check(c,t,now)
def cost_limit_set(task: str,usd: float):
 """Admin (portal): stop a board task or item at about so many US dollars at list prices (0.10 to 1000; 0 for no limit). An item's is for all its tasks
 together, planning and reviews by computers included. The agent is stopped between two of its answers, so it can go a little over."""
 with connect() as c: c.execute('BEGIN IMMEDIATE'); cost_put(c,_bd._row(c,task),usd,time.time()); out=_cost_view(c,_bd._row(c,task),True)
 _bd.BOARD_WAKE.set(); return out
def _newest(c,task):   # a run that ended by itself and the review it did not get can carry the same time
 return c.execute("SELECT * FROM cost_stops WHERE task=? ORDER BY at DESC,CASE state WHEN 'held' THEN 0 ELSE 1 END LIMIT 1",(task,)).fetchone()
def _halted(c,t):
 """The run that was stopped, or the finished work that waits for its review, when that is why t waits for you now."""
 r=_newest(c,t['id'])
 return r if r and r['state'] in ('stopped','held') and t['status']=='needs_you' and not t['handoff'] and t['note'].startswith('Stopped') else None
def _resume(c,t,now):
 """Send one stopped task or item on from where it was. False when it does not wait for that."""
 last=_newest(c,t['id'])
 if not last or last['state'] not in ('stopped','held'): return False
 c.execute("UPDATE cost_stops SET state='on',at=? WHERE handoff=?",(now,last['handoff']))
 stage='review' if last['state']=='held' else (c.execute('SELECT stage FROM board_attempts WHERE handoff=? ORDER BY id DESC LIMIT 1',(last['handoff'],)).fetchone() or ['work'])[0]
 if t['kind']=='product':
  if _bd._has_tasks(c,t['id']):
   back=c.execute("SELECT 1 FROM board_tasks WHERE product=? AND status='needs_you' AND result<>''",(t['id'],)).fetchone()
   if t['status']!='underway' or t['handoff'] or stage!='item_review' or not back: return False
   _bd._review_again(c,t,now); return True
  if t['status']!='needs_you': return t['status']=='todo'
  _bd._set(c,t['id'],now,status='todo',stage='',handoff='',note=''); return True
 if t['status'] not in ('needs_you','todo') or t['handoff']: return False   # todo: put back there by hand
 if stage=='review':   # its work is done: only the review is left
  if t['status']=='needs_you' and t['result']: _bd._review_again(c,t,now)
  return True
 _take_back(c,t,last['handoff'],now); _bd._go_on(c,t,now)
 _bd._set(c,t['id'],now,status='todo',stage='fix',handoff='',note='',finished=None,fix=t['fix']+'\n\n'+COST_GO_ON if t['stage']=='fix' and t['fix'] and COST_GO_ON not in t['fix'] else t['fix'] or COST_GO_ON)
 return True
def cost_go_on(task: str,usd: float):
 """Admin (portal): let work go on that stopped at its price, with about so many US dollars more (0.10 to 1000). The limit it reached becomes what was used
 plus that amount; an item's limit sends all its tasks on that it had stopped. The same computer and agent go on in the same conversation when they
 can. Refused while a model it used has no price: set one, or take the limit off."""
 usd=_dollars(usd); now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); t=_bd._row(c,task); hit=_reached(c,t)
  if t['status'] in ('done','cancelled'): raise ValueError('That is already finished')
  bare=next((x for x in hit if x[2]['usd']<x[1]),None)
  if bare: raise ValueError(f"Set a price for {_worst(bare[2]['bare'])} first (Settings, Usage and alerts, Prices and settings), or take the limit off")
  ids=[t['id']]
  for id,_,got,_ in hit:
   new=round(min(COST_TOP,got['usd']+usd),2)
   c.execute('UPDATE cost_limits SET usd=?,at=? WHERE task=?',(new,now,id)); _bd._event(c,id,f"Goes on: may use about {_money(usd)} more, so it stops at about {_money(new)} now",now)
   _unstop(c,_covers(c,id),now)
  for id in dict.fromkeys([x[0] for x in hit]+([t['id']] if t['kind']=='product' else [])):
   ids+=[r[0] for r in c.execute("SELECT DISTINCT task FROM cost_stops WHERE whose=? AND state IN ('stopped','held')",(id,)) if r[0] not in ids]
  rows=[_bd._row(c,i) for i in ids if c.execute('SELECT 1 FROM board_tasks WHERE id=?',(i,)).fetchone()]
  went=[r['id'] for r in rows if not _reached(c,r) and _resume(c,r,now)]
  if not hit and not went: raise ValueError('It is not stopped at a price now')
  for i in went:
   if i not in (x[0] for x in hit): _bd._event(c,i,'Goes on, let by you',now)
  out=dict(_cost_view(c,_bd._row(c,task),True) or {},went=went,more=usd if hit else 0)
 _bd.BOARD_WAKE.set(); return out
def cost_count_set(on: bool):
 """Admin (portal): count what all board work uses in Usage and cost, not only that of tasks with a price limit (off as installed). Budgets and the spending caps
 of the routing rules then see it too, and a cap holds work back while tokens have no price. Needs client aihub-1.97.0 on the computers."""
 if not isinstance(on,bool): raise ValueError('on is true or false')
 with connect() as c: c.execute("INSERT INTO meta(key,value) VALUES('cost_count',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",('on' if on else 'off',))
 return dict(on=on)

# ---- what a page shows ----
def _missed(c,ids):
 """How many finished runs of these tasks nobody reported on: a leader through its API, a client that does not count, a run from before the limit."""
 return c.execute(f'''SELECT count(*) FROM board_attempts a LEFT JOIN prompt_handoffs h ON h.id=a.handoff WHERE a.task IN ({_marks(ids)}) AND (a.handoff='api' OR (h.claimed IS NOT NULL
  AND h.status<>'claimed')) AND NOT EXISTS(SELECT 1 FROM cl_attempts x JOIN cl_reports p ON p.attempt=x.id WHERE x.handoff=a.handoff AND x.id=a.id)''',ids).fetchone()[0]
def _waits(c,t,ids,rows,out):
 """What Go on is for: how the last stop ended up, or the limit that keeps what is not begun yet. None when nothing waits for it."""
 last=_halted(c,t)
 if not last and t['kind']=='product' and t['status'] not in ('done','cancelled'):
  for k in c.execute(f"SELECT * FROM board_tasks WHERE id IN ({_marks(ids)}) AND status='needs_you'",ids).fetchall():
   r=_halted(c,k); last=r if r and (not last or r['at']>last['at']) else last
 if last: return dict(usd=last['usd'],spent=round(last['spent'],4),at=last['at'],bare=last['said'],done=last['state']=='held',waits=False)
 hit=next((x for x in rows if x['why']),None)
 if not hit or out or t['handoff'] or t['status'] not in (('todo','underway') if t['kind']=='product' else ('todo',)): return None
 return dict(usd=hit['usd'],spent=hit['spent'],at=None,bare='' if hit['spent']>=hit['usd'] else hit['bare'],done=False,waits=True)
def _cost_view(c,t,full=False):
 """For a card and a pop-up: None without a limit (and with nothing that one stopped); else dict(own: its limit or None, limits: [{whose task or item, usd, spent,
 why, bare}], at: the newest report, counting: how many runs are out and counted, loose: why the others are not, missed: runs nobody reported on, bare: the model
 without a price or '', stopped: what Go on is for (_waits), kept: changes taken back when it went on (full))."""
 lims=_limits(c,t); own=_limit(c,t['id'])
 if not lims and not _newest(c,t['id']): return None
 rows=[]; at=None; missed=0; bare=''; ids=_covers(c,t['id'])
 for id,usd in lims:
  got=_spent(c,_covers(c,id)); rows.append(dict(whose='task' if _own_limit(t,id) else 'item',usd=usd,spent=round(got['usd'],4),why=_why(c,id,usd,got,_own_limit(t,id)),bare=_worst(got['bare']) if got['bare'] else ''))
  at=max(at or 0,got['at'] or 0) or None; missed=max(missed,_missed(c,_covers(c,id))); bare=bare or rows[-1]['bare']
 out=c.execute(f"SELECT count(*) FROM board_tasks t JOIN prompt_handoffs h ON h.id=t.handoff WHERE t.id IN ({_marks(ids)}) AND t.status IN ('underway','review') AND h.status='claimed'",ids).fetchone()[0]
 loose=_loose(c,ids) if lims else []; stopped=_waits(c,t,ids,rows,out); kept=_kept(c,ids) if full else []
 if not lims and not stopped and not kept: return None
 return dict(own=own,limits=rows,at=at,counting=out-len(loose),loose=list(dict.fromkeys(loose)),missed=missed,bare=bare,stopped=stopped,kept=kept)
def cost_view(task: str):
 """Admin (portal): a board task's or item's price limit and what its runs were counted to use so far."""
 with connect() as c: return dict(cost=_cost_view(c,_bd._row(c,task),True))
def cost_forget(c,task):
 """board_task_remove, before the task goes: its rows go with it, but what its runs used stays counted in the limit of the item it was in."""
 t=c.execute('SELECT product FROM board_tasks WHERE id=?',(task,)).fetchone()
 if t and t['product'] and _limit(c,t['product']) is not None and c.execute('SELECT 1 FROM cl_attempts a JOIN cl_reports p ON p.attempt=a.id WHERE a.task=? LIMIT 1',(task,)).fetchone():
  c.execute('INSERT OR IGNORE INTO cost_gone(task,item) VALUES(?,?)',(task,t['product']))
 c.execute('DELETE FROM cost_limits WHERE task=?',(task,)); c.execute('DELETE FROM cost_stops WHERE task=?',(task,)); c.execute('DELETE FROM cost_gone WHERE item=?',(task,))
