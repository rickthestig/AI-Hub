"""Projects in groups (hub 1.295.0; hubstore/project_groups.py, hubweb/project_group_ops.py, docs/projects-in-groups.md): what may stand there, who may set it, several at once with
Undo, what a key hears, the suggestions, and that it goes along with a copy, an export and a delete. The page: portal_tests/project_groups_test.js."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, shutil, subprocess, unittest
from pathlib import Path
import store
from hubstore import project_groups as pg
from hubstore.policy import Forbidden
from hub_tests.admins_cases import AdminBase
from hub_tests.teamwork_users_cases import UsersBase
from hub_tests.cloud_agents_cases import _serve
from hubweb import operations
__all__=['ProjectLooksTests','ProjectIdeasTests','ProjectLooksPeopleTests','ProjectLooksAdminTests','ProjectGroupsPageTests']
ROOT=Path(__file__).resolve().parents[1]
FAMILY=chr(0x1f468)+chr(0x200d)+chr(0x1f469)+chr(0x200d)+chr(0x1f467); FLAG=chr(0x1f1e9)+chr(0x1f1ea); HAND=chr(0x1f44d)+chr(0x1f3fd); HEART=chr(0x2764)+chr(0xfe0f)
def look(pid): return next({k:v for k,v in p.items() if k in ('group','colour','mark')} for p in store.list_projects() if p['id']==pid)
def tidy():
 with store.connect() as c: c.execute('DELETE FROM project_looks')

class ProjectLooksTests(unittest.TestCase):
 def setUp(self):
  self.t=tag(); self.p,self.q=(store.create_project(f'{n} {self.t}')['id'] for n in ('Shop','Garden')); self.addCleanup(tidy)
 def test_set_change_and_take_away(self):
  self.assertEqual(look(self.p),{}); got=store.project_look_set(self.p,group='  Home \n lab ',colour='blue',mark='HL'); self.assertEqual((got['group'],got['colour'],got['mark']),('Home lab','blue','HL'))
  self.assertEqual(look(self.p),dict(group='Home lab',colour='blue',mark='HL')); self.assertEqual(look(self.q),{})
  self.assertEqual(store.project_look_set(self.p,colour='')['was']['colour'],'blue'); self.assertEqual(look(self.p),dict(group='Home lab',mark='HL'))
  store.project_look_set(self.p,group='',mark=''); self.assertEqual(look(self.p),{})
  with store.connect() as c: self.assertEqual(c.execute('SELECT count(*) FROM project_looks').fetchone()[0],0)
 def test_a_group_is_one_group_however_it_is_typed(self):
  store.project_look_set(self.p,group='Homelab'); self.assertEqual(store.project_look_set(self.q,group='homeLAB')['group'],'Homelab'); self.assertEqual(store.project_look_set(self.q,group='')['group'],'')
  self.assertEqual(store.project_look_set(self.p,group='HomeLab')['group'],'HomeLab','the only one in it may be spelled anew')
 def test_what_may_stand_there(self):
  for ok in ('A','ab','7','Ä',FAMILY,FLAG,HAND,HEART,chr(0x1f9ea),'1'+chr(0xfe0f)+chr(0x20e3)): self.assertEqual(store.project_look_set(self.p,mark=ok)['mark'],ok)
  for bad in ('abc','a b','<b',chr(0x1f9ea)*2,'a'+chr(0x1f9ea),'--',FLAG+FLAG,chr(0x200d)*3):
   with self.assertRaisesRegex(ValueError,'one emoji',msg=repr(bad)): store.project_look_set(self.p,mark=bad)
  with self.assertRaisesRegex(ValueError,'at most 40'): store.project_look_set(self.p,group='x'*41)
  self.assertEqual(store.project_look_set(self.p,group=chr(0x1f9ea)*40)['group'],chr(0x1f9ea)*40); self.assertEqual(store.project_look_set(self.p,group='a'+chr(0xd800)+chr(0)+chr(0x202e)+'b')['group'],'ab')
  for bad in (dict(colour='#fff'),dict(colour=3),dict(group=3),dict(mark=None,group=None),dict(mark=[])):
   with self.assertRaises(ValueError,msg=str(bad)): store.project_look_set(self.p,**bad)
  with self.assertRaisesRegex(ValueError,'Project not found'): store.project_look_set('nope',group='x')
 def test_several_at_once_and_back(self):
  store.project_look_set(self.p,group='Old',mark='S'); got=store.project_sort_set({self.p:'new',self.q:'New','gone-1':'New'}); self.assertEqual((got['changed'],got['was'],got['gone']),(2,{self.p:'Old',self.q:''},['gone-1']))
  self.assertEqual((look(self.p),look(self.q)),(dict(group='new',mark='S'),dict(group='new')))
  store.project_sort_set(got['was']); self.assertEqual((look(self.p),look(self.q)),(dict(group='Old',mark='S'),{}))
  self.assertEqual(store.project_sort_set({self.p:'Old'})['changed'],0)
  for bad in ({},[],None,{self.p:3},{self.p:'x'*41},{3:'x'}):
   with self.assertRaises(ValueError,msg=str(bad)[:40]): store.project_sort_set(bad)
  self.assertEqual(look(self.p)['group'],'Old')
 def test_it_goes_along_and_goes_away(self):
  store.checkpoint(self.p,0,'one',files={'a.md':'YQ=='}); store.project_look_set(self.p,group='Study',colour='pink',mark=HEART); self.assertIn('its group, colour and mark',store.project_copy_plan(self.p)['along'])
  new=store.project_copy(self.p)['id']; self.assertEqual(look(new),look(self.p)); self.assertNotIn('its group, colour and mark',(store.checkpoint(self.q,0,'one',files={'a.md':'YQ=='}),store.project_copy_plan(self.q))[1]['along'])
  store.project_delete(new,confirm=new)
  with store.connect() as c: self.assertEqual([r[0] for r in c.execute('SELECT project FROM project_looks')],[self.p])
  from hubstore.restores import RS_PROJECT_SETTINGS
  self.assertIn('project_looks',RS_PROJECT_SETTINGS); self.assertIn("'group_colour_mark'",(ROOT/'hubstore/data_rules.py').read_text('utf-8'))
 def test_a_hub_without_the_table_row_reads_as_before(self):
  self.assertTrue(all(not {'group','colour','mark'}&set(p) for p in store.list_projects() if p['id'] in (self.p,self.q)))

class ProjectIdeasTests(unittest.TestCase):
 def ideas(self,names,groups=(),links=()): return [(i['group'],sorted(i['projects']),i['there']) for i in pg.pl_ideas([dict(id=str(n),name=x) for n,x in enumerate(names)],list(groups),list(links))]
 def test_first_words_common_words_and_links(self):
  self.assertEqual(self.ideas(['Home Lab DNS','Home Lab Backup','home lab: media','Thesis notes']),[('Home Lab',['0','1','2'],False)])
  self.assertEqual(self.ideas(['Grafana dashboard','My dashboard','Bread']),[('dashboard',['0','1'],False)])
  self.assertEqual(self.ideas(['Bread','Wine','Cheese','Alone'],links=[('0','1'),('1','2')]),[('Wine',['0','1','2'],False)])
  self.assertEqual(self.ideas(['The app','The site','My app','Test one','Test two','2026 a','2026 b']),[],'words that say nothing')
 def test_a_group_that_is_there_and_one_place_each(self):
  self.assertEqual(self.ideas(['Homelab DNS','Homelab NAS','Jobsite'],groups=['Homelab']),[('Homelab',['0','1'],True)])
  got=self.ideas(['Security lab one','Security lab two','Security audit','Lab kit','Lab notes']); self.assertEqual(sorted(i for _,ids,_ in got for i in ids),['0','1','2','3','4']); self.assertEqual(got[0],('Security',['0','1','2'],False))
  self.assertLessEqual(len(self.ideas([f'{w} {n}' for w in ('alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo lima mike november'.split()) for n in 'xy'])),pg.PL_IDEAS)
 def test_from_the_hub(self):
  self.addCleanup(tidy); w='Quokka'+tag().replace('_',''); a,b,c=(store.create_project(f'{w} {n}')['id'] for n in ('one','two','three')); store.project_archive(c); mine=lambda: [i for i in store.project_sort_ideas()['ideas'] if set(i['projects'])&{a,b,c}]
  [i]=[i for i in pg.pl_ideas([dict(id=a,name=w+' one'),dict(id=b,name=w+' two')],[],[])]; self.assertEqual(i['group'],w)
  got=mine(); self.assertTrue(all(c not in i['projects'] for i in got)); store.project_sort_set({a:w,b:w}); self.assertEqual([i for i in mine() if a in i['projects'] or b in i['projects']],[])

class ProjectLooksPeopleTests(UsersBase):
 def test_a_maintainer_may_and_nobody_else(self):
  self.addCleanup(tidy); self.assertEqual(store.project_look_set(self.p,group='Team',colour='red',mark='T',auth=self.m)['group'],'Team')
  for who in (self.s,self.v,self.o):
   with self.assertRaisesRegex(Forbidden,'maintainers sets its group'): store.project_look_set(self.p,group='x',auth=who)
  with self.assertRaises(Forbidden): store.project_look_set(self.q,group='x',auth=self.m)
  rows=[dict(p) for p in store.list_projects()]; got=next(p for p in store.scoped(self.m,'list_projects',rows) if p['id']==self.p); self.assertEqual((got.get('group'),'colour' in got,'mark' in got),('Team',False,False))   # an agent hears the group alone

class ProjectLooksAdminTests(AdminBase):
 def test_owners_sort_and_others_do_not(self):
  self.addCleanup(tidy); own,_=self.make_admin('own-'+self.t,'owner'); sec,_=self.make_admin('sec-'+self.t,'security'); plain=self.session('pla-'+self.t)
  self.assertEqual(self.me(own,'project_sort_set',groups={self.p:'Lab',self.q:'Lab'}).json()['changed'],2); self.assertEqual(self.me(own,'project_sort_ideas').status_code,200)
  for who in (sec,plain):
   self.assertIn(self.me(who,'project_sort_set',groups={self.p:'x'}).status_code,(400,403)); self.assertIn(self.me(who,'project_sort_ideas').status_code,(400,403)); self.assertEqual(self.me(who,'project_look_set',project_id=self.q,group='x').status_code,403)
  self.assertEqual(self.me(own,'project_look_set',project_id=self.p,colour='teal').status_code,200); self.assertEqual(next(p for p in self.me(own,'list_projects').json() if p['id']==self.p)['colour'],'teal')
  for op in ('project_sort_set','project_sort_ideas'): self.assertIn(op,operations.ADMIN); self.assertNotIn(op,operations.OPS); self.assertNotIn(op,operations.DEVICE)
  for f in sorted((ROOT/'hubweb').glob('mcp_*.py')): self.assertFalse('project_look_set' in f.read_text('utf-8') or 'project_sort' in f.read_text('utf-8'),f.name)

@unittest.skipUnless(shutil.which('node'),'node is not installed')
class ProjectGroupsPageTests(unittest.TestCase):
 def test_the_page(self):
  r=subprocess.run(['node',str(ROOT/'portal_tests'/'project_groups_test.js')],capture_output=True,text=True,timeout=120); self.assertEqual(r.returncode,0,r.stdout[-500:]+r.stderr[-3000:])
 def test_the_page_against_a_real_hub(self):
  self.addCleanup(tidy); t=tag(); names=[f'Kestrel {t} {n}' for n in ('dns','nas','media')]; ids=[store.create_project(n)['id'] for n in names]
  r=subprocess.run(['node',str(ROOT/'portal_tests'/'project_groups_test.js'),_serve(self),json.dumps(dict(ids=ids,names=names))],capture_output=True,text=True,timeout=120); self.assertEqual(r.returncode,0,r.stdout[-500:]+r.stderr[-3000:])
  self.assertEqual([look(i) for i in ids],[dict(group='Birds'),dict(group='Birds',colour='purple',mark='N'),{}])
