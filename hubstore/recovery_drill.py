"""Unattended recovery drill (hub 1.162.0; December 20 review, reliability item 5; docs/recovery-drill.md).

One disposable project goes through the whole path a board task takes when things go wrong, with nobody at the keyboard:
claim, a recovery draft, its computer shutting down (it stops checking in and its lease runs out), fallback to a second computer that resumes
from the draft, the first computer coming back and being refused, the change waiting for review and approval, and a simulated deployment.
Each step is checked, and so is the end: exactly one accepted result (one proposal landed, the task done once) and exactly one external
action (one deploy sync handed to the home computer, approved once, claimed once). The drill then reads the task back through the Work Log,
the replay plan and the capacity view, so those views are tried with the records a real recovery leaves.

recovery_drill_run (admin, portal) runs it in a separate Python process with a data folder of its own that is deleted afterwards, so the
live hub's projects, board and keys are never touched; it uses the code the hub is running. `python -m hubstore.recovery_drill` does the
same from a shell (with AI_DATA pointing at an empty folder). Nothing here talks to a network or a real computer."""
import json, os, subprocess, sys, tempfile, time

STEPS=('setup','claim','draft','shutdown','fallback','resume','stale_refused','proposal','review_wait','approval','one_result',
       'deploy_held','deploy_once','deployed','one_action','work_log','replay','capacity')

def _check(out,step,ok,detail=''):
 out.append(dict(step=step,ok=bool(ok),detail=str(detail)[:300]))
 if not ok: raise AssertionError(f'{step}: {detail}')

def drill():
 """Run the drill against the hub storage this process uses. Call it only in a fresh data folder: it changes board settings and adds keys
 and a project. Returns {'ok', 'steps': [{step, ok, detail}], 'seconds'}."""
 import store
 start=time.time(); out=[]
 try:
  t=os.urandom(3).hex()
  w1,w2,home=(store.tokens_create(f'Drill {n} {t}')['id'] for n in ('worker one','worker two','home'))
  for k in (w1,w2,home): store.prompt_handoffs_poll(k)
  for k in (w1,w2): store.board_agent_set(k,'worker','opencode')
  from hubstore import worker_status
  with store.connect() as c:   # each worker reports what it has, as a real receiver does, so the capacity view has something to show
   for k in (w1,w2): worker_status.record(c,k,dict(ready=True,reason='ready',profiles=[],cpus=4,memory_mb=8192,load=0),time.time())
  store.board_agent_set(home,'strong','claude','opus')   # the supervisor breaks the item down (no leader is set up)
  store.board_settings_set(review='off',any_agent=False,merge_reviewed=False,lease_minutes=3,failover=False)
  p=store.create_project('Recovery drill '+t)['id']; store.home_set(p,home)
  tid=store.board_task_add('Publish the drill report','Write report.txt with one line.',project_id=p,deploy_after=True)['id']
  def waiting(k):
   return [w for w in store.prompt_handoffs_poll(k)['waiting'] if w['from_device']=='web' and w['prompt'].startswith('# ')]
  store.board_tick(); plan=waiting(home)
  _check(out,'setup',len(plan)==1,f'project {p}, item {tid}, breakdown sent to the supervisor')
  store.prompt_handoff_reply(home,plan[0]['id'],json.dumps({'tasks':[{'title':'Write the drill report','size':'small'}]}))   # one task: the item is the task
  for _ in range(3):
   store.board_tick(); first={k:waiting(k) for k in (w1,w2)}
   if any(first.values()): break
  a=next((k for k,v in first.items() if v),None); _check(out,'claim',a,'offered to '+('worker one' if a==w1 else 'worker two'))
  b=w2 if a==w1 else w1
  h1=first[a][0]['id']
  claim=store.prompt_handoff_claim(a,h1,lease=True,attempt_id='a'*32)
  marker='drill-'+t
  draft=dict(revision=0,draft='Report prepared. The line for report.txt is '+marker)
  store.prompt_handoff_report(a,h1,'running',checkpoint=draft)
  _check(out,'draft',claim.get('lease_seconds'),f"lease of {claim.get('lease_seconds')} s, draft kept")
  # the first computer shuts down: it never checks in again, and its lease runs out
  store.prompt_handoffs_poll(b)
  store.board_tick(now=time.time()+claim['lease_seconds']+5)
  with store.connect() as c:
   st=c.execute('SELECT status FROM prompt_handoffs WHERE id=?',(h1,)).fetchone()[0]
  _check(out,'shutdown',st=='expired',f'first claim is {st}')
  second=waiting(b); _check(out,'fallback',len(second)==1,f'{len(second)} task(s) offered to the other computer')
  h2=second[0]['id']
  resumed=store.prompt_handoff_claim(b,h2,lease=True,attempt_id='b'*32)
  _check(out,'resume',resumed.get('resume')==draft,'the second computer starts from the first one\'s draft')
  refused=0
  for call in (lambda: store.prompt_handoff_report(a,h1,'running',checkpoint=draft),lambda: store.prompt_handoff_reply(a,h1,'late answer')):
   try: call()
   except ValueError: refused+=1
  _check(out,'stale_refused',refused==2,'the first computer, back up, cannot report or answer')
  prop=store.propose_change(project_id=p,base_revision=0,title='Drill report',edits=[{'path':'report.txt','content':marker+'\n'}],
                            auth=b,worker_handoff=h2)
  _check(out,'proposal',prop.get('id'),'change proposed: '+str(prop.get('id')))
  store.prompt_handoff_reply(b,h2,'Report written: report.txt')
  store.board_tick()
  _check(out,'review_wait',store.get_project(p,history=False)['revision']==0 and not store.tasks_claim(home),'nothing lands or deploys before approval')
  store.approval_approve(prop['id']); store.board_tick()
  task=store.board_task_get('web',tid)
  _check(out,'approval',task['status']=='done',f"task is {task['status']}")
  with store.connect() as c:
   landed=c.execute("SELECT COUNT(*) FROM change_proposals WHERE project=? AND state='approved'",(p,)).fetchone()[0]
  rev=store.get_project(p,history=False)['revision']
  _check(out,'one_result',landed==1 and rev==1,f'{landed} proposal landed, project at revision {rev}')
  held=[r for r in store.deploys_held() if r['project']==p]
  _check(out,'deploy_held',len(held)==1,f'{len(held)} deploy waiting for approval')
  store.deploy_approve(held[0]['id'],held[0]['revision'])
  try: store.deploy_approve(held[0]['id'],held[0]['revision']); twice=True
  except ValueError: twice=False
  _check(out,'deploy_once',not twice,'a second approval is refused')
  got=store.tasks_claim(home)
  _check(out,'deployed',[r['id'] for r in got]==[held[0]['id']],'the home computer takes the one sync')
  store.tasks_report(home,held[0]['id'],'done','Simulated deployment succeeded'); store.board_tick()
  with store.connect() as c:
   syncs=c.execute("SELECT COUNT(*) FROM tasks WHERE project=? AND kind='sync'",(p,)).fetchone()[0]
  _check(out,'one_action',syncs==1 and not store.tasks_claim(home),f'{syncs} sync task in all, nothing more to claim')
  log=store.work_log_task('web',tid)
  st=[x.get('status') for x in log['attempts']]
  ok=log['status']=='done' and h1 in [x.get('handoff') for x in log['attempts']] and h2 in [x.get('handoff') for x in log['attempts']]
  _check(out,'work_log',ok,f"{len(log['attempts'])} attempts ({', '.join(map(str,st))}), outcome {log['outcome'].get('label','')}, events: {', '.join(log['kinds'])}")
  plan=store.board_replay_plan(tid)
  _check(out,'replay',plan.get('base_revision')==0 and plan.get('deploy_intent') is True and len(plan.get('routing') or [])>=2,
         f"replay starts from revision {plan.get('base_revision')}, saved {plan.get('saved_revisions')}, {len(plan.get('routing') or [])} routing records")
  view=store.board_capacity_view()
  _check(out,'capacity',len(view.get('hosts') or [])>=1 and all(not h['held']['tasks'] for h in view['hosts']),f"{len(view['hosts'])} computer(s) in the capacity view, nothing held: "+
         str(all(not h['held']['tasks'] for h in view['hosts'])))
  ok=True
 except AssertionError: ok=False
 except Exception as e:
  out.append(dict(step='error',ok=False,detail=f'{type(e).__name__}: {e}'[:300])); ok=False
 return dict(ok=ok,steps=out,seconds=round(time.time()-start,2))

def recovery_drill_run(timeout: int=120):
 """Admin (portal): run the unattended recovery drill in a separate process with a data folder of its own (deleted afterwards), on the code
 this hub runs. Changes nothing on this hub. Returns {ok, steps: [{step, ok, detail}], seconds}; a step that failed says why."""
 if isinstance(timeout,bool) or not isinstance(timeout,int) or not 10<=timeout<=600: raise ValueError('timeout is 10 to 600 seconds')
 root=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
 with tempfile.TemporaryDirectory(prefix='aihub-drill-') as tmp:
  env={k:v for k,v in os.environ.items() if not k.startswith(('AI_DB','AI_PG','DATABASE_URL'))}
  env.update(AI_DATA=tmp,AI_BACKGROUND='0',WEB_TOKEN_FILE=os.path.join(tmp,'web-token'),AI_SETUP_CODE_FILE=os.path.join(tmp,'no-setup-code'),
             AIHUB_CONFIG=os.path.join(tmp,'client.json'),PYTHONDONTWRITEBYTECODE='1')
  with open(env['WEB_TOKEN_FILE'],'w') as f: f.write(os.urandom(16).hex())
  began=time.time()
  try:
   r=subprocess.run([sys.executable,'-m','hubstore.recovery_drill'],cwd=root,env=env,capture_output=True,text=True,timeout=timeout)
  except subprocess.TimeoutExpired:
   return dict(ok=False,steps=[dict(step='timeout',ok=False,detail=f'the drill did not finish in {timeout} s')],seconds=timeout)
  last=[l for l in r.stdout.splitlines() if l.startswith('{')]
  if not last: return dict(ok=False,steps=[dict(step='error',ok=False,detail=(r.stderr or r.stdout)[-300:])],seconds=0)
  got=json.loads(last[-1]); got['wall_seconds']=round(time.time()-began,1)
  return got

if __name__=='__main__':
 if not os.environ.get('AI_DATA'): raise SystemExit('Set AI_DATA to an empty folder: the drill changes the hub storage it runs against.')
 import io, contextlib
 with contextlib.redirect_stdout(io.StringIO()): got=drill()   # keep the one JSON line clean of anything the hub prints
 print(json.dumps(got))
