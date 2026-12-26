"""Updates from GitHub as the hub sees them (hub 1.48.0; hubstore/updates.py, update_bridge.py). The updater on the hub's computer reports
what it found and did through the bridge and reads back what the owner chose; the portal decides in Settings, Updates and, on a multi-user
hub, through the approvals inbox. The updater itself is tested in release/template/updater/tests (hub_tests/updater_cases.py runs them)."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import io, json, os, unittest, unittest.mock
import store, update_bridge
from hubstore import admins, approvals, notify, notify_send, updates as up
from hubweb import operations, portal_login
from hub_tests.policy_cases import _PolicyCase
from hub_tests.teamwork_users_cases import single
__all__=['UpdatesTests','UpdatesMultiTests','UpdatesBridgeTests']

def target(tag_='v1.49.0',version='1.49.0',kind='release'):
 return dict(key=f'{kind}:{tag_}',kind=kind,ref=tag_,commit='c0ffee',name=tag_,version=dict(version=version,client='aihub-1.22.0'))
def checked(available=True,t=None):
 return store.bridge_report(dict(event='checked',available=available,target=t or target(),installed=dict(version='1.48.0'),
                                 source=dict(repo='someone/AI-Hub',source='releases',branch='main',install='archive')))
def items(): return [i for i in store.approvals_inbox()['waiting'] if i['kind']=='update']
def requests():
 with store.connect() as c: return [dict(r) for r in c.execute('SELECT id,target_key,state,decided_by FROM hub_update_requests ORDER BY created')]

class _UpdatesBase(_PolicyCase):
 def setUp(self):
  self.sent=[]
  p=unittest.mock.patch.object(notify_send,'notify_event',lambda event,title,body='',also=(),open='': self.sent.append((event,title,body,also)) or True)
  p.start(); self.addCleanup(p.stop)
 def tearDown(self):
  super().tearDown(); single()
  with store.connect() as c:
   for t in ('hub_update_requests','hub_update_reports'): c.execute(f'DELETE FROM {t}')
   c.execute("DELETE FROM meta WHERE key IN ('updates','updates_state')"); c.execute("DELETE FROM approval_decisions WHERE kind='update'")

class UpdatesTests(_UpdatesBase):
 def test_the_page_knows_the_running_version_without_an_updater(self):   # 1.307.0
  from hubstore.release_notes import _rel_current
  self.assertTrue(_rel_current()); self.assertEqual(store.updates_status()['version'],_rel_current())
 def test_an_update_found_waits_in_the_inbox_and_installs_once_approved(self):
  self.assertEqual(self.ok(self.rpc(self.web,'updates_status'))['updater']['seen'],None)   # no updater has talked to the hub yet
  answer=checked()
  self.assertEqual((answer['approved'],answer['check_now'],answer['mode']),(None,False,'single'))
  [i]=items(); self.assertEqual((i['what'],i['project_name'],i['summary']),('install v1.49.0','This hub','from github.com/someone/AI-Hub'))
  self.assertEqual([s[:2] for s in self.sent],[('updates','An update is ready')]); self.assertIn('approvals',self.sent[0][3])
  st=self.ok(self.rpc(self.web,'updates_status'))
  self.assertEqual((st['available']['key'],st['request']['state'],st['updater']['installed']['version'],st['updater']['source']['repo']),
                   ('release:v1.49.0','waiting','1.48.0','someone/AI-Hub'))
  self.assertFalse(st['updater']['late'])
  checked(); self.assertEqual(len(requests()),1)   # the next check keeps the same request
  got=self.ok(self.rpc(self.web,'approval_approve',id=i['id']))
  self.assertEqual((got['kind'],got['decision']),('update','approved')); self.assertEqual(items(),[])
  state=store.bridge_state()['approved']; self.assertEqual((state['target'],state['prefer'],state['choices']),('release:v1.49.0','',{}))
  store.bridge_report(dict(event='installing',target=target(),request=state['id']))
  self.assertEqual(requests()[0]['state'],'installing')
  store.bridge_report(dict(event='installed',target=target(),request=state['id'],summary=dict(updated=3,kept=1)))
  self.assertEqual(requests()[0]['state'],'installed'); self.assertIsNone(store.bridge_state()['approved'])
  st=store.updates_status(); self.assertEqual((st['updater']['installed']['version'],st['available']),('1.49.0',None))
  [d]=[d for d in store.approvals_inbox()['decided'] if d['kind']=='update']; self.assertEqual((d['decision'],d['decided_by']),('approved','You (portal)'))
  e=store.audit_trail_list(op='hub_update',limit=5)['entries'][0]
  self.assertEqual((e['outcome'],e['target'],e['detail']['event'],e['detail']['version']),('ok','v1.49.0','installed','1.49.0'))
  self.assertIn(('updates','Hub updated'),[s[:2] for s in self.sent])

 def test_a_one_person_hub_may_install_by_itself_a_multi_user_hub_never(self):
  self.ok(self.rpc(self.web,'updates_settings_set',install='auto',check_hours=12,window_start=2,window_end=5))
  checked(); [r]=requests(); self.assertEqual((r['state'],r['decided_by']),('approved',up.UP_AUTO_BY)); self.assertEqual(items(),[])
  self.assertEqual(store.bridge_state()['settings'],dict(check_hours=12,install='auto',window_start=2,window_end=5,approvers='owners'))
  store.hub_mode_set('multi')
  self.assertEqual(store.updates_status()['settings']['install'],'ask')   # a multi-user hub always waits for a yes
  with self.assertRaisesRegex(ValueError,'multi-user'): store.updates_settings_set(install='auto')
  for bad in (dict(check_hours=5),dict(window_start=24),dict(install='maybe'),dict(approvers='anyone')):
   with self.assertRaises(ValueError): store.updates_settings_set(**bad)
  self.assertEqual(store.updates_settings_set(window_start=-1)['window_start'],None)

 def test_conflicts_wait_for_an_answer_per_file_or_for_all(self):
  checked(); [i]=items(); store.approval_approve(i['id']); rid=requests()[0]['id']
  store.bridge_report(dict(event='conflicts',target=target(),request=rid,conflicts=[dict(path='static/app.js',reason='both-changed',why='x'),
                                                                                      dict(path='hubstore/db.py',reason='binary',why='y')]))
  self.assertEqual(requests()[0]['state'],'conflicts'); self.assertIsNone(store.bridge_state()['approved'])
  self.assertIn('An update needs your answer',[s[1] for s in self.sent])
  self.assertEqual(self.ok(self.rpc(self.web,'update_choose',id=rid,path='static/app.js',choice='mine'))['state'],'conflicts')
  with self.assertRaisesRegex(ValueError,'not one of'): store.update_choose(rid,path='server.py',choice='mine')
  self.assertEqual(store.update_choose(rid,path='hubstore/db.py',choice='theirs')['state'],'approved')
  state=store.bridge_state()['approved']; self.assertEqual(state['choices'],{'static/app.js':'mine','hubstore/db.py':'theirs'})

 def test_conflicts_found_by_hand_keep_the_update_waiting_for_its_yes(self):
  checked(); rid=requests()[0]['id']
  store.bridge_report(dict(event='conflicts',target=target(),conflicts=[dict(path='a.py',reason='both-changed',why='x')]))   # update.py apply run by hand
  self.assertEqual(requests()[0]['state'],'waiting'); self.assertEqual(len(items()),1)
  self.assertEqual(store.update_choose(rid,prefer='mine')['state'],'waiting')
  store.approval_approve(items()[0]['id']); self.assertEqual(store.bridge_state()['approved']['prefer'],'mine')

 def test_declined_and_failed_updates_are_offered_again_only_when_asked(self):
  checked(); [i]=items(); store.approval_decline(i['id'])
  checked(); self.assertEqual([r['state'] for r in requests()],['declined'])
  self.assertTrue(store.update_check_now(again=True)['asked']); self.assertTrue(store.bridge_state()['check_now'])
  checked(); self.assertEqual([r['state'] for r in requests()],['superseded','waiting']); self.assertFalse(store.bridge_state()['check_now'])
  store.approval_approve(items()[0]['id']); rid=requests()[-1]['id']
  store.bridge_report(dict(event='rolled_back',target=target(),request=rid,message='health check failed'))
  self.assertEqual(requests()[-1]['state'],'failed'); self.assertIn('Hub update failed',[s[1] for s in self.sent])
  self.assertEqual(store.audit_trail_list(op='hub_update',limit=5)['entries'][0]['outcome'],'failed')
  checked(); self.assertEqual(requests()[-1]['state'],'failed')   # never retried by itself

 def test_a_newer_update_replaces_an_older_one_and_nothing_published_clears_it(self):
  checked(); checked(t=target('main','1.49.1','branch'))
  self.assertEqual([(r['target_key'],r['state']) for r in requests()],[('release:v1.49.0','superseded'),('branch:main','waiting')])
  checked(available=False); self.assertEqual(requests()[-1]['state'],'superseded'); self.assertIsNone(store.updates_status()['available'])

 def test_the_pieces_are_wired(self):
  for op in ('updates_status','updates_settings_set','update_check_now','update_choose'): self.assertIn(op,operations.ADMIN)
  self.assertIn('updates_status',operations.UNAUDITED)
  self.assertTrue({'updates_settings_set','update_choose'}<=portal_login.STEPUP)
  self.assertIn('updates',notify.NT_EVENTS); self.assertIn('update',approvals.KINDS)
  self.assertTrue(admins.admin_may('auditor','updates_status')); self.assertFalse(admins.admin_may('security','updates_settings_set'))
  a,ha=self.key()
  for op in ('updates_status','update_check_now'): self.assertEqual(self.rpc(ha,op).json()['error'],'Unknown operation')   # never for an agent's key
  build=os.path.join(os.path.dirname(store.__file__),'release','build_package.py')
  if os.path.isfile(build): self.assertIn("FILES += ['update_bridge.py']",open(build).read())   # a downloaded copy does not ship its build script

class UpdatesMultiTests(_UpdatesBase):
 def setUp(self):
  super().setUp(); store.hub_mode_set('multi')
 def test_only_owners_approve_unless_they_let_security_admins(self):
  checked(); [i]=items()
  self.assertIn('waits for a yes in Settings, Approvals',self.sent[0][2])
  sec=dict(user='u1',name='Ann',role='security',key='')
  with self.assertRaisesRegex(store.Forbidden,'Only an owner'): store.approval_approve_as(i['id'],_actor=sec)
  with self.assertRaisesRegex(store.Forbidden,'Only an owner'): store.approval_decline_as(i['id'],_actor=dict(sec,role='auditor'))
  self.assertEqual(len(items()),1)
  store.updates_settings_set(approvers='owners_security')
  got=store.approval_approve_as(i['id'],_actor=sec); self.assertEqual(got['decision'],'approved')
  [d]=[d for d in store.approvals_inbox()['decided'] if d['kind']=='update']; self.assertEqual(d['decided_by'],'Ann (security admin)')
 def test_a_co_owner_decides_and_maintainers_never_see_updates(self):
  checked(); [i]=items()
  self.assertEqual(store.approval_decline_as(i['id'],_actor=dict(user='u2',name='Bo',role='owner',key=''))['decision'],'declined')

class UpdatesBridgeTests(_UpdatesBase):
 def run_bridge(self,argv,stdin=''):
  out=io.StringIO(); code=update_bridge.main(argv,io.StringIO(stdin),out); return code,json.loads(out.getvalue().strip().splitlines()[-1])
 def test_the_bridge_takes_two_verbs_and_answers_one_json_line(self):
  code,got=self.run_bridge(['state']); self.assertEqual((code,got['ok'],got['approved']),(0,True,None))
  report=dict(event='checked',available=True,target=target(),installed=dict(version='1.48.0'),source=dict(repo='someone/AI-Hub'))
  code,got=self.run_bridge(['report'],json.dumps(report)); self.assertEqual((code,got['ok']),(0,True)); self.assertEqual(len(items()),1)
  self.assertIsNotNone(store.updates_status()['updater']['seen'])
  for argv,stdin,want in ((['install'],'',2),([],'',2),(['state','x'],'',2),(['report'],'[1]',1),(['report'],'{"event":"rm -rf"}',1),(['report'],'not json',1)):
   code,got=self.run_bridge(argv,stdin); self.assertEqual((code,got['ok']),(want,False),(argv,stdin))
 def test_reports_are_kept_short_and_bounded(self):
  long='x'*5000
  store.bridge_report(dict(event='checked',available=True,target=dict(target(),name=long),installed={},source={},extra={'deep':[[[[[[1]]]]]]}))
  [r]=store.updates_status()['history']; self.assertLessEqual(len(r['detail']['target']['name']),501)
  with unittest.mock.patch.object(up,'UP_REPORTS_KEPT',3):
   for _ in range(5): checked()
  self.assertEqual(len(store.updates_status()['history']),3)
