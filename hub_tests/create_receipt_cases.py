"""One project per intent (hub 1.203.0; UX-12 in docs/orchestration-roadmap.md; hubstore/projects.py create_project request_id).
The same request again returns the same project, a changed payload with the same id is refused, a check only reads, two callers with the
same name each get their own project and never see each other's receipt, and a portal call is bound to the portal."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import secrets
import store
__all__=['CreateReceiptTests','CreateReceiptServerTests']

def rid(): return 'req-'+secrets.token_hex(10)

class CreateReceiptTests(unittest.TestCase):
 def test_same_request_returns_the_same_project(self):
  r=rid(); name='Receipt '+tag()
  a=store.create_project(name,'d',request_id=r,auth='k1')
  self.assertEqual((a['state'],a['replayed']),('created',False))
  b=store.create_project(name,'d',request_id=r,auth='k1')
  self.assertEqual((b['id'],b['replayed']),(a['id'],True))
  self.assertEqual(sum(1 for p in store.list_projects() if p['name']==name),1)
 def test_a_changed_payload_is_refused_and_a_new_intent_makes_its_own(self):
  r=rid(); name='Receipt '+tag(); a=store.create_project(name,'one',request_id=r,auth='k1')
  with self.assertRaisesRegex(ValueError,'different name, description or environment'): store.create_project(name,'two',request_id=r,auth='k1')
  b=store.create_project(name,'one',request_id=rid(),auth='k1')   # a deliberate second project with the same name
  self.assertNotEqual(a['id'],b['id'])
 def test_check_only_reads(self):
  r=rid(); name='Receipt '+tag()
  self.assertEqual(store.create_project(name,request_id=r,check_only=True,auth='k1'),dict(state='not_found',request_id=r))
  self.assertFalse([p for p in store.list_projects() if p['name']==name])
  a=store.create_project(name,request_id=r,auth='k1')
  got=store.create_project(name,request_id=r,check_only=True,auth='k1')
  self.assertEqual((got['state'],got['id']),('created',a['id']))
  with self.assertRaisesRegex(ValueError,'check_only needs'): store.create_project(name,check_only=True)
 def test_another_caller_learns_nothing(self):
  r=rid(); name='Receipt '+tag(); a=store.create_project(name,request_id=r,auth='k1')
  self.assertEqual(store.create_project(name,request_id=r,check_only=True,auth='k2')['state'],'not_found')
  with self.assertRaisesRegex(ValueError,'already in use'): store.create_project(name,request_id=r,auth='k2')
  self.assertEqual(sum(1 for p in store.list_projects() if p['name']==name),1)
  self.assertTrue(a['id'])
 def test_bad_ids_and_deleted_projects(self):
  with self.assertRaisesRegex(ValueError,'request_id is'): store.create_project('x',request_id='short')
  with self.assertRaisesRegex(ValueError,'request_id is'): store.create_project('x',request_id='bad id with spaces 12345')
  r=rid(); a=store.create_project('Gone '+tag(),request_id=r,auth='k1')
  with store.connect() as c: c.execute('DELETE FROM projects WHERE id=?',(a['id'],))
  with self.assertRaisesRegex(ValueError,'deleted since'): store.create_project(a['name'],request_id=r,auth='k1')
 def test_without_a_request_id_nothing_changes(self):
  a=store.create_project('Plain '+tag()); self.assertNotIn('state',a); self.assertNotIn('replayed',a)

class CreateReceiptServerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app); cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}
 def rpc(self,h,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=h)
 def test_the_portal_and_a_key_are_separate_callers(self):
  r=rid(); name='Receipt web '+tag()
  a=self.rpc(self.web,'create_project',name=name,request_id=r); self.assertEqual(a.status_code,200,a.text)
  b=self.rpc(self.web,'create_project',name=name,request_id=r); self.assertEqual(b.json()['id'],a.json()['id']); self.assertTrue(b.json()['replayed'])
  t=store.tokens_create('rcpt-'+tag()); h={'Authorization':'Bearer '+t['token']}
  self.assertEqual(self.rpc(h,'create_project',name=name,request_id=r,check_only=True).json()['state'],'not_found')
  forged=self.rpc(h,'create_project',name=name,request_id=r,check_only=True,auth='web').json()   # the hub, not the caller, names the caller
  self.assertEqual(forged['state'],'not_found')
