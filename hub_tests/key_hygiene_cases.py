"""Hub 1.51.0: key hygiene (hubstore/key_life.py, hubstore/key_hygiene.py; the Guard in server.py; me_key_rotate and me_keys_revoke_all in
hubweb/sso_ops.py; the app renewal in hubweb/oauth_store.py; client/aihub.py rotate_key; static/js/key-hygiene.js). Alerts are read as in
alerts_people_cases: nothing reaches a real service. Every test puts the key hygiene settings and tables back as it found them."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import contextlib, io
import store
from hubstore import key_hygiene as kh, key_life as kl, admins as _admins, access as _access
from hubstore.policy import Forbidden
from hub_tests.alerts_people_cases import AlertBase, SLACK
from hub_tests.sso_cases import SSOBase
from hub_tests.teamwork_users_cases import single
from hubweb import oauth_store, sso_ops, portal_login, operations, audit_web
__all__=['KeyLifeTests','KeyReplaceTests','KeyNetworkLimitTests','KeyRevokeAllTests','KeyHygienePersonTests','KeyHygieneWiringTests']
ROOT=Path(__file__).resolve().parents[1]
DAY=86400

def reset_hygiene():
 with store.connect() as c:
  c.execute("DELETE FROM meta WHERE key='key_hygiene'")
  for t in ('key_rotations','key_net_limits','key_use','key_life'): c.execute(f'DELETE FROM {t}')
 kh._nets_changed(); kh.key_use_forget()
def since_back(days,*keys):
 """Move the moment the longest life was set back by `days`, as if it had been set that long ago, and these keys' making with it (a key's
 life counts from the later of the two)."""
 with store.connect() as c:
  s=json.loads(c.execute("SELECT value FROM meta WHERE key='key_hygiene'").fetchone()[0]); s['since']-=days*DAY
  c.execute("UPDATE meta SET value=? WHERE key='key_hygiene'",(json.dumps(s),))
  for k in keys: c.execute('UPDATE tokens SET created=created-? WHERE id=?',(days*DAY,k))
def http_client():
 from starlette.testclient import TestClient
 import server
 return TestClient(server.app,follow_redirects=False,raise_server_exceptions=False)
def trail(op): return store.audit_trail_list(op=op,limit=50)['entries']

class Base(AlertBase):
 def setUp(self):
  super().setUp(); reset_hygiene(); self.addCleanup(reset_hygiene); self.addCleanup(single)
 def key(self,name,user=''): return store.tokens_create(f'{name} {self.t}',user)
 def app(self,name,user='',refresh='aor_x'):
  """An approved app's key and its renewal grant, as hubweb/oauth_store.py makes them."""
  app='oc_'+os.urandom(8).hex(); client='kh-'+self.t
  with store.connect() as c:
   c.execute('INSERT INTO tokens(id,label,hash,created) VALUES(?,?,?,?)',(app,f'Connector: {name} {self.t}',sha(app.encode()),time.time()))
   if user: c.execute('INSERT OR REPLACE INTO token_users VALUES(?,?,?)',(app,user,time.time()))
   c.execute('INSERT INTO oauth_grants VALUES(?,?,?,NULL,?,?,?)',(app,client,oauth_store._h(refresh),time.time()+30*DAY,'https://hub.test/ai/mcp',time.time()))
  return app,{'client_id':client}
 def row(self,id): return [k for k in store.tokens_list() if k['id']==id][0]

class KeyLifeTests(Base):
 def test_the_settings_check_their_values_and_peoples_settings_need_a_multi_user_hub(self):
  s=store.key_hygiene_settings()
  self.assertEqual((s['max_days'],s['app_max_days'],s['remind_days'],s['since'],s['multi']),(0,0,14,None,False)); self.assertNotIn('people_nets',s)
  for bad in (dict(max_days=-1),dict(max_days=3651),dict(max_days=1.5),dict(max_days=True),dict(max_days='30'),dict(remind_days=91),dict(app_max_days=-2)):
   with self.subTest(bad=bad), self.assertRaisesRegex(ValueError,'whole days'): store.key_hygiene_set(**bad)
  for bad in (dict(people_max_days=5),dict(people_nets=['203.0.113.0/24'])):
   with self.subTest(bad=bad), self.assertRaisesRegex(ValueError,'more than one person'): store.key_hygiene_set(**bad)
  before=time.time(); s=store.key_hygiene_set(max_days=90,remind_days=7)
  self.assertEqual((s['max_days'],s['app_max_days'],s['remind_days']),(90,0,7)); self.assertGreaterEqual(s['since'],before)
  self.assertEqual(store.key_hygiene_set(remind_days=10)['since'],s['since'])   # only a change of a longest life moves `since`
  self.assertGreater(store.key_hygiene_set(app_max_days=30)['since'],s['since']-1)
  self.assertIsNone(store.key_hygiene_set(max_days=0,app_max_days=0)['since'])
  store.hub_mode_set('multi')
  s=store.key_hygiene_set(people_max_days=30,people_nets=['203.0.113.9/24','LOCAL','203.0.113.0/24','2001:db8::1/48'])
  self.assertEqual((s['multi'],s['people_max_days'],s['people_nets']),(True,30,['203.0.113.0/24','local','2001:db8::/48']))
  for nets,why in ((['0.0.0.0/0'],'every address'),(['::/0'],'every address'),(['nope'],'not an address'),(['10.0.0.0/8']*0+[str(n) for n in range(21)],'up to 20'),
                   ('10.0.0.0/8','a list'),([''],'address or a range'),([7],'address or a range')):
   with self.subTest(nets=nets), self.assertRaisesRegex(ValueError,why): store.key_hygiene_set(people_nets=nets)
  single()
  s=store.key_hygiene_settings(); self.assertFalse(s['multi']); self.assertNotIn('people_max_days',s)
  with store.connect() as c: self.assertEqual((kl._kh(c)['people_max_days'],kl._kh(c)['people_nets']),(0,[]))   # kept, but nothing on a one-person hub
 def test_a_key_past_its_longest_life_is_turned_away_and_a_new_rule_counts_from_now(self):
  made=self.key('Old laptop')
  with store.connect() as c: c.execute('UPDATE tokens SET created=? WHERE id=?',(time.time()-400*DAY,made['id']))
  store.key_hygiene_set(max_days=30)
  self.assertEqual(store.token_auth(made['token'])[0],made['id'])   # a year-old key gets the whole new life: nothing stops at once
  with store.connect() as c:
   r=c.execute('SELECT id,created FROM tokens WHERE id=?',(made['id'],)).fetchone()
   self.assertEqual(kl._life_refusal(c,r,time.time()+29*DAY),'')
   self.assertIn('longest time a key may be used',kl._life_refusal(c,r,time.time()+31*DAY))
   self.assertEqual(kl._life_days(c,kl._kh(c),'ps_'+self.t),0)   # a person's team sign-in has its own limits
  since_back(31)
  device,status,why=store.token_auth(made['token']); self.assertEqual((device,status),(None,401)); self.assertIn('Replace key',why)
  self.assertEqual(self.row(made['id'])['replace_state'],'stopped')
  store.key_hygiene_set(max_days=0)
  self.assertEqual(store.token_auth(made['token'])[0],made['id'])   # off again: it works
  self.assertNotIn('replace_state',self.row(made['id']))
 def test_an_app_past_its_longest_life_must_connect_again(self):
  app,client=self.app('Claude',refresh='aor_first'); computer=self.key('Desk box')
  store.key_hygiene_set(app_max_days=30)
  body=oauth_store.refresh_token(client,'aor_first'); self.assertTrue(body['access_token'].startswith('aio_'))
  self.assertEqual(store.token_auth(body['access_token'])[0],app)
  with store.connect() as c: c.execute('UPDATE tokens SET created=created-? WHERE id IN (?,?)',(40*DAY,app,computer['id']))
  since_back(31)
  self.assertEqual(store.token_auth(computer['token'])[0],computer['id'])   # the apps' life is not the computers'
  self.assertIn('connect it again',store.token_auth(body['access_token'])[2])
  with self.assertRaisesRegex(oauth_store.OAuthError,'connect it again'): oauth_store.refresh_token(client,body['refresh_token'])
  with store.connect() as c:
   self.assertIsNone(c.execute('SELECT 1 FROM oauth_grants WHERE token_id=?',(app,)).fetchone())
   self.assertIsNone(c.execute('SELECT 1 FROM tokens WHERE id=?',(app,)).fetchone())
 def test_reminders_go_once_per_stage_and_a_computer_is_asked_to_replace_its_key_first(self):
  made=self.key('Lab box'); other=self.key('Spare box'); calls=[]
  store.key_hygiene_set(max_days=10,remind_days=3)
  with store.connect() as c: since=json.loads(c.execute("SELECT value FROM meta WHERE key='key_hygiene'").fetchone()[0])['since']
  with unittest.mock.patch.object(kh,'alert_key_due',lambda key,stage,left: calls.append((key,stage,round(left/DAY,1)))):
   mine=lambda: [x for x in calls if x[0]==made['id']]
   store.key_hygiene_tick(now=since+5*DAY); self.assertEqual(mine(),[])
   self.assertNotIn('rotate',store.device_register(made['id'],{'hostname':'lab'}))
   store.key_rotate(other['id'])   # a key being replaced is not reminded
   store.key_hygiene_tick(now=since+7.5*DAY); store.key_hygiene_tick(now=since+7.6*DAY)
   self.assertEqual(mine(),[(made['id'],1,2.5)])
   store.key_hygiene_tick(now=since+9.5*DAY); store.key_hygiene_tick(now=since+10.5*DAY); store.key_hygiene_tick(now=since+11*DAY)
   self.assertEqual(mine(),[(made['id'],1,2.5),(made['id'],2,0.5),(made['id'],3,-0.5)])
   self.assertEqual([x for x in calls if x[0]==other['id']],[])
   store.key_hygiene_set(remind_days=2)   # the reminders start again
   store.key_hygiene_tick(now=since+11*DAY); self.assertEqual(mine()[-1],(made['id'],3,-1.0))
  since_back(8.5,made['id'])   # 1.5 days left: inside the 3 days (reminder 2, plus 1) before the deadline when a computer replaces its own key
  self.assertTrue(store.device_register(made['id'],{'hostname':'lab'})['rotate'])
  s=store.key_hygiene_settings()
  self.assertIn(made['id'],[k['id'] for k in s['due']]); self.assertEqual(self.row(made['id'])['replace_state'],'due')
 def test_the_reminder_and_revoke_alerts(self):
  made=self.key('Lab box'); app,_=self.app('Claude'); self.on(['keys'])
  store.alert_key_due(made['id'],1,2.5*DAY); store.alert_key_due(made['id'],3,0); store.alert_key_due(app,2,0.4*DAY)
  t=self.t; got=self.texts(); self.assertTrue(got[0].endswith('|Open it>'),got); self.assertIn('#connections/computers/'+made['id'],got[0])   # 1.262.0: a link to that computer
  self.assertEqual([x.split('\n<')[0] for x in got],[
   f'Key due for replacement: Lab box {t}\nLab box {t} stops working in 2 days: it nears the longest life a key may have (Settings, Security, Key hygiene). Replace its key in Settings, Connections (Replace key), or run "aihub.py rotate-key" on that computer.',
   f'Key stopped: Lab box {t}\nLab box {t} stopped working: it reached the longest life a key may have (Settings, Security, Key hygiene). Replace its key in Settings, Connections (Replace key), or run "aihub.py rotate-key" on that computer.',
   f'App due for replacement: Claude {t}\nThe app Claude {t} stops working within a day: it nears the longest life a key may have (Settings, Security, Key hygiene). Connect the app again to keep using it.'])
  self.sent.clear(); store.alert_keys_revoked('Pat',2,'Ann (security admin)','')
  self.assertEqual([x.split('\n<')[0] for x in self.texts()],['All keys revoked: Pat\nAnn (security admin) revoked every key and app of Pat at once (2 in all). Computers sign in again with a code; apps connect again.'])
 def test_the_settings_list_computers_whose_client_cannot_replace_its_own_key(self):
  old,new,silent=self.key('Old client'),self.key('New client'),self.key('Never used')
  store.device_register(old['id'],{'hostname':'a','client':'aihub-1.21.0'}); store.device_register(new['id'],{'hostname':'b','client':'aihub-1.22.0'})
  listed=store.key_hygiene_settings()['old_clients']
  self.assertIn(old['label'],listed); self.assertNotIn(new['label'],listed); self.assertNotIn(silent['label'],listed)
  before=kh._client_before
  for client,want in (('aihub-1.21.0',True),('aihub-1.22.0',False),('aihub-1.23',False),('aihub-2',False),('',True),(None,True),('aihub-1.9.9',True)):
   self.assertEqual(before(client,kh.SELF_ROTATE_CLIENT),want,client)

class KeyReplaceTests(Base):
 def test_replacing_a_key_now_copies_its_settings_and_retires_the_old_one_soon_after_the_new_one_is_used(self):
  p=store.create_project('Key replace '+self.t)['id']; save(p,{'a.txt':'a\n'})
  made=self.key('Desk box'); old=made['id']
  store.home_set(p,old); store.key_policy(old,False,False); store.guardrail_key_set(old,{'per_minute':40})
  self.assertTrue(store.key_nets_set(old,['203.0.113.0/24'])['saved'])
  with store.connect() as c: self.assertTrue(c.execute("SELECT 1 FROM tasks WHERE target=? AND status='pending'",(old,)).fetchone())
  r=store.key_rotate(old); new=r['id']
  self.assertEqual((r['state'],r['label'],r['replaces']),('replaced',made['label'],old)); self.assertTrue(r['token'].startswith('aih_'))
  self.assertAlmostEqual(r['old_works_until'],time.time()+kh.KH_GRACE,delta=60)
  self.assertEqual(store.token_auth(r['token'])[0],new); self.assertEqual(store.token_auth(made['token'])[0],old)   # both work for now
  n,o=self.row(new),self.row(old)
  self.assertEqual((n['label'],n['can_publish'],n['homes'],n['networks'],n['replaces']),(made['label'],False,[p],['203.0.113.0/24'],old))
  self.assertEqual((o['replaced']['by'],o['replaced']['how'],o['replaced']['label']),(new,'portal',made['label']))
  with store.connect() as c: self.assertEqual(c.execute('SELECT COUNT(*) FROM guardrail_rules WHERE subject=?',(new,)).fetchone()[0],1)
  r2=store.key_rotate(old)   # the secret was lost before it was used: a second replacement takes the first one's place
  self.assertIsNone(store.token_auth(r['token'])[0]); new=r2['id']
  self.assertEqual(store.key_hygiene_tick()['retired'],0)
  store.key_use_seen(new,'198.51.100.7')
  with store.connect() as c: until=c.execute('SELECT grace_until FROM key_rotations WHERE old=?',(old,)).fetchone()[0]
  self.assertLessEqual(until,time.time()+kh.KH_AFTER_USE+1)
  self.assertEqual(store.key_hygiene_tick()['retired'],0)   # a request the old key started can still finish
  self.assertEqual(store.key_hygiene_tick(now=time.time()+kh.KH_AFTER_USE+5),dict(reminded=0,retired=1,dropped=0))
  self.assertEqual(store.token_auth(made['token'])[:2],(None,401)); self.assertEqual(store.token_auth(r2['token'])[0],new)
  with store.connect() as c:
   self.assertEqual(c.execute("SELECT target FROM tasks WHERE project=? AND status='pending'",(p,)).fetchone()[0],new)   # its work moved
   self.assertEqual([x[0] for x in c.execute('SELECT device FROM homes WHERE project=?',(p,))],[new])
  [e]=[e for e in trail('key_replaced') if e['key']==new]
  self.assertEqual((e['target'],e['detail']),(made['label'],{'old':old,'why':'the new key is in use'}))
  self.assertNotIn('replaces',self.row(new))
 def test_a_replacement_nobody_used_retires_the_old_key_when_its_grace_ends(self):
  made=self.key('Shelf box'); r=store.key_rotate(made['id'])
  self.assertEqual(store.key_hygiene_tick(now=time.time()+kh.KH_GRACE-60)['retired'],0)
  self.assertEqual(store.key_hygiene_tick(now=time.time()+kh.KH_GRACE+60)['retired'],1)
  self.assertIsNone(store.token_auth(made['token'])[0]); self.assertEqual(store.token_auth(r['token'])[0],r['id'])
  [e]=[e for e in trail('key_replaced') if e['key']==r['id']]; self.assertEqual(e['detail']['why'],'its grace period ended')
 def test_what_cannot_be_replaced(self):
  app,_=self.app('Claude'); made=self.key('Box')
  with self.assertRaisesRegex(ValueError,'never replaced'): store.key_rotate(app)
  with self.assertRaisesRegex(ValueError,'connected again'): store.key_rotate(app,mode='ask')
  with self.assertRaisesRegex(ValueError,'Unknown key'): store.key_rotate('nope')
  with self.assertRaisesRegex(ValueError,'mode'): store.key_rotate(made['id'],mode='later')
  store.key_rotate(made['id'])
  with self.assertRaisesRegex(ValueError,'already being replaced'): store.key_rotate(made['id'],mode='ask')
 def test_the_computer_replaces_its_own_key_when_asked_and_the_old_one_retires(self):
  http=http_client(); made=self.key('Lab box'); cfg=Path(tempfile.mkdtemp())/'config.json'
  cfg.write_text(json.dumps({'url':'https://hub.test/ai','token':made['token']}))
  def request(c,data,timeout,length=None):
   r=http.post('/api/rpc',content=data,headers={**client.auth_headers(c),'Content-Type':'application/json','X-AI-Request':'1','X-Real-IP':'198.51.100.30'})
   if r.status_code!=200: raise RuntimeError(r.json().get('error',r.text))
   return r.json()
  with unittest.mock.patch.object(client,'CONFIG',cfg), unittest.mock.patch.object(client,'_request',request):
   fp=client.fingerprint()   # inside the patch: with no machine id (a container) the fingerprint comes from the config's own seed
   self.assertNotIn('rotate',client.api('device_register',info={'hostname':'lab'}))
   self.assertEqual(store.key_rotate(made['id'],mode='ask'),dict(state='asked',id=made['id'],label=made['label']))
   self.assertTrue(self.row(made['id'])['replace_asked'])
   self.assertTrue(client.api('device_register',info={'hostname':'lab'})['rotate'])
   self.assertEqual(client.rotate_key(),made['label'])
   token=json.loads(cfg.read_text())['token']; self.assertNotEqual(token,made['token'])
   new=store.token_auth(token,fp)[0]; self.assertTrue(new)
   self.assertNotIn('rotate',client.api('device_register',info={'hostname':'lab'}))
  with store.connect() as c: g=c.execute('SELECT grace_until,how FROM key_rotations WHERE new=?',(new,)).fetchone()
  self.assertEqual(g['how'],'computer'); self.assertLessEqual(g['grace_until'],time.time()+kh.KH_AFTER_USE+1)   # the new key's first call
  self.assertEqual(store.token_auth(made['token'],fp)[0],made['id'])
  self.assertEqual(store.key_hygiene_tick(now=time.time()+kh.KH_AFTER_USE+5)['retired'],1)
  self.assertEqual(store.token_auth(made['token'],fp)[:2],(None,401))
  self.assertEqual(self.row(new)['last_address'],'198.51.100.30')
  [e]=[e for e in trail('key_rotate_own') if e['key']==made['id']]
  self.assertEqual((e['kind'],e['outcome']),('change','ok')); self.assertNotIn(token,json.dumps(e))   # recorded, never with the new secret
 def test_a_key_the_computer_made_but_never_used_is_dropped_and_asked_for_again(self):
  made=self.key('Flaky box'); store.key_rotate(made['id'],mode='ask')
  r=store.key_rotate_own(made['id'])
  self.assertNotIn('rotate',store.device_register(made['id'],{'hostname':'f'}))   # being replaced: not asked twice
  self.assertEqual(store.key_hygiene_tick(now=time.time()+kh.KH_SELF_GRACE+60),dict(reminded=0,retired=0,dropped=1))
  self.assertIsNone(store.token_auth(r['token'])[0]); self.assertEqual(store.token_auth(made['token'])[0],made['id'])
  self.assertTrue(store.device_register(made['id'],{'hostname':'f'})['rotate'])
  self.assertTrue([e for e in trail('key_replace_dropped') if e['key']==made['id']])
 def test_the_client_command(self):
  with unittest.mock.patch.object(client,'rotate_key',lambda: 'Lab box'), contextlib.redirect_stdout(io.StringIO()) as out:
   with unittest.mock.patch.object(sys,'argv',['aihub.py','rotate-key']): client.main()
  self.assertIn('New key saved for Lab box',out.getvalue())
  src=(ROOT/'client/aihubclient/receiver.py').read_text(encoding='utf-8'); self.assertIn("r.get('rotate')",src); self.assertIn('rotate_key()',src)

class KeyNetworkLimitTests(Base):
 def test_a_key_limited_to_networks_is_turned_away_elsewhere_and_its_last_use_is_kept(self):
  http=http_client(); made=self.key('Office box')
  call=lambda ip: http.post('/api/rpc',json={'op':'list_projects','args':{}},headers={'Authorization':'Bearer '+made['token'],'X-AI-Request':'1','X-Real-IP':ip})
  self.assertEqual(call('198.51.100.7').status_code,200)
  row=self.row(made['id']); self.assertEqual((row['last_address'],row['last_network']),('198.51.100.7','198.51.100.0/24')); self.assertEqual(row['networks'],[])
  r=store.key_nets_set(made['id'],['203.0.113.0/24'])
  self.assertFalse(r['saved']); self.assertIn('198.51.100.7',r['warning']); self.assertEqual(self.row(made['id'])['networks'],[])
  self.assertTrue(store.key_nets_set(made['id'],['203.0.113.0/24'],confirm=True)['saved'])
  r=call('198.51.100.7'); self.assertEqual(r.status_code,403); self.assertIn('may not be used from 198.51.100.7',r.json()['error'])
  self.assertTrue([e for e in trail('request_refused') if 'may not be used from 198.51.100.7' in json.dumps(e['detail'])])
  self.assertEqual(call('203.0.113.4').status_code,200)
  self.assertTrue(store.key_nets_set(made['id'],['local','anthropic'],confirm=True)['saved'])
  self.assertEqual(call('10.1.2.3').status_code,200); self.assertEqual(call('160.79.104.10').status_code,200); self.assertEqual(call('203.0.113.4').status_code,403)
  self.assertTrue(store.key_nets_set(made['id'],[])['saved']); self.assertEqual(call('198.51.100.7').status_code,200)
  for bad in (['0.0.0.0/0'],['nope'],'x'):
   with self.assertRaises(ValueError): store.key_nets_set(made['id'],bad)
  with self.assertRaisesRegex(ValueError,'Unknown key'): store.key_nets_set('nope',[])
 def test_peoples_keys_follow_the_peoples_networks_on_a_multi_user_hub(self):
  http=http_client(); store.hub_mode_set('multi'); u=store.person_add('Pat '+self.t,'member')['id']
  theirs=self.key('Pat laptop',u); mine=self.key('Owner box')
  call=lambda k,ip: http.post('/api/rpc',json={'op':'list_projects','args':{}},headers={'Authorization':'Bearer '+k['token'],'X-AI-Request':'1','X-Real-IP':ip}).status_code
  store.key_hygiene_set(people_nets=['203.0.113.0/24'])
  self.assertEqual((call(theirs,'198.51.100.7'),call(theirs,'203.0.113.8'),call(mine,'198.51.100.7')),(403,200,200))
  single(); kh._nets_changed()
  self.assertEqual(call(mine,'198.51.100.7'),200)
 def test_the_address_a_request_came_from(self):
  ip=store.key_request_ip
  self.assertEqual(ip('10.0.0.5','198.51.100.4'),'198.51.100.4')   # the hub's own proxy names the caller
  self.assertEqual(ip('198.51.100.9','203.0.113.1'),'198.51.100.9')   # anyone else's header is not believed
  self.assertEqual(ip('104.16.1.1','','192.0.2.44'),'192.0.2.44'); self.assertEqual(ip('198.51.100.9','','192.0.2.44'),'198.51.100.9')
  self.assertEqual(ip('testclient','203.0.113.5'),'203.0.113.5'); self.assertEqual(ip('',''),''); self.assertEqual(ip(None,'nonsense'),'')

class KeyRevokeAllTests(Base):
 def test_a_persons_keys_and_apps_go_at_once_and_they_stay_on_the_hub(self):
  self.on(['keys']); store.hub_mode_set('multi'); p=store.create_project('Revoke all '+self.t)['id']; save(p,{'a.txt':'a\n'})
  u=store.person_add('Pat '+self.t,'member')['id']; other=store.person_add('Sam '+self.t,'member')['id']
  laptop,desktop=self.key('Pat laptop',u),self.key('Pat desktop',u); app,_=self.app('Claude',u); sams=self.key('Sam laptop',other); mine=self.key('Owner box')
  store.home_set(p,desktop['id'])
  plan=store.keys_revoke_all(u)
  self.assertEqual((plan['state'],plan['name'],plan['count'],plan['portal']),('preview','Pat '+self.t,3,False))
  self.assertEqual((plan['computers'],plan['apps']),(sorted([laptop['label'],desktop['label']]),[f'Connector: Claude {self.t}']))
  self.assertEqual(plan['warnings'],[f'{desktop["label"]} deploys Revoke all {self.t}: deploys there stop until that computer is signed in again.'])
  self.assertEqual(store.token_auth(laptop['token'])[0],laptop['id'])   # a preview changes nothing
  done=store.keys_revoke_all(u,confirm=True)
  self.assertEqual((done['state'],done['revoked'],done['signed_out']),('revoked',3,False))
  for k in (laptop,desktop): self.assertIsNone(store.token_auth(k['token'])[0])
  for k in (sams,mine): self.assertTrue(store.token_auth(k['token'])[0])
  with store.connect() as c:
   self.assertIsNone(c.execute('SELECT 1 FROM tokens WHERE id=?',(app,)).fetchone()); self.assertIsNone(c.execute('SELECT 1 FROM oauth_grants WHERE token_id=?',(app,)).fetchone())
   self.assertIsNone(c.execute('SELECT disabled FROM users WHERE id=?',(u,)).fetchone()[0])   # not offboarded
  self.assertIn(f'All keys revoked: Pat {self.t}\nThe hub account revoked every key and app of Pat {self.t} at once (3 in all).',self.texts()[-1])
  single()
  with self.assertRaisesRegex(ValueError,'more than one person'): store.keys_revoke_all(u)
 def test_the_hub_accounts_own_keys_need_an_owner(self):
  a,b=self.key('Home box'),self.key('Travel box')
  plan=store.keys_revoke_all()
  self.assertEqual((plan['state'],plan['name']),('preview','the hub account')); self.assertLessEqual({a['label'],b['label']},set(plan['computers']))
  with self.assertRaises(Forbidden): store.keys_revoke_all('',_actor=dict(user='u',name='Ann',role='security',key='ps_x'))
  self.assertEqual(store.keys_revoke_all('',_actor=dict(user='u',name='Olu',role='owner',key='ps_y'))['state'],'preview')
  real=kh._held_keys
  with unittest.mock.patch.object(kh,'_held_keys',lambda c,user,portal=True: [k for k in real(c,user,portal) if k['label'].endswith(self.t)]):
   self.assertEqual(store.keys_revoke_all(confirm=True)['revoked'],2)   # only this test's keys, so the other tests keep theirs
  self.assertIsNone(store.token_auth(a['token'])[0]); self.assertIsNone(store.token_auth(b['token'])[0])
  with self.assertRaises(ValueError): store.keys_revoke_all(None)
  with self.assertRaises(ValueError): store.keys_revoke_all('',confirm='yes')
 def test_a_narrower_admin_never_acts_on_the_hub_accounts_or_an_admins_keys(self):
  made=self.key('Hub box'); actor=dict(user='u-'+self.t,name='Ann',role='security',key='ps_x')
  for op,args in (('key_rotate',dict(id=made['id'])),('key_nets_set',dict(id=made['id'],networks=[]))):
   with self.subTest(op=op), self.assertRaisesRegex(Forbidden,"hub account's own keys"): store.admin_preflight(actor,op,args)
  for role,op in (('security','key_hygiene_set'),('security','key_nets_set'),('security','keys_revoke_all'),('people','keys_revoke_all'),('people','key_rotate'),('auditor','key_hygiene_settings')):
   self.assertEqual(store.admin_refusal(role,op),'',(role,op))
  for role,op in (('auditor','key_hygiene_set'),('people','key_hygiene_set'),('people','key_nets_set'),('auditor','keys_revoke_all')):
   self.assertNotEqual(store.admin_refusal(role,op),'',(role,op))

class KeyHygienePersonTests(SSOBase):
 def setUp(self): super().setUp(); reset_hygiene(); self.addCleanup(reset_hygiene)
 def test_a_person_replaces_their_own_key_and_revokes_all_their_keys_but_stays_signed_in(self):
  token=self.session('kh-'+self.t); user=self.person('kh-'+self.t)
  a=self.me(token,'me_key_create',label='Pat laptop '+self.t).json(); b=self.me(token,'me_key_create',label='Pat desktop '+self.t).json()
  r=self.me(token,'me_key_rotate',id=a['id']); self.assertEqual(r.status_code,200,r.text); new=r.json()
  self.assertEqual((new['state'],new['label'],new['replaces']),('replaced',a['label'],a['id'])); self.assertEqual(store.token_auth(new['token'])[0],new['id'])
  keys={k['id']:k for k in self.me(token,'me_keys').json()['keys']}
  self.assertEqual(keys[a['id']]['replaced']['by'],new['id']); self.assertEqual(keys[new['id']]['replaces'],a['id'])
  mine=self.admin('tokens_create',label='Owner box '+self.t)
  self.assertNotEqual(self.me(token,'me_key_rotate',id=mine['id']).status_code,200)   # never another's key
  with store.connect() as c: c.execute('UPDATE sso_sessions SET fresh_until=0 WHERE user=?',(user,))
  r=self.me(token,'me_key_rotate',id=b['id']); self.assertEqual(r.status_code,403); self.assertTrue(r.json()['stepup'])   # a new secret needs a fresh sign-in
  plan=self.me(token,'me_keys_revoke_all').json(); self.assertEqual((plan['state'],plan['count']),('preview',3))
  done=self.me(token,'me_keys_revoke_all',confirm=True).json(); self.assertEqual((done['state'],done['revoked']),('revoked',3))
  self.assertEqual(self.me(token,'me_keys').json()['keys'],[]); self.assertEqual(self.me(token,'me_info').status_code,200)   # still signed in here
  self.assertTrue(store.token_auth(mine['token'])[0])
 def test_an_admin_revoking_all_of_a_persons_keys_signs_them_out_everywhere(self):
  token=self.session('kh2-'+self.t); user=self.person('kh2-'+self.t)
  self.me(token,'me_key_create',label='Pat laptop '+self.t)
  plan=self.admin('keys_revoke_all',user=user); self.assertEqual((plan['state'],plan['count'],plan['portal']),('preview',2,True))
  done=self.admin('keys_revoke_all',user=user,confirm=True); self.assertEqual((done['revoked'],done['signed_out']),(2,True))
  self.assertNotEqual(self.me(token,'me_info').status_code,200)
  with store.connect() as c: self.assertIsNone(c.execute('SELECT 1 FROM sso_sessions WHERE user=?',(user,)).fetchone())
  [e]=[e for e in self.trail('keys_revoke_all') if e['detail'].get('confirm') is True and e['target']==user]
  self.assertEqual((e['outcome'],e['detail'].get('revoked')),('ok',2))

class KeyHygieneWiringTests(unittest.TestCase):
 def test_the_calls_roles_and_pages(self):
  import server
  self.assertLessEqual({'key_hygiene_settings','key_hygiene_set','key_rotate','key_nets_set','keys_revoke_all'},set(operations.ADMIN))
  self.assertIn('key_hygiene_settings',operations.UNAUDITED); self.assertIs(operations.DEVICE['key_rotate_own'],store.key_rotate_own)
  self.assertIn('key_rotate_own',_access.READ_OPS); self.assertIn('key_rotate_own',audit_web._ACTS)
  self.assertLessEqual({'me_key_rotate','me_keys_revoke_all'},set(sso_ops.PERSON)); self.assertIn('me_key_rotate',sso_ops.PERSON_STEPUP)
  self.assertLessEqual({'key_hygiene_set','key_rotate','key_nets_set'},set(portal_login.STEPUP))
  self.assertLessEqual({'key_rotate','key_nets_set','keys_revoke_all'},_admins.ADMIN_ACTOR_OPS)
  self.assertGreaterEqual(tuple(int(x) for x in server.VERSION.split('.')),(1,51,0))
  self.assertFalse(kh._client_before(client.CLIENT,kh.SELF_ROTATE_CLIENT))
  self.assertIn('store.key_hygiene_tick()',(ROOT/'hubweb/maintenance.py').read_text(encoding='utf-8'))
  self.assertEqual([m.__name__ for m in store.MODULES].index('hubstore.key_life')+1,[m.__name__ for m in store.MODULES].index('hubstore.tokens'))
  js=(ROOT/'static/js/key-hygiene.js').read_text(encoding='utf-8'); self.assertNotIn('innerHTML',js); self.assertNotIn('eval(',js)
  for call in ('key_hygiene_settings','key_hygiene_set','key_rotate','key_nets_set','keys_revoke_all'): self.assertIn(call,js)
  self.assertIn('<script src="static/js/key-hygiene.js" defer></script>',(ROOT/'static/index.html').read_text(encoding='utf-8'))
  for page,calls in (('static/js/me.js',('me_key_rotate','me_keys_revoke_all')),('static/js/connections.js',('keyHygieneRow',)),('static/js/people.js',('keyHygienePersonButton',)),
                     ('static/js/settings-page.js',('keyHygieneBuild','keyHygieneLoad'))):
   text=(ROOT/page).read_text(encoding='utf-8')
   for call in calls: self.assertIn(call,text,page)
