"""Pages of widgets people make, and the widgets on a project's Overview (hub 1.244.0; hubstore/widget_pages.py, static/js/widget-pages.js,
docs/widgets.md): ready-made ones, names, copies, tabs, sharing on a hub for more than one person, and removing with Undo."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, shutil, subprocess, unittest
from pathlib import Path
import store
from hubstore import widgets as wg, widget_pages as wp, undo as un
from hub_tests.admins_cases import AdminBase
from hub_tests.teamwork_users_cases import single
from hub_tests.widget_cases import clean as _clean, read, DATA
__all__=['WidgetPagesTests','WidgetPagesPeopleTests','WidgetPagesPageTests']
ROOT=Path(__file__).resolve().parents[1]
NOTE=dict(kind='note',title='Read me',text='Deploys go out on Tuesdays.')
def clean():
 _clean()
 with store.connect() as c:
  for t in ('widget_pages','widget_page_tabs'): c.execute(f'DELETE FROM {t}')
  c.execute("DELETE FROM undo_bin WHERE kind='widget_page'")
def count():
 with store.connect() as c: return c.execute('SELECT COUNT(*) FROM widget_defs').fetchone()[0]

class WidgetPagesTests(unittest.TestCase):
 def setUp(self): single(); clean(); self.addCleanup(clean)
 def bad(self,why,fn,*a,**k):
  with self.assertRaises((ValueError,PermissionError)) as e: fn(*a,**k)
  self.assertIn(why,str(e.exception))
 def test_nothing_is_there_until_someone_makes_a_page_and_an_empty_one_takes_widgets(self):
  w=store.widgets_get(); self.assertEqual((w['boards'],w['layouts']['project']['order']),([],[])); self.assertEqual(set(w['layouts']),{'projects','status','project'}); before=w['layouts']['projects']
  got=store.widget_page_save('  My   desk ','star'); id=got['id']; self.assertRegex(id,r'^d_[0-9a-f]{12}$')
  self.assertEqual([(b['id'],b['name'],b['icon'],b['mine'],b['shared']) for b in got['boards']],[(id,'My desk','star',True,False)]); self.assertEqual(got['layouts'][id]['order'],[]); self.assertEqual(got['layouts'][id]['came'],'yours')
  a=store.widget_save(DATA,page=id)['id']; b=store.widget_save(NOTE,page=id,beside=a)['id']; got=store.widget_layout_set(id,dict(order=[b,a],place={a:dict(x=6,w=6,h=0),b:dict(x=0,w=6,h=4)}))
  self.assertEqual(got['layouts'][id]['order'],[b,a]); self.assertEqual(got['layouts'][id]['place'][b],dict(x=0,w=6,h=4)); self.assertEqual(got['layouts']['projects'],before)   # Home is as it was
  got=store.widget_page_save(id=id,name='Desk'); self.assertEqual((got['boards'][0]['name'],got['boards'][0]['icon']),('Desk','star'))
  self.bad('needs a name',store.widget_page_save,'  '); self.bad('longer than 40',store.widget_page_save,'n'*41); self.bad('icon is one of',store.widget_page_save,'x','skull'); self.bad('not there any more',store.widget_page_save,'x',id='d_nope'); self.bad('not there any more',store.widget_layout_set,'d_nope',dict(order=[]))
  self.bad('no other layout to go back to',store.widget_layout_reset,id); self.assertEqual(store.widgets_get()['layouts'][id]['order'],[b,a])
  store.widget_delete(a); self.assertEqual(store.widgets_get()['layouts'][id]['order'],[b])
 def test_every_ready_made_page_is_ordinary_widgets_with_their_places(self):
  ready=store.widgets_get()['ready_pages']; self.assertEqual([r['id'] for r in ready],[r['id'] for r in wp.WP_READY])
  for r in ready:
   got=store.widget_page_save(ready=r['id'],project='p-1' if r['project'] else ''); lay=got['layouts'][got['id']]; ids=lay['order']
   self.assertEqual(len(ids),r['widgets']); self.assertEqual(set(lay['place']),set(ids)); self.assertLessEqual(len(ids),wg.WG_PAGE_MAX)
   specs={x['id']:x['spec'] for x in got['widgets']}
   for i,w in zip(ids,wp.WP_BY[r['id']]['widgets']):
    self.assertEqual(wg._wg_spec(specs[i]),specs[i]); self.assertLessEqual(w['x']+w['w'],12)
    if r['project']: self.assertEqual(specs[i]['filters']['project'],'p-1')
    else: self.assertNotIn('project',specs[i]['filters'])
  self.bad('Choose the project',store.widget_page_save,ready='project'); self.bad('Start from one of',store.widget_page_save,ready='nope'); self.bad('not both',store.widget_page_save,ready='week',like='d_x')
 def test_a_copy_has_widgets_of_its_own_and_stands_beside_the_first(self):
  first=store.widget_page_save(ready='costs')['id']; last=store.widget_page_save('Last')['id']; n=count()
  got=store.widget_page_save(like=first); id=got['id']; self.assertEqual([b['name'] for b in got['boards']],['Costs','Costs (copy)','Last']); a,b=got['layouts'][first],got['layouts'][id]
  self.assertEqual(count(),n+len(a['order'])); self.assertFalse(set(a['order'])&set(b['order'])); self.assertEqual([a['place'][i] for i in a['order']],[b['place'][i] for i in b['order']])
  specs={x['id']:x['spec'] for x in got['widgets']}; self.assertEqual([specs[i] for i in a['order']],[specs[i] for i in b['order']])
  store.widget_page_tabs(order=[last,id,first]); self.assertEqual([x['id'] for x in store.widgets_get()['boards']],[last,id,first]); new=store.widget_page_save('New')['id']; self.assertEqual([x['id'] for x in store.widgets_get()['boards']],[last,id,first,new])
  self.bad('not there any more',store.widget_page_tabs,order=['d_nope']); self.bad('removed, not taken off',store.widget_page_tabs,off=[last])
 def test_removing_takes_its_own_widgets_along_and_undo_brings_all_of_it_back(self):
  page=store.widget_page_save('Desk')['id']; other=store.widget_page_save('Other')['id']; a=store.widget_save(DATA,page=page)['id']; b=store.widget_save(NOTE,page=page)['id']
  store.widget_layout_set(other,dict(order=[b])); was=store.widgets_get()
  got=store.widget_page_remove(page,undo=True); self.assertEqual((got['widgets_gone'],[x['id'] for x in got['boards']]),(1,[other])); self.assertEqual([x['id'] for x in got['widgets']],[b]); self.assertNotIn(page,got['layouts'])
  store.undo_restore(got['undo']); self.assertEqual(store.widgets_get(),was)
  got=store.widget_page_remove(page); self.assertNotIn('undo',got); self.assertEqual(count(),1)
 def test_limits_keep_a_page_quick(self):
  page=store.widget_page_save('Full')['id']; ids=[]
  for i in range(wg.WG_PAGE_MAX): ids.append(store.widget_save(dict(NOTE,title=f'n{i}'),page=page)['id'])
  self.bad('holds up to 20 widgets',store.widget_save,NOTE,page=page); extra=store.widget_save(NOTE)['id']; self.bad('holds up to 20 widgets',store.widget_layout_set,page,dict(order=ids+[extra])); self.bad('holds up to 20 widgets',store.widget_layout_set,'project',dict(order=ids+[extra]))
  for i in range(wp.WP_MAX-1): store.widget_page_save(f'P{i}')
  self.bad('up to 12 pages',store.widget_page_save,'One more')
  with unittest.mock.patch.object(wg,'WG_PER_PERSON',count()+3):
   store.widget_page_remove(store.widgets_get()['boards'][-1]['id']); self.bad('this page needs 7 new ones',store.widget_page_save,ready='costs'); self.assertEqual(len(store.widgets_get()['boards']),wp.WP_MAX-1)   # nothing half made
 def test_the_section_on_a_project_is_empty_until_it_is_filled_and_its_widgets_say_this_project(self):
  got=store.widget_page_save(id='project',ready='project'); lay=got['layouts']['project']; specs={x['id']:x['spec'] for x in got['widgets']}
  self.assertEqual({specs[i]['filters']['project'] for i in lay['order']},{'@this'}); self.assertEqual(got['boards'],[]); self.bad('widgets on it already',store.widget_page_save,id='project',ready='project')
  got=store.widget_layout_reset('project'); self.assertEqual(got['layouts']['project']['order'],[])
 def test_half_an_emoji_in_a_name_is_kept_as_something_that_can_be_sent(self):
  got=store.widget_page_save('Desk '+chr(0xd83d)); json.dumps(got,ensure_ascii=False).encode('utf-8')

class WidgetPagesPeopleTests(AdminBase):
 def setUp(self): super().setUp(); clean(); self.addCleanup(clean)
 def ok(self,r): self.assertEqual(r.status_code,200,r.text); return r.json()
 def test_people_make_pages_on_their_own_page_and_see_only_their_own(self):
  a=self.session('pa-'+self.t); b=self.session('pb-'+self.t); w=self.ok(self.me(a,'me_widgets_get')); self.assertEqual(w['boards'],[]); offered={r['id'] for r in w['ready_pages']}; self.assertIn('week',offered); self.assertEqual([r['widgets'] for r in w['ready_pages'] if r['id']=='week'],[4])
  got=self.ok(self.me(a,'me_widget_page_save',ready='week')); id=got['id']; mine={x['id']:x for x in got['widgets']}; self.assertTrue(all(x['usable'] for x in mine.values()))
  self.assertEqual({x['spec']['source'] for x in mine.values()},{'waiting','saves','cost','projects'})   # what the portal alone reads is not on it
  self.assertEqual(self.ok(self.me(b,'me_widgets_get'))['boards'],[])
  for op,args in (('me_widget_page_save',dict(id=id,name='x')),('me_widget_page_remove',dict(id=id)),('me_widget_layout_set',dict(page=id,layout=dict(order=[]))),('me_widget_page_save',dict(like=id)),('me_widget_page_tabs',dict(order=[id]))): self.assertEqual(self.me(b,op,**args).status_code,400,op)
  self.assertEqual(self.me(a,'widget_page_save',name='x').status_code,400)   # the portal's operation is not a person's
  gone=self.ok(self.me(a,'me_widget_page_remove',id=id,undo=True)); self.assertEqual(self.me(b,'me_undo_restore',id=gone['undo']).status_code,403); self.ok(self.me(a,'me_undo_restore',id=gone['undo'])); self.assertEqual([x['id'] for x in self.ok(self.me(a,'me_widgets_get'))['boards']],[id])
 def test_an_owner_shares_a_page_and_each_sees_what_they_may_read(self):
  person=self.session('qa-'+self.t); user=self.person('qa-'+self.t); other=self.session('qb-'+self.t); aud,_=self.make_admin('qc-'+self.t,'auditor')
  page=self.admin('widget_page_save',name='Team')['id']; note=self.admin('widget_save',spec=NOTE,page=page)['id']; agents=self.admin('widget_save',spec=dict(kind='data',title='Agents',source='agents'),page=page)['id']
  g=store.group_add('Page group '+self.t)['id']; store.group_member_set(g,user,True); self.addCleanup(store.group_remove,g)
  got=self.admin('widget_page_share',id=page,groups=[g]); self.assertEqual((got['boards'][0]['shared'],got['boards'][0]['groups'],got['boards'][0]['only_you']),(True,[g],2)); self.assertEqual([x['id'] for x in got['page_groups'] if x['id']==g],[g])
  seen=self.ok(self.me(person,'me_widgets_get')); self.assertEqual([(b['id'],b['mine'],b['by']) for b in seen['boards']],[(page,False,'the hub account')]); self.assertNotIn('groups',seen['boards'][0])
  self.assertEqual((seen['layouts'][page]['order'],seen['layouts'][page]['came']),([],'shared'))   # its widgets are the owner's alone until they are shared
  self.assertEqual(self.ok(self.me(other,'me_widgets_get'))['boards'],[])
  got=self.admin('widget_page_share',id=page,everyone=True,widgets=True); self.assertEqual((got['boards'][0]['everyone'],got['boards'][0]['groups'],got['boards'][0]['only_you']),(True,[],0))
  for tok in (person,other):
   seen=self.ok(self.me(tok,'me_widgets_get')); by={w['id']:w for w in seen['widgets']}; self.assertEqual(set(seen['layouts'][page]['order']),{note,agents}); self.assertTrue(by[note]['usable']); self.assertFalse(by[agents]['usable']); self.assertIn('portal',by[agents]['why'])
  self.assertTrue({w['id']:w for w in self.ok(self.me(aud,'widgets_get'))['widgets']}[agents]['usable'])   # an auditor reads agents in the portal
  # Someone's own arrangement of it is theirs, and Reset goes back to the owner's. They take it off their tabs, never away.
  self.ok(self.me(person,'me_widget_layout_set',page=page,layout=dict(order=[note]))); self.assertEqual(self.ok(self.me(person,'me_widgets_get'))['layouts'][page]['came'],'yours'); self.assertEqual(len(self.ok(self.me(other,'me_widgets_get'))['layouts'][page]['order']),2)
  self.assertEqual(len(self.ok(self.me(person,'me_widget_layout_reset',page=page))['layouts'][page]['order']),2)
  self.assertEqual([self.me(person,'me_widget_page_remove',id=page).status_code,self.me(person,'me_widget_page_save',id=page,name='Mine now').status_code],[403,403])
  off=self.ok(self.me(person,'me_widget_page_tabs',off=[page])); self.assertTrue(off['boards'][0]['off']); self.assertFalse(self.ok(self.me(other,'me_widgets_get'))['boards'][0]['off'])
  copy=self.ok(self.me(person,'me_widget_page_save',like=page)); self.assertEqual([b['name'] for b in copy['boards'] if b['mine']],['Team (copy)']); self.assertEqual(set(copy['layouts'][copy['id']]['order']),{note,agents})   # shared widgets are the same ones
  # Only owners share, and only their own; any owner stops it. A lock does not reach these pages.
  self.assertEqual(self.me(aud,'widget_page_share',id=page,everyone=True).status_code,403); own,_=self.make_admin('qd-'+self.t,'owner'); self.assertEqual(self.me(own,'widget_page_share',id=page,groups=[g]).status_code,403)
  self.admin('widgets_hub_set',locked=[note]); self.ok(self.me(other,'me_widget_layout_set',page=page,layout=dict(order=[agents]))); empty=self.ok(self.me(other,'me_widget_page_save',name='Bare')); self.assertEqual(empty['layouts'][empty['id']]['order'],[])
  self.ok(self.me(own,'widget_page_share',id=page)); self.assertEqual([b['id'] for b in self.ok(self.me(other,'me_widgets_get'))['boards']],[empty['id']]); self.assertEqual(self.me(other,'me_widget_layout_set',page=page,layout=dict(order=[])).status_code,400)
 def test_when_people_may_not_build_they_still_make_an_empty_page(self):
  a=self.session('ra-'+self.t); self.admin('widgets_hub_set',members_build=False); self.assertEqual(self.ok(self.me(a,'me_widgets_get'))['ready_pages'],[])
  self.assertEqual(self.me(a,'me_widget_page_save',ready='week').status_code,403); self.ok(self.me(a,'me_widget_page_save',name='Mine'))
 def test_a_persons_pages_go_with_their_data(self):
  a=self.session('sa-'+self.t); user=self.person('sa-'+self.t); id=self.ok(self.me(a,'me_widget_page_save',name='Private desk'))['id']; self.ok(self.me(a,'me_widget_page_tabs',order=[id]))
  ex=json.loads(store.person_export(user)['content']); self.assertIn('Private desk',json.dumps(ex)); store.person_offboard(user,confirm=True); store.person_data_delete(user,confirm=store.person_data_delete(user)['name'])
  with store.connect() as c: self.assertEqual([c.execute(q,(user,)).fetchone()[0] for q in ('SELECT COUNT(*) FROM widget_pages WHERE owner=?','SELECT COUNT(*) FROM widget_page_tabs WHERE person=?')],[0,0])

class WidgetPagesPageTests(unittest.TestCase):
 def test_the_script_is_on_both_pages_before_widgets_and_the_address(self):
  for page in ('static/index.html','static/me.html'):
   src=read(page); at=[src.index('static/js/'+n) for n in ('widgets-open.js','widget-pages.js','widgets.js')]; self.assertEqual(at,sorted(at),page)
  self.assertNotIn('innerHTML=',read('static/js/widget-pages.js'))
 @unittest.skipUnless(shutil.which('node'),'needs node')
 def test_the_portal_side(self):
  p=subprocess.run(['node',str(ROOT/'portal_tests'/'widget_pages_test.js')],capture_output=True,text=True,timeout=120); self.assertEqual(p.returncode,0,p.stderr[-3000:]+p.stdout[-1000:])
