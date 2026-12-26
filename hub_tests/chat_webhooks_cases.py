"""Hub 1.59.0: signed event webhooks and Slack or Teams chat actions (hubstore/sealed.py, webhooks.py, chat_actions.py; hubweb/chat_web.py;
the ops in hubweb/operations.py and sso_ops.py; static/js/integrations.js and me-chat.js). Nothing here reaches a real service or a real Slack
or Teams workspace: the one function that posts each kind (webhooks._wh_post, chat_actions._chat_post) is replaced and read, and Slack's and
Teams' requests are made here and signed with test secrets."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import datetime, hmac, html, urllib.parse
import store
from hubstore import approvals as ap, chat_actions as ca, notify as _nt, notify_send as _ns, sealed, webhooks as wh
from hubstore.policy import Forbidden
from hubweb import operations, portal_login, sso_ops
from hub_tests.admins_cases import AdminBase
from hub_tests.policy_cases import _PolicyCase
from hub_tests.teamwork_users_cases import single
__all__=['SealedTests','WebhookTests','ChatSettingsTests','ChatSlackTests','ChatTeamsTests','ChatDigestTests','ChatPeopleTests','IntegrationsWiringTests']

SLACK_SECRET='8f742231b10e8888abcd99yyyzzz85a5'
TEAMS_TOKEN=base64.b64encode(b'teams-outgoing-webhook-token-32b').decode()
HOOK='https://receiver.example.com/aihub/events'

def receiver_ok(secret,headers,body):
 """What docs/chat-and-webhooks.md tells a receiver to do, written apart from the hub's own code."""
 msg_id,ts=headers['webhook-id'],headers['webhook-timestamp']
 if abs(time.time()-int(ts))>300: return False
 key=base64.b64decode(secret[len('whsec_'):])
 want=base64.b64encode(hmac.new(key,f'{msg_id}.{ts}.'.encode()+body,hashlib.sha256).digest()).decode()
 return any(hmac.compare_digest(want,s.split(',',1)[1]) for s in headers['webhook-signature'].split() if s.startswith('v1,'))

def clear_webhooks():
 with store.connect() as c:
  c.execute('DELETE FROM webhooks'); c.execute('DELETE FROM webhook_events'); c.execute("DELETE FROM meta WHERE key='webhooks_state'")
def clear_chat():
 with store.connect() as c:
  for t in ('chat_links','chat_link_codes','chat_seen'): c.execute(f'DELETE FROM {t}')
  c.execute("DELETE FROM meta WHERE key='chat_actions'")
 ca._WRONG.clear()
def forget_new_handoffs(test):
 """Quick tasks sent from chat go to 'anyone': remove them after the test, so another test's poll does not see them."""
 with store.connect() as c: before={r[0] for r in c.execute('SELECT id FROM prompt_handoffs')}
 def undo():
  with store.connect() as c:
   for (h,) in c.execute('SELECT id FROM prompt_handoffs').fetchall():
    if h not in before: c.execute('DELETE FROM prompt_handoffs WHERE id=?',(h,))
 test.addCleanup(undo)

class SealedTests(unittest.TestCase):
 def test_a_sealed_value_opens_only_for_its_purpose(self):
  s=sealed.seal('top secret','webhook-secret:wh_1')
  self.assertTrue(s.startswith('sealed:v1:')); self.assertNotIn('top secret',s); self.assertNotEqual(s,sealed.seal('top secret','webhook-secret:wh_1'))   # a new nonce each time
  self.assertEqual(sealed.unseal(s,'webhook-secret:wh_1'),'top secret'); self.assertEqual(sealed.unseal('','x'),'')
  for bad in ((s,'webhook-secret:wh_2'),('top secret','webhook-secret:wh_1'),(s[:-4]+'AAAA','webhook-secret:wh_1')):
   with self.subTest(bad=bad[1]), self.assertRaises(sealed.SealError): sealed.unseal(*bad)
  self.assertTrue(sealed.sealed_ok(s,'webhook-secret:wh_1')); self.assertFalse(sealed.sealed_ok(s,'chat-slack'))
 def test_another_web_token_cannot_open_it(self):
  s=sealed.seal('kept','chat-slack'); path=Path(os.environ['WEB_TOKEN_FILE']); old=path.read_text()
  try:
   path.write_text('another-web-token-entirely'); self.assertFalse(sealed.sealed_ok(s,'chat-slack'))
  finally: path.write_text(old); sealed._SEAL[0]=None
  self.assertEqual(sealed.unseal(s,'chat-slack'),'kept')

class WebhookBase(unittest.TestCase):
 """No webhooks before or after each test; every post is kept in self.posts, answered with self.status(url)."""
 def setUp(self):
  single(); clear_webhooks(); self.addCleanup(clear_webhooks); self.addCleanup(single)
  self.posts=[]; self.status=lambda url: 204; self.alerts=[]
  def post(url,body,headers,allow_local): self.posts.append((url,body,headers,allow_local)); return self.status(url)
  for target,fake in ((wh,'_wh_post'),):
   p=unittest.mock.patch.object(target,fake,post); p.start(); self.addCleanup(p.stop)
  p=unittest.mock.patch.object(wh,'notify_event',lambda event,title,body,**kw: self.alerts.append((event,title,body)) or True); p.start(); self.addCleanup(p.stop)
  self.p=store.create_project('Hooks '+tag())['id']; save(self.p,{'a.txt':'1\n'})
 def record(self,op='checkpoint',project=None,outcome='ok',kind='change',**detail):
  store.audit_trail_record(op,outcome,kind,key='web',project=self.p if project is None else project,target=self.p if project is None else project,
   agent='codex',detail=detail or dict(revision=2))
 def events(self):
  return [(json.loads(b)['type'],json.loads(b)['data'],h) for _,b,h,_ in self.posts]

class WebhookTests(WebhookBase):
 def test_add_shows_the_secret_once_and_keeps_the_address_and_secret_sealed(self):
  w=store.webhook_add(HOOK,name='SIEM')
  self.assertTrue(w['secret'].startswith('whsec_')); self.assertEqual(len(base64.b64decode(w['secret'][6:])),32)
  self.assertEqual((w['name'],w['host'],w['shown'],w['events'],w['people']),('SIEM','receiver.example.com','receiver.example.com/…ents',list(wh.WH_EVENTS),True))
  listed=json.dumps(store.webhooks_list()); self.assertNotIn(w['secret'],listed); self.assertNotIn('/aihub/events',listed); self.assertNotIn('secret":',listed.replace('secret_ok',''))
  with store.connect() as c: row=dict(c.execute('SELECT * FROM webhooks WHERE id=?',(w['id'],)).fetchone())
  self.assertTrue(row['url'].startswith('sealed:v1:')); self.assertTrue(row['secret'].startswith('sealed:v1:'))
  self.assertNotIn(w['secret'],json.dumps(row)); self.assertNotIn('aihub/events',json.dumps(row))
  self.assertTrue(store.webhooks_list()['webhooks'][0]['secret_ok'])
 def test_addresses_that_must_not_be_reached_are_refused(self):
  for url,local in (('http://receiver.example.com/x',False),('https://127.0.0.1/x',True),('https://169.254.169.254/latest/meta-data',True),('https://[::1]/x',True),
                    ('https://[::ffff:127.0.0.1]/x',True),('https://10.0.0.5/x',False),('https://100.64.1.2/x',False),('https://192.168.1.4/x',False),('https://localhost/x',True),
                    ('https://hub.localhost/x',True),('https://nas.internal/x',False),('https://user:pw@receiver.example.com/x',False),('https://receiver.example.com/x#frag',False),
                    ('ftp://receiver.example.com/x',False),('https://224.0.0.1/x',True),('',False),('https://receiver.example.com/a b',False)):
   with self.subTest(url=url), self.assertRaises(ValueError): store.webhook_add(url,allow_local=local)
  for url in ('https://10.0.0.5/x','http://192.168.1.4:8080/hook','https://100.64.1.2/x','https://nas.internal/x'):
   with self.subTest(url=url): self.assertTrue(store.webhook_add(url,allow_local=True)['allow_local'])
  with self.assertRaisesRegex(ValueError,'events'): store.webhook_add(HOOK,events=['everything'])
  with self.assertRaisesRegex(ValueError,'no such project'): store.webhook_add(HOOK,projects=['nope'])
 def test_each_send_goes_to_an_address_that_was_checked(self):
  infos=lambda *ips: [(socket.AF_INET,socket.SOCK_STREAM,6,'',(ip,443)) for ip in ips]
  with unittest.mock.patch.object(wh.socket,'getaddrinfo',lambda *a,**k: infos('93.184.216.34','93.184.216.35')):
   self.assertEqual(wh._wh_address('receiver.example.com',443,False),'93.184.216.34')
  for ips,local in ((('93.184.216.34','10.1.2.3'),False),(('169.254.169.254',),True),(('127.0.0.1',),True)):
   with self.subTest(ips=ips), unittest.mock.patch.object(wh.socket,'getaddrinfo',lambda *a,**k: infos(*ips)), self.assertRaisesRegex(ValueError,'refused address'):
    wh._wh_address('rebind.example.com',443,local)
  with unittest.mock.patch.object(wh.socket,'getaddrinfo',lambda *a,**k: infos('10.1.2.3')): self.assertEqual(wh._wh_address('nas.example.com',443,True),'10.1.2.3')
 def test_an_event_is_signed_the_standard_way_and_carries_no_people_on_a_team_hub(self):
  w=store.webhook_add(HOOK,events=['saves']); self.record(revision=7); store.webhooks_tick()
  [(url,body,headers,local)]=self.posts
  self.assertEqual((url,local,headers['Content-Type']),(HOOK,False,'application/json'))
  self.assertTrue(receiver_ok(w['secret'],headers,body)); self.assertFalse(receiver_ok(store.webhook_add(HOOK)['secret'],headers,body))
  self.assertEqual(wh.webhook_sign(w['secret'],headers['webhook-id'],headers['webhook-timestamp'],body),headers['webhook-signature'])
  ev=json.loads(body); self.assertEqual(ev['type'],'project.saved'); self.assertRegex(ev['timestamp'],r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$')
  d=ev['data']; self.assertEqual((d['project'],d['revision'],d['op'],d['outcome']),(self.p,7,'checkpoint','ok')); self.assertEqual(d['by']['agent'],'codex')   # one person: on
  self.assertNotIn('a.txt',body.decode())
  store.hub_mode_set('multi'); team=store.webhook_add(HOOK,events=['saves']); self.assertFalse(team['people'])
  self.posts.clear(); self.record(revision=8); store.webhooks_tick()
  self.assertEqual(len(self.posts),3)   # revision 8 to each of the three webhooks
  self.assertEqual(sum('by' in json.loads(b)['data'] for _,b,_,_ in self.posts),2)   # the two added on the one-person hub name people; the team one does not
 def test_events_follow_the_categories_and_projects_chosen(self):
  q=store.create_project('Hooks other '+tag())['id']
  store.webhook_add(HOOK,events=['locks'],projects=[self.p])
  self.record(revision=3); self.record('lock_files',path='a.txt'); self.record('lock_files',project=q,path='b.txt'); self.record('lock_files',outcome='refused',why='held by someone')
  self.record('checkpoint',outcome='refused',why='stale')   # a refused save is no event
  store.webhooks_tick()
  self.assertEqual([(t,d.get('path'),d.get('why')) for t,d,_ in self.events()],[('lock.taken','a.txt',None),('lock.refused',None,'held by someone')])
 def test_nothing_from_before_a_webhook_is_sent(self):
  self.record(revision=4); store.webhooks_tick()   # nobody listens: the cursor keeps up
  store.webhook_add(HOOK); store.webhooks_tick(); self.assertEqual(self.posts,[])
  self.record(revision=5); store.webhooks_tick(); self.assertEqual([d['revision'] for _,d,_ in self.events()],[5])
 def test_failures_back_off_retry_the_same_id_and_pause_at_the_end(self):
  self.status=lambda url: 500; w=store.webhook_add(HOOK); self.record(revision=9); now=time.time()
  store.webhooks_tick(now); store.webhooks_tick(now+5)   # the second look is before the first retry
  self.assertEqual(len(self.posts),1); first=self.posts[0][2]['webhook-id']
  v=store.webhooks_list()['webhooks'][0]; self.assertEqual((v['fails'],v['last_status'],v['last_error'],v['waiting']),(1,500,'HTTP 500',1)); self.assertAlmostEqual(v['next_try'],now+30,delta=2)
  store.webhooks_tick(now+31); self.assertEqual(len(self.posts),2); self.assertEqual(self.posts[1][2]['webhook-id'],first)
  self.status=lambda url: 200; store.webhooks_tick(now+31+120)
  v=store.webhooks_list()['webhooks'][0]; self.assertEqual((v['fails'],v['sent'],v['waiting'],v['enabled']),(0,1,0,True)); self.assertEqual(len(self.posts),3)
  # the last retry fails: paused, with an alert, and what waits is kept for a resume
  self.status=lambda url: 503; self.record(revision=10)
  with store.connect() as c: c.execute('UPDATE webhooks SET fails=? WHERE id=?',(wh.WH_FAIL_LIMIT-1,w['id']))
  store.webhooks_tick(now+200)
  v=store.webhooks_list()['webhooks'][0]; self.assertFalse(v['enabled']); self.assertIn('Paused after',v['paused']); self.assertEqual(v['waiting'],1)
  self.assertEqual([a[0] for a in self.alerts],['alerts']); self.assertIn('Webhook paused',self.alerts[0][1])
  n=len(self.posts); store.webhooks_tick(now+99999); self.assertEqual(len(self.posts),n)   # paused: nothing sent
  self.status=lambda url: 204; store.webhook_set(w['id'],enabled=True); store.webhooks_tick(now+300)
  self.assertEqual(json.loads(self.posts[-1][1])['data']['revision'],10); self.assertEqual(store.webhooks_list()['webhooks'][0]['fails'],0)
 def test_a_410_pauses_at_once(self):
  self.status=lambda url: 410; store.webhook_add(HOOK); self.record(); store.webhooks_tick()
  v=store.webhooks_list()['webhooks'][0]; self.assertFalse(v['enabled']); self.assertIn('410',v['paused']); self.assertEqual(len(self.alerts),1)
 def test_a_rotated_secret_signs_beside_the_old_one_for_the_hours_chosen(self):
  w=store.webhook_add(HOOK); r=store.webhook_secret_rotate(w['id'],keep_old_hours=24)
  self.assertNotEqual(r['secret'],w['secret']); self.assertIsNotNone(r['old_secret_until'])
  self.record(); store.webhooks_tick(); [(_,body,headers,_)]=self.posts
  self.assertEqual(len(headers['webhook-signature'].split()),2)
  self.assertTrue(receiver_ok(w['secret'],headers,body)); self.assertTrue(receiver_ok(r['secret'],headers,body))
  r2=store.webhook_secret_rotate(w['id'],keep_old_hours=0); self.posts.clear(); self.record(); store.webhooks_tick()
  [(_,body,headers,_)]=self.posts; self.assertEqual(len(headers['webhook-signature'].split()),1)
  self.assertTrue(receiver_ok(r2['secret'],headers,body)); self.assertFalse(receiver_ok(r['secret'],headers,body))
  with self.assertRaisesRegex(ValueError,'keep_old_hours'): store.webhook_secret_rotate(w['id'],keep_old_hours=5)
 def test_approvals_waiting_and_decided(self):
  store.webhook_add(HOOK,events=['approvals'])
  item=dict(id='removal:x'+tag(),kind='removal',what='remove 1 file (c.txt) sk-ant-api03-'+'A'*40,project=self.p,project_name='Hooks',asked_by='laptop key',at=time.time())
  waiting=[]
  with unittest.mock.patch.object(ap,'approvals_inbox',lambda: dict(waiting=list(waiting),decided=[])):
   store.webhooks_tick(time.time()); self.assertEqual(self.posts,[])   # the first look only learns what already waits
   waiting.append(item); store.webhooks_tick(time.time()+wh.WH_WAITING_EVERY+1)
   store.webhooks_tick(time.time()+2*wh.WH_WAITING_EVERY+2)   # still waiting: not sent again
  [(t,d,_)]=self.events(); self.assertEqual((t,d['id'],d['kind'],d['project']),('approval.waiting',item['id'],'removal',self.p))
  self.assertNotIn('sk-ant-api03',d['what'])   # known key formats are removed
  self.posts.clear(); self.record('chat_approve',kind='change',id=item['id'],decision='approved'); store.webhooks_tick()
  [(t,d,_)]=self.events(); self.assertEqual((t,d['op'],d['decision']),('approval.decided','chat_approve','approved'))
 def test_events_left_behind_too_long_count_as_missed(self):
  w=store.webhook_add(HOOK); self.status=lambda url: 500; self.record(revision=1); store.webhooks_tick()
  with store.connect() as c: c.execute('UPDATE webhook_events SET at=at-?',(wh.WH_KEEP+10,)); c.execute('UPDATE webhooks SET next_try=0 WHERE id=?',(w['id'],))
  self.status=lambda url: 204; self.record(revision=2); store.webhooks_tick()
  self.assertEqual([json.loads(b)['data']['revision'] for _,b,_,_ in self.posts[1:]],[2]); self.assertEqual(store.webhooks_list()['webhooks'][0]['missed'],1)
 def test_a_test_event_does_not_count_as_a_failure(self):
  w=store.webhook_add(HOOK); self.status=lambda url: 401
  self.assertEqual(store.webhook_test(w['id']),dict(ok=False,status=401,error='HTTP 401'))
  self.assertEqual(json.loads(self.posts[0][1])['type'],'webhook.test'); self.assertEqual(store.webhooks_list()['webhooks'][0]['fails'],0)
  self.status=lambda url: 204; self.assertTrue(store.webhook_test(w['id'])['ok'])
 def test_change_and_remove(self):
  w=store.webhook_add(HOOK,name='One')
  v=store.webhook_set(w['id'],name='Two',events=['saves','locks'],people=False,url='https://other.example.org/in')
  self.assertEqual((v['name'],v['events'],v['people'],v['host']),('Two',['saves','locks'],False,'other.example.org'))
  self.assertFalse(store.webhook_set(w['id'],enabled=False)['enabled'])
  with self.assertRaisesRegex(ValueError,'private network'): store.webhook_set(w['id'],url='https://10.0.0.9/x')
  store.webhook_set(w['id'],url='https://10.0.0.9/x',allow_local=True)
  with self.assertRaisesRegex(ValueError,'private network'): store.webhook_set(w['id'],allow_local=False)   # the address still needs it
  self.assertEqual(store.webhook_remove(w['id']),dict(removed=w['id'])); self.assertEqual(store.webhooks_list()['webhooks'],[])
  with self.assertRaisesRegex(ValueError,'No such webhook'): store.webhook_remove(w['id'])
 def test_at_most_twenty(self):
  for _ in range(wh.WH_MAX): store.webhook_add(HOOK)
  with self.assertRaisesRegex(ValueError,'At most'): store.webhook_add(HOOK)

class ChatBase(_PolicyCase):
 """Slack and Teams on with test secrets; each test talks from its own address, so refused calls never reach another test's cap."""
 def setUp(self):
  single(); clear_chat(); self.addCleanup(clear_chat); self.addCleanup(single); forget_new_handoffs(self); self.t=tag(); self.ip='10.91.'+str(int(self.t[:2],16))+'.'+str(int(self.t[2:4],16))
  self.follows=[]; self.alerts=[]
  p=unittest.mock.patch.object(ca,'_chat_post',lambda url,data,headers: self.follows.append((url,json.loads(data))) or 200); p.start(); self.addCleanup(p.stop)
  p=unittest.mock.patch.object(ca,'notify_event',lambda event,title,body,**kw: self.alerts.append((event,title,body,kw)) or True); p.start(); self.addCleanup(p.stop)
  store.chat_settings_set(slack_secret=SLACK_SECRET,slack_on=True,teams_secret=TEAMS_TOKEN,teams_on=True)
 def tearDown(self):
  super().tearDown()
  with store.connect() as c: c.execute('DELETE FROM approval_grants'); c.execute('DELETE FROM approval_rules')
 def slack(self,text='',user=None,team='T0001',ts=None,sig=None,body=None,name='sam'):
  body=body if body is not None else urllib.parse.urlencode(dict(token='legacy',team_id=team,user_id=user or 'U'+self.t,user_name=name,command='/aihub',text=text,trigger_id=tag())).encode()
  ts=str(int(time.time())) if ts is None else str(ts)
  sig=sig or 'v0='+hmac.new(SLACK_SECRET.encode(),b'v0:'+ts.encode()+b':'+body,hashlib.sha256).hexdigest()
  return self.http.post('/chat/slack',content=body,headers={'Content-Type':'application/x-www-form-urlencoded','X-Slack-Request-Timestamp':ts,'X-Slack-Signature':sig,'X-Real-IP':self.ip})
 def text(self,r):
  self.assertEqual(r.status_code,200,r.text); j=r.json(); self.assertEqual(j['response_type'],'ephemeral'); return html.unescape(j['text'])   # Slack text escapes < > &
 def teams(self,text='',user=None,at=None,auth=None,raw=None,id=None,name='Sam Lee'):
  at=at or datetime.datetime.now(datetime.timezone.utc)
  raw=raw if raw is not None else json.dumps(dict(type='message',id=id or tag(),timestamp=at.isoformat().replace('+00:00','Z'),text=f'<at>AI Hub</at>&nbsp;{text}',
   **{'from':dict(id='29:abc',name=name,aadObjectId=user or 'aad-'+self.t)},conversation=dict(id='19:chan',tenantId='tenant-1'),channelData=dict(tenant=dict(id='tenant-1')))).encode()
  auth=auth or 'HMAC '+base64.b64encode(hmac.new(base64.b64decode(TEAMS_TOKEN),raw,hashlib.sha256).digest()).decode()
  return self.http.post('/chat/teams',content=raw,headers={'Content-Type':'application/json','Authorization':auth,'X-Real-IP':self.ip})
 def link(self,send=None,actor=None):
  code=store.chat_link_code(_actor=actor)['code']; r=(send or self.slack)('link '+code.lower().replace('-',' '))
  return r
 def trail(self,op,outcome=''): return store.audit_trail_list(op=op,outcome=outcome,limit=20)['entries']
 def removal(self):
  """A removal that waits for a yes (as in approvals_cases)."""
  p=store.create_project('Chat inbox '+tag())['id']; save(p,{'a.txt':'1\n','c.txt':'3\n'})
  store.approval_rule_set('removals','approve',project_id=p); k,_=self.key()
  with self.assertRaises(Forbidden): store.checkpoint(p,store.get_project(p,history=False)['revision'],'drop',deleted=['c.txt'],auth=k)
  [i]=[i for i in store.approvals_inbox()['waiting'] if i['project']==p]; return p,i
 def deploy(self):
  a,ha=self.key(); b,_=self.key(); p=store.create_project('Chat deploy '+tag())['id']
  store.home_set(p,b); save(p,{'a':'0'}); store.approval_rule_set('deploys','approve',project_id=p)
  self.ok(self.rpc(ha,'checkpoint',project_id=p,base_revision=1,summary='look',files={'a':enc('1')}))
  [i]=[i for i in store.approvals_inbox()['waiting'] if i['project']==p]; return p,i,b

class ChatSettingsTests(ChatBase):
 def test_secrets_are_sealed_never_shown_and_checked(self):
  s=store.chat_settings()
  self.assertEqual({a:(v['on'],v['secret_set'],v['secret_ok']) for a,v in s['apps'].items()},{'slack':(True,True,True),'teams':(True,True,True)})
  self.assertEqual((s['actions'],s['approve_kinds'],s['link_by'],s['people_may']),(list(ca.CHAT_ACTIONS),['deploy','skill','memory'],'owner',['waiting','approve']))
  with store.connect() as c: raw=c.execute("SELECT value FROM meta WHERE key='chat_actions'").fetchone()[0]
  for secret in (SLACK_SECRET,TEAMS_TOKEN): self.assertNotIn(secret,raw); self.assertNotIn(secret,json.dumps(s))
  for args,why in ((dict(slack_secret='short'),'signing secret'),(dict(slack_secret='has spaces and more text here'),'signing secret'),(dict(teams_secret='not base64!'),'security token'),
                   (dict(teams_secret=base64.b64encode(b'short').decode()),'security token'),(dict(actions=['delete']),'actions'),(dict(approve_kinds=['signin']),'approve_kinds'),
                   (dict(link_by='anyone'),'link_by'),(dict(people_may=['digest']),'people_may'),(dict(digest_hour=24),'digest_hour'),(dict(digest_tz='Not a zone!'),'digest_tz'),
                   (dict(teams_name='<at>x</at>'),'teams_name'),(dict(slack_on='yes'),'slack_on')):
   with self.subTest(args=args), self.assertRaisesRegex(ValueError,why): store.chat_settings_set(**args)
  store.chat_settings_set(slack_secret='')   # removing the secret turns Slack off
  self.assertEqual(store.chat_settings()['apps']['slack']['on'],False)
  with self.assertRaisesRegex(ValueError,'signing secret first'): store.chat_settings_set(slack_on=True)
 def test_the_settings_call_keeps_the_secret_out_of_the_audit_trail(self):
  r=self.rpc(self.web,'chat_settings_set',slack_secret='Zz'+SLACK_SECRET[2:],slack_on=True); self.ok(r)
  e=self.trail('chat_settings_set')[0]; self.assertEqual(e['outcome'],'ok'); self.assertNotIn(SLACK_SECRET[2:],json.dumps(e))
  r=self.rpc(self.web,'webhook_add',url=HOOK+'?token=abc123'); w=self.ok(r)
  try:
   e=self.trail('webhook_add')[0]; self.assertNotIn('abc123',json.dumps(e)); self.assertNotIn(w['secret'],json.dumps(e))
  finally: clear_webhooks()
 def test_an_app_that_is_off_is_not_there_and_bad_signatures_are_refused_and_recorded(self):
  store.chat_settings_set(teams_on=False)
  self.assertEqual(self.teams('help').status_code,404)
  self.assertEqual(self.http.post('/chat/slack',content=b'x',headers={'X-Real-IP':self.ip}).status_code,401)   # no signature
  self.assertEqual(self.slack('help',sig='v0='+'0'*64).status_code,401)
  self.assertEqual(self.slack('help',ts=int(time.time())-ca.CHAT_WINDOW-5).status_code,401)   # too old, though signed
  self.assertIn(self.http.get('/chat/slack').status_code,(404,405))   # POST only
  self.assertEqual(self.http.post('/chat/other',headers={'X-Real-IP':self.ip}).status_code,404)
  bad=self.trail('chat_signature','refused'); self.assertGreaterEqual(len(bad),3); self.assertEqual(bad[0]['kind'],'sign-in'); self.assertEqual(bad[0]['address'],self.ip)
  self.assertEqual(self.http.post('/chat/slack',content=b'x'*(70*1024),headers={'X-Real-IP':self.ip}).status_code,413)
  self.assertEqual(self.http.post('/chat/slack',content=b'x',headers={'Authorization':'Bearer web-secret','X-Real-IP':self.ip}).status_code,401)   # the web token is no signature

class ChatSlackTests(ChatBase):
 def test_an_unlinked_account_gets_help_only(self):
  t=self.text(self.slack('waiting')); self.assertIn('not linked',t); self.assertIn('/aihub link <code>',t)
 def test_a_replayed_request_is_answered_once(self):
  body=urllib.parse.urlencode(dict(team_id='T1',user_id='U'+self.t,command='/aihub',text='help')).encode(); ts=str(int(time.time()))
  self.assertIn('not linked',self.text(self.slack(body=body,ts=ts)))
  self.assertEqual(self.text(self.slack(body=body,ts=ts)),'That request was already answered.')
 def test_linking_with_a_code_made_in_the_portal(self):
  self.assertIn('wrong',self.text(self.slack('link ABCDE-FGHJK')))
  self.assertEqual(self.trail('chat_link','refused')[0]['kind'],'sign-in')
  code=store.chat_link_code('teams')['code']; self.assertIn('wrong',self.text(self.slack('link '+code)))   # made for Teams only
  r=store.chat_link_code(); self.assertRegex(r['code'],r'^[A-Z2-9]{5}-[A-Z2-9]{5}$'); self.assertEqual(set(r['type_in']),{'slack','teams'}); self.assertEqual(r['type_in']['slack'],'/aihub link '+r['code'])
  with store.connect() as c: self.assertEqual(c.execute('SELECT count(*) FROM chat_link_codes WHERE hash=?',(r['code'],)).fetchone()[0],0)   # only its hash is kept
  t=self.text(self.slack('link '+r['code'].lower()))
  self.assertIn('Linked: you act as the hub account here',t)
  e=self.trail('chat_link','ok')[0]; self.assertEqual((e['kind'],e['key'],e['via'],e['key_label']),('sign-in','web','slack','Slack: sam'))
  self.assertEqual(self.alerts[-1][0],'keys'); self.assertIn('Slack account linked',self.alerts[-1][1])
  self.assertIn('wrong',self.text(self.slack('link '+r['code'],user='U-other')))   # once only
  [l]=store.chat_links_list()['links']; self.assertEqual((l['app'],l['workspace'],l['account'],l['name']),('slack','T0001','owner','the hub account'))
  self.assertIn('You act as the hub account here',self.text(self.slack('help')))
  self.assertIn('Unlinked',self.text(self.slack('unlink'))); self.assertEqual(store.chat_links_list()['links'],[])
  self.assertEqual(self.trail('chat_unlink')[0]['via'],'slack')
 def test_wrong_codes_are_limited(self):
  for _ in range(ca.WRONG_PER_USER): self.slack('link ZZZZZ-ZZZZZ')
  code=store.chat_link_code()['code']; self.assertIn('Too many wrong codes',self.text(self.slack('link '+code)))
  self.assertIn('Linked',self.text(self.slack('link '+code,user='U2'+self.t)))   # another chat account is not held up
 def test_codes_need_an_app_that_is_on_and_expire(self):
  store.chat_settings_set(slack_on=False,teams_on=False)
  with self.assertRaisesRegex(ValueError,'Turn on Slack or Teams first'): store.chat_link_code()
  store.chat_settings_set(slack_on=True); code=store.chat_link_code()['code']
  with store.connect() as c: c.execute('UPDATE chat_link_codes SET expires=?',(time.time()-1,))
  self.assertIn('older than ten minutes',self.text(self.slack('link '+code)))
 def test_waiting_and_a_decision_from_slack(self):
  self.link(); p,i=self.removal()
  real=ca.approvals_inbox   # other tests' items may still wait in the shared database: chat sees only this project's
  q=unittest.mock.patch.object(ca,'approvals_inbox',lambda: (lambda x: dict(x,waiting=[w for w in x['waiting'] if w['project']==p]))(real())); q.start(); self.addCleanup(q.stop)
  j=self.slack('waiting').json(); self.assertIn('1 item waits',j['text'])
  [item]=[b for b in j['blocks'] if b.get('block_id','').startswith('item')]; self.assertIn(i['id'],item['text']['text'])
  self.assertFalse([b for b in j['blocks'] if b['type']=='actions'])   # removals are not decided from chat unless the owner allows it
  self.assertIn('decided in the portal',self.text(self.slack('approve '+i['id'])))
  store.chat_settings_set(approve_kinds=['deploy','skill','memory','removal'])
  j=self.slack('waiting').json(); [acts]=[b for b in j['blocks'] if b['type']=='actions']
  self.assertEqual([e['action_id'] for e in acts['elements']],['aihub_approve','aihub_decline']); self.assertEqual(acts['elements'][0]['value'],i['id']+'|')
  t=self.text(self.slack('approve '+i['id'])); self.assertTrue(t.startswith('Approved: '),t)
  d=[d for d in store.approvals_inbox()['decided'] if d['item']==i['id']][0]; self.assertEqual((d['decision'],d['decided_by']),('approved','You (Slack)'))
  e=self.trail('chat_approve','ok')[0]; self.assertEqual((e['project'],e['via'],e['detail']['kind']),(p,'slack','removal'))
  self.assertIn('decided already',self.text(self.slack('approve '+i['id'])))
  self.assertEqual(self.trail('chat_approve','refused')[0]['detail']['id'],i['id'])
  self.assertIn('Nothing waits',self.text(self.slack('waiting')))
 def test_a_deploy_needs_the_revision_reviewed_and_buttons_answer_through_slack(self):
  self.link(); p,i,b=self.deploy()
  self.assertIn('Name the revision',self.text(self.slack('approve '+i['id'])))
  self.assertIn('Conflict',self.text(self.slack(f"approve {i['id']} 1")))
  payload=dict(type='block_actions',team=dict(id='T0001'),user=dict(id='U'+self.t,name='sam'),actions=[dict(action_id='aihub_approve',value=f"{i['id']}|{i['revision']}")],
               response_url='https://hooks.slack.com/actions/T0001/123/abc')
  r=self.slack(body=urllib.parse.urlencode(dict(payload=json.dumps(payload))).encode()); self.assertEqual((r.status_code,r.content),(200,b''))
  [(url,body)]=self.follows; self.assertEqual(url,payload['response_url']); self.assertFalse(body['replace_original']); self.assertTrue(body['text'].startswith('Approved'),body)
  self.assertEqual([t['revision'] for t in store.tasks_claim(b)],[i['revision']])
  payload['response_url']='https://evil.example/actions/x'; payload['actions'][0]['action_id']='aihub_decline'
  self.slack(body=urllib.parse.urlencode(dict(payload=json.dumps(payload))).encode()); self.assertEqual(len(self.follows),1)   # never to another address
 def test_quick_tasks_from_chat(self):
  self.link()
  t=self.text(self.slack('task anyone Summarise the open pull requests')); self.assertTrue(t.startswith('Sent quick task '),t)
  hid=t.split()[3]
  e=self.trail('chat_task','ok')[0]; self.assertEqual((e['key'],e['via'],e['detail']['to']),('web','slack','anyone')); self.assertNotIn('pull requests',json.dumps(e))
  with store.connect() as c: self.assertEqual(c.execute('SELECT prompt FROM prompt_handoffs WHERE id=?',(hid,)).fetchone()[0],'Summarise the open pull requests')
  self.assertIn('Write /aihub task',self.text(self.slack('task')))
  store.chat_settings_set(actions=['waiting','approve'])
  self.assertIn('has not allowed',self.text(self.slack('task anyone hello')))
  self.assertNotIn('task <',self.text(self.slack('help')))
 def test_the_digest_from_chat_and_unknown_commands(self):
  self.link(); t=self.slack('digest').json()['text']; self.assertIn('daily digest',t); self.assertIn('Last 24 hours:',t)
  self.assertIn('Unknown command "dance"',self.text(self.slack('dance')))

class ChatTeamsTests(ChatBase):
 def test_teams_is_signed_timed_and_answers_in_its_shape(self):
  r=self.teams('help'); self.assertEqual(r.status_code,200,r.text); j=r.json(); self.assertEqual(j['type'],'message'); self.assertIn('@AI Hub link <code>',j['text'])
  self.assertEqual(self.teams('help',auth='HMAC '+base64.b64encode(b'x'*32).decode()).status_code,401)
  self.assertEqual(self.teams('help',auth='Bearer web-secret').status_code,401)
  self.assertEqual(self.teams('help',at=datetime.datetime.now(datetime.timezone.utc)-datetime.timedelta(minutes=6)).status_code,401)
  self.assertEqual(self.teams(raw=b'not json').status_code,400)
  mid=tag(); self.teams('help',id=mid); self.assertEqual(self.teams('help',id=mid).json()['text'],'That request was already answered.')
 def test_link_and_act_from_teams(self):
  store.chat_settings_set(teams_name='Hub Bot')
  code=store.chat_link_code('teams'); self.assertEqual(code['type_in'],{'teams':'@Hub Bot link '+code['code']}); self.assertIn('everyone in the channel',code['note'])
  self.assertIn('Linked',self.teams('link '+code['code']).json()['text'])
  [l]=store.chat_links_list()['links']; self.assertEqual((l['app'],l['workspace'],l['chat_name']),('teams','tenant-1','Sam Lee'))
  p,i,_=self.deploy()
  real=ca.approvals_inbox   # other tests' items (removals, lessons) may still wait in the shared database: chat sees only this project's
  q=unittest.mock.patch.object(ca,'approvals_inbox',lambda: (lambda x: dict(x,waiting=[w for w in x['waiting'] if w['project']==p]))(real())); q.start(); self.addCleanup(q.stop)
  t=self.teams('waiting').json()['text']
  self.assertIn(f"{i['id']} {i['revision']}",t); self.assertIn('@Hub Bot approve <id> [revision]',t)
  self.assertTrue(self.teams(f"approve {i['id']} {i['revision']}").json()['text'].startswith('Approved'))
  self.assertEqual(self.trail('chat_approve','ok')[0]['via'],'teams')

class ChatDigestTests(ChatBase):
 def test_the_digest_goes_once_a_day_at_its_time(self):
  title,body,counts=store.chat_digest()
  self.assertTrue(title.endswith(': daily digest')); self.assertTrue(body.startswith('Last 24 hours: ')); self.assertEqual(set(counts),{'saves','projects','tasks','answered','failed','open','decided','refused_signins','locks_broken','waiting','people_due','people_late','stopped'})
  now=time.time(); self.assertFalse(store.chat_digest_tick(now))   # off
  store.chat_settings_set(digest_on=True,digest_hour=0,digest_minute=0,digest_tz='UTC')
  self.assertFalse(store.chat_digest_tick(now))   # set after today's time: tomorrow's is the first
  self.assertTrue(store.chat_digest_tick(now+86400)); self.assertEqual(self.alerts[-1][0],'digest')
  self.assertFalse(store.chat_digest_tick(now+86400+min(60,(86400-now%86400)/2))); self.assertEqual(len([a for a in self.alerts if a[0]=='digest']),1)
  self.assertIsNotNone(store.chat_settings()['digest']['next'])
  out=store.chat_digest_send_now(); self.assertEqual(set(out),{'title','body','counts','sent'})
 def test_the_tick_forgets_old_replay_marks_and_codes(self):
  with store.connect() as c:
   c.execute('INSERT INTO chat_seen(id,at) VALUES(?,?)',('slack:old',time.time()-3*ca.CHAT_WINDOW)); c.execute('INSERT INTO chat_link_codes(hash,account,name,app,expires) VALUES(?,?,?,?,?)',('h','owner','x','',time.time()-1))
  store.chat_digest_tick()
  with store.connect() as c: self.assertEqual((c.execute('SELECT count(*) FROM chat_seen WHERE id=?',('slack:old',)).fetchone()[0],c.execute("SELECT count(*) FROM chat_link_codes WHERE hash='h'").fetchone()[0]),(0,0))
 def test_approval_alerts_in_slack_and_teams_say_how_to_answer_from_chat(self):
  msg=dict(event='approvals',title='2 items wait for your yes',body='')
  self.assertEqual(ca._chat_hint('slack',msg),'Answer from Slack: /aihub waiting'); self.assertEqual(ca._chat_hint('teams',msg),'Answer from Teams: @AI Hub waiting')
  self.assertEqual(ca._chat_hint('discord',msg),''); self.assertEqual(ca._chat_hint('slack',dict(msg,event='asking')),'')
  self.assertIn('/aihub waiting',_ns._nt_hook_body('slack',msg)['text'])
  card=json.dumps(_ns._nt_hook_body('teams',msg)); self.assertIn('@AI Hub waiting',card)
  store.chat_settings_set(actions=['tasks']); self.assertEqual(ca._chat_hint('slack',msg),'')
  self.assertIn('digest',_nt.NT_EVENTS); self.assertIn('digest',_nt.NT_OPT_IN)

class ChatPeopleTests(AdminBase):
 """A hub for more than one person: hub admins act with their role, people with their own key and only what the owner allows."""
 def setUp(self):
  super().setUp(); clear_chat(); self.addCleanup(clear_chat); forget_new_handoffs(self); self.n=0
  p=unittest.mock.patch.object(ca,'notify_event',lambda *a,**k: True); p.start(); self.addCleanup(p.stop)
  store.chat_settings_set(slack_secret=SLACK_SECRET,slack_on=True)
 def slack(self,user,text):
  self.n+=1; body=urllib.parse.urlencode(dict(team_id='T9',user_id=user,user_name=user,command='/aihub',text=text,trigger_id=f'{self.t}-{self.n}')).encode(); ts=str(int(time.time()))
  sig='v0='+hmac.new(SLACK_SECRET.encode(),b'v0:'+ts.encode()+b':'+body,hashlib.sha256).hexdigest()
  r=self.http.post('/chat/slack',content=body,headers={'X-Slack-Request-Timestamp':ts,'X-Slack-Signature':sig,'X-Real-IP':self.ip}); self.assertEqual(r.status_code,200,r.text); return html.unescape(r.json()['text'])
 def test_people_link_only_when_allowed_and_act_with_their_own_key(self):
  tok=self.session('chat-'+self.t); user=self.person('chat-'+self.t)
  r=self.me(tok,'me_chat_links'); self.assertEqual(r.status_code,200,r.text); self.assertFalse(r.json()['allowed']); self.assertIn('owner links',r.json()['why'])
  self.assertEqual(self.me(tok,'me_chat_link_code').status_code,403)
  store.chat_settings_set(link_by='people',people_may=['waiting','tasks'])
  r=self.me(tok,'me_chat_link_code'); self.assertEqual(r.status_code,200,r.text); code=r.json()['code']
  self.assertIn('Linked: you act as',self.slack('U-p'+self.t,'link '+code))
  [l]=self.me(tok,'me_chat_links').json()['links']; self.assertEqual((l['account'],l['user']),('person',user))
  e=self.trail('chat_link','ok')[0]; self.assertEqual(e['key'],self.ps(user))
  h=self.slack('U-p'+self.t,'help'); self.assertIn('task <',h); self.assertNotIn('approve <id>',h); self.assertNotIn('digest',h)
  self.assertIn('has not allowed',self.slack('U-p'+self.t,'approve deploy:x 3'))
  self.assertIn('digest',self.slack('U-p'+self.t,'digest'))   # hub admins only
  self.slack('U-p'+self.t,'task anyone Check the build')
  e=store.audit_trail_list(op='chat_task',limit=5)['entries'][0]; self.assertEqual(e['key'],self.ps(user))   # through their own key, under its rules
  # a paused key, a disabled person and a one-person hub stop the link
  store.guardrail_key_set(self.ps(user),{'paused':True}); self.assertIn('paus',self.slack('U-p'+self.t,'waiting').lower())
  store.guardrail_key_set(self.ps(user),{'paused':False})
  self.admin('person_set',id=user,disabled=True); self.assertIn('disabled',self.slack('U-p'+self.t,'waiting'))
  self.admin('person_set',id=user,disabled=False)
  store.hub_mode_set('single',confirm=True); self.assertIn('one-person hub',self.slack('U-p'+self.t,'waiting')); store.hub_mode_set('multi')
  r=self.me(tok,'me_chat_link_remove',id=l['id']); self.assertEqual(r.status_code,200,r.text); self.assertEqual(self.me(tok,'me_chat_links').json()['links'],[])
 def test_hub_admins_act_with_their_role(self):
  sec,sec_u=self.make_admin('csec-'+self.t,'security'); aud,aud_u=self.make_admin('caud-'+self.t,'auditor'); ppl,ppl_u=self.make_admin('cppl-'+self.t,'people')
  for tok,who in ((sec,'U-s'),(aud,'U-a'),(ppl,'U-p')):
   r=self.me(tok,'chat_link_code'); self.assertEqual(r.status_code,200,r.text); self.assertIn('Linked',self.slack(who+self.t,'link '+r.json()['code']))
  ids={l['user']:l for l in store.chat_links_list()['links']}; self.assertEqual(set(ids),{sec_u,aud_u,ppl_u})
  self.assertIn('approve <id>',self.slack('U-s'+self.t,'help')); self.assertIn('digest',self.slack('U-s'+self.t,'help'))
  a=self.slack('U-a'+self.t,'help'); self.assertIn('digest',a); self.assertNotIn('approve <id>',a)   # auditors read the trail, decide nothing
  self.assertIn('Last 24 hours',self.slack('U-a'+self.t,'digest'))
  self.assertIn('for hub admins who read the audit trail',self.slack('U-p'+self.t,'digest'))
  # reading and changing the settings follows each role
  for tok,op,code in ((aud,'chat_settings',200),(aud,'webhooks_list',200),(aud,'chat_links_list',200),(aud,'chat_settings_set',403),(sec,'webhook_add',403),(ppl,'chat_settings',403)):
   with self.subTest(op=op): self.assertEqual(self.me(tok,op).status_code,code)
 def test_people_on_a_one_person_hub_cannot_link(self):
  tok=self.session('solo-'+self.t); store.chat_settings_set(link_by='people')
  store.hub_mode_set('single',confirm=True)
  try: self.assertNotEqual(self.me(tok,'me_chat_link_code').status_code,200)
  finally: store.hub_mode_set('multi')

class IntegrationsWiringTests(unittest.TestCase):
 def test_operations_rights_and_fresh_sign_ins(self):
  for op in ('webhooks_list','webhook_add','webhook_set','webhook_secret_rotate','webhook_remove','webhook_test','chat_settings','chat_settings_set','chat_link_code',
             'chat_links_list','chat_link_remove','chat_digest_send_now'): self.assertIn(op,operations.ADMIN,op)
  for op in ('webhook_add','webhook_set','webhook_secret_rotate','chat_settings_set','chat_link_code'): self.assertIn(op,portal_login.STEPUP,op)
  for op in ('me_chat_links','me_chat_link_code','me_chat_link_remove'): self.assertIn(op,sso_ops.PERSON,op)
  self.assertIn('me_chat_link_code',sso_ops.PERSON_STEPUP); self.assertIn('me_chat_links',sso_ops.PERSON_READS)
  for op in ('webhooks_list','chat_settings','chat_links_list'): self.assertIn(op,operations.UNAUDITED,op)
  from hubstore import admins
  self.assertTrue(admins.admin_may('auditor','chat_settings')); self.assertFalse(admins.admin_may('auditor','chat_settings_set'))
  self.assertTrue(admins.admin_may('people','chat_link_code')); self.assertFalse(admins.admin_may('security','webhook_add'))
 def test_secret_arguments_stay_out_of_audit_summaries(self):
  from hubweb import audit_web
  words=audit_web.SECRET_WORDS
  for name in ('slack_secret','teams_secret','url'): self.assertTrue(any(w in name for w in words),name)
 def test_the_portal_and_the_package_carry_the_new_parts(self):
  index=(ROOT/'static'/'index.html').read_text()
  self.assertLess(index.index('js/restores.js'),index.index('js/integrations.js')); self.assertLess(index.index('js/integrations.js'),index.index('js/settings-page.js'))
  js=(ROOT/'static'/'js'/'integrations.js').read_text(encoding='utf-8')
  for part in ("api('webhooks_list')","api('chat_settings')","api('webhook_add'","api('chat_link_code'","api('chat_digest_send_now')","new URL(a.path,document.baseURI)"): self.assertIn(part,js)
  self.assertNotIn('innerHTML',js)
  me=(ROOT/'static'/'me.html').read_text(); self.assertIn('<script src="static/js/me-chat.js" defer></script>',me); self.assertIn('id="me-chat-panel"',me)
  self.assertIn("api('me_chat_link_code'",(ROOT/'static'/'js'/'me-chat.js').read_text(encoding='utf-8'))
  self.assertIn("'docs/chat-and-webhooks.md'",(ROOT/'release'/'build_package.py').read_text(encoding='utf-8'))
  swag=(ROOT/'deploy'/'ai-hub.subfolder.conf.template').read_text(); self.assertIn('location ^~ /ai/chat/ {',swag); self.assertIn('rewrite ^/ai/chat/(.*)$ /chat/$1 break;',swag)
  self.assertIn('handle {$AI_HUB_PATH:/ai}/chat/* {',(ROOT/'deploy'/'standalone'/'Caddyfile').read_text())
  for path in ('README.md','docs/chat-and-webhooks.md'):
   self.assertTrue((ROOT/('release/template/' if path=='README.md' else '')/path).exists(),path)
