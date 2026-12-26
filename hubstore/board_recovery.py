"""Routing and recovery (hub 1.155.0; Work Log P1, "improve routing and recovery"; docs/work-log.md).

- Each failed try of board work is classified by its cause: provider (out of usage, rate limits, the model's service down or refusing the
  key), environment (a missing tool or file, no disk, no network, the container or image), check (tests or checks failed) or code (the change
  itself: a syntax error, a patch that does not apply, a merge conflict), else unknown. The cause is kept per try (board_failure_causes) and
  shown in the Work Log.
- Retries are bounded by cause and by a budget: a task stops and asks you after RC_LIMITS[cause] failures of one cause, or after the board's
  retry_budget failures of any cause, with what the cause usually needs. A provider failure keeps failing over to other agents as before,
  within the budget.
- Route recommendations from comparable past work (the same project and kind of work): each agent's reliability (first-pass success),
  median run time, reported cost and sample size, shown in the routing dry run (setup_route_dry_run). They are a preview only: nothing
  routes by them, and pins, permissions, reviewer independence and limits stay as the rules say.

New tables only; plain SQL (SQLite and PostgreSQL)."""
import json, re, statistics, time
from hubstore.db import connect
from hubstore.formats import _cut

# 1.323.0: a sign-in or a key that is refused. It counts as the model service's (provider), and the history says which of the two it is.
RC_SIGN_IN=re.compile(r'invalid api key|incorrect api key|unauthori[sz]ed|\b401\b|(?:missing|malformed|invalid) (?:or \w+ )?(?:authorization|authentication)|authorization header|'
 r'(?:access|refresh|oauth|auth) token.{0,80}(?:revoked|expired|invalid|could not be refreshed|has been)|(?:log|sign) ?(?:out and (?:log|sign) ?)?in again|not (?:logged|signed) in|'
 r'(?:run|use) `?/login|please (?:log|sign) ?in|authentication (?:failed|error|required)|authentication_error|invalid (?:credentials|bearer token)',re.I)
RC_CAUSES=('provider','environment','check','code','unknown')
RC_LIMITS=dict(provider=6,environment=2,check=3,code=3,unknown=3)
RC_PATTERNS=(
 ('provider',r'out of usage|usage limit|rate.?limit|\b429\b|too many requests|overloaded|\b50[234]\b|service unavailable|quota|insufficient credit|'
  r'invalid api key|api key|unauthori[sz]ed|\b401\b|model (?:not found|is not available|unavailable)|provider (?:error|failed|down)|upstream|'
  r'context length|maximum context|timed? ?out waiting for (?:the )?model'),
 ('environment',r'command not found|no such file or directory|modulenotfounderror|no module named|cannot find module|enoent|enospc|no space left|'
  r'disk (?:is )?full|permission denied|eacces|network is unreachable|could not resolve host|name or service not known|connection refused|'
  r'docker|container|image .{0,40}(?:not found|failed)|oom|out of memory|killed|uv sync|pip install .{0,40}fail|npm (?:err|ci)'),
 ('check',r'tests? failed|\d+ failed|failures?=\d|assertionerror|check(?:s)? failed|lint(?:ing)? failed|integration check|typecheck|tsc .{0,20}error|'
  r'pytest|unittest .{0,20}fail|exit code [1-9].{0,40}test'),
 ('code',r'syntaxerror|indentationerror|hunk .{0,60}does not match|patch (?:does not|did not|failed to) apply|merge conflict|conflict(?:s)? in|'
  r'nameerror|typeerror|attributeerror|referenceerror|traceback \(most recent call last\)'))
RC_RE=[(k,re.compile(rx,re.I)) for k,rx in RC_PATTERNS]
RC_ADVICE=dict(provider='The model service kept failing (usage, rate limits or its key): wait for usage to reset, add another agent, check the key, or sign the agent in again on that computer.',
 environment='The computer or container lacks something the work needs: run Before dispatch in the Work Log, fix the tool, image, disk or network, then send it back.',
 check='The work keeps failing its checks: read the failing check, narrow the task or fix the test, then send it back.',
 code='The change itself keeps failing (syntax, a patch that does not apply, a conflict): look at the last answer and send it back with clearer words, or take it on yourself.',
 unknown='It failed the same way several times: read the last failure and send it back with what to change.')

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS board_failure_causes(id INTEGER PRIMARY KEY AUTOINCREMENT,task TEXT NOT NULL,at REAL NOT NULL,cause TEXT NOT NULL,
  who TEXT NOT NULL DEFAULT '',text TEXT NOT NULL DEFAULT '');
 CREATE INDEX IF NOT EXISTS board_failure_causes_task ON board_failure_causes(task,id);
 ''')

def rc_sign_in(text):
 """Whether a failed try reported that its sign-in or key was refused."""
 return bool(RC_SIGN_IN.search((text or '')[:6000]))
def rc_classify(text):
 """The cause of a failed try from what it reported: provider, environment, check, code or unknown (the first that matches, in that order)."""
 head=(text or '')[:6000]
 for k,rx in RC_RE:
  if rx.search(head): return k
  if k=='provider' and rc_sign_in(head) and not dict(RC_RE)['check'].search(head): return k   # 1.323.0: not where the failing tests are about signing in
 return 'unknown'

def rc_record(c,task,who,text,now=None,cause=None):
 cause=cause if cause in RC_CAUSES else rc_classify(text)
 c.execute('INSERT INTO board_failure_causes(task,at,cause,who,text) VALUES(?,?,?,?,?)',(task,now or time.time(),cause,_cut(who or '',120),_cut(' '.join(str(text or '').split()),300)))
 c.execute('DELETE FROM board_failure_causes WHERE task=? AND id NOT IN (SELECT id FROM board_failure_causes WHERE task=? ORDER BY id DESC LIMIT 50)',(task,task))
 return cause

def rc_counts(c,task,since=0):
 out={k:0 for k in RC_CAUSES}
 for r in c.execute('SELECT cause,count(*) FROM board_failure_causes WHERE task=? AND at>=? GROUP BY cause',(task,since)): out[r[0]]=r[1]
 return out

def rc_stop(c,task,cause,budget,since=0):
 """(stop, why): whether this task's failures reached the limit for this cause or the board's retry budget (counted since `since`, the last
 time a person sent it back)."""
 n=rc_counts(c,task,since); total=sum(n.values())
 if n.get(cause,0)>=RC_LIMITS.get(cause,3):
  return True,f"It failed {n[cause]} times for the same kind of reason ({cause}), so it stops here instead of another try. {RC_ADVICE[cause]}"
 if budget and total>=budget:
  return True,f"It failed {total} times in all (the board's retry budget is {budget}), so it stops here. {RC_ADVICE.get(cause,RC_ADVICE['unknown'])}"
 return False,''

def rc_last(c,task):
 r=c.execute('SELECT cause,at,who FROM board_failure_causes WHERE task=? ORDER BY id DESC LIMIT 1',(task,)).fetchone()
 return dict(r) if r else None

# ---- route recommendations (a preview only) ---------------------------------------------------------------------------------------------
ROLE_SIZES=dict(simple=('small',),complex=('big',),delegation=('small','big'),review=('small','big'),documentation=('small','big'))
RC_MIN_SAMPLES=3
def rc_recommend(c,project_id,role,days=60,now=None):
 """From comparable past work (this project when it has enough, else every project; the role's task sizes): per agent on the board, tasks,
 first-pass rate, median run time, reported cost and sample size, best first. Only agents with at least RC_MIN_SAMPLES tasks are ranked;
 the rest are listed as low_sample. Nothing routes by this."""
 now=now or time.time(); sizes=ROLE_SIZES.get(role,('small','big'))
 def gather(pid):
  stats={}
  q=f"SELECT * FROM board_tasks WHERE kind='task' AND status IN ('done','needs_you','cancelled') AND created>=? AND size IN ({','.join('?'*len(sizes))})"+(' AND project=?' if pid else '')+' ORDER BY created DESC LIMIT 2000'
  for t in c.execute(q,(now-days*86400,*sizes,*([pid] if pid else []))).fetchall():
   a=c.execute("SELECT entry,label,handoff FROM board_attempts WHERE task=? AND stage IN ('','work','fix') ORDER BY id LIMIT 1",(t['id'],)).fetchone()
   if not a or not a['entry']: continue
   key=a['entry']; g=stats.setdefault(key,dict(entry=key,label=a['label'],tasks=0,first_pass=0,run=[],cost=0.0,costed=0))
   g['tasks']+=1
   ev=[r[0] for r in c.execute('SELECT text FROM board_events WHERE task=?',(t['id'],))]
   if t['status']=='done' and not any('FIX' in e for e in ev) and not c.execute('SELECT 1 FROM board_failure_causes WHERE task=? LIMIT 1',(t['id'],)).fetchone(): g['first_pass']+=1
   h=c.execute('SELECT claimed,finished FROM prompt_handoffs WHERE id=?',(a['handoff'],)).fetchone()
   if h and h['claimed'] and h['finished']: g['run'].append(h['finished']-h['claimed'])
   try:
    for u in c.execute('SELECT cost FROM usage_tokens WHERE session=? AND cost IS NOT NULL',(a['handoff'],)): g['cost']+=float(u[0]); g['costed']+=1
   except Exception: pass
  return stats
 stats=gather(project_id) if project_id else {}
 scope='project'
 if not project_id or sum(g['tasks'] for g in stats.values())<RC_MIN_SAMPLES*2: stats=gather(''); scope='hub'
 entries={r['id']:r for r in c.execute('SELECT id,agent,model,target,enabled FROM board_agents')}
 out=[]
 for g in stats.values():
  e=entries.get(g['entry'])
  if g['entry'].startswith('leader:') or (e is not None and not e['enabled']): continue
  out.append(dict(entry=g['entry'],label=g['label'] or g['entry'],agent=e['agent'] if e else '',model=e['model'] if e else '',on_board=e is not None,
   tasks=g['tasks'],reliability=round(g['first_pass']/g['tasks'],3) if g['tasks'] else None,
   run_median_s=round(statistics.median(g['run']),1) if g['run'] else None,cost=round(g['cost'],4) if g['costed'] else None,
   cost_kind='reported' if g['costed'] else None,low_sample=g['tasks']<RC_MIN_SAMPLES))
 out.sort(key=lambda x:(x['low_sample'],-(x['reliability'] or 0),x['run_median_s'] if x['run_median_s'] is not None else 1e12))
 best=next((x for x in out if not x['low_sample'] and x['on_board']),None)
 return dict(role=role,scope=scope,days=days,routes=out,recommended=best['entry'] if best else None,
  why=(f"{best['label']}: {round(best['reliability']*100)}% first-pass success over {best['tasks']} comparable tasks"+
   (f", median {round(best['run_median_s']/60,1)} min" if best['run_median_s'] else '') if best else 'Too few comparable tasks to recommend a route yet'),
  preview_only='A recommendation only: the board routes by your order, pins, permissions, reviewer independence and limits, as before.')
