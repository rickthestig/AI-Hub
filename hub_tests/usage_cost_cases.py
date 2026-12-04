"""Hub 1.54.0: usage, cost and budgets (hubstore/usage_cost.py; the ops in hubweb/operations.py, report_usage and usage_mine in
hubweb/mcp_usage.py, me_usage in hubweb/sso_ops.py; static/js/usage-cost.js and me-usage.js). Alerts are read as in alerts_people_cases:
nothing reaches a real service. Every test puts the usage tables, prices and settings back as it found them."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import calendar, csv, io
import store
from hubstore import usage_cost as uc, access as _access, admins as _admins, guardrails as _guardrails
from hubstore.save_hooks import Refused
from hub_tests.alerts_people_cases import AlertBase, SLACK
from hub_tests.teamwork_users_cases import single
from hubweb import operations, sso_ops, audit_web
__all__=['UsageReportTests','UsagePriceTests','UsageViewTests','UsageExportTests','UsageBudgetTests','StorageQuotaTests','UsagePeopleTests','UsageWiringTests']
ROOT=Path(__file__).resolve().parents[1]
M=1_000_000

def reset_usage():
 with store.connect() as c:
  for t in ('usage_tokens','usage_budgets','usage_budget_alerts','storage_quotas','storage_measure','storage_alerts','usage_prices'): c.execute(f'DELETE FROM {t}')
  c.execute("DELETE FROM meta WHERE key='usage_cost'")
  for m,p in uc.UC_SEED.items(): c.execute('INSERT INTO usage_prices VALUES(?,?,?,?,?,?,?)',(m,*map(float,p),time.time(),'list'))
 uc._UC_LAST[0]=0.0
def entry(**kw): return dict(dict(input=1000,output=100,model='claude-sonnet-4-6'),**kw)

class Base(AlertBase):
 def setUp(self):
  super().setUp(); reset_usage(); self.addCleanup(reset_usage); self.addCleanup(single)
  self.k=store.tokens_create('Usage laptop '+self.t)['id']; self.p=store.create_project('Usage '+self.t)['id']
 def view(self,by='project',month=''): return store.usage_cost(month,by)
 def rows(self,by='project'): return {r['id']:r for r in self.view(by)['rows']}

class UsageReportTests(Base):
 def test_a_report_is_kept_and_the_same_event_replaces_it(self):
  self.assertEqual(store.usage_tokens_report(self.k,[entry(event='e1',project_id=self.p,agent='claude',session='s1')]),{'saved':1})
  store.usage_tokens_report(self.k,[entry(event='e1',input=3000,project_id=self.p,agent='claude',session='s1')])   # resent with a running total
  r=self.rows()[self.p]
  self.assertEqual((r['input'],r['output'],r['reports']),(3000,100,1))
  self.assertAlmostEqual(r['cost'],(3000*3+100*15)/M,places=4)
  store.usage_tokens_report(self.k,[entry(project_id=self.p),entry(project_id=self.p)])   # no event: each is its own
  self.assertEqual(self.rows()[self.p]['reports'],3)
  other=store.tokens_create('Usage other '+self.t)['id']
  store.usage_tokens_report(other,[entry(event='e1')])   # the same event from another key is another report
  self.assertEqual(self.view()['totals']['reports'],4)
 def test_nothing_used_is_skipped(self):
  self.assertEqual(store.usage_tokens_report(self.k,[entry(input=0,output=0,model='')]),{'saved':0})
  self.assertEqual(self.view()['totals']['reports'],0)
 def test_bad_reports_are_refused_and_nothing_is_kept(self):
  for bad,why in (([],'1 to 200'),([entry()]*201,'1 to 200'),('x','1 to 200'),([entry(input=-1)],'whole number'),([entry(output=1.5)],'whole number'),
                  ([entry(input=True)],'whole number'),([entry(input=10**13)],'whole number'),([entry(model='<synthetic>')],'model must'),
                  ([entry(cost=-1)],'cost must'),([entry(cost='1')],'cost must'),([entry(at=time.time()-41*86400)],'last 40 days'),
                  ([entry(at=time.time()+3600)],'last 40 days'),([entry(project_id='nope')],'Project not found'),([entry(colour='red')],'Unknown field'),
                  ([entry(event='x'*201)],'event must'),([entry(event='a\nb')],'event must'),(['x'],'object'),([entry(),entry(input=-5)],'whole number')):
   with self.subTest(bad=str(bad)[:60]), self.assertRaisesRegex(ValueError,why): store.usage_tokens_report(self.k,bad)
  self.assertEqual(self.view()['totals']['reports'],0)   # the good entry before a bad one was not kept either
  for who in ('web',''):
   with self.assertRaisesRegex(ValueError,'client or app key'): store.usage_tokens_report(who,[entry()])
 def test_a_restricted_key_reports_only_for_its_projects(self):
  q=store.create_project('Usage other '+self.t)['id']
  store.device_restrict(self.k,True); store.access_grant(self.p,self.k)
  store.usage_tokens_report(self.k,[entry(project_id=self.p)])
  with self.assertRaisesRegex(ValueError,'not one this key may use'): store.usage_tokens_report(self.k,[entry(project_id=q)])
 def test_one_report_and_the_keys_own_usage(self):
  store.usage_report_one(self.k,2000,200,'claude-opus-4-8',cache_read_tokens=10000,project_id=self.p,agent='codex',event_id='x')
  store.usage_report_one(self.k,2000,200,'claude-opus-4-8',cache_read_tokens=10000,project_id=self.p,agent='codex',event_id='x')
  mine=store.usage_mine(self.k)
  self.assertEqual((mine['totals']['input'],mine['totals']['cache_read'],mine['totals']['reports']),(2000,10000,1))
  self.assertAlmostEqual(mine['totals']['cost'],(2000*5+200*25+10000*0.5)/M,places=4)
  self.assertEqual([a['name'] for a in mine['agent']],['codex']); self.assertEqual(mine['budgets'],[])
  with self.assertRaisesRegex(ValueError,'client or app key'): store.usage_mine('web')
 def test_old_reports_go_after_the_kept_days(self):
  store.usage_tokens_report(self.k,[entry(event='old',at=time.time()-39*86400),entry(event='new')])
  store.usage_cost_settings_set(keep_days=30)
  store.usage_cost_tick()
  with store.connect() as c: self.assertEqual([r[0] for r in c.execute('SELECT event FROM usage_tokens')],['new'])
  for bad in (dict(keep_days=29),dict(keep_days=3651),dict(keep_days=True),dict(tz_minutes=900),dict(tz_minutes=1.5)):
   with self.subTest(bad=bad), self.assertRaisesRegex(ValueError,'whole number'): store.usage_cost_settings_set(**bad)

class UsagePriceTests(Base):
 def test_a_model_is_priced_by_the_longest_name_it_starts_with(self):
  with store.connect() as c: p=uc._prices(c)
  cache={}
  for model,want in (('claude-opus-4-6','claude-opus-4-6'),('claude-opus-4-6-20260101','claude-opus-4-6'),('claude-opus-4-6@20260101','claude-opus-4-6'),
                     ('anthropic/claude-sonnet-4-6','claude-sonnet-4-6'),('us.anthropic.claude-sonnet-4-6-v1:0','claude-sonnet-4-6'),
                     ('claude-opus-5-5[1m]','claude-opus-5-5'),('Claude-Haiku-4-5','claude-haiku-4-5'),('claude-fable-5-2','claude-fable-5-2'),
                     ('claude-fable-5','claude-fable-5')):
   with self.subTest(model=model): self.assertEqual(uc._price_for(p,model,cache)[0],want)
  for model in ('claude-opus-4-60','gpt-5','claude','','claude-opus-4'):
   with self.subTest(model=model): self.assertIsNone(uc._price_for(p,model,cache))
 def test_the_owner_changes_and_removes_prices_and_a_model_without_one_is_counted_not_priced(self):
  store.usage_tokens_report(self.k,[entry(model='acme-large-2',input=5000,output=500,project_id=self.p)])
  r=self.view(); self.assertEqual((r['totals']['cost'],r['totals']['unpriced_tokens']),(0.0,5500)); self.assertEqual(r['unpriced'],[dict(model='acme-large-2',tokens=5500)])
  got=store.usage_price_set('acme-large',input=1,output=2)['prices']
  self.assertEqual([x for x in got if x['model']=='acme-large'][0]['cache_read'],None)   # left out: a tenth of input
  r=self.view(); self.assertAlmostEqual(r['totals']['cost'],(5000*1+500*2)/M,places=6); self.assertEqual(r['unpriced'],[])
  store.usage_price_set('acme-large',remove=True); self.assertEqual(self.view()['totals']['unpriced_tokens'],5500)
  with self.assertRaisesRegex(ValueError,'No price'): store.usage_price_set('acme-large',remove=True)
  for bad,why in ((dict(model='',input=1,output=1),'model must'),(dict(model='a b',input=1,output=1),'model must'),(dict(model='m',input=-1,output=1),'input must'),
                  (dict(model='m',output=1),'input is required'),(dict(model='m',input=1,output=True),'output must'),(dict(model='m',input=1,output=100001),'output must')):
   with self.subTest(bad=bad), self.assertRaisesRegex(ValueError,why): store.usage_price_set(**bad)
 def test_a_reported_cost_wins_over_the_price_list(self):
  store.usage_tokens_report(self.k,[entry(cost=1.25,project_id=self.p),entry(model='acme',cost=0.5,project_id=self.p)])
  r=self.view(); self.assertAlmostEqual(r['totals']['cost'],1.75); self.assertEqual(r['totals']['unpriced_tokens'],0)
 def test_new_seed_prices_never_touch_the_owners(self):
  store.usage_price_set('claude-sonnet-4-6',input=9,output=9)
  with store.connect() as c: c.execute("DELETE FROM usage_prices WHERE model='claude-haiku-4-5'")
  src=(ROOT/'hubstore'/'usage_cost.py').read_text()
  self.assertIn("meta WHERE key='usage_prices_seeded'",src); self.assertIn('INSERT OR IGNORE INTO usage_prices',src)
  with store.connect() as c: seeded=json.loads(c.execute("SELECT value FROM meta WHERE key='usage_prices_seeded'").fetchone()[0])
  self.assertLessEqual(set(uc.UC_SEED),set(seeded))   # so a restart adds only names it never offered

class UsageViewTests(Base):
 def test_the_month_by_each_grouping(self):
  q=store.create_project('Usage two '+self.t)['id']
  store.usage_tokens_report(self.k,[entry(project_id=self.p,agent='claude'),entry(project_id=self.p,agent='codex',model='claude-opus-4-8'),
                                    entry(project_id=q,agent='claude',input=10,output=10),entry(agent='claude')])
  v=self.view()
  self.assertEqual(v['mode'],'single'); self.assertEqual(v['groups'],['project','agent','model','key'])
  self.assertEqual(v['rows'][0]['id'],self.p)   # the most cost first
  self.assertEqual(self.rows()[''],dict(self.rows()[''],name='No project'))
  self.assertEqual(self.rows()[self.p]['models'],['claude-opus-4-8','claude-sonnet-4-6'])
  self.assertEqual(len(v['days']),len(v['per_day'])); self.assertEqual(sum(d['tokens'] for d in v['per_day']),v['totals']['tokens'])
  self.assertEqual(v['totals']['tokens'],3*1100+20)
  self.assertEqual(set(self.rows('agent')),{'claude','codex'}); self.assertEqual(set(self.rows('model')),{'claude-sonnet-4-6','claude-opus-4-8'})
  self.assertEqual(self.rows('key')[self.k]['name'],'Usage laptop '+self.t)
  self.assertEqual(v['months'][0],v['month'])
  with self.assertRaisesRegex(ValueError,'by must be one of: project, agent, model, key$'): self.view('person')
  for bad in ('2026-13','26-01','x','2026-1'):
   with self.subTest(bad=bad), self.assertRaisesRegex(ValueError,'YYYY-MM'): self.view(month=bad)
  self.assertEqual(self.view(month='2001-02')['totals']['reports'],0); self.assertEqual(len(self.view(month='2001-02')['days']),28)
 def test_months_start_in_the_hubs_time(self):
  now=time.time(); t=time.gmtime(now)
  start=calendar.timegm((t.tm_year,t.tm_mon,1,0,0,0))
  if now-start<2*3600: self.skipTest('too close to the start of the month')
  store.usage_tokens_report(self.k,[entry(at=start+30*60)])   # half an hour into the month in UTC
  self.assertEqual(self.view()['totals']['reports'],1)
  store.usage_cost_settings_set(tz_minutes=-60)   # an hour behind UTC: the report is still last month
  self.assertEqual(self.view()['totals']['reports'],0)
 def test_a_removed_key_keeps_its_name_in_the_view(self):
  store.usage_tokens_report(self.k,[entry()]); store.tokens_revoke(self.k)
  self.assertEqual(self.rows('key')[self.k]['name'],'Usage laptop '+self.t)

class UsageExportTests(Base):
 def test_the_entries_and_a_grouping_as_csv_with_formulas_kept_as_text(self):
  store.usage_tokens_report(self.k,[entry(project_id=self.p,agent='=HYPERLINK("x")',session='+1'),entry(model='acme',cost=0.25)])
  e=store.usage_cost_export()
  self.assertTrue(e['filename'].endswith('-entries.csv')); self.assertEqual((e['count'],e['truncated'],e['mime']),(2,False,'text/csv'))
  rows=list(csv.DictReader(io.StringIO(e['content'])))
  self.assertEqual(rows[0]['agent'],"'=HYPERLINK(\"x\")"); self.assertEqual(rows[0]['session'],"'+1")
  self.assertEqual({r['cost_from'] for r in rows},{'priced','reported'}); self.assertEqual(rows[0]['project_id'],self.p)
  g=store.usage_cost_export(by='project'); lines=list(csv.reader(io.StringIO(g['content'])))
  self.assertEqual(lines[0][0],'project'); self.assertEqual(lines[-1][0],'Total'); self.assertEqual(g['count'],2)
  with self.assertRaisesRegex(ValueError,'by must be'): store.usage_cost_export(by='colour')

class UsageBudgetTests(Base):
 def test_a_budget_alerts_once_at_its_warning_share_and_once_when_used_up(self):
  self.on(['budgets'])
  b=store.usage_budget_set('project',self.p,amount=0.01,warn_at=50)
  self.assertEqual((b['scope'],b['metric'],b['warn_at']),('project','cost',50))
  store.usage_tokens_report(self.k,[entry(project_id=self.p,input=2000,output=0)]); uc._UC_LAST[0]=0   # $0.006: 60 %
  store.usage_cost_tick(); store.usage_cost_tick()
  texts=self.texts(); self.assertEqual(len(texts),1,texts); self.assertIn('Budget at 60%',texts[0]); self.assertIn('Usage '+self.t,texts[0])
  store.usage_tokens_report(self.k,[entry(project_id=self.p,input=2000,output=0)]); store.usage_cost_tick(); store.usage_cost_tick()
  texts=self.texts(); self.assertEqual(len(texts),2,texts); self.assertIn('Budget used up',texts[1]); self.assertIn('never stop an agent',texts[1])
  st=[x for x in self.view()['budgets']['items'] if x['id']==b['id']][0]; self.assertEqual((st['level'],st['share']),('over',120.0))
  store.usage_budget_set('project',amount=1,id=b['id']); store.usage_cost_tick()   # a new amount: may alert again, and 1.2 % alerts nothing
  self.assertEqual(len(self.texts()),2)
 def test_budget_values_and_scopes(self):
  for bad,why in ((dict(scope='team'),'scope must'),(dict(scope='project',target='nope'),'Project not found'),(dict(scope='project'),'target is required'),
                  (dict(scope='hub',target='x'),'has no target'),(dict(scope='hub',amount=0),'more than 0'),(dict(scope='hub',amount=True),'more than 0'),
                  (dict(scope='hub',metric='minutes'),'cost or tokens'),(dict(scope='hub',metric='tokens',amount=1.5),'whole number'),
                  (dict(scope='hub',warn_at=100),'whole number'),(dict(scope='key',target='nope'),'Key not found'),
                  (dict(scope='person',target='x'),'several people'),(dict(scope='people'),'several people')):
   with self.subTest(bad=bad), self.assertRaisesRegex(ValueError,why): store.usage_budget_set(**dict(dict(amount=10),**bad))
  h=store.usage_budget_set('hub',amount=100,metric='tokens')
  with self.assertRaisesRegex(ValueError,'already a budget'): store.usage_budget_set('hub',amount=5)
  self.assertEqual(store.usage_budget_set('agent','  claude ',amount=5)['target'],'claude')
  store.usage_tokens_report(self.k,[entry(agent='claude')])
  items={x['scope']:x for x in self.view()['budgets']['items']}
  self.assertEqual((items['hub']['used'],items['hub']['level']),(1100,'over')); self.assertEqual(items['agent']['level'],'ok')
  self.assertEqual(store.usage_budget_remove(h['id']),{'removed':h['id']})
  with self.assertRaisesRegex(ValueError,'not found'): store.usage_budget_remove(h['id'])
  with self.assertRaisesRegex(ValueError,'not found'): store.usage_budget_set('hub',amount=1,id='ub_nope')
 def test_a_key_budget_shows_in_its_own_usage(self):
  store.usage_budget_set('key',self.k,amount=1000,metric='tokens'); store.usage_tokens_report(self.k,[entry()])
  b=store.usage_mine(self.k)['budgets']; self.assertEqual([(x['scope'],x['used'],x['level']) for x in b],[('key',1100,'over')])

class StorageQuotaTests(Base):
 def save_as(self,files,key=None,**kw):
  rev=store.get_project(self.p,history=False)['revision']
  return store.checkpoint(self.p,rev,'s',files={k:enc(v) for k,v in files.items()},auth=self.k if key is None else key,**kw)
 def test_a_block_quota_refuses_a_save_that_adds_too_much_and_never_one_that_adds_nothing(self):
  self.save_as({'a.txt':'a'*600})
  store.storage_quota_set('project',self.p,bytes=1000,mode='block')
  self.save_as({'b.txt':'b'*300})   # 900 of 1000
  with self.assertRaises(Refused) as e: self.save_as({'c.txt':'c'*300})
  self.assertIn('Storage quota',str(e.exception)); self.assertEqual(e.exception.details['storage'][0]['limit'],1000)
  self.save_as({'a2.txt':'a'*600})   # the same content as a file the project already holds adds nothing
  self.save_as({},deleted=['a2.txt'])   # deleting always passes
  self.save_as({'c.txt':'c'*300},key='web')   # the portal is never limited
  q=[x for x in self.view()['quotas'] if x['scope']=='project'][0]
  self.assertEqual((q['used'],q['level']),(1200,'over'))   # the portal's save counted
  store.storage_quota_set('project',bytes=10_000,mode='block',id=q['id'])
  self.save_as({'d.txt':'d'*300})   # raised: passes
 def test_a_warn_quota_warns_the_save_and_alerts_once(self):
  self.on(['storage'])
  store.storage_quota_set('project',self.p,bytes=500,mode='warn',warn_at=50)
  got=self.save_as({'a.txt':'a'*600})
  self.assertEqual(len(got.get('warnings',[])),1); self.assertIn('Storage quota',got['warnings'][0])
  store.usage_cost_tick(); store.usage_cost_tick()
  texts=self.texts(); self.assertEqual(len(texts),1,texts); self.assertIn('Storage quota reached',texts[0]); self.assertIn('Usage '+self.t,texts[0])
  store.storage_quota_set('projects',bytes=10**12)
  q=[x for x in self.view()['quotas'] if x['scope']=='projects'][0]
  self.assertEqual((q['name'],q['level']),('Each project','ok')); self.assertLessEqual(len(q['each']),20); self.assertEqual(q['count'],len(q['each'])+q['more'])
  self.assertNotIn(self.p,[x['target'] for x in q['each']])   # it has its own quota
 def test_quota_values(self):
  for bad,why in ((dict(scope='disk',bytes=1),'scope must'),(dict(scope='hub',bytes=0),'whole number'),(dict(scope='hub',bytes=1.5),'whole number'),
                  (dict(scope='hub',bytes=1,mode='stop'),'warn or block'),(dict(scope='person',target='x',bytes=1),'several people'),
                  (dict(scope='project',target='nope',bytes=1),'Project not found')):
   with self.subTest(bad=bad), self.assertRaisesRegex(ValueError,why): store.storage_quota_set(**bad)
  q=store.storage_quota_set('hub',bytes=10**12)
  with self.assertRaisesRegex(ValueError,'already a quota'): store.storage_quota_set('hub',bytes=1)
  self.assertEqual(store.storage_quota_remove(q['id']),{'removed':q['id']})
 def test_a_save_adds_to_the_kept_measure_instead_of_measuring_again(self):
  store.storage_quota_set('project',self.p,bytes=10**9)
  self.save_as({'a.txt':'a'*100}); used=lambda:[q for q in self.view()['quotas'] if q['scope']=='project'][0]['used']
  self.assertEqual(used(),100)
  with unittest.mock.patch.object(uc,'_measure_project',side_effect=AssertionError('measured again')): self.save_as({'b.txt':'b'*50})
  self.assertEqual(used(),150)

class UsagePeopleTests(Base):
 def setUp(self):
  super().setUp(); store.hub_mode_set('multi')
  self.sam=store.person_add('Usage Sam '+self.t); self.sk=store.tokens_create('Sam laptop '+self.t,self.sam['id'])['id']
  store.project_member_set(self.p,self.sam['id'],'member')
 def test_people_see_their_own_usage_and_budget_when_the_owner_allows(self):
  store.usage_tokens_report(self.sk,[entry(project_id=self.p,agent='claude')]); store.usage_tokens_report(self.k,[entry()])
  self.assertEqual(self.rows('person')[self.sam['id']]['name'],'Usage Sam '+self.t); self.assertEqual(self.rows('person')['']['name'],'The hub owner')
  store.usage_budget_set('people',amount=1000,metric='tokens')
  mine=store.me_usage_of(self.sam['id'])
  self.assertTrue(mine['shown']); self.assertEqual(mine['totals']['tokens'],1100); self.assertEqual((mine['budget']['scope'],mine['budget']['level']),('people','over'))
  self.assertEqual(store.usage_mine(self.sk)['budgets'][0]['scope'],'people')
  store.usage_cost_settings_set(people_see_own='off')
  self.assertEqual(store.me_usage_of(self.sam['id'])['shown'],False)
  with self.assertRaisesRegex(ValueError,"'on' or 'off'"): store.usage_cost_settings_set(people_see_own='yes')
 def test_a_person_cannot_report_for_a_project_they_are_not_in(self):
  q=store.create_project('Usage not theirs '+self.t)['id']
  with self.assertRaisesRegex(ValueError,'not one this key may use'): store.usage_tokens_report(self.sk,[entry(project_id=q)])
 def test_each_person_budget_alerts_each_person_and_their_own_budget_wins(self):
  self.on(['budgets'])
  ann=store.person_add('Usage Ann '+self.t); ak=store.tokens_create('Ann laptop '+self.t,ann['id'])['id']
  store.usage_budget_set('people',amount=1000,metric='tokens'); store.usage_budget_set('person',ann['id'],amount=10**6,metric='tokens')
  store.usage_tokens_report(self.sk,[entry()]); store.usage_tokens_report(ak,[entry()]); store.usage_cost_tick()
  texts=self.texts(); self.assertEqual(len(texts),1,texts); self.assertIn('Usage Sam '+self.t,texts[0]); self.assertIn('each person may use',texts[0])
 def test_person_settings_wait_while_the_hub_has_one_person(self):
  b=store.usage_budget_set('person',self.sam['id'],amount=5)
  single()
  self.assertEqual([x['level'] for x in store.usage_cost()['budgets']['items'] if x['id']==b['id']],['paused'])
  self.assertEqual(store.me_usage_of(self.sam['id'])['shown'],False)
  with self.assertRaisesRegex(ValueError,'several people'): store.usage_cost_settings_set(people_see_own='off')
  self.assertEqual(store.usage_cost_settings()['settings']['people_see_own'],'off')
  self.assertNotIn('person',store.usage_cost_settings()['groups'])

class UsageWiringTests(unittest.TestCase):
 def test_the_calls_are_where_they_belong(self):
  admin={'usage_cost','usage_cost_export','usage_cost_settings','usage_cost_settings_set','usage_price_set','usage_budget_set','usage_budget_remove','storage_quota_set','storage_quota_remove'}
  self.assertLessEqual(admin,set(operations.ADMIN)); self.assertFalse(admin&set(operations.OPS)); self.assertFalse(admin&set(operations.DEVICE))
  self.assertLessEqual({'usage_tokens_report','usage_mine'},set(operations.DEVICE))
  self.assertLessEqual({'usage_cost','usage_cost_settings'},set(operations.UNAUDITED)); self.assertNotIn('usage_cost_export',operations.UNAUDITED)
  self.assertLessEqual({'usage_cost','usage_cost_export','usage_cost_settings'},_admins.ROLE_OPS['auditor'])
  self.assertFalse((admin-{'usage_cost','usage_cost_export','usage_cost_settings'})&set().union(*_admins.ROLE_OPS.values()))   # changes: owners only
  self.assertLessEqual({'usage_tokens_report','usage_mine','me_usage'},_access.READ_OPS)
  self.assertIn('usage_tokens_report',_guardrails.UNCOUNTED); self.assertIn('usage_tokens_report',audit_web.CHECKINS)
  self.assertIn('me_usage',sso_ops.PERSON); self.assertIn('me_usage',sso_ops.PERSON_READS); self.assertLessEqual(sso_ops.PERSON_READS,_access.READ_OPS)
  self.assertNotIn('me_usage',sso_ops.PERSON_STEPUP)
  from hubstore import notify as _nt
  self.assertLessEqual({'budgets','storage'},set(_nt.NT_EVENTS)); self.assertLessEqual({'budgets','storage'},set(_nt.NT_PERSON_EVENTS))
 def test_the_mcp_tools(self):
  from hubweb import mcp_usage
  names=[]
  class Fake:
   def tool(self,name=None):
    def add(fn): names.append(name or fn.__name__); return fn
    return add
  mcp_usage.register(Fake()); self.assertEqual(names,['report_usage','usage_mine'])
  self.assertIn('mcp_usage.register(mcp)',(ROOT/'hubweb'/'mcp_tools.py').read_text())
  self.assertIn('do not report them twice',mcp_usage.report_usage.__doc__)
 def test_the_tick_runs_in_the_maintenance_loop_and_the_portal_has_the_panels(self):
  self.assertIn('store.usage_cost_tick()',(ROOT/'hubweb'/'maintenance.py').read_text())
  index=(ROOT/'static'/'index.html').read_text(); me=(ROOT/'static'/'me.html').read_text()
  self.assertLess(index.index('js/usage-cost.js'),index.index('js/status.js')); self.assertIn('me-usage.js',me); self.assertIn('id="me-usage-panel"',me)
  self.assertIn('usageCostRefresh',(ROOT/'static'/'js'/'status.js').read_text())
