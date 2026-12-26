"""How long the board and the Work Log take on a hub with a long history (hub 1.275.0; docs/work-log.md): a throwaway hub on SQLite, in a folder of its own that is deleted, with
made-up tasks. Counts the queries and the time of each call. Not a test: run it by hand.

 python3 hub_tests/measure_history.py [finished tasks] [finished runs of repeating jobs] [open tasks]      the default is 6000 0 40"""
import os, random, shutil, sys, tempfile, time
from pathlib import Path
def fill(store,done,runs,open_,seed=1):
 """A history like a busy hub's: each task with its events, one or two attempts, their hand-offs, the check of its claims, some failures and costs."""
 rnd=random.Random(seed); now=time.time(); projects=[store.create_project(f'Project {i}')['id'] for i in range(12)]
 pcs=[store.tokens_create(f'pc{i} (computer)')['id'] for i in range(4)]
 agents=[store.board_agent_set(p,'worker',a,max_parallel=2)['id'] for p,a in zip(pcs,('claude','codex','opencode','claude'))]
 T=[]; E=[]; A=[]; H=[]; V=[]; F=[]; C=[]; R=[]; CA=[]; CR=[]; U=[]
 for i in range(done+runs+open_):
  run=done<=i<done+runs; live=i>=done+runs; id='u'+format(rnd.getrandbits(124),'031x'); at=now-9000-rnd.random()*80*86400 if not live else now-4000-rnd.random()*3000; end=at+rnd.random()*7200
  state=rnd.choice(('todo','todo','underway','review','needs_you')) if live else ('done' if rnd.random()<.93 else 'cancelled'); n=1+(rnd.random()<.3); hs=[]; p=rnd.randrange(4)
  if state=='todo': n=0
  E.append((id,at,'Added by you'))
  for k in range(n):
   h='ph_'+format(rnd.getrandbits(80),'020x'); hs.append(h); s=at+k*600; e=None if state=='underway' and k==n-1 else s+rnd.random()*1800; model=rnd.choice(('','claude-opus-5-5','gpt-5.4','claude-sonnet-5'))
   H.append((h,'web','board',pcs[p],'Do it','claude',s,'claimed' if e is None else 'answered',pcs[p],s+rnd.random()*60,e,'Done: it works',model)); A.append((id,h,'work' if not k else rnd.choice(('fix','review')),agents[p],f'pc{p} (claude)',s))
   E+=[(id,s,f'Handed to pc{p} (claude)'),(id,s+9,f'pc{p} (claude) took it')]
   if e: E.append((id,e,f'pc{p} (claude) finished it'))
   CA.append((id,projects[i%12],h,s,'2026-12','settled',e,e,rnd.random(),s)); CR.append((len(CA),pcs[p],h+'-1','claude-opus-5-5',100,rnd.randrange(900),s,s))
   if rnd.random()<.5: U.append((s,pcs[p],h,projects[i%12],'claude-opus-5-5',rnd.randrange(900),rnd.randrange(900),rnd.random() if rnd.random()<.3 else None,h+'-1'))
  if n>1: E.append((id,at+500,'The reviewer sent it back: FIX the test'))
  if rnd.random()<.1 and hs: E.append((id,at+300,'Failure cause: tests failed')); C.append((id,at+300,'tests')); F.append((id,at+300,'pc','The tests failed'))
  if state=='done': E.append((id,end,'Done: checks passed'))
  if hs and state!='underway': V.append((id,hs[-1],rnd.choice(('verified','unverified','mismatch')),'[]','{"touched":["src/a%d.py","README.md"],"saves":[%d]}'%(i%50,i),end))
  if run: R.append((id,('readme-refresh','dependency-scan','memory-check')[i%3]))
  T.append((id,'task',projects[i%12],'',f'Task {i}','Some words about it. '*8,rnd.choice((1,2,3)),state,agents[p] if n else '',hs[-1] if hs and state=='underway' else '','It works. '*20 if n else '','web',at,end if not live else at,None if live else end))
 with store.connect() as c:
  c.executemany('INSERT INTO board_tasks(id,kind,project,product,title,detail,priority,status,assignee,handoff,result,created_by,created,updated,finished) VALUES('+','.join('?'*15)+')',T)
  c.executemany('INSERT INTO board_events(task,at,text) VALUES(?,?,?)',E); c.executemany('INSERT INTO board_attempts(task,handoff,stage,entry,label,at) VALUES(?,?,?,?,?,?)',A)
  c.executemany('INSERT INTO prompt_handoffs(id,from_device,from_pc,to_device,prompt,agent,created,status,claimed_by,claimed,finished,reply,model) VALUES('+','.join('?'*13)+')',H)
  c.executemany('INSERT INTO board_verify(task,handoff,verdict,findings,evidence,created) VALUES(?,?,?,?,?,?)',V); c.executemany('INSERT INTO board_failures(task,at,who,text) VALUES(?,?,?,?)',F)
  c.executemany('INSERT INTO board_failure_causes(task,at,cause) VALUES(?,?,?)',C); c.executemany('INSERT INTO board_repeating(task,job) VALUES(?,?)',R)
  c.executemany('INSERT INTO cl_attempts(task,project,handoff,at,month,state,ended,settled,cost,updated) VALUES(?,?,?,?,?,?,?,?,?,?)',CA); c.executemany('INSERT INTO cl_reports(attempt,key,event,model,input,output,at,updated) VALUES(?,?,?,?,?,?,?,?)',CR)
  c.executemany('INSERT INTO usage_tokens(at,key,session,project,model,input,output,cost,event) VALUES(?,?,?,?,?,?,?,?,?)',U)
 return projects,pcs
def count(store,f,times=5):
 """(queries, the best time in ms) of a call."""
 import hubstore.db as db
 n=[0]; f()
 class Counted(db.Connection):
  def execute(self,*a,**k): n[0]+=1; return super().execute(*a,**k)
 was=db.Connection; db.close_cached(); db.Connection=Counted
 try: f(); n[0]=0; f(); q=n[0]
 finally: db.close_cached(); db.Connection=was
 best=0 if not times else 9e9
 for _ in range(times): t=time.perf_counter(); f(); best=min(best,time.perf_counter()-t)
 return q,best*1000
def main(done=6000,runs=0,open_=40):
 folder=tempfile.mkdtemp(prefix='aihub-measure-'); os.environ.update(AI_DATA=folder,AI_BACKGROUND='0'); os.environ.pop('AI_DB_URL',None)
 try:
  sys.path.insert(0,str(Path(__file__).resolve().parents[1])); import store
  _,pcs=fill(store,done,runs,open_); print(f'{done} finished tasks, {runs} finished runs of repeating jobs, {open_} open')
  def line(name,f): q,ms=count(store,f); print(f'{name:<44}{q:>7} queries {ms:>8.1f} ms',flush=True)
  if hasattr(store,'wl_settle'):
   line('Work Log search, before its summaries',lambda: store.work_log_search('web',{'outcome':'verified'})); t=time.perf_counter(); n=0
   store.wl_settle(time.time()-600)
   while store.wl_settle(): n+=1
   print(f'the summaries: {n+1} pieces, {(time.perf_counter()-t)*1000:.0f} ms in all')
  for p in pcs: store.prompt_handoffs_poll(p)
  store.board_tick(); line('board_list',lambda: store.board_list()); line('board_tick',store.board_tick)
  line('Work Log search, one page',lambda: store.work_log_search('web',{})); line('Work Log search, by outcome',lambda: store.work_log_search('web',{'outcome':'failed'})); line('Work Log search, by model',lambda: store.work_log_search('web',{'model':'opus'}))
  line('Work Log search, by file',lambda: store.work_log_search('web',{'file':'a7.py'})); line('Work Log search, by words',lambda: store.work_log_search('web',{'text':'task 12'}))
  for by in ('model','thinking'): line('how work went, by '+by,lambda: store.work_log_performance('web',90,by))
  line('the day',lambda: store.work_log_daily('web',24)); line('finished work, one page',lambda: store.board_completed('web'))
 finally: shutil.rmtree(folder,ignore_errors=True)
if __name__=='__main__': main(*map(int,sys.argv[1:4]))
