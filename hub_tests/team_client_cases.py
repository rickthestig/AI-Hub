"""Hub 1.329.0: what a test with real computers of several people found. Work without a project (undo, Save it now, wake) reaches a person's own computer;
their own quick tasks are in their list; a person's page is no computer; a computer of the owner's holds a project without a grant given by hand; and a
deploy that waits for a yes says that a yes does not wait for its checks."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import time, unittest
import store
from hubstore import live_checks, maint_tests
from hubstore.tasks import NO_PROJECT_KINDS
from hub_tests.admins_cases import AdminBase
from hub_tests.teamwork_users_cases import single
__all__=['TeamClientTests','TeamHoldsTests']
def _run(q,*a):
 with store.connect() as c: c.execute(q,a)

class TeamClientTests(AdminBase):
 def lap(self,user,name='lap'):
  k=store.tokens_create(f'{name} {self.t}',user)['id']; self.addCleanup(store.tokens_revoke,k); _run('UPDATE tokens SET last_seen=?,enrolled=? WHERE id=?',time.time(),time.time(),k); return k
 def test_work_without_a_project_reaches_a_persons_own_computer(self):
  self.session('ann-'+self.t); k=self.lap(self.person('ann-'+self.t))
  for kind in NO_PROJECT_KINDS: _run("INSERT INTO tasks(id,project,target,kind,name,status,created,created_by) VALUES(?,'',?,?,'x','pending',?,'web')",f'{kind}-{self.t}'[:60],k,kind,time.time())
  self.addCleanup(_run,'DELETE FROM tasks WHERE target=?',k)
  got=store.scoped(k,'tasks_claim',store.tasks_claim(k,limit=20)); self.assertEqual({t['kind'] for t in got},set(NO_PROJECT_KINDS))   # each was marked running and then left out: it hung for half an hour
  p=store.create_project('Not theirs '+self.t,'x')['id']; row=dict(id='x',project=p,kind='undo'); self.assertEqual(store.scoped(k,'tasks_claim',[row]),[])   # a project they are not in stays out
 def test_their_quick_tasks_are_in_their_own_list(self):
  self.session('ben-'+self.t); u=self.person('ben-'+self.t); a,b=self.lap(u),self.lap(u,'desk')
  made=store.prompt_handoff_create(a,'look at this',to=b); rows=store.scoped(a,'prompt_handoffs_sent',store.prompt_handoffs_sent(a)); self.assertEqual([r['id'] for r in rows],[made['id']])
  self.assertEqual(store.scoped(b,'prompt_handoffs_sent',store.prompt_handoffs_sent(b)),[])
 def test_a_persons_page_is_no_computer(self):
  self.session('cy-'+self.t); u=self.person('cy-'+self.t); k=self.lap(u); page=self.ps(u)
  seen=[c['id'] for g in store.computers_list() for c in g['clients']]; self.assertIn(k,seen); self.assertNotIn(page,seen)
  self.assertIn(k,[d['id'] for d in store.devices_list()]); self.assertNotIn(page,[d['id'] for d in store.devices_list()])
 def test_another_persons_computer_holds_a_project_by_a_grant_or_as_its_home(self):
  self.session('dee-'+self.t); u=self.person('dee-'+self.t); k=self.lap(u); p=store.create_project('Held '+self.t,'x')['id']; store.project_member_set(p,u,'member')
  with store.connect() as c: self.assertEqual([maint_tests.mt_holds(c,k,p),maint_tests.mt_holds(c,k,p,u),maint_tests.mt_holds(c,self.ps(u),p,u)],[False,True,False])   # for work of their own, yes
  store.access_grant(p,k)
  with store.connect() as c: self.assertTrue(maint_tests.mt_holds(c,k,p))

class TeamHoldsTests(unittest.TestCase):
 def setUp(self): single(); self.t=tag(); self.p=store.create_project('Tested here '+self.t,'x')['id']
 def key(self,**k):
  id=store.tokens_create('box '+self.t)['id']; self.addCleanup(store.tokens_revoke,id); _run('UPDATE tokens SET last_seen=?,enrolled=? WHERE id=?',time.time(),k.get('enrolled',time.time()),id); return id
 def test_an_enrolled_computer_can_take_a_scheduled_test_without_a_grant(self):
  k=self.key(); new=self.key(enrolled=None); self.assertEqual([h['key'] for h in store.maint_tests_inventory(self.p)['hosts'] if h['key'] in (k,new)],[k])
  given=dict(check_name='tests',schedule='daily 02:30',tz='UTC',image='',hosts=[k]); self.assertTrue(store.maint_tests_set(self.p,given,approve=True)['saved'])
  with self.assertRaisesRegex(ValueError,'does not hold this project: grant it access'): store.maint_tests_preview(self.p,dict(given,hosts=[new]))
  store.device_restrict(k)
  with store.connect() as c: self.assertFalse(maint_tests.mt_holds(c,k,self.p))   # a key kept to its granted projects needs the grant, as before
 def test_a_deploy_that_waits_for_a_yes_says_that_a_yes_does_not_wait_for_the_checks(self):
  v=dict(state='running',checks=[]); self.assertIn('A yes now sends it without waiting',live_checks._note(v,1)); self.assertIn('goes on its own once they pass',live_checks._note(v,0))
