"""Widgets (hub 1.92.0, hubstore/widgets.py, static/js/widgets.js): a section of panels at the top of Projects, Status and a person's own page,
which each person arranges for themselves (order, size, taking a built-in panel off), and widgets they build (live data from a read the hub
already offers, links, a note). On a one-person hub the hub's own account does both. On a hub for more than one person everyone arranges their
own pages and builds on what they may read; the owners also share widgets, set the layout people start with (everyone or a group), lock
widgets on and choose what people build on. portal_tests/widgets_test.js runs the page script under node against a stand-in page.
1.97.0: a data widget keeps only the rows where a column's value matches (up to three conditions), draws a chart (bars or a line by day, bars
across or a donut by a column), and Right now's four tiles come off one by one (layout hidden), as long as one stays."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, re, shutil, subprocess, unittest, unittest.mock
from pathlib import Path
import store
from hubstore import widgets as wg, admins as adm
from hub_tests.admins_cases import AdminBase
from hub_tests.teamwork_users_cases import single
__all__=['WidgetSingleTests','WidgetMultiTests','WidgetPageTests']
ROOT=Path(__file__).resolve().parents[1]
def read(name): return (ROOT/name).read_text(encoding='utf-8')
def clean():
 with store.connect() as c:
  for t in ('widget_defs','widget_layouts','widget_settings'): c.execute(f'DELETE FROM {t}')
START=[i for i,_,_,on,_ in wg.WG_HOME['projects'] if on]; ALL=[i for i,*_ in wg.WG_DEFAULTS['projects']]+[i for i,*_ in wg.WG_HOME['projects']]; REST=[i for i in ALL if i not in START]
DATA=dict(kind='data',title='My projects',source='projects',filters={'words':'hub'},display='list')

class WidgetSingleTests(unittest.TestCase):
 def setUp(self): single(); clean(); self.addCleanup(clean)
 def test_the_built_in_layout_and_what_a_one_person_hub_offers(self):
  w=store.widgets_get()
  self.assertEqual(w['mode'],'single'); self.assertEqual([p['id'] for p in w['pages']],['projects','status','project'])
  self.assertEqual(w['layouts']['projects'],dict(order=START,size={},removed=REST,hidden={},place={},v=2,came='built-in'))
  self.assertEqual(w['layouts']['status']['order'],['checks'])
  self.assertEqual(w['may'],dict(build=True,hub=False,share=False)); self.assertNotIn('settings',w)
  self.assertEqual({s['id'] for s in w['sources']},set(wg.WG_SOURCES))   # the hub's own account reads everything
  self.assertEqual(w['widgets'],[])
 def test_a_widget_is_checked_before_it_is_kept(self):
  bad=[(dict(DATA,colour='red'),'Unknown widget setting colour'),(dict(DATA,title=' '),'needs a title'),(dict(DATA,source='passwords'),'Choose what the widget shows'),
       (dict(DATA,filters={'project':'x'}),'takes no project filter'),(dict(kind='data',title='M',source='memories'),'needs a words to look for'),
       (dict(DATA,display='bars'),'shows as list, number, table'),(dict(DATA,refresh=10),'every 30 seconds'),(dict(DATA,rows=50),'from 1 to 20'),
       (dict(kind='data',title='F',source='file',filters={'project':'p','path':'../etc/passwd'}),"project's own path"),
       (dict(kind='data',title='F',source='file',filters={'project':'p','path':'/etc/passwd'}),"project's own path"),
       (dict(kind='links',title='L',links=[{'label':'x','url':'http://example.com'}]),'https://'),
       (dict(kind='links',title='L',links=[{'label':'x','url':'javascript:alert(1)'}]),'https://'),
       (dict(kind='links',title='L',links=[{'label':'x','url':'https://user@evil.example'}]),'https://'),
       (dict(kind='links',title='L',links=[]),'1 to 20 links'),(dict(kind='note',title='N',text='a\x00b'),'plain text'),
       (dict(kind='note',title='N',text='x'*4001),'up to 4000'),(dict(kind='chart',title='C'),'kind must be')]
  for spec,why in bad:
   with self.assertRaises(ValueError,msg=spec) as e: store.widget_save(spec)
   self.assertIn(why,str(e.exception),spec)
  kept=store.widget_save(dict(kind='links',title='Docs',links=[{'label':'','url':' https://example.com/a '}]))
  [w]=kept['widgets']; self.assertEqual(w['spec']['links'],[{'label':'example.com','url':'https://example.com/a'}])
  self.assertEqual(w['spec']['size'],'small')
 def test_a_new_widget_goes_on_top_of_its_page_and_the_layout_is_yours(self):
  got=store.widget_save(DATA,page='projects')
  self.assertTrue(got['id'].startswith('w_'))
  self.assertEqual(got['layouts']['projects']['order'],[got['id'],*START])
  self.assertEqual(got['layouts']['projects']['came'],'yours'); self.assertEqual(got['layouts']['status']['order'],['checks'])
  [w]=got['widgets']; self.assertTrue(w['mine'] and w['usable']); self.assertEqual(w['spec']['filters'],{'words':'hub'})
  changed=store.widget_save(dict(DATA,title='Hub projects',size='wide'),id=got['id'])
  self.assertEqual(changed['widgets'][0]['spec']['title'],'Hub projects')
 def test_take_a_built_in_panel_off_resize_reorder_and_reset(self):
  got=store.widget_layout_set('projects',dict(v=2,order=['agents-now','right-now'],size={'agents-now':'small'},removed=['approvals']))
  self.assertEqual(got['layouts']['projects'],dict(order=['agents-now','right-now'],size={'agents-now':'small'},removed=[i for i in ALL if i not in ('agents-now','right-now')],hidden={},place={},v=2,came='yours'))
  # 1.285.0: what is on Home is exactly what they put on it; the rest waits in the picker, and a tab from before the update is told to refresh
  got=store.widget_layout_set('projects',dict(v=2,order=['agents-now']))
  self.assertEqual(got['layouts']['projects']['order'],['agents-now']); self.assertEqual(got['layouts']['projects']['removed'],[i for i in ALL if i!='agents-now'])
  self.assertEqual(store.widget_layout_set('projects',dict(v=2,order=[]))['layouts']['projects']['order'],[])
  with self.assertRaises(ValueError) as e: store.widget_layout_set('projects',dict(order=['agents-now']))
  self.assertIn('refresh this page',str(e.exception))
  for bad,why in ((dict(order=['nope']),'no widget nope'),(dict(order=[],size={'x':'huge'}),'no widget x'),(dict(order=['checks']),'no widget checks'),(dict(colour=1),'Unknown layout')):
   with self.assertRaises(ValueError) as e: store.widget_layout_set('projects',dict(bad,v=2))
   self.assertIn(why,str(e.exception))
  with self.assertRaises(ValueError): store.widget_layout_set('me',dict(order=[]))   # a person's own page is not arranged from the portal
  got=store.widget_layout_reset('projects'); self.assertEqual(got['layouts']['projects']['came'],'built-in')
 def test_an_arranged_page_keeps_every_place(self):
  place={'right-now':dict(x=0,w=8,h=0),'approvals':dict(x=8,w=4,h=6),'home-queue':dict(x=0,w=12,h=0)}
  got=store.widget_layout_set('projects',dict(v=2,order=['right-now','approvals','home-queue','agents-now'],place=place,removed=['home-totals']))['layouts']['projects']
  self.assertEqual(got['place'],place); self.assertEqual(got['size'],{'right-now':'wide','approvals':'small','home-queue':'wide'})   # what an older hub reads
  self.assertEqual(got['order'],['right-now','approvals','home-queue','agents-now']); self.assertIn('home-totals',got['removed'])
  # a new widget goes on top, one that is deleted takes its place along, and Undo brings both back
  new=store.widget_save(DATA,page='projects'); wid=new['id']; self.assertEqual(new['layouts']['projects']['place'],place)
  lay=new['layouts']['projects']; self.assertEqual(lay['order'][0],wid)
  store.widget_layout_set('projects',dict(v=2,order=lay['order'],removed=lay['removed'],place=dict(place,**{wid:dict(x=3,w=5,h=9)})))
  gone=store.widget_delete(wid,undo=True); self.assertEqual(gone['layouts']['projects']['place'],place)
  store.undo_restore(gone['undo']); self.assertEqual(store.widgets_get()['layouts']['projects']['place'][wid],dict(x=3,w=5,h=9))
  for bad in (dict(x=10,w=4,h=0),dict(x=0,w=2,h=0),dict(x=0,w=12,h=1),dict(x=0,w=12,h=31),dict(x=-1,w=6,h=0),dict(x=0,w=6.5,h=0),dict(x=0,w=True,h=0),dict(x=0,w=6,h=0,y=4),'wide'):
   with self.assertRaises(ValueError,msg=bad) as e: store.widget_layout_set('projects',dict(v=2,order=['approvals'],place={'approvals':bad}))
   self.assertIn('A place is x',str(e.exception))
  with self.assertRaises(ValueError): store.widget_layout_set('projects',dict(v=2,order=[],place={'nope':dict(x=0,w=6,h=0)}))
  got=store.widget_layout_set('projects',dict(v=2,order=['home-queue','approvals'],place={}))['layouts']['projects']
  self.assertEqual((got['order'],got['place']),(['home-queue','approvals'],{}))
  # and a damaged or newer layout in the database never breaks the page
  with store.connect() as c: c.execute("UPDATE widget_layouts SET layout=? WHERE page='projects'",(json.dumps(dict(order=['approvals'],place={'approvals':{'x':99},'right-now':dict(x=0,w=6,h=0),'later':{}})),))
  self.assertEqual(store.widgets_get()['layouts']['projects']['place'],{})
 def test_a_filter_by_a_column_and_a_chart_are_checked(self):
  AUD=dict(kind='data',title='Failed calls',source='audit',display='table')
  kept=store.widget_save(dict(AUD,where=[{'column':'outcome','value':'  Fail '}]))['widgets'][0]['spec']
  self.assertEqual(kept['where'],[{'column':'outcome','how':'has','value':'Fail'}])   # contains, by default; spaces trimmed
  self.assertNotIn('chart',kept)
  pie=store.widget_save(dict(AUD,display='chart'))['widgets'][-1]['spec']
  self.assertEqual((pie['chart'],pie['by']),('bars','outcome'))   # a chart counts by the source's own column at first
  line=store.widget_save(dict(AUD,display='chart',chart='line'))['widgets'][-1]['spec']
  self.assertEqual(line['by'],'day')
  ring=store.widget_save(dict(AUD,display='chart',chart='donut',by='who',where=[{'column':'outcome','how':'not','value':'ok'},{'column':'who','how':'lacks','value':'bot'}]))['widgets'][-1]['spec']
  self.assertEqual((ring['chart'],ring['by'],len(ring['where'])),('donut','who',2))
  self.assertEqual(store.widget_save(dict(kind='data',title='M',source='memories',filters={'words':'x'},display='table',where=[{'column':'where','how':'is','value':'hub-wide'}]))['widgets'][-1]['spec']['where'][0]['column'],'where')
  bad=[(dict(AUD,where=[{'column':'nope','value':'x'}]),'Audit trail has no column nope'),
       (dict(AUD,where=[{'column':'outcome','value':'a'}]*4),'up to 3 conditions'),
       (dict(AUD,where=[{'column':'outcome','how':'like','value':'a'}]),'how is has'),
       (dict(AUD,where=[{'column':'outcome','value':'  '}]),'needs a value to look for'),
       (dict(AUD,where=[{'column':'outcome','value':'x'*121}]),'longer than 120'),
       (dict(AUD,where=[{'column':'outcome','value':'a','or':'b'}]),'a column, how and a value'),
       (dict(AUD,where={'outcome':'failed'}),'up to 3 conditions'),
       (dict(kind='data',title='S',source='state',filters={'project':'p'},where=[{'column':'x','value':'a'}]),'has no columns to keep rows by'),
       (dict(AUD,display='chart',chart='pie'),'bars, line or donut'),
       (dict(AUD,display='chart',chart='line',by='outcome'),'A line chart counts by day'),
       (dict(AUD,display='chart',chart='donut',by='day'),'A donut counts by a column'),
       (dict(AUD,display='chart',by='when'),'counts by call, outcome, who, day'),
       (dict(kind='data',title='C',source='computers',display='chart',chart='line'),'counts by computer, now'),
       (dict(DATA,display='chart'),'shows as list, number, table')]
  for spec,why in bad:
   with self.assertRaises(ValueError,msg=spec) as e: store.widget_save(spec)
   self.assertIn(why,str(e.exception),spec)
 def test_the_answer_says_columns_charts_and_parts(self):
  w=store.widgets_get()
  self.assertEqual((w['charts'],w['hows']),(['bars','line','donut'],['has','is','not','lacks'])); self.assertIn('chart',w['displays'])
  self.assertEqual([p['id'] for p in w['parts']['right-now']],['saves','computers','waiting','latest'])
  parts={d['id']:[p['id'] for p in d['parts']] for d in w['defaults']['projects']}
  self.assertEqual(parts,{'right-now':['saves','computers','waiting','latest'],'approvals':[],'agents-now':[]})
  src={x['id']:x for x in w['sources']}
  self.assertEqual([c['id'] for c in src['audit']['columns']],['call','outcome','who','when']); self.assertEqual((src['audit']['by'],src['audit']['days']),('outcome',True))
  for k,x in src.items():   # every source a chart or a table draws says its columns, and a chart counts by one of them or by day
   if 'table' in x['displays'] or 'chart' in x['displays']: self.assertTrue(x['columns'],k)
   if 'chart' in x['displays']: self.assertIn(x['by'],[c['id'] for c in x['columns'] if c['id']!='when']+(['day'] if x['days'] else []),k)
 def before(self,**lay):   # a Home saved by a hub from before 1.285.0
  store.widget_layout_reset('projects')
  with store.connect() as c: c.execute('INSERT INTO widget_layouts(person,page,layout,updated) VALUES(?,?,?,?)',('','projects',json.dumps(lay),1.0))
  return store.widgets_get()['layouts']['projects']
 def test_a_home_from_before_starts_small_and_is_offered_back(self):   # 1.285.0
  mine=store.widget_save(DATA)['id']; old=dict(x=6,w=6,h=9)
  got=self.before(order=['right-now',mine,'home-queue','approvals','calm-continue'],removed=['home-totals','agents-now'],size={mine:'small'},place={mine:old,'home-queue':dict(x=0,w=12,h=0),'approvals':dict(x=0,w=6,h=5)},hidden={'right-now':['latest']})
  self.assertEqual(got['order'],START+[mine]); self.assertEqual(got['place'],{mine:old}); self.assertEqual(got['v'],2)
  back=got['earlier']; self.assertEqual(back['order'],['right-now',mine,'home-queue','approvals']); self.assertEqual(back['place'][mine],old); self.assertEqual(back['hidden'],{'right-now':['latest']}); self.assertIn('home-totals',back['removed'])
  # any change keeps the offer; a widget deleted meanwhile leaves it; taking it or turning it down ends it
  got=store.widget_layout_set('projects',dict(v=2,order=START[:2]+[mine]))['layouts']['projects']; self.assertEqual(got['earlier']['order'],back['order'])
  got=store.widget_save(DATA,page='projects')['layouts']['projects']; self.assertEqual(got['earlier']['order'],back['order'])
  store.widget_delete(mine); back=store.widgets_get()['layouts']['projects']['earlier']; self.assertEqual(back['order'],['right-now','home-queue','approvals'])
  got=store.widget_layout_set('projects',dict(v=2,forget_earlier=True,**{k:back[k] for k in ('order','size','place','hidden')}))['layouts']['projects']
  self.assertNotIn('earlier',got); self.assertEqual(got['order'],back['order']); self.assertEqual(got['hidden'],{'right-now':['latest']})
  # one nobody arranged was the Home with every panel; and one that comes out the same has nothing to offer
  got=self.before(order=['approvals','right-now'],removed=['agents-now']); self.assertEqual(got['order'],START); self.assertEqual(got['earlier']['order'],[*wg.WG_HOME_CLASSIC,'approvals','right-now'])
  got=self.before(order=[*START],removed=[i for i in ALL if i not in START],place={i:dict(x=0,w=6,h=0) for i in START}); self.assertEqual(got['order'],START); self.assertNotIn('earlier',got)
  self.assertNotIn('earlier',store.widget_layout_reset('projects')['layouts']['projects'])
 def test_right_nows_tiles_come_off_one_by_one(self):
  got=store.widget_layout_set('projects',dict(v=2,order=['right-now','approvals','agents-now'],hidden={'right-now':['waiting','saves']}))
  self.assertEqual(got['layouts']['projects']['hidden'],{'right-now':['saves','waiting']})   # in the panel's own order
  self.assertEqual(got['layouts']['projects']['order'],['right-now','approvals','agents-now'])
  self.assertEqual(store.widgets_get()['layouts']['projects']['hidden'],{'right-now':['saves','waiting']})   # kept
  self.assertEqual(store.widget_layout_set('projects',dict(v=2,order=['right-now'],hidden={'right-now':[]}))['layouts']['projects']['hidden'],{})
  for page,hid,why in (('projects',{'right-now':['saves','computers','waiting','latest']},'Keep at least one part of Right now'),
                       ('projects',{'right-now':['clock']},'Right now has no such parts to take off on Home'),
                       ('projects',{'approvals':['x']},'approvals has no parts to take off'),
                       ('projects',['saves'],'hidden must be an object'),
                       ('status',{'right-now':['saves']},'Right now has no such parts to take off on Status')):
   with self.assertRaises(ValueError,msg=hid) as e: store.widget_layout_set(page,dict(v=2,order=[],hidden=hid))
   self.assertIn(why,str(e.exception))
  # a layout kept before (or by hand) that hides them all shows them all rather than an empty panel
  with store.connect() as c: c.execute("UPDATE widget_layouts SET layout=? WHERE page='projects'",(json.dumps(dict(order=['right-now'],hidden={'right-now':['saves','computers','waiting','latest'],'x':1})),))
  self.assertEqual(store.widgets_get()['layouts']['projects']['hidden'],{})
  store.widget_layout_set('projects',dict(v=2,order=['right-now'],hidden={'right-now':['latest']}))
  self.assertEqual(store.widget_layout_reset('projects')['layouts']['projects']['hidden'],{})
 def test_a_panel_taken_off_stays_off_when_a_later_version_adds_one(self):
  store.widget_layout_set('projects',dict(v=2,order=['right-now','agents-now'])); store.widget_layout_set('status',dict(order=[],removed=['checks']))
  more={k:v+(('new-one','New one','A panel from a later version'),) for k,v in wg.WG_DEFAULTS.items()}
  with unittest.mock.patch.object(wg,'WG_DEFAULTS',more):
   w=store.widgets_get(); lay=w['layouts']['status']; home=w['layouts']['projects']
  self.assertEqual(lay['order'],['new-one']); self.assertEqual(lay['removed'],['checks'])
  self.assertEqual(home['order'],['right-now','agents-now']); self.assertIn('new-one',home['removed'])   # 1.285.0: Home offers it in the picker
 def test_delete_and_the_limit(self):
  a=store.widget_save(DATA,page='status')['id']
  got=store.widget_delete(a); self.assertTrue(got['deleted']); self.assertEqual(got['layouts']['status']['order'],['checks']); self.assertEqual(got['widgets'],[])
  with self.assertRaises(ValueError): store.widget_delete(a)
  with unittest.mock.patch.object(wg,'WG_PER_PERSON',2):
   store.widget_save(DATA); store.widget_save(DATA)
   with self.assertRaises(ValueError) as e: store.widget_save(DATA)
   self.assertIn('up to 2 widgets',str(e.exception))
 def test_sharing_and_settings_for_others_are_for_a_hub_for_more_than_one_person(self):
  a=store.widget_save(DATA)['id']
  with self.assertRaises(ValueError) as e: store.widget_share(a,True)
  self.assertIn('more than one person',str(e.exception))
  with self.assertRaises(ValueError): store.widgets_hub_set(members_build=False)
 def test_a_widget_says_why_when_its_source_is_gone(self):
  a=store.widget_save(DATA)['id']
  with store.connect() as c: c.execute('UPDATE widget_defs SET spec=? WHERE id=?',(json.dumps(dict(DATA,source='retired')),a))
  [w]=store.widgets_get()['widgets']; self.assertFalse(w['usable']); self.assertIn('no longer offers',w['why'])

class WidgetMultiTests(AdminBase):
 def setUp(self): super().setUp(); clean(); self.addCleanup(clean)
 def ok(self,r): self.assertEqual(r.status_code,200,r.text); return r.json()
 def test_people_arrange_their_own_page_and_build_on_what_is_offered_there(self):
  a=self.session('wa-'+self.t); b=self.session('wb-'+self.t)
  self.assertEqual(self.me(a,'widgets_get').status_code,400)   # the portal's operations are not a person's
  w=self.ok(self.me(a,'me_widgets_get'))
  self.assertEqual([p['id'] for p in w['pages']],['me']); self.assertEqual(w['surface'],'me')
  self.assertEqual(w['layouts']['me']['order'],['me-usage','me-approvals'])
  offered={s['id'] for s in w['sources']}
  self.assertEqual(offered,{k for k,v in wg.WG_SOURCES.items() if v['me_op']}); self.assertNotIn('agents',offered); self.assertNotIn('audit',offered)
  r=self.me(a,'me_widget_save',spec=dict(kind='data',title='Agents',source='agents')); self.assertEqual(r.status_code,403); self.assertIn('portal',r.json()['error'])
  mine=self.ok(self.me(a,'me_widget_save',spec=DATA,page='me'))
  self.assertEqual(mine['layouts']['me']['order'][0],mine['id'])
  self.assertEqual(self.ok(self.me(b,'me_widgets_get'))['widgets'],[])   # someone else's widget is theirs alone
  r=self.me(b,'me_widget_delete',id=mine['id']); self.assertEqual(r.status_code,403)
  r=self.me(b,'me_widget_layout_set',page='me',layout=dict(order=[mine['id']])); self.assertEqual(r.status_code,400)
  self.ok(self.me(a,'me_widget_layout_set',page='me',layout=dict(order=['me-approvals'],removed=['me-usage'])))
  self.assertEqual(self.ok(self.me(a,'me_widgets_get'))['layouts']['me']['removed'],['me-usage'])
  self.assertEqual(self.ok(self.me(b,'me_widgets_get'))['layouts']['me']['removed'],[])
 def test_admins_build_in_the_portal_on_what_their_role_reads_and_only_owners_set_things_for_others(self):
  ppl,_=self.make_admin('wp-'+self.t,'people'); sec,_=self.make_admin('ws-'+self.t,'security'); own,_=self.make_admin('wo-'+self.t,'owner')
  for tok,role in ((ppl,'people'),(sec,'security')):
   w=self.ok(self.me(tok,'widgets_get'))
   self.assertEqual({s['id'] for s in w['sources']},{k for k,v in wg.WG_SOURCES.items() if v['any_key'] or adm.admin_may(role,v['op'])},role)
   self.assertFalse(w['may']['hub']); self.assertNotIn('settings',w)
   mine=self.ok(self.me(tok,'widget_save',spec=DATA))
   self.assertEqual(self.me(tok,'widget_share',id=mine['id'],shared=True).status_code,403)
   self.assertEqual(self.me(tok,'widgets_hub_set',members_build=False).status_code,403)
  self.assertIn('audit',{s['id'] for s in self.ok(self.me(sec,'widgets_get'))['sources']})
  if not adm.admin_may('people','audit_trail_list'):
   r=self.me(ppl,'widget_save',spec=dict(kind='data',title='Audit',source='audit')); self.assertEqual(r.status_code,403); self.assertIn('admin role',r.json()['error'])
  w=self.ok(self.me(own,'widgets_get')); self.assertTrue(w['may']['hub']); self.assertIn('settings',w)
  self.ok(self.me(own,'widgets_hub_set',members_build=True))
 def test_owners_share_set_start_layouts_lock_and_choose_what_people_build_on(self):
  person=self.session('wm-'+self.t); user=self.person('wm-'+self.t); other=self.session('wn-'+self.t)
  hub=self.admin('widget_save',spec=dict(kind='data',title='Agents now',source='agents'))['id']
  note=self.admin('widget_save',spec=dict(kind='note',title='Read me',text='Deploys go out on Tuesdays.'))['id']
  self.admin('widget_share',id=hub,shared=True); self.admin('widget_share',id=note,shared=True)
  seen={w['id']:w for w in self.ok(self.me(person,'me_widgets_get'))['widgets']}
  self.assertEqual(set(seen),{hub,note}); self.assertFalse(seen[hub]['usable']); self.assertIn('portal',seen[hub]['why']); self.assertTrue(seen[note]['usable'])
  self.assertEqual(seen[note]['by'],'the hub account'); self.assertFalse(seen[note]['mine'])
  r=self.me(person,'me_widget_save',spec=dict(kind='note',title='x',text='y'),id=note); self.assertEqual(r.status_code,403)   # only its maker changes it
  # the layout everyone starts with on their own page, then one for a group; someone's own layout wins
  got=self.admin('widgets_hub_set',page='me',layout=dict(order=[note,'me-approvals'],removed=['me-usage']))
  self.assertEqual(got['left_out'],[])
  lay=self.ok(self.me(person,'me_widgets_get'))['layouts']['me']
  self.assertEqual((lay['order'],lay['removed'],lay['came']),([note,'me-approvals'],['me-usage'],'everyone'))
  g=store.group_add('Widget group '+self.t)['id']; store.group_member_set(g,user,True)
  self.admin('widgets_hub_set',page='me',group=g,layout=dict(order=['me-usage'],removed=['me-approvals']))
  self.assertEqual(self.ok(self.me(person,'me_widgets_get'))['layouts']['me']['came'],'group')
  self.assertEqual(self.ok(self.me(other,'me_widgets_get'))['layouts']['me']['came'],'everyone')
  self.ok(self.me(person,'me_widget_layout_set',page='me',layout=dict(order=['me-usage','me-approvals'])))
  self.assertEqual(self.ok(self.me(person,'me_widgets_get'))['layouts']['me']['came'],'yours')
  # only built-in and shared widgets go in a start layout: the rest are left out and said
  mine=self.admin('widget_save',spec=DATA)['id']
  got=self.admin('widgets_hub_set',page='projects',layout=dict(order=[mine,'agents-now']))
  self.assertEqual(got['left_out'],[mine]); self.assertEqual(got['settings']['default_layouts']['projects']['order'],['agents-now'])
  # Right now's tiles in the layout people start with (1.97.0): kept, and every part at once is refused
  got=self.admin('widgets_hub_set',page='projects',layout=dict(order=['right-now','agents-now'],hidden={'right-now':['latest']}))
  self.assertEqual(got['settings']['default_layouts']['projects']['hidden'],{'right-now':['latest']})
  with self.assertRaises(AssertionError): self.admin('widgets_hub_set',page='projects',layout=dict(order=['right-now'],hidden={'right-now':['saves','computers','waiting','latest']}))
  # a lock keeps a widget on everyone's page; owners are never held by it
  self.admin('widgets_hub_set',locked=['me-approvals'])
  r=self.me(other,'me_widget_layout_set',page='me',layout=dict(order=['me-usage'],removed=['me-approvals'])); self.assertEqual(r.status_code,400); self.assertIn('locked',r.json()['error'])
  self.assertIn('me-approvals',self.ok(self.me(person,'me_widgets_get'))['layouts']['me']['order'])
  with self.assertRaises(AssertionError): self.admin('widgets_hub_set',locked=[mine])   # neither built in nor shared
  self.admin('widget_layout_set',page='projects',layout=dict(v=2,order=[],removed=['approvals','agents-now','right-now']))   # the hub account is an owner
  # what people build on, and whether they build at all
  self.admin('widgets_hub_set',member_sources=['projects'])
  self.assertEqual([s['id'] for s in self.ok(self.me(person,'me_widgets_get'))['sources']],['projects'])
  r=self.me(person,'me_widget_save',spec=dict(kind='data',title='M',source='memories',filters={'words':'x'})); self.assertEqual(r.status_code,403)
  self.admin('widgets_hub_set',members_build=False)
  r=self.me(person,'me_widget_save',spec=DATA); self.assertEqual(r.status_code,403); self.assertIn('turned off',r.json()['error'])
  self.assertFalse(self.ok(self.me(person,'me_widgets_get'))['may']['build'])
  self.admin('widget_save',spec=DATA)   # owners still build
  self.admin('widgets_hub_set',members_build=True,member_sources='all')
  # stop sharing: it leaves everyone's start layouts and locks
  self.admin('widgets_hub_set',locked=['me-approvals',note])
  s=self.admin('widget_share',id=note,shared=False)['settings']
  self.assertNotIn(note,s['locked']); self.assertNotIn(note,s['default_layouts']['me']['order'])
  self.assertNotIn(note,{w['id'] for w in self.ok(self.me(person,'me_widgets_get'))['widgets']})
 def test_a_persons_widgets_go_with_their_data(self):
  person=self.session('wx-'+self.t); user=self.person('wx-'+self.t)
  self.ok(self.me(person,'me_widget_save',spec=dict(kind='note',title='Mine',text='hello'),page='me'))
  ex=json.loads(store.person_export(user)['content'])
  text=json.dumps(ex)
  self.assertIn('Mine',text); self.assertIn('widget_layouts',text)

class WidgetPageTests(unittest.TestCase):
 def test_both_pages_load_the_script_before_the_panels_it_places(self):
  index=read('static/index.html')
  self.assertEqual(index.count('<script src="static/js/widgets.js" defer></script>'),1)
  order=[index.index('static/js/'+s) for s in ('helpers.js','widgets.js','agents-now.js','approvals-widget.js')]+[index.index('static/js/look.js')]
  self.assertEqual(order,sorted(order))
  me=read('static/me.html'); self.assertLess(me.index('static/js/me.js'),me.index('static/js/widgets.js'))
 def test_the_old_panels_place_themselves_and_skip_reads_while_off(self):
  for name,ids in (('static/js/agents-now.js',("place('agents-now'","off('agents-now')")),('static/js/approvals-widget.js',("place('approvals'","off('approvals')")),
                   ('static/ui/glance.js',("place('right-now'","off('right-now')")),('static/ui/checks.js',("place('checks'","off('checks')"))):
   src=read(name)
   for part in ids: self.assertIn(part,src,name)
  src=read('static/js/approvals-widget.js')
  self.assertLess(src.index("portalMay('approvals_inbox',w)"),src.index("api('approvals_inbox')"))
  glance=read('static/ui/glance.js')   # 1.97.0: Right now asks which tiles are off and reads nothing for them
  for part in ("hidden('right-now')","W().watch(","off.has('computers') ? Promise.resolve([])","off.has('waiting') ? Promise.resolve({})","is-partial"): self.assertIn(part,glance)
  self.assertIn('.glance-grid.is-partial{',read('static/ui/ui.css'))
 def test_the_script_keeps_to_text_and_its_one_global(self):
  src=read('static/js/widgets.js')
  for bad in ('innerHTML','outerHTML','insertAdjacentHTML','document.write','eval(','new Function'): self.assertNotIn(bad,src)
  self.assertIn("rel='noopener noreferrer'",src); self.assertIn('window.AIHubWidgets=',src)
  self.assertTrue(src.lstrip().startswith('/*')); self.assertIn('(function(){',src)
  css=read('static/style.css')
  for part in ('.widgets-grid{','.widget-slot{display:contents}','.widget-slot[data-widget-off]{display:none!important}','.widget-card','.widget-hbar-fill{','.widget-donut-part.wc-0{','.widget-line-stroke{','.widget-where-row{','.widget-part[aria-pressed=false]{'): self.assertIn(part,css)
 def test_the_operations_are_wired(self):
  from hubweb.operations import ADMIN, UNAUDITED
  from hubweb.sso_ops import PERSON, PERSON_READS
  from hubstore.access import READ_OPS
  for op in ('widgets_get','widget_save','widget_delete','widget_layout_set','widget_layout_reset','widget_share','widgets_hub_set'):
   self.assertIn(op,ADMIN); self.assertIn(op,adm.ADMIN_ACTOR_OPS)
  for op in ('widgets_get','widget_layout_set','widget_layout_reset'): self.assertIn(op,UNAUDITED)
  for op in ('me_widgets_get','me_widget_save','me_widget_delete','me_widget_layout_set','me_widget_layout_reset'): self.assertIn(op,PERSON)
  for op in ('me_widgets_get','me_widget_layout_set','me_widget_layout_reset'): self.assertIn(op,PERSON_READS); self.assertIn(op,READ_OPS)
  for role in ('auditor','people','security'):
   self.assertFalse(adm.admin_may(role,'widget_share')); self.assertFalse(adm.admin_may(role,'widgets_hub_set'))
 def test_arranging_is_on_both_pages_and_every_part_of_home_is_known(self):   # 1.236.0
  for page in ('static/index.html','static/me.html'):
   src=read(page); at=[src.index('static/js/'+n) for n in ('widget-grid.js','widgets-arrange.js','widgets.js')]; self.assertEqual(at,sorted(at),page)
  home=read('static/js/home.js'); needs=re.search(r'const HOME_NEEDS=\{(.*?)\};',home,re.S)[1]; ids={i for i,*_ in wg.WG_HOME['projects']}
  self.assertEqual(set(re.findall(r"'([a-z]+-[a-z]+)':",needs)),ids)   # 1.285.0: each says what it reads, and is drawn by one of the two scripts
  drawn=home[home.index('const HOME_DRAW='):]+read('static/js/home-calm.js')+read('static/js/quick-notes.js'); self.assertEqual({i for i in ids if f"'{i}'(" not in drawn},set())
  self.assertEqual(re.findall(r"'([a-z-]+)'",re.search(r'const HOME_START=\[(.*?)\]',home)[1]),[i for i,_,_,start,_ in wg.WG_HOME['projects'] if start])
  css=read('static/style.css')
  for part in ('.widgets-grid.is-free{','.widget-handle.at-se{','.widget-grip{','touch-action:none','.widgets-arrange-bar{'): self.assertIn(part,css)
  for name in ('widget-grid','widgets-arrange'):
   for bad in ('innerHTML','outerHTML','insertAdjacentHTML','document.write','eval(','new Function'): self.assertNotIn(bad,read(f'static/js/{name}.js'))
 def test_the_page_scripts_work_in_node(self):
  node=shutil.which('node')
  if not node: self.skipTest('node is not installed')
  for test,script in (('widgets_test.js','widgets.js'),('widget_grid_test.js','widget-grid.js'),('widgets_arrange_test.js','widgets-arrange.js'),('file_explorer_test.js','file-explorer.js')):
   r=subprocess.run([node,str(ROOT/'portal_tests'/test),str(ROOT/'static'/'js'/script)],capture_output=True,text=True,timeout=60)
   self.assertEqual(r.returncode,0,test+'\n'+r.stdout+r.stderr)
