"""Hub 1.49.0: alerts on security events, a Microsoft Teams format, and people's own alerts on a multi-user hub (hubstore/notify.py,
notify_send.py, notify_events.py, notify_people.py, key_networks.py; the me_alert_* calls in hubweb/sso_ops.py; static/js/me-alerts.js).
Nothing here reaches a real service: as in notify_cases, the one function that posts (notify_send._nt_post) is replaced and read."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import inspect, subprocess
import store
from hubstore import key_networks as kn, notify as _nt, notify_events as _ne, notify_send as _ns
from hubstore.policy import Forbidden
from hub_tests.notify_cases import DISCORD, SLACK, open_push, subscription
from hub_tests.teamwork_users_cases import single
from hub_tests.sso_cases import SSOBase
from hubweb import sso_ops
__all__=['TeamsAlertTests','SecurityAlertTests','KeyNetworkTests','PersonAlertTests','PersonAlertServerTests']
ROOT=Path(__file__).resolve().parents[1]
TEAMS='https://prod-27.westus.logic.azure.com:443/workflows/0a1b2c3d4e/triggers/manual/paths/invoke?api-version=2016-06-01&sp=%2Ftriggers%2Fmanual%2Frun&sv=1.0&sig=TeAmSsEcReT1234'
TEAMS_PP=('https://default0123abcd.45.environment.api.powerplatform.com:443/powerautomate/automations/direct/workflows/abc123/triggers/manual/paths/invoke'
          '?api-version=1&sp=%2Ftriggers%2Fmanual%2Frun&sv=1.0&sig=PpSeCrEt9876')

class AlertBase(unittest.TestCase):
 """Alerts off, no destinations and the default people setting before and after each test; every post is kept in self.sent."""
 def setUp(self):
  self.reset(); self.sent=[]; self.status=lambda url: 204; self.t=tag()
  def post(url,data,headers): self.sent.append((url,data,headers)); return self.status(url)
  patch=unittest.mock.patch.object(_ns,'_nt_post',post); patch.start(); self.addCleanup(patch.stop); self.addCleanup(self.reset)
 def reset(self):
  _ns.notify_flush(5)
  store.notify_configure(enabled=False,contact='',people='push')
  with store.connect() as c: c.execute('DELETE FROM notify_targets'); c.execute('DELETE FROM notify_person_targets')
  _ns._NT_SENT.clear(); _ne._NT_ASKED.clear(); _nt._nt_forget(); kn.key_networks_forget()
 def flush(self): self.assertTrue(_ns.notify_flush(5))
 def on(self,events=None): store.notify_webhook_add('slack',SLACK,events=events); store.notify_configure(enabled=True)
 def texts(self,url=SLACK):
  self.flush(); return [json.loads(d)['text'] for u,d,_ in self.sent if u==url]

class TeamsAlertTests(AlertBase):
 def test_a_teams_workflow_address_is_accepted_and_the_old_connectors_are_not(self):
  self.assertEqual(store.notify_webhook_add('teams',TEAMS)['where'],'prod-27.westus.logic.azure.com/…1234')
  t=store.notify_webhook_add('teams',TEAMS_PP,name='Ops channel'); self.assertEqual((t['kind'],t['name']),('teams','Ops channel'))
  for kind,url in (('teams','https://contoso.webhook.office.com/webhookb2/abc/IncomingWebhook/def/ghi'),('teams','https://outlook.office.com/webhook/abc'),
                   ('teams','https://prod-27.westus.logic.azure.com.evil.example/workflows/x'),('teams','https://evillogic.azure.com/workflows/x'),
                   ('teams','http://prod-27.westus.logic.azure.com/workflows/x'),('teams','https://prod-27.westus.logic.azure.com/other/x'),
                   ('teams','https://prod-27.westus.logic.azure.com:8443/workflows/x'),('teams','https://user@prod-27.westus.logic.azure.com/workflows/x'),
                   ('teams','https://evil.example/workflows/x'),('teams',SLACK),('slack',TEAMS),('discord',TEAMS),('teams','')):
   with self.subTest(kind=kind,url=url), self.assertRaises(ValueError): store.notify_webhook_add(kind,url)
  with self.assertRaisesRegex(ValueError,'discord, slack or teams'): store.notify_webhook_add('email','https://example.com/x')
  self.assertEqual(store.notify_settings()['kinds'],{'discord':'Discord','slack':'Slack','teams':'Teams'})
  view=json.dumps(store.notify_settings()); self.assertNotIn('TeAmSsEcReT',view); self.assertNotIn('PpSeCrEt',view)   # it works like a password
 def test_teams_gets_an_adaptive_card_that_links_and_pings_nothing(self):
  store.notify_webhook_add('teams',TEAMS); store.hub_identity_set(name='Lab hub '+self.t); self.addCleanup(store.hub_identity_set,name='')
  store.notify_configure(enabled=True)
  store.notify_event('asking','@everyone [open me](https://evil.example) is waiting','<at>Sam</at> on laptop'); self.flush()
  [(url,data,headers)]=self.sent; body=json.loads(data)
  self.assertEqual(url,TEAMS); self.assertEqual(headers['Content-Type'],'application/json')
  [card]=body['attachments']
  self.assertEqual((body['type'],card['contentType'],card['content']['type'],card['content']['version']),('message','application/vnd.microsoft.card.adaptive','AdaptiveCard','1.4'))
  title,line,sender=card['content']['body']
  self.assertEqual((title['text'],title['weight'],title['wrap']),('@everyone [open me] (https://evil.example) is waiting','Bolder',True))
  self.assertEqual(line['text'],'<at>Sam</at> on laptop'); self.assertEqual((sender['text'],sender['isSubtle']),('Lab hub '+self.t,True))
  self.assertNotIn('msteams',json.dumps(card))   # a Teams mention needs an msteams entity: with none, nobody is pinged
  self.assertNotIn('](',data.decode())
 def test_a_test_alert_reaches_teams(self):
  hook=store.notify_webhook_add('teams',TEAMS)['id']
  [r]=store.notify_test(hook)['results']; self.assertTrue(r['ok'])
  self.status=lambda url: 202; self.assertTrue(store.notify_test(hook)['results'][0]['ok'])   # a Workflows webhook answers 202 Accepted
  self.assertEqual(json.loads(self.sent[0][1])['attachments'][0]['content']['body'][0]['text'],store.hub_name()+' test alert')

class SecurityAlertTests(AlertBase):
 def tearDown(self): single()
 def test_the_security_events_are_on_for_new_places_and_marked(self):
  s=store.notify_settings(); marked={e['id'] for e in s['events'] if e.get('security')}
  self.assertEqual(marked,{'keys','networks','mode','people'}); self.assertEqual(marked,set(_nt.NT_SECURITY))
  self.assertLessEqual(set(_nt.NT_SECURITY),set(store.notify_webhook_add('slack',SLACK)['events']))
  self.assertLessEqual(set(_nt.NT_PERSON_EVENTS),set(_nt.NT_EVENTS)); self.assertFalse({'people','mode','alerts','admins','secrets'}&set(_nt.NT_PERSON_EVENTS))
 def test_a_new_key_a_new_computer_and_a_new_app_each_alert(self):
  self.on(['keys']); t=self.t; tail=' If you did not expect it, revoke it.'; pc=lambda k: tail+f'\n<https://hub.test/ai/#connections/computers/{k}|Open it>'   # 1.262.0: its Details
  made=store.tokens_create('Lab box '+t)['id']; store.alert_key_new(made,'computer')
  app=store.tokens_create('Connector: Claude '+t)['id']; store.alert_key_new(app,'app')
  store.alert_key_new('dk_missing','made')   # a key that is gone already: nothing
  self.assertEqual(self.texts(),[f'New key: Lab box {t}\nA key named Lab box {t} was made.'+pc(made),
   f'New computer: Lab box {t}\nLab box {t} signed in to the hub as one of your computers.'+pc(made),
   f'New key: Connector: Claude {t}\nA key named Connector: Claude {t} was made.'+pc(app),
   f'New app: Claude {t}\nThe app Claude {t} connected to the hub as you.'+pc(app)])
  store.hub_mode_set('multi'); sam=store.person_add('Sam keys '+t); self.sent.clear()
  store.tokens_create('Sam laptop '+t,sam['id'])
  [text]=self.texts(); self.assertEqual(text.split('\n<')[0],f'New key: Sam laptop {t}\nA key named Sam laptop {t} was made for Sam keys {t}. If you did not expect it, revoke it.')
 def test_the_key_hooks_are_where_keys_are_made(self):
  from hubstore import tokens
  from hubweb import device_signin, oauth_store
  for module,call in ((tokens,"alert_key_new(id,'made')"),(device_signin,"store.alert_key_new(key['device_id'],'computer')"),(oauth_store,"store.alert_key_new(token_id,'app')")):
   self.assertIn(call,inspect.getsource(module),module.__name__)
  from hubstore import sso, users
  self.assertIn('alert_person_new(',inspect.getsource(sso)); self.assertIn('alert_person_new(',inspect.getsource(users.person_add)); self.assertIn('alert_mode(',inspect.getsource(users.hub_mode_set))
 def test_a_person_added_and_the_mode_switch_alert(self):
  self.on(['people','mode']); t=self.t
  store.hub_mode_set('multi'); store.hub_mode_set('multi')   # the same mode again: no second alert
  pat=store.person_add('Pat '+t,'viewer'); store.tokens_create('Pat key '+t,pat['id'])
  store.hub_mode_set('single',confirm=True)
  texts=self.texts(); self.assertEqual(len(texts),3,texts)
  self.assertEqual(texts[0],'Hub switched to several people\nOther people can now be added and use their own keys, with their own roles and projects (Settings, People).')
  self.assertEqual(texts[1],f'Person added\nPat {t} was added as a viewer in Settings, People.')
  self.assertRegex(texts[2],r'^Hub switched to one person\nEvery key is the owner\'s again; \d+ keys? of other people stopped working\.$')
 def test_places_made_before_the_security_events_get_them_once(self):
  code=('import importlib,json,store; from hubstore import notify; from hubstore.db import connect\n'
        f'a=store.notify_webhook_add("slack",{SLACK!r},events=["handoffs"])["id"]; b=store.notify_webhook_add("discord",{DISCORD!r},events=["asking","mode"])["id"]\n'
        'with connect() as c: c.execute("DELETE FROM meta WHERE key=\'notify_security\'")\n'
        'importlib.reload(notify); ev=lambda: {t["id"]:t["events"] for t in store.notify_settings()["targets"]}; first=ev()\n'
        'store.notify_target_set(a,events=["handoffs"]); importlib.reload(notify)\n'
        'print(json.dumps([first[a],first[b],ev()[a]]))')
  with tempfile.TemporaryDirectory() as d:
   env=dict(os.environ,AI_DATA=d,WEB_TOKEN_FILE=str(Path(d)/'web-token'),AI_BACKGROUND='0')
   Path(d,'web-token').write_text('other-hub-secret')   # a hub always has one (server.py will not start without it); 1.99.0 seals alert addresses with it
   if store.PG: env['AI_DB_URL']=new_hub_database()   # a new hub on PostgreSQL is a new database, not a new folder
   out=subprocess.run([sys.executable,'-c',code],cwd=ROOT,env=env,capture_output=True,text=True,timeout=120)
  self.assertEqual(out.returncode,0,out.stderr)
  a,b,later=json.loads(out.stdout.strip().splitlines()[-1])
  self.assertEqual(a,['handoffs','keys','networks','mode','people']); self.assertEqual(b,['asking','mode','keys','networks','people'])
  self.assertEqual(later,['handoffs'])   # once: a place the owner later took them off stays that way

class KeyNetworkTests(AlertBase):
 def test_addresses_are_grouped_into_networks(self):
  of=kn.key_network_of
  self.assertEqual(of('203.0.113.7'),('203.0.113.0/24','the network 203.0.113.0/24'))
  self.assertEqual(of('203.0.113.200')[0],'203.0.113.0/24'); self.assertEqual(of('::ffff:203.0.113.9')[0],'203.0.113.0/24')
  self.assertEqual(of('2001:db8:1234:5678::1'),('2001:db8:1234::/48','the network 2001:db8:1234::/48'))
  for local in ('10.1.2.3','172.20.0.5','192.168.1.5','100.100.1.1','127.0.0.1','169.254.3.4','::1','fe80::1%eth0','fd12:3456::5'):
   self.assertEqual(of(local),('local','the local network'),local)
  self.assertEqual(of('160.79.104.10'),('service:anthropic','Anthropic\'s servers (Claude connectors)'))
  self.assertEqual(of('153.61.215.1')[0],'service:anthropic')
  self.assertEqual(of('104.16.1.1','198.51.100.20')[0],'198.51.100.0/24')   # through Cloudflare: the caller's own address
  self.assertEqual(of('104.16.1.1'),('cloudflare','Cloudflare')); self.assertEqual(of('2606:4700::1','not an address'),('cloudflare','Cloudflare'))
  self.assertEqual(of('198.51.100.20','10.0.0.1')[0],'198.51.100.0/24')   # anyone can send the header: only Cloudflare's own addresses are believed
  for none in ('testclient','',None,'1.2.3','::g'): self.assertEqual(of(none),('',''),none)
 def test_a_keys_first_network_is_learned_quietly_and_a_new_one_alerts_once(self):
  self.on(['networks']); key=store.tokens_create('Roaming laptop '+self.t)['id']; seen=kn.key_network_seen
  self.assertEqual(seen(key,'198.51.100.0/24','the network 198.51.100.0/24','198.51.100.7'),'first')
  self.assertEqual(seen(key,'198.51.100.0/24','the network 198.51.100.0/24','198.51.100.9'),'known')
  self.assertTrue(kn.key_network_known(key,'198.51.100.0/24')); self.assertFalse(kn.key_network_known(key,'203.0.113.0/24'))
  self.assertEqual(self.texts(),[])
  self.assertEqual(seen(key,'203.0.113.0/24','the network 203.0.113.0/24','203.0.113.7'),'new')
  self.assertEqual(seen(key,'203.0.113.0/24','the network 203.0.113.0/24','203.0.113.8'),'known')
  [text]=self.texts(); self.assertIn('#connections/computers/',text)   # 1.262.0: a link to that computer
  self.assertEqual([text.split('\n<')[0]],[f'Key used from a new network\nRoaming laptop {self.t} was used from the network 203.0.113.0/24 for the first time. If that was not expected, revoke the key and check the audit trail.'])
  [e]=[e for e in store.audit_trail_list(op='key_new_network',limit=20)['entries'] if e['key']==key]
  self.assertEqual((e['kind'],e['outcome'],e['target'],e['address'],e['detail']),('sign-in','ok','the network 203.0.113.0/24','203.0.113.7',{'network':'203.0.113.0/24'}))
  for who in ('web','',None,'dk_missing'): self.assertEqual(seen(who,'192.0.2.0/24','x'),'known')   # the portal, nobody, a key that is gone
  with store.connect() as c: self.assertIsNone(c.execute("SELECT 1 FROM key_networks WHERE key IN ('web','','dk_missing')").fetchone())
  self.assertEqual(seen(key,'','x'),'known')
 def test_old_networks_are_forgotten_and_a_key_keeps_a_limited_number(self):
  key=store.tokens_create('Busy laptop '+self.t)['id']
  with unittest.mock.patch.object(kn,'KN_PER_KEY',2):
   for n in (1,2,3): kn.key_network_seen(key,f'198.51.{n}.0/24','x')
  def nets():
   with store.connect() as c: return sorted(r[0] for r in c.execute('SELECT net FROM key_networks WHERE key=?',(key,)))
  self.assertEqual(nets(),['198.51.2.0/24','198.51.3.0/24'])
  with store.connect() as c: c.execute('UPDATE key_networks SET last=last-? WHERE key=? AND net=?',(kn.KN_KEEP+60,key,'198.51.2.0/24'))
  self.assertEqual(kn.key_network_seen(key,'198.51.4.0/24','x'),'new')
  self.assertEqual(nets(),['198.51.3.0/24','198.51.4.0/24'])   # unused for half a year: forgotten
  store.tokens_revoke(key); other=store.tokens_create('Other '+self.t)['id']; kn.key_network_seen(other,'198.51.5.0/24','x')
  self.assertEqual(nets(),[])   # a revoked key's networks go with it
 def test_the_guard_checks_a_key_and_network_once_an_hour(self):
  from starlette.testclient import TestClient
  import server
  http=TestClient(server.app,follow_redirects=False,raise_server_exceptions=False)
  self.on(['networks']); made=store.tokens_create('Travel laptop '+self.t)
  call=lambda ip=None,**h: http.post('/api/rpc',json={'op':'list_projects','args':{}},headers={'Authorization':'Bearer '+made['token'],'X-AI-Request':'1',**({'X-Real-IP':ip} if ip else {}),**h})
  with unittest.mock.patch.object(store,'key_network_seen',wraps=store.key_network_seen) as seen:
   call(); self.assertEqual(seen.call_count,0)   # the test client's address is no network
   call('198.51.100.7'); call('198.51.100.8'); self.assertEqual(seen.call_count,1)   # the same network within the hour: no database work
   call('203.0.113.9'); self.assertEqual(seen.call_count,2)
   call('104.16.1.1',**{'CF-Connecting-IP':'192.0.2.44'}); self.assertEqual(seen.call_count,3)
   http.post('/api/rpc',json={'op':'notify_settings','args':{}},headers={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test','X-Real-IP':'192.0.2.99'})
   self.assertEqual(seen.call_count,3)   # the portal is no key
  texts=self.texts(); self.assertEqual(len(texts),2)
  self.assertIn('from the network 203.0.113.0/24',texts[0]); self.assertIn('from the network 192.0.2.0/24',texts[1])

class PersonAlertTests(AlertBase):
 """A multi-user hub with Sam (member), Mia (maintainer) and Vic (viewer) in one project, each with a key and a phone of their own."""
 def setUp(self):
  self.addCleanup(single); super().setUp(); t=self.t
  store.hub_mode_set('multi')
  self.p=store.create_project('People alerts '+t)['id']; save(self.p,{'a.txt':'a\n'})
  self.people={}; self.keys={}; self.phones={}
  for who,role in (('sam','member'),('mia','maintainer'),('vic','viewer')):
   u=store.person_add(f'{who.title()} {t}',role); self.people[who]=u['id']; self.keys[who]=store.tokens_create(f'{who} laptop {t}',u['id'])['id']
   store.project_member_set(self.p,u['id'],'viewer' if who=='vic' else role)
  self.home=store.tokens_create('Home box '+t)['id']
 def phone(self,who,events=None):
  sub,key,auth=subscription(); tid=store.notify_mine_push_add(self.keys[who],sub,name=who+' phone',events=events)['id']
  self.phones[who]=(sub['endpoint'],key,auth); return tid
 def all_phones(self):
  for who in ('sam','mia','vic'): self.phone(who)
 def got(self):
  """{who: [titles]} for the people's phones, and the owner's Slack texts."""
  self.flush(); out={}
  for url,data,_ in self.sent:
   for who,(endpoint,key,auth) in self.phones.items():
    if url==endpoint: out.setdefault(who,[]).append(open_push(data,key,auth)['title'])
  return out,[json.loads(d)['text'].split('\n')[0] for u,d,_ in self.sent if u==SLACK]

 def test_people_may_have_their_own_alerts_only_on_a_multi_user_hub_as_the_owner_allows(self):
  mine=store.notify_mine(self.keys['sam'])
  self.assertEqual((mine['allowed'],mine['enabled'],mine['chat'],mine['kinds'],mine['targets']),(True,False,False,{},[]))
  self.assertIn('alerts are off for now',mine['why']); self.assertEqual([e['id'] for e in mine['events']],list(_nt.NT_PERSON_EVENTS))
  self.assertEqual(mine['push_key'],store.notify_settings()['push_key'])
  for key in (self.home,'web','',None):
   with self.subTest(key=key), self.assertRaisesRegex(Forbidden,'people signed in on their own page'): store.notify_mine(key)
  tid=self.phone('sam'); self.assertTrue(tid.startswith('np_'))
  self.assertEqual(store.notify_mine(self.keys['sam'])['targets'][0]['events'],[e for e in _nt.NT_PERSON_EVENTS if e not in _nt.NT_OPT_IN])
  self.assertEqual(store.notify_mine(self.keys['mia'])['targets'],[])   # only their own
  with self.assertRaisesRegex(Forbidden,'phones and computers only'): store.notify_mine_webhook_add(self.keys['sam'],'teams',TEAMS)
  with self.assertRaisesRegex(ValueError,'Unknown event'): store.notify_mine_push_add(self.keys['sam'],subscription()[0],events=['alerts'])   # never the hub's own
  store.notify_configure(people='all'); mine=store.notify_mine(self.keys['sam']); self.assertEqual((mine['chat'],mine['kinds']['teams']),(True,'Teams'))
  hook=store.notify_mine_webhook_add(self.keys['sam'],'teams',TEAMS,events=['deploys']); self.assertEqual((hook['kind'],hook['events'],hook['user']),('teams',['deploys'],self.people['sam']))
  with self.assertRaises(ValueError): store.notify_mine_webhook_add(self.keys['sam'],'teams','https://contoso.webhook.office.com/webhookb2/x')
  store.notify_configure(people='off'); mine=store.notify_mine(self.keys['sam'])
  self.assertEqual(mine['allowed'],False); self.assertIn('turned off people',mine['why']); self.assertEqual(len(mine['targets']),2)   # kept for when it is on again
  with self.assertRaisesRegex(Forbidden,'turned off people'): store.notify_mine_push_add(self.keys['sam'],subscription()[0])
  with self.assertRaisesRegex(ValueError,'off, push or all'): store.notify_configure(people='everyone')
  store.notify_configure(people='push'); store.person_set(self.people['sam'],disabled=True)
  with self.assertRaisesRegex(Forbidden,'turned off on this hub'): store.notify_mine(self.keys['sam'])
  store.person_set(self.people['sam'],disabled=False)
  s=store.notify_settings(); self.assertEqual((s['people'],s['mode'],s['people_targets']),('push','multi',{'count':2,'people':1}))
  self.assertNotIn('TeAmSsEcReT',json.dumps(s)+json.dumps(store.notify_mine(self.keys['sam'])))
  store.hub_mode_set('single',confirm=True); mine=store.notify_mine(self.keys['sam'])
  self.assertEqual(mine['allowed'],False); self.assertIn('several people',mine['why'])
  with self.assertRaisesRegex(Forbidden,'several people'): store.notify_mine_push_add(self.keys['sam'],subscription()[0])
 def test_people_pick_a_preset_and_quiet_hours_for_their_own_phones(self):   # hub 1.109.0
  t=self.phone('sam'); mine=store.notify_mine(self.keys['sam'])
  self.assertTrue(mine['presets']); self.assertTrue(all(set(p['events'])<=set(_nt.NT_PERSON_EVENTS) for p in mine['presets']))
  self.assertEqual(store.notify_mine_set(self.keys['sam'],t,quiet='23:00-06:00')['quiet'],'23:00-06:00')
  with self.assertRaises(ValueError): store.notify_mine_set(self.keys['sam'],t,quiet='late')
  with self.assertRaises(ValueError): store.notify_mine_set(self.keys['mia'],t,quiet='23:00-06:00')   # only their own
  self.on(); store.agent_status_report(self.keys['sam'],'codex','asking',session='q1'); self.flush()
  endpoint,key,auth=self.phones['sam']; [m]=[open_push(d,key,auth) for u,d,_ in self.sent if u==endpoint]
  self.assertEqual(m['quiet'],'23:00-06:00'); self.assertEqual(m['open'],'#me-asks-panel')   # 1.262.0: a panel of a person's own page, never one of the portal's places
 def test_an_alert_reaches_the_people_it_is_about_and_nobody_else(self):
  t=self.t; desk=store.tokens_create(f'sam desktop {t}',self.people['sam'])['id']; self.all_phones(); self.on()
  h=store.handoff_create(self.keys['sam'],self.p,desk,note='PRIVATE')['id']; store.handoff_report(desk,h,'done')
  phones,owner=self.got(); self.assertEqual(phones,{'sam':[f'Handoff done: People alerts {t}']}); self.assertEqual(owner,[f'Handoff done: People alerts {t}'])
  self.sent.clear(); store.agent_status_report(self.keys['mia'],'codex','asking',session='s1')
  self.assertEqual(self.got()[0],{'mia':['codex is waiting for you']})
  self.sent.clear()
  with store.connect() as c: store.alert_deploy_failed(c,self.p,self.home,3)
  self.assertEqual(self.got()[0],{'sam':[f'Deploy failed: People alerts {t}'],'mia':[f'Deploy failed: People alerts {t}']})   # a viewer works in no project
  self.sent.clear(); store.alert_hub('Disk space is low'); store.alert_admins('Admin role granted','x')
  phones,owner=self.got(); self.assertEqual(phones,{}); self.assertEqual(owner,['Hub alert','Admin role granted'])   # the hub's own alerts stay the owner's
  self.sent.clear(); store.tokens_create('Sam tablet '+t,self.people['sam']); kn.key_network_seen(self.keys['mia'],'198.51.100.0/24','x')
  kn.key_network_seen(self.keys['mia'],'203.0.113.0/24','the network 203.0.113.0/24')
  self.assertEqual(self.got()[0],{'sam':[f'New key: Sam tablet {t}'],'mia':['Key used from a new network']})
 def test_a_person_chooses_their_events_and_the_owner_chooses_the_kinds(self):
  store.notify_configure(people='all'); self.on()
  phone=self.phone('sam',events=['deploys']); hook=store.notify_mine_webhook_add(self.keys['sam'],'discord',DISCORD,events=['deploys','handoffs'])['id']
  def deploy():
   self.sent.clear()
   with store.connect() as c: store.alert_deploy_failed(c,self.p,self.home,4)
   self.flush(); return sorted(u for u,_,_ in self.sent if u!=SLACK)
  self.assertEqual(deploy(),sorted([self.phones['sam'][0],DISCORD]))
  store.notify_configure(people='push'); self.assertEqual(deploy(),[self.phones['sam'][0]])   # their chat channel waits
  store.notify_mine_set(self.keys['sam'],phone,events=['handoffs']); self.assertEqual(deploy(),[])
  store.notify_mine_set(self.keys['sam'],phone,events=['deploys'],enabled=False); self.assertEqual(deploy(),[])
  store.notify_mine_set(self.keys['sam'],phone,enabled=True); self.assertEqual(deploy(),[self.phones['sam'][0]])
  store.notify_configure(people='off'); self.assertEqual(deploy(),[])
  store.notify_configure(people='push',enabled=False); self.assertEqual(deploy(),[])   # off is off for everyone
  store.notify_configure(enabled=True); store.hub_mode_set('single',confirm=True); self.assertEqual(deploy(),[])
 def test_disabled_and_offboarded_people_get_nothing(self):
  self.all_phones(); self.on()
  def deploy():
   self.sent.clear()
   with store.connect() as c: store.alert_deploy_failed(c,self.p,self.home,5)
   return sorted(self.got()[0])
  self.assertEqual(deploy(),['mia','sam'])
  store.person_set(self.people['sam'],disabled=True); self.assertEqual(deploy(),['mia'])
  store.person_set(self.people['sam'],disabled=False); self.assertEqual(deploy(),['mia','sam'])
  self.assertEqual(store.person_offboard(self.people['sam'],confirm=True)['state'],'offboarded')
  with store.connect() as c: self.assertIsNone(c.execute('SELECT 1 FROM notify_person_targets WHERE user=?',(self.people['sam'],)).fetchone())
  store.person_set(self.people['sam'],disabled=False); self.assertEqual(deploy(),['mia'])   # brought back, with no phones of theirs
 def test_what_waits_for_a_yes_reaches_maintainers_only_when_they_decide(self):
  self.all_phones(); self.on()
  store.alert_removal_asked(self.p,'Sam laptop',self.keys['sam'])
  self.assertEqual(self.got()[0],{})   # the owner decides (the default)
  store.teamwork_settings_set({'approvals_by':'maintainers'}); self.sent.clear()
  store.alert_removal_asked(self.p,'Sam laptop',self.keys['sam'])
  self.assertEqual(self.got()[0],{'mia':[f'Removal needs your yes: People alerts {self.t}']})
  self.sent.clear(); store.alert_removal_asked(self.p,'Mia laptop',self.keys['mia'])
  self.assertEqual(self.got()[0],{})   # never the one who asked
  self.sent.clear()
  with store.connect() as c: store.alert_deploy_held(c,self.p,self.home,'deploy','',6,self.keys['sam'])
  self.assertEqual(self.got()[0],{'mia':[f'Deploy waits for your yes: People alerts {self.t}']})
 def test_destinations_are_theirs_alone(self):
  sub,_,_=subscription(); store.notify_configure(people='all')
  a=store.notify_mine_push_add(self.keys['sam'],sub)['id']; b=store.notify_mine_push_add(self.keys['mia'],sub,name='Shared tablet')
  self.assertEqual((b['id'],b['user'],b['name']),(a,self.people['mia'],'Shared tablet'))   # a shared browser alerts whoever subscribed it last
  self.assertEqual(store.notify_mine(self.keys['sam'])['targets'],[])
  for op in (lambda: store.notify_mine_set(self.keys['sam'],a,name='Mine now'),lambda: store.notify_mine_remove(self.keys['sam'],a),lambda: store.notify_mine_test(self.keys['sam'],a),
             lambda: store.notify_mine_set(self.keys['mia'],'np_missing',name='x')):
   with self.assertRaisesRegex(ValueError,'No such alert destination of yours'): op()
  with self.assertRaisesRegex(Forbidden,'alerts are off for now'): store.notify_mine_test(self.keys['mia'],a)
  store.notify_configure(enabled=True)
  [r]=store.notify_mine_test(self.keys['mia'],a)['results']; self.assertEqual((r['id'],r['ok']),(a,True))
  self.assertEqual([u for u,_,_ in self.sent],[sub['endpoint']])
  self.assertEqual(store.notify_mine_set(self.keys['mia'],a,name='Renamed')['name'],'Renamed')
  with self.assertRaisesRegex(ValueError,'true or false'): store.notify_mine_set(self.keys['mia'],a,enabled='yes')
  self.assertEqual(store.notify_mine_remove(self.keys['mia'],a),{'removed':a}); self.assertEqual(store.notify_mine(self.keys['mia'])['targets'],[])
  with unittest.mock.patch.object(_nt,'NT_PERSON_MAX',1):
   store.notify_mine_push_add(self.keys['vic'],subscription()[0])
   with self.assertRaisesRegex(ValueError,'At most 1'): store.notify_mine_push_add(self.keys['vic'],subscription()[0])
  self.assertEqual(store.notify_settings()['targets'],[])   # never among the owner's

class PersonAlertServerTests(SSOBase):
 def setUp(self):
  super().setUp(); self.sent=[]
  def post(url,data,headers): self.sent.append(url); return 204
  patch=unittest.mock.patch.object(_ns,'_nt_post',post); patch.start(); self.addCleanup(patch.stop)
  self.addCleanup(self.clear)
 def clear(self):
  _ns.notify_flush(5); store.notify_configure(enabled=False,people='push')
  with store.connect() as c: c.execute('DELETE FROM notify_person_targets')
  _ns._NT_SENT.clear(); _nt._nt_forget()
 def test_the_calls_are_a_persons_and_adding_a_place_needs_a_fresh_sign_in(self):
  self.assertLessEqual({'me_alerts','me_alert_push_add','me_alert_webhook_add','me_alert_set','me_alert_remove','me_alert_test'},set(sso_ops.PERSON))
  self.assertLessEqual({'me_alert_push_add','me_alert_webhook_add'},sso_ops.PERSON_STEPUP); self.assertIn('me_alerts',sso_ops.PERSON_READS)
  sub='alice-'+self.t; token=self.session(sub); user=self.person(sub)
  r=self.me(token,'me_alerts'); self.assertEqual(r.status_code,200,r.text); self.assertTrue(r.json()['allowed'])
  sub_,_,_=subscription(); r=self.me(token,'me_alert_push_add',subscription=sub_,name='Alice phone'); self.assertEqual(r.status_code,200,r.text)
  tid=r.json()['id']; self.assertEqual(r.json()['user'],user)
  r=self.me(token,'me_alert_push_add',subscription=sub_,device_id=store.tokens_create('Owner box '+self.t)['id'])   # the hub names the caller
  self.assertEqual(r.json()['user'],user)
  self.assertIn('phones and computers only',self.me(token,'me_alert_webhook_add',kind='teams',url=TEAMS).json()['error'])
  with store.connect() as c: c.execute('UPDATE sso_sessions SET fresh_until=0 WHERE user=?',(user,))
  for op,args in (('me_alert_push_add',dict(subscription=subscription()[0])),('me_alert_webhook_add',dict(kind='teams',url=TEAMS))):
   r=self.me(token,op,**args); self.assertEqual(r.status_code,403,op); self.assertTrue(r.json()['stepup'],op)
  self.assertEqual(self.me(token,'me_alert_set',id=tid,events=['asking']).json()['events'],['asking'])   # changing a place already added: no fresh sign-in
  self.assertIn('alerts are off for now',self.me(token,'me_alert_test',id=tid).json()['error'])
  self.admin('notify_configure',enabled=True)
  r=self.me(token,'me_alert_test',id=tid); self.assertEqual(r.status_code,200,r.text); self.assertTrue(r.json()['results'][0]['ok'])
  self.assertEqual(self.me(token,'me_alert_remove',id=tid).json(),{'removed':tid})
  for op in ('notify_settings','notify_configure','notify_webhook_add'): self.assertNotEqual(self.me(token,op).status_code,200,op)   # the owner's settings stay the owner's
  self.admin('notify_configure',people='off')
  self.assertFalse(self.me(token,'me_alerts').json()['allowed'])
 def test_a_persons_page_can_install_its_alert_worker(self):
  from hubweb import portal_login
  token=self.session('bob-'+self.t); cookie={'Cookie':f'{portal_login.COOKIE}={token}'}
  r=self.http.get('/sw.js',headers=cookie); self.assertEqual(r.status_code,200,r.text); self.assertIn("addEventListener('push'",r.text)
  self.assertEqual(self.http.get('/manifest.webmanifest',headers=cookie).status_code,200)
  self.assertEqual(self.http.get('/static/js/me-alerts.js',headers=cookie).status_code,200)
  self.assertNotEqual(self.http.get(f'/api/project/{self.q}/1/zip',headers=cookie).status_code,200)   # still not the owner's portal
 def test_the_pages(self):
  me=(ROOT/'static/me.html').read_text(encoding='utf-8')
  self.assertNotRegex(me,r'<script(?![^>]*\bsrc=)'); self.assertNotIn(' style=',me); self.assertNotRegex(me,r'\son[a-z]+=')   # the strict CSP
  for part in ('id="me-alerts-panel"','<script src="static/js/me-alerts.js" defer></script>','id="me-alert-hook-kind"','<link rel="manifest" href="manifest.webmanifest"'): self.assertIn(part,me)
  js=(ROOT/'static/js/me-alerts.js').read_text(encoding='utf-8')
  self.assertNotIn('innerHTML',js); self.assertNotIn('eval(',js)
  for call in ('me_alerts','me_alert_push_add','me_alert_webhook_add','me_alert_set','me_alert_remove','me_alert_test',"register('"): self.assertIn(call,js)
  page=(ROOT/'static/alerts.html').read_text(encoding='utf-8')
  self.assertIn('value="teams"',page); self.assertIn('id="people"',page); self.assertNotRegex(page,r'<script(?![^>]*\bsrc=)'); self.assertNotIn(' style=',page)
  js=(ROOT/'static/alerts.js').read_text(encoding='utf-8'); self.assertNotIn('innerHTML',js); self.assertIn('people',js); self.assertIn('teams',js)
