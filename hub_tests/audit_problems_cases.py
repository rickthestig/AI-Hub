"""Refusals and failures in the audit trail (hub 1.83.0; hubstore/audit_trail.py, hubweb/audit_web.py): why each one was refused or failed
(a reason and the hub's own message, with anything that looks like a secret removed), who did it (person, key, agent, session and computer),
the background work that fails away from any request (deploys, handoffs, the board, Git links, routines, backups, declined approvals), the
Refused or failed and Reason filters, the CSV's reason and why columns, and the seven-day summary on the portal."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import csv, io, json
from hubstore import audit_trail as at
from hubweb import audit_web
__all__=['AuditProblemStore','AuditProblemBackground','AuditProblemWeb']

def entries(**filters): return store.audit_trail_list(limit=500,**filters)['entries']
SECRET='ghp_'+'A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8'

class AuditProblemStore(unittest.TestCase):
 def test_each_kind_of_error_gets_a_reason(self):
  from hubstore.guardrails import GuardrailRefused, RateLimited
  from hubstore.holds import Held
  from hubstore.save_hooks import Refused
  cases=[(store.Forbidden('Read-only key'),('refused','permission')),(GuardrailRefused('agents are stopped','stop'),('refused','guardrail')),
   (RateLimited('too many',3),('refused','rate_limited')),(Held('A legal hold covers this project'),('refused','legal_hold')),
   (Refused('Locked: nothing saved.'),('refused','locked')),(ValueError('Secret: nothing saved.'),('refused','secret')),
   (ValueError('Conflict: server revision is 4; read it again'),('refused','stale_base')),
   (Refused('Git link: nothing saved. This project is linked'),('refused','git_link')),(ValueError('Git link: the pull request was not opened'),('failed','git')),
   (Refused('Storage quota: this project uses 9 MB'),('refused','quota')),
   (store.Forbidden("This project needs the owner's yes before files are removed or a revision is restored"),('refused','removal_guard')),
   (Refused('A save check said no'),('refused','save_check')),(ValueError('No such project'),('failed','invalid')),(RuntimeError('boom'),('failed','error'))]
  for error,want in cases: self.assertEqual(at.audit_trail_reason(error),want,repr(error))
  e=ValueError('odd'); e.audit_reason='locked'; self.assertEqual(at.audit_trail_reason(e),('refused','locked'))   # an exception may say it itself
 def test_a_problem_names_who_and_why_without_secrets(self):
  label='problem-key-'+tag(); k=store.tokens_create(label)
  with store.connect() as c: c.execute('UPDATE tokens SET info=? WHERE id=?',(json.dumps({'hostname':'build-box','agent':'Codex'}),k['id']))
  t='prob'+tag()
  store.audit_trail_problem('task_failed','failed','deploy',f'npm test failed; token {SECRET} rejected',key=k['id'],target=t,project='p-'+t,
   session='s-'+t,agent='Claude Code',detail=dict(revision=7))
  [e]=entries(q=t)
  self.assertEqual((e['outcome'],e['kind'],e['op'],e['key_label'],e['person'],e['computer'],e['agent'],e['session'],e['project']),
                   ('failed','change','task_failed',label,'Owner','build-box','Claude Code','s-'+t,'p-'+t))
  self.assertEqual((e['detail']['reason'],e['detail']['revision']),('deploy',7)); self.assertIn('npm test failed',e['detail']['why'])
  self.assertNotIn(SECRET,json.dumps(entries(q=t)))   # removed from the why
  store.audit_trail_problem('odd',outcome='ok',reason='nonsense',key_label='Somebody',target=t+'-b')   # never an ok entry or an unknown reason
  [e]=entries(q=t+'-b'); self.assertEqual((e['outcome'],e['detail']['reason'],e['key_label']),('failed','error','Somebody'))
  self.assertTrue(store.audit_trail_verify()['ok'])
 def test_a_problem_inside_another_transaction_is_written_just_after(self):
  t='later'+tag()
  with store.connect() as c:
   c.execute('BEGIN IMMEDIATE')
   self.assertIsNone(store.audit_trail_problem('board_needs_you','failed','board','could not do it',target=t,later=True))
  with store.connect() as c: self.assertIsNone(c.execute('SELECT 1 FROM audit_trail WHERE target=?',(t,)).fetchone())
  [e]=entries(q=t); self.assertEqual((e['op'],e['detail']['reason']),('board_needs_you','board'))   # a list writes what waits
  self.assertEqual(store.audit_trail_flush(),0)
 def test_refused_or_failed_and_reason_and_agent_or_computer_filters(self):
  t='filt'+tag(); k=store.tokens_create('filter-key-'+t)
  with store.connect() as c: c.execute('UPDATE tokens SET info=? WHERE id=?',(json.dumps({'hostname':'pc-'+t}),k['id']))
  ok=store.audit_trail_record('f_ok',target=t,agent='agent-'+t)
  ref=store.audit_trail_record('f_ref',outcome='refused',target=t,detail=dict(reason='locked',why='Locked: x'))
  bad=store.audit_trail_record('f_bad',outcome='failed',target=t,key=k['id'],detail=dict(reason='invalid',why='No such project'))
  self.assertEqual([e['id'] for e in entries(q=t,outcome='problems')],[bad,ref])
  self.assertEqual([e['id'] for e in entries(q=t,reason='locked')],[ref])
  self.assertEqual([e['id'] for e in entries(q=t,who='agent-'+t)],[ok])        # an agent's name
  self.assertEqual([e['id'] for e in entries(q=t,who='pc-'+t)],[bad])          # a computer's name
  with self.assertRaises(ValueError): store.audit_trail_list(reason='because')
  with self.assertRaises(ValueError): store.audit_trail_list(outcome='problem')
 def test_a_long_detail_keeps_its_reason_and_why(self):
  t='long'+tag()
  store.audit_trail_record('long_test',outcome='refused',target=t,detail=dict(reason='permission',why='Read-only key',notes=['x'*300]*20))
  [e]=entries(q=t); d=e['detail']
  self.assertEqual((d['reason'],d['why']),('permission','Read-only key')); self.assertIn('cut',d)
  self.assertLessEqual(len(json.dumps(d,ensure_ascii=False,sort_keys=True)),at.AT_DETAIL); self.assertTrue(store.audit_trail_verify()['ok'])
 def test_the_csv_has_reason_and_why_columns(self):
  t='csv'+tag()
  store.audit_trail_record('csv_test',outcome='refused',target=t,detail=dict(reason='stale_base',why='Conflict: server revision is 4'))
  out=store.audit_trail_export('csv',q=t,outcome='problems',reason='stale_base')
  rows=list(csv.DictReader(io.StringIO(out['content']))); self.assertEqual(len(rows),1)
  self.assertEqual((rows[0]['reason'],rows[0]['why'],rows[0]['outcome']),('stale_base','Conflict: server revision is 4','refused'))
  j=json.loads(store.audit_trail_export('json',q=t,reason='stale_base')['content']); self.assertEqual(j['filters'],{'q':t,'reason':'stale_base'})
 def test_the_summary_counts_problems_by_reason_agent_and_computer(self):
  t='sum'+tag(); p='proj-'+t
  for i in range(3): store.audit_trail_record('save_'+t,outcome='refused',project=p,agent='agent-'+t,detail=dict(reason='locked',why='Locked'))
  store.audit_trail_record('read_'+t,outcome='failed',project=p,detail=dict(reason='invalid',why='No such file'))
  store.audit_trail_record('fine_'+t,project=p)
  s=store.audit_trail_problems(days=1,project=p)
  self.assertEqual((s['total'],s['refused'],s['failed']),(4,3,1))
  self.assertEqual(s['by_reason'],[dict(name='locked',count=3),dict(name='invalid',count=1)])
  self.assertEqual(s['by_agent'][0],dict(name='agent-'+t,count=3)); self.assertEqual(s['by_op'][0],dict(name='save_'+t,count=3))
  self.assertEqual(len(s['newest']),4)
  for bad in (dict(days=0),dict(days=400),dict(days='7'),dict(project=5)):
   with self.assertRaises(ValueError,msg=bad): store.audit_trail_problems(**bad)

class AuditProblemBackground(unittest.TestCase):
 def test_a_deploy_that_failed_on_a_computer_names_the_computer_and_the_error(self):
  p=store.create_project('problem deploy '+tag())['id']; home=store.tokens_create('deploy-box-'+tag())
  store.device_register(home['id'],{'hostname':'deploy-host'})
  store.home_set(p,home['id']); save(p,{'a.txt':'1'})
  [task]=store.tasks_claim(home['id'])
  store.tasks_report(home['id'],task['id'],'failed',f'Pulled revision 0 -> 1\nnpm ci ok\nError: tests failed (2 of 40)\nexport TOKEN={SECRET}')
  [e]=[e for e in entries(op='task_failed',project=p)]
  self.assertEqual((e['outcome'],e['key'],e['computer'],e['via'],e['detail']['reason'],e['detail']['revision']),('failed',home['id'],'deploy-host','computer','deploy',1))
  self.assertIn('tests failed',e['detail']['why']); self.assertNotIn(SECRET,json.dumps(e))
  self.assertEqual(e['detail']['asked_by'],'a save')
 def test_a_handoff_failed_or_declined_on_another_computer(self):
  p=store.create_project('problem handoff '+tag())['id']; a=store.tokens_create('sender-'+tag())['id']; b=store.tokens_create('receiver-'+tag())['id']
  save(p,{'a.txt':'1'})
  h=store.handoff_create(a,p,b,note='do it')['id']
  store.handoff_report(b,h,'failed','claude: command not found')
  [e]=entries(op='handoff_failed',who=b)
  self.assertEqual((e['outcome'],e['target'],e['project'],e['detail']['reason'],e['detail']['why']),('failed',h,p,'handoff','claude: command not found'))
  h2=store.handoff_create(a,p,b,note='again')['id']; store.handoff_report(b,h2,'declined')
  [e]=entries(op='handoff_declined',who=b); self.assertEqual((e['outcome'],e['detail']['reason']),('refused','declined'))
 def test_a_quick_task_an_agent_failed_or_declined(self):
  a=store.tokens_create('asker-'+tag())['id']; b=store.tokens_create('doer-'+tag())['id']
  h=store.prompt_handoff_create(a,'Run the tests',b,'claude')['id']
  store.prompt_handoff_reply(b,h,'The tests could not start: no node here',failed=True)
  [e]=entries(op='prompt_handoff_failed',who=b)
  self.assertEqual((e['outcome'],e['agent'],e['detail']['reason'],e['detail']['handoff']),('failed','claude','handoff',h))
  self.assertIn('no node here',e['detail']['why'])
  h2=store.prompt_handoff_create(a,'Another',b,'claude')['id']; store.prompt_handoff_report(b,h2,'declined','Not now')
  [e]=entries(op='prompt_handoff_declined',who=b); self.assertEqual((e['outcome'],e['detail']['why']),('refused','Not now'))
 def test_a_declined_removal_names_the_key_that_asked(self):
  p=store.create_project('problem removal '+tag())['id']; save(p,{'a.txt':'1','b.txt':'2'})
  store.removal_guard_set(p,True); k=store.tokens_create('remover-'+tag())['id']
  with self.assertRaises(store.Forbidden): store.checkpoint(p,1,'drop',deleted=['b.txt'],auth=k)
  [item]=[i for i in store.approvals_inbox()['waiting'] if i['kind']=='removal' and i['project']==p]
  store.approval_decline(item['id'])
  [e]=entries(op='approval_declined',project=p)
  self.assertEqual((e['outcome'],e['key'],e['detail']['reason'],e['detail']['decided_by']),('refused',k,'declined','You (portal)'))
  self.assertIn('remove 1 file',e['detail']['why'])
 def test_a_routine_that_could_not_be_sent(self):
  k=store.tokens_create('routine-to-'+tag())['id']; t='Routine '+tag()
  r=store.routine_save(name=t,prompt='Say hello',to=k)
  store.tokens_revoke(k)
  run=store.routine_run(r['id']); self.assertEqual(run['outcome'],'failed')
  [e]=entries(op='routine_failed',q=t)
  self.assertIn(e['outcome'],('refused','failed')); self.assertEqual((e['key_label'],e['target'],e['detail']['reason']),('Routine',t,'routine'))
  self.assertTrue(e['detail']['why'])
  store.routine_delete(r['id'])

class AuditProblemWeb(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app,raise_server_exceptions=False)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}
 def setUp(self):
  audit_web.forget(); self.label='problem-web-'+tag(); k=store.tokens_create(self.label); self.key=k['id']; self.token=k['token']
 def tearDown(self): store.audit_trail_settings_set(reads='auto'); audit_web.forget()
 def rpc(self,op,ip='203.0.113.77',**args):
  return self.http.post('/api/rpc',json={'op':op,'args':args},headers={'Authorization':'Bearer '+self.token,'X-Real-IP':ip})
 def test_a_save_on_an_old_revision_is_refused_with_why_and_who(self):
  p=store.create_project('problem stale '+tag())['id']; save(p,{'a.txt':'1'}); save(p,{'a.txt':'2'})
  with store.connect() as c: c.execute('UPDATE tokens SET info=? WHERE id=?',(json.dumps({'hostname':'laptop-x','agent':'claude-duet'}),self.key))
  r=self.rpc('checkpoint',project_id=p,base_revision=1,summary='late',files={'a.txt':enc('3')},session='sess-stale')
  self.assertEqual(r.status_code,409,r.text)
  e=entries(who=self.key,op='checkpoint')[0]
  self.assertEqual((e['outcome'],e['detail']['reason'],e['session'],e['agent'],e['computer'],e['key_label'],e['address']),
                   ('refused','stale_base','sess-stale','claude-duet','laptop-x',self.label,'203.0.113.77'))
  self.assertIn('Conflict:',e['detail']['why'])
 def test_a_read_only_key_refused_names_permission(self):
  store.key_policy(self.key,True,False)
  self.assertEqual(self.rpc('create_project',name='blocked '+tag()).status_code,403)
  e=entries(who=self.key)[0]; self.assertEqual((e['outcome'],e['detail']['reason']),('refused','permission'))
 def test_a_failed_read_by_a_key_is_recorded_once_even_with_reads_off(self):
  store.audit_trail_settings_set(reads='off'); audit_web.forget()
  missing='no-such-'+tag()
  for _ in range(2): self.assertNotEqual(self.rpc('get_project',project_id=missing).status_code,200)
  got=entries(who=self.key,op='get_project')
  self.assertEqual(len(got),1); self.assertEqual((got[0]['outcome'],got[0]['kind']),('failed','read')); self.assertTrue(got[0]['detail']['why'])
 def test_an_unknown_key_is_turned_away_with_a_reason(self):
  r=self.http.post('/api/rpc',json={'op':'list_projects','args':{}},headers={'Authorization':'Bearer aih_not_a_real_key_'+tag(),'X-Real-IP':'198.51.100.99'})
  self.assertIn(r.status_code,(401,403))
  e=[x for x in entries(op='key_check') if x['address']=='198.51.100.99'][0]; self.assertEqual(e['detail']['reason'],'key')
 def test_the_portal_and_auditors_read_the_summary(self):
  out=self.http.post('/api/rpc',json={'op':'audit_trail_problems','args':{'days':7}},headers=self.web); self.assertEqual(out.status_code,200,out.text)
  self.assertIn('by_reason',out.json())
  self.assertEqual(self.rpc('audit_trail_problems',days=7).status_code,400)   # not an operation an ordinary key has
  from hubstore.admins import _READS
  self.assertIn('audit_trail_problems',_READS)
 def test_the_portal_shows_why_and_filters_by_reason(self):
  js=(ROOT/'static'/'js'/'audit.js').read_text()
  for part in ("'audit-trail-reason'","['problems','Refused or failed']","api('audit_trail_problems',","'audit-why'","AUDIT_TRAIL_REASONS"):
   self.assertIn(part,js)
  self.assertEqual(set(at.AT_REASONS)-set(__import__('re').findall(r'(\w+):\'',js.split('const AUDIT_TRAIL_REASONS=')[1].split('};')[0])),set())
