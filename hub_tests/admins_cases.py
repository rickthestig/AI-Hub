"""More than one hub admin (hub 1.45.0; hubstore/admins.py, hubweb/break_glass_web.py, server.py's role checks): co-owners and narrower admin
roles on a multi-user hub, each signing in as themselves with team sign-in (the mock provider in sso_cases.py), and the sealed break-glass
account. Every role change and every break-glass use goes to the audit trail and raises an alert every destination gets."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import time, unittest, unittest.mock
import store
from hubstore import admins as adm, notify
from hubweb import audit_web, login_creds as lc, oauth_store as o, portal_login as portal, operations
from hub_tests.sso_cases import SSOBase, _cookie
from hub_tests.teamwork_users_cases import single
__all__=['AdminRoleTests','AdminChangeTests','BreakGlassTests']

class AdminBase(SSOBase):
 def setUp(self):
  super().setUp()
  self.alerts=[]
  p=unittest.mock.patch.object(adm,'alert_admins',lambda title,body: self.alerts.append((title,body))); p.start(); self.addCleanup(p.stop)
  self.addCleanup(self._clean)
 def _clean(self):
  with store.connect() as c:
   for t in ('hub_admins','break_glass','break_glass_tries','break_glass_sessions'): c.execute(f'DELETE FROM {t}')
 def make_admin(self,sub,role,groups=('hub-members',)):
  token=self.session(sub,groups); user=self.person(sub)
  if role: self.admin('admin_role_set',user=user,role=role)
  return token,user
 def ps(self,user):
  [k]=[t['id'] for t in store.tokens_list() if t.get('user')==user and t['id'].startswith('ps_')]; return k
 def page(self,token,path):
  return self.http.get(path,headers={'Cookie':f'{portal.COOKIE}={token}'})
 def code(self,r): return r.status_code

class AdminRoleTests(AdminBase):
 def test_each_role_calls_only_its_own_operations(self):
  sec,sec_u=self.make_admin('sec-'+self.t,'security'); ppl,ppl_u=self.make_admin('ppl-'+self.t,'people')
  aud,aud_u=self.make_admin('aud-'+self.t,'auditor'); own,own_u=self.make_admin('own-'+self.t,'owner'); plain=self.session('pla-'+self.t)
  ok=lambda tok,op,**a: self.me(tok,op,**a).status_code
  # a person who is no admin never gets the owner's operations
  self.assertEqual(ok(plain,'people_list'),400); self.assertEqual(ok(plain,'portal_whoami'),400)
  # security: settings and keys, not people or alerts; nobody but owners changes admins; the hub account's own sign-in is never theirs
  for op in ('people_list','guardrails_settings','access_settings','approvals_inbox','audit_trail_list','admins_list','break_glass_status'): self.assertEqual(ok(sec,op),200,op)
  r=self.me(sec,'person_add',name='Nope '+self.t); self.assertEqual(r.status_code,403); self.assertIn('security admin',r.json()['error'])
  for op,args in (('notify_configure',dict(enabled=False)),('admin_role_set',dict(user=ppl_u,role='')),('login_portal_set',dict(on=False)),('hub_mode_set',dict(mode='single'))):
   self.assertEqual(ok(sec,op,**args),403,op)
  # people: people and their keys; auditor: reads only
  added=self.me(ppl,'person_add',name='Pat '+self.t); self.assertEqual(added.status_code,200,added.text)
  self.assertEqual(ok(ppl,'guardrails_settings'),403); self.assertEqual(ok(ppl,'agents_stop',mode='pause'),403)
  for op in ('people_list','audit_trail_list','guardrails_settings','tokens_list'): self.assertEqual(ok(aud,op),200,op)
  for op,args in (('person_add',dict(name='No '+self.t)),('agents_stop',dict(mode='pause')),('guardrail_key_set',dict(id=self.ps(ppl_u),settings={'paused':True}))):
   self.assertEqual(ok(aud,op,**args),403,op)
  # a co-owner: everything the hub account does, except its own sign-in, portal sign-in and the hub mode
  self.assertEqual(ok(own,'notify_settings'),200); self.assertEqual(ok(own,'person_add',name='Quin '+self.t),200)
  for op,args in (('login_portal_set',dict(on=False)),('hub_mode_set',dict(mode='single')),('login_password_set',dict(password='x'*12)),('connector_window_open',{})):
   r=self.me(own,op,**args); self.assertEqual(r.status_code,403,op); self.assertIn("hub's own account",r.json()['error'])
  # projects: a co-owner sees every project as the portal does; a narrower admin only theirs, through their own key
  everyone={p['id'] for p in self.me(own,'list_projects').json()}; theirs={p['id'] for p in self.me(sec,'list_projects').json()}
  self.assertTrue({self.p,self.q}<=everyone); self.assertNotIn(self.q,theirs)
  # who did it is on the record: the person's own portal key, and their name in the older log
  [e]=[e for e in store.audit_trail_list(op='person_add',limit=20)['entries'] if e['target']=='Pat '+self.t or ('Pat '+self.t) in str(e['detail'])][:1] or [None]
  self.assertTrue(e and e['key']==self.ps(ppl_u),e)
  olds={a['target']:a['actor'] for a in store.audit_list() if a['operation']=='person_add'}
  self.assertIn('(people admin)',olds.get('Pat '+self.t,'')); self.assertIn('(co-owner)',olds.get('Quin '+self.t,''))
  refused=[e for e in store.audit_trail_list(op='person_add',outcome='refused',limit=20)['entries'] if e['key']==self.ps(sec_u)]
  self.assertTrue(refused)
  # taking the role away takes the portal away
  self.admin('admin_role_set',user=sec_u,role=''); self.assertEqual(ok(sec,'people_list'),400)
 def test_narrower_admins_never_touch_admins_or_the_hub_accounts_keys(self):
  ppl,ppl_u=self.make_admin('ppl2-'+self.t,'people'); sec,sec_u=self.make_admin('sec2-'+self.t,'security')
  plain=self.session('pl2-'+self.t); plain_u=self.person('pl2-'+self.t)
  hub_key=store.tokens_create('Hub box '+self.t)['id']; plain_key=store.tokens_create('Pl laptop '+self.t,user=plain_u)['id']
  for tok,op,args in ((ppl,'person_set',dict(id=sec_u,disabled=True)),(ppl,'tokens_revoke',dict(id=hub_key)),(ppl,'tokens_revoke',dict(id=self.ps(sec_u))),
                      (ppl,'tokens_create',dict(label='Mine '+self.t)),(ppl,'tokens_create',dict(label='Sec '+self.t,user=sec_u)),
                      (sec,'guardrail_key_set',dict(id=hub_key,settings={'paused':True})),(sec,'tokens_revoke',dict(id=self.ps(ppl_u)))):
   r=self.me(tok,op,**args); self.assertEqual(r.status_code,403,(op,r.text))
  self.assertFalse([u for u in store.people_list()['people'] if u['id']==sec_u][0]['disabled'])
  made=self.me(ppl,'tokens_create',label='For pl '+self.t,user=plain_u); self.assertEqual(made.status_code,200,made.text)
  self.assertEqual(self.me(ppl,'tokens_revoke',id=plain_key).status_code,200)
  self.assertEqual(self.me(sec,'guardrail_key_set',id=made.json()['id'],settings={'paused':True}).status_code,200)
 def test_admins_get_the_portal_downloads_only_as_co_owners_and_step_up_with_their_provider(self):
  own,own_u=self.make_admin('own3-'+self.t,'owner'); aud,_=self.make_admin('aud3-'+self.t,'auditor'); plain=self.session('pl3-'+self.t)
  self.assertEqual(self.page(own,'/').status_code,200); self.assertEqual(self.page(aud,'/').status_code,200)
  self.assertEqual(self.page(plain,'/').status_code,302)   # everyone else still lands on their own page
  rev=store.get_project(self.q)['revision']
  self.assertEqual(self.page(own,f'/api/project/{self.q}/{rev}/zip').status_code,200)
  self.assertEqual(self.page(aud,f'/api/project/{self.q}/{rev}/zip').status_code,403)
  self.assertEqual(self.page(aud,'/mcp').status_code,403)
  with store.connect() as c: c.execute('UPDATE sso_sessions SET fresh_until=0 WHERE user=?',(own_u,))
  r=self.me(own,'admin_role_set',user=self.person('aud3-'+self.t),role='')
  self.assertEqual(r.status_code,403); self.assertTrue(r.json()['stepup']); self.assertIn('/oauth/sso-start?p=',r.json()['url']); self.assertIn('stepup=1',r.json()['url'])
  # the step-up comes back to the portal for an admin
  start,binding=self.start(own,stepup='1'); back=self.callback(start,binding,self.idp.issue(start,'own3-'+self.t,['hub-members']))
  self.assertEqual(back.status_code,200,back.text); self.assertIn(o.ISSUER+'/"',back.text.replace("'",'"'))
  self.assertEqual(self.me(own,'admin_role_set',user=self.person('aud3-'+self.t),role='').status_code,200)
  who=self.me(own,'portal_whoami').json(); self.assertEqual((who['hub_account'],who['role'],who['user']),(False,'owner',own_u))
 def test_the_stop_switch_never_locks_an_admin_out_and_callers_cannot_name_the_actor(self):
  sec,sec_u=self.make_admin('sec4-'+self.t,'security')
  store.agents_stop('pause','drill')
  try:
   self.assertEqual(self.me(sec,'agents_resume').status_code,200)
  finally: store.agents_resume()
  r=self.me(sec,'admin_role_set',user=sec_u,role='owner',_actor=dict(user='x',name='Mallory',role='owner',key=''))
  self.assertEqual(r.status_code,403)
  out=self.admin('break_glass_seal',_actor=dict(user='x',name='Mallory',role='security',key=''))   # the hub account: _actor is the hub's to set
  self.assertEqual(out['state'],'sealed'); self.assertNotIn('Mallory',out['sealed_by'])
 def test_approvals_name_the_admin_who_decided(self):
  sec,sec_u=self.make_admin('sec5-'+self.t,'security'); name=self.me(sec,'portal_whoami').json()['name']
  home=store.tokens_create('Home box '+self.t); writer=store.tokens_create('Writer '+self.t)
  store.home_set(self.p,home['id']); store.approval_rule_set('deploys','approve',project_id=self.p)
  try:
   save(self.p,{'a.txt':'b\n'},auth=writer['id'])
   [item]=[i for i in store.approvals_inbox()['waiting'] if i['project']==self.p]
   got=self.me(sec,'approval_approve',id=item['id'],revision=item['revision']); self.assertEqual(got.status_code,200,got.text)
   [d]=[d for d in store.approvals_inbox()['decided'] if d['item']==item['id']]; self.assertEqual(d['decided_by'],name+' (security admin)')
  finally:
   store.approval_rule_set('deploys','',project_id=self.p)
   with store.connect() as c: c.execute("UPDATE tasks SET status='done' WHERE project=? AND status='held'",(self.p,))
 def test_a_one_person_hub_has_no_admins(self):
  own,own_u=self.make_admin('own6-'+self.t,'owner')
  store.hub_mode_set('single',confirm=True)
  try:
   self.assertEqual(store.admins_snapshot(),{}); self.assertEqual(store.admin_role_of(own_u),'')
   self.assertEqual(self.me(own,'people_list').status_code,401)   # every person's session stops
   r=self.http.post('/api/rpc',json=dict(op='admin_role_set',args=dict(user=own_u,role='auditor')),headers=self.web); self.assertEqual(r.status_code,400)
   self.assertIn('more than one person',r.json()['error'])
   self.assertEqual(self.admin('portal_whoami')['hub_account'],True); self.assertFalse(store.break_glass_offered())
   self.assertEqual(self.http.get('/oauth/break-glass').status_code,404)
   self.assertEqual(self.admin('admins_list')['warning'],'')
  finally: store.hub_mode_set('multi')
 def test_the_pieces_are_wired(self):
  self.assertGreaterEqual(tuple(map(int,self.server.VERSION.split('.'))),(1,45,0))
  every=set(operations.ADMIN)|set(operations.OPS)
  for role,ops in adm.ROLE_OPS.items(): self.assertFalse(set(ops)-every,role)
  self.assertFalse(adm.HUB_ACCOUNT_ONLY-every)
  self.assertTrue(adm.OWNERS_ONLY<=set(operations.ADMIN)); self.assertFalse(any(adm.OWNERS_ONLY&set(ops) for ops in adm.ROLE_OPS.values()))
  self.assertIs(operations.ADMIN['approval_approve'],store.approval_approve_as)
  for op in ('admin_role_set','break_glass_seal','break_glass_unseal'): self.assertIn(op,portal.STEPUP)
  self.assertIn('admins.js',(ROOT/'static'/'js'/'people.js').read_text())
  self.assertIn('admins',notify.NT_ALWAYS); self.assertIn('admins',notify.NT_EVENTS)

class AdminChangeTests(AdminBase):
 def test_owners_change_roles_and_the_last_co_owner_needs_confirm(self):
  a,a_u=self.make_admin('ann-'+self.t,'owner'); b,b_u=self.make_admin('ben-'+self.t,'owner')
  r=self.me(a,'admin_role_set',user=a_u,role='auditor'); self.assertEqual(r.status_code,403); self.assertIn('your own',r.json()['error'])
  self.assertEqual(self.me(a,'admin_role_set',user=b_u,role='security').status_code,200)
  r=self.http.post('/api/rpc',json=dict(op='admin_role_set',args=dict(user=a_u,role='')),headers=self.web)
  self.assertEqual(r.status_code,400); self.assertIn('last co-owner',r.json()['error'])
  self.admin('admin_role_set',user=a_u,role='',confirm=True)
  self.assertEqual(store.admin_role_of(a_u),''); self.assertEqual(store.admin_role_of(b_u),'security')
  changes=[e['target'] for e in store.audit_trail_list(op='admin_change',limit=50)['entries']]
  for text in ('is now a co-owner','changed from co-owner to security admin','is no longer a co-owner'):
   self.assertTrue(any(text in t for t in changes),(text,changes))
  self.assertTrue(all(t=='Hub admins changed' for t,_ in self.alerts)); self.assertGreaterEqual(len(self.alerts),4)
  self.assertTrue(any('by the hub account' in b or 'by Ann' in b or ', by ' in b for _,b in self.alerts))
 def test_losing_a_way_to_sign_in_is_recorded_and_alerted(self):
  a,a_u=self.make_admin('cal-'+self.t,'security'); self.alerts.clear()
  self.admin('person_set',id=a_u,disabled=True)
  self.assertTrue(any('can no longer sign in' in b for _,b in self.alerts),self.alerts)
  self.assertTrue([e for e in store.audit_trail_list(op='admin_change',limit=20)['entries'] if 'can no longer sign in' in e['target']])
  self.admin('person_set',id=a_u,disabled=False); self.alerts.clear()
  self.admin('sso_provider_remove',id=self.prov['id'])
  self.assertTrue(any('can no longer sign in' in b for _,b in self.alerts),self.alerts)
 def test_sign_in_groups_make_admins_but_never_take_the_last_co_owner(self):
  rules=[dict(group='hub-members',role='member'),dict(group='it-sec',admin='security'),dict(group='hub-owners',admin='owner')]
  self.admin('sso_provider_set',id=self.prov['id'],name='Team '+self.t,issuer=self.idp.issuer,client_id='ai-hub',rules=rules,sync=True)
  self.assertIn({'group':'it-sec','admin':'security'},store.sso_providers()['providers'][0]['rules'] if store.sso_providers()['providers'] else [])
  sub='dan-'+self.t; self.session(sub,['hub-members','it-sec']); u=self.person(sub)
  self.assertEqual(store.admin_role_of(u),'security')
  self.assertTrue([e for e in store.audit_trail_list(op='admin_change',limit=20)['entries'] if 'is now a security admin' in e['target']])
  self.session(sub,['hub-members']); self.assertEqual(store.admin_role_of(u),'')   # sync: the group is gone, so is the role
  self.admin('admin_role_set',user=u,role='auditor'); self.session(sub,['hub-members','it-sec']); self.assertEqual(store.admin_role_of(u),'auditor')   # given by hand: the rules leave it
  self.admin('admin_role_set',user=u,role='',confirm=True)
  boss='eli-'+self.t; self.session(boss,['hub-members','hub-owners']); bu=self.person(boss); self.assertEqual(store.admin_role_of(bu),'owner')
  self.alerts.clear(); self.session(boss,['hub-members'])
  self.assertEqual(store.admin_role_of(bu),'owner')   # the last co-owner who can sign in is kept, and that is said loudly
  self.assertTrue(any('Kept co-owner' in b for _,b in self.alerts),self.alerts)
 def test_the_admins_alert_reaches_every_destination(self):
  with store.connect() as c:
   c.execute("INSERT INTO notify_targets(id,kind,name,endpoint,keys,events,enabled,created) VALUES('t-adm','webhook','Test','https://hooks.test/x"+self.t+"','{}','[\"deploy_failed\"]',1,?)",(time.time(),))
  try:
   was=store.notify_settings()['enabled']
   store.notify_configure(enabled=True); notify._NT_WANT[0]=0
   self.assertTrue(store.notify_wanted('admins')); self.assertFalse(store.notify_wanted('handoff'))
   ev=[e for e in store.notify_settings()['events'] if e['id']=='admins'][0]; self.assertTrue(ev.get('always'))
  finally:
   with store.connect() as c: c.execute("DELETE FROM notify_targets WHERE id='t-adm'")
   store.notify_configure(enabled=was); notify._NT_WANT[0]=0

class BreakGlassTests(AdminBase):
 def use(self,parts,ip=None,origin=True):
  data={f'code{i+1}':p for i,p in enumerate(parts)}
  return self.http.post('/oauth/break-glass',data=data,headers={'X-Real-IP':ip or self.ip,**({'Origin':lc.ORIGIN} if origin else {})})
 def test_seal_use_once_and_acknowledge(self):
  out=self.admin('break_glass_seal',split=True); self.assertEqual(out['state'],'sealed'); self.assertEqual(len(out['parts']),2); self.assertEqual(out['code'],'')
  with store.connect() as c: row=dict(c.execute('SELECT * FROM break_glass').fetchone())
  self.assertNotIn(out['parts'][0].replace('-',''),json.dumps(row))   # only an HMAC is kept
  self.assertIn('break-glass',self.http.get('/oauth/portal').text); self.assertNotIn('break-glass',self.http.get('/oauth/portal?stepup=1').text)
  form=self.http.get('/oauth/break-glass'); self.assertEqual(form.status_code,200); self.assertIn('code2',form.text); self.assertIn("form-action 'self'",form.headers['content-security-policy'])
  bad=self.use([out['parts'][0],'AAAA-BBBB']); self.assertEqual(bad.status_code,403); self.assertIn('not the break-glass code',bad.text)
  self.assertEqual(self.alerts[-1][0],'Break-glass code tried')
  self.assertEqual(self.use([out['parts'][1],out['parts'][0]]).status_code,403)   # the parts in their order
  good=self.use([p.lower().replace('-',' ') for p in out['parts']]); self.assertEqual(good.status_code,200,good.text)   # case and spacing do not matter
  self.assertEqual(self.alerts[-1][0],'Break-glass account used')
  token,sc=_cookie(good,portal.COOKIE); self.assertTrue(token); self.assertIn('Max-Age=3600',sc)
  with store.connect() as c: s=c.execute('SELECT * FROM portal_sessions WHERE hash=?',(portal._h(token),)).fetchone()
  self.assertAlmostEqual(s['fresh_until']-time.time(),3600,delta=30); self.assertAlmostEqual(s['created']+portal.ABSOLUTE-time.time(),3600,delta=30)
  hdr={'Cookie':f'{portal.COOKIE}={token}','X-AI-Request':'1','Origin':lc.ORIGIN}
  who=self.http.post('/api/rpc',json=dict(op='portal_whoami',args={}),headers=hdr).json(); self.assertTrue(who['hub_account']); self.assertTrue(who['break_glass'])
  self.assertEqual(self.http.post('/api/rpc',json=dict(op='person_add',args=dict(name='Glass '+self.t)),headers=hdr).status_code,200)
  [e]=[e for e in store.audit_trail_list(op='person_add',limit=20)['entries'] if 'Glass '+self.t in (e['target']+str(e['detail']))][:1]
  self.assertEqual(e['key_label'],'Break-glass account')
  [u]=[e for e in store.audit_trail_list(op='break_glass',limit=20)['entries'] if e['outcome']=='ok']; self.assertEqual(u['kind'],'sign-in')
  self.assertTrue([e for e in store.audit_trail_list(op='break_glass',outcome='refused',limit=20)['entries']])
  again=self.use(out['parts']); self.assertIn(again.status_code,(403,404))   # spent
  banner=self.admin('portal_whoami')['banner']; self.assertTrue(banner and banner['used_at'])
  for op in ('break_glass_seal','break_glass_unseal'):
   r=self.http.post('/api/rpc',json=dict(op=op,args={}),headers=self.web); self.assertEqual(r.status_code,400,op)
  self.assertEqual(self.admin('break_glass_ack')['state'],'spent'); self.assertIsNone(self.admin('portal_whoami')['banner'])
  self.assertEqual(self.admin('break_glass_seal')['state'],'sealed')
 def test_wrong_codes_lock_the_page_per_address(self):
  out=self.admin('break_glass_seal'); code=out['code']
  for _ in range(adm.BG_PER_ADDRESS): self.assertEqual(self.use(['WRONG-'+self.t]).status_code,403)
  locked=self.use([code]); self.assertEqual(locked.status_code,403); self.assertIn('Too many',locked.text)
  self.assertTrue(any('locked' in b for t,b in self.alerts if t=='Break-glass code tried'))
  self.assertEqual(self.use([code],ip='10.99.1.'+str(int(self.t[:2],16))).status_code,200)   # another address still gets in
 def test_only_owners_seal_and_the_page_needs_portal_sign_in(self):
  sec,_=self.make_admin('sg1-'+self.t,'security'); own,_=self.make_admin('sg2-'+self.t,'owner')
  self.assertEqual(self.me(sec,'break_glass_seal').status_code,403); self.assertEqual(self.me(sec,'break_glass_status').status_code,200)
  r=self.me(own,'break_glass_seal'); self.assertEqual(r.status_code,200,r.text); self.assertIn('(co-owner)',r.json()['sealed_by'])
  r=self.me(own,'break_glass_seal'); self.assertEqual(r.status_code,400); self.assertIn('confirm',r.json()['error'])
  lc._put('portal_login',{'on':False})
  try:
   self.assertEqual(self.http.get('/oauth/break-glass').status_code,404); self.assertEqual(self.use([r.json().get('code','x')]).status_code,404)
  finally: lc._put('portal_login',{'on':True})
  a=self.admin('admins_list'); self.assertEqual(a['break_glass']['state'],'sealed'); self.assertEqual(a['warning'],'')
