"""Sharing a project between two hubs (hub 1.101.0, hubstore/peer_hubs.py, docs/peer-hubs.md).

Both hubs are this test hub: the host's project and the guest's project live side by side, and the guest reaches the host over the real
/api/rpc and /api/blob routes (a TestClient stands in for the network), so the host's keys, fingerprints and rules are the real ones."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)
__all__=["PeerHubsTests","PeerAddressTests"]

import store
from hubstore import peer_hubs as ph, approvals
from hubweb import operations, portal_login
from hub_tests.teamwork_users_cases import single

def rev(p): return store.get_project(p,history=False)['revision']
def files(p):
 got=store.get_project(p,history=False)
 return {path:b''.join(store.iter_blob(h)).decode() for path,h in got['manifest'].items()}
def last_meta(p): return store.get_project(p,history=True,history_limit=1)['history'][0]['metadata']

class PeerHubsTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app,raise_server_exceptions=False)
 def setUp(self):
  self.t=tag()
  self.host=store.create_project('Shared '+self.t)['id']
  save(self.host,{'app.py':'a\nb\nc\nd\ne\n','README.md':'hello\n','data/app.sqlite':'stays here\n'},summary='first on the host')
  self.guest=store.create_project('Linked '+self.t)['id']
  self.calls=[]; self.alerts=[]
  p=unittest.mock.patch.object(ph,'_peer_http',side_effect=self.transport); p.start(); self.addCleanup(p.stop)
  p=unittest.mock.patch.object(ph,'notify_event',side_effect=lambda *a,**k:self.alerts.append((a,k))); p.start(); self.addCleanup(p.stop)
  self.addCleanup(self.tidy)
 def tidy(self):
  for pid in (self.guest,self.host):
   with store.connect() as c:
    if c.execute('SELECT 1 FROM peer_links WHERE project=?',(pid,)).fetchone(): store.peer_link_remove(pid)
  for s in store.peer_shares_list(self.host): store.peer_share_remove(s['id'])
  single()
 def transport(self,method,url,headers,body,allow_local):
  """The network: the host's address is this hub (PUBLIC_ORIGIN https://hub.test, prefix /ai)."""
  self.assertTrue(url.startswith('https://hub.test/ai/'),url)
  path=url[len('https://hub.test/ai'):]; self.calls.append((method,path.split('?')[0]))
  r=self.http.request(method,path,content=body,headers=headers)
  return r.status_code,r.content
 def share(self,**kw): return store.peer_share_create(self.host,'Lab hub',**kw)
 def link(self,**kw):
  code=self.share(**{k:v for k,v in kw.items() if k=='can_send'})['code']
  return store.peer_link_set(self.guest,code=code,name='Office hub',**{k:v for k,v in kw.items() if k!='can_send'})
 def tick(self): return store.peer_link_sync_now(self.guest)

 def test_a_share_makes_a_limited_key_and_a_code_shown_once(self):
  s=self.share(can_send=False)
  self.assertTrue(s['code'].startswith('aihub-share-1.')); self.assertEqual(s['url'],'https://hub.test/ai')
  key=next(k for k in store.tokens_list() if k['id']==s['key'])
  self.assertEqual((key['restricted'],key['read_only'],key['can_publish'],sorted(key['grants'])),(True,True,False,[self.host]))
  listed=store.peer_shares_list(self.host)
  self.assertEqual([(x['name'],x['can_send'],x['revoked']) for x in listed],[('Lab hub',False,False)])
  self.assertNotIn('code',listed[0]); self.assertNotIn(s['code'].split('.',1)[1],json.dumps(store.peer_link_get(self.host)))
  self.assertTrue(store.peer_share_set(s['id'],True)['can_send'])
  store.peer_share_remove(s['id'])
  self.assertFalse(any(k['id']==s['key'] for k in store.tokens_list()))   # the key is revoked with it
  for op in ('peer_share_create','peer_link_set','peer_link_resolve'): self.assertIn(op,portal_login.STEPUP)
  for op in ('peer_share_create','peer_links_list','peer_link_sync_now'): self.assertIn(op,operations.ADMIN)
 def test_a_bad_or_unusable_code_keeps_nothing(self):
  with self.assertRaisesRegex(ValueError,'not a share code'): store.peer_link_set(self.guest,code='hello')
  with self.assertRaisesRegex(ValueError,'damaged'): store.peer_link_set(self.guest,code='aihub-share-1.!!!')
  s=self.share(); store.peer_share_remove(s['id'])
  with self.assertRaisesRegex(ValueError,'Could not open the shared project'): store.peer_link_set(self.guest,code=s['code'])
  self.assertFalse(store.peer_link_get(self.guest)['linked'])
 def test_linking_brings_the_project_in_and_private_files_never_cross(self):
  got=self.link()
  self.assertEqual((got['linked'],got['remote'],got['remote_name'],got['settings']['incoming']),(True,self.host,'Shared '+self.t,'apply'))
  self.tick()
  self.assertEqual(files(self.guest),{'app.py':'a\nb\nc\nd\ne\n','README.md':'hello\n'})   # data/app.sqlite stays on the host
  m=last_meta(self.guest)
  self.assertEqual(m['device'],'Hub: Office hub'); self.assertIn('first on the host',m['summary'])
  v=store.peer_link_get(self.guest); self.assertEqual((v['state'],v['fails'],v['received'],v['sent']),('on',0,1,0))
  r=rev(self.guest); h=rev(self.host); self.tick(); self.assertEqual((rev(self.guest),rev(self.host)),(r,h))   # nothing moves again
  self.assertNotIn(('GET','/api/blob/'+sha(b'stays here\n')),self.calls)
 def test_changes_go_both_ways_without_looping(self):
  self.link(); self.tick()
  save(self.guest,{'notes.md':'from the guest\n'},summary='guest notes')
  self.tick()
  self.assertEqual(files(self.host)['notes.md'],'from the guest\n')
  m=last_meta(self.host); self.assertIn('guest notes',m['summary']); self.assertTrue(m['device'].startswith('Hub: '))
  save(self.host,{'README.md':'hello again\n'},summary='host readme')
  self.tick()
  self.assertEqual(files(self.guest)['README.md'],'hello again\n'); self.assertIn('host readme',last_meta(self.guest)['summary'])
  self.assertNotIn('guest notes',last_meta(self.guest)['summary'])   # its own save is not brought back as news
  store.checkpoint(self.guest,rev(self.guest),'remove notes',deleted=['notes.md'])
  self.tick(); self.assertNotIn('notes.md',files(self.host))
  r=(rev(self.guest),rev(self.host)); self.tick(); self.tick(); self.assertEqual((rev(self.guest),rev(self.host)),r)
 def test_a_save_wakes_the_link(self):
  self.link(); self.tick()
  with store.connect() as c: c.execute('UPDATE peer_links SET next_try=? WHERE project=?',(time.time()+3600,self.guest))
  ph.PEER_WAKE.clear(); save(self.guest,{'x.txt':'x\n'})
  self.assertTrue(ph.PEER_WAKE.is_set()); self.assertEqual(store.peer_link_get(self.guest)['next_try'],0)
  self.assertEqual(store.peer_links_tick(),1); self.assertEqual(files(self.host)['x.txt'],'x\n')
 def test_different_lines_merge_and_the_same_lines_pause_until_one_side_is_kept(self):
  self.link(); self.tick()
  save(self.guest,{'app.py':'A\nb\nc\nd\ne\n'}); save(self.host,{'app.py':'a\nb\nc\nd\nE\n'})
  self.tick()
  self.assertEqual(files(self.guest)['app.py'],'A\nb\nc\nd\nE\n'); self.assertEqual(files(self.host)['app.py'],'A\nb\nc\nd\nE\n')
  save(self.guest,{'app.py':'one\nb\nc\nd\nE\n'}); save(self.host,{'app.py':'two\nb\nc\nd\nE\n'})
  v=self.tick()
  self.assertEqual((v['state'],v['why']),('paused','conflict')); self.assertEqual([c['path'] for c in v['conflicts']],['app.py'])
  self.assertIn('same lines',v['conflicts'][0]['why'])
  self.assertTrue(any('paused' in a[0][1] for a in self.alerts))
  with self.assertRaisesRegex(ValueError,'wait for your choice'): store.peer_link_pause(self.guest,False)
  v=store.peer_link_resolve(self.guest,'theirs')
  self.assertEqual((v['state'],v['conflicts']),('on',[])); self.assertEqual(files(self.guest)['app.py'],'two\nb\nc\nd\nE\n')
  save(self.guest,{'app.py':'three\nb\nc\nd\nE\n'}); save(self.host,{'app.py':'four\nb\nc\nd\nE\n'})
  self.tick(); store.peer_link_resolve(self.guest,'mine')
  self.assertEqual(files(self.host)['app.py'],'three\nb\nc\nd\nE\n')
 def test_a_side_set_to_win_settles_clashes_by_itself(self):
  self.link(settings={'on_conflict':'mine'}); self.tick()
  save(self.guest,{'app.py':'guest\n'}); save(self.host,{'app.py':'host\n'})
  self.assertEqual(self.tick()['state'],'on'); self.assertEqual(files(self.host)['app.py'],'guest\n')
 def test_review_holds_the_other_hubs_changes_for_a_yes(self):
  self.link(settings={'incoming':'review'}); self.tick()
  self.assertEqual(files(self.guest),{})
  v=store.peer_link_get(self.guest); self.assertEqual((v['pending']['count'],sorted(f[0] for f in v['pending']['files'])),(2,['README.md','app.py']))
  item=next(i for i in store.approvals_inbox()['waiting'] if i['kind']=='peer' and i['project']==self.guest)
  self.assertIn('Office hub',item['what'])
  save(self.guest,{'mine.txt':'mine\n'}); self.tick()
  self.assertEqual(files(self.host)['mine.txt'],'mine\n')   # this hub's own changes still go while its review waits
  item=next(i for i in store.approvals_inbox()['waiting'] if i['kind']=='peer' and i['project']==self.guest)   # still waiting, under the newer revision
  store.approval_approve(item['id'])
  self.tick(); self.assertEqual(files(self.guest)['README.md'],'hello\n')
  self.assertFalse(any(i['kind']=='peer' and i['project']==self.guest for i in store.approvals_inbox()['waiting']))
  save(self.host,{'README.md':'not this\n'}); self.tick()
  item=next(i for i in store.approvals_inbox()['waiting'] if i['kind']=='peer' and i['project']==self.guest)
  store.approval_decline(item['id']); self.tick(); self.tick()
  self.assertEqual(files(self.guest)['README.md'],'hello\n')
  self.assertFalse(any(i['kind']=='peer' and i['project']==self.guest for i in store.approvals_inbox()['waiting']))
 def test_a_receive_only_share_never_takes_the_guests_changes(self):
  self.link(can_send=False); self.tick()
  self.assertEqual(files(self.guest)['README.md'],'hello\n')
  h=rev(self.host); save(self.guest,{'try.txt':'no\n'}); self.tick()
  self.assertEqual(rev(self.host),h); self.assertFalse(store.peer_link_get(self.guest)['can_send'])
  save(self.host,{'README.md':'still comes\n'}); self.tick(); self.assertEqual(files(self.guest)['README.md'],'still comes\n')
 def test_direction_and_exclude_settings(self):
  self.link(settings={'direction':'receive','exclude':['docs/']}); self.tick()
  h=rev(self.host); save(self.guest,{'local.txt':'stays\n'}); self.tick(); self.assertEqual(rev(self.host),h)
  save(self.host,{'docs/big.md':'x\n','src.py':'y\n'}); self.tick()
  self.assertIn('src.py',files(self.guest)); self.assertNotIn('docs/big.md',files(self.guest))
  with self.assertRaisesRegex(ValueError,'direction'): store.peer_link_set(self.guest,settings={'direction':'sideways'})
  with self.assertRaisesRegex(ValueError,'poll'): store.peer_link_set(self.guest,settings={'poll':5})
 def test_a_removed_share_stops_the_link_and_alerts_at_once(self):
  self.link(); self.tick()
  for s in store.peer_shares_list(self.host): store.peer_share_remove(s['id'])
  save(self.guest,{'late.txt':'x\n'}); v=self.tick()
  self.assertEqual(v['fails'],1); self.assertIn('no longer accepts',v['last_error'])
  self.assertTrue(any('not working' in a[0][1] for a in self.alerts))
  self.assertGreater(v['next_try'],time.time()+20)
 def test_the_host_keeps_its_own_rules(self):
  self.link(); self.tick()
  key=store.peer_shares_list(self.host)[0]['key']
  store.guardrail_key_set(key,{'actions':[]})   # the host's guardrails apply to the share's key like any other key
  save(self.guest,{'blocked.txt':'x\n'}); v=self.tick()
  self.assertEqual(v['fails'],1); self.assertIn('Guardrail',v['last_error']); self.assertNotIn('blocked.txt',files(self.host))
  self.assertTrue(v['can_send'])   # a guardrail is not a read-only share: it is tried again
  store.guardrail_key_set(key,{'actions':None}); self.tick(); self.assertIn('blocked.txt',files(self.host))
 def test_the_other_hubs_changes_wait_for_a_yes_before_a_home_computer_gets_them(self):
  store.hub_mode_set('multi')
  home=store.tokens_create('home '+self.t)['id']; store.home_set(self.guest,home)
  self.link(settings={'incoming':'apply'})
  self.assertTrue(store.peer_link_get(self.guest)['settings']['hold_deploys'])   # on by default on a hub for more than one person
  self.tick()
  with store.connect() as c: t=c.execute("SELECT id,status,revision FROM tasks WHERE project=? AND target=? AND kind='sync'",(self.guest,home)).fetchone()
  self.assertEqual(t['status'],'held')
  item=next(i for i in store.approvals_inbox()['waiting'] if i['id']=='deploy:'+t['id'])
  self.assertIn('Office hub',item['peer']['note'])
  self.assertEqual(store.peer_link_get(self.guest)['held'],[t['id']])
  store.approval_approve(item['id'],t['revision'])
  with store.connect() as c: self.assertEqual(c.execute('SELECT status FROM tasks WHERE id=?',(t['id'],)).fetchone()[0],'pending')
  store.peer_links_tick(); self.assertEqual(store.peer_link_get(self.guest)['held'],[])
 def test_a_project_is_shared_or_linked_not_both(self):
  self.link()
  with self.assertRaisesRegex(ValueError,'linked to a project on another hub'): store.peer_share_create(self.guest,'x')
  with self.assertRaisesRegex(ValueError,'shared with another hub from here'): store.peer_link_set(self.host,code=self.share()['code'])

 def test_the_portal_shows_the_panel_and_the_approvals_kind(self):
  html=(ROOT/'static'/'index.html').read_text(encoding='utf-8')
  self.assertIn('id="peer-hubs-panel"',html); self.assertLess(html.index('static/js/peer-hubs.js'),html.index('static/js/handoffs.js'))
  self.assertIn('renderPeerHubs',(ROOT/'static'/'js'/'handoffs.js').read_text(encoding='utf-8'))
  self.assertIn("peer:['Other hub'",(ROOT/'static'/'js'/'approvals.js').read_text(encoding='utf-8'))
  js=(ROOT/'static'/'js'/'peer-hubs.js').read_text(encoding='utf-8')
  for op in ('peer_link_get','peer_link_set','peer_share_create','peer_share_set','peer_share_remove','peer_link_resolve','peer_link_pause','peer_link_sync_now','peer_link_remove'): self.assertIn(f"'{op}'",js)
  self.assertIn('peer',approvals.KINDS); self.assertIn('peers',store.NT_EVENTS)
  for role in ('auditor','security'): self.assertIn('peer_link_get',store.ROLE_OPS[role]); self.assertNotIn('peer_link_set',store.ROLE_OPS[role])

class PeerAddressTests(unittest.TestCase):
 def test_addresses_are_checked_like_a_webhooks(self):
  self.assertEqual(ph._peer_url('https://hub.example.org/ai/','')[:30],'https://hub.example.org/ai')
  for bad,why in (('http://hub.example.org/ai','https'),('https://127.0.0.1/ai','this computer'),('https://169.254.169.254/','link-local'),
                  ('https://10.0.0.5/ai','private network'),('https://u:p@hub.example.org','user name'),('ftp://x','https'),('https://localhost/ai','this computer')):
   with self.assertRaisesRegex(ValueError,why): ph._peer_url(bad,False)
  self.assertEqual(ph._peer_url('http://10.0.0.5/ai',True),'http://10.0.0.5/ai')
  with self.assertRaisesRegex(ValueError,'this computer'): ph._peer_url('https://127.0.0.1/ai',True)
  with unittest.mock.patch.dict(os.environ,{'AI_PEER_LOOPBACK':'1'}): self.assertEqual(ph._peer_url('http://127.0.0.1:8001/ai',False),'http://127.0.0.1:8001/ai')
