"""Hub 1.71.0: usage alerts and a person filter (hubstore/usage_alerts.py; the person filter in hubstore/usage_cost.py; the ops in
hubweb/operations.py and the me_usage_alert_* calls in hubweb/sso_ops.py; static/js/usage-alerts.js, usage-cost.js and me-usage.js).
Alerts are read as in alerts_people_cases: nothing reaches a real service. Every test puts the usage tables, the rules and the hub mode back
as it found them."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import store
from hubstore import usage_alerts as ua, usage_cost as uc, access as _access, admins as _admins, notify as _nt, webhooks as wh
from hubstore.policy import Forbidden
from hub_tests.alerts_people_cases import AlertBase, SLACK
from hub_tests.chat_webhooks_cases import HOOK, clear_webhooks
from hub_tests.notify_cases import DISCORD
from hub_tests.teamwork_users_cases import single
from hub_tests.usage_cost_cases import entry, reset_usage
from hubweb import operations, sso_ops
__all__=['UsageAlertTests','UsageAlertPeopleTests','UsagePersonFilterTests','UsageAlertWiringTests']
ROOT=Path(__file__).resolve().parents[1]
H=3600; DAY=86400

def clear_alerts():
 with store.connect() as c:
  for t in ('usage_alert_rules','usage_alert_state','usage_alert_log'): c.execute(f'DELETE FROM {t}')

class Base(AlertBase):
 def setUp(self):
  super().setUp(); reset_usage(); clear_alerts()
  self.addCleanup(reset_usage); self.addCleanup(clear_alerts); self.addCleanup(single)
  ua._UA_LAST[0]=time.time()   # a report in the test does not check by itself; the test calls the tick
  self.k=store.tokens_create('Alert laptop '+self.t)['id']; self.p=store.create_project('Usage alerts '+self.t)['id']
  self.addCleanup(self.forget_levels,self.k)
 def forget_levels(self,*keys):
  with store.connect() as c: c.executemany('DELETE FROM usage_levels WHERE target=?',[(k,) for k in keys])
 def seen(self,key,ago):
  with store.connect() as c: c.execute('UPDATE tokens SET last_seen=? WHERE id=?',(time.time()-ago if ago is not None else None,key))
 def rule(self,id): return next(r for r in store.usage_alerts()['rules'] if r['id']==id)
 def label(self,key):
  with store.connect() as c: return ua._key_label(c,key)
 def recent(self): return [r['title'] for r in store.usage_alerts()['recent']]

class UsageAlertTests(Base):
 def test_an_amount_alerts_once_for_each_crossing(self):
  self.on(['usage'])
  r=store.usage_alert_set('amount','hub',settings=dict(metric='tokens',amount=2000,period='day'))
  self.assertEqual((r['crossed'],r['paused'],r['name'],r['kind_label']),(0,'','Over 2,000 tokens in a day for the whole hub','Tokens or cost over an amount'))
  store.usage_tokens_report(self.k,[entry(project_id=self.p)]); self.assertEqual(store.usage_alerts_tick(),0)   # 1,100 tokens
  store.usage_tokens_report(self.k,[entry(project_id=self.p)]); self.assertEqual(store.usage_alerts_tick(),1)   # 2,200
  self.assertEqual(store.usage_alerts_tick(),0)   # still over: not again
  store.usage_tokens_report(self.k,[entry()]); self.assertEqual(store.usage_alerts_tick(),0)
  texts=self.texts(); self.assertEqual(len(texts),1,texts)
  self.assertEqual(texts[0].split('\n')[0],'Over 2,000 tokens today: The whole hub')
  self.assertRegex(texts[0],r'The whole hub has used 2,200 tokens today \(\d{4}-\d\d-\d\d\), past the 2,000 tokens alert line\.')
  self.assertEqual(self.rule(r['id'])['crossed'],1); self.assertEqual(len(store.usage_alerts()['recent']),1)
  reset_usage(); self.assertEqual(store.usage_alerts_tick(),0); self.assertEqual(self.rule(r['id'])['crossed'],0)   # under the line again: armed
  store.usage_tokens_report(self.k,[entry(),entry()]); self.assertEqual(store.usage_alerts_tick(),1)
  self.assertEqual(len(self.texts()),2)
 def test_a_new_day_is_a_new_crossing(self):
  r=store.usage_alert_set('amount','key',self.k,dict(metric='tokens',amount=1000,period='day'))
  store.usage_tokens_report(self.k,[entry()]); self.assertEqual(store.usage_alerts_tick(),1)
  self.assertEqual(store.usage_alerts_tick(time.time()+DAY),0)   # tomorrow nothing is used yet: armed again
  self.assertEqual(self.rule(r['id'])['crossed'],0)
 def test_a_changed_rule_starts_over_and_a_turned_off_one_waits(self):
  self.on(['usage'])
  r=store.usage_alert_set('amount','hub',settings=dict(metric='tokens',amount=1000,period='month'))
  store.usage_tokens_report(self.k,[entry()]); self.assertEqual(store.usage_alerts_tick(),1)
  changed=store.usage_alert_set('amount','hub',settings=dict(metric='tokens',amount=500,period='month'),id=r['id'])
  self.assertEqual((changed['id'],changed['crossed']),(r['id'],1))   # it alerted again at once
  self.assertEqual(len(self.texts()),2)
  off=store.usage_alert_set('amount','hub',settings=dict(metric='tokens',amount=500,period='month'),enabled=False,id=r['id'])
  self.assertEqual((off['enabled'],off['paused'],off['crossed']),(False,'Turned off',0))
  self.assertEqual(store.usage_alerts_tick(),0); self.assertEqual(len(self.texts()),2)
  with self.assertRaisesRegex(ValueError,'keeps its kind'): store.usage_alert_set('quiet','hub',settings=dict(hours=2),id=r['id'])
  self.assertEqual(store.usage_alert_remove(r['id']),{'removed':r['id']}); self.assertEqual(store.usage_alerts()['rules'],[])
  with self.assertRaisesRegex(ValueError,'Usage alert not found'): store.usage_alert_remove(r['id'])
  with self.assertRaisesRegex(ValueError,'Usage alert not found'): store.usage_alert_set('amount','hub',settings=dict(amount=5),id='ua_nope')
  self.assertEqual(len(store.usage_alerts()['recent']),2)   # sent alerts stay until they age out
 def test_cost_over_a_month_and_a_project_and_an_agent(self):
  self.on(['usage'])
  store.usage_alert_set('amount','hub',settings=dict(metric='cost',amount=0.01,period='month'))
  store.usage_alert_set('amount','project',self.p,dict(metric='tokens',amount=2000,period='week'))
  store.usage_alert_set('amount','agent','codex',dict(metric='tokens',amount=1,period='day'))
  for _ in range(3): store.usage_tokens_report(self.k,[entry(project_id=self.p,agent='claude')])   # $0.0045 and 1,100 tokens each
  self.assertEqual(store.usage_alerts_tick(),2)
  titles=sorted(t.split('\n')[0] for t in self.texts())
  self.assertEqual(titles,['Over $0.01 this month: The whole hub',f'Over 2,000 tokens this week: Project Usage alerts {self.t}'])
  r=store.usage_alert_set('amount','hub',settings=dict(metric='cost',amount=0.005,period='day'))
  self.assertEqual(r['name'],'Over $0.005 in a day for the whole hub')   # a line under a cent keeps its digits
 def test_usage_left_low_alerts_for_the_agent_and_limit_it_names(self):
  self.on(['usage'])
  r=store.usage_alert_set('left','key',self.k,dict(percent=20,agent='claude',meter='seven_day'))
  self.assertEqual(r['name'],f'Usage left at or under 20% (claude, 7-day limit) on {self.label(self.k)}')
  store.usage_left_report(self.k,'claude',{'five_hour':5,'seven_day':50}); self.assertEqual(store.usage_alerts_tick(),0)   # another limit
  store.usage_left_report(self.k,'codex',{'seven_day':5}); self.assertEqual(store.usage_alerts_tick(),0)   # another agent
  store.usage_left_report(self.k,'claude',{'seven_day':15}); self.assertEqual(store.usage_alerts_tick(),1)
  self.assertEqual(store.usage_alerts_tick(),0)
  text=self.texts()[0]
  self.assertTrue(text.startswith('Usage low: claude on '),text); self.assertIn('has 15% left',text.split('\n')[0])
  self.assertIn('15% of its 7-day limit left (the alert line is 20%).',text)
  store.usage_left_report(self.k,'claude',{'seven_day':60}); self.assertEqual(store.usage_alerts_tick(),0); self.assertEqual(self.rule(r['id'])['crossed'],0)
  store.usage_left_report(self.k,'claude',{'seven_day':10}); self.assertEqual(store.usage_alerts_tick(),1)
  store.usage_left_report(self.k,'claude',{'seven_day':{'left':5,'resets_at':time.time()-60}})   # it reset since: full again
  self.assertEqual(store.usage_alerts_tick(),0); self.assertEqual(self.rule(r['id'])['crossed'],0)
 def test_a_quiet_computer_alerts_once_until_it_is_back(self):
  self.on(['usage'])
  r=store.usage_alert_set('quiet','key',self.k,dict(hours=2))
  self.assertEqual(r['name'],f'Quiet for 2 hours: {self.label(self.k)}')
  self.seen(self.k,None); self.assertEqual(store.usage_alerts_tick(),0)   # never seen: nothing to miss
  self.seen(self.k,H); self.assertEqual(store.usage_alerts_tick(),0)
  self.seen(self.k,3*H+60); self.assertEqual(store.usage_alerts_tick(),1); self.assertEqual(store.usage_alerts_tick(),0)
  text=self.texts()[0]
  self.assertEqual(text.split('\n')[0],f'Gone quiet: {self.label(self.k)}')
  self.assertIn('has not been in touch with the hub for 3 hours (the alert line is 2 hours). Last seen ',text)
  self.seen(self.k,0); self.assertEqual(store.usage_alerts_tick(),0); self.assertEqual(self.rule(r['id'])['crossed'],0)
  self.seen(self.k,31*DAY); self.assertEqual(store.usage_alerts_tick(),0)   # gone a month: an old computer, not a quiet one
 def test_a_hub_wide_quiet_rule_counts_computers_not_apps(self):
  store.usage_alert_set('quiet','hub',settings=dict(hours=1))
  self.seen(self.k,2*H); store.usage_alerts_tick()
  self.assertNotIn(f'Gone quiet: {self.label(self.k)}',self.recent())   # an app key with no computer
  with store.connect() as c: c.execute('UPDATE tokens SET fingerprint=? WHERE id=?',(os.urandom(8).hex(),self.k))
  store.usage_alerts_tick(); self.assertIn(f'Gone quiet: {self.label(self.k)}',self.recent())
  with store.connect() as c: c.execute('UPDATE tokens SET fingerprint=NULL WHERE id=?',(self.k,))
 def test_a_busy_day_of_saves(self):
  self.on(['usage'])
  r=store.usage_alert_set('busy','key',self.k,dict(measure='saves',amount=2))
  self.assertEqual(r['name'],f'A busy day: 2 saves or more on {self.label(self.k)}')
  save(self.p,{'a.txt':'1'},auth=self.k); self.assertEqual(store.usage_alerts_tick(),0)
  save(self.p,{'a.txt':'2'},auth=self.k); self.assertEqual(store.usage_alerts_tick(),1)
  save(self.p,{'a.txt':'3'},auth=self.k); self.assertEqual(store.usage_alerts_tick(),0)
  text=self.texts()[0]; self.assertEqual(text.split('\n')[0],f'Busy day: {self.label(self.k)}')
  self.assertRegex(text,r'has 2 saves today \(\d{4}-\d\d-\d\d\)\. The alert line is 2\.')
 def test_a_busy_day_against_its_usual_day(self):
  self.on(['usage'])
  store.usage_tokens_report(self.k,[entry(input=15300,at=time.time()-3*DAY)])   # 15,400 tokens in the 14 days before: a usual day of 1,100
  store.usage_alert_set('busy','key',self.k,dict(measure='tokens',amount=1000,times=3))
  store.usage_tokens_report(self.k,[entry()]); self.assertEqual(store.usage_alerts_tick(),0)   # 1,100: over 1,000 but not 3 times its usual day
  store.usage_tokens_report(self.k,[entry(),entry()]); self.assertEqual(store.usage_alerts_tick(),1)
  self.assertIn('has 3,300 tokens today',self.texts()[0]); self.assertIn('about 3.0 times its usual 1,100 a day. The alert line is 1,000 and 3 times its usual day.',self.texts()[0])
 def test_a_report_checks_within_the_minute(self):
  r=store.usage_alert_set('amount','hub',settings=dict(metric='tokens',amount=1000,period='day'))
  store.usage_tokens_report(self.k,[entry()]); self.assertEqual(self.rule(r['id'])['crossed'],0)   # checked a moment ago: waits for the tick
  ua._UA_LAST[0]=0; store.usage_tokens_report(self.k,[entry()]); self.assertEqual(self.rule(r['id'])['crossed'],1)
  with unittest.mock.patch.object(ua,'_check',side_effect=RuntimeError('broken')):
   ua._UA_LAST[0]=0; self.assertEqual(store.usage_tokens_report(self.k,[entry()]),{'saved':1})   # an alert never fails the report
 def test_old_alerts_and_left_over_state_are_tidied(self):
  with store.connect() as c:
   c.execute("INSERT INTO usage_alert_log(rule,owner,person,at,title,body) VALUES('ua_old','','',?,'Old','old')",(time.time()-91*DAY,))
   c.execute("INSERT INTO usage_alert_log(rule,owner,person,at,title,body) VALUES('ua_old','','',?,'Kept','kept')",(time.time()-DAY,))
   c.execute("INSERT INTO usage_alert_state(rule,who,mark,at) VALUES('ua_gone','','',?)",(time.time(),))
  self.assertEqual(store.usage_alerts_tick(),0)
  with store.connect() as c:
   self.assertEqual([r[0] for r in c.execute("SELECT title FROM usage_alert_log WHERE rule='ua_old'")],['Kept'])
   self.assertIsNone(c.execute("SELECT 1 FROM usage_alert_state WHERE rule='ua_gone'").fetchone())
 def test_bad_rules_are_refused(self):
  p=self.p
  for kind,scope,target,s,why in (('nope','hub','',{},'kind must be one of'),('left','hub','',dict(percent=0),'percent must be'),
    ('left','hub','',dict(percent=100),'percent must be'),('left','hub','',dict(percent=True),'percent must be'),('left','hub','',dict(meter='hourly'),'meter: one of'),
    ('left','hub','',dict(agent='bad name!'),'agent: a short name'),('left','project',p,{},'A left alert is for: hub, key, person'),
    ('amount','hub','',dict(amount=0),'amount must be more than 0'),('amount','hub','',dict(amount=5,period='year'),'period must be'),
    ('amount','hub','',dict(amount=5,metric='bytes'),'metric must be'),('amount','hub','',dict(amount=1.5,metric='tokens'),'whole number'),
    ('amount','hub','',dict(amount='5'),'amount must be'),('amount','hub','x',dict(amount=5),'has no target'),
    ('amount','project','nope',dict(amount=5),'Project not found'),('amount','key','nope',dict(amount=5),'Key not found'),
    ('amount','project','',dict(amount=5),'target is required'),('amount','agent','bad name!',dict(amount=5),'an agent name'),
    ('amount','person','x',dict(amount=5),'several people'),('amount','people','',dict(amount=5),'several people'),
    ('quiet','hub','',dict(hours=0),'hours must be'),('quiet','hub','',dict(hours=1.5),'whole number'),('quiet','hub','',dict(hours=721),'hours must be'),
    ('busy','hub','',{},'amount is required'),('busy','hub','',dict(amount=5,times=1.2),'times must be'),
    ('busy','hub','',dict(amount=5,measure='bytes'),'measure must be'),('quiet','hub','',dict(hours=3,colour='red'),'Unknown setting'),
    ('quiet','hub','','x','settings must be an object')):
   with self.subTest(kind=kind,scope=scope,s=s), self.assertRaisesRegex(ValueError,why): store.usage_alert_set(kind,scope,target,s)
  with self.assertRaisesRegex(ValueError,'enabled must be'): store.usage_alert_set('quiet','hub',settings=dict(hours=3),enabled='yes')
  self.assertEqual(store.usage_alerts()['rules'],[])
 def test_the_view_on_a_one_person_hub(self):
  v=store.usage_alerts()
  self.assertEqual((v['mode'],v['rules'],v['recent'],v['people_see_own']),('single',[],[],False))
  self.assertEqual([k['id'] for k in v['kinds']],['left','amount','quiet','busy'])
  self.assertEqual(next(k for k in v['kinds'] if k['id']=='amount')['scopes'],['hub','project','agent','key'])   # person and people: several people only
  self.assertEqual(v['meters'],list(ua.METERS))
 def test_the_webhooks_get_the_hub_rules_and_a_project_alert_carries_its_project(self):
  clear_webhooks(); self.addCleanup(clear_webhooks)
  store.webhook_add(HOOK,name='SIEM '+self.t,events=['usage'])
  r=store.usage_alert_set('amount','project',self.p,dict(metric='tokens',amount=1000,period='day'))
  store.usage_tokens_report(self.k,[entry(project_id=self.p)]); self.assertEqual(store.usage_alerts_tick(),1)
  with store.connect() as c: rows=c.execute("SELECT project,data FROM webhook_events WHERE type='usage.alert'").fetchall()
  self.assertEqual(len(rows),1); d=json.loads(rows[0]['data'])
  self.assertEqual((rows[0]['project'],d['rule'],d['kind'],d['scope'],d['project'],d['used'],d['amount']),(self.p,r['id'],'amount','project',self.p,1100,1000))
  self.assertEqual(wh.WH_TYPES['usage.alert'],'usage'); self.assertIn('usage',wh.WH_EVENTS)

class UsageAlertPeopleTests(Base):
 """A multi-user hub with Sam (a member with a key and a Discord channel of their own) and the owner's Slack."""
 def setUp(self):
  super().setUp(); store.hub_mode_set('multi')
  self.sam=store.person_add('Alert Sam '+self.t)['id']; self.sk=store.tokens_create('Sam laptop '+self.t,self.sam)['id']
  store.project_member_set(self.p,self.sam,'member'); self.addCleanup(self.forget_levels,self.sk)
 def discord(self):
  self.flush(); return [json.loads(d)['content'] for u,d,_ in self.sent if u==DISCORD]
 def channels(self):
  store.notify_configure(people='all'); self.on(['usage'])
  store.notify_mine_webhook_add(self.sk,'discord',DISCORD,events=['usage'])
 def test_an_admin_rule_about_each_person_reaches_the_owner_and_that_person(self):
  self.channels()
  store.usage_alert_set('amount','people',settings=dict(metric='tokens',amount=1000,period='day'))
  store.usage_tokens_report(self.sk,[entry(project_id=self.p)]); store.usage_tokens_report(self.k,[entry(input=10)])
  self.assertEqual(store.usage_alerts_tick(),1)
  slack=self.texts(); self.assertEqual([t.split('\n')[0] for t in slack],[f'Over 1,000 tokens today: Alert Sam {self.t}'])
  self.assertEqual(len(self.discord()),1); self.assertIn(f'Alert Sam {self.t}',self.discord()[0])
  mine=store.me_usage_alerts_of(self.sk)
  self.assertEqual((mine['shown'],mine['rules']),(True,[])); self.assertEqual([r['title'] for r in mine['recent']],[f'Over 1,000 tokens today: Alert Sam {self.t}'])
  store.usage_cost_settings_set(people_see_own='off'); self.sent.clear()
  store.usage_alert_set('amount','person',self.sam,dict(metric='tokens',amount=500,period='day'))
  self.assertEqual(len(self.texts()),1); self.assertEqual(self.discord(),[])   # the owner hides people's usage: the owner alone
 def test_a_persons_own_rule_reaches_them_alone(self):
  self.channels()
  store.usage_tokens_report(self.sk,[entry(project_id=self.p)])
  r=store.me_usage_alert_set_of(self.sk,'amount','person','',dict(metric='tokens',amount=500,period='week'))
  self.assertEqual((r['scope'],r['target'],r['crossed'],r['name']),('person',self.sam,1,f'Over 500 tokens in a week for Alert Sam {self.t}'))
  self.assertEqual(self.texts(),[]); self.assertEqual(len(self.discord()),1)   # their own destinations alone
  self.assertTrue(self.discord()[0].startswith(f'Over 500 tokens this week: Alert Sam {self.t}'),self.discord())
  q=store.me_usage_alert_set_of(self.sk,'quiet','key',self.sk,dict(hours=5))
  self.assertEqual((q['scope'],q['target']),('key',self.sk))
  mine=store.me_usage_alerts_of(self.sk)
  self.assertEqual([x['id'] for x in mine['rules']],[r['id'],q['id']]); self.assertNotIn('owner',mine['rules'][0])
  self.assertEqual(mine['keys'],[dict(id=self.sk,label='Sam laptop '+self.t)]); self.assertEqual(len(mine['recent']),1)
  self.assertEqual({k['id']:k['scopes'] for k in mine['kinds']}['amount'],['person','key'])
  admin=store.usage_alerts()
  self.assertEqual(next(x for x in admin['rules'] if x['id']==r['id'])['owner'],dict(id=self.sam,name=f'Alert Sam {self.t}'))
  self.assertEqual(admin['recent'],[])   # people's own alerts are theirs
  clear_webhooks(); self.addCleanup(clear_webhooks); store.webhook_add(HOOK,events=['usage'])
  store.usage_tokens_report(self.sk,[entry()]); hub=store.usage_alert_set('amount','hub',settings=dict(metric='tokens',amount=10**6,period='day'))
  store.me_usage_alert_set_of(self.sk,'amount','person','',dict(metric='tokens',amount=100,period='day'))
  with store.connect() as c: self.assertEqual(c.execute("SELECT count(*) FROM webhook_events WHERE type='usage.alert'").fetchone()[0],0)   # never a webhook
  with self.assertRaisesRegex(ValueError,'Usage alert not found'): store.me_usage_alert_remove_of(self.sk,hub['id'])   # not theirs
  self.assertEqual(store.me_usage_alert_remove_of(self.sk,q['id']),{'removed':q['id']})
 def test_people_set_alerts_only_about_themselves(self):
  for scope,target,why in (('hub','','your own usage'),('key',self.k,'not one of yours'),('key','nope','not one of yours'),('people','','your own usage'),
                           ('project',self.p,'your own usage')):
   with self.subTest(scope=scope), self.assertRaisesRegex(Forbidden,why):
    store.me_usage_alert_set_of(self.sk,'amount',scope,target,dict(metric='tokens',amount=5,period='day'))
  for key in ('web','',self.k):
   with self.subTest(key=key), self.assertRaisesRegex(Forbidden,'people signed in on their own page'): store.me_usage_alerts_of(key)
  r=store.usage_alert_set('amount','hub',settings=dict(amount=5))
  with self.assertRaisesRegex(ValueError,'Usage alert not found'): store.me_usage_alert_remove_of(self.sk,r['id'])
  with self.assertRaisesRegex(ValueError,'Usage alert not found'): store.me_usage_alert_set_of(self.sk,'amount','person','',dict(amount=6),id=r['id'])
  store.person_set(self.sam,disabled=True); self.addCleanup(store.person_set,self.sam,disabled=False)
  with self.assertRaisesRegex(Forbidden,'turned off'): store.me_usage_alerts_of(self.sk)
 def test_their_rules_wait_while_the_owner_hides_their_usage_or_the_hub_has_one_person(self):
  r=store.me_usage_alert_set_of(self.sk,'amount','person','',dict(metric='tokens',amount=500,period='day'))
  people=store.usage_alert_set('amount','people',settings=dict(metric='tokens',amount=500,period='day'))
  store.usage_cost_settings_set(people_see_own='off')
  self.assertEqual(self.rule(r['id'])['paused'],"Waits while the hub's owner does not show people their own usage")
  self.assertEqual(self.rule(people['id'])['paused'],'')
  mine=store.me_usage_alerts_of(self.sk); self.assertEqual((mine['shown'],mine['why']),(False,"The hub's owner does not show people their own usage."))
  with self.assertRaisesRegex(Forbidden,'does not show people'): store.me_usage_alert_set_of(self.sk,'quiet','person','',dict(hours=3))
  store.usage_tokens_report(self.sk,[entry()]); self.assertEqual(store.usage_alerts_tick(),1)   # the admin's rule alone
  store.usage_cost_settings_set(people_see_own='on'); self.assertEqual(store.usage_alerts_tick(),1)   # theirs is checked again
  single()
  for id in (r['id'],people['id']): self.assertEqual(self.rule(id)['paused'],'Waits until the hub has several people again')
  self.assertEqual(store.usage_alerts_tick(),0)
  with self.assertRaisesRegex(ValueError,'several people'): store.usage_alert_set('amount','person',self.sam,dict(amount=5))
 def test_a_persons_rules_and_alerts_go_with_their_data(self):
  store.me_usage_alert_set_of(self.sk,'amount','person','',dict(metric='tokens',amount=500,period='day'))
  store.usage_alert_set('quiet','person',self.sam,dict(hours=2)); kept=store.usage_alert_set('amount','hub',settings=dict(amount=5))
  store.usage_tokens_report(self.sk,[entry()]); store.usage_alerts_tick()
  self.assertEqual(store.person_data_delete(self.sam)['counts']['usage_alerts'],2)
  store.person_offboard(self.sam,confirm=True); store.person_data_delete(self.sam,confirm=f'Alert Sam {self.t}')
  self.assertEqual([x['id'] for x in store.usage_alerts()['rules']],[kept['id']])
  with store.connect() as c:
   self.assertEqual(c.execute('SELECT count(*) FROM usage_alert_log WHERE owner=? OR person=?',(self.sam,self.sam)).fetchone()[0],0)
 def test_a_person_scope_covers_their_computers(self):
  self.on(['usage'])
  store.usage_alert_set('left','person',self.sam,dict(percent=10))
  store.usage_left_report(self.k,'claude',{'five_hour':5}); self.assertEqual(store.usage_alerts_tick(),0)   # the owner's computer
  store.usage_left_report(self.sk,'claude',{'five_hour':5}); self.assertEqual(store.usage_alerts_tick(),1)
  self.assertIn('5% of its 5-hour limit left',self.texts()[0])

class UsagePersonFilterTests(Base):
 def test_the_filter_is_for_a_hub_with_several_people(self):
  v=store.usage_cost(); self.assertEqual((v['person'],v['people']),('',[]))
  with self.assertRaisesRegex(ValueError,'several people'): store.usage_cost(person='owner')
  with self.assertRaisesRegex(ValueError,'several people'): store.usage_cost_export(by='entries',person='owner')
 def test_one_persons_usage_alone(self):
  store.hub_mode_set('multi')
  sam=store.person_add('Filter Sam '+self.t)['id']; sk=store.tokens_create('Sam laptop '+self.t,sam)['id']; store.project_member_set(self.p,sam,'member')
  store.usage_tokens_report(sk,[entry(project_id=self.p)]); store.usage_tokens_report(self.k,[entry(input=2000,project_id=self.p)])
  self.assertEqual(store.usage_cost()['totals']['tokens'],3200)
  v=store.usage_cost(by='project',person=sam)
  self.assertEqual((v['person'],v['totals']['tokens'],[r['tokens'] for r in v['rows']]),(sam,1100,[1100]))
  self.assertEqual(store.usage_cost(by='key',person='owner')['totals']['tokens'],2100)
  self.assertEqual([r['id'] for r in store.usage_cost(by='key',person='owner')['rows']],[self.k])
  self.assertEqual(v['people'][0],dict(id='owner',name='The hub owner')); self.assertIn(dict(id=sam,name='Filter Sam '+self.t),v['people'])
  self.assertEqual(v['budgets'],store.usage_cost(by='project')['budgets'])   # budgets stay whole
  for bad,why in (('nope','Person not found'),(5,'person must be')):
   with self.subTest(bad=bad), self.assertRaisesRegex(ValueError,why): store.usage_cost(person=bad)
  x=store.usage_cost_export(by='project',person=sam)
  self.assertEqual(x['filename'],f"usage-{v['month']}-by-project-{uc._slug('Filter Sam '+self.t)}.csv"); self.assertIn('Total,,1000,100,0,0,1100',x['content'])
  e=store.usage_cost_export(by='entries',person=sam); self.assertEqual(e['count'],1); self.assertIn('-filter-sam-',e['filename'])

class UsageAlertWiringTests(unittest.TestCase):
 def test_the_calls_are_where_they_belong(self):
  admin={'usage_alerts','usage_alert_set','usage_alert_remove'}
  self.assertLessEqual(admin,set(operations.ADMIN)); self.assertFalse(admin&set(operations.OPS)); self.assertFalse(admin&set(operations.DEVICE))
  self.assertIn('usage_alerts',operations.UNAUDITED); self.assertNotIn('usage_alert_set',operations.UNAUDITED)
  self.assertIn('usage_alerts',_admins.ROLE_OPS['auditor'])
  self.assertFalse({'usage_alert_set','usage_alert_remove'}&set().union(*_admins.ROLE_OPS.values()))   # changes: owners only
  me={'me_usage_alerts','me_usage_alert_set','me_usage_alert_remove'}
  self.assertLessEqual(me,set(sso_ops.PERSON)); self.assertIn('me_usage_alerts',sso_ops.PERSON_READS); self.assertLessEqual(sso_ops.PERSON_READS,_access.READ_OPS)
  self.assertFalse(me&sso_ops.PERSON_STEPUP)
  self.assertIn('usage',_nt.NT_EVENTS); self.assertIn('usage',_nt.NT_PERSON_EVENTS)
  self.assertIn(ua._soon,uc.UC_REPORTED); self.assertIs(store.usage_alert_set,ua.usage_alert_set)
  self.assertIn('hubstore.usage_alerts',[m.__name__ for m in store.MODULES])   # 1.72.0: allow_links comes after it
 def test_the_tick_and_the_panels(self):
  self.assertIn('store.usage_alerts_tick()',(ROOT/'hubweb'/'maintenance.py').read_text())
  index=(ROOT/'static'/'index.html').read_text(); me=(ROOT/'static'/'me.html').read_text()
  self.assertLess(index.index('js/usage-cost.js'),index.index('js/usage-alerts.js')); self.assertLess(index.index('js/usage-alerts.js'),index.index('js/status.js'))
  self.assertIn('usageAlertsRefresh',(ROOT/'static'/'js'/'status.js').read_text())
  self.assertIn('id="me-ua"',me); self.assertIn('me_usage_alerts',(ROOT/'static'/'js'/'me-usage.js').read_text())
  self.assertIn('usage-cost-person',(ROOT/'static'/'js'/'usage-cost.js').read_text())
