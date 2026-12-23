"""One approvals inbox (hub 1.43.0, hubstore/approvals.py): every deploy and removal that waits for the owner's yes in one list, decided in the
portal, with the rules that make them wait. The older settings keep working because the inbox reads and writes the same storage."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import hubstore.approvals as ap
from hubstore import notify as _nt, notify_events as _ne, notify_send as _ns
from hubweb import device_signin as ds, operations, portal_login
from hub_tests.policy_cases import _PolicyCase
from hub_tests.teamwork_users_cases import UsersBase, rev, single
from hubstore.policy import Forbidden
from hub_tests.notify_cases import DISCORD, SLACK
__all__=['ApprovalsTests','ApprovalsPeopleTests','ApprovalsAlertTests','ApprovalsServerTests']

def _rev(p): return store.get_project(p,history=False)['revision']
def _mine(p,kind=None): return [i for i in store.approvals_inbox()['waiting'] if i['project']==p and (kind is None or i['kind']==kind)]
def _decisions(p): return [d for d in store.approvals_inbox()['decided'] if d['project']==p]
def _trail(op): return store.audit_trail_list(op=op,limit=20)['entries']

class ApprovalsTests(_PolicyCase):
 def tearDown(self):
  super().tearDown()
  with store.connect() as c: c.execute('DELETE FROM approval_grants'); c.execute('DELETE FROM approval_rules')
 def guarded(self):
  p=store.create_project('Inbox '+tag())['id']; save(p,{'a.txt':'1\n','b.txt':'2\n','c.txt':'3\n'})
  store.approval_rule_set('removals','approve',project_id=p); return p

 def test_a_held_deploy_is_listed_and_approved_only_for_the_revision_seen(self):
  a,ha=self.key(); b,_=self.key(); p=store.create_project('Inbox deploy '+tag())['id']
  store.home_set(p,b); save(p,{'a':'0'})
  self.assertEqual(store.approval_rule_set('deploys','approve',project_id=p)['deploys']['projects'][-1]['mode'],'approve')
  self.ok(self.rpc(ha,'checkpoint',project_id=p,base_revision=1,summary='needs a look',files={'a':enc('1')}))
  [i]=_mine(p)
  self.assertEqual((i['kind'],i['revision'],i['summary'],i['decide']),('deploy',2,'needs a look',['approve','decline']))
  self.assertTrue(i['id'].startswith('deploy:')); self.assertIn('send revision 2 to ',i['what']); self.assertTrue(i['asked_by'].startswith('pol-'))   # the key's name, not its id
  self.assertNotIn(a,json.dumps(i))
  self.ok(self.rpc(ha,'checkpoint',project_id=p,base_revision=2,summary='on top',files={'a':enc('2')}))
  [i]=_mine(p); self.assertEqual(i['revision'],3)   # one deploy per computer: the newer save folds into it
  r=self.rpc(self.web,'approval_approve',id=i['id'],revision=2); self.assertEqual(r.status_code,409); self.assertIn('Conflict',r.json()['error'])
  self.assertEqual(len(_mine(p)),1)   # still waiting, and nothing recorded as decided
  got=self.ok(self.rpc(self.web,'approval_approve',id=i['id'],revision=3))
  self.assertEqual((got['decision'],got['kind'],got['project'],got['revision']),('approved','deploy',p,3))
  self.assertEqual(_mine(p),[]); self.assertEqual([t['revision'] for t in store.tasks_claim(b)],[3])
  [d]=_decisions(p); self.assertEqual((d['decision'],d['decided_by'],d['item']),('approved','You (portal)',i['id'])); self.assertIn('send revision 3',d['what'])
  e=_trail('approval_approve')[0]; self.assertEqual((e['project'],e['detail'].get('decision'),e['outcome']),(p,'approved','ok'))
  r=self.rpc(self.web,'approval_approve',id=i['id'],revision=3); self.assertIn('decided already',r.json()['error'])   # once only

 def test_a_declined_deploy_is_not_sent(self):
  a,ha=self.key(); b,_=self.key(); p=store.create_project('Inbox decline '+tag())['id']
  store.home_set(p,b); save(p,{'a':'0'}); store.approval_rule_set('deploys','approve',project_id=p)
  self.ok(self.rpc(ha,'checkpoint',project_id=p,base_revision=1,summary='no thanks',files={'a':enc('1')}))
  [i]=_mine(p); got=self.ok(self.rpc(self.web,'approval_decline',id=i['id']))
  self.assertEqual(got['decision'],'declined'); self.assertEqual(store.tasks_list(p)[0]['result'],'Declined in the portal')
  self.assertEqual(store.tasks_claim(b),[]); self.assertEqual(_mine(p),[])
  self.assertEqual(_trail('approval_decline')[0]['detail'].get('decision'),'declined')
  with self.assertRaisesRegex(ValueError,'decided already'): store.approval_decline(i['id'])

 def test_a_yes_to_a_removal_lets_only_that_key_remove_for_an_hour(self):
  p=self.guarded(); a,_=self.key(); b,_=self.key()
  for k,path in ((a,'c.txt'),(b,'b.txt')):
   with self.assertRaisesRegex(store.Forbidden,r'Settings, Approvals'): store.checkpoint(p,_rev(p),'drop',deleted=[path],auth=k)
  items=_mine(p,'removal'); self.assertEqual([i['what'] for i in items],['remove 1 file (c.txt)','remove 1 file (b.txt)'])   # oldest first
  self.assertEqual([(i['allow_minutes'],i['for_everyone']) for i in items],[(60,False)]*2)
  before=time.time(); got=store.approval_approve(items[0]['id'])
  self.assertGreaterEqual(got['allowed_until'],before+3600-1); self.assertFalse(got['for_everyone'])
  self.assertEqual([i['what'] for i in _mine(p,'removal')],['remove 1 file (b.txt)'])   # the other key still waits
  self.assertEqual(store.checkpoint(p,_rev(p),'drop',deleted=['c.txt'],auth=a)['revision'],2)
  with self.assertRaises(store.Forbidden): store.checkpoint(p,_rev(p),'drop',deleted=['b.txt'],auth=b)
  self.assertIsNone(store.removal_guard_get(p)['allowed_until'])   # no window opened for everyone
  with store.connect() as c: c.execute('UPDATE approval_grants SET until=? WHERE project=?',(time.time()-1,p))
  with self.assertRaises(store.Forbidden): store.checkpoint(p,_rev(p),'drop',deleted=['a.txt'],auth=a)   # the hour is over
  with self.assertRaises(store.Forbidden): store.checkpoint(p,_rev(p),'drop',deleted=['a.txt'],auth='other-key-'+tag())

 def test_an_ask_from_before_the_inbox_opens_the_projects_window(self):
  p=self.guarded(); a,_=self.key()
  with store.connect() as c: c.execute('INSERT INTO removal_asks(project,at,who,what) VALUES(?,?,?,?)',(p,time.time(),'Old key','remove 1 file (c.txt)'))   # no key column value
  [i]=_mine(p,'removal'); self.assertEqual((i['allow_minutes'],i['for_everyone'],i['asked_by']),(15,True,'Old key'))
  got=store.approval_approve(i['id']); self.assertTrue(got['for_everyone'])
  self.assertAlmostEqual(store.removal_guard_get(p)['allowed_until'],got['allowed_until'],delta=1)
  self.assertEqual(store.checkpoint(p,_rev(p),'drop',deleted=['c.txt'],auth=a)['revision'],2)   # any key, while the window is open

 def test_a_declined_removal_is_dismissed_and_the_key_stays_refused(self):
  p=self.guarded(); a,_=self.key()
  with self.assertRaises(store.Forbidden): store.checkpoint(p,_rev(p),'drop',deleted=['c.txt'],auth=a)
  [i]=_mine(p,'removal'); self.assertEqual(store.approval_decline(i['id'])['decision'],'declined')
  self.assertEqual(_mine(p),[]); self.assertEqual(store.removal_guard_get(p)['asks'],[])
  with self.assertRaises(store.Forbidden): store.checkpoint(p,_rev(p),'drop',deleted=['c.txt'],auth=a)
  self.assertEqual(len(_mine(p,'removal')),1)   # asking again lists it again
  with store.connect() as c: c.execute('UPDATE removal_asks SET at=? WHERE project=?',(time.time()-(ap.WAITING_DAYS+1)*86400,p))
  self.assertEqual(_mine(p),[])   # a week-old ask is history, not waiting

 def test_the_rules_are_the_older_settings_both_ways(self):
  p=store.create_project('Inbox rules '+tag())['id']; q=store.create_project('Inbox rules '+tag())['id']
  s=store.approvals_settings()
  self.assertEqual((s['mode'],s['deploys']['hub'],s['deploys']['choices'],s['removals']['pass_minutes']),('single','auto',['auto','approve','granted'],60))
  self.assertNotIn('people',s); self.assertNotIn('people_deploys',s)
  self.assertEqual(store.approval_rule_set('deploys','approve')['deploys']['hub'],'approve'); self.assertEqual(store.access_settings()['deploys'],'approve')
  store.approval_rule_set('deploys','granted',project_id=p); self.assertEqual(store.access_settings()['deploy_rules'][p],'granted')
  store.deploy_rule_set(q,'auto')   # the older operation shows in the inbox's settings
  got={r['project']:r['mode'] for r in store.approvals_settings()['deploys']['projects']}; self.assertEqual((got[p],got[q]),('granted','auto'))
  s=store.approval_rule_set('removals','approve',project_id=p)
  self.assertIn(p,[r['project'] for r in s['removals']['projects']]); self.assertTrue(store.removal_guard_get(p)['on'])
  store.removal_guard_set(q,True); self.assertIn(q,[r['project'] for r in store.approvals_settings()['removals']['projects']])
  store.removal_allow(q,15); self.assertIsNotNone(next(r for r in store.approvals_settings()['removals']['projects'] if r['project']==q)['allowed_until'])
  store.approval_rule_set('removals','',project_id=p); self.assertFalse(store.removal_guard_get(p)['on'])
  store.approval_rule_set('deploys','',project_id=p); store.approval_rule_set('deploys','auto')
  self.assertNotIn(p,store.access_settings()['deploy_rules']); self.assertEqual(store.access_settings()['deploys'],'auto')

 def test_bad_values_are_refused(self):
  p=store.create_project('Inbox bad '+tag())['id']
  for args,why in ((('everything','approve'),'kind must be'),(('deploys','sometimes'),'auto, approve or granted'),(('deploys',1),'text'),
                   (('removals','approve'),'give a project_id'),(('removals','granted',p),'approve, or empty'),(('deploys','approve','no-such-'+tag()),'Project not found'),
                   (('people_deploys','approve',p),'one rule'),(('people_deploys','rule'),'multi-user setting'),(('deploys','approve','','someone'),'more than one person')):
   with self.subTest(args=args), self.assertRaisesRegex(ValueError,why): store.approval_rule_set(*args)
  with self.assertRaisesRegex(ValueError,'not both'): store.approval_rule_set('deploys','approve',project_id=p,person='x')
  for bad,why in (('nothing','Name an item'),('deploy:','Name an item'),('vote:1','Name an item'),(5,'Name an item'),('removal:abc','decided already'),
                  ('removal:999999999','decided already'),('deploy:no-such-task','decided already'),('signin:abcdef123456','code its screen shows')):
   with self.subTest(id=bad):
    with self.assertRaisesRegex(ValueError,why): store.approval_approve(bad)
    with self.assertRaisesRegex(ValueError,why): store.approval_decline(bad)

 def test_computers_asking_to_sign_in_are_listed_without_their_codes(self):
  fp=sha(os.urandom(8)); got=ds.request_code({'hostname':'inbox-pc','platform':'Linux-6.1','client':'aihub-1.20'},fp,'198.51.100.'+str(int(tag(),16)%250))
  try:
   [i]=[w for w in store.approvals_inbox()['waiting'] if w['kind']=='signin' and w['asked_by']=='inbox-pc']
   self.assertEqual((i['decide'],i['project']),([],'')); self.assertIn('sign in as a new computer: inbox-pc',i['what']); self.assertGreater(i['expires_in'],0)
   view=json.dumps(store.approvals_inbox())
   for secret in (got['user_code'],got['user_code'].replace('-',''),got['device_code']): self.assertNotIn(secret,view)
   with self.assertRaisesRegex(ValueError,'code its screen shows'): store.approval_approve(i['id'])
   broken=ap.SOURCES['signin']; ap.SOURCES['signin']=lambda: 1/0
   try: self.assertIsInstance(store.approvals_inbox()['waiting'],list)   # a source that fails leaves the rest working
   finally: ap.SOURCES['signin']=broken
  finally: ds.device_code_deny(got['user_code'])
  self.assertEqual([w for w in store.approvals_inbox()['waiting'] if w['kind']=='signin' and w['asked_by']=='inbox-pc'],[])

 def test_the_count_alert_and_project_delete(self):
  p=self.guarded(); a,_=self.key()
  with store.connect() as c: before=ap.waiting_count(c)
  with self.assertRaises(store.Forbidden): store.checkpoint(p,_rev(p),'drop',deleted=['c.txt'],auth=a)
  with store.connect() as c: self.assertEqual(ap.waiting_count(c),before+1)
  self.assertGreaterEqual(store.approvals_settings()['waiting'],1)
  store.approval_approve(_mine(p)[0]['id'])
  with store.connect() as c: self.assertEqual(c.execute('SELECT count(*) FROM approval_grants WHERE project=?',(p,)).fetchone()[0],1)
  self.assertEqual(len(_decisions(p)),1)
  store.project_delete(p,p)
  with store.connect() as c:
   for table in ('approval_grants','approval_decisions'): self.assertIsNone(c.execute(f'SELECT 1 FROM {table} WHERE project=?',(p,)).fetchone(),table)

 def test_decisions_are_capped(self):
  p=self.guarded(); a,_=self.key()
  with store.connect() as c:
   c.executemany('INSERT INTO approval_decisions(at,kind,project,item,what,asked_by,decided_by,decision) VALUES(?,?,?,?,?,?,?,?)',
                 [(time.time()-1000+i,'removal',p,f'removal:{i}','remove','Old','You (portal)','declined') for i in range(ap.DECISIONS_KEPT+5)])
  with self.assertRaises(store.Forbidden): store.checkpoint(p,_rev(p),'drop',deleted=['c.txt'],auth=a)
  store.approval_decline(_mine(p)[0]['id'])
  with store.connect() as c: self.assertLessEqual(c.execute('SELECT count(*) FROM approval_decisions').fetchone()[0],ap.DECISIONS_KEPT)
  got=store.approvals_inbox()['decided']; self.assertEqual(len(got),ap.DECISIONS_SHOWN); self.assertEqual(got[0]['decision'],'declined')
  self.assertEqual(got[0]['what'],'remove 1 file (c.txt)')   # newest first
  with store.connect() as c: c.execute('DELETE FROM approval_decisions WHERE project=?',(p,))

class ApprovalsPeopleTests(UsersBase):
 """A hub for more than one person: the owner may make one person's deploys or removals always wait."""
 def tearDown(self):
  with store.connect() as c: c.execute('DELETE FROM approval_rules'); c.execute('DELETE FROM approval_grants')
  super().tearDown()
 def test_one_persons_deploys_can_always_wait(self):
  store.home_set(self.p,self.s)   # Sam's own computer: Sam's saves go there at once
  store.checkpoint(self.p,rev(self.p),'sam saves',files={'a.txt':enc('x\n')},auth=self.s)
  self.assertEqual(_mine(self.p,'deploy'),[])
  s=store.approval_rule_set('deploys','approve',person=self.sam['id'])
  self.assertEqual(s['mode'],'multi'); people={x['id']:x for x in s['people']}
  self.assertEqual((people[self.sam['id']]['deploys'],people[self.sam['id']]['removals'],people[self.mia['id']]['deploys']),('approve','','') )
  store.checkpoint(self.p,rev(self.p),'sam again',files={'a.txt':enc('y\n')},auth=self.s)
  [i]=_mine(self.p,'deploy'); self.assertIn(self.sam['name'],i['asked_by'])
  with store.connect() as c:
   self.assertFalse(ap.person_waits(c,self.o,'deploys')); self.assertFalse(ap.person_waits(c,'web','deploys'))   # never the owner's own keys or the portal
   self.assertTrue(ap.person_waits(c,self.s,'deploys')); self.assertFalse(ap.person_waits(c,self.m,'deploys'))
  store.approval_decline(i['id']); store.approval_rule_set('deploys','',person=self.sam['id'])
  store.checkpoint(self.p,rev(self.p),'sam third',files={'a.txt':enc('z\n')},auth=self.s)
  self.assertEqual(_mine(self.p,'deploy'),[])
 def test_one_persons_removals_can_always_wait(self):
  store.approval_rule_set('removals','approve',person=self.sam['id'])
  self.assertFalse(store.removal_guard_get(self.p)['on'])   # the project's own rule is unchanged
  with self.assertRaisesRegex(Forbidden,"owner's yes"): store.checkpoint(self.p,rev(self.p),'drop',deleted=['b.txt'],auth=self.s)
  self.assertEqual(store.checkpoint(self.p,rev(self.p),'mia drops',deleted=['b.txt'],auth=self.m)['revision'],rev(self.p))   # Mia has no such rule
  save(self.p,{'b.txt':'b\n'})
  [i]=_mine(self.p,'removal'); self.assertIn(self.sam['name'],i['asked_by'])
  store.approval_approve(i['id'])
  self.assertEqual(store.checkpoint(self.p,rev(self.p),'drop',deleted=['b.txt'],auth=self.s)['revision'],rev(self.p))
 def test_the_people_rule_and_bad_values(self):
  s=store.approval_rule_set('people_deploys','rule'); self.assertEqual(s['people_deploys'],'rule')
  self.assertEqual(store.teamwork_settings()['settings']['people_deploys'],'rule')
  self.assertEqual(store.approval_rule_set('people_deploys','approve')['people_deploys'],'approve')
  with self.assertRaisesRegex(ValueError,'No such person'): store.approval_rule_set('deploys','approve',person='nobody-'+self.t)
  with self.assertRaisesRegex(ValueError,'approve, or empty'): store.approval_rule_set('removals','granted',person=self.sam['id'])
  store.approval_rule_set('deploys','approve',person=self.sam['id']); single()
  with store.connect() as c: self.assertFalse(ap.person_waits(c,self.s,'deploys'))   # a one-person hub has no such rules
  with self.assertRaisesRegex(ValueError,'multi-user'): store.approval_rule_set('removals','approve',person=self.sam['id'])
  self.assertNotIn('people',store.approvals_settings())

class ApprovalsAlertTests(unittest.TestCase):
 """The approvals alert: on by default for every destination; one that chose only the older removal alert still gets removals, once."""
 def setUp(self):
  self.reset(); self.sent=[]
  def post(url,data,headers): self.sent.append((url,json.loads(data))); return 204
  patch=unittest.mock.patch.object(_ns,'_nt_post',post); patch.start(); self.addCleanup(patch.stop); self.addCleanup(self.reset)
 def reset(self):
  _ns.notify_flush(5); store.notify_configure(enabled=False,contact='')
  with store.connect() as c: c.execute('DELETE FROM notify_targets'); c.execute("DELETE FROM meta WHERE key='access_policy'"); c.execute('DELETE FROM deploy_rules')
  _ns._NT_SENT.clear(); _ne._NT_ASKED.clear(); _nt._nt_forget()
 def flush(self): self.assertTrue(_ns.notify_flush(5))
 def test_the_event_is_a_default_one(self):
  self.assertIn('approvals',_nt.NT_EVENTS); self.assertIn('approvals',_nt._nt_events(None)); self.assertNotIn('approvals',_nt.NT_OPT_IN)
 def test_removals_and_deploys_alert_the_places_that_chose_them_once(self):
  store.notify_webhook_add('discord',DISCORD,events=['removal_asked']); store.notify_webhook_add('slack',SLACK,events=['approvals','removal_asked'])
  store.notify_configure(enabled=True)
  self.assertEqual(store.approvals_settings()['alerts'],{'on':True,'destinations':2})
  p=store.create_project('Alert '+tag())['id']; save(p,{'a.txt':'1','b.txt':'2'}); store.removal_guard_set(p,True); k=store.tokens_create('Alert key '+tag())
  with self.assertRaises(store.Forbidden): store.checkpoint(p,_rev(p),'drop',deleted=['b.txt'],auth=k['id'])
  self.flush()
  self.assertEqual(sorted(u for u,_ in self.sent),sorted([DISCORD,SLACK]))   # once each, though Slack chose both events
  [(_,m)]=[x for x in self.sent if x[0]==SLACK]; self.assertIn('Removal needs your yes',json.dumps(m)); self.assertIn('Settings, Approvals',json.dumps(m))
  self.sent.clear(); b=store.tokens_create('Alert home '+tag()); store.home_set(p,b['id']); store.deploy_rule_set(p,'approve')
  store.checkpoint(p,_rev(p),'held',files={'a.txt':enc('2')},auth=k['id']); store.checkpoint(p,_rev(p),'held again',files={'a.txt':enc('3')},auth=k['id'])
  self.flush()
  self.assertEqual([u for u,_ in self.sent],[SLACK])   # the deploy alert only where approvals was chosen, and once for the folded saves
  self.assertIn('Deploy waits for your yes',json.dumps(self.sent[0][1]))
  with store.connect() as c: c.execute("UPDATE tasks SET status='skipped' WHERE status='held' AND project=?",(p,))

class ApprovalsServerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  from hubweb import login_creds as lc
  import server
  cls.server=server; cls.http=TestClient(server.app,raise_server_exceptions=False)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':lc.ORIGIN}
 def rpc(self,headers,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=headers)
 def test_only_the_portal_decides_and_a_yes_needs_a_fresh_sign_in(self):
  self.assertGreaterEqual(tuple(map(int,self.server.VERSION.split('.'))),(1,43,0))
  ops=('approvals_inbox','approvals_settings','approval_approve','approval_decline','approval_rule_set')
  for op in ops: self.assertIn(op,operations.ADMIN); self.assertNotIn(op,operations.OPS); self.assertNotIn(op,operations.DEVICE)
  self.assertEqual({op for op in ops if op in operations.UNAUDITED},{'approvals_inbox','approvals_settings'})
  self.assertTrue({'approval_approve','approval_rule_set'}<=portal_login.STEPUP); self.assertNotIn('approval_decline',portal_login.STEPUP)
  key=store.tokens_create('Inbox http '+tag()); h={'Authorization':'Bearer '+key['token']}
  for op in ops:
   r=self.rpc(h,op); self.assertEqual((r.status_code,r.json()),(400,{'error':'Unknown operation'}),op)
  r=self.rpc(self.web,'approvals_inbox'); self.assertEqual(r.status_code,200,r.text); self.assertEqual(set(r.json()),{'waiting','by_itself','decided','decided_more','count'})
  r=self.rpc(self.web,'approval_rule_set',kind='nothing'); self.assertEqual(r.status_code,400)
 def test_the_portal_has_the_tab(self):
  html=(ROOT/'static/index.html').read_text()
  self.assertLess(html.index('static/js/guardrails.js'),html.index('static/js/approvals.js')); self.assertLess(html.index('static/js/approvals.js'),html.index('static/js/settings-page.js'))
  js=(ROOT/'static/js/approvals.js').read_text()
  for call in ("api('approvals_inbox'","api('approvals_settings'","api('approval_approve'","api('approval_decline'","api('approval_rule_set'"): self.assertIn(call,js)
  import re
  names=set(re.findall(r'^(?:function|const|let|var)\s+([A-Za-z_$][\w$]*)',js,re.M))
  self.assertTrue(names); self.assertEqual({n for n in names if not n.lower().startswith('approvals')},set())   # one prefix: the portal's scripts share one namespace
  self.assertIn("['approvals','Approvals']",(ROOT/'static/js/settings-page.js').read_text())
  self.assertIn("'approvals'",(ROOT/'static/sw.js').read_text())
