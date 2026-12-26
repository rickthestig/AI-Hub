"""Sign-in rules (docs/signin-rules.md; hubstore/signin_rules.py, hubweb/portal_login.py, login_creds.py, oauth_page.py, oidc.strong_enough,
hubstore/sso.py; static/js/signin-rules.js, idle-use.js). Without a rule everything is as it was; each rule is tried the way a browser meets it."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import shutil, subprocess
import store
from hubweb import login_creds as lc, oauth_store as o, oidc, operations, portal_login as portal, recover, sso_web
from hubstore import admins as _admins, offboard, signin_rules as sr
from hub_tests.oauth_cases import PortalSignIn, portal_cookie
from hub_tests.sso_cases import SSOBase, ISS, KEY
__all__=['SigninRulesSettingsTests','SigninRulesPortalTests','SigninRulesTeamTests','SigninRulesPasswordTests','SigninRulesReportTests','SigninRulesPageTests']
ROOT=Path(__file__).resolve().parents[1]

def clear():
 with store.connect() as c: c.execute("DELETE FROM meta WHERE key='signin_rules'"); c.execute('DELETE FROM person_kept')
 sr.signin_rules_forget(); portal.invalidate_cache()
def passkey(used=True,n=1):
 with store.connect() as c:
  for i in range(n): c.execute('INSERT INTO login_passkeys(id,label,cred_id,public_key,created,last_used) VALUES(?,?,?,?,?,?)',(f'pk{i}',f'Key {i}',f'cred{i}','x',time.time(),time.time() if used else None))
def set_(**kw): r=store.signin_rules_set(**kw); portal.invalidate_cache(); return r

class Rules(unittest.TestCase):
 def setUp(self):
  super().setUp(); clear(); self.addCleanup(clear); self.addCleanup(self.no_passkeys); self.no_passkeys()
 def no_passkeys(self):
  with store.connect() as c: c.execute('DELETE FROM login_passkeys')

class SigninRulesSettingsTests(Rules):
 def test_every_rule_starts_as_it_always_was(self):
  s=store.signin_rules_get()
  for k,v in sr.SR_DEFAULTS.items(): self.assertEqual(s[k],v,k)
  self.assertEqual((portal.IDLE,portal.ABSOLUTE),store.session_limits('owner')); self.assertEqual((store.SSO_IDLE,store.SSO_ABSOLUTE),store.session_limits('team'))
  self.assertIsNone(store.signin_notice()); self.assertEqual(store.idle_from(b'5000'),0)
 def test_times_only_get_shorter_and_wrong_values_are_refused(self):
  for bad in (dict(owner_idle=121),dict(owner_idle=4),dict(owner_total=721),dict(owner_idle=True),dict(owner_idle='30'),dict(owner_sessions=-1),dict(notice_on=1),dict(breach_check='yes'),
              dict(notice_on=True),dict(notice_title='x'*81),dict(owner_total=30),dict(notice_text=5),dict(person_idle_days=3)):
   with self.subTest(bad=bad), self.assertRaises(ValueError): store.signin_rules_set(**bad)
  self.assertEqual({k:store.signin_rules_get()[k] for k in sr.SR_DEFAULTS},sr.SR_DEFAULTS)
  s=set_(owner_idle=15,owner_total=60); self.assertEqual((s['owner_idle'],s['owner_total']),(15,60)); self.assertEqual(store.session_limits('owner'),(900,3600))
  set_(owner_idle=120,owner_total=720)
  with store.connect() as c: self.assertIsNone(c.execute("SELECT 1 FROM meta WHERE key='signin_rules'").fetchone())   # back to the start leaves nothing behind
 def test_a_stored_value_that_makes_no_sense_never_loosens_anything(self):
  with store.connect() as c: c.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('signin_rules',?)",(json.dumps(dict(owner_idle=99999,owner_total='x',passkeys_only=1,other=2)),))
  sr.signin_rules_forget(); s=store.signin_rules(); self.assertEqual((s['owner_idle'],s['owner_total'],s['passkeys_only']),(120,720,False)); self.assertNotIn('other',s)
 def test_rules_for_people_need_people(self):
  store.hub_mode_set('single')
  for kw in (dict(team_idle=30),dict(team_sessions=2),dict(person_idle_days=35)):
   with self.subTest(kw=kw), self.assertRaisesRegex(ValueError,'more than one person'): store.signin_rules_set(**kw)
 def test_only_the_hub_account_changes_what_is_about_it(self):
  actor=dict(user='u_1',name='Pat',role='owner')
  with self.assertRaisesRegex(ValueError,'hub account itself'): store.signin_rules_set(owner_idle=30,_actor=actor)
  self.assertTrue(store.signin_rules_set(idle_by_use=True,_actor=actor)['idle_by_use'])
 def test_the_calls_roles_and_pages(self):
  self.assertLessEqual({'signin_rules_get','signin_rules_set'},set(operations.ADMIN)); self.assertNotIn('signin_rules_set',operations.DEVICE)
  self.assertIn('signin_rules_get',operations.UNAUDITED); self.assertIn('signin_rules_set',portal.STEPUP); self.assertIn('signin_rules_set',_admins.ADMIN_ACTOR_OPS)
  for role in ('auditor','security'): self.assertTrue(_admins.admin_may(role,'signin_rules_get')); self.assertFalse(_admins.admin_may(role,'signin_rules_set'))
  self.assertTrue(_admins.admin_may('owner','signin_rules_set'))
  self.assertIn('store.signin_rules_tick()',(ROOT/'hubweb/maintenance.py').read_text(encoding='utf-8'))
  js=(ROOT/'static/js/signin-rules.js').read_text(encoding='utf-8'); self.assertNotIn('innerHTML',js)
  for k in sr.SR_DEFAULTS: self.assertIn(f"'{k}'",js,k)
  index,me=((ROOT/p).read_text(encoding='utf-8') for p in ('static/index.html','static/me.html'))
  self.assertIn('static/js/signin-rules.js',index)
  for name in ('preview','alerts','clashes','setup-guide','login-setup'):   # the pages of their own ask the hub too
   page=(ROOT/f'static/{name}.html').read_text(encoding='utf-8'); self.assertEqual(page.count('js/idle-use.js'),1,name)
   self.assertLess(page.index('js/idle-use.js'),page.index('</head>'),name)
  for page in (index,me): self.assertLess(page.index('static/js/idle-use.js'),page.index('static/js/reauth.js'))   # before anything asks the hub

class SigninRulesPortalTests(Rules,PortalSignIn):
 """The hub's own account, in a browser."""
 locals().update({n:None for n in dir(PortalSignIn) if n.startswith('test_')})   # its helpers, not its tests
 def ask(self,token,**extra): return self._rpc('login_status',{},self.as_session(token,**extra)).status_code
 def on(self): lc._put('portal_login',{'on':True}); portal.invalidate_cache()
 def age(self,created=0,seen=0):
  with store.connect() as c: c.execute('UPDATE portal_sessions SET created=created-?,last_seen=last_seen-?',(created,seen))
  portal.invalidate_cache()
 def test_a_shorter_session_ends_sooner(self):
  self.on(); a=self.session(); self.age(seen=1000,created=1000); self.assertEqual(self.ask(a),200)
  set_(owner_idle=15); b=self.session(); self.assertEqual(self.ask(b),200); self.age(seen=1000,created=1000); self.assertEqual(self.ask(b),401)
  set_(owner_idle=30,owner_total=30); d=self.session(); self.age(created=1900); self.assertEqual(self.ask(d),401)
 def test_a_page_that_only_asks_for_news_does_not_keep_the_session(self):
  self.on(); set_(owner_idle=15); a=self.session()
  def later(seconds,idle):
   self.age(seen=seconds,created=seconds)
   return self.ask(a,**{'X-AI-Idle':str(idle)})
  self.assertEqual([later(400,400),later(400,800)],[200,200])   # without the rule any request is use
  self.assertEqual(later(400,1200),200)
  set_(idle_by_use=True); self.assertEqual(self.ask(a),200)
  with store.connect() as c: c.execute('UPDATE portal_sessions SET last_seen=?',(time.time(),))
  portal.invalidate_cache()
  self.assertEqual([later(400,400),later(400,800)],[200,200]); self.assertEqual(later(200,1000),401)
 def test_somebody_who_works_stays_signed_in(self):
  self.on(); set_(owner_idle=15,idle_by_use=True); a=self.session()
  for _ in range(4):
   self.age(seen=600,created=600); self.assertEqual(self.ask(a,**{'X-AI-Idle':'2'}),200)
  for odd in ('-5','x','1e9','9'*30): self.assertEqual(self.ask(a,**{'X-AI-Idle':odd}),200,odd)
 def test_the_oldest_browser_signs_out(self):
  self.on(); a=self.session(); self.age(created=30); b=self.session(); self.age(created=30); self.assertEqual([self.ask(a),self.ask(b)],[200,200])
  set_(owner_sessions=2); d=self.session(); self.assertEqual([self.ask(a),self.ask(b),self.ask(d)],[401,200,200])
 def test_a_break_glass_session_is_not_counted_and_keeps_its_hour(self):
  self.on(); set_(owner_sessions=1,owner_idle=60,owner_total=60)
  g=portal.create_session(store.BG_SESSION); store.break_glass_session_add(g); a=self.session()
  self.assertEqual([self.ask(g),self.ask(a)],[200,200])
  set_(owner_total=720); self.assertEqual([self.ask(g),self.ask(a)],[200,200])   # its start moves with the limit, so it ends when it would have
  self.age(created=1800); set_(owner_total=90); self.assertEqual(self.ask(g),200); self.age(created=1900); self.assertEqual(self.ask(g),401)
 def test_confirming_it_is_you_signs_nobody_else_out(self):
  self.on(); b=self.session(); self.age(created=30); a=self.session(); set_(owner_sessions=2)
  self.assertEqual(self.sign_in(cookie=a).status_code,200); self.assertEqual([self.ask(a),self.ask(b)],[401,200])
 def test_passkeys_only(self):
  with self.assertRaisesRegex(ValueError,'passkey once first'): set_(passkeys_only=True)
  passkey(used=False)
  with self.assertRaisesRegex(ValueError,'passkey once first'): set_(passkeys_only=True)
  self.no_passkeys(); passkey(n=2); self.assertEqual(self.sign_in().status_code,200)
  set_(passkeys_only=True); self.assertEqual(lc.methods(),dict(password=False,passkey=True)); self.assertTrue(lc.login_status()['passkeys_only'])
  page=self.http.get('/oauth/portal').text; self.assertNotIn('id="password"',page); self.assertIn('id="passkey"',page); self.assertNotIn('authenticator code',page)
  r=self.sign_in(); self.assertEqual(r.status_code,403); self.assertIn('passkeys only',r.json()['error_description'])
  lc.passkey_remove('pk0')
  with self.assertRaisesRegex(ValueError,'only passkey'): lc.passkey_remove('pk1')
 def test_a_passkey_that_never_signed_in_does_not_count(self):
  passkey(); set_(passkeys_only=True)
  with store.connect() as c: c.execute("INSERT INTO login_passkeys(id,label,cred_id,public_key,created) VALUES('new','New','crednew','x',?)",(time.time(),))
  with self.assertRaisesRegex(ValueError,'has signed in here'): lc.passkey_remove('pk0')   # the other one might not work
  lc.passkey_remove('new')
  with store.connect() as c: c.execute('UPDATE login_passkeys SET last_used=NULL')   # a new hub from a backup, with a first passkey nobody used yet
  self.assertTrue(lc.methods()['password'])
 def test_recovery_with_damaged_rules(self):
  for bad in ('[]','{','null'):
   with store.connect() as c: c.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('signin_rules',?)",(bad,))
   recover.disable(); self.assertEqual(store.signin_rules()['passkeys_only'],False)
 def test_passkeys_only_never_leaves_a_hub_with_no_way_in(self):
  passkey(); set_(passkeys_only=True); self.no_passkeys()   # a restored backup, or a reset
  self.assertTrue(lc.methods()['password']); self.assertEqual(self.sign_in().status_code,200)
  passkey(); self.assertFalse(lc.methods()['password'])
  set_(notice_text='Stay',notice_on=True); recover.disable()   # the command on the server, for a lost passkey
  self.assertTrue(lc.methods()['password']); self.assertTrue(store.signin_rules()['notice_on'])
 def test_the_notice(self):
  before=self.http.get('/oauth/portal').text; self.assertNotIn('class="notice"',before)
  set_(notice_title='U.S. <b>System</b>',notice_text='You are being\nrecorded & watched',notice_on=True)
  page=self.http.get('/oauth/portal').text
  self.assertIn('U.S. &lt;b&gt;System&lt;/b&gt;',page); self.assertIn('being\nrecorded &amp; watched',page); self.assertLess(page.index('class="notice"'),page.index('id="pw-form"')); self.assertNotIn('notice-yes"',page.split('<script src="assets/consent.js"')[0])
  set_(notice_accept=True); page=self.http.get('/oauth/portal').text
  self.assertLess(page.index('id="notice-yes"'),page.index('id="after-notice" hidden')); self.assertLess(page.index('id="after-notice" hidden'),page.index('id="pw-form"'))
  self.assertIn('class="notice"',self.http.get('/oauth/portal?stepup=1').text)   # nobody is signed in here, so it is a sign-in like any other
  self.on(); a=self.session(); self.assertNotIn('class="notice"',self.http.get('/oauth/portal?stepup=1',headers={'Cookie':f'{portal_cookie()}={a}'}).text)
  self.assertIn("$('after-notice').hidden=false",self.http.get('/oauth/assets/consent.js').text)

class SigninRulesTeamTests(SSOBase):
 """People, through a provider."""
 def setUp(self):
  super().setUp(); clear(); self.addCleanup(clear)
  with store.connect() as c: c.execute('DELETE FROM users')
 def strong(self,**kw):
  p=self.prov; return self.admin('sso_provider_set',id=p['id'],**{k:p[k] for k in ('name','issuer','client_id','rules')},**kw)
 def test_nothing_is_asked_until_the_owner_does(self):
  start,_=self.start(); self.assertNotIn('acr_values',start); self.assertEqual(self.login('plain-'+self.t).status_code,200)
 def test_a_weaker_sign_in_at_the_provider_is_turned_away(self):
  p=self.strong(require_acr=['phr','phrh']); self.assertEqual(p['require_acr'],['phr','phrh']); start,_=self.start(); self.assertEqual(start['acr_values'],'phr phrh')
  for claims in ({},{'acr':'1'},{'acr':None},{'acr':['phrx']}):
   with self.subTest(claims=claims):
    r=self.login('weak-'+self.t,**claims); self.assertEqual(r.status_code,502); self.assertIn('stronger sign-in',r.text); self.assertIsNone(self.person('weak-'+self.t))   # nobody is made
  self.assertEqual(self.login('ok-'+self.t,acr='phrh').status_code,200); self.assertEqual(self.login('ok2-'+self.t,acrs=['c1','phr']).status_code,200)
  self.assertTrue(any('stronger sign-in' in json.dumps(e) for e in self.trail('sign_in')))
  self.strong(require_acr=[],require_amr=['hwk','fido'],ask_acr='urn:x:1'); start,_=self.start(); self.assertEqual(start['acr_values'],'urn:x:1')
  self.assertEqual(self.login('amr-'+self.t,amr=['pwd','otp','mfa']).status_code,502); self.assertEqual(self.login('amr-'+self.t,amr=['fido','mfa']).status_code,200)
 def test_what_is_set_stays_when_the_provider_is_saved_without_it(self):
  self.strong(require_amr='hwk, sc'); self.assertEqual(self.strong(enabled=False)['require_amr'],['hwk','sc'])
  for bad in (dict(require_acr=5),dict(require_acr=['a b']),dict(ask_acr='x'*201),dict(require_amr=['a']*21)):
   with self.subTest(bad=bad): self.assertNotEqual(self.http.post('/api/rpc',json=dict(op='sso_provider_set',args=dict(id=self.prov['id'],name='x',issuer=ISS,client_id='ai-hub',**bad)),headers=self.web).status_code,200)
 def test_peoples_sessions(self):
  a=self.session('s-'+self.t); b=self.session('s-'+self.t); other=self.session('z-'+self.t)
  with store.connect() as c: c.execute('UPDATE sso_sessions SET created=created-30 WHERE hash=?',(store.sso_session_ref(a),))
  self.admin('signin_rules_set',team_sessions=2,team_idle=15); d=self.session('s-'+self.t)
  self.assertEqual([self.me(t,'me_info').status_code==200 for t in (a,b,d,other)],[False,True,True,True])
  with store.connect() as c: c.execute('UPDATE sso_sessions SET last_seen=last_seen-1000')
  self.assertNotEqual(self.me(b,'me_info').status_code,200)
 def test_a_saved_link_to_the_provider_shows_the_notice_first(self):
  self.admin('signin_rules_set',notice_on=True,notice_text='Recorded')
  r=self.http.get('/oauth/sso-start',params=dict(p=self.prov['id'],next='/ai/me')); self.assertEqual(r.status_code,302); self.assertEqual(r.headers['location'],o.ISSUER+'/oauth/portal?next=/ai/me')
  page=self.http.get('/oauth/portal').text; self.assertRegex(page,'&amp;notice=[0-9]{10}'); self.assertIn('Recorded',page); self.start(notice=store.notice_mark())
  for old in ('1',str(int(time.time())-4000),str(int(time.time())+900),'x'): self.assertFalse(store.notice_seen(old))
 def test_unused_people_are_turned_off_and_come_back(self):
  for who in ('old','new','kept'): self.session(who+'-'+self.t)
  ids={w:self.person(w+'-'+self.t) for w in ('old','new','kept')}; past=time.time()-40*86400
  with store.connect() as c:
   for w in ('old','kept'):
    c.execute('UPDATE users SET created=? WHERE id=?',(past,ids[w])); c.execute('UPDATE sso_identities SET last_seen=? WHERE user=?',(past,ids[w]))
    c.execute('UPDATE tokens SET last_seen=? WHERE id IN (SELECT token FROM token_users WHERE user=?)',(past,ids[w]))
  self.assertEqual(store.signin_rules_tick(force=True),[])   # off: nobody
  s=self.admin('signin_rules_set',person_idle_days=35); self.assertEqual(len(s['unused']),2)
  with store.connect() as c: sr.person_kept(c,ids['kept'])
  with unittest.mock.patch('hubstore.notify_events.alert_person_unused') as told: self.assertEqual(len(store.signin_rules_tick(force=True)),1)
  told.assert_called_once()
  def off(w):
   with store.connect() as c: return bool(c.execute('SELECT disabled FROM users WHERE id=?',(ids[w],)).fetchone()[0])
  self.assertEqual([off(w) for w in ('old','new','kept')],[True,False,False]); self.assertTrue(self.trail('person_unused'))
  self.admin('person_set',id=ids['old'],disabled=False); self.assertEqual(store.signin_rules_tick(force=True),[]); self.assertFalse(off('old'))   # an owner's yes gives them the time anew
 def test_the_last_owner_who_can_sign_in_stays(self):
  self.session('boss-'+self.t); u=self.person('boss-'+self.t); past=time.time()-400*86400
  self.admin('admin_role_set',user=u,role='owner',confirm=True)
  with store.connect() as c:
   c.execute('UPDATE users SET created=? WHERE id=?',(past,u)); c.execute('UPDATE sso_identities SET last_seen=? WHERE user=?',(past,u)); c.execute('UPDATE tokens SET last_seen=? WHERE id IN (SELECT token FROM token_users WHERE user=?)',(past,u))
  self.addCleanup(lambda:self._no_admins())
  self.admin('signin_rules_set',person_idle_days=35)
  with unittest.mock.patch.object(offboard,'_hub_account_can',return_value=False): self.assertEqual(store.signin_rules_tick(force=True),[])
 def _no_admins(self):
  with store.connect() as c: c.execute('DELETE FROM hub_admins')

class SigninRulesPasswordTests(Rules):
 def test_passwords_that_are_the_first_guess(self):
  for bad in ('password1234','P@ssw0rd!!2026','Welcome2026!!','aaaaaaaaaaaa','abcabcabcabc','123456789012','Summer2026!!!','correct horse battery staple','qwertyuiop12','AdminAdmin123','kettlewharf12345','letmein-letmein'):
   with self.subTest(bad=bad): self.assertTrue(store.password_common(bad,('Erek hub','kettlewharf.cc')))
  for good in ('correct horse battery','a much longer password','violet-kettle-orbit','x7$Kq!p2Lm9z','summer rain on tin roofs','Tr0ub4dor&3xyz','my password lives in the shed'):
   with self.subTest(good=good): self.assertEqual(store.password_common(good,('Erek hub','kettlewharf.cc')),'')
 def test_the_password_step_asks(self):
  with self.assertRaisesRegex(ValueError,'well-known word'): lc.password_set('password1234')
 def test_a_leaked_password(self):
  import hashlib
  word='violet-kettle-orbit'; h=hashlib.sha1(word.encode()).hexdigest().upper(); asked=[]
  def answer(prefix): asked.append(prefix); return f'{"0"*35}:3\r\n{h[5:]}:12\r\n'
  with unittest.mock.patch.object(sr,'_range_get',answer):
   store.password_check(word); self.assertEqual(asked,[])   # off: nothing leaves the hub
   set_(breach_check='online')
   with self.assertRaisesRegex(ValueError,'known leak'): store.password_check(word)
   self.assertEqual(asked,[h[:5]]); store.password_check('copper-lantern-meadow')
  with unittest.mock.patch.object(sr,'_range_get',lambda p:f'{h[5:]}:0\r\n'): store.password_check(word)   # the service's padding
  with unittest.mock.patch.object(sr,'_range_get',side_effect=OSError('down')), self.assertRaisesRegex(ValueError,'not changed'): store.password_check(word)

class SigninRulesReportTests(Rules):
 """Settings, Security, Compliance evidence says what the rules are now."""
 def setUp(self): super().setUp(); store.hub_mode_set('single')
 def off(self):
  with store.connect() as c: c.execute("DELETE FROM login_secrets WHERE kind='portal_login'")
 def entry(self,id): return next(e for e in store.compliance_report(verify_audit=False)['controls'] if e['id']==id)
 def test_the_report_follows_the_rules(self):
  self.assertEqual(self.entry('banner')['status'],'off'); self.assertEqual(self.entry('sessions')['status'],'partial')
  text='A notice that must not be copied into the report.'
  set_(notice_on=True,notice_text=text,owner_idle=15,owner_total=60,owner_sessions=2,idle_by_use=True,breach_check='online')
  self.assertEqual([self.entry(k)['status'] for k in ('banner','sessions')],['partial','partial'])   # the proxy's login lets people in, so no rule is in force
  lc._put('portal_login',{'on':True}); self.addCleanup(portal.invalidate_cache); self.addCleanup(self.off)
  banner=self.entry('banner'); self.assertEqual(banner['status'],'on'); self.assertIn('stays until',banner['note']); self.assertNotIn(text,json.dumps(banner))
  sessions=self.entry('sessions'); self.assertEqual(sessions['status'],'on',sessions); self.assertIn('15 minutes idle or 60 in all; at most 2 browsers at once',sessions['evidence'][0])
  self.assertTrue(any('known leaks: yes' in x for x in self.entry('portal-signin')['evidence']))
  self.assertTrue(any('leaked-password service on' in x for x in self.entry('vendors')['evidence']))
 def test_nothing_claims_more_than_the_hub_does(self):
  for id,words in (('phishing-resistant','no attestation'),('devices','nothing here is hardware-backed'),('audit-integrity','not the person'),('releases','not signed'),('key-mgmt','not rotated')):
   self.assertIn(words,json.dumps(self.entry(id)),id)
  self.assertNotIn('Not built',json.dumps(self.entry('boundary')))

class SigninRulesPageTests(unittest.TestCase):
 @unittest.skipUnless(shutil.which('node'),'needs node')
 def test_the_scripts(self):
  r=subprocess.run(['node',str(ROOT/'portal_tests/signin_rules_test.js')],capture_output=True,text=True,timeout=60); self.assertEqual(r.returncode,0,r.stdout+r.stderr)
