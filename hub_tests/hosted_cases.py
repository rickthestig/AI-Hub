"""The hosted hub for teams (hosted/, hubstore/hosted_limits.py, docs/hosted-hub.md, 1.135.0): off by default and invisible to an ordinary hub;
each team gets its own folder, port, web token and setup code; addresses are checked; sign-up is closed unless the operator opens it, its
check link works once, and approval holds a team until the operator says yes; billing is test only and its webhook is signed; the front
refuses to listen outside this machine; the operator API needs its token; a closed team is deleted only with its address typed; and a team
hub's limits (suspended, projects, people, keys, storage) refuse what they should while reads still work."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import hashlib, hmac
import store
from hubstore import hosted_limits
__all__=['HostedControlTests','HostedSignupTests','HostedLimitTests']

class env:
 def __init__(self,**values): self.values=values
 def __enter__(self):
  self.old={k:os.environ.get(k) for k in self.values}
  for k,v in self.values.items():
   if v is None: os.environ.pop(k,None)
   else: os.environ[k]=v
  return self
 def __exit__(self,*a):
  for k,v in self.old.items():
   if v is None: os.environ.pop(k,None)
   else: os.environ[k]=v
def hosted_env(**more):
 values=dict(AI_HOSTED='1',AI_HOSTED_DATA=tempfile.mkdtemp(),AI_HOSTED_TEAMS=None,AI_HOSTED_BILLING=None,AI_HOSTED_PROVISIONER=None,
             AI_HOSTED_BIND=None,AI_HOSTED_PUBLIC=None,AI_HOSTED_TEAM_DOMAIN=None,AI_HOSTED_RUN_DOCKER=None)
 return env(**(values|more))
def client():
 from starlette.testclient import TestClient
 from hosted import front
 return TestClient(front.make_app()),{'Authorization':'Bearer '+front.operator_token()}

class HostedControlTests(unittest.TestCase):
 def test_off_unless_turned_on_and_never_public_by_itself(self):
  from hosted import config, front
  with env(AI_HOSTED=None):
   with self.assertRaisesRegex(RuntimeError,'off'): front.make_app()
  with hosted_env(AI_HOSTED_BIND='0.0.0.0'):
   with self.assertRaisesRegex(RuntimeError,"owner's decision"): config.bind()
  with hosted_env(AI_HOSTED_BIND='::1'): self.assertEqual(config.bind(),'::1')
  with hosted_env(AI_HOSTED_BIND='0.0.0.0',AI_HOSTED_PUBLIC='1'): self.assertEqual(config.bind(),'0.0.0.0')
  with hosted_env(AI_HOSTED_BIND='192.0.2.7',AI_HOSTED_CONTAINER='1'):
   with self.assertRaisesRegex(RuntimeError,"owner's decision"): config.bind()   # only the container's any-address, never a chosen outside one
  with hosted_env(AI_HOSTED_BIND='0.0.0.0',AI_HOSTED_CONTAINER='1'): self.assertEqual(config.bind(),'0.0.0.0')
  compose=(ROOT/'deploy'/'hosted'/'compose.yaml').read_text(encoding='utf-8')
  self.assertIn('"127.0.0.1:8792:8792"',compose); self.assertNotIn('AI_HOSTED_PUBLIC:',compose); self.assertIn('AI_HOSTED_BILLING: test',compose)
  with hosted_env(AI_HOSTED_BILLING='stripe'):
   with self.assertRaisesRegex(RuntimeError,'not built in'): config.billing()
  hub=(ROOT/'server.py').read_text(encoding='utf-8')+(ROOT/'store.py').read_text(encoding='utf-8')
  self.assertNotIn('import hosted',hub); self.assertNotIn('from hosted',hub)   # the ordinary hub never loads the control plane
 def test_teams_are_kept_apart(self):
  from hosted import provision, registry, teams
  with hosted_env():
   with registry.connect() as c:
    a,code_a=teams.create(c,'Acme','acme','owner@acme.test','test'); b,code_b=teams.create(c,'Beta','beta-co','owner@beta.test','test')
   fa,fb=provision.folder(a['id']),provision.folder(b['id'])
   self.assertNotEqual(fa,fb); self.assertNotEqual(a['port'],b['port']); self.assertNotEqual(code_a,code_b)
   self.assertNotEqual((fa/'secrets'/'web_token').read_text(),(fb/'secrets'/'web_token').read_text())
   self.assertEqual((fa/'secrets'/'setup_code').read_text(),code_a); self.assertRegex(code_a,r'^[A-Z2-9]{4}(-[A-Z2-9]{4}){3}$')
   for p in (fa,fa/'data',fa/'secrets'): self.assertEqual(p.stat().st_mode&0o777,0o700)
   self.assertEqual((fa/'secrets'/'web_token').stat().st_mode&0o777,0o600)
   envs=provision.env_for(a); self.assertTrue(envs['AI_DATA'].startswith(str(fa))); self.assertEqual(envs['AI_HOSTED_TEAM'],a['id'])
   compose=(fa/'compose.yaml').read_text()
   for want in (f"127.0.0.1:{a['port']}:8790",'cap_drop: [ALL]','no-new-privileges:true','read_only: true','./hosted:/run/hosted:ro'): self.assertIn(want,compose)
   self.assertEqual(a['state'],'ready')   # plan only by default: nothing started
   self.assertNotIn('folder',teams.public(a)); self.assertNotIn(code_a,json.dumps(teams.public(a)))
   with self.assertRaisesRegex(ValueError,'Bad team folder'): provision.folder('../x')
   with self.assertRaisesRegex(ValueError,'Bad team folder'): provision.folder('tm_a/../../x')
 def test_addresses_are_checked(self):
  from hosted import registry, teams
  with hosted_env():
   with registry.connect() as c:
    for bad in ('../etc','ab','9team','team-','-team','a--b','admin','www','x'*40,'a b c d'):
     with self.assertRaises(ValueError,msg=bad): teams.create(c,'Bad',bad,'o@x.test','test')
    teams.create(c,'Good','good-one','o@x.test','test')
    with self.assertRaisesRegex(ValueError,'taken'): teams.create(c,'Again','good-one','o@x.test','test')
    with self.assertRaisesRegex(ValueError,'email'): teams.create(c,'Mail','mail-one','not-an-address','test')
    registry.setting_set(c,'max_teams',1)
    with self.assertRaisesRegex(RuntimeError,'full'): teams.create(c,'More','more-one','o@x.test','test')
 def test_billing_is_test_only_and_its_webhook_is_signed(self):
  from hosted import billing, plans, registry, teams
  with hosted_env():
   with registry.connect() as c:
    t,_=teams.create(c,'Acme','acme','o@acme.test','test')
    self.assertTrue(t['billing_customer'].startswith('test_cus_')); self.assertTrue(t['billing_subscription'].startswith('test_sub_'))
    inv=billing.provider().invoice_preview(c,t,plans.get(c,'team')); self.assertFalse(inv['charged']); self.assertEqual(inv['total_cents'],2000)
    self.assertFalse(billing.provider().charges)
   cl,H=client()
   with cl:
    body=json.dumps({'type':'payment.failed','team':'acme'}).encode()
    self.assertEqual(cl.post('/billing/test-webhook',content=body,headers={'x-test-signature':'0'*64}).status_code,401)
    sig=hmac.new(billing.test_secret().encode(),body,hashlib.sha256).hexdigest()
    self.assertEqual(cl.post('/billing/test-webhook',content=body,headers={'x-test-signature':sig}).status_code,200)
    self.assertIn('payment failed',cl.get('/api/teams',headers=H).json()['teams'][0]['state_note'])
   kinds=[e['kind'] for e in billing.events()]
   self.assertIn('customer.created',kinds); self.assertIn('payment.failed',kinds)
  with hosted_env(AI_HOSTED_BILLING='none'):
   cl,H=client()
   with cl: self.assertEqual(cl.post('/billing/test-webhook',content=b'{}').status_code,404)
 def test_operator_api_needs_its_token_and_purge_needs_the_address(self):
  with hosted_env():
   cl,H=client()
   with cl:
    self.assertEqual(cl.get('/api/teams').status_code,401)
    self.assertEqual(cl.get('/api/teams',headers={'Authorization':'Bearer wrong'}).status_code,401)
    r=cl.post('/api/teams',json={'name':'Acme','slug':'acme','owner_email':'o@acme.test'},headers=H); self.assertEqual(r.status_code,201)
    self.assertIn('setup_code',r.json()); self.assertEqual(cl.get('/api/teams',headers=H).json()['teams'][0]['slug'],'acme')
    self.assertIn('Close the team first',cl.post('/api/teams/acme/purge',json={'confirm_slug':'acme'},headers=H).json()['error'])
    self.assertEqual(cl.post('/api/teams/acme/close',json={},headers=H).json()['team']['state'],'closed')
    self.assertIn('exactly',cl.post('/api/teams/acme/purge',json={'confirm_slug':'acm'},headers=H).json()['error'])
    from hosted import config
    tid=r.json()['team']['id']; self.assertTrue((config.teams_root()/tid).exists())
    self.assertTrue(cl.post('/api/teams/acme/purge',json={'confirm_slug':'acme'},headers=H).json()['purged'])
    self.assertFalse((config.teams_root()/tid).exists())
    self.assertIn('taken',cl.post('/api/teams',json={'name':'Acme 2','slug':'acme','owner_email':'o@acme.test'},headers=H).json()['error'])
    r=cl.get('/operator'); self.assertEqual(r.headers['x-frame-options'],'DENY'); self.assertEqual(r.headers['referrer-policy'],'no-referrer')
    self.assertTrue(any(a['action']=='team_purged' for a in cl.get('/api/audit',headers=H).json()['audit']))
 def test_suspend_writes_the_limits_file(self):
  from hosted import provision, registry, teams
  with hosted_env():
   with registry.connect() as c:
    t,_=teams.create(c,'Acme','acme','o@acme.test','test')
    teams.set_limits(c,'acme',{'max_projects':1},'test')
    doc=json.loads((provision.folder(t['id'])/'hosted'/'limits.json').read_text())
    self.assertEqual((doc['suspended'],doc['limits']['max_projects'],doc['limits']['max_people']),(False,1,3))
    teams.suspend(c,'acme','Unpaid test bill','test')
    doc=json.loads((provision.folder(t['id'])/'hosted'/'limits.json').read_text())
    self.assertTrue(doc['suspended']); self.assertEqual(doc['reason'],'Unpaid test bill')
    teams.resume(c,'acme','test')
    self.assertFalse(json.loads((provision.folder(t['id'])/'hosted'/'limits.json').read_text())['suspended'])
    with self.assertRaisesRegex(ValueError,'Unknown limit'): teams.set_limits(c,'acme',{'max_cpus':1},'test')

class HostedSignupTests(unittest.TestCase):
 def test_closed_by_default(self):
  with hosted_env():
   cl,H=client()
   with cl:
    self.assertIn('Sign-up is closed',cl.get('/').text)
    self.assertEqual(cl.post('/signup',data={'email':'a@b.test','team_name':'Acme','slug':'acme'}).status_code,403)
    self.assertEqual(cl.get('/api/teams',headers=H).json()['teams'],[])
 def _link(self,cl,H):
  ob=[o for o in cl.get('/api/outbox',headers=H).json()['outbox'] if o['kind']=='signup_check'][0]
  return ob['body'].split('/signup/check?t=')[1].split()[0]
 def test_open_with_approval_waits_for_the_operator(self):
  with hosted_env():
   cl,H=client()
   with cl:
    cl.post('/api/settings',json={'signup_mode':'open'},headers=H)
    self.assertEqual(cl.post('/signup',data={'email':'a@b.test','team_name':'Acme','slug':'acme'}).status_code,200)
    t=self._link(cl,H)
    self.assertIn('Make my team',cl.get('/signup/check?t='+t).text)   # opening the link uses nothing
    r=cl.post('/signup/check',data={'t':t}); self.assertIn('approve',r.text)
    self.assertEqual(cl.post('/signup/check',data={'t':t}).status_code,400)   # once only
    self.assertEqual(cl.get('/api/teams',headers=H).json()['teams'],[])
    self.assertIn('taken',cl.post('/signup',data={'email':'c@d.test','team_name':'Other','slug':'acme'}).text)
    w=cl.get('/api/signups',headers=H).json()['waiting']; self.assertEqual(w[0]['slug'],'acme')
    cl.post(f"/api/signups/{w[0]['id']}/approve",headers=H)
    self.assertEqual([t['slug'] for t in cl.get('/api/teams',headers=H).json()['teams']],['acme'])
    self.assertTrue(any(o['kind']=='team_ready' for o in cl.get('/api/outbox',headers=H).json()['outbox']))
 def test_invite_only_and_without_approval(self):
  with hosted_env():
   cl,H=client()
   with cl:
    cl.post('/api/settings',json={'signup_mode':'invite','signup_approval':False},headers=H)
    self.assertIn('not valid',cl.post('/signup',data={'email':'a@b.test','team_name':'Acme','slug':'acme','invite':'nope'}).text)
    code=cl.post('/api/invites',json={'plan':'team','uses':1},headers=H).json()['code']
    self.assertEqual(cl.post('/signup',data={'email':'a@b.test','team_name':'Acme','slug':'acme','invite':code}).status_code,200)
    r=cl.post('/signup/check',data={'t':self._link(cl,H)}); self.assertIn('setup code',r.text)
    teams=cl.get('/api/teams',headers=H).json()['teams']; self.assertEqual((teams[0]['slug'],teams[0]['plan']),('acme','team'))
    self.assertIn('not valid',cl.post('/signup',data={'email':'x@b.test','team_name':'Beta','slug':'beta','invite':code}).text)   # used up
 def test_rate_limited(self):
  with hosted_env():
   cl,H=client()
   with cl:
    cl.post('/api/settings',json={'signup_mode':'open'},headers=H)
    got=[cl.post('/signup',data={'email':'same@b.test','team_name':'Acme','slug':f'acme-{i}'}).status_code for i in range(5)]
    self.assertEqual(got[:3],[200,200,200]); self.assertEqual(got[3],429)

class HostedLimitTests(unittest.TestCase):
 def setUp(self):
  self.f=Path(tempfile.mkdtemp())/'limits.json'; self.e=env(AI_HOSTED_LIMITS=str(self.f)); self.e.__enter__()
 def tearDown(self): self.e.__exit__()
 def write(self,**doc):
  self.f.write_text(json.dumps({'suspended':False,'limits':{},**doc})); hosted_limits._cache.update(key=None,doc=None)
 def test_off_on_an_ordinary_hub(self):
  with env(AI_HOSTED_LIMITS=None):
   self.assertIsNone(hosted_limits.current())
   with store.connect() as c: self.assertEqual(hosted_limits.refusal(c,'projects'),'')
 def test_limits_refuse_one_more(self):
  with store.connect() as c: n=hosted_limits.count(c,'projects'); k=hosted_limits.count(c,'keys')
  self.write(limits={'max_projects':n+1,'max_keys':k})
  p=store.create_project('Hosted limit one')
  with self.assertRaisesRegex(ValueError,'plan allows'): store.create_project('Hosted limit two')
  with self.assertRaisesRegex(ValueError,'computer and app keys'): store.tokens_create('one key too many')
  with store.connect() as c: m=hosted_limits.count(c,'people')
  self.write(limits={'max_people':m})
  with self.assertRaisesRegex(ValueError,'people'): store.person_add('Hosted Person','member')
  self.write(limits={})
  save(p['id'],{'a.txt':'one'})
 def test_suspended_refuses_saves_but_reads_work(self):
  self.write()
  p=store.create_project('Hosted suspend'); save(p['id'],{'a.txt':'one'})
  self.write(suspended=True,reason='Paused for a test')
  with self.assertRaisesRegex(ValueError,'Paused for a test'): save(p['id'],{'a.txt':'two'})
  with self.assertRaisesRegex(ValueError,'Paused for a test'): store.create_project('Hosted suspend two')
  self.assertEqual(store.get_project(p['id'])['revision'],1)
 def test_over_storage_allows_removing_only(self):
  self.write()
  p=store.create_project('Hosted storage'); save(p['id'],{'a.txt':'one','b.txt':'two'})
  self.write(over_storage=True)
  with self.assertRaisesRegex(ValueError,'storage'): save(p['id'],{'c.txt':'three'})
  with self.assertRaisesRegex(ValueError,'storage'): save(p['id'],{'a.txt':'changed'})
  save(p['id'],deleted=['b.txt'])
  self.assertEqual(sorted(store.get_project(p['id'])['manifest']),['a.txt'])
 def test_unreadable_file_refuses(self):
  self.f.write_text('{not json')
  with self.assertRaisesRegex(ValueError,"can't read its limits"): store.create_project('Hosted unreadable')
