"""Devices and computers: registration, enrollment, tasks, home devices."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)

class DeviceStoreTests(unittest.TestCase):
 def test_fingerprint_binds_on_first_use_and_is_enforced(self):
  t=store.tokens_create('fp'); fp,other=sha(b'machine-a'),sha(b'machine-b')
  self.assertEqual(store.token_auth(t['token'])[0],t['id'])  # issued before fingerprints / old client: still works while unbound
  self.assertEqual(store.token_auth(t['token'],fp)[0],t['id'])  # first fingerprint binds
  self.assertEqual(store.token_auth(t['token'],other)[1:],(403,'Device fingerprint mismatch: this key belongs to another computer'))
  self.assertEqual(store.token_auth(t['token'])[1],403)  # a bound key cannot be used by simply omitting the header
  self.assertEqual(store.token_auth(t['token'],fp)[0],t['id'])
  self.assertEqual(store.token_auth(t['token'],'not-a-hash')[1],400); self.assertEqual(store.token_auth('aih_nope',fp)[1],401)
  listed=[d for d in store.tokens_list() if d['id']==t['id']][0]; self.assertTrue(listed['bound']); self.assertEqual(listed['fingerprint'],fp[:12]); self.assertNotIn(fp,json.dumps(store.tokens_list()))
  store.device_unbind(t['id']); self.assertEqual(store.token_auth(t['token'],other)[0],t['id'])  # admin re-pairs a replacement computer
  self.assertEqual(store.token_auth(t['token'],fp)[1],403)
 def test_require_fingerprint_rejects_unbound_requests(self):
  t=store.tokens_create('strict'); store.REQUIRE_FINGERPRINT=True
  try: self.assertEqual(store.token_auth(t['token'])[1],403); self.assertEqual(store.token_auth(t['token'],sha(b'm'))[0],t['id'])
  finally: store.REQUIRE_FINGERPRINT=False
 def test_registered_info_is_listed_without_secrets(self):
  t=store.tokens_create('laptop'); store.device_register(t['id'],{'hostname':'thinkpad','platform':'Linux'})
  self.assertIn({'id':t['id'],'label':'laptop','last_seen':unittest.mock.ANY,'hostname':'thinkpad'},store.devices_list())
  with self.assertRaises(ValueError): store.device_register(t['id'],{'x':'y'*500})
  with self.assertRaises(ValueError): store.device_register('nobody',{})
 def test_checkpoints_queue_a_sync_only_for_home_devices_and_coalesce(self):
  p=store.create_project('homes')['id']; home,away=store.tokens_create('server')['id'],store.tokens_create('phone')['id']
  store.home_set(p,home); self.assertEqual(store.tasks_list(p),[])  # nothing to sync yet
  store.checkpoint(p,0,'one',files={'a.txt':encoded('1')}); store.checkpoint(p,1,'two',files={'a.txt':encoded('2')})
  tasks=store.tasks_list(p); self.assertEqual([(t['target'],t['kind'],t['revision'],t['status']) for t in tasks],[(home,'sync',2,'pending')])  # one task, newest revision
  self.assertEqual(store.tasks_claim(away),[])
  got=store.tasks_claim(home); self.assertEqual(len(got),1); self.assertEqual(got[0]['status'],'running'); self.assertEqual(store.tasks_claim(home),[])
  with self.assertRaises(ValueError): store.tasks_report(away,got[0]['id'],'done')  # only the addressed device may report
  with self.assertRaises(ValueError): store.tasks_report(home,got[0]['id'],'bogus')
  store.tasks_report(home,got[0]['id'],'done','x'*9000); self.assertEqual(len(store.tasks_list(p)[0]['result']),8000)
  with self.assertRaises(ValueError): store.tasks_report(home,got[0]['id'],'done')  # already finished
  store.checkpoint(p,2,'three',files={'a.txt':encoded('3')}); self.assertEqual(len(store.tasks_claim(home)),1)
  store.home_unset(p,home); store.checkpoint(p,3,'four',files={'a.txt':encoded('4')}); self.assertEqual(store.tasks_claim(home),[])
 def test_run_tasks_name_actions_only_and_unclaimed_work_is_reissued(self):
  p=store.create_project('actions')['id']; d=store.tokens_create('box')['id']
  for bad in ('', 'rm -rf /', 'a/b', 'x'*65): 
   with self.assertRaises(ValueError): store.task_create(p,d,'run',bad)
  with self.assertRaises(ValueError): store.task_create(p,d,'sync','name')
  with self.assertRaises(ValueError): store.task_create(p,d,'shell','x')
  with self.assertRaises(ValueError): store.task_create(p,'nobody','run','deploy')
  first=store.task_create(p,d,'run','deploy'); self.assertEqual(store.task_create(p,d,'run','deploy')['id'],first['id'])
  self.assertEqual(len(store.tasks_claim(d)),1)
  with store.connect() as c: c.execute('UPDATE tasks SET claimed=? WHERE id=?',(time.time()-store.CLAIM_TTL-5,first['id']))
  self.assertEqual([t['id'] for t in store.tasks_claim(d)],[first['id']])  # the agent that took it never reported
 def test_revoking_a_device_removes_its_homes_and_pending_work(self):
  p=store.create_project('revoke')['id']; d=store.tokens_create('gone')['id']; store.home_set(p,d); store.task_create(p,d,'run','x'); store.tokens_revoke(d)
  self.assertEqual(store.homes_list(p),[]); self.assertEqual(store.tasks_list(p,d),[])
class ComputerTests(unittest.TestCase):
 """One signature per computer; every key bound to it is one of that computer's clients."""
 def client(self,label,machine,info=None,enroll=True):
  t=store.tokens_create(label); self.assertEqual(store.token_auth(t['token'],sha(machine))[0],t['id'])
  if enroll: store.device_enroll(t['id'],info or {})
  elif info: store.device_register(t['id'],info)
  return t['id']
 def test_clients_with_one_signature_are_listed_under_one_computer(self):
  m=os.urandom(6); host='rig-'+m.hex(); pc='pc-'+sha(m)[:12]
  a=self.client('Claude '+host,m,{'hostname':host,'client':'aihub-1.3','agent':'claude','agents':'claude,codex'})
  r=store.device_enroll(b:=self.client('Codex '+host,m,enroll=False),{'hostname':host,'agent':'codex'})
  self.assertEqual((r['enrolled'],r['computer']['id'],r['computer']['name'],sorted(c['id'] for c in r['computer']['clients'])),(True,pc,host,sorted([a,b])))
  other=self.client('Elsewhere '+host,os.urandom(6),{'hostname':'far-'+host})
  listed={g['id']:g for g in store.computers_list()}; mine=listed[pc]
  self.assertEqual(([c['id'] for c in mine['clients']],mine['name'],mine['enrolled']),([a,b],host,True)); self.assertNotIn(other,[c['id'] for c in mine['clients']])
  self.assertEqual([(c['agent'],c['agents']) for c in mine['clients']],[('claude',['claude','codex']),('codex',[])])
  self.assertNotIn(sha(m),json.dumps(store.computers_list()))  # only the short id leaves the hub
  row=[t for t in store.tokens_list() if t['id']==a][0]; self.assertEqual((row['computer'],row['enrolled']),(pc,True))
  unbound=store.tokens_create('Loose '+host)['id']; alone=[g for g in store.computers_list() if [c['id'] for c in g['clients']]==[unbound]]
  self.assertEqual((alone[0]['id'],alone[0]['enrolled']),('',False))
 def test_old_clients_are_told_to_enroll_until_they_do(self):
  m=os.urandom(6); d=self.client('Old '+m.hex(),m,{'hostname':'old','client':'aihub-1.2'},enroll=False)
  self.assertIn('enroll',store.device_register(d,{'hostname':'old'})['notice']); self.assertIn('enroll',store.enroll_notice(d)); self.assertEqual(store.enroll_notice('web'),''); self.assertEqual(store.enroll_notice('oc_x'),'')
  self.assertFalse([g for g in store.computers_list() if g['id']=='pc-'+sha(m)[:12]][0]['enrolled'])
  with self.assertRaisesRegex(ValueError,'signature'): store.device_enroll(store.tokens_create('nofp')['id'],{})  # an unbound key has no computer to enroll under
  with self.assertRaises(ValueError): store.device_enroll(d,{'x':'y'*500})
  store.device_enroll(d,{'hostname':'old','agent':'claude'}); self.assertEqual(store.enroll_notice(d),''); self.assertNotIn('notice',store.device_register(d,{'hostname':'old'}))
  self.assertEqual([t for t in store.tokens_list() if t['id']==d][0]['info']['agent'],'claude')  # a later plain registration keeps the enrolled agents
  store.device_unbind(d); self.assertIn('enroll',store.enroll_notice(d))  # a replacement computer enrolls again
 def test_a_handoff_to_a_computer_reaches_each_of_its_clients_once(self):
  m,n=os.urandom(6),os.urandom(6); host='desk-'+m.hex(); pc='pc-'+sha(m)[:12]
  a=self.client('A '+host,m,{'hostname':host}); b=self.client('B '+host,m,{'hostname':host}); far=self.client('Far '+host,n,{'hostname':'lap-'+host})
  p=store.create_project('Computer handoff '+host)['id']; save(p,{'a':'1'}); pending=lambda d:[h['id'] for h in store.handoffs_pending(d) if h['project']==p]
  h=store.handoff_create(far,p,pc); self.assertEqual((h['to_device'],h['to_label']),(pc,host+' (computer, 2 clients)'))
  self.assertEqual((pending(a),pending(b),pending(far)),([h['id']],[h['id']],[]))
  self.assertEqual(store.handoff_claim(b,h['id'])['claimed_by'],b); self.assertEqual(pending(a),[])
  with self.assertRaises(ValueError): store.handoff_claim(a,h['id'])  # one client took it; the others do not open it too
  self.assertEqual(store.handoff_create(far,p,host.upper())['to_device'],pc)  # by hostname, case-insensitively
  self.assertEqual(store.handoff_create('web',p,pc)['to_device'],pc)
  for own in (pc,host):
   with self.assertRaisesRegex(ValueError,'this computer'): store.handoff_create(a,p,own)
  only=store.handoff_create(far,p,b); self.assertEqual((pending(a),pending(b)),([],[only['id']]))  # one client can still be addressed alone
  self.assertEqual(store.handoff_create(a,p,b)['to_device'],b)  # ... also from a sibling client on the same computer
  with self.assertRaises(ValueError): store.handoff_claim(far,store.handoff_create(far,p,pc)['id'])  # the sender's own computer is not a recipient
  twin=f'Twin {host}'; t1=self.client(twin,m); t2=self.client(twin,m); self.assertEqual(store.handoff_create(far,p,twin)['to_device'],pc)  # one name, one computer
  self.client(twin,n)
  with self.assertRaisesRegex(ValueError,'Several devices'): store.handoff_create(far,p,twin)
  self.client('C '+host,n,{'hostname':host})
  with self.assertRaisesRegex(ValueError,'Several computers'): store.handoff_create('web',p,host)
  with self.assertRaisesRegex(ValueError,'No device'): store.handoff_create(far,p,'pc-000000000000')
class DeviceServerTests(unittest.TestCase):
 def test_enrollment_over_http_and_the_reminder_for_old_clients(self):
  fp=sha(os.urandom(6)); a,ha=self.device('enr-a',fp); b,hb=self.device('enr-b',fp); p=store.create_project('enroll http')['id']
  self.rpc(ha,'list_projects'); self.rpc(hb,'list_projects')  # first contact binds both keys to the one signature
  got=self.rpc(ha,'get_project',project_id=p).json(); self.assertIn('aihub.py enroll',got['notice'])
  saved=self.rpc(ha,'checkpoint',project_id=p,base_revision=0,summary='s',files={'a':encoded('1')}).json(); self.assertEqual(saved['revision'],1); self.assertIn('notice',saved)
  r=self.rpc(ha,'device_enroll',info={'hostname':'box','agent':'claude'},device_id=b).json(); self.assertEqual((r['id'],r['computer']['id'],len(r['computer']['clients'])),(a,'pc-'+fp[:12],2))
  self.assertNotIn('notice',self.rpc(ha,'get_project',project_id=p).json()); self.assertIn('notice',self.rpc(hb,'get_project',project_id=p).json())
  self.assertNotIn('notice',self.http.post('/api/rpc',json={'op':'get_project','args':{'project_id':p}},headers=self.web_post).json())
  pcs=self.rpc(hb,'computers_list').json(); self.assertEqual([len(g['clients']) for g in pcs if g['id']=='pc-'+fp[:12]],[2]); self.assertNotIn(fp,json.dumps(pcs))
  self.assertEqual(self.http.post('/api/rpc',json={'op':'device_enroll','args':{'info':{}}},headers=self.web_post).status_code,400)  # the browser is not a device
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app); cls.web_post={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}
 def device(self,label,fp=None):
  t=store.tokens_create(label); h={'Authorization':'Bearer '+t['token']}
  if fp: h['X-AIHub-Fingerprint']=fp
  return t['id'],h
 def rpc(self,headers,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=headers)
 def test_portal_update_request_queues_one_update_task_per_recent_enrolled_client(self):
  fp=sha(os.urandom(6)); a,ha=self.device('upd-a',fp); b,hb=self.device('upd-b',fp); stale,hs=self.device('upd-stale',sha(os.urandom(6))); loose,_=self.device('upd-loose')
  for d,h in ((a,ha),(b,hb),(stale,hs)): self.rpc(h,'device_enroll',info={'hostname':'box'})
  store.device_restrict(b,True)
  with store.connect() as c: c.execute('UPDATE tokens SET last_seen=? WHERE id=?',(time.time()-40*86400,stale))
  self.assertEqual(self.rpc(ha,'update_request',include_kit=True).status_code,400)  # devices cannot ask every computer to update
  r=self.http.post('/api/rpc',json={'op':'update_request','args':{'include_kit':True}},headers=self.web_post); self.assertEqual(r.status_code,200)
  targets={t['target']:t for t in store.tasks_list(limit=200) if t['kind']=='update' and t['status']=='pending'}
  self.assertIn(a,targets); self.assertNotIn(b,targets); self.assertNotIn(stale,targets); self.assertNotIn(loose,targets)  # restricted, not seen for 30 days, never enrolled
  self.assertEqual((targets[a]['project'],targets[a]['name']),('','kit'))
  self.http.post('/api/rpc',json={'op':'update_request','args':{'include_kit':True}},headers=self.web_post)
  self.assertEqual(len([t for t in store.tasks_list(target=a) if t['kind']=='update' and t['status']=='pending']),1)  # a pending request is reused
  claimed=self.rpc(ha,'tasks_claim').json(); self.assertIn(('update','kit',''),[(t['kind'],t['name'],t['project']) for t in claimed])
  self.assertEqual(self.http.post('/api/rpc',json={'op':'update_request','args':{'include_kit':'yes'}},headers=self.web_post).status_code,400)
  latest=self.rpc(ha,'client_latest').json()['client']; self.assertTrue(latest.startswith('aihub-'))
  self.assertEqual(self.http.post('/api/rpc',json={'op':'hub_status','args':{}},headers=self.web_post).json()['client'],latest)
 def test_a_pinned_client_gets_no_update_notice_and_keeps_its_version(self):
  fp=sha(os.urandom(6)); a,ha=self.device('pin-a',fp); b,hb=self.device('pin-b',fp)
  pinned=self.rpc(ha,'device_enroll',info={'hostname':'pinbox','client':'aihub-1.2','client_pin':'aihub-1.2'}).json()
  self.assertTrue(pinned['latest_client'].startswith('aihub-')); self.assertNotIn('update',pinned)   # its owner chose to stay
  self.assertIn('update',self.rpc(hb,'device_enroll',info={'hostname':'pinbox','client':'aihub-1.2'}).json())
  self.assertNotIn('update',self.rpc(ha,'device_register',info={'hostname':'pinbox','client':'aihub-1.2','client_pin':'aihub-1.2'}).json())
  [pc]=[p for p in store.computers_list() if any(c['id']==a for c in p['clients'])]
  self.assertEqual({c['id']:c['client_pin'] for c in pc['clients']},{a:'aihub-1.2',b:''})
  queue=lambda kit: self.http.post('/api/rpc',json={'op':'update_request','args':{'include_kit':kit}},headers=self.web_post).json()
  pending=lambda: {t['target']:t['name'] for t in store.tasks_list(limit=500) if t['kind']=='update' and t['status']=='pending' and t['target'] in (a,b)}
  self.assertGreaterEqual(queue(False)['pinned'],1); self.assertEqual(pending(),{b:''})   # the client alone: the pinned one is left out
  queue(True); self.assertEqual(pending().get(a),'kit')   # with the Agent Kit it gets the task, keeps its client and runs the kit step
 def test_http_fingerprint_rules(self):
  fp=sha(b'http-a'); _,h=self.device('a',fp); self.assertEqual(self.rpc(h,'list_projects').status_code,200)
  self.assertEqual(self.rpc({'Authorization':h['Authorization']},'list_projects').status_code,403)  # stolen key, no fingerprint
  r=self.rpc({**h,'X-AIHub-Fingerprint':sha(b'http-b')},'list_projects'); self.assertEqual(r.status_code,403); self.assertIn('another computer',r.json()['error'])
  self.assertEqual(self.rpc({**h,'X-AIHub-Fingerprint':'zz'},'list_projects').status_code,400)
  self.assertEqual(self.http.get('/api/blob/'+sha(b'q'),headers={'Authorization':h['Authorization']}).status_code,403)
  self.assertEqual(self.rpc({'Authorization':'Bearer aih_wrong','X-AIHub-Fingerprint':fp},'list_projects').status_code,401)
 def test_device_operations_always_act_as_the_authenticated_device(self):
  a,ha=self.device('a1',sha(b'a1')); b,hb=self.device('b1',sha(b'b1')); p=store.create_project('spoof')['id']
  store.task_create(p,b,'run','deploy')
  self.assertEqual(self.rpc(ha,'tasks_claim',device_id=b).json(),[])  # a cannot claim b's work by naming it
  got=self.rpc(hb,'tasks_claim',device_id=a).json(); self.assertEqual([t['target'] for t in got],[b])
  self.assertEqual(self.rpc(ha,'tasks_report',task_id=got[0]['id'],status='done',device_id=b).status_code,400)
  self.assertEqual(self.rpc(hb,'tasks_report',task_id=got[0]['id'],status='failed',result='boom').status_code,200)
  self.assertEqual(self.http.post('/api/rpc',json={'op':'tasks_claim','args':{'device_id':b}},headers=self.web_post).status_code,400)  # browser admin is not a device
  self.assertEqual(self.rpc(ha,'home_set',project_id=p,device_id=a).status_code,400)  # admin-only
  self.assertEqual(self.rpc(ha,'home_claim',project_id=p,device_id=b).status_code,200); self.assertEqual(store.homes_list(p),[{'project':p,'device':a}])
  t=self.rpc(ha,'task_create',project_id=p,target=b,kind='run',name='ping',created_by='someone-else').json(); self.assertEqual([x['created_by'] for x in store.tasks_list(p) if x['id']==t['id']],[a])
  self.assertEqual(self.http.post('/api/rpc',json={'op':'home_set','args':{'project_id':p,'device_id':b}},headers=self.web_post).status_code,200)
  listed=self.http.post('/api/rpc',json={'op':'tokens_list','args':{}},headers=self.web_post).json(); self.assertTrue(all('token' not in d and 'hash' not in d for d in listed))

class DeviceBundleUrlTests(unittest.TestCase):
 def test_bundle_points_clients_at_the_hub_that_made_it(self):
  import base64 as b64, io as bio, unittest.mock as um, urllib.parse, zipfile as zf
  import device_bundle
  src=(Path(device_bundle.__file__).parent/'client'/'aihub.py').read_bytes()
  self.assertIn(device_bundle.CLIENT_DEFAULT.encode(),src)  # else the swap below would silently do nothing
  home=device_bundle.CLIENT_DEFAULT.rsplit('/ai',1)[0]; host=urllib.parse.urlsplit(home).netloc.encode()  # the default hub: a hub on this computer (hub 1.85.0)
  for origin in (home,'https://hub.example.net:8443'):
   with um.patch.object(device_bundle,'ORIGIN',origin): made=device_bundle.create_device_bundle('bundle-url')
   try:
    z=zf.ZipFile(bio.BytesIO(b64.b64decode(made['zip_base64']))); want=origin+'/ai'
    self.assertIn(f"default='{want}'",z.read('aihub.py').decode())
    self.assertIn(want+'/',z.read('SETUP.md').decode()); self.assertIn(f'Portal: {want}/',z.read('README.md').decode())
    if origin!=home:
     for name in z.namelist(): self.assertNotIn(host,z.read(name),name)
   finally: store.tokens_revoke(made['id'])
