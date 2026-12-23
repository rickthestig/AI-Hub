"""Prompts with blanks and task templates (hub 1.244.0; hubstore/prompt_blanks.py, hubstore/task_templates.py, docs/prompt-blanks.md): a text goes
out as it is until its owner says these are blanks; one that runs by itself needs them filled; a template carries its criteria and first choice
to the board before any agent can start on it."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, shutil, subprocess, time, unittest
from pathlib import Path
import store
from hubstore import ask_files, prompt_blanks as pb, task_templates as tt, board as bd
from hub_tests.admins_cases import AdminBase
from hub_tests.recipe_cases import _Base as _RecipeBase
from hub_tests.routine_cases import RoutineStoreTests as _Rs
from hub_tests.teamwork_users_cases import single
__all__=['BlankTextTests','BlankRoutineTests','BlankRecipeTests','TaskTemplateTests','BlankRightsTests','BlankPageTests']
ROOT=Path(__file__).resolve().parents[1]
CASES=[('Fix {{file}} for {{ Goal }} and {{goal}}',['file','Goal']),('No blanks',[]),('${{ secrets.X }} ${{ env }} {{ a.b }} {{x|upper}} {{ 1x }} {{}} { {a} }',[]),
 ('{{a}}{{b}}{{A}}',['a','b']),('{{Größe}} {{what is  done}}',['Größe','what is done']),('{{a\nb}}',[]),('{{'+'x'*40+'}} {{'+'y'*41+'}}',['x'*40])]

class BlankTextTests(unittest.TestCase):
 def test_what_counts_as_a_blank(self):
  for text,names in CASES: self.assertEqual(pb.pb_names(text),names,text)
 @unittest.skipUnless(shutil.which('node'),'needs node')
 def test_the_page_finds_the_same_ones(self):
  code="const fs=require('fs'),vm=require('vm');const c={window:{},document:{}};vm.createContext(c);vm.runInContext(fs.readFileSync(process.argv[1],'utf8'),c);c.T=JSON.parse(process.argv[2]);console.log(vm.runInContext('JSON.stringify(T.map(pbNames))',c))"
  p=subprocess.run(['node','-e',code,str(ROOT/'static/js/prompt-blanks.js'),json.dumps([t for t,_ in CASES])],capture_output=True,text=True,timeout=60)
  self.assertEqual(p.returncode,0,p.stderr[-2000:]); self.assertEqual(json.loads(p.stdout),[n for _,n in CASES])
 def test_filling_replaces_each_once_and_says_what_is_missing(self):
  with store.connect() as c:
   f=pb.pb_fields(c,[dict(name='GOAL',default='less'),dict(name='gone')],'{{file}} {{goal}} ${{ goal }}')
   self.assertEqual(f,[dict(name='file',kind='text'),dict(name='goal',kind='text',default='less')])
   self.assertEqual(pb.pb_fill(c,'{{file}} {{goal}} ${{ goal }}',f,{'file':'{{goal}}'}),'{{goal}} less ${{ goal }}')   # what someone typed is never filled again
   with self.assertRaisesRegex(ValueError,'Fill in "file" first'): pb.pb_fill(c,'{{file}}',f,{})
   for bad in ([dict(name='file',kind='number')],[dict(name='file',kind='list')],[dict(name='file',kind='list',choices=['a'],default='b')],'x'):
    with self.assertRaises(ValueError): pb.pb_fields(c,bad,'{{file}}')
   with self.assertRaises(ValueError): pb.pb_fields(c,[],' '.join('{{b%s}}'%x for x in 'abcdefghijklm'))
   with self.assertRaises(ValueError): pb.pb_values(c,f,{'file':'x'*501})

class BlankRoutineTests(unittest.TestCase):
 setUp=_Rs.setUp; add=_Rs.add
 def blanks(self,prompt,fields=(),**kw):
  r=store.routine_blanks_save(dict(dict(name='Blank '+self.t,prompt=prompt,to=self.key),**kw),None if fields is None else list(fields))
  if r['id'] not in self.made: self.made.append(r['id'])
  return r
 def sent(self): return [w['prompt'] for w in store.prompt_handoffs_poll(self.key)['waiting'] if w['to_device']==self.key]
 def test_a_text_kept_before_goes_out_as_it_is_until_its_owner_says_so(self):
  r=self.add(prompt='Look at {{file}}'); self.assertNotIn('blanks',r)
  store.routine_run(r['id']); self.assertEqual(self.sent(),['Look at {{file}}'])
  r=self.blanks('Look at {{file}}',id=r['id']); self.assertEqual((r['blanks'],r['prompt']),([dict(name='file',kind='text')],'Look at {{file}}'))
  got=store.routine_run_filled(r['id'],{'FILE':' app.py '}); self.assertEqual((got['outcome'],got['how']),('sent','now')); self.assertEqual(self.sent()[-1],'Look at app.py')
  self.assertEqual(store.routine_blanks_last(r['id'])['answers'],{'file':'app.py'})
  with self.assertRaisesRegex(ValueError,'Fill in "file"'): store.routine_run_filled(r['id'],{})
  r=self.blanks('Look at {{file}}',None,id=r['id']); self.assertNotIn('blanks',r)   # and back again
  store.routine_run_filled(r['id'],{'file':'x'}); self.assertEqual(self.sent()[-1],'Look at {{file}}'); self.assertEqual(store.routine_blanks_last(r['id'])['answers'],{})
 def test_one_that_runs_by_itself_needs_every_blank(self):
  with self.assertRaisesRegex(ValueError,'nobody is there to ask: fill in "goal"'): self.blanks('Do {{goal}}',schedule='every 1h')
  self.assertNotIn('Blank '+self.t,[x['name'] for x in store.routines_list()['routines']])   # nothing half saved
  r=self.blanks('Do {{goal}} in {{place}}',[dict(name='place',default='main'),dict(name='goal',default='tests')],schedule='every 1h')
  [x]=[x for x in store.routines_tick(time.time()+3700) if x['routine']==r['id']]; self.assertEqual(x['outcome'],'sent'); self.assertEqual(self.sent(),['Do tests in main'])
  with self.assertRaises(ValueError): store.routine_save(id=r['id'],name=r['name'],prompt='Do {{goal}} by {{day}}',to=self.key,schedule='every 1h')   # a new blank with no answer
  off=store.routine_save(id=r['id'],name=r['name'],prompt=r['prompt'],to=self.key,schedule='every 1h',enabled=False); self.assertEqual(off['blanks'],r['blanks'])   # the switch keeps them
 def test_run_by_something_else_it_uses_what_is_kept_or_fails_with_the_reason(self):
  r=self.blanks('Do {{goal}}'); got=store.routine_run_rule(r['id']); self.assertEqual((got['outcome'],self.sent()),('failed',[])); self.assertIn('Fill in "goal" first',got['detail'])
  self.assertEqual(store.routine_runs(r['id'])[0]['outcome'],'failed')
  self.blanks('Do {{goal}}',[dict(name='goal',default='it')],id=r['id']); store.routine_run_rule(r['id']); self.assertEqual(self.sent(),['Do it'])
 def test_a_project_and_a_computer_by_name_and_one_that_is_gone(self):
  p=store.create_project('Blank project '+self.t,'x')['id']; k=store.tokens_create('Pc '+self.t); store.token_auth(k['token'],__import__('hashlib').sha256(self.t.encode()).hexdigest()); store.device_enroll(k['id'],{'hostname':'box-'+self.t,'client':'aihub-1.0','agents':'claude'})
  [pc]=[x['id'] for x in store.computers_list() if x['name']=='box-'+self.t]
  f=[dict(name='project',kind='project',default=p),dict(name='on',kind='computer',default=pc)]
  r=self.blanks('Check {{project}} on {{on}}',f); store.routine_run(r['id']); self.assertEqual(self.sent(),[f'Check Blank project {self.t} ({p}) on box-{self.t}'])
  for bad in ({'project':'nope'},{'on':'pc-nope'}):
   with self.assertRaisesRegex(ValueError,'not there any more'): store.routine_run_filled(r['id'],dict({'project':p,'on':pc},**bad))
  store.routine_run_filled(r['id'],{'project':p,'on':pc}); store.project_delete(p,confirm=p)
  self.assertEqual(store.routine_blanks_last(r['id'])['answers'],{'on':pc})
  got=store.routine_run(r['id']); self.assertEqual(got['outcome'],'failed'); self.assertIn('not there any more',got['detail'])
 def test_a_secret_looking_answer_is_not_remembered_and_a_delete_can_be_undone(self):
  r=self.blanks('Use {{key}} for {{goal}}'); store.routine_run_filled(r['id'],{'key':'ghp_'+'aB3dE5gH7jK9'*3,'goal':'it'})
  self.assertEqual(store.routine_blanks_last(r['id'])['answers'],{'goal':'it'})
  d=store.routine_delete(r['id'],undo=True)
  with store.connect() as c: self.assertEqual([c.execute(q,(x,)).fetchone()[0] for q,x in (('SELECT count(*) FROM prompt_blanks WHERE routine=?',r['id']),('SELECT count(*) FROM blank_answers WHERE what=?','routine:'+r['id']))],[0,0])
  store.undo_restore(d['undo']); [back]=[x for x in store.routines_list()['routines'] if x['id']==r['id']]; self.assertEqual(back['blanks'],r['blanks'])
 def test_later_asks_now_and_keeps_the_finished_text(self):
  self.addCleanup(lambda: self.sql("DELETE FROM later_sends WHERE prompt LIKE ? OR routine IN ('%s')"%"','".join(self.made),('%'+self.t,)))
  r=self.blanks('Look at {{file}} for {{goal}} '+self.t,[dict(name='goal',default='bugs')]); at=time.time()+3600
  with self.assertRaisesRegex(ValueError,'Fill in "file" first'): store.send_later(routine=r['id'],at=at)
  self.assertEqual(store.later_list()['waiting'],[]); x=store.send_later(routine=r['id'],at=at,values={'file':'app.py'})
  self.assertEqual((x['name'],x['prompt']),('Blank '+self.t,'Look at app.py for bugs '+self.t)); self.assertEqual(store.routine_blanks_last(r['id'])['answers'],{'file':'app.py'})
  self.blanks('Look at {{file}} by {{day}}',id=r['id']); x=store.later_change(x['id'],kind='at',at=at+60)   # what was kept stays, when the prompt or the time changes
  from hubstore.send_later import later_tick
  [got]=later_tick(at+90); self.assertEqual((got['state'],self.sent()),('sent',['Look at app.py for bugs '+self.t])); self.assertEqual(store.routine_runs(r['id'])[0]['outcome'],'sent')
  s=self.blanks('Do {{goal}}',[dict(name='goal',default='it')],name='All set '+self.t); x=store.send_later(routine=s['id'],at=at); self.assertEqual(x['prompt'],'')   # nothing to ask: read when it goes
  self.blanks('Do {{goal}} well',[dict(name='goal',default='it')],id=s['id'],name='All set '+self.t); store.later_now(x['id']); self.assertEqual(self.sent()[-1],'Do it well')
  plain=self.add(name='Plain '+self.t,prompt='As it is'); self.assertEqual(store.send_later(routine=plain['id'],at=at,values={'a':'b'})['prompt'],'')
 def sql(self,q,args=()):
  with store.connect() as c: c.execute(q,args)
 def test_what_the_save_takes(self):
  for bad in (dict(name='x',nope=1),'x'):
   with self.assertRaises(ValueError): store.routine_blanks_save(bad,[])
  with self.assertRaises(ValueError): store.routine_blanks_save(dict(name='',prompt='{{a}}'),[])
  self.assertIsNone(pb._PENDING.get())   # a save that failed leaves nothing for the next one

class BlankRecipeTests(_RecipeBase):
 def test_the_owners_words_in_a_recipe_are_filled_in(self):
  base=dict(name='Recipe '+self.t,prompt='Mind {{goal}}',to=self.key,recipe=dict(kind='summary',project=self.p,trigger='save',quiet=1))
  with self.assertRaisesRegex(ValueError,'nobody is there to ask'): store.routine_blanks_save(base,[])
  r=store.routine_blanks_save(base,[dict(name='goal',default='speed')]); self.made.append(r['id'])
  self.assertIn('The owner adds: Mind speed',store.recipe_preview(id=r['id'])['prompt'])
  save(self.p,{'app.py':'x=2\n','README.md':'# Demo\n'},'second'); [x]=[x for x in store.routines_tick(time.time()+1800) if x.get('routine')==r['id']]
  self.assertEqual(x['outcome'],'sent'); self.assertIn('The owner adds: Mind speed',self.waiting()[-1]['prompt'])
  self.assertEqual(store.routine_run_filled(r['id'],{'goal':'size'})['outcome'],'sent'); self.assertIn('Mind size',self.waiting()[-1]['prompt'])

class TaskTemplateTests(unittest.TestCase):
 def setUp(self):
  single(); self.t='tt'+tag(); self.tasks=[]; self.p=store.create_project('Templates '+self.t,'x')['id']; self.addCleanup(self.clean)
 def clean(self):
  with store.connect() as c:
   for t in ('task_templates','blank_answers','board_first_choice'): c.execute('DELETE FROM '+t)
   c.execute("DELETE FROM undo_bin WHERE kind='task_template'"); c.execute('DELETE FROM board_agents WHERE label LIKE ?',('%'+self.t,))
   for i in self.tasks:
    c.execute("DELETE FROM ask_files WHERE place=?",('b:'+i,)); c.execute('DELETE FROM board_not_before WHERE task=?',(i,))
    for t,col in (('board_acceptance','task'),('board_events','task'),('board_paused','task'),('board_tasks','id')): c.execute(f'DELETE FROM {t} WHERE {col}=?',(i,))
 def use(self,*a,**k): t=store.task_template_use(*a,**k); self.tasks.append(t['id']); return t
 def agent(self,label,kind='claude'):
  return store.board_agent_set('','worker',kind,label=label+' '+self.t)['id']
 def test_a_template_carries_everything_to_the_board(self):
  a=self.agent('First'); T=store.task_template_save('Bug fix','Fix {{what}}','In {{project}}: {{what}}',project_id=self.p,how='task',size='big',priority=1,agent=a,
   criteria=['{{what}} is covered by a test',dict(kind='file',text='Notes',path='NOTES.md')],fields=[dict(name='project',kind='project')])
  self.assertEqual((T['project_name'],T['how'],T['size'],T['agent_label'],[f['name'] for f in T['fields']]),('Templates '+self.t,'task','big','First '+self.t,['what','project']))
  with self.assertRaisesRegex(ValueError,'Fill in "what", "project" first'): store.task_template_use(T['id'])
  before=dict(store.board_list()) if hasattr(store,'board_list') else {}
  t=self.use(T['id'],{'what':'the login','project':self.p})
  self.assertEqual((t['title'],t['detail'],t['project'],t['kind'],t['size'],t['priority'],t['status']),('Fix the login',f'In Templates {self.t} ({self.p}): the login',self.p,'task','big',1,'todo'))
  self.assertEqual([x['text'] for x in store.board_acceptance_get(t['id'])['criteria']],['the login is covered by a test','Notes'])
  with store.connect() as c:
   row=c.execute('SELECT * FROM board_tasks WHERE id=?',(t['id'],)).fetchone(); self.assertEqual(tt.tt_first(c,row),a); self.assertEqual(tt.tt_first(c,dict(id='x',product=t['id'])),a); self.assertEqual(bd._paused(c,row),'')
  self.assertEqual(store.task_template_last(T['id'])['answers'],{'what':'the login','project':self.p})
  t=self.use(T['id'],{'what':'x','project':self.p},title='My own words',detail='',add=dict(project_id='',priority=3)); self.assertEqual((t['title'],t['detail'],t['project'],t['priority']),('My own words','','',3))
 def test_all_of_it_is_there_or_nothing(self):
  T=store.task_template_save('Held '+self.t,'Do {{x}} '+self.t,criteria=['done'],project_id=self.p,fields=[])
  with unittest.mock.patch.object(tt,'pb_remember',side_effect=RuntimeError('stop')):
   with self.assertRaises(RuntimeError): store.task_template_use(T['id'],{'x':'it'})
  with store.connect() as c: self.assertEqual([c.execute(q,a).fetchone()[0] for q,a in (('SELECT count(*) FROM board_tasks WHERE project=?',(self.p,)),('SELECT count(*) FROM board_paused p JOIN board_tasks b ON b.id=p.task WHERE b.project=?',(self.p,)))],[0,0])
  t=self.use(T['id'],{'x':'it'}); self.assertFalse(t.get('paused')); self.assertEqual((t['kind'],t['criteria'],[e['text'] for e in store.board_task_get('web',t['id'])['events'] if 'template' in e['text']]),('product',1,[f'From the template "Held {self.t}"']))
 def test_files_and_a_time_go_with_it_as_in_any_add(self):
  f=ask_files.ask_file_put('','note.txt','aGk='); T=store.task_template_save('With files','Do it',criteria=['done']); at=time.time()+3600
  t=self.use(T['id'],add=dict(files=[f['id']],not_before=at,not_before_tz='Europe/Berlin')); t=store.board_task_get('web',t['id'])
  self.assertEqual(([x['name'] for x in t['files']],t['not_before']),(['note.txt'],at))
  with self.assertRaisesRegex(ValueError,'no longer here'): store.task_template_use(T['id'],add=dict(files=[f['id']]))   # it went with the first
  with self.assertRaisesRegex(ValueError,'passed'): store.task_template_use(T['id'],add=dict(not_before=5))
 def test_blanks_in_what_is_checked_are_filled_too(self):
  T=store.task_template_save('Checked','Fix it',fields=[],criteria=[dict(kind='file',path='src/{{file}}',text='it is there'),dict(kind='text',path='{{file}}',contains='{{word}}',text='it says so'),dict(kind='check',check='{{suite}} tests',text='they pass')])
  self.assertEqual([f['name'] for f in T['fields']],['file','word','suite']); t=self.use(T['id'],dict(file='a.py',word='w'*200,suite='unit'))
  self.assertEqual([(x.get('path'),x.get('contains'),x.get('check')) for x in store.board_acceptance_get(t['id'])['criteria']],[('src/a.py',None,None),('a.py','w'*200,None),(None,None,'unit tests')])
  with self.assertRaisesRegex(ValueError,'names a path in the project'): store.task_template_use(T['id'],dict(file='../a.py',word='w',suite='unit'))
 def test_the_first_choice_goes_first_when_it_can(self):
  a,b=self.agent('One'),self.agent('Two','codex'); T=store.task_template_save('Pick','Do it',how='task',agent=b); t=self.use(T['id'])
  with store.connect() as c:
   row=dict(c.execute('SELECT * FROM board_tasks WHERE id=?',(t['id'],)).fetchone()); self.assertEqual([h(c,row) for h in bd.FIRST_HOOKS],[b])
   got=[]
   with unittest.mock.patch.object(bd,'_look',lambda c,t,e,r,o,l,load,s,now,avoid,prefer,*x: ((0 if e['id']==prefer else 1,e['id']),e)):
    es=[dict(id=x,tier='worker') for x in (a,b)]
    for order in (es,es[::-1]): got.append(bd._pick(c,row,'worker',order,{},{},{},{},dict(failover=True),time.time(),prefer=next(x for h in bd.FIRST_HOOKS for x in [h(c,row)] if x))[0]['id'])
   self.assertEqual(got,[b,b])
 def test_a_text_that_is_not_blanks_and_an_agent_that_left(self):
  a=self.agent('Gone'); T=store.task_template_save('Raw','Keep {{this}}',agent=a); store.board_agent_remove(a); [T]=[x for x in store.task_templates_list()['templates'] if x['id']==T['id']]
  self.assertEqual((T['fields'],T['agent_gone']),(None,True)); t=self.use(T['id']); self.assertEqual((t['title'],t['first_choice']),('Keep {{this}}',''))
  store.task_template_save('Raw','Keep {{this}}',id=T['id'],agent=a)   # it can still be changed
 def test_what_is_refused(self):
  T=store.task_template_save('Same','x')
  for k in (dict(name='same',title='y'),dict(name='',title='y'),dict(name='n',title=''),dict(name='n',title='y',how='flow'),dict(name='n',title='y',size='huge'),dict(name='n',title='y',priority=9),
            dict(name='n',title='y',project_id='nope'),dict(name='n',title='y',agent='nope'),dict(name='n',title='y',criteria=[''])):
   with self.subTest(k=k), self.assertRaises(ValueError): store.task_template_save(**k)
  store.task_template_save('Same','in a project',project_id=self.p)   # the same name in a project is another one
  with self.assertRaises(ValueError): store.task_template_use(T['id'],add=dict(kind='task'))
  with self.assertRaises(ValueError): store.task_template_use('tt_nope')
 def test_delete_with_undo_and_with_its_project(self):
  T=store.task_template_save('Mine','x',project_id=self.p); hub=store.task_template_save('Hub','x'); d=store.task_template_delete(T['id'],undo=True)
  self.assertEqual([x['id'] for x in store.task_templates_list()['templates']],[hub['id']]); store.undo_restore(d['undo']); self.assertEqual(len(store.task_templates_list()['templates']),2)
  self.assertIn('Mine',store.project_export(self.p)['content'] if hasattr(store,'project_export') else 'Mine')
  mine,ours=[store.task_template_save('Asks',"{{x}}",project_id=p,fields=[]) for p in (self.p,'')]; [self.use(x['id'],{'x':'personal'},add=dict(project_id='')) for x in (mine,ours)]
  store.project_delete(self.p,confirm=self.p); self.assertEqual({x['id'] for x in store.task_templates_list()['templates']},{hub['id'],ours['id']})
  with store.connect() as c: self.assertEqual([r[0] for r in c.execute("SELECT what FROM blank_answers WHERE what LIKE 'template:%'")],['template:'+ours['id']])   # what people answered goes with it

class BlankRightsTests(AdminBase):
 def test_owners_use_them_auditors_read_templates_and_answers_are_each_persons(self):
  aud,_=self.make_admin('pb-aud-'+self.t,'auditor'); own,own_u=self.make_admin('pb-own-'+self.t,'owner'); plain=self.session('pb-pla-'+self.t)
  self.assertEqual([self.me(t,'task_templates_list').status_code for t in (aud,own,plain)],[200,200,400])
  self.addCleanup(lambda: [store.task_template_delete(x['id']) for x in store.task_templates_list()['templates']])
  for op,args in (('task_template_save',dict(name='No',title='x')),('routine_blanks_save',dict(routine={}))): self.assertEqual(self.me(aud,op,**args).status_code,403,op)
  T=self.me(own,'task_template_save',name='P '+self.t,title='{{a}}',fields=[]).json(); self.assertTrue(T['made_by'])
  f=self.me(own,'talk_file_put',name='n.txt',data='aGk=').json(); u=self.me(own,'task_template_use',id=T['id'],values={'a':'Mine'},add=dict(files=[f['id']],not_before=time.time()+3600)); self.assertEqual(u.status_code,200,u.text)   # their own file, as in Add
  self.addCleanup(lambda: (store.board_task_set(u.json()['id'],status='cancelled'),store.board_task_remove(u.json()['id']))); self.assertEqual([x['name'] for x in u.json()['files']],['n.txt'])
  r=self.me(own,'routine_blanks_save',routine=dict(name='P '+self.t,prompt='{{a}}'),fields=[]).json(); self.addCleanup(lambda: store.routine_delete(r['id']))
  def unsent():   # it went to whoever looks first: not left for another test's computer
   with store.connect() as c: c.execute("DELETE FROM prompt_handoffs WHERE prompt='theirs' AND to_device=''")
  self.addCleanup(unsent)
  self.assertEqual(self.me(own,'routine_run_filled',id=r['id'],values={'a':'theirs'}).status_code,200)
  self.assertEqual(self.me(own,'routine_blanks_last',id=r['id']).json()['answers'],{'a':'theirs'}); self.assertEqual(store.routine_blanks_last(r['id'])['answers'],{})
  with store.connect() as c: pb.pb_forget_person(c,own_u); self.assertEqual(c.execute('SELECT count(*) FROM blank_answers WHERE person=?',(own_u,)).fetchone()[0],0)

class BlankPageTests(unittest.TestCase):
 def test_the_scripts_are_on_the_page_in_order(self):
  page=(ROOT/'static/index.html').read_text('utf-8'); at=[page.index('static/js/'+n) for n in ('ask.js','prompt-blanks.js','board.js','task-templates.js')]; self.assertEqual(at,sorted(at))
  for n in ('prompt-blanks.js','task-templates.js'): self.assertNotIn('innerHTML',(ROOT/'static/js'/n).read_text('utf-8'))
 @unittest.skipUnless(shutil.which('node'),'needs node')
 def test_the_portal_side(self):
  p=subprocess.run(['node',str(ROOT/'portal_tests'/'prompt_blanks_test.js')],capture_output=True,text=True,timeout=120); self.assertEqual(p.returncode,0,p.stderr[-3000:]+p.stdout[-1000:])
