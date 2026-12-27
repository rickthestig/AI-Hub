"""Say what you want to make (hub 1.331.0; hubstore/first_plans.py, docs/say-what-you-want.md): nothing is made before Make it; a plan comes from a writer or without
one; what a model wrote is cut, cleaned and never followed; one press makes one project and one item, however often it is pressed; the price limit is always there
and holds for all steps; ideas are their owner's alone and go with the retention times, the person and the project."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, secrets, shutil, subprocess, threading, time, unittest
from unittest.mock import patch
import store
from hubstore import first_plans as fp, first_plans_store, text_runs as tr
from hubweb import first_plan_ops, operations
from hub_tests.admins_cases import AdminBase
from hub_tests.board_cases import _t
from hub_tests.cost_stops_cases import _Cost
from hub_tests.talk_cases import _Base, _sql
from hub_tests.text_run_cases import _x, look, text_clear, writer_pc
__all__=['FirstPlanTests','FirstPlanWrittenTests','FirstPlanBoardTests','FirstPlanPeopleTests','FirstPlanPageTests']
SAID=dict(what='I want to make a page with our family recipes.\nEverybody can search it.',kind='site',whom='few',done='My sister finds the soup')
PLAN=dict(name='Family recipes',goal='A page with our recipes that can be searched.',steps=[dict(title='A page with three recipes',detail='One HTML page.',check='You open it and read them'),dict(title='Search',detail='A box that filters.',check='Type soup')],guesses=['No accounts'],later=['Pictures'])

class _Plan(_Base):
 def setUp(self):
  super().setUp(); text_clear(); self.addCleanup(text_clear); _x('DELETE FROM first_plans'); self.addCleanup(_x,'DELETE FROM first_plans'); self.had={r['id'] for r in _sql('SELECT id FROM projects')}; self.addCleanup(self.tidy)
 def tidy(self):
  for r in _sql('SELECT id FROM projects'):
   if r['id'] not in self.had: _x('DELETE FROM board_tasks WHERE project=?',r['id']); store.project_delete(r['id'],r['id'])
 def new(self): return [r['id'] for r in _sql('SELECT id FROM projects') if r['id'] not in self.had]
 def plain(self,**kw): return self.call('first_plan_plain',answers=dict(SAID,**kw))
 def make(self,d,_code=200,**kw): return self.call('first_plan_make',_code=_code,**dict(dict(id=d['id'],name=d['plan']['name'],goal=d['plan']['goal'],steps=d['plan']['steps'],usd=5,start=False),**kw))

class FirstPlanTests(_Plan):
 def test_without_ai_and_nothing_is_made_by_looking(self):
  g=self.call('first_plan_look'); self.assertEqual((g['writers'],g['last'],g['usd']),([],None,dict(offers=[2,5,10],first=5))); d=self.plain(); self.assertEqual((d['state'],d['writer'],d['plan']['name'],len(d['plan']['steps'])),('ready','','Page with our family recipes',3))
  self.assertEqual(self.new(),[]); self.assertEqual(self.call('first_plan_look')['last']['id'],d['id'])
  for kind in ('','site','app','writing','study','other'): self.assertTrue(all(s['title'] and s['detail'] and s['check'] for s in self.plain(kind=kind)['plan']['steps']))
  for bad in (dict(what=''),dict(what='x'),dict(what='x'*2001),dict(kind='boat'),dict(whom='cats'),dict(done='x'*501),dict(what=5)): self.assertTrue(self.call('first_plan_plain',_code=400,answers=dict(SAID,**bad))['error'])
  self.call('first_plan_plain',_code=400,answers='all'); again=self.call('first_plan_plain',answers=dict(SAID,what='A tool that sorts photos'),id=d['id']); self.assertEqual((again['id'],again['plan']['name']),(d['id'],'Tool that sorts photos'))
  self.call('first_plan_forget',id=d['id']); self.call('first_plan_get',_code=400,id=d['id'])
 def test_a_name_out_of_what_was_said(self):
  for said,name in (('I want to make a website for my bakery. It sells bread.','Website for my bakery'),('Write me a letter','Letter'),('I would like an app','App'),('A tool that sorts photos','Tool that sorts photos'),('make','Make'),('i want','I want'),('x'*200,'X'+'x'*79)): self.assertEqual(fp._name_of(said),name)
 def test_made_once_with_its_files_its_steps_and_its_limit(self):
  d=self.plain(); got=self.make(d,name='  Our   recipes ',steps=PLAN['steps'],usd=2.5); [p]=self.new(); self.assertEqual((got['state'],got['project']),('made',p)); pr=store.get_project(p); self.assertEqual((pr['name'],pr['revision'],sorted(pr['manifest'])),('Our recipes',1,['AI_CONTEXT.md','README.md']))
  text=store.read_file(p,'AI_CONTEXT.md',include_base64=False)['text']; self.assertIn('> I want to make a page with our family recipes.\n> Everybody can search it.',text); self.assertIn('My sister finds the soup',text); self.assertIn('1. **A page with three recipes** Done when: You open it and read them',store.read_file(p,'README.md',include_base64=False)['text'])
  item=_t(got['item']); self.assertEqual((item['kind'],item['status'],item['paused'],item['cost']['own'],[t['title'] for t in item['tasks']]),('product','underway',True,2.5,['A page with three recipes','Search'])); a,b=(_t(t['id']) for t in item['tasks'])
  self.assertEqual((a['depends'],b['depends'],a['cost']['limits'][0]['usd']),([],[a['id']],2.5)); self.assertIn('It is done when: You open it and read them',a['detail']); self.assertIn('may not read code',item['detail']); self.assertIn('Added by you to the plan',' '.join(e['text'] for e in a['events'])); self.assertNotIn('leader',' '.join(e['text'] for e in item['events']))
  again=self.make(d,name='Another',usd=9); self.assertTrue(again['already']); self.assertEqual((again['project'],self.new()),(p,[p])); self.assertEqual(len(_sql("SELECT 1 FROM board_tasks WHERE project=? AND kind='product'",p)),1); self.assertIsNone(self.call('first_plan_look')['last'])
  after=self.call('first_plan_after',id=d['id']); self.assertEqual((after['name'],after['paused'],after['usd'],len(after['tasks']),after['goes']),('Our recipes',True,2.5,2,'')); self.assertTrue(after['why']); self.assertIn('a project already',self.call('first_plan_plain',_code=400,answers=SAID,id=d['id'])['error'])
  store.project_delete(p,p); self.assertEqual(_sql('SELECT 1 FROM first_plans WHERE id=?',d['id']),[])
 def test_one_step_is_one_task(self):
  got=self.make(self.plain(),steps=PLAN['steps'][:1]); t=_t(got['item']); self.assertEqual((t['kind'],t['title'],t['paused'],t['cost']['own']),('task','A page with three recipes',True,5)); self.assertIn('may not read code',t['detail'])
 def test_what_make_refuses_and_that_it_makes_nothing_then(self):
  d=self.plain(); one=lambda **kw: [dict(PLAN['steps'][0],**kw)]
  for bad in (dict(name=' '),dict(name='x'*81),dict(steps=[]),dict(steps=one(title='')),dict(steps=one(title='x'*121)),dict(steps=one(detail='x'*1501)),dict(steps=PLAN['steps']*5),dict(steps='all'),dict(steps=['x']),dict(usd=0),dict(usd=None),dict(usd=1001),dict(usd=True),dict(start='yes'),dict(goal='x'*601)): self.assertTrue(self.make(d,_code=400,**bad)['error'])
  self.assertEqual(self.new(),[]); self.assertIn('already exists',self.make(d,_code=400,name='Agent Kit')['error']) if any(r.casefold()=='agent kit' for r in store.RESERVED) else None; self.make(d); self.assertEqual(len(self.new()),1)
 def test_two_presses_at_once_and_a_stop_halfway(self):
  d=self.plain(); out=[]
  def press():
   try: out.append(fp.first_plan_make('',d['id'],'Twice','',PLAN['steps'],5,False))
   except ValueError as e: out.append(e)
  ts=[threading.Thread(target=press) for _ in range(4)]; [t.start() for t in ts]; [t.join() for t in ts]; self.assertEqual(len(self.new()),1); self.assertEqual({o['item'] for o in out if isinstance(o,dict)}-{''},{_sql('SELECT item FROM first_plans WHERE id=?',d['id'])[0]['item']}); [p]=self.new()
  self.assertEqual((store.get_project(p,history=False)['revision'],len(_sql("SELECT 1 FROM board_tasks WHERE project=? AND kind='product'",p))),(1,1))
  e=self.plain()
  with patch.object(fp,'checkpoint',side_effect=ValueError('The disk is full')): self.make(e,_code=400,name='Halfway')
  [q]=[x for x in self.new() if x!=p]; look=self.call('first_plan_look')['last']; self.assertEqual((look['state'],look['making']['name']),('ready','Halfway')); got=self.make(e,name='Other words',steps=PLAN['steps']); self.assertEqual((got['project'],store.get_project(q)['name'],len(self.new())),(q,'Halfway',2)); self.assertEqual(store.get_project(q)['revision'],1)

 def test_other_words_on_a_second_try_are_the_same_project(self):
  d=self.plain(); real=fp.create_project
  def lost(*a,**kw): real(*a,**kw); raise OSError('stopped')
  with patch.object(fp,'create_project',side_effect=lost), self.assertRaises(OSError): fp.first_plan_make('',d['id'],'Name one','A',PLAN['steps'],5,False)
  got=self.make(d,name='Name two'); self.assertEqual(len(self.new()),1); self.assertEqual((store.get_project(got['project'])['name'],got['making']['name']),('Name one','Name one')); store.project_delete(got['project'],got['project'])
  e=self.plain(); out=[]
  def press(n):
   try: out.append(fp.first_plan_make('',e['id'],n,'',PLAN['steps'],5,False))
   except ValueError as x: out.append(x)
  ts=[threading.Thread(target=press,args=(n,)) for n in ('One','Two','Three')]; [x.start() for x in ts]; [x.join() for x in ts]; self.assertEqual(len(self.new()),1); self.assertTrue(any(isinstance(o,dict) and o['item'] for o in out),out)
 def test_steps_changed_after_a_stop_are_the_ones_in_the_readme(self):
  d=self.plain()
  with patch.object(fp._bd,'board_add',side_effect=ValueError('Busy')): self.make(d,_code=400)
  got=self.make(d,steps=PLAN['steps'],usd=5); text=store.read_file(got['project'],'README.md',include_base64=False)['text']; self.assertIn('**A page with three recipes**',text); self.assertNotIn('A first page',text); self.assertEqual(store.get_project(got['project'])['revision'],2)
  store.cost_limit_set(got['item'],20); self.assertEqual(self.call('first_plan_after',id=d['id'])['usd'],20); store.cost_limit_set(got['item'],0); self.assertIsNone(self.call('first_plan_after',id=d['id'])['usd'])
 def test_names_that_stay_what_they_were(self):
  for said,name in (("My sister's wedding page","My sister's wedding page"),('Rebuild my v2.0 app','Rebuild my v2.0 app'),('make up a story','Make up a story')): self.assertEqual(fp._name_of(said),name)
  self.assertLessEqual(len(fp._name_of(chr(223)*90)),80); self.assertFalse(any('README' in x for rows in fp._FIRST.values() for r in rows for x in r))

class FirstPlanBoardTests(_Cost):
 def setUp(self): super().setUp(); _x('DELETE FROM first_plans'); self.addCleanup(_x,'DELETE FROM first_plans'); self.addCleanup(lambda: [store.project_delete(r['id'],r['id']) for r in _sql('SELECT id FROM projects WHERE name=?','Run '+self.t)])
 def made(self,**kw): d=fp.first_plan_plain('',SAID); return d['id'],fp.first_plan_make('',d['id'],'Run '+self.t,'',PLAN['steps'],**dict(dict(usd=3,start=True),**kw))
 def test_started_it_goes_out_one_step_at_a_time_and_stops_at_its_price(self):
  self.t=secrets.token_hex(3); self.crew(review='off'); id,got=self.made(); self.assertEqual(fp.first_plan_after('',id)['paused'],False); self.assertTrue(fp.first_plan_after('',id)['goes']); a,b=[t['id'] for t in _t(got['item'])['tasks']]; key,hid,claim=self.take(a); self.assertIn('It is done when',claim['prompt']); self.assertIn('A page with our family recipes',claim['prompt'].replace('I want to make a page','A page'))
  self.assertEqual(_t(b)['status'],'todo'); self.report(key,hid,3.2); self.assertEqual(self.steers(key,hid),[('wrap','price')]); self.done(key,hid); after=fp.first_plan_after('',id); self.assertEqual([t['status'] for t in after['tasks']],['needs_you','todo']); self.assertIn('$3.20',after['note']); self.assertEqual(after['used'],3.2); self.assertEqual(self.offers(),[])
 def test_paused_nothing_goes_out_until_resume(self):
  self.t=secrets.token_hex(3); self.crew(review='off'); id,got=self.made(start=False); store.board_tick(); self.assertEqual(self.offers(),[]); store.board_task_set(got['item'],paused=False); store.board_tick(); self.assertEqual(len(self.offers()),1)

class FirstPlanWriterBase(_Plan):
 def setUp(self):
  super().setUp(); look(); self.pc=writer_pc('desk-f'+self.t,services=[('ollama',['small'])]); self.addCleanup(store.tokens_revoke,self.pc['id']); self.here=dict(computer=self.pc['pc'],agent='ollama',model='small')
 def write(self,_code=200,**kw): return self.call('first_plan_write',_code=_code,**dict(dict(answers=SAID,writer=self.here),**kw))
class FirstPlanWrittenTests(FirstPlanWriterBase):
 def test_written_looked_at_and_made(self):
  self.assertEqual([w['local'] for w in self.call('first_plan_look')['writers']],[True,False]); d=self.write(); self.assertEqual(d['state'],'waiting'); h=self.take(); self.assertEqual((h['text_run']['kind'],h['text_run']['shape'],h['project']),('first_plan','json','')); self.assertIn('> I want to make a page with our family recipes.\n> Everybody can search it.',h['prompt']); self.assertIn('A few people I know',h['prompt'])
  self.assertIn('One is being written',self.write(_code=400)['error']); self.answer(h,'Here it is:\n```json\n'+json.dumps(PLAN)+'\n```'); g=self.call('first_plan_get',id=d['id']); self.assertEqual((g['state'],g['plan']),('ready',PLAN)); self.assertIn('small on desk',g['writer']); self.assertEqual(self.new(),[]); self.make(g); self.assertEqual(len(self.new()),1)
 def test_a_bad_answer_a_stop_and_another_try(self):
  d=self.write(); self.answer(self.take(),'I cannot do that'); g=self.call('first_plan_get',id=d['id']); self.assertEqual(g['state'],'failed'); self.assertIn('no plan',g['why']); self.make(dict(g,plan=PLAN),_code=400)
  e=self.write(id=d['id']); self.assertEqual(e['id'],d['id']); g=self.call('first_plan_stop',id=d['id']); self.assertEqual(g['state'],'stopped'); self.write(id=d['id']); self.answer(self.take(),'No plan left',failed=True); self.assertEqual(self.call('first_plan_get',id=d['id'])['why'],'No plan left')
  self.write(id=d['id']); h=self.take(); g=self.call('first_plan_plain',answers=SAID,id=d['id']); self.assertEqual(g['state'],'ready'); self.http.post('/api/rpc',json=dict(op='prompt_handoff_reply',args=dict(handoff_id=h['id'],reply=json.dumps(PLAN))),headers=self.pc['auth']); self.assertNotEqual(self.call('first_plan_get',id=d['id'])['plan']['name'],'Family recipes')
  self.assertIn('not there now',self.write(_code=400,writer=dict(computer='x',agent='claude',model=''))['error']); self.write(_code=400,writer='me')
 def test_what_a_model_wrote_is_cut_and_never_followed(self):
  odd=dict(name='N'*300,goal=['x'],steps=[dict(title='T'*500+chr(0),detail='D'*2500,check=7,folders=['/etc'],tools=['bash'],depends=[9]),'no step',dict(detail='no title'),dict(title='<b>Two</b>')]+[dict(title=f'More {i}') for i in range(20)],guesses=['g'*300,5]*3,later='x',environment='node',tools=[dict(kind='command',name='bash')])
  d=self.write(); self.answer(self.take(),json.dumps(odd)); p=self.call('first_plan_get',id=d['id'])['plan']; self.assertEqual(sorted(p),['goal','guesses','later','name','steps']); self.assertEqual((len(p['name']),len(p['steps'][0]['title']),len(p['steps'][0]['detail']),p['steps'][0]['check'],p['steps'][1]['title']),(80,120,1500,'','<b>Two</b>'))
  self.assertLessEqual(len(p['steps']),fp.FP_STEPS); self.assertLessEqual(max(map(len,p['guesses'])),200); self.assertTrue(p['goal'].startswith('I want to make')); got=self.make(dict(d,plan=p)); [q]=self.new(); self.assertEqual(_sql('SELECT 1 FROM project_tools WHERE project=?',q),[]); self.assertEqual(_t(got['item'])['folders'],[])
  for bad in ('[1,2]','{"steps":[]}','{"steps":"x"}','{"name":"x"}','null','{"steps":[{"title":5}]}'):
   with self.assertRaises(ValueError): fp.fp_read(bad,SAID)
 def test_kept_for_a_while_and_no_longer(self):
  d=self.write(); self.answer(self.take(),json.dumps(PLAN)); now=time.time()
  with store.connect() as c: first_plans_store.first_plans_tidy(c,now)
  self.call('first_plan_get',id=d['id'])
  with store.connect() as c: first_plans_store.first_plans_tidy(c,now+21*86400)
  self.call('first_plan_get',_code=400,id=d['id'])

class FirstPlanPeopleTests(AdminBase):
 def test_owners_only_and_each_their_own(self):
  names=set(first_plan_ops.ADMIN); self.assertLessEqual(names,set(operations.ADMIN)&set(store.ADMIN_ACTOR_OPS)); self.assertFalse(names&(set(operations.OPS)|set(operations.DEVICE))); self.assertFalse(any(names&set(x) for x in store.ROLE_OPS.values())); self.assertFalse({'first_plan_write','first_plan_plain','first_plan_make','first_plan_forget'}&set(operations.UNAUDITED))
  own,own_u=self.make_admin('own-'+self.t,'owner'); aud,_=self.make_admin('aud-'+self.t,'auditor'); self.addCleanup(_x,'DELETE FROM first_plans'); self.assertEqual(self.me(aud,'first_plan_look').status_code,403)
  mine=self.me(own,'first_plan_plain',answers=dict(what='words of '+own_u)).json(); hub=fp.first_plan_plain('',dict(what='words of the hub')); self.assertEqual(self.me(own,'first_plan_look').json()['last']['id'],mine['id']); self.assertEqual(self.me(own,'first_plan_get',id=hub['id']).status_code,400); self.assertEqual(self.me(own,'first_plan_make',id=hub['id'],name='x',goal='',steps=PLAN['steps'],usd=5,start=False).status_code,400)
  self.assertIn('words of '+own_u,store.person_export(own_u)['content'])

class FirstPlanPageTests(FirstPlanWriterBase):
 def test_the_page(self):
  js=(ROOT/'static/js/first-plan.js').read_text('utf-8'); self.assertNotIn('innerHTML',js); self.assertIn('static/js/first-plan.js',(ROOT/'static/index.html').read_text('utf-8')); self.assertTrue((ROOT/'docs/say-what-you-want.md').is_file()); self.assertIn('../#make',(ROOT/'static/setup-guide.html').read_text('utf-8'))
  if not shutil.which('node'): self.skipTest('node is not installed')
  r=subprocess.run(['node',str(ROOT/'portal_tests'/'first_plan_test.js')],capture_output=True,text=True,timeout=120); self.assertEqual(r.returncode,0,r.stdout+r.stderr)
 @unittest.skipUnless(shutil.which('node'),'node is not installed')
 def test_the_page_and_the_hub(self):
  from hub_tests.agent_asks_cases import hub_here
  import server
  async def app(scope,receive,send): await server.app(scope,receive,send)
  url=hub_here(self,app); r=subprocess.run(['node',str(ROOT/'portal_tests'/'first_plan_test.js'),url,json.dumps(dict(writer=self.pc['auth'],plan=PLAN))],capture_output=True,text=True,timeout=120); self.assertEqual(r.returncode,0,r.stdout+r.stderr)
  [p]=self.new(); self.assertEqual(store.get_project(p)['name'],'Family recipes, all of them'); [i]=_sql("SELECT id FROM board_tasks WHERE project=? AND kind='product'",p); t=_t(i['id']); self.assertEqual((t['cost']['own'],t['paused'],[x['title'] for x in t['tasks']]),(7.5,False,['Search','A page with three recipes','Print one']))
