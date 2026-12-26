"""Experiments (hub 1.324.0; hubstore/experiments.py, experiment_runs.py, experiment_results.py, experiment_stats.py, docs/experiments.md): the plan is checked
and fixed, every combination runs as often as planned in a mixed order, a stop loses nothing that is done, what failed or never ran stays in sight, the limits
hold, a difference is called one only with enough runs, and the files for a paper hold everything. Over the real HTTP application."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import base64, csv, io, json, math, os, random, re, shutil, signal, subprocess, sys, tempfile, threading, time, unittest, zipfile
from pathlib import Path
import store
from hubstore import experiment_results as er, experiment_runs as ex, experiment_stats as xs, experiments as xp, text_runs as tr
from hubweb import experiment_ops, operations
from hub_tests.admins_cases import AdminBase
from hub_tests.board_cases import _Base as _Board, _t, _task
from hub_tests.talk_cases import _Base, _sql
from hub_tests.text_run_cases import _x, look, project_named, rule, text_clear, writer_pc
__all__=['ExperimentStatsTests','ExperimentCommandTests','ExperimentQuestionTests','ExperimentTaskTests','ExperimentPeopleTests','ExperimentWholeTests','ExperimentPageTests','ExperimentWordsTests']

def clear():
 for t in ('exp_trials','experiments'): _x('DELETE FROM '+t)
def told(outcome,seconds=2.0,commands='fp1',**kw): return 'Maintenance test: '+json.dumps(dict(outcome=outcome,seconds=seconds,commands=commands,**kw))

class ExperimentStatsTests(unittest.TestCase):
 def test_the_spread_and_the_interval(self):
  d=xs.xs_describe([1.0,2.0,3.0,4.0,5.0]); self.assertEqual((d['n'],d['mean'],d['median'],d['low'],d['high']),(5,3,3,1,5)); self.assertAlmostEqual(d['sd'],math.sqrt(2.5)); self.assertAlmostEqual(d['ci'][1]-3,2.7764451*math.sqrt(2.5/5),4)
  self.assertIsNone(xs.xs_describe([7])['sd']); self.assertEqual(xs.xs_describe([])['n'],0); lo,hi=xs.xs_describe([1]*8+[0]*2,True)['ci']; self.assertAlmostEqual(lo,0.4901,3); self.assertAlmostEqual(hi,0.9433,3)
 def test_a_difference_needs_enough_runs_and_every_order_is_counted(self):
  [few]=xs.xs_compare([(1,[([9,9,9],[1,1,1])])],'higher',1); self.assertEqual((few['verdict'],few['p']),('not_enough',0.1))   # 2 of 20 orders
  [d]=xs.xs_compare([(1,[([9,8,9,8,9],[1,2,1,2,1])])],'lower',1); self.assertEqual((d['verdict'],d['says'],d['exact']),('different','worse',True)); self.assertAlmostEqual(d['p'],2/252)
  [same]=xs.xs_compare([(1,[([1,2,3,4,5],[5,4,3,2,1])])],'higher',1); self.assertEqual((same['verdict'],same['difference']),('unclear',0)); [flat]=xs.xs_compare([(1,[([1]*6,[1]*6)])],'higher',1); self.assertEqual((flat['verdict'],flat['p']),('unclear',1))
 def test_several_settings_are_corrected_and_strata_keep_apart(self):
  got=xs.xs_compare([(i,[([5+j*.1 for j in range(5)],[1+j*.1 for j in range(5)])]) for i in (1,2,3)],'higher',1); self.assertTrue(all(abs(d['p_corrected']-min(1,3*d['p']))<1e-9 for d in got))
  # one setting looks better over everything only because it ran where numbers are high: inside each there is no difference
  [d]=xs.xs_compare([(1,[([10,11,10,11,10],[11,10,11,10,11]),([1],[0,1,0,1,0,1,0,1])])],'higher',1); self.assertEqual(d['verdict'],'unclear')
  [d]=xs.xs_compare([(1,[([10,11],[]),([1,2],[1,2])])],'higher',1); self.assertEqual((d['left_out'],d['n']),(1,2))
 def test_chance_is_called_a_difference_about_as_rarely_as_it_says(self):
  r=random.Random(5); hits=sum(xs.xs_compare([(1,[([r.gauss(0,1) for _ in range(5)],[r.gauss(0,1) for _ in range(5)])])],'higher',1)[0]['verdict']=='different' for _ in range(300)); self.assertLess(hits,27)   # 5 percent of 300 is 15

class _Exp(_Base):
 def setUp(self):
  super().setUp(); text_clear(); clear(); self.addCleanup(text_clear); self.addCleanup(clear); self.p=project_named('Lab '+self.t); self.addCleanup(lambda: store.project_delete(self.p,self.p) if _sql('SELECT 1 FROM projects WHERE id=?',self.p) else None)
 def check(self,plan): return self.call('experiment_check',project_id=self.p,plan=plan)
 def start(self,plan,**kw): id=self.call('experiment_save',project_id=self.p,plan=plan)['id']; return self.call('experiment_start',id=id,**kw)
 def get(self,id): return self.call('experiment_get',id=id)
 def said(self,plan): return self.check(plan).get('problem')

class ExperimentCommandTests(_Exp):
 """A command of the project on a computer. The computer is played over HTTP, and the program that it lays in is really run."""
 def setUp(self):
  super().setUp(); save(self.p,{'train.py':'print(1)\n'},'start'); _x('INSERT OR IGNORE INTO grants(project,device) VALUES(?,?)',self.p,self.pc['id']); self.on()
 def on(self,ago=0): _x('UPDATE tokens SET last_seen=? WHERE id=?',time.time()-ago,self.pc['id'])
 def plan(self,**kw):
  p=dict(question='Does a higher rate help?',what=dict(kind='command',check='train',host=self.pc['id'],image='python:3.12-slim',minutes=5),factors=[dict(name='rate',levels=['0.1','0.5']),dict(name='model',levels=['small','big one'])],repeats=2,seed=40,
   measures=[dict(name='accuracy')],limits=dict(hours=5)); p.update(kw); return p
 def jobs(self): return [t for t in store.tasks_claim(self.pc['id']) if t['kind']=='maint_test']
 def file(self,h):
  with store.connect() as c: return bytes(c.execute('SELECT data FROM blobs WHERE hash=?',(h,)).fetchone()[0]).decode()
 def work(self,answer,most=99):
  """The computer runs what waits, one after the other: answer(settings, seed, repeat) -> (outcome, output) or (…, {more of the report})."""
  n=[]
  while len(n)<most:
   ex.xp_sweep(); got=self.jobs()
   if not got: break
   self.assertEqual(len(got),1); job=json.loads(got[0]['name']); s=json.loads(self.file(job['overlay']['aihub-trial/settings.json'])); a=answer(s['settings'],s['seed'],s['repeat']); n.append((job,s,got[0]))
   store.tasks_report(self.pc['id'],got[0]['id'],'done' if a[0]=='passed' else 'failed',(a[1] if isinstance(a[1],str) else '')+'\n'+told(a[0],**(a[2] if len(a)>2 else {})))
  ex.xp_sweep(); return n
 def test_every_combination_runs_as_often_as_planned_in_a_mixed_order_and_says_what_it_used(self):
  c=self.check(self.plan()); self.assertEqual((c['ok'],c['runs'],c['combinations'],c['guess']['usd']),(True,8,4,None)); self.assertIn('Run each more often',' '.join(c['notes']))
  v=self.start(self.plan()); self.assertEqual((v['state'],v['count']['waiting'],v['runs']),('running',8,8)); self.assertTrue(v['fingerprint'])
  ran=self.work(lambda s,seed,rep: ('passed','epoch 1\n'+json.dumps(dict(accuracy=s['rate']+seed/1000,cost=0.01,tokens=5)))); self.assertEqual(len(ran),8)
  used=[(j[1]['settings']['rate'],j[1]['settings']['model'],j[1]['seed']) for j in ran]; self.assertEqual(len(set(used)),8); self.assertEqual({x[2] for x in used[:4]},{40}); self.assertEqual({x[2] for x in used[4:]},{41}); self.assertIsInstance(used[0][0],float)
  self.assertEqual((ran[0][0]['commands'],ran[1][0]['commands'],ran[0][2]['revision']),('','fp1',1))   # what the first run used holds for the rest
  v=self.get(v['id']); self.assertEqual((v['state'],v['count']['done']),('done',8)); self.assertAlmostEqual(v['spent'],0.08); row=next(t for t in v['table'] if t['label']=='0.5 · big one'); m=row['measures']['accuracy']; self.assertEqual(m['n'],2); self.assertAlmostEqual(m['mean'],0.5405)
  t=self.call('experiment_run_get',id=v['id'],run=v['trials'][0]['id']); self.assertIn('epoch 1',t['output']); self.assertEqual((t['facts']['revision'],t['facts']['computer'],t['seconds']),(1,'desk-'+self.t,2.0))
  self.assertEqual(_sql("SELECT 1 FROM audit_trail WHERE project=? AND target LIKE 'maint_test%'",self.p),[])
 def test_the_laid_in_program_fills_the_settings_and_the_shell_file_is_safe(self):
  d=Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree,d,True); (d/'aihub-trial').mkdir(); self.start(self.plan(factors=[dict(name='rate',levels=["0.1"]),dict(name='words',levels=["it's $HOME `id`"])],repeats=1)); ex.xp_sweep(); [t]=self.jobs()
  for n,h in json.loads(t['name'])['overlay'].items(): (d/n).write_text(self.file(h),encoding='utf-8')
  r=subprocess.run([sys.executable,'aihub-trial/run.py',sys.executable,'-c','import os,sys;print(sys.argv[1:],os.environ["AIHUB_WORDS"],os.environ["AIHUB_SEED"])','--rate={rate}','{words}','{seed}/{repeat}','{other}'],cwd=d,capture_output=True,text=True)
  self.assertEqual(r.stdout.strip(),"['--rate=0.1', \"it's $HOME `id`\", '40/1', '{other}'] it's $HOME `id` 40",r.stderr)
  self.assertEqual(subprocess.run([sys.executable,'aihub-trial/run.py',sys.executable,'-c','raise SystemExit(3)'],cwd=d).returncode,3)
  if shutil.which('sh'): self.assertEqual(subprocess.run(['sh','-c','. aihub-trial/settings.sh; printf %s "$AIHUB_WORDS|$AIHUB_RATE"'],cwd=d,capture_output=True,text=True).stdout,"it's $HOME `id`|0.1")
 def test_a_stop_keeps_what_is_done_and_going_on_runs_only_the_rest(self):
  v=self.start(self.plan()); ok=lambda s,seed,rep: ('passed','{"accuracy":1}'); self.work(ok,most=3); [waits]=[t for t in _sql("SELECT status FROM tasks WHERE project=? AND kind='maint_test'",self.p) if t['status']!='done']
  v=self.call('experiment_stop',id=v['id']); self.assertEqual((v['state'],v['count']['done'],v['count']['waiting']),('paused',3,5)); self.assertEqual(self.jobs(),[]); self.assertIn('5 runs are missing',' '.join(v['notes']))
  self.assertEqual(self.work(ok),[]); self.call('experiment_go_on',id=v['id']); self.assertEqual(len(self.work(ok)),5); v=self.get(v['id']); self.assertEqual((v['state'],v['count']['done']),('done',8)); self.assertEqual([x['text'].split(':')[0] for x in v['log']][-2:],['Went on.','Every run is over.'])
 def test_failed_missing_and_lost_runs_stay_in_sight(self):
  n=[0]
  def answer(s,seed,rep):
   n[0]+=1; return [('failed','Traceback\nValueError: boom'),('passed','no numbers here'),('passed','{"accuracy": "high"}'),('timed_out','')][n[0]-1] if n[0]<5 else ('passed','{"accuracy":true}')
  v=self.start(self.plan()); self.work(answer); v=self.get(v['id']); self.assertEqual((v['count']['failed'],v['count']['done'],v['state']),(4,4,'done')); whys=[t['why'] for t in v['trials'] if t['state']=='failed']
  for w in ('ValueError: boom','no line of its output is JSON with accuracy','longer than 5 minutes'): self.assertTrue(any(w in x for x in whys),(w,whys))
  self.assertIn('4 of 8 runs gave no result',v['notes'][0]); self.assertEqual({x['measures']['accuracy']['mean'] for x in v['table'] if x['done']},{1})
  self.call('experiment_go_on',id=v['id'],again=True); self.work(lambda *a: ('passed','{"accuracy":0}')); v=self.get(v['id']); self.assertEqual((v['count']['failed'],v['count']['done']),(0,8)); self.assertEqual(sum(t['tries'] for t in v['trials']),4); self.assertIn('4 runs without a result are tried again',v['log'][-2]['text'])
 def test_a_run_that_was_lost_is_sent_again_and_five_in_a_row_stop_it(self):
  v=self.start(self.plan(repeats=1)); self.work(lambda *a: ('infrastructure','Docker is not running'),most=3); v=self.get(v['id']); self.assertEqual(v['count']['lost'],1); [t]=[t for t in v['trials'] if t['state']=='lost']; self.assertEqual((t['tries'],t['why']),(2,'Docker is not running'))
  self.call('experiment_remove',id=v['id']); v=self.start(self.plan()); self.work(lambda *a: ('failed','boom')); v=self.get(v['id']); self.assertEqual((v['state'],v['count']['failed']),('paused',5)); self.assertIn('5 runs in a row had no result',v['why'])
 def test_other_commands_on_the_computer_stop_it(self):
  v=self.start(self.plan()); self.work(lambda *a: ('passed','{"accuracy":1}'),most=1); self.work(lambda *a: ('changed','')); v=self.get(v['id']); self.assertEqual((v['state'],v['count']['lost'],v['count']['done']),('paused',1,1)); self.assertIn('are not the ones this experiment started with',v['why'])
 def test_the_limit_in_dollars_holds_and_a_run_that_would_pass_it_is_not_sent(self):
  v=self.start(self.plan(limits=dict(usd=0.25,hours=5))); self.work(lambda *a: ('passed','{"accuracy":1,"cost":0.1}')); v=self.get(v['id']); self.assertEqual((v['state'],v['count']['done']),('paused',2)); self.assertAlmostEqual(v['spent'],0.2); self.assertIn('would likely pass the limit of $0.25',v['why'])
  self.assertIn('stopped early',' '.join(v['notes'])); self.call('experiment_go_on',id=v['id'],limits=dict(usd=9,hours=5)); self.work(lambda *a: ('passed','{"accuracy":1,"cost":0.1}')); v=self.get(v['id']); self.assertEqual(v['state'],'done'); self.assertIn('it was $0.25',' '.join(x['text'] for x in v['log']))
 def test_one_run_first_then_it_waits(self):
  v=self.start(self.plan(),one=True); self.assertEqual(len(self.work(lambda *a: ('passed','{"accuracy":1}'))),1); v=self.get(v['id']); self.assertEqual(v['state'],'paused'); self.assertIn('press Go on',v['why']); self.call('experiment_go_on',id=v['id']); self.assertEqual(len(self.work(lambda *a: ('passed','{"accuracy":1}'))),7)
 def test_a_computer_that_is_off_is_waited_for(self):
  self.on(9999); v=self.start(self.plan()); ex.xp_sweep(); v=self.get(v['id']); self.assertEqual(v['state'],'running'); self.assertIn('is offline',v['wait']); self.on(); ex.xp_sweep(time.time()+90); self.assertEqual(self.get(v['id'])['wait'],''); self.assertEqual(self.get(v['id'])['count']['sent'],1)
 def test_enough_runs_make_a_difference_and_a_look_before_more_is_noted(self):
  v=self.start(self.plan(factors=[dict(name='rate',levels=['0.1','0.5'])],repeats=3)); self.work(lambda s,seed,rep: ('passed',json.dumps(dict(accuracy=s['rate']+rep/100)))); v=self.get(v['id']); self.assertIn('Too few runs to compare 0.5 with 0.1: 3 and 3',v['says'][0]); self.assertNotIn('better than',v['says'][0])
  v=self.call('experiment_more',id=v['id'],repeats=3); self.assertEqual((v['state'],v['count']['waiting']),('paused',6)); self.call('experiment_go_on',id=v['id']); ex.xp_sweep(); self.assertIn('runs so far',self.get(v['id'])['says'][0]); self.work(lambda s,seed,rep: ('passed',json.dumps(dict(accuracy=s['rate']+rep/100))))
  v=self.get(v['id']); self.assertTrue(v['says'][0].startswith('0.5 is better than 0.1. accuracy is 0.535 with 0.5 and 0.135 with 0.1'),v['says']); self.assertIn('added after results could be seen',' '.join(v['notes']))
 def test_the_files_for_a_paper_hold_everything(self):
  v=self.start(self.plan(name='=cmd|x & y_z',factors=[dict(name='rate',levels=['0.1',dict(value='-x',label='=1+1')])],repeats=5,seed=0)); self.work(lambda s,seed,rep: ('passed',json.dumps(dict(accuracy=1 if s['rate']==0.1 else 0.2+rep/50))) if rep<5 else ('failed','boom')); got=self.call('experiment_export',id=v['id']); z=zipfile.ZipFile(io.BytesIO(base64.b64decode(got['content_base64']))); names={n.split('/')[1]:z.read(n).decode() for n in z.namelist()}
  self.assertEqual(set(names),{'README.md','plan.json','runs.csv','summary.csv','comparison.csv','table.tex','figure.svg','raw.jsonl'}); self.assertEqual(got['name'],'cmd-x-y-z.zip')
  rows=list(csv.DictReader(io.StringIO(names['runs.csv']))); self.assertEqual((len(rows),sum(r['state']=='failed' for r in rows)),(10,2)); self.assertEqual({r['rate'] for r in rows},{"0.1","'=1+1"}); self.assertEqual({r['revision'] for r in rows},{'1'}); self.assertTrue(all(not c.startswith(('=','+','@')) for f in ('runs.csv','summary.csv','comparison.csv') for r in csv.reader(io.StringIO(names[f])) for c in r))
  self.assertEqual(len(names['raw.jsonl'].splitlines()),10); self.assertIn('boom',names['raw.jsonl']); plan=json.loads(names['plan.json']); self.assertEqual(plan['fingerprint'],v['fingerprint']); self.assertIn('\\toprule',names['table.tex']); self.assertIn('$\\pm$',names['table.tex']); self.assertIn('Student',names['README.md']); self.assertIn('2 of 10 runs gave no result',names['README.md'])
  import xml.etree.ElementTree as E; svg=E.fromstring(names['figure.svg']); self.assertEqual(len([x for x in svg.iter() if x.tag.endswith('circle')]),8+2); self.assertNotIn('nan',names['figure.svg'].lower())
 def test_a_stop_in_the_moment_of_sending_holds_and_a_delete_calls_everything_back(self):
  v=self.start(self.plan())
  with store.connect() as c: r=xp.xp_row(c,v['id']); t=c.execute("SELECT * FROM exp_trials WHERE experiment=? ORDER BY place LIMIT 1",(v['id'],)).fetchone()
  self.call('experiment_stop',id=v['id'])
  with self.assertRaisesRegex(ValueError,'stopped'): ex._send_command(r,t,time.time())
  self.assertEqual(self.jobs(),[]); self.call('experiment_go_on',id=v['id']); ex.xp_sweep(); self.call('experiment_remove',id=v['id']); self.assertEqual(self.jobs(),[]); self.assertEqual(ex.xp_sweep(),0)
 def test_numbers_no_database_holds_and_averages_that_fit_their_difference(self):
  v=self.start(self.plan(repeats=1,limits=dict(usd=1,hours=5))); self.work(lambda *a: ('passed','{"accuracy":1,"tokens":1e30,"cost":-4}')); v=self.get(v['id']); self.assertEqual((v['count']['done'],v['spent']),(4,0)); self.assertIn('does not hold for those',' '.join(v['notes']))
  self.assertIn('only where more is better',self.said(self.plan(better='lower',failed_as='zero')))
  [d]=xs.xs_compare([(1,[([1,1,1,1,1],[0,0,0,0,0]),([10],[12,12,12,12])])],'higher',1); self.assertAlmostEqual(d['mean']-d['base_mean'],d['difference']); [d]=xs.xs_compare([(1,[([1]*5,[1,0,0,0,0])])],'higher',1,True); self.assertLessEqual(d['ci'][1],1); [d]=xs.xs_compare([(1,[([9]*5,[1]*5)])],'higher',1,chance=False); self.assertEqual((d['p'],d['verdict']),(None,'not_enough'))
 def test_what_a_plan_can_not_be_is_said_plainly(self):
  P=self.plan; W=P()['what']
  for plan,want in ((P(question=''),'Fill in'),(P(factors=[dict(name='Rate',levels=[])]),'rate has no settings'),(P(factors=[dict(name='seed',levels=['1'])]),'kept by the hub'),(P(factors=[dict(name='a',levels=['1','1'])]),'same setting twice'),
    (P(measures=[]),'at least one measure'),(P(what=dict(W,check='rm -rf /')),'letters, digits'),(P(what=dict(W,host='nobody')),'does not hold this project'),(P(what=dict(W,image='A b')),'Docker image'),(P(repeats=0),'from 1 to 100'),(P(factors=[dict(name=f'f{i}',levels=list('abcdefgh')) for i in range(3)]),'512 combinations'),
    (P(factors=[dict(name='revision',levels=['9'])]),'no revision 9'),(P(limits=dict(usd=-1)),'more than 0'),(P(main='f1'),'is not measured'),('x','plan is an object')):
   self.assertIn(want,self.said(plan) or '',plan)
  self.assertIsNone(self.said(P()) or None); id=self.call('experiment_save',project_id=self.p,plan=P(question=''))['id']; self.assertEqual(self.get(id)['state'],'draft'); self.assertIn('Fill in',self.call('experiment_start',_code=400,id=id)['error']); self.assertIn('nothing to export',self.call('experiment_export',_code=400,id=id)['error'])
 def test_a_copy_repeats_it_and_a_project_takes_its_experiments_along(self):
  v=self.start(self.plan()); save(self.p,{'train.py':'print(2)\n'},'later'); c=self.call('experiment_copy',id=v['id'])['id']; d=self.get(c); self.assertEqual((d['state'],d['plan']['revision'],d['plan']['repeats']),('draft',1,2)); self.assertEqual(self.check(d['plan'])['revision'],1)
  self.assertIn('Copy it',self.call('experiment_save',_code=400,project_id=self.p,id=v['id'],plan=self.plan())['error']); self.assertEqual(len(self.call('experiment_list',project_id=self.p)['experiments']),2); e=json.loads(store.project_export(self.p)['content']); self.assertEqual((len(e['experiments']),len(e['experiment_runs'])),(2,8))
  h=store.legal_hold_place('project',self.p,'matter')['id']; self.call('experiment_remove',id=c); self.assertEqual({r['tbl'] for r in _sql('SELECT tbl FROM hold_copies WHERE project=?',self.p)},{'experiments'}); _x('UPDATE legal_holds SET ended=? WHERE id=?',time.time(),h); store.legal_hold_copies_clear()
  store.project_delete(self.p,self.p); self.assertEqual(_sql('SELECT 1 FROM experiments')+_sql('SELECT 1 FROM exp_trials'),[])

class ExperimentWordsTests(unittest.TestCase):
 """What the first real run showed (1.326.2): small costs, the time left, two settings that did the same."""
 def test_small_costs_the_time_left_and_two_equal_results(self):
  from hubstore import experiment_results as er
  self.assertEqual([er.xp_fmt(v,'cost') for v in (0,1e-12,0.000012,0.00021,0.0035,1.5)],['$0','$0','$0.000012','$0.00021','$0.0035','$1.50'])
  run=lambda end,took=3,state='done': dict(state=state,seconds=took,finished=end)
  self.assertIsNone(er._pace([run(10),run(26)],1)); self.assertEqual(er._pace([run(10),run(26),run(42),run(9000),run(9016)],1),16)   # a pause of hours is not counted
  self.assertEqual(er._pace([run(5,8),run(5,8),run(5,8)],2),4)
  plan=dict(main='right'); d=dict(name='sonnet',base='haiku',difference=0.0,mean=1.0,base_mean=1.0,ci=[0.0,0.0],verdict='unclear',p_corrected=1.0,n=6,base_n=6,says='')
  self.assertEqual(er._say(plan,d,True,False),'No difference between sonnet and haiku. right is 100% with both, on average. A small difference would not show in so few runs.')

class ExperimentQuestionTests(_Exp):
 def setUp(self):
  super().setUp(); look(); store.tokens_revoke(self.pc['id']); self.pc=writer_pc('lab-'+self.t,client='aihub-1.103.0',services=[('ollama',['llama3.1:8b'])]); self.addCleanup(store.tokens_revoke,self.pc['id']); self.here=self.pc['pc']+'|ollama|llama3.1:8b'; self.cloud=self.pc['pc']+'|claude|'
  store.usage_price_set('exp-model',input=10.0,output=50.0); self.addCleanup(_x,"DELETE FROM usage_prices WHERE model='exp-model'"); self.addCleanup(_x,"DELETE FROM usage_tokens WHERE event LIKE 'text-%'")
 def plan(self,**kw):
  p=dict(question='Which one adds better?',what=dict(kind='question',text='{style}\nWhat is {sum}?'),factors=[dict(name='model',levels=[dict(value=self.here,label='own')]),dict(name='style',levels=['Be quick.','Think first.']),dict(name='sum',levels=[dict(value='2 + 2',expected='4'),dict(value='3 + 4',expected='7')])],
   repeats=1,seed=5,measures=[dict(name='right',how='answer')],compare='style',limits=dict(usd=1,hours=5)); p.update(kw); return p
 def work(self,answer,most=99,use=None):
  got=[]
  while len(got)<most:
   ex.xp_sweep(); w=self.call('prompt_handoffs_poll',self.pc['auth'])['waiting']
   if not w: break
   h=self.take(); got.append(h); a=answer(h)
   if use: self.call('usage_tokens_report',self.pc['auth'],entries=[dict(use,agent=h['text_run']['agent'],event='text-'+h['id'])])
   self.answer(h,a if a is not None else 'It did not work',failed=a is None)
  ex.xp_sweep(); return got
 def test_settings_go_into_the_question_and_the_hub_reads_the_answer(self):
  v=self.start(self.plan(factors=self.plan()['factors']+[dict(name='temperature',levels=['0','0.7'])])); got=self.work(lambda h: ' **4.** ' if '2 + 2' in h['prompt'] else 'It is 7'); self.assertEqual(len(got),8)
  self.assertEqual({h['prompt'] for h in got},{f'{s}\nWhat is {q}?' for s in ('Be quick.','Think first.') for q in ('2 + 2','3 + 4')}); self.assertEqual({json.dumps(h['text_run']['extra'],sort_keys=True) for h in got},{'{"tune": {"seed": 5, "temperature": 0.0}}','{"tune": {"seed": 5, "temperature": 0.7}}'})
  v=self.get(v['id']); self.assertEqual((v['state'],v['spent'],v['unknown_cost']),('done',0,0)); m=next(x for x in v['measures'] if x['name']=='right'); self.assertTrue(m['yes_no']); self.assertEqual(sum(t['measures']['right']['mean'] for t in v['table']),4); self.assertEqual({t['facts']['seed'] for t in v['trials']},{'given'})
 def test_what_the_hub_can_read(self):
  with store.connect() as c: plan=xp.xp_plan(c,self.p,'',self.plan(measures=[dict(name='a',how='answer'),dict(name='h',how='has'),dict(name='n',how='number'),dict(name='j.k',how='json')]))
  combo=dict(model=0,style=0,sum=0)
  for text,want in (('4',(1,1,4,None)),('"4".',(1,1,4,None)),('It is 4, I think',(0,1,4,None)),('14',(0,0,14,None)),('First 3, so -1,204.5',(0,0,-1204.5,None)),('0.12345',(0,0,0.12345,None)),('about 1.2345e-5.',(0,0,1.2345e-5,None)),('3,5 or .25',(0,0,0.25,None)),('1,234.5678',(0,0,1234.5678,None)),('Sure: {"j":{"k":true}}',(0,0,None,1)),('none',(0,0,None,None))):
   vals,none=ex.xp_read_answer(plan,combo,text); self.assertEqual(tuple(vals.get(k) for k in ('a','h','n','j.k')),want,text)
  self.assertEqual(ex.xp_fill('{a} {b} {c}',dict(a='{b}',b='x')),'{b} x {c}')
 def test_costs_come_from_the_computers_report_and_an_unknown_price_stops_it(self):
  p=self.plan(factors=[dict(name='model',levels=[self.cloud]),dict(name='sum',levels=['1 + 1','2 + 2'])],what=dict(kind='question',text='What is {sum}?'),measures=[],main='length'); v=self.start(p); self.work(lambda h: 'Two',use=dict(input=1000,output=100,cache_read=0,cache_write=0,model='exp-model')); v=self.get(v['id']); self.assertEqual(v['state'],'done'); self.assertAlmostEqual(v['spent'],2*0.015); self.assertEqual(v['trials'][0]['facts']['model'],'exp-model')
  self.assertAlmostEqual(self.check(p)['guess']['usd'],0.03); v=self.start(dict(p,repeats=2)); self.work(lambda h: 'Two',use=dict(input=10,output=10,cache_read=0,cache_write=0,model='brand-new-'+self.t)); v=self.get(v['id']); self.assertEqual((v['state'],v['count']['done']),('paused',1)); self.assertIn('Set a price for brand-new-'+self.t,v['why'])
  store.usage_price_set('brand-new-'+self.t,input=1,output=1); self.addCleanup(_x,'DELETE FROM usage_prices WHERE model=?','brand-new-'+self.t); self.call('experiment_go_on',id=v['id']); self.work(lambda h: 'Two',use=dict(input=10,output=10,cache_read=0,cache_write=0,model='brand-new-'+self.t)); v=self.get(v['id']); self.assertEqual((v['state'],v['unknown_cost']),('done',0))
 def test_a_stop_calls_a_question_back_and_no_answer_is_a_failure(self):
  v=self.start(self.plan()); ex.xp_sweep(); self.assertEqual(self.get(v['id'])['count']['sent'],1); v=self.call('experiment_stop',id=v['id']); self.assertEqual((v['count']['sent'],v['count']['waiting']),(0,4)); self.assertEqual(self.call('prompt_handoffs_poll',self.pc['auth'])['waiting'],[])
  self.call('experiment_go_on',id=v['id']); self.work(lambda h: None if '2 + 2' in h['prompt'] else '7'); v=self.get(v['id']); self.assertEqual((v['count']['failed'],v['count']['done'],v['state']),(2,2,'done')); self.assertIn('It did not work',v['trials'][0]['why']+v['trials'][1]['why']+v['trials'][2]['why'])
 def test_named_models_of_an_agent_are_for_experiments_and_rules_hold(self):
  store.agent_models_report(self.pc['id'],{'claude':dict(name='Claude Code',models=['sonnet','opus'],unattended=True,text=True)}); ids={w['id'] for w in self.call('experiment_list',project_id=self.p)['writers']}; self.assertLessEqual({self.cloud,self.cloud+'opus',self.here},ids); self.assertNotIn(self.cloud+'opus',{w['id'] for w in tr.text_run_writers('',[self.p],sender='web')})
  v=self.start(self.plan(factors=[dict(name='model',levels=[self.cloud+'opus'])],what=dict(kind='question',text='Hi'),measures=[],repeats=2)); [h]=self.work(lambda h: 'Hello'); self.assertEqual((h['text_run']['agent'],h['text_run']['model']),('claude','opus')); self.assertEqual(self.get(v['id'])['state'],'paused')   # it did not say what it used, and there is a limit in dollars
  rule(self.p,data='no_cloud'); self.assertNotIn(self.cloud,{w['id'] for w in self.call('experiment_list',project_id=self.p)['writers']}); self.assertIn('is not there now',self.said(self.plan(factors=[dict(name='model',levels=[self.cloud])],what=dict(kind='question',text='Hi'),measures=[])))
 def test_an_answer_that_was_cut_is_no_result_and_two_experiments_take_turns(self):
  one=self.start(self.plan()); two=self.start(self.plan(name='Second')); got=self.work(lambda h: '4'+'x'*9000 if '2 + 2' in h['prompt'] else '7'); self.assertEqual(len(got),8); a,b=self.get(one['id']),self.get(two['id']); self.assertEqual([(v['state'],v['count']['done'],v['count']['failed']) for v in (a,b)],[('done',2,2)]*2); self.assertIn('longer than 8,000',' '.join(t['why'] for t in a['trials'])); self.assertLess(a['log'][-1]['at']-b['log'][-1]['at'],5)
 def test_a_question_stopped_after_it_was_taken_keeps_its_cost_and_one_stopped_elsewhere_is_not_sent_for_ever(self):
  p=self.plan(factors=[dict(name='model',levels=[self.cloud])],what=dict(kind='question',text='Hi'),measures=[],main='length',repeats=6); v=self.start(p); ex.xp_sweep(); h=self.take(); self.call('usage_tokens_report',self.pc['auth'],entries=[dict(input=1000,output=100,cache_read=0,cache_write=0,model='exp-model',agent='claude',event='text-'+h['id'])]); self.call('experiment_stop',id=v['id']); _x("UPDATE prompt_handoffs SET status='cancelled',finished=? WHERE id=?",time.time(),h['id']); ex.xp_sweep(); v=self.get(v['id']); self.assertAlmostEqual(v['spent'],0.015); self.assertEqual(v['count']['waiting'],6)
  self.call('experiment_go_on',id=v['id'])
  for _ in range(9): ex.xp_sweep(); _x("UPDATE prompt_handoffs SET status='cancelled',finished=? WHERE status='pending'",time.time())
  ex.xp_sweep(); v=self.get(v['id']); self.assertEqual((v['state'],v['count']['failed']),('paused',5)); self.assertIn('5 runs in a row',v['why'])
 def test_what_can_never_be_sent_is_said_and_retention_takes_every_word(self):
  self.assertIn('can go to a model',self.said(self.plan(what=dict(kind='question',text='{style} {sum}'*20),factors=self.plan()['factors'][:1]+[dict(name='style',levels=['y'*1500]),self.plan()['factors'][2]])))
  v=self.start(self.plan()); self.work(lambda h: None if '2 + 2' in h['prompt'] else '7'); self.call('experiment_go_on',id=v['id'],again=True); _x('UPDATE exp_trials SET finished=1 WHERE experiment=? AND finished IS NOT NULL',v['id']); rows=_sql('SELECT id,tries FROM exp_trials WHERE experiment=?',v['id'])
  for r in rows: _x('UPDATE exp_trials SET tries=? WHERE id=?',json.dumps([dict(x,finished=1,cost=0.5) for x in json.loads(r['tries'])]),r['id'])
  from unittest.mock import patch
  from hubstore import experiments_store as es
  with patch.object(es,'_rt_conf',lambda c: dict(replies=30)):
   with store.connect() as c: es.experiments_tidy(c,time.time())
  left=json.dumps(_sql('SELECT output,why,tries FROM exp_trials WHERE experiment=?',v['id'])); self.assertNotIn('It did not work',left); self.assertNotIn('"7"',left); self.assertAlmostEqual(self.get(v['id'])['spent'],1.0)
 def test_a_plan_says_what_a_question_needs(self):
  F=self.plan()['factors']
  for kw,want in ((dict(factors=F[1:]),'at least one model'),(dict(what=dict(kind='question',text='What is {sum}?')),'style changes nothing yet'),(dict(what=dict(kind='question',text='{style} {sum} {who}')),'nothing of that name varies'),(dict(limits=dict(hours=5)),'how many dollars'),(dict(factors=F[:2]+[dict(name='sum',levels=['1'])]),'needs an expected answer behind every'),
    (dict(factors=F+[dict(name='temperature',levels=['3'])]),'from 0 to 2'),(dict(factors=[dict(name='model',levels=[self.cloud])]+F[1:]+[dict(name='temperature',levels=['1'])]),"can't be told a temperature"),(dict(factors=[dict(name='model',levels=['pc-x|a|b'])]+F[1:]),'is not there now')):
   self.assertIn(want,self.said(self.plan(**kw)) or '',kw)

class ExperimentTaskTests(_Board):
 def test_a_finished_task_is_done_again_by_each_agent_and_scored_by_the_hub(self):
  clear(); self.addCleanup(clear); e=store.board_agent_set(self.w1,'worker','opencode','cheap-'+self.t)['id']; d=store.board_agent_set(self.w2,'worker','claude','dear-'+self.t)['id']; store.board_settings_set(review='off',any_agent=False,merge_reviewed=False)
  for m in ('cheap-','dear-'): store.usage_price_set(m+self.t,input=1,output=1); self.addCleanup(_x,'DELETE FROM usage_prices WHERE model=?',m+self.t)
  p=store.create_project('Lab '+self.t)['id']; save(p,{'app.py':'print(1)\n'},'start'); rev=lambda p: store.get_project(p,history=False)['revision']; tid=store.board_task_add('Add a README '+self.t,'Write README.md',project_id=p,kind='task')['id']; store.board_acceptance_set(tid,[dict(kind='file',path='README.md',text='There is one'),dict(kind='text',path='README.md',contains='python app.py',text='How to start')])
  keys=(self.w1,self.w2)
  def one(words):
   key=next(k for k in keys if store.prompt_handoffs_poll(k)['waiting']); hid,prompt,_,_=_task(key); store.prompt_handoff_claim(key,hid)
   with store.connect() as c: pid=c.execute('SELECT project FROM board_tasks WHERE handoff=?',(hid,)).fetchone()[0]
   store.patch_files(pid,rev(pid),'edits',[dict(path='README.md',content=words(key))],event_id='task-'+hid); store.usage_report_one(key,input_tokens=1000,output_tokens=100,model=('cheap-' if key==self.w1 else 'dear-')+self.t,session=hid,event_id='xp-'+hid); store.prompt_handoff_reply(key,hid,'Wrote it.'); store.board_tick(); return prompt
  store.board_tick(); one(lambda k: 'python app.py\n'); self.assertEqual(_t(tid)['status'],'done')
  got=experiment_ops.experiment_list(p); self.assertEqual([t['id'] for t in got['tasks']],[tid]); self.assertLessEqual({e,d},{a['id'] for a in got['agents']})
  plan=dict(question='Which agent?',what=dict(kind='task',tasks=[tid],text='{tone}'),factors=[dict(name='agent',levels=[e,d]),dict(name='tone',levels=['Keep it short.'])],repeats=2,limits=dict(usd=5,hours=5)); self.assertEqual(experiment_ops.experiment_check(p,plan)['problem'],'')
  id=experiment_ops.experiment_save(p,plan)['id']; experiment_ops.experiment_start(id)
  for _ in range(4): ex.xp_sweep(); store.board_tick(); self.assertIn('Keep it short.',one(lambda k: 'nothing\n' if k==self.w1 else 'python app.py\n')); ex.xp_sweep()
  v=experiment_ops.experiment_get(id); self.assertEqual((v['state'],v['count']['done']),('done',4),v['why']); by={t['label']:t for t in v['table']}; q=sorted(t['measures']['passed']['mean'] for t in v['table']); self.assertEqual(q,[0,1]); self.assertAlmostEqual(v['spent'],4*0.0011); self.assertIn('Too few runs',v['says'][0]); self.assertEqual(rev(p),2); store.project_delete(p,p)

class ExperimentPeopleTests(AdminBase):
 def test_owners_only_each_on_their_own_computers(self):
  clear(); self.addCleanup(clear); names=set(experiment_ops.ADMIN); self.assertLessEqual(names,set(operations.ADMIN)&set(store.ADMIN_ACTOR_OPS)); self.assertFalse(names&(set(operations.OPS)|set(operations.DEVICE))); self.assertFalse(any(names&set(x) for x in store.ROLE_OPS.values()))
  for f in (Path(__file__).resolve().parent.parent/'hubweb').glob('mcp_*.py'): self.assertNotIn('experiment_',f.read_text(encoding='utf-8'),f.name)

@unittest.skipIf(os.name=='nt','the stand-in agent is a script')
class ExperimentWholeTests(_Exp):
 """The real client on this computer, against this hub over HTTP: a program of the project, and a stand-in for Claude Code."""
 def test_the_real_client_runs_a_program_and_asks_an_agent(self):
  import uvicorn, server
  async def remote(scope,receive,send):   # nginx's /remote/ -> /api/
   if scope['type']=='http' and scope['path'].startswith('/remote/'): p='/api/'+scope['path'][8:]; scope=dict(scope,path=p,raw_path=p.encode())
   await server.app(scope,receive,send)
  uv=uvicorn.Server(uvicorn.Config(remote,host='127.0.0.1',port=0,log_level='error',lifespan='off')); th=threading.Thread(target=uv.run,daemon=True); th.start(); self.addCleanup(th.join,10); self.addCleanup(setattr,uv,'should_exit',True)
  while not (uv.started and uv.servers and uv.servers[0].sockets): time.sleep(0.02)
  url=f"http://127.0.0.1:{uv.servers[0].sockets[0].getsockname()[1]}"; root=Path(__file__).resolve().parents[1]; tmp=Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree,tmp,True); home,bin_=tmp/'home',tmp/'bin'; conf=home/'.config'/'ai-hub'; conf.mkdir(parents=True); bin_.mkdir(); (home/'lab').mkdir()
  shutil.copytree(root/'client',tmp/'client',ignore=shutil.ignore_patterns('__pycache__','tests')); main=tmp/'client'/'aihub.py'; tests=(root/'client'/'tests'/'test_text_runs.py').read_text(); program=re.search(r"PROGRAM = r'''(.*?)'''",tests,re.S)[1]; flags=re.search(r"CLAUDE_HELP = '(.*?)'\n",tests)[1].replace('\\n','\n')
  (bin_/'claude').write_text(program%dict(python=sys.executable)); (bin_/'claude').chmod(0o755); (bin_/'claude.help').write_text(flags); (bin_/'claude.says').write_text('0\n'+json.dumps(dict(type='result',subtype='success',is_error=False,result='4',usage=dict(input_tokens=1000,output_tokens=10),modelUsage={'exp-model':{}})))
  store.usage_price_set('exp-model',input=10.0,output=50.0); self.addCleanup(_x,"DELETE FROM usage_prices WHERE model='exp-model'"); self.addCleanup(_x,"DELETE FROM usage_tokens WHERE event LIKE 'text-%'")
  save(self.p,{'train.py':'import json,sys,random\na=sys.argv\nrandom.seed(int(a[a.index("--seed")+1]))\nprint("working")\nprint(json.dumps({"accuracy":float(a[a.index("--rate")+1])+random.random()/100,"cost":0.001}))\n'},'start')
  key=store.tokens_create('real-'+self.t); self.addCleanup(store.tokens_revoke,key['id']); store.tokens_revoke(self.pc['id']); _x('INSERT OR IGNORE INTO grants(project,device) VALUES(?,?)',self.p,key['id'])
  check=[[sys.executable,'aihub-trial/run.py',sys.executable,'train.py','--rate','{rate}','--seed','{seed}']]
  (conf/'config.json').write_text(json.dumps(dict(url=url,token=key['token']))); (conf/'agent.json').write_text(json.dumps(dict(projects={self.p:dict(path=str(home/'lab'),checks=dict(train=check))},tasks=dict(mode='auto',agent='claude',**{'from':['web']}),alerts=dict(mode='off'))))
  env={k:v for k,v in os.environ.items() if not k.startswith(('AIHUB','CLAUDE','CODEX','DISPLAY','DBUS','XDG'))}; env.update(HOME=str(home),CLAUDE_CONFIG_DIR=str(home/'.claude'),PATH=str(bin_)+':/usr/bin:/bin',AIHUB_CONFIG=str(conf/'config.json'),PYTHONDONTWRITEBYTECODE='1')
  log=open(tmp/'log','w+'); run=subprocess.Popen([sys.executable,str(main),'--config',str(conf/'config.json'),'agent','--interval','2'],cwd=str(home),env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
  def stop():
   try: os.killpg(run.pid,signal.SIGTERM)
   except ProcessLookupError: pass
   run.wait(20); log.close()
  self.addCleanup(stop)
  def until(f,what,most=90):
   end=time.time()+most
   while time.time()<end:
    ex.xp_sweep(); got=f()
    if got: return got
    time.sleep(0.2)
   log.flush(); self.fail(what+'\n'+(tmp/'log').read_text()[-3000:])
  until(lambda: any(w['agent']=='claude' for w in self.call('experiment_list',project_id=self.p)['writers']),'the client did not report'); over=lambda id: (lambda v: v if v['state'] in ('done','paused') else None)(self.get(id))
  v=self.start(dict(question='Rate?',what=dict(kind='command',check='train',host=key['id'],image=''),factors=[dict(name='rate',levels=['0.1','0.5'])],repeats=1,seed=3,measures=[dict(name='accuracy')],limits=dict(usd=1,hours=1))); v=until(lambda: over(v['id']),'the program did not run')
  self.assertEqual((v['state'],v['count']['done'],round(v['spent'],4)),('done',2,0.002),v); by={(t['label'],t['round']): self.call('experiment_run_get',id=v['id'],run=t['id'])['vals']['accuracy'] for t in v['trials']}; self.assertAlmostEqual(by['0.5',1]-by['0.1',1],0.4)   # the same seed on both sides
  w=next(w for w in self.call('experiment_list',project_id=self.p)['writers'] if w['agent']=='claude'); v=self.start(dict(question='Sum?',what=dict(kind='question',text='What is {sum}?'),factors=[dict(name='model',levels=[w['id']]),dict(name='sum',levels=[dict(value='2 + 2',expected='4'),dict(value='3 + 3',expected='6')])],repeats=1,measures=[dict(name='right',how='answer')],limits=dict(usd=1,hours=1))); v=until(lambda: over(v['id']),'the agent did not answer')
  self.assertEqual((v['state'],v['count']['done']),('done',2),v['why']); self.assertAlmostEqual(v['spent'],2*0.0105); self.assertEqual(sorted(t['measures']['right']['mean'] for t in v['table']),[0,1]); self.assertEqual({t['facts']['model'] for t in v['trials']},{'exp-model'})

class ExperimentPageTests(unittest.TestCase):
 def test_the_page_on_a_stand_in(self):
  root=Path(__file__).resolve().parent.parent; js=(root/'static/js/experiments.js').read_text('utf-8'); self.assertNotIn('innerHTML',js); self.assertIn('static/js/experiments.js',(root/'static/index.html').read_text('utf-8')); self.assertTrue((root/'docs/experiments.md').is_file())
  if not shutil.which('node'): self.skipTest('node is not installed')
  r=subprocess.run(['node',str(root/'portal_tests/experiments_test.js')],capture_output=True,text=True,timeout=120,cwd=root); self.assertEqual(r.returncode,0,(r.stdout+r.stderr)[-3000:])
