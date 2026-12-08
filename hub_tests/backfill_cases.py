"""Retroactive token usage backfill, remote usage_backfill_request tasks, and OAuth report_usage / usage_mine cleanups."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import calendar, secrets, types
import store
from hubstore import admins as _admins, guardrails as _guardrails, usage_cost as uc
from hub_tests.alerts_people_cases import AlertBase
from hub_tests.teamwork_users_cases import single
from hub_tests.usage_cost_cases import entry, reset_usage
from hubweb import audit_web, mcp_usage, operations
__all__=['BackfillWindowTests','BackfillRequestTests','OAuthReportUsageTests']

def _prior_month_ts(days_back=90):
 """A timestamp guaranteed to be in an earlier calendar month and at least `days_back` days ago."""
 now=time.time(); t=time.gmtime(now)
 cur_start=calendar.timegm((t.tm_year,t.tm_mon,1,0,0,0))
 ts=now-days_back*86400
 if ts>=cur_start: ts=cur_start-10*86400
 return ts

def _month_of(ts):
 t=time.gmtime(ts)
 return f'{t.tm_year:04d}-{t.tm_mon:02d}'

def _mcp_ctx(key,address='198.51.100.42'):
 call=audit_web.Call({'client':(address,1234),'headers':[]}); call.key=key
 return types.SimpleNamespace(request_context=types.SimpleNamespace(request=types.SimpleNamespace(scope={'device_id':key,'aihub_call':call})))

def _make_oc(label,user=None):
 tid='oc_'+secrets.token_hex(8); tok='aio_'+secrets.token_urlsafe(24); now=time.time()
 with store.connect() as c:
  c.execute('INSERT INTO tokens(id,label,hash,created,expires) VALUES(?,?,?,?,?)',(tid,label,store._hash_token(tok),now,now+3600))
  if user: c.execute('INSERT OR REPLACE INTO token_users VALUES(?,?,?)',(tid,user,now))
 return tid,tok

class BackfillWindowTests(AlertBase):
 def setUp(self):
  super().setUp(); reset_usage(); self.addCleanup(reset_usage); self.addCleanup(single)
  self.k=store.tokens_create('Backfill laptop '+self.t)['id']; self.p=store.create_project('Backfill '+self.t)['id']

 def test_backfill_window_enforces_40d_default_and_keep_days_when_true(self):
  old_120=_prior_month_ts(120)
  old_395=time.time()-395*86400
  too_old=time.time()-405*86400
  # Default backfill=False keeps the exact 40-day limit
  with self.assertRaisesRegex(ValueError,'last 40 days'):
   store.usage_tokens_report(self.k,[entry(event='bf:old120',at=old_120,project_id=self.p)])
  # Non-boolean backfill is rejected
  for bad in ('true',1,None):
   with self.assertRaisesRegex(ValueError,'backfill must be true or false'):
    store.usage_tokens_report(self.k,[entry(event='bf:bad')],backfill=bad)
  # backfill=True accepts entries up to keep_days (default 400)
  res=store.usage_tokens_report(self.k,[entry(event='bf:120',at=old_120,project_id=self.p,input=5000,output=500),
                                        entry(event='bf:395',at=old_395,project_id=self.p,input=2000,output=200)],backfill=True)
  self.assertEqual(res,{'saved':2})
  view=store.usage_cost(month=_month_of(old_120),by='project')
  rows={r['id']:r for r in view['rows']}
  self.assertEqual((rows[self.p]['input'],rows[self.p]['output'],rows[self.p]['reports']),(5000,500,1))
  # Entries older than keep_days are rejected even with backfill=True
  with self.assertRaisesRegex(ValueError,'last 400 days'):
   store.usage_tokens_report(self.k,[entry(event='bf:405',at=too_old)],backfill=True)
  # When keep_days is lowered below 40 (e.g. 30), backfill=True never accepts entries older than keep_days
  store.usage_cost_settings_set(keep_days=30)
  with self.assertRaisesRegex(ValueError,'last 30 days'):
   store.usage_tokens_report(self.k,[entry(event='bf:35',at=time.time()-35*86400)],backfill=True)
  self.assertEqual(store.usage_tokens_report(self.k,[entry(event='bf:25',at=time.time()-25*86400)],backfill=True),{'saved':1})
  store.usage_cost_tick()   # accepted entry survives tick without immediate purge
  with store.connect() as c:
   ev={r[0] for r in c.execute('SELECT event FROM usage_tokens WHERE key=?',(self.k,))}
  self.assertIn('bf:25',ev)

 def test_backfill_is_idempotent_without_double_counting(self):
  ts=_prior_month_ts(75); ev='claude:abc123def456'
  self.assertEqual(store.usage_tokens_report(self.k,[entry(event=ev,at=ts,project_id=self.p,input=4000,output=400)],backfill=True),{'saved':1})
  # Resending exact same event replaces rather than adds
  self.assertEqual(store.usage_tokens_report(self.k,[entry(event=ev,at=ts,project_id=self.p,input=4000,output=400)],backfill=True),{'saved':1})
  # Resending updated running total for same event overwrites cleanly
  self.assertEqual(store.usage_tokens_report(self.k,[entry(event=ev,at=ts,project_id=self.p,input=7500,output=750)],backfill=True),{'saved':1})
  view=store.usage_cost(month=_month_of(ts),by='project')
  row={r['id']:r for r in view['rows']}[self.p]
  self.assertEqual((row['input'],row['output'],row['reports']),(7500,750,1))

 def test_prior_month_backfill_never_triggers_current_month_budget_alert(self):
  self.on(['budgets'])
  store.usage_budget_set('hub',amount=0.001,warn_at=50)
  store.usage_budget_set('project',self.p,amount=0.001,warn_at=50)
  prior=_prior_month_ts(65)
  # Large spend in a prior month ($300+ worth of tokens)
  store.usage_tokens_report(self.k,[entry(event='bf:prior',at=prior,project_id=self.p,input=10_000_000,output=1_000_000)],backfill=True)
  uc._UC_LAST[0]=0.0
  store.usage_cost_tick()
  self.assertEqual(self.texts(),[])
  # Current-month spend still fires the alert as expected
  store.usage_tokens_report(self.k,[entry(event='bf:now',project_id=self.p,input=10_000,output=1_000)],backfill=True)
  uc._UC_LAST[0]=0.0
  store.usage_cost_tick()
  self.assertGreaterEqual(len(self.texts()),1)

class BackfillRequestTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}

 def setUp(self):
  reset_usage(); self.addCleanup(reset_usage); self.t=tag()
  self.created_keys=[]
  self.addCleanup(self._cleanup)

 def _cleanup(self):
  with store.connect() as c:
   for kid in self.created_keys:
    c.execute('DELETE FROM tasks WHERE target=?',(kid,))
    c.execute('DELETE FROM grants WHERE device=?',(kid,))
    c.execute('DELETE FROM tokens WHERE id=?',(kid,))

 def device(self,label,fp=None,enroll=True):
  t=store.tokens_create(f'bf-{label}-{self.t}'); self.created_keys.append(t['id'])
  h={'Authorization':'Bearer '+t['token']}
  if fp: h['X-AIHub-Fingerprint']=fp
  if enroll and fp:
   r=self.rpc(h,'device_enroll',info={'hostname':'bf-box-'+label,'client':'aihub-1.26.0'})
   self.assertEqual(r.status_code,200,r.text)
  return t['id'],h

 def rpc(self,headers,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=headers)

 def test_tasks_status_finished_index_exists(self):
  with store.connect() as c:
   idx=c.execute("SELECT name FROM sqlite_master WHERE type='index' AND name='tasks_status_finished'").fetchone()
  self.assertIsNotNone(idx)

 def test_usage_backfill_request_queues_deduplicates_clamps_and_restricted_keys_claim(self):
  fp1=sha(os.urandom(6)); fp2=sha(os.urandom(6)); fp_stale=sha(os.urandom(6))
  a,ha=self.device('open',fp1)
  b,hb=self.device('restricted',fp2)
  stale,_=self.device('stale',fp_stale)
  loose,_=self.device('loose',fp=None,enroll=False)
  p_other=store.create_project('bf-other-'+self.t)['id']
  store.device_restrict(b,True)   # restricted with NO project grants!
  store.task_create(p_other,b,'sync')   # ungranted project task must remain invisible to b
  with store.connect() as c:
   c.execute('UPDATE tokens SET last_seen=? WHERE id=?',(time.time()-40*86400,stale))
  # Devices cannot call usage_backfill_request
  self.assertEqual(self.rpc(ha,'usage_backfill_request').status_code,400)
  # Validation errors
  for bad in (dict(days=0),dict(days=3651),dict(days=True),dict(days='90'),dict(device_id=123),dict(device_id='nope-id')):
   self.assertEqual(self.rpc(self.web,'usage_backfill_request',**bad).status_code,400,bad)
  # Queue for all active enrolled devices (both unrestricted and restricted, skipping stale & unenrolled)
  r=self.rpc(self.web,'usage_backfill_request',days=90); self.assertEqual(r.status_code,200,r.text)
  body=r.json()
  self.assertEqual(body['days'],90)
  self.assertIn(a,body['devices']); self.assertIn(b,body['devices'])
  self.assertNotIn(stale,body['devices']); self.assertNotIn(loose,body['devices'])
  self.assertEqual(body['queued'],len(body['devices']))
  # Re-calling deduplicates and widens days cleanly (no duplicate pending task rows!)
  r2=self.rpc(self.web,'usage_backfill_request',days=250); self.assertEqual(r2.status_code,200,r2.text)
  r3=self.rpc(self.web,'usage_backfill_request',days=60); self.assertEqual(r3.status_code,200,r3.text)
  for did in (a,b):
   pending=[t for t in store.tasks_list(target=did,limit=50) if t['kind']=='usage_backfill' and t['status']=='pending']
   self.assertEqual(len(pending),1)
   self.assertEqual((pending[0]['project'],pending[0]['name']),('','250'))
  # Restricted key claims ONLY the usage_backfill task (never the ungranted project sync task) and can report it done
  claimed_b=self.rpc(hb,'tasks_claim').json()
  self.assertEqual([(t['kind'],t['project'],t['name']) for t in claimed_b],[('usage_backfill','','250')])
  rep=self.rpc(hb,'tasks_report',task_id=claimed_b[0]['id'],status='done',result='Backfilled 12 entries')
  self.assertEqual(rep.status_code,200,rep.text)
  # RPC usage_tokens_report works with backfill=True for restricted key (no project_id)
  ts=_prior_month_ts(100)
  r_bf=self.rpc(hb,'usage_tokens_report',entries=[entry(event='bf:rpc1',at=ts)],backfill=True)
  self.assertEqual(r_bf.status_code,200,r_bf.text); self.assertEqual(r_bf.json(),{'saved':1})
  # Clamping to keep_days + single device_id and pc-... targeting
  store.usage_cost_settings_set(keep_days=120)
  # Clear a's pending task first by claiming it
  self.rpc(ha,'tasks_claim')
  one=self.rpc(self.web,'usage_backfill_request',days=400,device_id=a).json()
  self.assertEqual(one,{'queued':1,'days':120,'devices':[a]})
  pc_id='pc-'+fp1[:12]
  by_pc=self.rpc(self.web,'usage_backfill_request',days=400,device_id=pc_id).json()
  self.assertEqual(by_pc,{'queued':1,'days':120,'devices':[a]})
  # Admin wiring: owners/co-owners only, audit-logged
  self.assertIn('usage_backfill_request',operations.ADMIN)
  self.assertNotIn('usage_backfill_request',operations.UNAUDITED)
  self.assertTrue(_admins.admin_may('owner','usage_backfill_request'))
  for role in ('auditor','people','security'):
   self.assertFalse(_admins.admin_may(role,'usage_backfill_request'),role)

 def test_multi_user_person_device_can_claim_and_report_usage_backfill(self):
  self.addCleanup(single)
  store.hub_mode_set('multi')
  sam=store.person_add('BF Sam '+self.t,role='member')
  fp=sha(os.urandom(6))
  t=store.tokens_create(f'bf-sam-{self.t}',user=sam['id']); self.created_keys.append(t['id'])
  h={'Authorization':'Bearer '+t['token'],'X-AIHub-Fingerprint':fp}
  self.assertEqual(self.rpc(h,'device_enroll',info={'hostname':'sam-box','client':'aihub-1.26.0'}).status_code,200)
  res=self.rpc(self.web,'usage_backfill_request',days=180,device_id=t['id'])
  self.assertEqual(res.status_code,200,res.text)
  self.assertEqual(res.json(),{'queued':1,'days':180,'devices':[t['id']]})
  claimed=self.rpc(h,'tasks_claim').json()
  self.assertEqual([(x['kind'],x['project'],x['name']) for x in claimed],[('usage_backfill','','180')])
  rep=self.rpc(h,'tasks_report',task_id=claimed[0]['id'],status='done',result='ok')
  self.assertEqual(rep.status_code,200,rep.text)

class OAuthReportUsageTests(AlertBase):
 def setUp(self):
  super().setUp(); reset_usage(); audit_web.forget()
  self.addCleanup(reset_usage); self.addCleanup(single); self.addCleanup(audit_web.forget)
  self.p=store.create_project('OAuth P1 '+self.t)['id']
  self.q=store.create_project('OAuth P2 '+self.t)['id']
  self.oc_ids=[]
  self.addCleanup(self._clean_oc)
  self.report=audit_web.audited(mcp_usage.report_usage,'report_usage')
  self.mine=audit_web.audited(mcp_usage.usage_mine,'usage_mine')

 def _clean_oc(self):
  with store.connect() as c:
   for oid in self.oc_ids:
    c.execute('DELETE FROM grants WHERE device=?',(oid,))
    c.execute('DELETE FROM token_users WHERE token=?',(oid,))
    c.execute('DELETE FROM tokens WHERE id=?',(oid,))

 def make_oc(self,name,user=None):
  oid,_=_make_oc(f'Connector: {name} {self.t}',user=user)
  self.oc_ids.append(oid)
  return oid

 def test_docstring_and_checkins_wiring(self):
  self.assertIn('report_usage',audit_web.CHECKINS)
  self.assertIn('report_usage',_guardrails.UNCOUNTED)
  self.assertEqual(audit_web.kind_of('report_usage'),'checkin')
  doc=mcp_usage.report_usage.__doc__
  self.assertIn('exact token counts',doc)
  self.assertIn('never estimate',doc)
  self.assertIn('do not report them twice',doc)

 def test_oc_modes_unrestricted_restricted_readonly_and_audit_trail(self):
  # 1. Unrestricted oc_
  oc_free=self.make_oc('free')
  before=store.audit_trail_list(limit=1)['head']
  res=self.report(1000,200,model='claude-sonnet-4-6',project_id=self.p,agent='claude-duet',event_id='oc:1',ctx=_mcp_ctx(oc_free))
  self.assertEqual(res,{'saved':1})
  self.assertEqual(self.report(500,50,model='claude-sonnet-4-6',project_id='',event_id='oc:2',ctx=_mcp_ctx(oc_free)),{'saved':1})
  # Checkin: successful report_usage must NOT spam audit_trail!
  self.assertEqual([e for e in store.audit_trail_list(after_id=before,limit=50)['entries'] if e['op']=='report_usage'],[])
  self.assertEqual(self.mine(ctx=_mcp_ctx(oc_free))['totals']['reports'],2)

  # 2. Project-scoped (restricted=1) oc_
  oc_scoped=self.make_oc('scoped')
  store.device_restrict(oc_scoped,True); store.access_grant(self.p,oc_scoped)
  self.assertEqual(self.report(800,100,model='claude-sonnet-4-6',project_id=self.p,event_id='oc:s1',ctx=_mcp_ctx(oc_scoped)),{'saved':1})
  self.assertEqual(self.report(400,50,model='claude-sonnet-4-6',project_id='',event_id='oc:s2',ctx=_mcp_ctx(oc_scoped)),{'saved':1})
  # Ungranted project -> Forbidden (NOT ValueError) and audit trail records outcome='refused'!
  before_ref=store.audit_trail_list(limit=1)['head']
  with self.assertRaises(store.Forbidden):
   self.report(300,50,model='claude-sonnet-4-6',project_id=self.q,event_id='oc:s3',ctx=_mcp_ctx(oc_scoped))
  refused=[e for e in store.audit_trail_list(after_id=before_ref,limit=50)['entries'] if e['op']=='report_usage']
  self.assertEqual(len(refused),1)
  self.assertEqual((refused[0]['outcome'],refused[0]['project'],refused[0]['key']),('refused',self.q,oc_scoped))

  # 3. Read-only (read_only=1) oc_
  oc_ro=self.make_oc('ro')
  store.key_policy(oc_ro,True,False)
  self.assertEqual(self.report(600,60,model='claude-sonnet-4-6',project_id=self.p,event_id='oc:r1',ctx=_mcp_ctx(oc_ro)),{'saved':1})
  self.assertEqual(self.mine(ctx=_mcp_ctx(oc_ro))['totals']['input'],600)

 def test_oc_multi_user_and_people_see_own_off(self):
  store.hub_mode_set('multi')
  owner_oc=self.make_oc('owner')
  sam=store.person_add('OAuth Sam '+self.t,role='member')
  val=store.person_add('OAuth Val '+self.t,role='viewer')
  store.project_member_set(self.p,sam['id'],'member')
  store.project_member_set(self.p,val['id'],'viewer')
  sam_oc=self.make_oc('sam',user=sam['id'])
  val_oc=self.make_oc('val',user=val['id'])
  # Member & viewer can report for their project and for ''
  self.assertEqual(self.report(1200,120,model='claude-sonnet-4-6',project_id=self.p,event_id='oc:m1',ctx=_mcp_ctx(sam_oc)),{'saved':1})
  self.assertEqual(self.report(900,90,model='claude-sonnet-4-6',project_id=self.p,event_id='oc:v1',ctx=_mcp_ctx(val_oc)),{'saved':1})
  self.assertEqual(self.report(300,30,model='claude-sonnet-4-6',project_id='',event_id='oc:m2',ctx=_mcp_ctx(sam_oc)),{'saved':1})
  # Non-member project -> Forbidden + audit outcome='refused'
  before=store.audit_trail_list(limit=1)['head']
  with self.assertRaises(store.Forbidden):
   self.report(100,10,model='claude-sonnet-4-6',project_id=self.q,event_id='oc:m3',ctx=_mcp_ctx(sam_oc))
  ref=[e for e in store.audit_trail_list(after_id=before,limit=50)['entries'] if e['op']=='report_usage']
  self.assertEqual(len(ref),1); self.assertEqual(ref[0]['outcome'],'refused')
  # Attributed properly by person
  by_person={r['id']:r for r in store.usage_cost(by='person')['rows']}
  self.assertEqual(by_person[sam['id']]['input'],1500)
  self.assertEqual(by_person[val['id']]['input'],900)
  # usage_mine works while people_see_own='on'
  self.assertEqual(self.mine(ctx=_mcp_ctx(sam_oc))['totals']['input'],1500)
  self.assertEqual(self.mine(ctx=_mcp_ctx(val_oc))['totals']['input'],900)
  # When owner turns people_see_own='off', person keys are refused with Forbidden, while owner's own key still works
  store.usage_cost_settings_set(people_see_own='off')
  with self.assertRaisesRegex(store.Forbidden,'does not show people'):
   self.mine(ctx=_mcp_ctx(sam_oc))
  with self.assertRaisesRegex(store.Forbidden,'does not show people'):
   store.usage_mine(val_oc)
  self.assertEqual(self.mine(ctx=_mcp_ctx(owner_oc))['totals']['reports'],0)
