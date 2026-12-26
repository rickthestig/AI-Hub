"""Day by day (hub 1.296.0; hubstore/day_by_day.py, hubweb/day_ops.py, docs/day-by-day.md): whose day it is, also when the clock changes; what counts and what folds into a number; the
filters; who may read what; and a year of a busy hub. The page: portal_tests/day_by_day_test.js."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import calendar, datetime, json, shutil, subprocess, unittest
from pathlib import Path
import store
from hubstore import day_by_day as dd
from hub_tests.admins_cases import AdminBase
from hub_tests.cloud_agents_cases import _serve
from hubweb import operations
__all__=['DayPieceTests','DayByDayTests','DayAdminTests','DayPageTests']
ROOT=Path(__file__).resolve().parents[1]
def at(text): return float(calendar.timegm(datetime.datetime.fromisoformat(text).timetuple()))   # a moment in UTC
def sql(q,*a):
 with store.connect() as c: c.execute(q,a)
def save(p,rev,t,summary='Did it',**m):
 sql('INSERT INTO checkpoints VALUES(?,?,?,?,?)',p,rev,at(t),json.dumps(dict(dict(summary=summary,prompt='a "device": "AI Hub" b',next_steps='',model='claude-x',device='Laptop',event_id='',auth='Laptop'),**m)),'{}')
def task(p,t,title='A task',status='done',assignee='',by='web',id=None):
 id=id or 'bt_'+tag(); sql('INSERT INTO board_tasks(id,project,title,status,assignee,created_by,created,updated,finished) VALUES(?,?,?,?,?,?,1,?,?)',id,p,title,status,assignee,by,at(t),at(t)); return id

class DayPieceTests(unittest.TestCase):
 def test_a_day_is_as_long_as_it_was(self):
  zone=dd._dd_zone('America/Chicago',None)[0]
  if zone is datetime.timezone.utc: self.skipTest('no time zone data here')
  p=dd.dd_pieces(datetime.date(2026,3,1),30,zone); self.assertEqual([(a,n,round((e-s)/3600)) for a,n,s,e in p],[(0,7,168),(7,1,23),(8,22,528)]); self.assertTrue(all(p[i][3]==p[i+1][2] for i in range(2)))
  p=dd.dd_pieces(datetime.date(2026,10,30),5,zone); self.assertEqual([(a,n,round((e-s)/3600)) for a,n,s,e in p],[(0,2,48),(2,1,25),(3,2,48)])
  self.assertEqual(len(dd.dd_pieces(datetime.date(2026,1,1),365,datetime.timezone.utc)),1)

class DayByDayTests(unittest.TestCase):
 def setUp(self):
  self.t=tag(); self.p,self.q=(store.create_project(f'{n} {self.t}')['id'] for n in ('Shop','Garden')); self.addCleanup(self.clean)
 def clean(self):
  for t in ('checkpoints','board_tasks','tasks','people_tasks','usage_tokens','memories','board_lessons','pruned','project_looks','agent_results'): sql(f'DELETE FROM {t} WHERE project IN (?,?)',self.p,self.q)
  sql("DELETE FROM usage_prices WHERE model='day-model'")
 def look(self,date='2026-06-10',**k): return {p['project']:p for p in store.days_look(date,**k)['projects']}
 def counts(self,**k):
  with unittest.mock.patch.object(dd.time,'time',lambda: at('2026-11-20T18:00:00')): return store.days_counts(project_id=k.pop('project_id',self.p),**k)
 def test_the_day_is_the_day_of_who_looks(self):
  save(self.p,1,'2026-06-11T03:30:00'); utc=self.counts(); here=self.counts(tz='',utc_offset=-300); self.assertEqual(list(utc['days']),['2026-06-11'])
  if dd._dd_zone('America/Chicago',-300)[0] is not datetime.timezone.utc: self.assertEqual(self.counts(tz='America/Chicago',utc_offset=-300)['days'],{'2026-06-10':[1,0,0]})
  self.assertEqual((here['today'],utc['first'],utc['totals']),('2026-11-20','2025-11-17',[1,0,0])); self.assertEqual(self.p in self.look('2026-06-10'),False); self.assertEqual(self.look('2026-06-11')[self.p]['saves_n'],1)
 def test_the_clock_change_loses_nothing(self):
  if dd._dd_zone('America/Chicago',None)[0] is datetime.timezone.utc: self.skipTest('no time zone data here')
  for i,t in enumerate(('2026-11-01T04:59:00','2026-11-01T05:00:00','2026-11-02T05:59:00','2026-11-02T06:00:00')): save(self.p,i+1,t)   # the day the clock goes back has 25 hours
  z=dict(tz='America/Chicago'); self.assertEqual(self.counts(**z)['days'],{'2026-10-31':[1,0,0],'2026-11-01':[2,0,0],'2026-11-02':[1,0,0]}); self.assertEqual([self.look(d,**z)[self.p]['saves_n'] for d in ('2026-10-31','2026-11-01','2026-11-02')],[1,2,1])
  self.assertEqual(self.look('2026-10-31',days=3,**z)[self.p]['saves_n'],4)
 def test_what_counts_and_what_folds(self):
  save(self.p,1,'2026-06-10T08:00:00','By an agent'); save(self.p,2,'2026-06-10T09:00:00','By hand',auth='web',model='Manual',device='Web browser'); save(self.p,3,'2026-06-10T10:00:00','Start page: x',device='AI Hub',model='',event_id='start-page-2',auth='')
  run=task(self.p,'2026-06-10T10:30:00','README refresh',by='readme-refresh'); sql("INSERT INTO board_attempts(task,handoff,at) VALUES(?,?,?)",run,'ph_'+self.t,at('2026-06-10T10:00:00')); save(self.p,4,'2026-06-10T10:20:00','worker saved',event_id='task-ph_'+self.t)
  a=task(self.p,'2026-06-10T11:00:00','Finish the page'); task(self.p,'2026-06-10T12:00:00','Dropped',status='cancelled'); task(self.p,'2026-06-10T12:00:00','Open',status='todo')
  for i in (5,6): sql("INSERT INTO tasks(id,project,target,kind,name,revision,status,created,created_by,finished) VALUES(?,?,'d1','sync','',?,'done',1,'web',?)",f't{i}{self.t}',self.p,i,at('2026-06-10T13:00:00')+i)
  sql("INSERT INTO pruned VALUES(?,90,?,'An old one','claude-x','Laptop')",self.q,at('2026-06-10T07:00:00')); sql('INSERT INTO memories(project,name,body,updated) VALUES(?,?,?,?)',self.p,'colours','x',at('2026-06-10T07:00:00'))
  sql("INSERT INTO board_lessons(id,project,source,name,state,at,last,decided) VALUES(?,?,'review','Say it once','accepted',1,1,?)",'ls_'+self.t,self.p,at('2026-06-10T07:00:00'))
  g=self.look(); p=g[self.p]; self.assertEqual([(s['text'],s['kind'],s['by'],s['on'],s['revision']) for s in p['saves']],[('By hand','person','','',2),('By an agent','agent','claude-x','Laptop',1)])
  self.assertEqual((p['saves_n'],p['own_n'],p['run_saves_n'],p['runs_n'],p['tasks_n'],p['deploys_n']),(2,1,1,1,1,2)); self.assertEqual([(t['id'],t['text']) for t in p['tasks']],[(a,'Finish the page')]); self.assertEqual([(d['revision'],d['times']) for d in p['deploys']],[(6,2)])
  self.assertEqual((p['memories'],p['lessons']),(['colours'],['Say it once'])); self.assertEqual([(s['text'],s['pruned']) for s in g[self.q]['saves']],[('An old one',True)]); self.assertEqual(self.counts()['days'],{'2026-06-10':[3,1,2]})
  people=self.look(who='people')[self.p]; self.assertEqual(([s['revision'] for s in people['saves']],people['deploys'],people['own_n']),([2],[],0)); self.assertEqual([s['revision'] for s in self.look(who='agents')[self.p]['saves']],[1])
  self.assertEqual((self.counts(who='people')['totals'][0],self.counts(who='agents')['totals'][0]),(1,2))
  store.project_sort_set({self.q:'Green'}); self.assertEqual(list(self.look(group='Green')),[self.q]); self.assertEqual(list(self.look(project_id=self.p)),[self.p]); self.assertEqual(self.look(group='nothing there'),{})
 def test_tasks_for_people_cost_and_secrets(self):
  sql("INSERT INTO people_tasks(id,project,words,state,made,updated,finished) VALUES(?,?,'Order paper','done',1,1,?)",'pt_'+self.t,self.p,at('2026-06-10T10:00:00'))
  store.usage_price_set('day-model',2.0,4.0); k=lambda n,m,i: sql("INSERT INTO usage_tokens(at,project,model,input,output,event) VALUES(?,?,?,?,0,?)",at('2026-06-10T10:00:00'),self.p,m,i,n+self.t); k('a','day-model',1000000); k('b','no-such-model',500)
  save(self.p,1,'2026-06-10T09:00:00','key ghp_'+'a1B2'*9+' '+'x'*400); p=self.look()[self.p]; self.assertEqual(p['cost'],dict(cost=2.0,tokens=1000500,unpriced=500)); self.assertEqual([(t['text'],t['person']) for t in p['tasks']],[('Order paper',True)])
  self.assertNotIn('ghp_a1B2',p['saves'][0]['text']); self.assertLessEqual(len(p['saves'][0]['text']),201)
 def test_a_person_of_a_team_saves_in_the_portal_too(self):
  for i,d in enumerate(dd.DD_PORTAL): save(self.p,i+1,'2026-06-10T09:00:00','By hand',device=d,model='',auth='Sam (Portal)')
  save(self.p,9,'2026-06-10T10:00:00','Portal in the words "device": "Portal"',auth='Laptop'); people=self.look(who='people')[self.p]; self.assertEqual([(s['kind'],s['by'],s['on']) for s in people['saves']],[('person','Sam (Portal)','')]*len(dd.DD_PORTAL)); self.assertEqual([s['revision'] for s in self.look(who='agents')[self.p]['saves']],[9])
  here="device:'"; said={x.split("'")[0] for f in ('quick-notes','file-editor','canvas-edit','drop-upload','md-ticks','write-up','projects') if (ROOT/f'static/js/{f}.js').exists() for x in (ROOT/f'static/js/{f}.js').read_text('utf-8').split(here)[1:]}; self.assertEqual(said,set(dd.DD_PORTAL))
 def test_a_long_day_says_how_many_there_were(self):
  for i in range(dd.DD_LIST+5): save(self.p,i+1,'2026-06-10T09:00:00',f'Save {i+1}')
  p=self.look()[self.p]; self.assertEqual((len(p['saves']),p['saves_n'],p['saves'][0]['revision']),(dd.DD_LIST,dd.DD_LIST+5,dd.DD_LIST+5))
 def test_a_save_in_parts_is_one_line(self):
  n=lambda i: f'2026-06-10T09:{i:02d}:00'; T='Hub 1.3: Type it once, part {} of 4 ({})'
  for i,(text,m) in enumerate([(T.format(1,'old'),{}),(T.format(4,'old'),{}),(T.format(1,'new files'),{}),('Something else',{}),(T.format(2,'x'),dict(auth='Desk')),(T.format(2,'code'),{}),(T.format(3,'more'),{}),(T.format(4,'wired in'),{}),('Docs (part 1 of 2)',{}),('part 1 of 2: no title',{})]): save(self.p,i+1,n(i),text,**m)
  p=self.look()[self.p]; got=[(s.get('title') or s['text'],s['revision'],[x['revision'] for x in s.get('parts',[])],s.get('over')) for s in p['saves']]
  self.assertEqual(got,[('part 1 of 2: no title',10,[],None),('Docs',9,[],False),('Hub 1.3: Type it once',8,[8,7,6,3],True),('Hub 1.3: Type it once',5,[],False),('Something else',4,[],None),('Hub 1.3: Type it once',2,[2,1],True)])
  self.assertEqual((p['saves_n'],p['saves'][2]['of'],p['saves'][2]['parts'][3]['text']),(10,4,'Hub 1.3: Type it once, part 1 of 4 (new files)')); self.assertEqual(p['saves'][3]['on'],'Desk')
 def test_parts_are_put_together_before_the_day_is_cut(self):
  for i in range(dd.DD_LIST+10): save(self.p,i+1,'2026-06-10T09:00:00',f'Big one, part {i+1} of 20' if i<20 else f'Save {i+1}')
  p=self.look()[self.p]; self.assertEqual((len(p['saves']),p['saves_n'],len(p['saves'][-1]['parts'])),(51,70,20))
 def test_what_is_refused(self):
  for bad in (dict(date='10-06-2026'),dict(date='2026-13-01'),dict(date=None),dict(date='2026-06-10',days=0),dict(date='2026-06-10',days=8),dict(date='2026-06-10',days=True),dict(date='2026-06-10',who='me'),dict(date='2026-06-10',tz='../x'),dict(date='2026-06-10',project_id='nope'),dict(date='2026-06-10',group=3)):
   with self.assertRaises(ValueError,msg=str(bad)): store.days_look(**bad)
  for bad in (dict(weeks=0),dict(weeks=54),dict(week_start=7),dict(who='x'),dict(utc_offset=900),dict(project_id='nope')):
   with self.assertRaises(ValueError,msg=str(bad)): store.days_counts(**bad)
 def test_no_file_list_is_read(self):
  src=(ROOT/'hubstore/day_by_day.py').read_text('utf-8'); self.assertNotIn("manifest'",src); self.assertNotIn(',manifest',src); self.assertNotIn('SELECT *  FROM checkpoints',src)

class DayAdminTests(AdminBase):
 def test_each_reads_what_they_may(self):
  own,_=self.make_admin('own-'+self.t,'owner'); aud,aud_u=self.make_admin('aud-'+self.t,'auditor'); ppl,_=self.make_admin('ppl-'+self.t,'people'); plain=self.session('pla-'+self.t)
  for i,p in enumerate((self.p,self.q)): save(p,900+i,'2026-06-10T09:00:00','Words of '+p)
  self.addCleanup(sql,'DELETE FROM checkpoints WHERE revision>=900 AND project IN (?,?)',self.p,self.q); store.project_member_set(self.p,aud_u,'viewer'); see=lambda tok,**k: self.me(tok,'days_look',date='2026-06-10',**k)
  self.assertTrue({self.p,self.q}<={p['project'] for p in see(own).json()['projects']}); self.assertEqual({p['project'] for p in see(aud).json()['projects']},{self.p}); self.assertNotIn(self.q,see(aud).text)
  self.assertEqual(see(aud,project_id=self.q).status_code,400); self.assertEqual(self.me(aud,'days_counts').status_code,200); self.assertEqual(self.me(aud,'days_counts',project_id=self.q).status_code,400)
  for who in (ppl,plain):
   for op,a in (('days_look',dict(date='2026-06-10')),('days_counts',{})): self.assertIn(self.me(who,op,**a).status_code,(400,403))
  for op in ('days_counts','days_look'): self.assertIn(op,operations.ADMIN); self.assertNotIn(op,operations.OPS); self.assertNotIn(op,operations.DEVICE); self.assertIn(op,operations.UNAUDITED)

@unittest.skipUnless(shutil.which('node'),'node is not installed')
class DayPageTests(unittest.TestCase):
 def test_the_page(self):
  r=subprocess.run(['node',str(ROOT/'portal_tests'/'day_by_day_test.js')],capture_output=True,text=True,timeout=120); self.assertEqual(r.returncode,0,r.stdout[-500:]+r.stderr[-3000:])
 def test_the_page_against_a_real_hub(self):
  p=store.create_project('Heron '+tag())['id']; day=(datetime.datetime.now(datetime.timezone.utc)-datetime.timedelta(days=40)).date().isoformat(); save(p,1,day+'T09:00:00','Draw the lake'); self.addCleanup(sql,'DELETE FROM checkpoints WHERE project=?',p)
  r=subprocess.run(['node',str(ROOT/'portal_tests'/'day_by_day_test.js'),_serve(self),json.dumps(dict(id=p,day=day))],capture_output=True,text=True,timeout=120); self.assertEqual(r.returncode,0,r.stdout[-500:]+r.stderr[-3000:])
