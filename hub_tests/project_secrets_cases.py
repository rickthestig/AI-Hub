"""Secrets stay on computers (hub 1.99.0, hubstore/project_secrets.py, docs/secrets.md): a project lists the names of the secrets it needs, each
computer fills them from its own store, and the hub never holds a value. Also: the secrets the hub itself must hold to talk to other services
(alert webhook addresses, the audit trail's forward header, a sign-in provider's client secret, a bucket's secret) are sealed in the database,
and the ones an older hub stored plain are sealed once the hub has run for a while."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import store
from hubstore import access as _access, admins as _admins, project_secrets as _ps, secret_checks as _sc
from hubstore.sealed import SEAL_PREFIX
from hubweb import operations
__all__=['ProjectSecretsTests','SealedServerSecretsTests']

KEY='sk-proj-'+'a8Kd93LmQp2Zr7Tx1Vb4Nc6Hw0Ys5Ej'   # shaped like a key, made up for the tests

class ProjectSecretsTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}
 def setUp(self):
  self.t=tag(); self.p=store.create_project('Secrets '+self.t)['id']; self.q=store.create_project('Secrets other '+self.t)['id']
  k=store.tokens_create('secrets pc '+self.t); self.key,self.auth=k['id'],{'Authorization':'Bearer '+k['token']}
  k2=store.tokens_create('secrets pc2 '+self.t); self.key2=k2['id']
 def tearDown(self):
  with store.connect() as c:
   c.execute('DELETE FROM secret_names WHERE scope IN (?,?)',(self.p,self.q)); c.execute("DELETE FROM secret_names WHERE scope=''")
   c.execute('DELETE FROM secret_presence WHERE device IN (?,?)',(self.key,self.key2))
 def rpc(self,op,h=None,**a): return self.http.post('/api/rpc',json={'op':op,'args':a},headers=h or self.auth)

 def test_the_operations_are_wired_for_the_right_callers(self):
  for op in ('project_secrets_get','project_secrets_set','hub_secrets_get','hub_secrets_set'): self.assertIn(op,operations.ADMIN)
  for op in ('project_secrets_get','secret_names_for','secret_presence_report'): self.assertIn(op,operations.DEVICE); self.assertIn(op,_access.READ_OPS)
  self.assertNotIn('project_secrets_set',operations.DEVICE); self.assertNotIn('project_secrets_set',operations.OPS)   # no key changes the names
  self.assertIn('project_secrets_get',operations.UNAUDITED); self.assertNotIn('project_secrets_set',operations.UNAUDITED)
  self.assertIn('project_secrets_get',_admins.ROLE_OPS['auditor']); self.assertNotIn('project_secrets_set',_admins.ROLE_OPS['auditor'])
  self.assertIn('project_secrets_set',_admins.ROLE_OPS['security']); self.assertIn('hub_secrets_set',_admins.ROLE_OPS['security'])
  self.assertNotIn('project_secrets_set',_admins.ROLE_OPS['people'])

 def test_names_only_never_a_value(self):
  out=store.project_secrets_set(self.p,[dict(name='OPENAI_API_KEY',note='For the tests that call the model',uses=['tasks','board','checks']),'DEPLOY_TOKEN'])
  self.assertEqual([e['name'] for e in out['names']],['DEPLOY_TOKEN','OPENAI_API_KEY'])
  self.assertEqual(out['names'][1]['uses'],['tasks','board','checks'])
  for bad,why in (([dict(name='A_KEY',value=KEY)],'never a value'),([dict(name='A_KEY',secret=KEY)],'never a value'),
                  ([dict(name='A_KEY',note='the key is '+KEY)],'looks like it holds'),([dict(name='lower')],'environment variable name'),
                  ([dict(name='PATH')],'kept for the system'),([dict(name='AIHUB_X')],'kept for the system'),(['A','A'],'twice'),
                  ([dict(name='A',uses=['everything'])],'uses'),([dict(name='A',computers=['web'])],'computers'),([dict(name='A',color='red')],'unknown field')):
   with self.subTest(bad=bad), self.assertRaisesRegex(ValueError,why): store.project_secrets_set(self.p,bad)
  with store.connect() as c:
   for r in c.execute('SELECT * FROM secret_names WHERE scope=?',(self.p,)): self.assertNotIn(KEY,json.dumps(dict(r)))
  with self.assertRaisesRegex(ValueError,'up to'): store.project_secrets_set(self.p,[f'N{i}' for i in range(_ps.SS_MAX+1)])

 def test_a_computer_fills_only_the_names_meant_for_it(self):
  store.hub_secrets_set([dict(name='GITHUB_TOKEN',note='Pushes from any project',uses=['deploys'])])
  store.project_secrets_set(self.p,[dict(name='OPENAI_API_KEY',agents=['claude']),dict(name='STRIPE_KEY',computers=[self.key2],required=True),
   dict(name='GITHUB_TOKEN',note='This project uses its own')])
  r=self.rpc('secret_names_for',project_id=self.p,use='tasks',agent='claude'); self.assertEqual(r.status_code,200,r.text)
  self.assertEqual(r.json()['names'],['GITHUB_TOKEN','OPENAI_API_KEY'])   # the project's own GITHUB_TOKEN has no use limit; STRIPE_KEY is another computer's
  self.assertEqual(store.secret_names_for(self.key,self.p,'tasks','codex')['names'],['GITHUB_TOKEN'])
  self.assertEqual(store.secret_names_for(self.key2,self.p,'board','claude-code'),dict(project=self.p,names=['GITHUB_TOKEN','OPENAI_API_KEY','STRIPE_KEY'],required=['STRIPE_KEY']))
  self.assertEqual(store.secret_names_for(self.key,self.q,'tasks')['names'],[])          # the hub-wide one is for deploys only
  self.assertEqual(store.secret_names_for(self.key,self.q,'deploys')['names'],['GITHUB_TOKEN'])
  with self.assertRaisesRegex(ValueError,'computer'): store.secret_names_for('web',self.p)
  with self.assertRaisesRegex(ValueError,'use is one of'): store.secret_names_for(self.key,self.p,'everything')
  with self.assertRaises(ValueError): store.secret_names_for(self.key,'no-such-project')

 def test_a_computer_reports_what_it_has_and_the_portal_shows_who_is_missing(self):
  store.hub_secrets_set(['SENTRY_DSN'])
  store.project_secrets_set(self.p,[dict(name='OPENAI_API_KEY'),dict(name='STRIPE_KEY',computers=[self.key2])])
  r=self.rpc('secret_presence_report',presence=[dict(project=self.p,name='OPENAI_API_KEY',has=True,store='keyring'),
   dict(project=self.p,name='STRIPE_KEY',has=True,store='file'),dict(project='',name='SENTRY_DSN',has=False,store=''),
   dict(project=self.q,name='NOT_LISTED',has=True,store='env')])
  self.assertEqual(r.status_code,200,r.text)
  got=r.json(); self.assertEqual(got['kept'],2)   # STRIPE_KEY is not this computer's, NOT_LISTED no project lists
  self.assertEqual(got['hub'],['SENTRY_DSN']); self.assertEqual(got['projects'][self.p],['OPENAI_API_KEY'])
  with self.assertRaisesRegex(ValueError,'never a value'): store.secret_presence_report(self.key,[dict(project=self.p,name='OPENAI_API_KEY',has=True,value=KEY)])
  with self.assertRaisesRegex(ValueError,'computer'): store.secret_presence_report('web',[])
  view={e['name']:e for e in store.project_secrets_get('web',self.p)['names']}
  self.assertEqual([x['computer'] for x in view['OPENAI_API_KEY']['ready']],[self.key]); self.assertEqual(view['OPENAI_API_KEY']['ready'][0]['store'],'keyring')
  self.assertEqual([x['computer'] for x in view['SENTRY_DSN']['missing']],[self.key]); self.assertEqual(view['SENTRY_DSN']['scope'],'hub')
  self.assertEqual([x['computer'] for x in view['STRIPE_KEY']['missing']],[self.key2])   # listed for it and never reported
  mine={e['name']:e for e in store.project_secrets_get(self.key,self.p)['names']}
  self.assertEqual(set(mine),{'OPENAI_API_KEY','SENTRY_DSN'}); self.assertEqual(mine['OPENAI_API_KEY']['here'],'has it'); self.assertEqual(mine['SENTRY_DSN']['here'],'missing')
  self.assertNotIn('ready',mine['OPENAI_API_KEY'])   # a key does not see other computers
  store.project_secrets_set(self.p,[dict(name='STRIPE_KEY',computers=[self.key2])])   # a name that goes takes its reports with it
  with store.connect() as c: self.assertFalse(c.execute("SELECT 1 FROM secret_presence WHERE project=? AND name='OPENAI_API_KEY'",(self.p,)).fetchone())

 def test_a_key_that_may_not_open_the_project_sees_nothing(self):
  store.project_secrets_set(self.p,['OPENAI_API_KEY'])
  k=store.tokens_create('secrets narrow '+self.t)['id']; store.device_restrict(k,True); store.access_grant(self.q,k,True)
  try:
   with self.assertRaises(ValueError): store.project_secrets_get(k,self.p)
   with self.assertRaises(ValueError): store.secret_names_for(k,self.p)
   self.assertEqual(store.secret_presence_report(k,[dict(project=self.p,name='OPENAI_API_KEY',has=True,store='env')])['kept'],0)
  finally:
   with store.connect() as c: c.execute('DELETE FROM secret_presence WHERE device=?',(k,))

 def test_the_secret_checks_find_a_value_set_for_a_listed_name(self):
  value='Xk9'+'pQ7rT2vB8'*3
  self.assertEqual(_sc.find('BILLING_HOOK='+value),[])   # no name says it is a secret, and the hub does not know it
  hits=_sc.find('BILLING_HOOK='+value,names=('BILLING_HOOK',))
  self.assertEqual([(h[0],h[1]) for h in hits],[('value of the listed secret BILLING_HOOK',1)])
  self.assertEqual(_sc.find('export BILLING_HOOK="'+value+'"',names=('BILLING_HOOK',))[0][0],'value of the listed secret BILLING_HOOK')
  for fine in ('BILLING_HOOK=${BILLING_HOOK}','BILLING_HOOK = os.environ["BILLING_HOOK"]','BILLING_HOOK: your-hook-here','BILLING_HOOK=changeme'):
   with self.subTest(fine=fine): self.assertEqual(_sc.find(fine,names=('BILLING_HOOK',)),[])
  store.project_secrets_set(self.p,['BILLING_HOOK'])
  out=store.secret_gate('memories',self.key,{'text':'The hook: BILLING_HOOK='+value},self.p)
  self.assertEqual(out['secrets'][0]['kind'],'value of the listed secret BILLING_HOOK'); self.assertNotIn(value,json.dumps(out))
  self.assertEqual(store.secret_gate('memories',self.key,{'text':'BILLING_HOOK='+value},self.q),{})   # another project does not list it

 def test_the_portal_panels(self):
  root=Path(__file__).resolve().parent.parent
  html=(root/'static'/'index.html').read_text(encoding='utf-8')
  self.assertIn('id="project-secrets-panel" hidden',html); self.assertLess(html.index('static/js/project-secrets.js'),html.index('static/js/handoffs.js'))
  js=(root/'static'/'js'/'project-secrets.js').read_text(encoding='utf-8')
  self.assertNotIn('innerHTML',js); self.assertNotIn('value=',js.replace('.value=','').replace('value=>',''))   # it never asks for a value
  for op in ('project_secrets_get','project_secrets_set','hub_secrets_get','hub_secrets_set'): self.assertIn(f"'{op}'",js)
  self.assertIn('renderProjectSecrets()',(root/'static'/'js'/'handoffs.js').read_text(encoding='utf-8'))
  page=(root/'static'/'js'/'settings-page.js').read_text(encoding='utf-8')
  self.assertIn("['hub-secrets-panel','security']",page); self.assertIn('projectSecretsHubLoad()',page)
  r=self.http.post('/api/rpc',json={'op':'project_secrets_set','args':{'project_id':self.p,'names':['OPENAI_API_KEY']}},headers=self.web)
  self.assertEqual(r.status_code,200,r.text); self.assertEqual([e['name'] for e in r.json()['names']],['OPENAI_API_KEY'])
  r=self.rpc('project_secrets_set',project_id=self.p,names=['X']); self.assertEqual((r.status_code,r.json()['error']),(400,'Unknown operation'))   # a key never changes the list

class SealedServerSecretsTests(unittest.TestCase):
 def test_alert_webhook_addresses_are_sealed_and_still_send(self):
  url='https://discord.com/api/webhooks/1/'+tag()+'abcd'
  t=store.notify_webhook_add('discord',url)
  with store.connect() as c: stored=c.execute('SELECT endpoint FROM notify_targets WHERE id=?',(t['id'],)).fetchone()[0]
  self.assertTrue(stored.startswith(SEAL_PREFIX)); self.assertNotIn('discord',stored)
  self.assertEqual(t['where'],'discord.com/…abcd')
  again=store.notify_webhook_add('discord',url,name='Again'); self.assertEqual(again['id'],t['id'])   # the same address is still found
  with store.connect() as c: r=c.execute('SELECT * FROM notify_targets WHERE id=?',(t['id'],)).fetchone()
  self.assertEqual(store._nt_open(r),url)
  store.notify_target_remove(t['id'])

 def test_the_audit_forward_header_is_sealed(self):
  with unittest.mock.patch('hubstore.audit_trail._at_check_host'):
   store.audit_trail_settings_set(webhook=dict(url='https://siem.example.com/in',header='Authorization: Splunk '+'7'*20))
  try:
   with store.connect() as c: raw=json.loads(c.execute("SELECT value FROM meta WHERE key='audit_trail'").fetchone()[0])
   self.assertTrue(raw['webhook']['header'].startswith(SEAL_PREFIX))
   with store.connect() as c: self.assertEqual(store._at_settings(c)['webhook']['header'],'Authorization: Splunk '+'7'*20)
   self.assertEqual(store.audit_trail_settings()['settings']['webhook']['header'],'Authorization: …7777')
  finally: store.audit_trail_settings_set(webhook=False)

 def test_what_an_older_hub_kept_plain_is_sealed_after_the_rollback_window(self):
  url='https://hooks.slack.com/services/T0/B0/'+tag()
  with store.connect() as c:
   c.execute("INSERT INTO notify_targets(id,kind,name,endpoint,keys,events,created) VALUES(?,?,?,?,?,?,?)",('nt_old'+tag()[:6],'slack','Old',url,'{}','[]',time.time()))
  self.assertEqual(_ps.plain_secrets_seal(),0)   # not yet: a rollback right after the update still finds it plain
  self.assertGreaterEqual(_ps.plain_secrets_seal(force=True),1)
  with store.connect() as c: r=c.execute('SELECT * FROM notify_targets WHERE name=? AND kind=?',('Old','slack')).fetchall()
  for row in r:
   self.assertTrue(row['endpoint'].startswith(SEAL_PREFIX))
   if store._nt_open(row)==url: store.notify_target_remove(row['id'])
