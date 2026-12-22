"""Widgets, hub 1.240.0 (hubstore/widgets.py, static/js/widgets.js, widgets-open.js; docs/widgets.md): ready-made widgets to start from, limits on
a number, a copy put beside the original, and cost and tokens as a source, behind usage_cost and me_usage as they are. What opens when a row, a
number or a chart is pressed is the page's: portal_tests/widgets_open_test.js runs it under node."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, re, shutil, subprocess, time, unittest, unittest.mock
from pathlib import Path
import store
from hubstore import widgets as wg, admins as adm, usage_cost as uc
from hub_tests.admins_cases import AdminBase
from hub_tests.teamwork_users_cases import single
from hub_tests.usage_cost_cases import reset_usage, entry
from hub_tests.widget_cases import clean, read, DATA
__all__=['WidgetReadyTests','WidgetCostTests','WidgetReadyPeopleTests','WidgetOpenPageTests']
ROOT=Path(__file__).resolve().parents[1]
NUM=dict(kind='data',title='Failed calls',source='audit',display='number')

class WidgetReadyTests(unittest.TestCase):
 def setUp(self): single(); clean(); self.addCleanup(clean)
 def test_every_ready_made_widget_is_an_ordinary_spec_that_saves_as_it_is(self):
  ready=store.widgets_get()['ready']; self.assertEqual(ready,list(wg.WG_READY)); self.assertTrue(8<=len(ready)<=14)
  self.assertEqual(len({r['id'] for r in ready}),len(ready))
  for r in ready:
   self.assertEqual(store.widget_save(r['spec'])['widgets'][-1]['spec'],r['spec'],r['id']); self.assertTrue(r['text'])
 def test_limits_on_a_number_are_checked_and_an_older_widget_is_unchanged(self):
  keep=lambda limits,**k: store.widget_save(dict(NUM,limits=limits,**k))['widgets'][-1]['spec']
  self.assertEqual(keep(dict(warn=10,bad=50.0))['limits'],dict(warn=10,bad=50,way='up'))
  self.assertEqual(keep(dict(bad=1.5,way='down'))['limits'],dict(bad=1.5,way='down'))
  self.assertEqual(keep(dict(warn=5,bad=2,way='down'))['limits'],dict(warn=5,bad=2,way='down'))
  for none in (None,{},dict(warn=None,bad=None),dict(way='down')): self.assertNotIn('limits',keep(none))
  self.assertNotIn('limits',store.widget_save(dict(NUM,display='list',limits=dict(warn=1)))['widgets'][-1]['spec'])   # only a number has them
  self.assertNotIn('limits',store.widget_save(NUM)['widgets'][-1]['spec'])
  for bad,why in ((dict(warn=10,bad=10),'Bad at must be above Warn at'),(dict(warn=1,bad=2,way='down'),'Bad at must be below Warn at'),(dict(warn=-1),'Warn at must be a number'),
                  (dict(bad='5'),'Bad at must be a number'),(dict(warn=True),'Warn at must be a number'),(dict(warn=float('nan')),'Warn at must be a number'),(dict(bad=10**13),'Bad at must be a number'),
                  (dict(warn=1,way='sideways'),'way is up'),(dict(warn=1,color='red'),'limits are warn, bad and way'),([1,2],'limits are warn, bad and way')):
   with self.assertRaises(ValueError,msg=bad) as e: keep(bad)
   self.assertIn(why,str(e.exception),bad)
 def test_the_audit_trail_takes_days_and_cost_says_what_to_add_up(self):
  self.assertEqual(store.widget_save(dict(NUM,filters={'days':7}))['widgets'][-1]['spec']['filters'],{'days':7})
  cost=dict(kind='data',title='Cost',source='cost',display='bars')
  self.assertEqual(store.widget_save(cost)['widgets'][-1]['spec']['measure'],'cost')
  self.assertEqual(store.widget_save(dict(cost,measure='tokens',display='chart',chart='donut',by='model'))['widgets'][-1]['spec']['measure'],'tokens')
  self.assertNotIn('measure',store.widget_save(NUM)['widgets'][-1]['spec'])
  for spec,why in ((dict(cost,measure='euros'),'adds up cost or tokens'),(dict(NUM,measure='cost'),'nothing to choose to add up'),(dict(cost,display='chart',by='cost'),'counts by project, agent, model, day'),
                   (dict(cost,display='list'),'shows as number, bars, chart, table')):
   with self.assertRaises(ValueError) as e: store.widget_save(spec)
   self.assertIn(why,str(e.exception))
  src={s['id']:s for s in store.widgets_get()['sources']}; self.assertEqual(src['cost']['measures'],['cost','tokens']); self.assertNotIn('measures',src['audit'])
 def test_a_copy_goes_beside_the_original(self):
  a=store.widget_save(DATA,page='projects')['id']; b=store.widget_save(NUM,page='projects')['id']
  store.widget_layout_set('projects',dict(order=['right-now',a,b],size={a:'wide'}))
  got=store.widget_save(dict(DATA,title='My projects (copy)'),page='projects',beside=a); lay=got['layouts']['projects']
  self.assertEqual(lay['order'],['right-now',a,got['id'],b,'approvals','agents-now']); self.assertEqual(lay['size'][got['id']],'wide'); self.assertEqual(lay['place'],{})
  # on an arranged page: at its right, at its left when there is no room, or under it
  for x,w,want in ((0,4,4),(8,4,4),(0,12,0),(3,6,3)):
   store.widget_layout_set('projects',dict(order=['right-now',a,b],place={a:dict(x=x,w=w,h=6)}))
   got=store.widget_save(DATA,page='projects',beside=a); lay=got['layouts']['projects']
   self.assertEqual(lay['place'][got['id']],dict(x=want,w=w,h=6)); self.assertEqual(lay['order'].index(got['id']),lay['order'].index(a)+1)
  got=store.widget_save(DATA,page='projects',beside='w_gone'); self.assertEqual([i for i in got['layouts']['projects']['order'] if not i.startswith('home-') and not i.startswith('calm-')][0],got['id'])   # the original left meanwhile: on top
  for bad in (dict(beside=a),dict(beside=a,page='projects',id=a),dict(beside=['x'],page='projects')):
   with self.assertRaises(ValueError) as e: store.widget_save(DATA,**bad)
   self.assertIn('beside is for a new widget',str(e.exception))
 def test_half_an_emoji_never_reaches_an_answer(self):
  half,mark=chr(0xd83d),chr(0xfffd); reply=lambda: json.dumps(store.widgets_get(),ensure_ascii=False).encode('utf-8')   # as the hub sends it
  a=store.widget_save(dict(DATA,title='A'*72+half+' (copy)'),page='projects')
  self.assertEqual(a['widgets'][-1]['spec']['title'],'A'*72+mark+' (copy)')
  self.assertEqual(store.widget_save(dict(kind='note',title='N',text='one '+half))['widgets'][-1]['spec']['text'],'one '+mark)
  got=store.widget_save(dict(NUM,filters=dict(words='x'+half),where=[dict(column='who',how='is',value=half+'y')]))['widgets'][-1]['spec']
  self.assertEqual((got['filters']['words'],got['where'][0]['value']),('x'+mark,mark+'y')); reply()
  for spec in (dict(kind='links',title='L',links=[dict(label='l',url='https://a.test/'+half)]),dict(kind='data',title='F',source='file',filters=dict(project='p',path='a'+half))):
   with self.assertRaises(ValueError): store.widget_save(spec)
  # one that was stored before the hub looked: it is read, deleted, brought back, and the page is reset
  with store.connect() as c: c.execute('UPDATE widget_defs SET spec=? WHERE id=?',(json.dumps(dict(DATA,title='Old '+half)),a['id']))
  reply(); self.assertIn('Old '+mark,[w['spec']['title'] for w in store.widgets_get()['widgets']])
  json.dumps(store.widget_layout_reset('projects'),ensure_ascii=False).encode('utf-8')
  token=store.widget_delete(a['id'],undo=True)['undo']; json.dumps(store.undo_restore(token),ensure_ascii=False).encode('utf-8')
  self.assertIn(a['id'],[w['id'] for w in store.widgets_get()['widgets']]); reply()

class WidgetCostTests(unittest.TestCase):
 def setUp(self):
  single(); reset_usage(); self.addCleanup(reset_usage); t=str(time.time_ns())
  self.p=store.create_project('Cost widget '+t)['id']; self.k=store.tokens_create('Cost widget '+t)['id']
 def test_the_last_days_by_project_agent_and_model(self):
  now=time.time()
  store.usage_tokens_report(self.k,[entry(project_id=self.p,agent='claude',cost=2.0),entry(project_id=self.p,agent='claude',cost=1.0,at=now-2*86400),entry(agent='codex',model='acme-9',input=500,output=0),
   entry(project_id=self.p,agent='claude',cost=9.0,at=now-20*86400)])
  got=store.usage_cost(days=7); self.assertEqual(set(got),{'days','rows','unpriced_tokens'})
  self.assertEqual(len(got['days']),7); self.assertEqual(got['days'][-1],time.strftime('%Y-%m-%d',time.gmtime(now)))
  a,b=got['rows']
  self.assertEqual((a['project'],a['agent'],a['model'],a['cost'],a['tokens'],a['per_day']),(self.p,'claude','claude-sonnet-4-6',3.0,2200,[[4,1.0,1100],[6,2.0,1100]])); self.assertTrue(a['project_name'].startswith('Cost widget'))
  self.assertEqual((b['project'],b['project_name'],b['agent'],b['model'],b['tokens'],b['cost']),('','No project','codex','acme-9',500,0)); self.assertEqual(got['unpriced_tokens'],500)
  self.assertEqual(store.usage_cost(days=30)['rows'][0]['cost'],12.0)
  self.assertIn('budgets',store.usage_cost())   # the month view is as it was
  for bad in (91,-1,1.5,True,'7'):
   with self.assertRaises(ValueError): store.usage_cost(days=bad)
 def test_very_many_rows_end_in_one_for_the_rest(self):
  store.usage_tokens_report(self.k,[entry(agent=f'a{i}',cost=float(i+1)) for i in range(6)])
  with unittest.mock.patch.object(uc,'UC_RECENT_ROWS',3): rows=store.usage_cost(days=1)['rows']
  self.assertEqual([(r['agent'],r['project_name'],r['cost']) for r in rows],[('a5','No project',6.0),('a4','No project',5.0),('','Everything else',10.0)]); self.assertEqual(rows[-1]['per_day'],[[0,10.0,4400]])
 def test_each_row_says_what_has_no_price_and_one_project_is_read_whole(self):
  store.usage_tokens_report(self.k,[entry(agent=f'a{i}',cost=float(i+10)) for i in range(4)]+[entry(project_id=self.p,agent=f'b{i}',cost=1.0) for i in range(3)]+[entry(project_id=self.p,agent='b9',model='acme-9',input=70,output=0)])
  rows={r['agent']:r['unpriced_tokens'] for r in store.usage_cost(days=1)['rows']}; self.assertEqual((rows['b9'],rows['b0'],rows['a0']),(70,0,0))
  with unittest.mock.patch.object(uc,'UC_RECENT_ROWS',3):
   self.assertEqual([r['project'] for r in store.usage_cost(days=1)['rows']],['','',''])   # the hub's cheapest rows are one: this project is not to be seen
   got=store.usage_cost(days=1,project=self.p); self.assertEqual(sum(r['cost'] for r in got['rows']),3.0); self.assertEqual({r['project'] for r in got['rows']},{self.p}); self.assertEqual(got['unpriced_tokens'],70)
   self.assertEqual((got['rows'][-1]['project_name'],got['rows'][-1]['unpriced_tokens']),('Everything else',70))
  self.assertEqual(store.usage_cost(days=1,project='gone')['rows'],[])
  for bad in (dict(project=self.p),dict(days=1,project=5),dict(days=1,project=['x'])):
   with self.assertRaises(ValueError): store.usage_cost(**bad)

class WidgetReadyPeopleTests(AdminBase):
 def setUp(self):
  super().setUp(); clean(); reset_usage(); self.addCleanup(clean); self.addCleanup(reset_usage)
 def ok(self,r): self.assertEqual(r.status_code,200,r.text); return r.json()
 def test_ready_made_widgets_and_cost_follow_what_the_viewer_may_read(self):
  ppl,_=self.make_admin('rp-'+self.t,'people'); aud,_=self.make_admin('ra-'+self.t,'auditor'); person=self.session('rm-'+self.t)
  for tok,op in ((ppl,'widgets_get'),(aud,'widgets_get'),(person,'me_widgets_get')):
   w=self.ok(self.me(tok,op)); may={s['id'] for s in w['sources']}
   self.assertEqual([r['id'] for r in w['ready']],[r['id'] for r in wg.WG_READY if r['spec']['source'] in may])
  self.assertFalse(adm.admin_may('people','usage_cost')); self.assertTrue(adm.admin_may('auditor','usage_cost'))
  cost=dict(kind='data',title='Cost',source='cost',display='bars')
  self.assertEqual(self.me(ppl,'widget_save',spec=cost).status_code,403); self.assertEqual(self.me(ppl,'usage_cost',days=7).status_code,403)
  self.ok(self.me(aud,'widget_save',spec=cost)); self.ok(self.me(aud,'usage_cost',days=7)); self.assertEqual(self.me(person,'usage_cost',days=7).status_code,400)
  self.admin('widgets_hub_set',members_build=False)   # nobody but an owner builds: nothing to start from
  self.assertEqual(self.ok(self.me(person,'me_widgets_get'))['ready'],[]); self.assertEqual(self.ok(self.me(aud,'widgets_get'))['ready'],[])
 def test_a_person_reads_only_their_own_cost_and_only_when_the_owner_shows_it(self):
  person=self.session('rc-'+self.t); user=self.person('rc-'+self.t); key=store.tokens_create('Own laptop '+self.t,user)['id']; other=store.tokens_create('Hub laptop '+self.t)['id']
  store.usage_tokens_report(key,[entry(agent='claude',cost=1.5)]); store.usage_tokens_report(other,[entry(agent='claude',cost=40.0)])
  got=self.ok(self.me(person,'me_usage',days=7)); self.assertTrue(got['shown']); self.assertEqual([r['cost'] for r in got['rows']],[1.5])
  theirs=store.create_project('Theirs '+self.t)['id']; store.usage_tokens_report(other,[entry(project_id=theirs,agent='claude',cost=7.0)])
  self.assertEqual(self.ok(self.me(person,'me_usage',days=7,project=theirs))['rows'],[])   # a project's id shows nobody else's usage
  spec=dict(kind='data',title='My cost',source='cost',display='number'); mine=self.ok(self.me(person,'me_widget_save',spec=spec,page='me'))['id']
  store.usage_cost_settings_set(people_see_own='off')
  w=self.ok(self.me(person,'me_widgets_get')); self.assertNotIn('cost',{s['id'] for s in w['sources']}); self.assertNotIn('cost-per-day',{r['id'] for r in w['ready']})
  [x]=[x for x in w['widgets'] if x['id']==mine]; self.assertFalse(x['usable']); self.assertIn('does not show people their own usage',x['why'])
  self.assertEqual(self.me(person,'me_widget_save',spec=spec).status_code,403); self.assertFalse(self.ok(self.me(person,'me_usage',days=7))['shown'])
 def test_a_shared_widget_is_copied_by_those_who_may_read_it(self):
  person=self.session('rd-'+self.t)
  a=self.admin('widget_save',spec=dict(DATA,title='Shared one'))['id']; b=self.admin('widget_save',spec=dict(kind='data',title='Agents',source='agents'))['id']
  for i in (a,b): self.admin('widget_share',id=i,shared=True)
  self.ok(self.me(person,'me_widget_layout_set',page='me',layout=dict(order=['me-approvals',a,'me-usage'])))
  got=self.ok(self.me(person,'me_widget_save',spec=dict(DATA,title='Shared one (copy)'),page='me',beside=a))
  self.assertEqual(got['layouts']['me']['order'],['me-approvals',a,got['id'],'me-usage']); self.assertTrue({w['id']:w for w in got['widgets']}[got['id']]['mine'])
  self.assertEqual(self.me(person,'me_widget_save',spec=dict(kind='data',title='Agents (copy)',source='agents'),page='me',beside=b).status_code,403)

class WidgetOpenPageTests(unittest.TestCase):
 def test_both_pages_load_the_script_and_it_keeps_to_text(self):
  for page in ('static/index.html','static/me.html'):
   src=read(page); at=[src.index('static/js/'+n) for n in ('widgets-arrange.js','widgets-open.js','widgets.js')]; self.assertEqual(at,sorted(at),page); self.assertEqual(src.count('static/js/widgets-open.js'),1)
  src=read('static/js/widgets-open.js')
  for bad in ('innerHTML','outerHTML','insertAdjacentHTML','document.write','eval(','new Function'): self.assertNotIn(bad,src)
  css=read('static/style.css')
  for part in ('.widget-go','.widget-limit','.widget-hit','.widget-ready'): self.assertIn(part,css)
 def test_a_ready_made_condition_names_what_the_page_writes_in_that_column(self):
  src=read('static/js/widgets.js')   # a word changed in the reader alone would leave a ready-made widget empty for ever
  for r in wg.WG_READY:
   for w in r['spec'].get('where',()): self.assertIn("'"+w['value']+"'",src,r['id'])
 @unittest.skipUnless(shutil.which('node'),'node is not installed')
 def test_the_page_script_works_in_node(self):
  r=subprocess.run([shutil.which('node'),str(ROOT/'portal_tests'/'widgets_open_test.js')],capture_output=True,text=True,timeout=60)
  self.assertEqual(r.returncode,0,r.stdout+r.stderr)
