"""Policy as code (hub 1.129.0, hubstore/policy_code.py, static/js/policy-code.js, docs/policy-as-code.md): the hub's rules are exported as one
versioned JSON file and loaded from one (pasted or kept in a hub project); a check shows what would change and a dry run of what the new rules
would have held, refused or paused over recent days; a load sets every section through its own operation and puts every rule back when one
fails; owners load any section, security admins only theirs, auditors only check; every load is kept as a version and in the audit trail."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, re, time, unittest, unittest.mock
import store
from hubstore import policy_code as pc
from hub_tests.teamwork_users_cases import single
from hub_tests.admins_cases import AdminBase
from pathlib import Path
__all__=['PolicyCodeStoreTests','PolicyCodeDryRunTests','PolicyCodeRoleTests']
ROOT=Path(__file__).resolve().parents[1]

def rules(): return json.loads(store.policy_export()['text'])['rules']
def file(r):
 return json.dumps(dict(format=pc.PC_FORMAT,schema=pc.PC_SCHEMA,rules=r))
def keep_rules(test):
 """Every test shares one database: put the rules back as they were afterwards."""
 with store.connect() as c: snap=pc._snapshot(c)
 test.addCleanup(pc._restore,snap)
def project(name=None):
 return store.create_project(name or 'policy '+tag())['id']

class PolicyCodeStoreTests(unittest.TestCase):
 def setUp(self): single(); keep_rules(self)
 def test_the_export_holds_every_section_and_checks_unchanged_against_itself(self):
  out=store.policy_export(); doc=json.loads(out['text'])
  self.assertEqual(doc['format'],'aihub-policy'); self.assertEqual(doc['schema'],1); self.assertEqual(doc['hub_mode'],'single')
  self.assertEqual(sorted(doc['rules']),sorted(pc.PC_SECTIONS)); self.assertEqual(out['sha256'],doc['rules_sha256'])
  self.assertTrue(out['name'].endswith('.json'))
  k=store.policy_check(text=out['text'])
  self.assertTrue(k['unchanged']); self.assertEqual(k['changes'],[]); self.assertEqual(k['sha256'],k['current_sha256'])
  some=json.loads(store.policy_export(sections=['guardrails','retention'])['text'])
  self.assertEqual(sorted(some['rules']),['guardrails','retention'])
  with self.assertRaises(ValueError): store.policy_export(sections=['nope'])
 def test_a_changed_file_shows_its_changes_and_warnings_then_loads_as_a_version(self):
  p=project(); r=rules()
  r['access']['deploys']='approve'
  r['approvals']['projects']=[dict(project=dict(id=p,name='x'),deploys='granted',removals=True),dict(project=dict(id='nope',name='No such project'),deploys='approve',removals=False)]
  r['guardrails']['keys']=dict(actions=['save'],per_minute=2,per_hour=0)
  r['retention']['prompts']=10
  r['internet']={'projects':[dict(project=dict(id=p,name='x'),enabled=True,presets=['npm'],hosts=['example.org'])]}
  r['approvals']['people']=[]   # a multi-user rule on a one-person hub: skipped with a warning
  k=store.policy_check(text=file(r))
  self.assertFalse(k['unchanged'])
  self.assertEqual({c['section'] for c in k['changes']},{'access','approvals','guardrails','retention','internet'})
  warn=' '.join(w['text'] for w in k['warnings'])
  self.assertIn('No such project',warn); self.assertIn('multi-user',warn)
  out=store.policy_apply(text=file(r),expect_sha256=k['sha256'],note='  tighten   things ')
  self.assertEqual(out['changed'],'access, approvals, guardrails, internet, retention')
  self.assertTrue(store.policy_check(text=file(r))['unchanged'])   # loaded: the file now matches
  self.assertEqual(rules()['access']['deploys'],'approve')
  self.assertEqual(rules()['guardrails']['keys']['per_minute'],2)
  v=store.policy_versions()
  self.assertEqual(v['versions'][0]['version'],out['version']); self.assertEqual(v['versions'][0]['note'],'tighten things')
  self.assertEqual(v['current_sha256'],out['after_sha256']); self.assertEqual(v['versions'][0]['after_sha256'],out['after_sha256'])
  g=store.policy_version_get(out['version']); self.assertEqual(g['text'],file(r)); self.assertTrue(g['changes'])
  with self.assertRaises(ValueError): store.policy_version_get(10**8)
 def test_leaving_a_section_or_key_out_keeps_it_and_listing_it_empty_clears_it(self):
  p=project(); store.approval_rule_set('removals','approve',project_id=p)
  self.assertTrue(store.policy_check(text=file(dict(retention=rules()['retention'])))['unchanged'])
  r=dict(approvals=dict(projects=[dict(project=dict(id=p,name=''),removals=False)]))
  k=store.policy_check(text=file(r)); self.assertEqual(len(k['changes']),1)
  store.policy_apply(text=file(r))
  self.assertNotIn(p,[x['project']['id'] for x in rules()['approvals']['projects']])   # other tests' projects may keep their own rules
 def test_a_failure_puts_every_rule_back(self):
  r=rules(); r['access']['new_keys']='read'; r['flight_recorder']['keep_days']=30
  before=rules()
  def boom(**_): raise ValueError('boom')
  with unittest.mock.patch.object(pc._fr,'flight_settings_set',boom):
   with self.assertRaises(ValueError) as e: store.policy_apply(text=file(r))
  self.assertIn('Nothing was loaded',str(e.exception)); self.assertIn('boom',str(e.exception))
  self.assertEqual(rules(),before)
 def test_a_file_that_is_not_the_checked_one_or_not_valid_is_refused(self):
  r=rules(); r['retention']['prompts']=11
  with self.assertRaises(ValueError) as e: store.policy_apply(text=file(r),expect_sha256='0'*64)
  self.assertIn('check it again',str(e.exception))
  for bad in ('not json','[]',json.dumps(dict(format='other',schema=1,rules={})),json.dumps(dict(format=pc.PC_FORMAT,schema=99,rules={})),
              file(dict(nope={})),file(dict(retention=dict(prompts='ten'))),file(dict(guardrails=dict(keys=dict(actions=['fly'])))),
              file(dict(access=dict(deploys='sometimes'))),file(dict(retention=dict(prompts=5,unknown=1)))):
   with self.assertRaises(ValueError,msg=bad): store.policy_check(text=bad)
  with self.assertRaises(ValueError): store.policy_check(text='x'*(pc.PC_TEXT_MAX+1))
  with self.assertRaises(ValueError): store.policy_check(text=file({}),days=0)
  with self.assertRaises(ValueError): store.policy_apply(text=file({}),note='n'*(pc.PC_NOTE_MAX+1))
 def test_a_file_kept_in_a_project_is_read_at_its_revision(self):
  p=project(); r=rules(); r['retention']['replies']=12
  save(p,{'policy/hub.json':file(r)},summary='policy v1'); first=store.get_project(p,history=False)['revision']
  r2=dict(r); r2['retention']=dict(r['retention'],replies=13); save(p,{'policy/hub.json':file(r2)},summary='policy v2')
  k=store.policy_check(project_id=p,path='policy/hub.json',revision=first)
  self.assertIn('policy/hub.json',k['source']); self.assertEqual([c['after'] for c in k['changes']],[{'replies':12}] if isinstance(k['changes'][0]['after'],dict) else [12])
  out=store.policy_apply(project_id=p,path='policy/hub.json')
  self.assertEqual(rules()['retention']['replies'],13); self.assertIn('policy/hub.json',store.policy_versions()['versions'][0]['source'])
  self.assertEqual(out['changed'],'retention')
  with self.assertRaises(Exception): store.policy_check(project_id=p,path='missing.json')
 def test_custom_detections_keep_their_ids_by_name(self):
  r=rules(); r['detections']['custom']=[dict(name='Many deletes '+tag(),ops=['delete_project'],count=2,minutes=10,severity='high')]
  store.policy_apply(text=file(r))
  self.assertTrue(store.policy_check(text=file(r))['unchanged'])   # the same file again finds the rule it made, by its name

class PolicyCodeDryRunTests(unittest.TestCase):
 """A dry run reads the whole audit trail and shows five examples a finding: what other classes left there may not take their places."""
 def setUp(self):
  single(); keep_rules(self); self.t=tag(); real=pc._audit_rows
  def mine(c,since):
   ids={r[0] for r in c.execute("SELECT id FROM tokens WHERE label LIKE ?",('dry %'+self.t,))}; return [r for r in real(c,since) if r['key'] in ids]
  m=unittest.mock.patch.object(pc,'_audit_rows',mine); m.start(); self.addCleanup(m.stop)
 def finding(self,k,rule,what):
  got=[f for f in k['dry_run']['findings'] if f['rule']==rule and what in f['what']]
  self.assertEqual(len(got),1,k['dry_run']['findings']); return got[0]
 def test_guardrails_find_refused_actions_and_calls_over_a_new_rate(self):
  key=store.tokens_create('dry key '+self.t)['id']; p=project(); now=(time.time()-120)//60*60   # the four in one minute, whatever the clock says
  other=store.tokens_create('another class '+self.t)['id']
  for i in range(6): store.audit_trail_record('prompt_handoff_create',key=other,project=p,at=now-60+i)   # what other tests leave behind
  for i in range(4): store.audit_trail_record('checkpoint',key=key,project=p,at=now+i)
  r=rules(); r['guardrails']['keys']=dict(actions=['save','deploy','handoff','publish'],per_minute=2,per_hour=0)
  f=self.finding(store.policy_check(text=file(r)),'guardrails','calls-per-minute')
  self.assertEqual(f['count'],2); self.assertIn('over 2 per minute',f['examples'][0]['why'])
  r['guardrails']['keys']=dict(actions=['deploy'],per_minute=0,per_hour=0)
  f=self.finding(store.policy_check(text=file(r)),'guardrails','action limit')
  self.assertEqual(f['count'],4); self.assertEqual({e['why'] for e in f['examples']},{'save not allowed'})
 def test_deploys_and_removals_find_the_saves_that_would_have_waited(self):
  key=store.tokens_create('dry saver '+self.t)['id']; p=project(); other=store.tokens_create('dry home '+self.t)['id']
  store.home_set(p,other)
  save(p,{'a.txt':'one','b.txt':'two'},auth=key)
  rev=store.get_project(p,history=False)['revision']
  store.checkpoint(p,rev,'remove b',files={},deleted=['b.txt'],auth=key)
  r=rules(); r['access']['deploys']='approve'
  r['approvals']['projects']=[dict(project=dict(id=p,name=''),removals=True)]
  k=store.policy_check(text=file(r))
  dep=self.finding(k,'deploys','reaching home computers'); self.assertGreaterEqual(dep['count'],1)
  self.assertEqual(dep['examples'][0]['why'],'deploys approve')
  rem=[f for f in k['dry_run']['findings'] if f['rule']=='removals']
  self.assertEqual(len(rem),1)
  self.assertGreaterEqual(rem[0]['count'],1); self.assertIn('removed 1 file',rem[0]['examples'][0]['why'])
 def test_secret_checks_find_warnings_that_would_have_been_refused(self):
  key=store.tokens_create('dry secret '+self.t)['id']; p=project()
  store.audit_trail_record('secret_found',key=key,project=p,detail=dict(during='checkpoint',area='saves',count=2,kinds=['token'],places=['a.txt']))
  r=rules(); r['secret_checks']['settings']=dict(r['secret_checks']['settings'],mode='refuse')
  f=self.finding(store.policy_check(text=file(r)),'secret_checks','refused')
  self.assertGreaterEqual(f['count'],1); self.assertIn('2 possible secret',[e for e in f['examples'] if e['project']][-1]['why'])
 def test_require_signed_finds_unsigned_saves_from_computers_with_a_key(self):
  key=store.tokens_create('dry signer '+self.t)['id']; p=project()
  with store.connect() as c:
   c.execute('INSERT INTO provenance_signers(id,device,agent,public,fingerprint,created) VALUES(?,?,?,?,?,?)',('pc-'+self.t,key,'','ssh-ed25519 AAAA test','SHA256:test',time.time()-60))
  save(p,{'a.txt':'unsigned'},auth=key)
  r=rules(); r['provenance']['require_signed']=True
  f=self.finding(store.policy_check(text=file(r)),'provenance','not signed')
  self.assertGreaterEqual(f['count'],1); self.assertTrue(f['examples'][0]['why'].startswith('agent signature'))
 def test_idle_keys_new_detections_and_shorter_keeping_are_shown(self):
  old=store.tokens_create('dry idle '+self.t)['id']
  with store.connect() as c: c.execute('UPDATE tokens SET created=?,last_seen=? WHERE id=?',(time.time()-40*86400,time.time()-40*86400,old))
  for i in range(3): store.audit_trail_record('delete_project',key=old,project='p'+str(i),at=time.time()-30+i)
  r=rules(); r['access']['idle_key_days']=30; r['audit_trail']['keep_days']=30
  r['detections']['custom']=[dict(name='Deletes '+self.t,ops=['delete_project'],count=2,minutes=10,severity='high')]
  k=store.policy_check(text=file(r))
  idle=self.finding(k,'access','paused'); self.assertIn('dry idle '+self.t,[e['key'] for e in idle['examples']] or [''])
  det=self.finding(k,'detections','Deletes '+self.t); self.assertGreaterEqual(det['count'],1)
  self.finding(k,'audit_trail','older than 30 days')
  self.assertIn('audit entries',k['dry_run']['coverage'])
 def test_settings_nothing_recorded_shows_come_from_now_on(self):
  p=project(); r=rules(); r['internet']={'projects':[dict(project=dict(id=p,name=''),enabled=True,presets=[],hosts=['example.org'])]}
  r['retention']['activity']=3
  k=store.policy_check(text=file(r))
  self.assertEqual({x['section'] for x in k['dry_run']['from_now_on']},{'internet','retention'})

class PolicyCodeRoleTests(AdminBase):
 def setUp(self): super().setUp(); keep_rules(self); self.t=tag()
 def ok(self,r): self.assertEqual(r.status_code,200,r.text); return r.json()
 def test_auditors_check_security_admins_load_their_sections_owners_load_all_and_loads_are_audited(self):
  sec,_=self.make_admin('pcs-'+self.t,'security'); aud,_=self.make_admin('pca-'+self.t,'auditor'); own,_=self.make_admin('pco-'+self.t,'owner')
  plain=self.session('pcn-'+self.t)
  doc=json.loads(self.ok(self.me(aud,'policy_export'))['text']); self.assertEqual(doc['hub_mode'],'multi')
  self.assertIn('people',doc['rules']['approvals']); self.assertIn('people',doc['rules']['guardrails'])
  r=doc['rules']; r['guardrails']['keys']=dict(r['guardrails']['keys'],per_hour=5000); r['retention']['prompts']=9
  text=file(r)
  k=self.ok(self.me(aud,'policy_check',text=text)); self.assertEqual(k['refused_sections'],['guardrails','retention'])
  self.assertEqual(self.me(aud,'policy_apply',text=text).status_code,403)
  k=self.ok(self.me(sec,'policy_check',text=text)); self.assertEqual(k['refused_sections'],['retention'])
  e=self.me(sec,'policy_apply',text=text); self.assertEqual(e.status_code,403); self.assertIn('retention',e.json()['error'])
  only_guard=file(dict(guardrails=r['guardrails']))
  self.assertEqual(self.ok(self.me(sec,'policy_apply',text=only_guard))['changed'],'guardrails')
  out=self.ok(self.me(own,'policy_apply',text=text,note='owner load'))
  self.assertEqual(out['changed'],'retention')
  self.assertNotEqual(self.me(plain,'policy_export').status_code,200)
  with store.connect() as c:
   got=c.execute("SELECT op,outcome,detail FROM audit_trail WHERE op='policy_apply' ORDER BY id DESC LIMIT 3").fetchall()
  self.assertTrue(got); self.assertEqual(got[0]['outcome'],'ok'); self.assertNotIn('owner load',got[0]['detail'] or '')
  vs=self.ok(self.me(aud,'policy_versions'))['versions']; self.assertEqual(vs[0]['version'],out['version'])
 def test_people_rules_load_on_a_multi_user_hub(self):
  own,_=self.make_admin('pcp-'+self.t,'owner'); sam=store.person_add('Sam policy '+self.t)['id']
  r=rules()
  r['approvals']['people']=[dict(person=dict(id='',name='Sam policy '+self.t),deploys=True,removals=False),dict(person=dict(id='nobody',name='Nobody '+self.t),deploys=True)]
  r['guardrails']['persons']=[dict(person=dict(id=sam,name=''),actions=['save'],per_minute=10)]
  k=self.ok(self.me(own,'policy_check',text=file(r)))
  self.assertIn('Nobody '+self.t,' '.join(w['text'] for w in k['warnings']))
  self.assertEqual(len([c for c in k['changes'] if c['section'] in ('approvals','guardrails')]),2)
  self.ok(self.me(own,'policy_apply',text=file(r),expect_sha256=k['sha256']))
  now=rules()
  self.assertIn(dict(person=dict(id=sam,name='Sam policy '+self.t),deploys=True,removals=False),now['approvals']['people'])
  self.assertEqual([x for x in now['guardrails']['persons'] if x['person']['id']==sam][0]['per_minute'],10)
 def test_the_portal_has_the_panel_and_script(self):
  html=(ROOT/'static'/'index.html').read_text(encoding='utf-8')
  self.assertLess(html.index('static/js/policy-code.js'),html.index('static/js/settings-page.js'))
  js=(ROOT/'static'/'js'/'policy-code.js').read_text(encoding='utf-8')
  for kind,name in re.findall(r'^(?:async\s+)?(const|let|var|class|function)\s+([A-Za-z_$][\w$]*)',js,re.M): self.assertTrue(name.startswith(('policyCode','POLICY_CODE')),name)
  page=(ROOT/'static'/'js'/'settings-page.js').read_text(encoding='utf-8')
  for name in ('policyCodeBuild','policyCodeLoad',"'settings-policy-code'"): self.assertIn(name,page)
  from hubweb import portal_login, operations
  self.assertIn('policy_apply',portal_login.STEPUP); self.assertNotIn('policy_apply',operations.UNAUDITED)
