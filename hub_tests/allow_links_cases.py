"""Allow from the alert (hub 1.72.0, hubstore/allow_links.py, docs/pending/allow-from-alert-1.72.0.md): the alert that a removal waits for a
yes carries an Allow button (push) or link (Slack, Teams, Discord) to the hub's own page at that one ask. The link is one-time, works for a day
and approves nothing by itself: the yes is the portal's (with a fresh sign-in), or a project maintainer's on their own page, never on their
own ask. Each yes or no is recorded with who gave it, in the audit trail without the token."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import re
import hubstore.allow_links as al
from hubstore import access, admins, webhooks, notify as _nt, notify_events as _ne, notify_send as _ns
from hubweb import audit_web, operations, portal_login, sso_ops
from hub_tests.policy_cases import _PolicyCase
from hub_tests.sso_cases import SSOBase, lc, portal
from hub_tests.notify_cases import DISCORD, SLACK
from hub_tests.alerts_people_cases import TEAMS
__all__=['AllowLinkTests','AllowLinkPersonTests','AllowLinkPageTests']

ORIGIN='https://hub.example/ai'
def _rev(p): return store.get_project(p,history=False)['revision']
def _link(r): return dict(r) if r else None
def _row(token):
 with store.connect() as c: return _link(c.execute('SELECT * FROM allow_links WHERE hash=?',(al._hash(token),)).fetchone())
def _last_ask(p):
 with store.connect() as c: return c.execute('SELECT MAX(id) FROM removal_asks WHERE project=?',(p,)).fetchone()[0]
def _trail(op): return store.audit_trail_list(op=op,limit=20)['entries']

class AllowLinkTests(_PolicyCase):
 """The owner's side: the alert's link, the portal's view of it, a yes or a no through it, once."""
 def setUp(self):
  self.reset(); self.sent=[]
  def post(url,data,headers): self.sent.append((url,json.loads(data))); return 204
  patch=unittest.mock.patch.object(_ns,'_nt_post',post); patch.start(); self.addCleanup(patch.stop); self.addCleanup(self.reset)
  old=_ns._NT_ORIGIN[0]; _ns._NT_ORIGIN[0]=ORIGIN; self.addCleanup(lambda:_ns._NT_ORIGIN.__setitem__(0,old))
 def reset(self):
  _ns.notify_flush(5); store.notify_configure(enabled=False,contact='')
  with store.connect() as c:
   c.execute('DELETE FROM notify_targets'); c.execute("DELETE FROM meta WHERE key='access_policy'"); c.execute('DELETE FROM approval_grants')
  _ns._NT_SENT.clear(); _ne._NT_ASKED.clear(); _nt._nt_forget()
 def guarded(self,hooks=(('slack',SLACK),)):
  for kind,url in hooks: store.notify_webhook_add(kind,url,events=['approvals'])
  store.notify_configure(enabled=True)
  p=store.create_project('Allow '+tag())['id']; save(p,{'a.txt':'1','b.txt':'2','c.txt':'3'}); store.removal_guard_set(p,True)
  return p,store.tokens_create('Allow key '+tag())
 def ask(self,p,k,name='b.txt'):
  """The key tries to delete a file: refused, and the alert goes. The token from the Slack alert's Allow link."""
  self.sent.clear()
  with self.assertRaises(store.Forbidden): store.checkpoint(p,_rev(p),'drop',deleted=[name],auth=k['id'])
  self.assertTrue(_ns.notify_flush(5))
  [(_,m)]=[x for x in self.sent if x[0]==SLACK]
  got=re.search(r'\n<'+re.escape(ORIGIN)+r'/#allow/([A-Za-z0-9_-]+)\|Allow>$',m['text']); self.assertTrue(got,m['text'])
  return got.group(1)

 def test_the_alert_carries_a_link_that_only_opens_the_page(self):
  p,k=self.guarded((('slack',SLACK),('discord',DISCORD),('teams',TEAMS)))
  token=self.ask(p,k)
  self.assertGreaterEqual(len(token),24); self.assertTrue(al.TOKEN_RE.fullmatch(token))
  link=ORIGIN+'/#allow/'+token
  [(_,d)]=[x for x in self.sent if x[0]==DISCORD]; self.assertTrue(d['content'].endswith(f'\n[Allow](<{link}>)'),d['content'])
  [(_,t)]=[x for x in self.sent if x[0]==TEAMS]; card=t['attachments'][0]['content']
  self.assertEqual(card['actions'],[{'type':'Action.OpenUrl','title':'Allow','url':link}])
  self.assertEqual(sum(token in json.dumps(m) for _,m in self.sent),3)   # one alert each, one link for all of them
  row=_row(token); self.assertEqual((row['ask'],row['project'],row['used'],row['decision']),(_last_ask(p),p,None,''))
  self.assertNotIn(token,json.dumps(row)); self.assertAlmostEqual(row['expires']-row['created'],al.ALLOW_LINK_HOURS*3600,delta=1)   # only its hash is kept
  v=self.ok(self.rpc(self.web,'approval_link',token=token))
  self.assertEqual((v['state'],v['id'],v['project'],v['what'],v['for_everyone']),('waiting',f'removal:{_last_ask(p)}',p,'remove 1 file (b.txt)',False))
  self.assertIn('Allow key',v['asked_by']); self.assertNotIn(k['id'],json.dumps(v))   # the key's name, never its id
  self.assertEqual(self.ok(self.rpc(self.web,'approval_link',token=token))['state'],'waiting')   # opening it changes nothing
  with self.assertRaises(store.Forbidden): store.checkpoint(p,_rev(p),'drop',deleted=['b.txt'],auth=k['id'])
  for bad in ('',token[:-1]+('A' if token[-1]!='A' else 'B'),'not a token!',None,7):
   r=self.rpc(self.web,'approval_link',token=bad); self.assertEqual(r.status_code,400,bad); self.assertIn('not one this hub knows',r.json()['error'])

 def test_allow_through_the_link_works_once_and_is_recorded(self):
  p,k=self.guarded(); token=self.ask(p,k); ask=_last_ask(p)
  self.assertNotIn('approval_link',[e['op'] for e in _trail('approval_link')])   # reading it is not recorded
  got=self.ok(self.rpc(self.web,'approval_link_allow',token=token))
  self.assertEqual((got['id'],got['project'],got['decision'],got['decided_by'],got['link']),(f'removal:{ask}',p,'approved','You (portal) via the alert','used'))
  store.checkpoint(p,_rev(p),'drop',deleted=['b.txt'],auth=k['id'])   # the key that asked may now remove files there
  self.assertNotIn('b.txt',store.get_project(p,history=False)['manifest'])
  again=self.rpc(self.web,'approval_link_allow',token=token); self.assertEqual(again.status_code,400); self.assertIn('already used by You (portal) via the alert',again.json()['error'])
  self.assertIn('already used',self.rpc(self.web,'approval_link_dismiss',token=token).json()['error'])
  v=self.ok(self.rpc(self.web,'approval_link',token=token)); self.assertEqual((v['state'],v['decision'],v['decided_by']),('used','approved','You (portal) via the alert'))
  [d]=[d for d in store.approvals_inbox()['decided'] if d['item']==f'removal:{ask}' and d['project']==p]; self.assertEqual((d['decision'],d['decided_by']),('approved','You (portal) via the alert'))
  [e]=[e for e in _trail('approval_link_allow') if e['target']==f'removal:{ask}']
  self.assertEqual((e['project'],e['outcome']),(p,'ok')); self.assertNotIn(token,json.dumps(e))
  self.assertNotIn(token,json.dumps(_trail('approval_link_allow')+_trail('approval_link_dismiss')))

 def test_dismiss_answered_elsewhere_and_expired_links(self):
  p,k=self.guarded(); token=self.ask(p,k)
  got=self.ok(self.rpc(self.web,'approval_link_dismiss',token=token)); self.assertEqual((got['decision'],got['decided_by']),('declined','You (portal) via the alert'))
  with self.assertRaises(store.Forbidden): store.checkpoint(p,_rev(p),'drop',deleted=['b.txt'],auth=k['id'])   # still refused, and asks again
  self.assertTrue(_ns.notify_flush(5))
  token=self.ask(p,k,'c.txt'); ask=_last_ask(p)
  self.ok(self.rpc(self.web,'approval_approve',id=f'removal:{ask}'))   # answered in Settings, Approvals instead
  v=self.ok(self.rpc(self.web,'approval_link',token=token)); self.assertEqual((v['state'],v['decision'],v['decided_by']),('answered','approved','You (portal)'))
  r=self.rpc(self.web,'approval_link_allow',token=token); self.assertEqual(r.status_code,400); self.assertIn('already answered by You (portal)',r.json()['error'])
  with store.connect() as c: c.execute('DELETE FROM approval_grants')
  token=self.ask(p,k,'a.txt')
  with store.connect() as c: c.execute('UPDATE allow_links SET expires=? WHERE hash=?',(time.time()-1,al._hash(token)))
  self.assertEqual(self.ok(self.rpc(self.web,'approval_link',token=token))['state'],'expired')
  self.assertIn('ran out',self.rpc(self.web,'approval_link_allow',token=token).json()['error'])
  with store.connect() as c: c.execute('UPDATE allow_links SET expires=? WHERE hash=?',(time.time()-al.LINKS_KEPT_DAYS*86400-5,al._hash(token)))
  self.assertTrue(al.allow_link_new(_last_ask(p),p)); self.assertIsNone(_row(token))   # tidied a week after it ran out
  self.assertEqual(al.allow_link_new(0,p),''); self.assertEqual(al.allow_link_new(True,p),''); self.assertEqual(al.allow_link_new(1,''),'')

 def test_a_link_never_answers_a_later_ask_under_the_same_number(self):
  p,k=self.guarded(); token=self.ask(p,k); ask=_last_ask(p)
  self.ok(self.rpc(self.web,'approval_decline',id=f'removal:{ask}'))   # answered in the portal: the ask is gone
  with store.connect() as c:   # a newer ask under the same number (removal_asks keeps no counter), here in another project
   q=store.create_project('Allow other '+tag())['id']
   c.execute('INSERT INTO removal_asks(id,project,at,who,what,key) VALUES(?,?,?,?,?,?)',(ask,q,time.time()+5,'Someone else','remove 1 file (x.txt)',k['id']))
  v=self.ok(self.rpc(self.web,'approval_link',token=token))
  self.assertEqual((v['state'],v['project'],v['decision']),('answered',p,'declined')); self.assertNotIn('Someone else',json.dumps(v))
  self.assertIn('already answered',self.rpc(self.web,'approval_link_allow',token=token).json()['error'])
  with store.connect() as c: c.execute('UPDATE removal_asks SET project=? WHERE id=?',(p,ask))   # the same project, made after the link
  self.assertEqual(self.ok(self.rpc(self.web,'approval_link',token=token))['state'],'answered')
  with store.connect() as c: c.execute('DELETE FROM removal_asks WHERE id=?',(ask,))
 def test_a_failed_decision_gives_the_link_back(self):
  p,k=self.guarded(); token=self.ask(p,k)
  with unittest.mock.patch.object(al,'_approve',side_effect=RuntimeError('boom')):
   with self.assertRaises(RuntimeError): al.approval_link_allow(token)
  self.assertEqual(self.ok(self.rpc(self.web,'approval_link',token=token))['state'],'waiting')
  self.assertEqual(al.approval_link_allow(token)['decision'],'approved')

 def test_no_link_without_the_hubs_public_address_and_the_push_payload(self):
  _ns._NT_ORIGIN[0]=''
  p,k=self.guarded(); self.sent.clear()
  with self.assertRaises(store.Forbidden): store.checkpoint(p,_rev(p),'drop',deleted=['b.txt'],auth=k['id'])
  self.assertTrue(_ns.notify_flush(5)); [(_,m)]=self.sent
  self.assertNotIn('#allow/',m['text']); self.assertIn('Settings, Approvals',m['text'])   # the alert still goes, with its words
  msg=_ns._nt_message('approvals','Removal needs your yes: x','y',allow='A'*24)
  self.assertEqual(_ns._nt_message('approvals','t','b',allow='short').get('allow'),None); self.assertNotIn('allow',_ns._nt_message('approvals','t',allow='<b>'*8))
  for origin in ('http://hub.example','https://hub.example/a b','https://hub.example/x|y','https://hub.example/x>'):
   _ns._NT_ORIGIN[0]=origin; self.assertEqual(_ns._nt_allow_url(msg),'',origin)
  _ns._NT_ORIGIN[0]=ORIGIN+'/'
  self.assertEqual(_ns._nt_allow_url(msg),ORIGIN+'/#allow/'+'A'*24); self.assertEqual(_ns._nt_allow_url(msg,'notify_person_targets'),ORIGIN+'/me#allow/'+'A'*24)
  self.assertTrue(_ns._nt_hook_body('slack',msg,'notify_person_targets')['text'].endswith(f'<{ORIGIN}/me#allow/{"A"*24}|Allow>'))
  self.assertNotIn('Allow',json.dumps(_ns._nt_hook_body('slack',_ns._nt_message('approvals','t','b'))))   # other alerts: as before
  pushed=[]
  with unittest.mock.patch.object(_ns,'wp_encrypt',side_effect=lambda data,*a:pushed.append(json.loads(data)) or b'x'),\
       unittest.mock.patch.object(_ns,'vapid_auth',return_value='vapid'),unittest.mock.patch.object(_ns,'_nt_post',return_value=201):
   row={'keys':json.dumps({'p256dh':'k','auth':'a'}),'endpoint':'https://push.example/x'}
   _ns._nt_send_push(row,msg,{'secret':'s'},''); _ns._nt_send_push(row,msg,{'secret':'s'},'','notify_person_targets')
   _ns._nt_send_push(row,_ns._nt_message('approvals','t'),{'secret':'s'},'')
  self.assertEqual([x.get('allow') for x in pushed],['#allow/'+'A'*24,'me#allow/'+'A'*24,None])

 def test_who_may_call_what(self):
  ops=('approval_link','approval_link_allow','approval_link_dismiss')
  for op in ops: self.assertIn(op,operations.ADMIN); self.assertNotIn(op,operations.OPS); self.assertNotIn(op,operations.DEVICE)
  self.assertEqual({op for op in ops if op in operations.UNAUDITED},{'approval_link'})
  self.assertIn('approval_link_allow',portal_login.STEPUP); self.assertNotIn('approval_link_dismiss',portal_login.STEPUP)   # as approval_approve and approval_decline
  for role,allowed in admins.ROLE_OPS.items():
   self.assertEqual('approval_link_allow' in allowed,'approval_approve' in allowed,role); self.assertEqual('approval_link_dismiss' in allowed,'approval_decline' in allowed,role)
   self.assertEqual('approval_link' in allowed,'approvals_inbox' in allowed,role)
  self.assertTrue({'approval_link_allow','approval_link_dismiss'}<=admins.ADMIN_ACTOR_OPS)
  for op in ('approval_link_allow','approval_link_dismiss','me_approval_link_decide'): self.assertEqual(webhooks.WH_OPS[op],'approval.decided'); self.assertIn(op,audit_web.LINK_OPS)
  self.assertIn('token',audit_web.SECRET_WORDS)
  self.assertTrue({'me_approval_link','me_approval_link_decide'}<=set(sso_ops.PERSON)); self.assertIn('me_approval_link_decide',sso_ops.PERSON_STEPUP)
  self.assertIn('me_approval_link',sso_ops.PERSON_READS); self.assertLessEqual(sso_ops.PERSON_READS,access.READ_OPS)
  self.assertIs(_ne.ALLOW_LINKS[0],al.allow_link_new); self.assertIn('hubstore.allow_links',[m.__name__ for m in store.MODULES])
  _,h=self.key()
  for op in ops+('me_approval_link','me_approval_link_decide'):
   r=self.rpc(h,op,token='A'*24); self.assertEqual((r.status_code,r.json()),(400,{'error':'Unknown operation'}),op)   # a computer's key opens none of them

class AllowLinkPersonTests(SSOBase):
 """A project maintainer, signed in with team sign-in, answers on their own page; nobody else does, and never their own ask."""
 def setUp(self):
  super().setUp()
  store.removal_guard_set(self.p,True); save(self.p,{'b.txt':'b\n','c.txt':'c\n'})
  self.writer=store.person_add('Writer '+self.t,'member'); store.project_member_set(self.p,self.writer['id'],'member')
  self.wk=store.tokens_create('Writer laptop '+self.t,self.writer['id'])
 def tearDown(self):
  with store.connect() as c: c.execute('DELETE FROM approval_grants'); c.execute('DELETE FROM approval_rules')
  store.removal_guard_set(self.p,False); super().tearDown()
 def mine(self,cookie,op,**args): return self.http.post('/api/rpc',json=dict(op=op,args=args),headers={'Cookie':f'{portal.COOKIE}={cookie}','X-AI-Request':'1','Origin':lc.ORIGIN})
 def link(self,key,name='b.txt'):
  with self.assertRaises(store.Forbidden): store.checkpoint(self.p,_rev(self.p),'drop',deleted=[name],auth=key)
  token=al.allow_link_new(_last_ask(self.p),self.p); self.assertTrue(token); return token
 def test_a_maintainer_allows_from_their_own_page(self):
  maint=self.session('m-'+self.t,['hub-maint','proj-a-maint']); name=self.me(maint,'me_info').json()['name']; token=self.link(self.wk['id'])
  v=self.mine(maint,'me_approval_link',token=token).json()
  self.assertEqual((v['state'],v['why']),('not_yours',"Only the hub's owner decides what waits on this hub")); self.assertEqual(set(v),{'state','why'})   # approvals_by is the owner
  self.assertEqual(self.mine(maint,'me_approval_link_decide',token=token,decision='approve').status_code,403)
  store.approval_rule_set('approvals_by','maintainers')
  v=self.mine(maint,'me_approval_link',token=token); self.assertEqual(v.status_code,200,v.text); v=v.json()
  self.assertEqual((v['state'],v['project'],v['what']),('waiting',self.p,'remove 1 file (b.txt)')); self.assertIn('Writer',v['asked_by'])
  self.assertIn('decision must be',self.mine(maint,'me_approval_link_decide',token=token,decision='maybe').json()['error'])
  r=self.mine(maint,'me_approval_link_decide',token=token,decision='approve'); self.assertEqual(r.status_code,200,r.text)
  self.assertEqual((r.json()['decision'],r.json()['decided_by']),('approved',name+' (maintainer) via the alert'))
  store.checkpoint(self.p,_rev(self.p),'drop',deleted=['b.txt'],auth=self.wk['id'])   # the writer's key may remove now
  self.assertIn('already used',self.mine(maint,'me_approval_link_decide',token=token,decision='approve').json()['error'])
  [e]=[e for e in self.trail('me_approval_link_decide') if e['target']==r.json()['id']]; self.assertEqual(e['project'],self.p); self.assertNotIn(token,json.dumps(e))
 def test_nobody_else_answers_and_never_their_own_ask(self):
  store.approval_rule_set('approvals_by','maintainers')
  member=self.session('w-'+self.t,['hub-members','proj-a']); maint=self.session('m-'+self.t,['hub-maint','proj-a-maint']); token=self.link(self.wk['id'])
  v=self.mine(member,'me_approval_link',token=token).json(); self.assertEqual(v['state'],'not_yours'); self.assertNotIn('project',v)   # nothing about the ask
  r=self.mine(member,'me_approval_link_decide',token=token,decision='approve'); self.assertEqual(r.status_code,403); self.assertIn('maintainers of that project',r.json()['error'])
  self.assertEqual(self.mine(maint,'me_approval_link',token=token).json()['state'],'waiting')   # still unspent
  own=store.tokens_create('Own laptop '+self.t,self.person('m-'+self.t)); token2=self.link(own['id'],'c.txt')
  v=self.mine(maint,'me_approval_link',token=token2).json(); self.assertEqual(v['state'],'not_yours'); self.assertIn('your own ask',v['why'])
  self.assertEqual(self.mine(maint,'me_approval_link_decide',token=token2,decision='approve').status_code,403)
  self.assertEqual(self.admin('approval_link',token=token2)['state'],'waiting')   # the owner still can
  with store.connect() as c: c.execute("UPDATE sso_sessions SET fresh_until=0")
  r=self.mine(maint,'me_approval_link_decide',token=token,decision='approve'); self.assertEqual(r.status_code,403); self.assertTrue(r.json().get('stepup'))   # a yes needs a fresh sign-in
  self.assertEqual(self.mine(maint,'me_approval_link',token=token).status_code,200)   # reading does not

class AllowLinkPageTests(unittest.TestCase):
 """The pages: the portal's #allow/<token>, a person's me#allow/<token>, the push button, and a sign-in that keeps the place."""
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.server=server; cls.http=TestClient(server.app,raise_server_exceptions=False)
 def test_version(self):
  self.assertGreaterEqual(tuple(map(int,self.server.VERSION.split('.'))),(1,72,0))
 def test_the_portal_opens_the_link_on_approvals(self):
  html=(ROOT/'static/index.html').read_text()
  self.assertLess(html.index('static/js/settings-page.js'),html.index('static/js/allow-link.js')); self.assertLess(html.index('static/js/allow-link.js'),html.index('static/js/route.js'))
  js=(ROOT/'static/js/allow-link.js').read_text()
  for call in ("api('approval_link'","api('approval_link_allow'","api('approval_link_dismiss'","await askYesNo("): self.assertIn(call,js)   # hub 1.226.0: the portal's own question (static/js/ask.js)
  names=set(re.findall(r'^(?:function|const|let|var)\s+([A-Za-z_$][\w$]*)',js,re.M))
  self.assertTrue(names); self.assertEqual({n for n in names if not n.lower().startswith(('allowlink','allow_link'))},set())   # one prefix: the portal's scripts share one namespace
  route=(ROOT/'static/js/route.js').read_text(); self.assertIn("kind==='allow'",route); self.assertIn('allowLinkHash()',route)
 def test_a_persons_page_and_the_push_button(self):
  me=(ROOT/'static/me.html').read_text()
  self.assertIn('id="me-allow-panel"',me); self.assertLess(me.index('static/js/me.js'),me.index('static/js/me-allow.js'))
  js=(ROOT/'static/js/me-allow.js').read_text(); self.assertIn("api('me_approval_link'",js); self.assertIn("api('me_approval_link_decide'",js); self.assertIn('await askYesNo(',js)   # hub 1.226.0: the page's own question
  self.assertIn("'oauth/portal?next='+encodeURIComponent(location.pathname+location.hash)",(ROOT/'static/js/me.js').read_text())
  self.assertIn('js/me-allow.js',self.server._EXTRA_HASH_FILES)
  sw=(ROOT/'static/sw.js').read_text(); self.assertIn("action:'allow'",sw); self.assertIn('ALLOW_RE',sw); self.assertIn("'approvals'",sw)
 def test_the_sign_in_page_keeps_the_place_after_the_hash(self):
  from hubweb import login_creds as lc
  lc._put('portal_login',{'on':True})
  def off():
   with store.connect() as c: c.execute("DELETE FROM login_secrets WHERE kind='portal_login'")
  self.addCleanup(off)
  r=self.http.get('/'); self.assertEqual(r.status_code,401,r.text)
  self.assertIn('keep-place.js',self.http.get('/me').text)
  self.assertIn('<script src="/ai/oauth/assets/keep-place.js"></script>',r.text); self.assertIn('id="sign-in" href="/ai/oauth/portal"',r.text)
  self.assertIn('<noscript><meta http-equiv="refresh"',r.text)   # without scripts the page still moves on
  csp=r.headers['content-security-policy']; self.assertIn("script-src 'self'",csp); self.assertIn("default-src 'none'",csp); self.assertNotIn('unsafe-inline',csp)
  a=self.http.get('/oauth/assets/keep-place.js'); self.assertEqual(a.status_code,200); self.assertIn('javascript',a.headers['content-type'])
  self.assertIn('location.replace',a.text); self.assertIn('encodeURIComponent(p+h)',a.text)
