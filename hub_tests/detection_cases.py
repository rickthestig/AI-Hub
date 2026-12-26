"""Detection rules (hub 1.126.0, hubstore/detections.py, static/js/detections.js, docs/detections.md): rules read the audit trail in the background
and open a case when an agent does something risky (many deletes, a key from another computer or a new network, refused bursts, a legal hold
touched); a case is acknowledged, closed with a note, muted for a while, alerted once and kept with a copy of its audit entries. Portal only;
owners and security admins act on cases, auditors read them, nobody else sees them."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, re, time, unittest, unittest.mock
from pathlib import Path
import store
from hubstore import detections as dt
from hub_tests.admins_cases import AdminBase
from hub_tests.teamwork_users_cases import single
__all__=['DetectionRuleTests','DetectionCaseTests','DetectionServerTests','DetectionRoleTests']
ROOT=Path(__file__).resolve().parents[1]
FINGERPRINT='Device fingerprint mismatch: this key belongs to another computer'

def clean():
 with store.connect() as c:
  for t in ('detection_hits','detection_cases','detection_evidence','detection_mutes'): c.execute(f'DELETE FROM {t}')
  c.execute('DELETE FROM meta WHERE key IN (?,?)',(dt.DT_META,dt.DT_CURSOR))
def tick(): return store.detections_tick(now=time.time()+dt.DT_SETTLE+1)
def rec(op,outcome='ok',key='dk_test',**k): return store.audit_trail_record(op,outcome=outcome,key=key,key_label=k.pop('key_label','Test key'),**k)
def cases(state='all'): return store.detection_cases(state=state)['cases']

class Base(unittest.TestCase):
 def setUp(self):
  single(); clean(); self.addCleanup(clean)
  self.sent=[]
  p=unittest.mock.patch.object(dt,'notify_event',lambda event,title,text,**k: self.sent.append((event,title,text,k))); p.start(); self.addCleanup(p.stop)
  tick()   # the first look only notes where the trail ends
  self.t=str(int(time.time()*1000))[-7:]

class DetectionRuleTests(Base):
 def test_old_activity_is_never_raised_and_the_first_look_only_marks(self):
  clean()
  for _ in range(40): rec('patch_files',detail={'deleted':{'count':5,'first':'a.txt'}})
  self.assertEqual(tick(),[]); self.assertEqual(cases(),[])
 def test_mass_deletes_open_one_high_case_and_more_add_to_it(self):
  rec('patch_files',detail={'deleted':{'count':20,'first':'a.txt'}},project='',agent='codex',computer='box')
  self.assertEqual(tick(),[]); self.assertEqual(cases(),[])   # 20 of 25
  rec('memory_delete',target='note'); rec('patch_files',detail={'deleted':{'count':4,'first':'b.txt'}})
  [cid]=tick(); [case]=cases()
  self.assertEqual((case['id'],case['rule'],case['severity'],case['state'],case['count']),(cid,'mass_delete','high','open',25))
  self.assertEqual(case['key'],'dk_test'); self.assertIn('removed 25 files',case['summary'])
  got=store.detection_case_get(cid); self.assertEqual(len(got['evidence']),3); self.assertTrue(all(e['hash'] for e in got['evidence']))
  self.assertEqual([e[0] for e in self.sent],['detections']); self.assertIn('(high)',self.sent[0][1]); self.assertEqual(self.sent[0][3]['open'],'#settings/security/detect')
  rec('memory_delete',target='other'); self.assertEqual(tick(),[]); [case]=cases()   # still open: added, no second alert
  self.assertEqual((case['count'],case['entries']),(26,4)); self.assertEqual(len(self.sent),1)
 def test_a_copied_key_a_new_network_and_an_old_key(self):
  rec('key_check','refused',detail={'why':FINGERPRINT,'status':401,'reason':'key'},address='203.0.113.9')
  rec('key_new_network',kind='sign-in',detail={'network':'203.0.113.0/24'},address='203.0.113.9',key='dk_net')
  for _ in range(3): rec('key_check','refused',key='dk_old',detail={'why':'Key revoked','status':401,'reason':'key'})
  got={c['rule']:c for c in (store.detection_case_get(i) for i in tick())}
  self.assertEqual(set(got),{'other_computer','new_network','refused_key'})
  self.assertEqual(got['other_computer']['severity'],'high'); self.assertEqual(got['refused_key']['count'],3)
  self.assertEqual(got['new_network']['address'],'203.0.113.9')
 def test_refused_bursts_by_key_or_address_and_secrets_and_holds(self):
  store.detection_settings_set(rules={'refused_burst':{'count':5,'minutes':10}})
  for _ in range(5): rec('patch_files','refused',key='',address='198.51.100.7',key_label='Unknown key',detail={'reason':'guardrail'})
  rec('secret_found','refused',detail={'reason':'secret'})
  rec('checkpoint','refused',key='dk_hold',detail={'reason':'legal_hold'})
  self.assertEqual(cases(),[])
  got={c['rule']:c for c in (store.detection_case_get(i) for i in tick())}
  self.assertEqual(set(got),{'refused_burst','secret_refused','legal_hold'})
  self.assertEqual(got['refused_burst']['subject'],'address:198.51.100.7'); self.assertIsNone(got['refused_burst']['key'])
 def test_the_portal_and_the_rules_own_entries_are_never_counted(self):
  store.detection_settings_set(rules={'refused_burst':{'count':2}})
  for _ in range(5): rec('patch_files','refused',key='web',detail={'reason':'guardrail'})
  self.assertEqual(tick(),[])
 def test_off_keeps_up_with_the_trail_and_rules_can_be_off(self):
  store.detection_settings_set(on=False)
  for _ in range(30): rec('memory_delete')
  self.assertEqual(tick(),[]); store.detection_settings_set(on=True); self.assertEqual(tick(),[])
  store.detection_settings_set(rules={'mass_delete':{'on':False}})
  for _ in range(30): rec('memory_delete')
  self.assertEqual(tick(),[])
 def test_own_rules_and_their_checks(self):
  v=store.detection_settings_set(custom=[{'name':'Locks broken','ops':'lock_break, memory_delete','outcome':'ok','count':2,'minutes':5,'severity':'high'}])
  [own]=v['custom']; self.assertTrue(re.fullmatch(r'c_[a-f0-9]{8}',own['id'])); self.assertEqual(own['ops'],['lock_break','memory_delete'])
  rec('lock_break'); rec('lock_break'); [cid]=tick(); case=store.detection_case_get(cid)
  self.assertEqual((case['rule'],case['name'],case['severity']),('custom:'+own['id'],'Locks broken','high'))
  for bad in ([{'name':'','ops':['x']}],[{'name':'A','ops':['DROP TABLE']}],[{'name':'A','ops':['x'],'outcome':'maybe'}],[{'name':'A','ops':['x'],'count':0}],
              [{'name':'A','ops':['x'],'extra':1}],[{'name':'A','ops':['x']}]*(dt.DT_CUSTOM_MAX+1)):
   with self.assertRaises(ValueError): store.detection_settings_set(custom=bad)
  for bad in ({'nope':{}},{'mass_delete':{'count':-1}},{'mass_delete':{'severity':'urgent'}},{'mass_delete':{'on':'yes'}}):
   with self.assertRaises(ValueError): store.detection_settings_set(rules=bad)
  with self.assertRaises(ValueError): store.detection_settings_set(keep_days=1)
  v=store.detection_settings(); self.assertEqual(len(v['rules']),len(dt.DT_RULES)); self.assertIn('reads_recorded',v)

class DetectionCaseTests(Base):
 def open_case(self,key='dk_case'):
  rec('key_check','refused',key=key,detail={'why':FINGERPRINT,'status':401,'reason':'key'}); [cid]=tick(); return cid
 def test_acknowledge_close_with_a_note_and_open_again(self):
  cid=self.open_case()
  a=store.detection_case_set(cid,'acknowledged'); self.assertEqual((a['state'],a['acked_by']),('acknowledged','the hub account'))
  with self.assertRaisesRegex(ValueError,'needs a note'): store.detection_case_set(cid,'closed')
  with self.assertRaisesRegex(ValueError,'mute_days'): store.detection_case_set(cid,'acknowledged',note='x',mute_days=3)
  with self.assertRaises(ValueError): store.detection_case_set(cid,'gone')
  with self.assertRaises(KeyError): store.detection_case_set('dc_missing','acknowledged')
  closed=store.detection_case_set(cid,'closed',note='Expected: moved the computer')
  self.assertEqual(closed['state'],'closed'); self.assertEqual([n['state'] for n in closed['notes']],['acknowledged','closed'])
  self.assertEqual(store.detection_cases()['cases'],[]); self.assertEqual(len(store.detection_cases(state='closed')['cases']),1)
  again=store.detection_case_set(cid,'open',note='Not settled'); self.assertEqual(again['state'],'open'); self.assertIsNone(again['closed_at'])
 def test_an_acknowledged_case_that_matches_again_opens_and_alerts_once_an_hour(self):
  cid=self.open_case(); store.detection_case_set(cid,'acknowledged'); self.sent.clear()
  rec('key_check','refused',key='dk_case',detail={'why':FINGERPRINT,'reason':'key'}); self.assertEqual(tick(),[])   # alerted under an hour ago
  case=store.detection_case_get(cid); self.assertEqual((case['state'],case['reopened'],case['count']),('open',1,2)); self.assertEqual(self.sent,[])
  with store.connect() as c: c.execute("UPDATE detection_cases SET state='acknowledged',alerted_at=alerted_at-7200 WHERE id=?",(cid,))
  rec('key_check','refused',key='dk_case',detail={'why':FINGERPRINT,'reason':'key'}); self.assertEqual(tick(),[cid])
  self.assertTrue(self.sent[0][1].startswith('Detection again'))
 def test_a_closed_case_is_not_counted_again_and_a_mute_holds_new_ones(self):
  cid=self.open_case(); store.detection_case_set(cid,'closed',note='Planned move',mute_days=7)
  v=store.detection_settings(); self.assertEqual([(m['rule'],m['subject']) for m in v['mutes']],[('other_computer','dk_case')])
  rec('key_check','refused',key='dk_case',detail={'why':FINGERPRINT,'reason':'key'}); self.assertEqual(tick(),[])
  store.detection_mute_remove('other_computer','dk_case')
  with self.assertRaises(KeyError): store.detection_mute_remove('other_computer','dk_case')
  rec('key_check','refused',key='dk_case',detail={'why':FINGERPRINT,'reason':'key'}); [new]=tick(); self.assertNotEqual(new,cid)
  with self.assertRaisesRegex(ValueError,'newer case'): store.detection_case_set(cid,'open',note='again')
 def test_closed_cases_are_tidied_unless_a_legal_hold_covers_them(self):
  p=store.create_project('Detections hold '+self.t,'detection test')['id']
  rec('key_check','refused',key='dk_a',project=p,detail={'why':FINGERPRINT,'reason':'key'})
  rec('key_check','refused',key='dk_b',detail={'why':FINGERPRINT,'reason':'key'})
  ids=tick(); self.assertEqual(len(ids),2)
  for i in ids: store.detection_case_set(i,'closed',note='done')
  hold=store.legal_hold_place('project',p,'Matter '+self.t); self.addCleanup(store.legal_hold_end,hold['id'],'Test over')
  held=[c for c in cases() if c['project']==p][0]; self.assertTrue(held['held']['project'])
  with store.connect() as c: c.execute('UPDATE detection_cases SET closed_at=closed_at-?',(400*86400,))
  tick(); left=cases(); self.assertEqual([c['project'] for c in left],[p])
  with store.connect() as c: self.assertEqual(c.execute('SELECT count(*) FROM detection_evidence WHERE case_id NOT IN (SELECT id FROM detection_cases)').fetchone()[0],0)
 def test_test_case_alerts_and_the_hub_alerts_list_and_webhooks(self):
  with unittest.mock.patch('hubstore.webhooks._wh_wanted',lambda c:{'detections'}):
   t=store.detection_test()
   cid=self.open_case()
  self.assertTrue(t['test']); self.assertEqual(t['severity'],'low'); self.assertEqual(len(self.sent),2)
  with store.connect() as c:
   types=[json.loads(r['data'])['case'] for r in c.execute("SELECT data FROM webhook_events WHERE type='detection.opened'").fetchall()]
   c.execute("DELETE FROM webhook_events WHERE type='detection.opened'")
  self.assertEqual(sorted(types),sorted([t['id'],cid]))
  ids=[a['id'] for a in store.alerts()]; self.assertIn('detections',ids)
  [a]=[a for a in store.alerts() if a['id']=='detections']; self.assertEqual(a['level'],'error'); self.assertIn('1 open detection case',a['text'])
  store.detection_case_set(cid,'acknowledged'); self.assertNotIn('detections',[a['id'] for a in store.alerts()])
  rows=store.audit_trail_list(op='detection_case_opened',limit=5)['entries']; self.assertTrue(any(e['target']==cid for e in rows))
  data=json.dumps(store.detection_cases()); self.assertNotIn('web-secret',data)
 def test_alerts_wiring_and_the_compliance_entry(self):
  from hubstore import notify, notify_send, webhooks
  self.assertIn('detections',notify.NT_EVENTS); self.assertIn('detections',notify.NT_PRESET_EVENTS['security']); self.assertIn('detections',notify.NT_PRESET_EVENTS['problems'])
  self.assertEqual(notify_send.NT_ROUTES['detections'],'#settings/security/detect'); self.assertEqual(webhooks.WH_TYPES['detection.opened'],'detections')
  by={e['id']:e for e in store.compliance_report(verify_audit=False)['controls']}
  self.assertEqual(by['detections']['status'],'on'); self.assertIn('SI-4',by['detections']['nist'])
  store.detection_settings_set(on=False); by={e['id']:e for e in store.compliance_report(verify_audit=False)['controls']}
  self.assertEqual(by['detections']['status'],'off')
  with store.connect() as c: c.execute('DELETE FROM compliance_reports')

class DetectionServerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app,follow_redirects=False,raise_server_exceptions=False)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}
 def setUp(self): single(); clean(); self.addCleanup(clean)
 def rpc(self,op,**a): return self.http.post('/api/rpc',json={'op':op,'args':a},headers=self.web)
 def test_portal_only_ops(self):
  from hubweb import operations
  for op in ('detection_settings','detection_settings_set','detection_cases','detection_case_get','detection_case_set','detection_mute_remove','detection_test'):
   self.assertIn(op,operations.ADMIN); self.assertNotIn(op,operations.OPS); self.assertNotIn(op,operations.DEVICE)
  for op in ('detection_settings','detection_cases','detection_case_get'): self.assertIn(op,operations.UNAUDITED)
  with unittest.mock.patch.object(dt,'notify_event',lambda *a,**k: None):
   r=self.rpc('detection_test'); self.assertEqual(r.status_code,200,r.text); cid=r.json()['id']
  self.assertEqual(self.rpc('detection_cases').json()['cases'][0]['id'],cid)
  self.assertEqual(self.rpc('detection_case_set',id=cid,state='closed').status_code,400)
  done=self.rpc('detection_case_set',id=cid,state='closed',note='Seen it'); self.assertEqual(done.status_code,200,done.text)
  self.assertEqual(done.json()['closed_by'],'the hub account')
  self.assertEqual(self.rpc('detection_settings_set',rules={'mass_delete':{'count':0}}).status_code,400)
 def test_the_portal_has_the_panel_and_its_script(self):
  html=(ROOT/'static'/'index.html').read_text(encoding='utf-8')
  self.assertLess(html.index('static/js/detections.js'),html.index('static/js/settings-page.js'))
  js=(ROOT/'static'/'js'/'detections.js').read_text(encoding='utf-8')
  for kind,name in re.findall(r'^(?:async\s+)?(const|let|var|class|function)\s+([A-Za-z_$][\w$]*)',js,re.M): self.assertTrue(name.startswith(('detection','DETECTION')),name)
  page=(ROOT/'static'/'js'/'settings-page.js').read_text(encoding='utf-8')
  for name in ('detectionBuild','detectionLoad',"'settings-detections'"): self.assertIn(name,page)

class DetectionRoleTests(AdminBase):
 def setUp(self):
  super().setUp(); clean(); self.addCleanup(clean)
  p=unittest.mock.patch.object(dt,'notify_event',lambda *a,**k: None); p.start(); self.addCleanup(p.stop)
 def ok(self,r): self.assertEqual(r.status_code,200,r.text); return r.json()
 def test_security_and_owners_act_auditors_read_others_see_nothing(self):
  sec,_=self.make_admin('dts-'+self.t,'security'); aud,_=self.make_admin('dta-'+self.t,'auditor')
  own,_=self.make_admin('dto-'+self.t,'owner'); ppl,_=self.make_admin('dtp-'+self.t,'people'); plain=self.session('dtn-'+self.t)
  made=self.ok(self.me(sec,'detection_test')); self.assertIn('security admin',made['notes'][0]['by'])
  for t in (sec,aud,own):
   self.assertEqual(self.ok(self.me(t,'detection_cases'))['cases'][0]['id'],made['id'])
   self.ok(self.me(t,'detection_case_get',id=made['id'])); self.ok(self.me(t,'detection_settings'))
  self.assertEqual(self.me(aud,'detection_case_set',id=made['id'],state='acknowledged').status_code,403)
  self.assertEqual(self.me(aud,'detection_settings_set',on=False).status_code,403)
  self.ok(self.me(own,'detection_case_set',id=made['id'],state='acknowledged'))
  self.ok(self.me(sec,'detection_case_set',id=made['id'],state='closed',note='Seen'))
  for t in (ppl,plain):
   for op,a in (('detection_cases',{}),('detection_case_get',{'id':made['id']}),('detection_settings',{}),('detection_test',{})):
    self.assertNotEqual(self.me(t,op,**a).status_code,200,(op,t))
