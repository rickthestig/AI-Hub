"""Alerts to the owner's phone, computer or chat (hubstore/notify.py, notify_send.py, notify_events.py, webpush.py): off until the owner turns
them on, sent only to the places the owner added, in the hub's own name, with names and states only. Nothing here reaches a real service:
the tests replace the one function that posts (notify_send._nt_post) and read what it was given."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import struct, subprocess, zlib
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from hubstore import notify as _nt, notify_events as _ne, notify_send as _ns, webpush as _wp
__all__=['WebPushTests','NotifyStoreTests','NotifyServerTests']
ROOT=Path(__file__).resolve().parents[1]
OPS=('notify_settings','notify_configure','notify_push_add','notify_webhook_add','notify_target_set','notify_target_remove','notify_test')
DISCORD='https://discord.com/api/webhooks/123456789/SeCrEtWeBhOoKtOkEn-abcd'
SLACK='https://hooks.slack.com/services/T000/B000/sEcReTsLaCkTaIl'

def _wp_point(key): return key.public_key().public_bytes(serialization.Encoding.X962,serialization.PublicFormat.UncompressedPoint)
def _wp_hkdf(salt,ikm,info,n): return HKDF(algorithm=hashes.SHA256(),length=n,salt=salt,info=info).derive(ikm)
def subscription(host='fcm.googleapis.com'):
 """A browser push subscription whose private half the test keeps, so it can open what the hub sends."""
 key=ec.generate_private_key(ec.SECP256R1()); auth=os.urandom(16)
 return {'endpoint':f'https://{host}/fcm/send/{tag()}','keys':{'p256dh':_wp.wp_b64(_wp_point(key)),'auth':_wp.wp_b64(auth)}},key,auth
def open_push(body,key,auth):
 """What a browser does with an aes128gcm push body (RFC 8291): the JSON the hub sent."""
 salt,rs,idlen=body[:16],int.from_bytes(body[16:20],'big'),body[20]
 sender=ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(),body[21:21+idlen])
 ikm=_wp_hkdf(auth,key.exchange(ec.ECDH(),sender),b'WebPush: info\x00'+_wp_point(key)+body[21:21+idlen],32)
 plain=AESGCM(_wp_hkdf(salt,ikm,b'Content-Encoding: aes128gcm\x00',16)).decrypt(_wp_hkdf(salt,ikm,b'Content-Encoding: nonce\x00',12),body[21+idlen:],None)
 assert rs==4096 and plain.endswith(b'\x02')
 return json.loads(plain[:-1])

class WebPushTests(unittest.TestCase):
 def test_the_rfc_8291_example_comes_out_exactly(self):
  body=_wp.wp_encrypt(b'When I grow up, I want to be a watermelon','BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4',
   'BTBZMqHH6r4Tts7J_aSIgg',salt=_wp.wp_unb64('DGv6ra1nlYgDCS1FRnbzlw'),sender=_wp._wp_private('yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw'))
  self.assertEqual(_wp.wp_b64(body),'DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN')
 def test_a_browser_opens_what_the_hub_encrypts(self):
  sub,key,auth=subscription()
  body=_wp.wp_encrypt(b'{"title":"x"}',sub['keys']['p256dh'],sub['keys']['auth'])
  self.assertEqual(open_push(body,key,auth),{'title':'x'})
  for p256dh,a in ((sub['keys']['p256dh'][:-4],sub['keys']['auth']),(sub['keys']['p256dh'],'c2hvcnQ')):
   with self.assertRaisesRegex(ValueError,'keys are wrong'): _wp.wp_encrypt(b'x',p256dh,a)
 def test_the_sender_key_signs_a_token_for_the_push_service_only(self):
  secret,public=_wp.vapid_new(); self.assertEqual(_wp.vapid_public(secret),public)
  header=_wp.vapid_auth('https://fcm.googleapis.com/fcm/send/abc',secret,'mailto:owner@example.com',now=1000)
  t,k=header[len('vapid t='):].split(', k='); self.assertEqual(k,public)
  head,claims,sig=t.split('.'); claims=json.loads(_wp.wp_unb64(claims))
  self.assertEqual(json.loads(_wp.wp_unb64(head)),{'typ':'JWT','alg':'ES256'})
  self.assertEqual(claims,{'aud':'https://fcm.googleapis.com','exp':1000+12*3600,'sub':'mailto:owner@example.com'})   # no path: the service only
  raw=_wp.wp_unb64(sig); pub=ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(),_wp.wp_unb64(public))
  pub.verify(encode_dss_signature(int.from_bytes(raw[:32],'big'),int.from_bytes(raw[32:],'big')),f'{head}.{t.split(".")[1]}'.encode(),ec.ECDSA(hashes.SHA256()))

class NotifyStoreTests(unittest.TestCase):
 """Each test starts with alerts off and no destinations, and leaves them that way, so no other test's work sends anything."""
 def setUp(self):
  self.reset(); self.sent=[]; self.status=lambda url: 204
  def post(url,data,headers): self.sent.append((url,data,headers)); return self.status(url)
  patch=unittest.mock.patch.object(_ns,'_nt_post',post); patch.start(); self.addCleanup(patch.stop); self.addCleanup(self.reset)
 def reset(self):
  _ns.notify_flush(5)
  store.notify_configure(enabled=False,contact='')
  with store.connect() as c: c.execute('DELETE FROM notify_targets')
  _ns._NT_SENT.clear(); _ne._NT_ASKED.clear(); _nt._nt_forget()
 def flush(self): self.assertTrue(_ns.notify_flush(5))
 def hooks(self): return [(url,json.loads(data)) for url,data,_ in self.sent]

 def test_a_new_hub_has_alerts_off_its_own_key_and_sends_nothing(self):
  code=('import json,store; from hubstore.notify import NT_EVENTS; s=store.notify_settings();'
        'print(json.dumps([s["enabled"],s["targets"],[store.notify_wanted(e) for e in NT_EVENTS],store.notify_event("handoffs","x"),s["push_key"]]))')
  with tempfile.TemporaryDirectory() as d:
   env=dict(os.environ,AI_DATA=d,WEB_TOKEN_FILE=str(Path(d)/'web-token'),AI_BACKGROUND='0')
   if store.PG: env['AI_DB_URL']=new_hub_database()   # a new hub on PostgreSQL is a new database, not a new folder
   out=subprocess.run([sys.executable,'-c',code],cwd=ROOT,env=env,capture_output=True,text=True,timeout=120)
  self.assertEqual(out.returncode,0,out.stderr)
  enabled,targets,wanted,queued,key=json.loads(out.stdout.strip().splitlines()[-1])
  self.assertEqual((enabled,targets,wanted,queued),(False,[],[False]*len(_nt.NT_EVENTS),False))
  self.assertNotEqual(key,store.notify_settings()['push_key'])   # every hub makes its own sender key: no copy shares one
  self.assertEqual(len(_wp.wp_unb64(key)),65)

 def test_only_push_services_and_discord_or_slack_webhooks_are_accepted(self):
  for host in ('fcm.googleapis.com','updates.push.services.mozilla.com','wns2-bl2p.notify.windows.com','web.push.apple.com'):
   sub,_,_=subscription(host); self.assertEqual(store.notify_push_add(sub)['where'],host)
  sub,_,_=subscription()
  for endpoint in ('http://fcm.googleapis.com/fcm/send/x','https://evil.example/fcm/send/x','https://fcm.googleapis.com.evil.example/x','https://user:pw@fcm.googleapis.com/x',
                   'https://fcm.googleapis.com:8443/x','https://evilfcm.googleapis.com.example/x','https://fcm.googleapis.com/a b',''):
   with self.subTest(endpoint=endpoint), self.assertRaises(ValueError): store.notify_push_add(dict(sub,endpoint=endpoint))
  for keys in ({},{'p256dh':sub['keys']['p256dh']},{'p256dh':sub['keys']['p256dh'][:40],'auth':sub['keys']['auth']},{'p256dh':sub['keys']['p256dh'],'auth':'QUJD'}):
   with self.subTest(keys=keys), self.assertRaisesRegex(ValueError,'keys are wrong'): store.notify_push_add(dict(sub,keys=keys))
  self.assertEqual(store.notify_webhook_add('discord',DISCORD)['where'],'discord.com/…abcd')
  self.assertEqual(store.notify_webhook_add('slack',SLACK,name='Ops')['name'],'Ops')
  for kind,url in (('discord','https://discord.com/channels/1/2'),('discord','https://evil.example/api/webhooks/1/x'),('discord','https://x.discord.com/api/webhooks/1/x'),
                   ('discord','http://discord.com/api/webhooks/1/x'),('slack','https://hooks.slack.com.evil.example/services/x'),('slack',DISCORD),('teams',SLACK)):
   with self.subTest(url=url), self.assertRaises(ValueError): store.notify_webhook_add(kind,url)
  with self.assertRaisesRegex(ValueError,'Unknown event'): store.notify_webhook_add('slack',SLACK,events=['everything'])
  view=json.dumps(store.notify_settings())
  self.assertNotIn('SeCrEt',view); self.assertNotIn('sEcReT',view)   # a webhook address works like a password: never shown again

 def test_alerts_go_only_to_the_places_that_chose_them_and_only_while_on(self):
  deploys=store.notify_webhook_add('discord',DISCORD,events=['deploys'])['id']; store.notify_webhook_add('slack',SLACK)
  self.assertFalse(store.notify_event('deploys','Deploy failed: x')); self.flush(); self.assertEqual(self.sent,[])   # off: nothing at all
  store.notify_configure(enabled=True)
  self.assertTrue(store.notify_event('handoffs','Handoff done: Site')); self.flush()
  self.assertEqual([u for u,_ in self.hooks()],[SLACK])
  self.sent.clear(); store.notify_event('deploys','Deploy failed: Site','Revision 7 of Site did not go live.'); self.flush()
  self.assertEqual(sorted(u for u,_ in self.hooks()),sorted([DISCORD,SLACK]))
  store.notify_target_set(deploys,enabled=False); self.sent.clear(); store.notify_event('deploys','Deploy failed: Site'); self.flush()
  self.assertEqual([u for u,_ in self.hooks()],[SLACK])
  store.notify_configure(enabled=False); self.assertFalse(store.notify_event('handoffs','x'))
 def test_chat_messages_cannot_ping_anyone(self):
  store.notify_webhook_add('discord',DISCORD); store.notify_webhook_add('slack',SLACK); store.notify_configure(enabled=True)
  store.notify_event('asking','@everyone <!channel> is waiting','<@123> & co'); self.flush()
  bodies=dict(self.hooks())
  self.assertEqual(bodies[DISCORD]['allowed_mentions'],{'parse':[]}); self.assertEqual(bodies[DISCORD]['username'],store.hub_name())
  self.assertEqual(bodies[SLACK]['text'],'@everyone &lt;!channel&gt; is waiting\n&lt;@123&gt; &amp; co')
 def test_a_phone_gets_an_encrypted_alert_it_can_open(self):
  sub,key,auth=subscription(); store.notify_push_add(sub,name='Pixel',events=['asking'])
  store.notify_configure(enabled=True,contact='mailto:me@example.com')
  store.notify_event('asking','codex is waiting for you','codex on laptop is waiting for your answer.'); self.flush()
  [(url,data,headers)]=self.sent
  self.assertEqual(url,sub['endpoint'])
  self.assertEqual({k:headers[k] for k in ('Content-Encoding','TTL','Urgency')},{'Content-Encoding':'aes128gcm','TTL':str(_ns.NT_TTL),'Urgency':'high'})
  self.assertTrue(headers['Authorization'].startswith('vapid t=')); self.assertIn(store.notify_settings()['push_key'],headers['Authorization'])
  claims=json.loads(_wp.wp_unb64(headers['Authorization'][len('vapid t='):].split('.')[1])); self.assertEqual(claims['sub'],'mailto:me@example.com')
  self.assertEqual(open_push(data,key,auth),{'title':'codex is waiting for you','body':'codex on laptop is waiting for your answer.','event':'asking','tag':_ns._nt_tag({'event':'asking','title':'codex is waiting for you'}),'open':'#connections'})
 def pushes(self,key,auth):
  self.flush(); out=[(open_push(data,key,auth),headers['Urgency']) for url,data,headers in self.sent if url not in (SLACK,DISCORD)]; self.sent.clear(); return out
 def test_presets_choose_a_phones_alerts(self):   # hub 1.109.0
  s=store.notify_settings(); presets={p['id']:p for p in s['presets']}
  self.assertEqual(list(presets),['needs_me','problems','everything','security'])
  for p in presets.values():
   self.assertTrue(set(p['events'])<=set(_nt.NT_EVENTS),p['id']); self.assertFalse(set(p['events'])&set(_nt.NT_OPT_IN),p['id'])
  self.assertEqual(presets['needs_me']['events'],['asking','approvals','removal_asked','admins','board','person_tasks'])
  self.assertIn('board_done',presets['everything']['events']); self.assertNotIn('board_done',presets['needs_me']['events'])
  sub,key,auth=subscription(); t=store.notify_push_add(sub,name='Pixel')['id']; store.notify_configure(enabled=True)
  self.assertEqual(store.notify_target_set(t,events=presets['needs_me']['events'])['events'],presets['needs_me']['events'])
  store.notify_event('board_done','An item on the board is done','Site'); store.notify_event('board','A board task needs you','Site: a question')
  [(got,urgency)]=self.pushes(key,auth); self.assertEqual((got['title'],urgency),('A board task needs you','high'))
  person=_nt._nt_presets(person=True); self.assertTrue(person)
  for p in person: self.assertTrue(set(p['events'])<=set(_nt.NT_PERSON_EVENTS),p['id'])
 def test_a_tapped_phone_alert_opens_its_page_and_alike_alerts_replace_each_other(self):   # hub 1.109.0
  sub,key,auth=subscription(); store.notify_push_add(sub,events=['board','board_done','deploys','handoffs']); store.notify_configure(enabled=True)
  p=store.create_project('Tap site '+tag())['id']; home=store.tokens_create('Tap-'+tag())['id']
  store.notify_event('board','A board task needs you','Site: one'); store.notify_event('board','A board task needs you','Site: two')
  store.notify_event('board_done','An item on the board is done','Site')
  with store.connect() as c: store.alert_deploy_failed(c,p,home,4)
  store.notify_event('handoffs','Handoff done: Site'); store.notify_event('handoffs','x',open='#../evil'); store.notify_event('handoffs','y',open='https://evil.example/')
  got=self.pushes(key,auth)
  (a,ua),(b,ub),(d,ud),(f,uf),(h,_),(x,_),(y,_)=got
  self.assertEqual((a['open'],b['open'],d['open'],f['open']),('#board','#board','#board','#project/'+p))
  self.assertEqual(a['tag'],b['tag']); self.assertNotEqual(a['tag'],d['tag'])   # the same ask twice shows once; a done item apart
  self.assertRegex(a['tag'],r'^board:[0-9a-f]{12}$')
  self.assertEqual((ua,ud,uf),('high','normal','normal'))
  for m in (h,x,y): self.assertEqual(m['open'],'#connections/tasks')   # its event's page (1.262.0), and never an address or a way out of the portal
 def test_quiet_hours_on_a_phone_travel_with_its_alerts(self):   # hub 1.109.0
  sub,key,auth=subscription(); t=store.notify_push_add(sub,events=['handoffs'])['id']; hook=store.notify_webhook_add('slack',SLACK)['id']; store.notify_configure(enabled=True)
  self.assertEqual(store.notify_target_set(t,quiet='22:00 - 07:30')['quiet'],'22:00-07:30')
  for bad in ('22:00','25:00-07:00','22:00-22:00','10pm-7am',3):
   with self.subTest(bad=bad), self.assertRaises(ValueError): store.notify_target_set(t,quiet=bad)
  with self.assertRaisesRegex(ValueError,'phone or computer'): store.notify_target_set(hook,quiet='22:00-07:00')
  store.notify_event('handoffs','Handoff done: Site'); store.alert_admins('Admin role granted','x')
  (m,_),(adm,_)=self.pushes(key,auth)
  self.assertEqual(m['quiet'],'22:00-07:30'); self.assertNotIn('loud',m); self.assertIs(adm['loud'],True)   # an admin alert still sounds
  self.assertEqual(store.notify_target_set(t,quiet='')['quiet'],''); store.notify_event('handoffs','Handoff done: Site')
  [(m,_)]=self.pushes(key,auth); self.assertNotIn('quiet',m)
 def test_places_with_board_alerts_keep_getting_items_done(self):   # hub 1.109.0
  sub,_,_=subscription(); old=store.notify_push_add(sub,events=['board'])['id']; other=store.notify_webhook_add('slack',SLACK,events=['deploys'])['id']
  with store.connect() as c: c.execute("DELETE FROM meta WHERE key='notify_board_done'")
  with store.connect() as c: _nt._nt_board_done(c)
  with store.connect() as c: _nt._nt_board_done(c)   # once only
  ids={t['id']:t['events'] for t in store.notify_settings()['targets']}
  self.assertEqual((ids[old],ids[other]),(['board','board_done'],['deploys']))
 def test_a_gone_phone_is_removed_and_a_failing_place_is_paused(self):
  sub,_,_=subscription(); phone=store.notify_push_add(sub)['id']; hook=store.notify_webhook_add('discord',DISCORD)['id']; store.notify_configure(enabled=True)
  self.status=lambda url: 410 if url==sub['endpoint'] else 404
  store.notify_event('alerts','Hub alert','Disk space is low'); self.flush()
  ids={t['id']:t for t in store.notify_settings()['targets']}
  self.assertNotIn(phone,ids); self.assertEqual((ids[hook]['failures'],ids[hook]['last_error'],ids[hook]['enabled']),(1,'HTTP 404',True))   # a webhook 404 is a failure, not a removal
  for n in range(1,_ns.NT_FAIL_LIMIT): store.notify_retry(time.time()+n*3600)   # 1.238.0: the same alert goes again after growing waits (notify_retry_cases.py)
  self.flush(); t=store.notify_settings()['targets'][0]; self.assertEqual((t['failures'],t['enabled']),(_ns.NT_FAIL_LIMIT,False))
  self.assertFalse(store.notify_wanted('alerts'))   # nothing on wants it now
  self.status=lambda url: 204; t=store.notify_target_set(hook,enabled=True); self.assertEqual((t['failures'],t['last_error'],t['enabled']),(0,'',True))
 def test_one_place_gets_a_limited_number_in_a_while(self):
  store.notify_webhook_add('slack',SLACK); store.notify_configure(enabled=True)
  with unittest.mock.patch.object(_ns,'NT_RATE',2):
   for i in range(4): store.notify_event('handoffs',f'Handoff done: {i}')
   self.flush()
  self.assertEqual(len(self.sent),2)
 def test_a_test_alert_goes_even_while_off_and_names_the_hub(self):
  hook=store.notify_webhook_add('discord',DISCORD)['id']
  [r]=store.notify_test(hook)['results']; self.assertEqual((r['id'],r['ok']),(hook,True))
  self.assertEqual(self.hooks()[0][1]['content'].split('\n')[0],store.hub_name()+' test alert')
  self.status=lambda url: 500; self.assertEqual(store.notify_test()['results'][0]['error'],'HTTP 500')
  with self.assertRaisesRegex(ValueError,'No such alert destination'): store.notify_test('nt_missing')
 def test_titles_and_lines_are_short_and_keys_are_hidden(self):
  store.notify_webhook_add('slack',SLACK); store.notify_configure(enabled=True)
  store.notify_event('alerts','x'*500,'token aih_'+'A'*30+' '+'y'*1000); self.flush()
  title,body=self.hooks()[0][1]['text'].split('\n')
  self.assertLessEqual(len(title),_ns.NT_TITLE_MAX); self.assertLessEqual(len(body),_ns.NT_BODY_MAX); self.assertNotIn('aih_'+'A'*30,body)
 def test_settings_are_checked(self):
  for kw in ({'enabled':'yes'},{'contact':'me@example.com'},{'contact':'http://example.com'},{'contact':7}):
   with self.subTest(kw=kw), self.assertRaises(ValueError): store.notify_configure(**kw)
  self.assertEqual(store.notify_configure(contact='https://example.com/contact')['contact'],'https://example.com/contact')
  for op in (lambda: store.notify_target_set('nt_missing',name='x'),lambda: store.notify_target_remove('nt_missing')):
   with self.assertRaisesRegex(ValueError,'No such alert destination'): op()
  hook=store.notify_webhook_add('slack',SLACK)['id']; again=store.notify_webhook_add('slack',SLACK,name='Renamed',events=['asking'])
  self.assertEqual((again['id'],again['name'],again['events']),(hook,'Renamed',['asking']))   # the same address again updates it
  self.assertEqual(store.notify_target_remove(hook),{'removed':hook}); self.assertEqual(store.notify_settings()['targets'],[])
  with unittest.mock.patch.object(_nt,'NT_MAX',1):
   store.notify_webhook_add('slack',SLACK)
   with self.assertRaisesRegex(ValueError,'At most 1'): store.notify_webhook_add('discord',DISCORD)

 # ---- the events: what each says, and that it never carries a prompt, a reply or a note ----
 def on(self,events=None): store.notify_webhook_add('slack',SLACK,events=events); store.notify_configure(enabled=True)
 def texts(self): self.flush(); return [b['text'] for _,b in self.hooks()]
 def test_a_finished_handoff_says_which_project_and_computer_and_not_its_note(self):
  self.on(['handoffs']); t=tag(); p=store.create_project('Alert site '+t)['id']; save(p,{'a.txt':'x'},'first')
  a,b=(store.tokens_create(f'Alert-{w}-{t}')['id'] for w in 'ab')
  h=store.handoff_create(a,p,b,note='PRIVATE NOTE '+t)['id']
  store.handoff_report(b,h,'opened'); self.assertEqual(self.texts(),[])   # only done and failed are news
  store.handoff_report(b,h,'done')
  [text]=self.texts(); self.assertIn('Handoff done: Alert site '+t,text); self.assertIn(f'Alert-b-{t}',text); self.assertNotIn('PRIVATE NOTE',text)
 def test_an_answered_quick_task_never_carries_the_prompt_or_the_answer(self):
  self.on(['handoffs']); t=tag(); key=store.tokens_create('Answerer-'+t)['id']
  h=store.prompt_handoff_create('web','SECRET PROMPT '+t,key,'')['id']
  store.prompt_handoff_claim(key,h); store.prompt_handoff_reply(key,h,'SECRET ANSWER '+t)
  [text]=self.texts(); self.assertTrue(text.startswith('Quick task answered'),text); self.assertIn('Answerer-'+t,text)
  self.assertNotIn('SECRET',text)
 def test_an_agent_waiting_for_you_alerts_once(self):
  self.on(['asking']); t=tag(); key=store.tokens_create('Laptop-'+t)['id']
  store.agent_status_report(key,'codex','working',session='s1',task='PRIVATE TASK')
  store.agent_status_report(key,'codex','asking',session='s1',folder='site',task='PRIVATE QUESTION')
  store.agent_status_report(key,'codex','asking',session='s1',task='still asking')   # still the same wait: no second alert
  [text]=self.texts(); self.assertIn('codex is waiting for you',text); self.assertIn('Laptop-'+t,text); self.assertNotIn('PRIVATE',text)
 def test_a_failed_deploy_and_a_hub_alert(self):
  self.on(['deploys','alerts']); t=tag(); p=store.create_project('Deploy site '+t)['id']; key=store.tokens_create('Home-'+t)['id']
  with store.connect() as c: store.alert_deploy_failed(c,p,key,12)
  store.alert_hub('Disk space is low'); store.alert_hub('Resolved: Disk space is low')
  texts=self.texts(); self.assertEqual(len(texts),3)
  self.assertTrue(texts[0].startswith('Deploy failed: Deploy site '+t)); self.assertIn('Revision 12',texts[0]); self.assertIn('Home-'+t,texts[0])
  self.assertTrue(texts[0].endswith(f'\n<https://hub.test/ai/#project/{p}|Open it>'))   # 1.262.0: at the thing itself
  self.assertEqual(texts[1:],['Hub alert\nDisk space is low','Hub alert cleared\nDisk space is low'])
 def test_the_hooks_are_in_the_code_that_sees_each_event(self):
  import inspect
  from hubstore import agent_status, deploys, handoffs, prompt_handoffs
  from hubweb import maintenance
  for module,call in ((handoffs,'alert_handoff('),(prompt_handoffs,'alert_prompt_handoff('),(agent_status,'alert_asking('),(deploys,'alert_deploy_failed('),(maintenance,'store.alert_hub(')):
   self.assertIn(call,inspect.getsource(module),module.__name__)

class NotifyServerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app,follow_redirects=False,raise_server_exceptions=False)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}
 def tearDown(self):
  with store.connect() as c: c.execute('DELETE FROM notify_targets')
  store.notify_configure(enabled=False,contact=''); store.hub_identity_set(name='')
 def rpc(self,headers,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=headers)
 def test_only_the_owner_sets_alerts_and_adding_a_place_needs_a_fresh_sign_in(self):
  from hubweb import operations, portal_login
  for op in OPS: self.assertIn(op,operations.ADMIN)
  self.assertIn('notify_settings',operations.UNAUDITED); self.assertNotIn('notify_webhook_add',operations.UNAUDITED)
  self.assertTrue({'notify_push_add','notify_webhook_add'}<=portal_login.STEPUP)
  made=store.tokens_create('NotifyServer-'+tag()); dev={'Authorization':'Bearer '+made['token'],'X-AI-Request':'1'}
  for op in OPS: self.assertEqual(self.rpc(dev,op).json()['error'],'Unknown operation',op)
  r=self.rpc(self.web,'notify_webhook_add',kind='discord',url=DISCORD); self.assertEqual(r.status_code,200,r.text)
  self.assertEqual(self.rpc(self.web,'notify_webhook_add',kind='discord',url='https://evil.example/api/webhooks/1/x').status_code,400)
  self.assertNotIn('SeCrEt',self.rpc(self.web,'audit_list').text); self.assertNotIn('SeCrEt',self.rpc(self.web,'notify_settings').text)
 def test_the_service_worker_and_the_app_manifest(self):
  r=self.http.get('/sw.js',headers=self.web)
  self.assertEqual(r.status_code,200); self.assertIn('javascript',r.headers['content-type']); self.assertEqual(r.headers['cache-control'],'no-cache')
  self.assertIn("addEventListener('push'",r.text); self.assertEqual((r.text.count("'fetch'"),r.text.count('respondWith')),(1,1))   # 1.292.0: it answers one POST, what is shared to the app (hub_tests/quick_notes_cases.py), and keeps no page
  self.assertIn(self.http.get('/sw.js').status_code,(401,403))
  store.hub_identity_set(name='Cairn lab')
  r=self.http.get('/manifest.webmanifest',headers=self.web); m=r.json()
  self.assertEqual(r.headers['content-type'],'application/manifest+json'); self.assertEqual((m['name'],m['start_url'],m['scope'],m['display']),('Cairn lab','./','./','standalone'))
  for icon in m['icons']:
   got=self.http.get('/'+icon['src'],headers=self.web); size=int(icon['sizes'].split('x')[0])
   self.assertEqual((got.status_code,got.headers['content-type']),(200,'image/png'),icon['src'])
   self.assertEqual(got.content[:8],b'\x89PNG\r\n\x1a\n'); self.assertEqual(struct.unpack('>II',got.content[16:24]),(size,size),icon['src'])
   corner=zlib.decompress(got.content[41:-16])[4]   # the top-left pixel's alpha: see-through outside the rounded square, green to the edge on the maskable one
   self.assertEqual(corner,255 if icon['purpose']=='maskable' else 0,icon['src'])
  self.assertIn('maskable',[i['purpose'] for i in m['icons']])
  self.assertEqual(self.http.get('/app-icon/other.png',headers=self.web).status_code,404)
  badge=self.http.get('/app-icon/badge-96.png',headers=self.web)   # hub 1.109.0: the status bar badge, white on clear, not in the manifest
  self.assertEqual((badge.status_code,struct.unpack('>II',badge.content[16:24])),(200,(96,96))); self.assertNotIn('badge-96.png',r.text)
  sw=self.http.get('/sw.js',headers=self.web).text
  for part in ('app-icon/badge-96.png','renotify','silent=true','quietNow(','{route:open}'): self.assertIn(part,sw)
  self.assertIn(self.http.get('/app-icon/icon-192.png').status_code,(401,403))   # behind the portal's sign-in like every portal page
 def test_the_portal_pages_offer_the_alerts_page_and_the_app(self):
  for page in ('static/index.html',):   # /classic is made from it (hubweb/portal_look.classic_page)
   text=(ROOT/page).read_text(encoding='utf-8')
   self.assertIn('<link rel="manifest" href="manifest.webmanifest" crossorigin="use-credentials">',text,page)
   self.assertIn('id="alerts-link" class="button ghost sm" href="static/alerts.html"',text,page)
  self.assertIn("'signin-link','alerts-link'",(ROOT/'static/app.js').read_text(encoding='utf-8'))
  page=(ROOT/'static/alerts.html').read_text(encoding='utf-8')
  self.assertNotRegex(page,r'<script(?![^>]*\bsrc=)'); self.assertNotIn(' style=',page); self.assertNotRegex(page,r'\son[a-z]+=')   # the portal's strict CSP
  self.assertIn('href="../manifest.webmanifest"',page)
  js=(ROOT/'static/alerts.js').read_text(encoding='utf-8'); self.assertNotIn('innerHTML',js); self.assertIn("api('hub_identity')",js)
