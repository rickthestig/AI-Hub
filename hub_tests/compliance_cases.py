"""Compliance evidence reports (hub 1.118.0, hubstore/compliance.py, static/js/compliance.js, docs/compliance-evidence.md): the hub reads its
own settings and records and maps them to SOC 2 criteria and NIST SP 800-53 (FedRAMP High) controls; every entry says what the hub shows and
what stays outside it; the report claims no compliance, never carries a secret, changes no setting, and each saved copy has a digest."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import hashlib, json, re, unittest
from pathlib import Path
import store
from hubstore import compliance as cr, fips
from hub_tests.admins_cases import AdminBase
from hub_tests.teamwork_users_cases import single
__all__=['ComplianceStoreTests','ComplianceServerTests','ComplianceRoleTests']
ROOT=Path(__file__).resolve().parents[1]
SECRET='cmpl-'+'Zq7xR2vB9nK4mT8wL3pF6hJ1dS5'  # aihub:allow-secret (made-up test value)
SECRET_KEYS=('audit_trail','offsite_key')

def clean():
 with store.connect() as c: c.execute('DELETE FROM compliance_reports')
def digest(body):
 rest={k:v for k,v in body.items() if k!='digest'}
 return hashlib.sha256(json.dumps(rest,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode('utf-8')).hexdigest()
def meta_rows():
 with store.connect() as c: return {r[0]:r[1] for r in c.execute('SELECT key,value FROM meta').fetchall()}

class ComplianceStoreTests(unittest.TestCase):
 def setUp(self): single(); clean(); self.addCleanup(clean)
 def test_every_entry_runs_and_claims_nothing(self):
  body=store.compliance_report()
  self.assertEqual(body['kind'],'aihub-compliance-evidence'); self.assertEqual(body['framework'],'both')
  ids=[e['id'] for e in body['controls']]; self.assertEqual(len(ids),len(set(ids))); self.assertEqual(len(ids),len(cr.CONTROLS))
  for e in body['controls']:
   with self.subTest(e=e['id']):
    self.assertIn(e['status'],cr.CR_STATUSES); self.assertNotEqual(e['status'],'unknown',e)
    self.assertEqual(e['status_text'],cr.CR_STATUS_TEXT[e['status']]); self.assertTrue(e['evidence']); self.assertTrue(e['soc2'] or e['nist'])
    for ref in e['nist']: self.assertTrue(re.fullmatch(r'[A-Z]{2}-\d+(\(\d+\))?',ref),ref)
  self.assertEqual(sum(body['summary'].values()),len(ids)); self.assertIn('not an audit opinion',body['note'])
  text=json.dumps({k:v for k,v in body.items() if k!='note'}).lower()   # the note itself says what the report does not claim
  for claim in ('is compliant','meets soc 2','fedramp authorized','certified'): self.assertNotIn(claim,text)
 def test_fips_in_transit_is_a_gap_and_policies_stay_outside(self):
  by={e['id']:e for e in store.compliance_report()['controls']}
  self.assertEqual(by['fips']['status'],'partial' if fips.enforced() else 'gap'); self.assertIn('SC-13',by['fips']['nist'])
  for k in ('incident','contingency','governance','physical','vendors'): self.assertEqual(by[k]['status'],'org',k)
 def test_digest_matches_the_saved_copy_and_history_is_kept(self):
  first=store.compliance_report(verify_audit=False); self.assertEqual(first['digest'],digest(first))
  got=store.compliance_report_get(first['id']); self.assertTrue(got['digest_ok']); self.assertEqual(got['digest'],first['digest'])
  self.assertEqual({k:v for k,v in got.items() if k!='digest_ok'},first)
  with store.connect() as c: c.execute('UPDATE compliance_reports SET body=REPLACE(body,?,?) WHERE id=?',('"framework":"both"','"framework":"soc2"',first['id']))
  self.assertFalse(store.compliance_report_get(first['id'])['digest_ok'])
  with self.assertRaises(KeyError): store.compliance_report_get('cr_missing')
  old=cr.CR_KEEP; cr.CR_KEEP=3; self.addCleanup(setattr,cr,'CR_KEEP',old)
  for _ in range(4): store.compliance_report(verify_audit=False)
  listed=store.compliance_reports_list(); self.assertEqual(len(listed['reports']),3); self.assertEqual(listed['keep'],3)
  self.assertNotIn(first['id'],[r['id'] for r in listed['reports']]); self.assertIn('not an audit opinion',listed['note'])
 def test_framework_filters(self):
  soc=store.compliance_report(framework='soc2',verify_audit=False); fed=store.compliance_report(framework='fedramp',verify_audit=False)
  self.assertTrue(all(e['soc2'] and not e['nist'] for e in soc['controls'])); self.assertTrue(all(e['nist'] and not e['soc2'] for e in fed['controls']))
  self.assertNotIn('fips',[e['id'] for e in soc['controls']])   # no SOC 2 criterion names FIPS
  with self.assertRaises(ValueError): store.compliance_report(framework='iso27001')
 def test_no_secret_reaches_the_report_and_no_setting_changes(self):
  before={k:v for k,v in meta_rows().items() if k in SECRET_KEYS}
  def put():
   with store.connect() as c:
    c.execute('INSERT OR REPLACE INTO meta VALUES(?,?)',('audit_trail',json.dumps({'webhook':{'url':'https://siem.example/hook?token='+SECRET,'header':'Bearer '+SECRET}})))
    c.execute('INSERT OR REPLACE INTO meta VALUES(?,?)',('offsite_key',json.dumps(SECRET)))
  def back():
   with store.connect() as c:
    for k in SECRET_KEYS:
     c.execute('DELETE FROM meta WHERE key=?',(k,))
     if k in before: c.execute('INSERT INTO meta VALUES(?,?)',(k,before[k]))
  put(); self.addCleanup(back)
  seen=meta_rows(); body=store.compliance_report(verify_audit=False)
  self.assertNotIn(SECRET,json.dumps(body)); self.assertNotIn('siem.example',json.dumps(body))
  self.assertNotIn(SECRET,json.dumps(store.compliance_reports_list())); self.assertNotIn(SECRET,json.dumps(store.compliance_report_get(body['id'])))
  by={e['id']:e for e in body['controls']}; self.assertIn('HTTPS webhook',' '.join(by['audit-forward']['evidence']))
  self.assertEqual(meta_rows(),seen)   # reading made nothing and changed nothing
 def test_a_failing_check_shows_could_not_read(self):
  def boom(x): raise RuntimeError('nope')
  old=cr.CONTROLS; first=old[0]; cr.CONTROLS=(first[:5]+(boom,)+first[6:],)+old[1:]; self.addCleanup(setattr,cr,'CONTROLS',old)
  e=store.compliance_report(verify_audit=False)['controls'][0]; self.assertEqual(e['status'],'unknown'); self.assertEqual(e['id'],first[0])

class ComplianceServerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app,follow_redirects=False,raise_server_exceptions=False)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}
 def setUp(self): single(); clean(); self.addCleanup(clean)
 def rpc(self,op,**a): return self.http.post('/api/rpc',json={'op':op,'args':a},headers=self.web)
 def test_portal_only_ops_and_the_audit_line(self):
  from hubweb import operations
  for op in ('compliance_report','compliance_reports_list','compliance_report_get'):
   self.assertIn(op,operations.ADMIN); self.assertNotIn(op,operations.OPS); self.assertNotIn(op,operations.DEVICE)
  self.assertNotIn('compliance_report',operations.UNAUDITED)
  r=self.rpc('compliance_report',framework='soc2'); self.assertEqual(r.status_code,200,r.text); body=r.json(); self.assertEqual(body['digest'],digest(body))
  self.assertEqual(self.rpc('compliance_reports_list').json()['reports'][0]['id'],body['id'])
  self.assertTrue(self.rpc('compliance_report_get',id=body['id']).json()['digest_ok'])
  self.assertEqual(self.rpc('compliance_report',framework='nope').status_code,400)
 def test_the_portal_has_the_panel_and_its_script(self):
  html=(ROOT/'static'/'index.html').read_text(encoding='utf-8')
  self.assertLess(html.index('static/js/compliance.js'),html.index('static/js/settings-page.js'))
  js=(ROOT/'static'/'js'/'compliance.js').read_text(encoding='utf-8')
  for kind,name in re.findall(r'^(?:async\s+)?(const|let|var|class|function)\s+([A-Za-z_$][\w$]*)',js,re.M): self.assertTrue(name.startswith(('compliance','COMPLIANCE')),name)
  page=(ROOT/'static'/'js'/'settings-page.js').read_text(encoding='utf-8')
  for name in ('complianceBuild','complianceLoad',"'settings-compliance'"): self.assertIn(name,page)

class ComplianceRoleTests(AdminBase):
 def setUp(self): super().setUp(); clean(); self.addCleanup(clean)
 def ok(self,r): self.assertEqual(r.status_code,200,r.text); return r.json()
 def test_owners_security_and_auditors_read_people_admins_do_not(self):
  sec,_=self.make_admin('crs-'+self.t,'security'); aud,_=self.make_admin('cra-'+self.t,'auditor')
  own,_=self.make_admin('cro-'+self.t,'owner'); ppl,_=self.make_admin('crp-'+self.t,'people'); plain=self.session('crn-'+self.t)
  made=self.ok(self.me(aud,'compliance_report',verify_audit=False)); self.assertTrue(made['by']); self.assertNotEqual(made['by'],'the hub account')
  for t in (sec,own): self.ok(self.me(t,'compliance_report',framework='fedramp',verify_audit=False))
  for t in (sec,aud,own):
   self.assertEqual(len(self.ok(self.me(t,'compliance_reports_list'))['reports']),3)
   self.assertTrue(self.ok(self.me(t,'compliance_report_get',id=made['id']))['digest_ok'])
  for t in (ppl,plain):
   for op,a in (('compliance_report',{}),('compliance_reports_list',{}),('compliance_report_get',{'id':made['id']})):
    self.assertNotEqual(self.me(t,op,**a).status_code,200,(op,t))
