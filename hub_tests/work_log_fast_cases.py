"""A Work Log that stays fast (hub 1.275.0; hubstore/work_sum.py, hubstore/read_sets.py): the answers are those of the old way (hub_tests/work_log_before.py) on made-up histories, before the kept
rows are there, while they are made and after, whatever changes in between, for whoever asks; and the number of questions to the database does not grow with the history."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, random, sqlite3, time, unittest, unittest.mock
import store
from hubstore import board as _board, db, work_log as wl, work_sum as ws
from hubstore.read_sets import ReadSets
from hub_tests import work_log_before as old
from hub_tests.board_cases import _Base, _clear
from hub_tests.measure_history import count, fill
__all__=['ReadSetsTests','WorkLogSameTests','WorkLogFastTests']
_TABLES='board_attempts board_timings board_verify board_failures board_failure_causes board_early board_repeating cl_attempts cl_reports usage_tokens thinking_runs wl_sums board_events'.split()
def _x(q,*a):
 with store.connect() as c: return c.execute(q,a).fetchall()
def _clean():
 _clear()
 for t in _TABLES: _x('DELETE FROM '+t)
 _x("DELETE FROM prompt_handoffs WHERE from_pc='board'"); _x('DELETE FROM meta WHERE key=?',ws.WS_META)
def _bare(x):
 """An answer without what the clock says of it."""
 if isinstance(x,dict): return {k:_bare(v) for k,v in x.items() if k not in ('now','age','quiet','since_s')}
 return [_bare(v) for v in x] if isinstance(x,(list,tuple)) else round(x,3) if isinstance(x,float) else x

class _Plain(ReadSets):
 """The connection as it is: every question is asked."""
 def execute(self,sql,parameters=()): return self._c.execute(sql,parameters)
 def executemany(self,sql,seq): return self._c.executemany(sql,seq)

class ReadSetsTests(unittest.TestCase):
 """The stand-in for a connection says what the connection says."""
 def setUp(self):
  with store.connect() as c: c.executescript('CREATE TABLE IF NOT EXISTS rs_a(id INTEGER PRIMARY KEY AUTOINCREMENT,task TEXT NOT NULL,kind TEXT NOT NULL,n INTEGER); CREATE TABLE IF NOT EXISTS rs_b(task TEXT PRIMARY KEY,x TEXT)')
  self.addCleanup(lambda: [_x('DROP TABLE '+t) for t in ('rs_a','rs_b')]); rnd=random.Random(5); self.ids=[f't{i}' for i in range(30)]
  with store.connect() as c: c.executemany('INSERT INTO rs_a(task,kind,n) VALUES(?,?,?)',[(rnd.choice(self.ids),rnd.choice('ab'),rnd.randrange(9)) for _ in range(300)]); c.executemany('INSERT INTO rs_b(task,x) VALUES(?,?)',[(i,None if n%3 else 'x'+i) for n,i in enumerate(self.ids[:20])])
 ASK=[('SELECT * FROM rs_a WHERE task=? ORDER BY id',1),('SELECT kind,n FROM rs_a WHERE task=? ORDER BY id DESC LIMIT 1',1),('SELECT kind,n FROM rs_a WHERE task=? ORDER BY id DESC LIMIT 3',1),('SELECT x FROM rs_b WHERE task=?',1),
  ("SELECT 1 FROM rs_a WHERE task=? AND kind='a' AND n<>3 LIMIT 1",1),('SELECT kind,count(*) FROM rs_a WHERE task=? GROUP BY kind ORDER BY kind',1),('SELECT count(*) FROM rs_a WHERE task=?',1),('SELECT max(id) FROM rs_a WHERE task=?',1),
  ("SELECT n FROM rs_a WHERE kind='b' AND task=? ORDER BY id DESC LIMIT 1",1),('SELECT n FROM rs_a WHERE kind=? AND task=? ORDER BY id','kind'),('SELECT n FROM rs_a WHERE task=? ORDER BY id LIMIT ?','limit'),("SELECT n FROM rs_a WHERE task=? AND kind IN ('a','b') AND n IS NOT NULL ORDER BY n,id",1),
  ('SELECT EXISTS(SELECT 1 FROM rs_b WHERE task=?)',1),('SELECT a.n,b.x FROM rs_a a JOIN rs_b b ON b.task=a.task WHERE a.task=? ORDER BY a.id',1),('SELECT DISTINCT kind FROM rs_a WHERE task=? ORDER BY kind',1),("SELECT n FROM rs_a WHERE task=? AND n>4 ORDER BY CASE kind WHEN 'a' THEN 0 ELSE 1 END,id",1)]
 def same(self,s,c,ids):
  for q,how in self.ASK:
   for i in ids:
    args={1:(i,),'kind':('ab'[len(i)%2],i),'limit':(i,2)}[how]; want=[tuple(r) for r in c.execute(q,args)]; got=s.execute(q,args).fetchall(); self.assertEqual([tuple(r) for r in got],want,(q,args)); first=s.execute(q,args).fetchone(); self.assertEqual(tuple(first) if first else None,want[0] if want else None)
    if got and how==1 and 'count' not in q and 'max' not in q and 'EXISTS' not in q: self.assertEqual(list(got[0].keys()),list(c.execute(q,args).fetchone().keys())); self.assertEqual(dict(got[0]),dict(c.execute(q,args).fetchone()))
 def test_the_same_answers_known_or_not_and_after_a_write(self):
  with store.connect() as c:
   c.execute('BEGIN IMMEDIATE'); s=ReadSets(c).know(self.ids[:25],['other']); every=[*self.ids,'nobody','other']; self.same(s,c,every)
   s.execute("UPDATE rs_a SET n=n+1 WHERE task='t3'"); self.same(s,c,every); s.execute("DELETE FROM rs_b WHERE task='t1'"); s.execute('INSERT INTO rs_a(task,kind,n) VALUES(?,?,?)',('t29','a',1)); s.executemany('INSERT INTO rs_b(task,x) VALUES(?,?)',[('t28','z')]); self.same(s,c,every)
 def test_a_savepoint_undoes_what_was_written_under_it_and_nothing_else(self):
  with store.connect() as c:
   c.execute('BEGIN IMMEDIATE'); s=ReadSets(c).know(self.ids); n=lambda: s.execute('SELECT n FROM rs_a WHERE id=?',(1,)).fetchone()[0]; was=n()
   s.execute('SAVEPOINT one'); s.execute('RELEASE one'); s.execute('SAVEPOINT one'); n(); s.execute('ROLLBACK TO one'); s.execute('RELEASE one')
   s.execute('SAVEPOINT one'); s.execute('UPDATE rs_a SET n=77 WHERE id=1'); self.assertEqual(n(),77); s.execute('SAVEPOINT two'); s.execute('UPDATE rs_a SET n=78 WHERE id=1'); s.execute('ROLLBACK TO two'); s.execute('RELEASE two'); self.assertEqual(n(),77); s.execute('SAVEPOINT three'); s.execute('RELEASE three')
   s.execute('ROLLBACK TO one'); s.execute('RELEASE one'); self.assertEqual(n(),was); s.execute('SAVEPOINT four'); s.execute('UPDATE rs_a SET n=5 WHERE id=1'); s.execute('RELEASE four'); self.assertEqual(n(),5); self.assertTrue(s.in_transaction)
   with self.assertRaises(sqlite3.Error): s.execute('SELECT nope FROM rs_a WHERE id=?',(1,))
   self.assertEqual(n(),5)
 def test_many_ids_are_one_question_and_a_table_with_nothing_none(self):
  asked=[]
  class Counts:
   def __init__(self,c): self.c=c
   def execute(self,*a): asked.append(a[0]); return self.c.execute(*a)
  with store.connect() as c:
   s=ReadSets(Counts(c)).know(self.ids)
   for i in self.ids: s.execute('SELECT * FROM rs_a WHERE task=? ORDER BY id',(i,)); s.execute('SELECT n FROM rs_a WHERE task=? AND kind=?',(i,'a')); s.execute('SELECT 1 FROM rs_a')
   self.assertEqual(len(asked),3); c.execute('DELETE FROM rs_b'); asked.clear()
   for i in range(50): self.assertEqual(s.execute('SELECT * FROM rs_b WHERE x LIKE ?',(f'%{i}%',)).fetchall(),[])
   self.assertLessEqual(len(asked),4)

class _History(_Base):
 N=(100,30,20)
 def setUp(self):
  super().setUp(); _clean(); self.addCleanup(_clean); self.rnd=random.Random(int(self.t,16)); self.projects,self.pcs=fill(store,*self.N,seed=self.rnd.random()); self.spice()
 def pick(self,q="SELECT id FROM board_tasks WHERE status='done' AND kind='task'",n=1): ids=sorted(r[0] for r in _x(q)); return self.rnd.sample(ids,min(n,len(ids)))
 def spice(self):
  """What a real history has besides."""
  r=self.rnd; now=time.time(); some=self.pick(n=60)
  with store.connect() as c:
   for k in range(8):   # items with their tasks, one of them cancelled now and then
    i=f'item{k}{self.t}'; kids=some[k*4:k*4+4]; c.execute("INSERT INTO board_tasks(id,kind,project,title,status,created,updated,finished,created_by) VALUES(?,'product',?,?,?,?,?,?,?)",(i,self.projects[k],f'Item {k}',r.choice(('done','done','underway','cancelled')),now-90000,now-5000-k,now-5000-k,'web'))
    c.execute(f"UPDATE board_tasks SET product=? WHERE id IN ({','.join('?'*len(kids))})",(i,*kids)); c.execute('INSERT INTO board_events(task,at,text) VALUES(?,?,?)',(i,now,'The leader reviewed the whole item: PASS'))
    if k%2: c.execute("UPDATE board_tasks SET status='cancelled' WHERE id=?",(kids[0],))
    if k==3: c.execute("INSERT INTO board_repeating(task,job) VALUES(?,'weekly')",(i,))
   for t in some[32:36]: c.execute("INSERT INTO board_early(task,state) VALUES(?,'review')",(t,))
   for t in some[36:42]: c.execute("UPDATE board_verify SET closed_by='web',closed=? WHERE task=?",(now,t)); c.execute('INSERT INTO board_events(task,at,text) VALUES(?,?,?)',(t,now,'Marked done by you'))
   for t in some[42:46]: c.execute("UPDATE board_verify SET stale=?,stale_why='x' WHERE task=?",(now,t))
   for t in some[46:50]: h='ph_t'+t; c.execute("INSERT INTO prompt_handoffs(id,from_device,from_pc,to_device,prompt,agent,created,status,claimed_by,claimed,finished,model) VALUES(?,'web','board',?,'x','codex',?,'answered',?,?,?,'Vibe/GLM-5')",(h,self.pcs[0],now-900,'gone key',now-800,now-700)); c.execute("INSERT INTO board_timings(task,handoff,kind,at,seconds) VALUES(?,?,'work',?,3)",(t,h,now))
   for t in some[50:54]: c.execute('UPDATE board_tasks SET handoff=? WHERE id=?',('api' if t<some[51] else 'ph_missing',t)); c.execute("INSERT INTO board_attempts(task,handoff,stage,label,at) VALUES(?,'api','review','The leader',?)",(t,now))
   for t in some[54:58]: c.execute("UPDATE board_tasks SET created_by='readme-refresh',size='big' WHERE id=?",(t,))
   for n,(h,) in enumerate(c.execute("SELECT id FROM prompt_handoffs WHERE from_pc='board' ORDER BY id LIMIT 60").fetchall()): c.execute("INSERT INTO thinking_runs(handoff,level,state,at) VALUES(?,?,?,?)",(h,('low','high','medium')[n%3],('taken','refused','sent')[n%3] if n%5 else 'taken',now))
   c.execute("UPDATE cl_reports SET model='Claude-Opus-5-5' WHERE attempt%7=0"); c.execute("INSERT INTO cl_reports(attempt,key,event,model,output,at,updated) SELECT attempt,key,event||'b','gpt-5.4',output,at,updated FROM cl_reports WHERE attempt%3=0"); c.execute('UPDATE cl_attempts SET cost=NULL WHERE id%9=0')
 FILTERS=[{},*({'outcome':o} for o in wl.WL_OUTCOMES),{'model':'OPUS'},{'model':'gpt'},{'provider':'claude'},{'provider':'vibe'},{'agent':'pc1'},{'agent':'worker'},{'agent':'gone'},{'file':'src/A7'},{'file':'readme'},{'failure':'tests'},{'failure':'failed'},{'text':'task 1'},{'text':'WORDS'},{'kind':'product'},{'kind':'task','outcome':'partial'},{'outcome':'verified','model':'opus','agent':'pc'}]
 def same(self,who=('web',),filters=None):
  for w in who:
   for f in filters or [{},*self.rnd.sample(self.FILTERS,9)]:
    a,b=old.work_log_search(w,f,0,200),wl.work_log_search(w,f,0,200); self.assertEqual(b['total'],a['total'],(w,f)); self.assertEqual(b['items'],a['items'],(w,f)); c=wl.work_log_search(w,f,7,5); self.assertEqual((c['total'],c['items']),(a['total'],a['items'][7:12]))
   for by in self.rnd.sample(wl.WL_BY,3):
    a,b=old.work_log_performance(w,90,by),wl.work_log_performance(w,90,by); key=lambda g: g['key']; self.assertEqual(_bare(sorted(b['groups'],key=key)),_bare(sorted(a['groups'],key=key)),(w,by)); self.assertEqual([g['tasks'] for g in b['groups']],[g['tasks'] for g in a['groups']])
 def made(self,later=400):
  """All rows made, as some minutes after the start."""
  now=time.time(); ws.wl_settle(now-later) if ws._marks_now() is None else None
  for n in range(60):
   if not ws.wl_settle(now,40): return n
  self.fail('it never ends')

class WorkLogSameTests(_History):
 def test_before_while_and_after_the_rows_are_made(self):
  self.same(filters=self.FILTERS); ws.wl_settle(time.time()-600,30); self.assertGreater(_x('SELECT count(*) FROM wl_sums')[0][0],0); self.same(filters=self.FILTERS[:12]); self.made(); n=_x("SELECT count(*) FROM wl_sums WHERE outcome<>''")[0][0]; self.assertGreater(n,90); self.same(filters=self.FILTERS)
  with unittest.mock.patch.object(ws,'ws_made',side_effect=AssertionError('worked out again')):   # they are used, not made again
   ids=[t for t in _x("SELECT t.id AS id,t.status AS status,t.updated AS updated,"+ws.WS_COLS+" FROM board_tasks t JOIN wl_sums s ON s.task=t.id WHERE t.status IN ('done','cancelled') AND t.updated<?",time.time()-400)]
   with store.connect() as c: tail=ws._ws_tail(c,ws._marks(c)); self.assertGreater(len(ws.ws_read(c,[t for t in ids if t['id'] not in tail and t['outcome']])),70)
 def test_what_changes_after_the_rows_were_made_counts_at_once(self):
  self.made(); r=self.rnd; now=time.time(); ids=self.pick(n=40); outs=lambda t: next(x['outcome'] for x in wl.work_log_search('web',{},0,200)['items'] if x['id']==t)
  with store.connect() as c:
   ev=lambda t,s: c.execute('INSERT INTO board_events(task,at,text) VALUES(?,?,?)',(t,now,s))
   ev(ids[0],'Failure cause: the disk is full'); ev(ids[1],'pc9 took over: out of usage'); ev(ids[2],'Sent back: FIX it'); c.execute("UPDATE board_tasks SET status='todo',finished=NULL,updated=? WHERE id=?",(now,ids[3])); c.execute("UPDATE board_tasks SET status='cancelled',updated=? WHERE id=?",(now,ids[4]))
   c.execute("INSERT INTO board_verify(task,verdict,findings,evidence,created) VALUES(?,'verified','[]','{\"touched\":[\"new/file.py\"]}',?)",(ids[5],now)); c.execute("INSERT INTO board_failure_causes(task,at,cause) VALUES(?,?,'network')",(ids[6],now)); c.execute("INSERT INTO board_failures(task,at,text) VALUES(?,?,'It broke') ON CONFLICT(task) DO UPDATE SET at=excluded.at,text=excluded.text",(ids[7],now))
   c.execute("INSERT INTO board_attempts(task,handoff,stage,label,at) VALUES(?,'ph_none','work','pc7 (codex)',?)",(ids[8],now)); c.execute("INSERT INTO board_early(task,state) VALUES(?,'review') ON CONFLICT(task) DO UPDATE SET state=excluded.state",(ids[9],))
   a=c.execute('SELECT id FROM cl_attempts WHERE task=?',(ids[10],)).fetchall(); c.execute("INSERT INTO cl_reports(attempt,key,event,model,output,at,updated) VALUES(?,'late','late','late-model',99999,?,?)",(a[0][0],now,now)); c.execute('UPDATE cl_attempts SET updated=? WHERE id=?',(now,a[0][0]))
   c.execute("UPDATE tokens SET label='Renamed computer' WHERE id=?",(self.pcs[1],)); c.execute("UPDATE board_tasks SET title='Another title',detail='zebra' WHERE id=?",(ids[11],)); c.execute("UPDATE usage_tokens SET input=input+5 WHERE id%4=0")
  self.same(); self.assertEqual(wl.work_log_search('web',{'agent':'renamed'})['total'],old.work_log_search('web',{'agent':'renamed'})['total']); self.assertGreater(wl.work_log_search('web',{'agent':'renamed'})['total'],0); self.assertGreaterEqual(wl.work_log_search('web',{'text':'ZEBRA'})['total'],1); self.assertGreaterEqual(wl.work_log_search('web',{'file':'new/file'})['total'],1)
  later=now+130   # the marks move on, and the rows are made again
  for n in (0,130,260):
   while ws.wl_settle(later+n,50): pass
   self.same(filters=self.FILTERS[1:16])
 def test_what_goes_is_gone_from_the_answers(self):
  self.made(); now=time.time()
  with store.connect() as c: c.execute("UPDATE prompt_handoffs SET created=created-60*86400 WHERE from_pc='board' AND id IN (SELECT id FROM prompt_handoffs WHERE from_pc='board' ORDER BY id LIMIT 50)")
  store.prompt_handoffs_poll(self.w1); from_=_x("SELECT count(*) FROM prompt_handoffs WHERE from_pc='board'")[0][0]
  with store.connect() as c:
   from hubstore.prompt_handoffs import _tidy
   _tidy(c,now)
  self.assertLess(_x("SELECT count(*) FROM prompt_handoffs WHERE from_pc='board'")[0][0],from_+1); self.same()
  p=self.projects[2]; store.project_delete(p,confirm=p); self.assertEqual(_x('SELECT 1 FROM wl_sums WHERE task NOT IN (SELECT id FROM board_tasks)'),[]); self.same(); t=self.pick()[0]; store.board_task_remove(t); self.assertEqual(_x('SELECT 1 FROM wl_sums WHERE task=?',t),[]); self.same(filters=self.FILTERS[:8])
 def test_after_a_time_on_an_older_hub(self):
  """It writes and tidies without a word to the rows: what it wrote and what it deleted count from the next start on."""
  self.made(); now=time.time(); ids=self.pick(n=9)
  with store.connect() as c:
   for t in ids[:3]: c.execute('INSERT INTO board_events(task,at,text) VALUES(?,?,?)',(t,now-50,'Failure cause: old hub'))
   c.execute("UPDATE board_tasks SET status='cancelled',updated=? WHERE id=?",(now-40,ids[3]))
  self.same(filters=self.FILTERS[:10])
  with store.connect() as c: c.execute("DELETE FROM prompt_handoffs WHERE from_pc='board' AND id IN (SELECT id FROM prompt_handoffs WHERE from_pc='board' ORDER BY id LIMIT 40)")
  with unittest.mock.patch.object(ws,'_BORN',now+1000):   # this hub again: from its start on, before one row is made anew, the answers are right
   self.same(filters=self.FILTERS)
   for n in range(60):
    if not ws.wl_settle(now+1200,50): break
    if n==1: self.same(filters=self.FILTERS[:10])
   self.same()
 def test_a_clock_that_was_ahead_at_the_start(self):
  self.made(); now=time.time()
  with unittest.mock.patch.object(ws,'_BORN',now+86400):
   for _ in range(60):
    if not ws.wl_settle(piece=50): break
   else: self.fail('the same rows are made again and again')
   self.assertEqual(ws._BORN<now+60,True); self.same()
 def test_rows_of_another_kind_are_made_anew(self):
  self.made(); _x("UPDATE wl_sums SET outcome='failed',models='[\"wrong\"]'"); _x('UPDATE wl_sums SET v=v+1'); self.same(filters=self.FILTERS[1:9]); _x("UPDATE meta SET value='{}' WHERE key=?",ws.WS_META); _x('UPDATE wl_sums SET v=1'); self.same(filters=self.FILTERS[1:9]); self.made(); self.same(filters=self.FILTERS[1:9])
 def test_a_computer_with_a_new_key(self):
  from hubstore.key_hygiene import _retire_in
  self.made(); new=store.tokens_create('New key '+self.t)['id']
  with store.connect() as c: c.execute('BEGIN IMMEDIATE'); _retire_in(c,self.pcs[2],new)
  self.assertEqual(_x('SELECT 1 FROM wl_sums WHERE hosts LIKE ?',f'%{self.pcs[2]}%'),[]); self.same(filters=[{},{'agent':'new key'},{'agent':'pc2'}]); self.assertGreater(wl.work_log_search('web',{'agent':'new key'})['total'],5)
 def test_a_quiet_hub_writes_nothing(self):
  self.made(); now=time.time()
  for n in (200,400,600): ws.wl_settle(now+n)
  with store.connect() as c: was=_x('SELECT * FROM meta WHERE key=?',ws.WS_META)[0]['value']
  with unittest.mock.patch.object(ws,'_made',side_effect=AssertionError('made again')): self.assertEqual(ws.wl_settle(now+900),0)
  self.assertEqual(_x('SELECT * FROM meta WHERE key=?',ws.WS_META)[0]['value'],was)
 def test_each_sees_only_what_they_may_read(self):
  key=store.tokens_create('Narrow '+self.t)['id']
  with store.connect() as c:
   c.execute('UPDATE tokens SET restricted=? WHERE id=?',(time.time(),key))
   for p in self.projects[:3]: c.execute('INSERT INTO grants(project,device) VALUES(?,?)',(p,key))
  self.made(); mine=wl.work_log_search(key,{})['total']; self.assertTrue(0<mine<wl.work_log_search('web',{})['total']); self.same(who=(key,)); self.same(who=(key,self.pcs[0]),filters=[{},{'outcome':'failed'},{'project_id':self.projects[1]},{'project_id':self.projects[5]}])
 def test_a_run_that_is_still_out_is_worked_out_each_time(self):
  t=self.pick()[0]; _x("UPDATE prompt_handoffs SET status='claimed',finished=NULL,model='' WHERE id IN (SELECT handoff FROM board_attempts WHERE task=?)",t); self.made(); self.assertEqual(_x('SELECT outcome FROM wl_sums WHERE task=?',t)[0][0],''); self.same(filters=self.FILTERS[:4])
  _x("UPDATE prompt_handoffs SET status='answered',model='very-new',finished=? WHERE id IN (SELECT handoff FROM board_attempts WHERE task=?)",time.time(),t); self.assertEqual(wl.work_log_search('web',{'model':'very-new'})['total'],1); self.same(filters=self.FILTERS[:4])
 def test_the_newest_count_where_a_period_has_more_than_it_reads(self):
  self.made(); newest={r[0] for r in _x("SELECT size||created_by FROM board_tasks WHERE kind='task' ORDER BY created DESC LIMIT 40")}
  with unittest.mock.patch.object(wl,'WL_SCAN',40),unittest.mock.patch.object(old,'WL_SCAN',40): self.same(filters=self.FILTERS[:3]); self.assertEqual(sum(g['tasks'] for g in wl.work_log_performance('web',90)['groups']),40); self.assertTrue(newest)
 def test_the_board_reads_the_same_in_sets(self):
  r=self.rnd; ids=self.pick("SELECT id FROM board_tasks WHERE status NOT IN ('done','cancelled')",20); now=time.time()
  with store.connect() as c:
   for t in ids[:4]: c.execute("INSERT INTO board_paused(task,at,by) VALUES(?,?,?)",(t,now,r.choice(('web','person'))))
   for t in ids[4:7]: c.execute("INSERT INTO board_not_before(task,at,tz) VALUES(?,?,'UTC')",(t,now+r.choice((-900,90000))))
   for t in ids[7:10]: c.execute("INSERT INTO board_groups(task,scope,name) VALUES(?,'project:x','docs')",(t,)); c.execute("INSERT INTO board_ask(task,ask) VALUES(?,1)",(t,))
   for t in ids[10:13]: c.execute('INSERT INTO board_folders(id,task,path,access,state,at) VALUES(?,?,?,?,?,?)',('f'+t,t,'/tmp/x','read',r.choice(('needs_ok','allowed')),now)) if 'path' in self.cols(c,'board_folders') else None
   for t in ids[13:16]: c.execute('UPDATE board_tasks SET depends=? WHERE id=?',(json.dumps([ids[0],'gone']),t))
  self.made()
  def plain(f):
   with unittest.mock.patch.object(_board,'ReadSets',_Plain),unittest.mock.patch('time.time',lambda: now): return f()
  def sets(f):
   with unittest.mock.patch('time.time',lambda: now): return f()
  for f in (lambda: store.board_list(),lambda: store.board_list('web',self.projects[1],5),lambda: store.board_list(self.pcs[0]),lambda: store.board_completed('web','runs'),lambda: store.board_completed('web','tasks',limit=100)): self.assertEqual(sets(f),plain(f))
  for w,p in (('web',''),('web',self.projects[3]),(self.pcs[1],'')): a=old.board_counts(w,p); b=store.board_list(w,p); self.assertEqual(b['completed_total'],a[1]); self.assertEqual([{**j,'last':(j['last'] or {}).get('at')} for j in b['repeating']['jobs']],[{**j,'last':(j['last'] or {}).get('at')} for j in a[0]])
 def cols(self,c,t): return c.execute(f'SELECT * FROM {t} LIMIT 0').description and [x[0] for x in c.execute(f'SELECT * FROM {t} LIMIT 0').description]
 def test_a_look_at_the_board_does_the_same_in_sets(self):
  """Two looks at the same board, one with a plain connection: the same notes, the same work goes out."""
  store.board_settings_set(parallel=30); self.roster(); open_="SELECT id,status,stage,note,assignee,reviewer FROM board_tasks WHERE status NOT IN ('done','cancelled') ORDER BY id"; seen=[]
  for how in (_Plain,ReadSets):
   _x("UPDATE board_tasks SET status='todo',stage='',note='',handoff='',assignee='',tries=0 WHERE status NOT IN ('done','cancelled')"); _listen_again(self)
   with unittest.mock.patch.object(_board,'ReadSets',how): got=store.board_tick()
   seen.append((got['sent'],[tuple(x) for x in _x(open_)]))
   for h in _x("SELECT id FROM prompt_handoffs WHERE from_pc<>'board' AND status IN ('pending','claimed')"): store.prompt_handoff_cancel(h[0])
  self.assertGreater(seen[0][0],0); self.assertEqual(seen[0],seen[1])
def _listen_again(self):
 for k in (self.w1,self.w2,self.s): store.prompt_handoffs_poll(k)

@unittest.skipIf(db.PG,'counts the questions of the SQLite connection')
class WorkLogFastTests(_History):
 N=(500,200,25)
 def test_the_questions_do_not_grow_with_the_history(self):
  """A page is under a hundred questions, as many with 700 finished tasks as with 1,400."""
  self.made(); ask={'list':lambda: store.board_list(),'search':lambda: wl.work_log_search('web',{}),'outcome':lambda: wl.work_log_search('web',{'outcome':'failed'}),'words':lambda: wl.work_log_search('web',{'text':'task'}),'day':lambda: wl.work_log_daily('web',168),'done':lambda: store.board_completed('web')}
  store.board_tick(); first={k:count(store,f,0)[0] for k,f in ask.items()}; self.assertLess(max(first.values()),100,first); self.assertLess(count(store,store.board_tick,0)[0],250)   # what it hands out is asked about one after another
  self.assertLess(count(store,lambda: wl.work_log_performance('web',90),0)[0],100)
  fill(store,500,200,0,seed=self.rnd.random()); self.made(0); more={k:count(store,f,0)[0] for k,f in ask.items()}
  for k in ask: self.assertLess(more[k],first[k]+16,(k,first,more))
