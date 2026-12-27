"""Invite someone with a link (hub 1.332.0; docs/invite-links.md; hubstore/invites.py, person_passkeys.py, hubweb/invite_web.py, person_keys.py, invite_ops.py): what a link is worth,
who may make and take one back, how the person signs in later, and every way somebody else could try to get in with it. A software authenticator makes real passkeys."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import re, struct, subprocess, urllib.parse
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
import store
from hubstore import invites as inv, person_passkeys as pp
from hubweb import login_creds as lc, oauth_store as o, portal_login as portal, sso_ops
from hub_tests.oauth_cases import CB, pkce
from hub_tests.sso_cases import SSOBase, _cookie
__all__=['InviteLinkTests','InviteSignInTests','InvitePageTests']

def cbor(v):
 def head(kind,n): return bytes([kind<<5|n]) if n<24 else bytes([kind<<5|24,n]) if n<256 else bytes([kind<<5|25])+struct.pack('>H',n)
 if isinstance(v,int): return head(0,v) if v>=0 else head(1,-1-v)
 if isinstance(v,bytes): return head(2,len(v))+v
 if isinstance(v,str): return head(3,len(v.encode()))+v.encode()
 return head(5,len(v))+b''.join(cbor(k)+cbor(x) for k,x in v.items())
class Key:
 """A passkey on a pretend device."""
 def __init__(self): self.key=ec.generate_private_key(ec.SECP256R1()); self.id=os.urandom(32); self.count=0; self.handle=''
 def client(self,kind,challenge,origin=None,**more): return json.dumps(dict(type=kind,challenge=challenge,origin=origin or lc.ORIGIN,**more)).encode()
 def make(self,opts,flags=0x45,rp=None,origin=None,challenge=None,**more):
  n=self.key.public_key().public_numbers(); cose={1:2,3:-7,-1:1,-2:n.x.to_bytes(32,'big'),-3:n.y.to_bytes(32,'big')}; self.handle=opts['user_id']
  auth=hashlib.sha256((rp or lc.RP_ID).encode()).digest()+bytes([flags])+struct.pack('>I',0)+bytes(16)+struct.pack('>H',len(self.id))+self.id+cbor(cose)
  return dict(ask=opts['ask'],id=lc.b64u(self.id),client_data_json=lc.b64u(self.client('webauthn.create',challenge or opts['challenge'],origin)),attestation_object=lc.b64u(cbor({'fmt':'none','attStmt':{},'authData':auth})),**more)
 def sign(self,opts,flags=5,rp=None,origin=None,challenge=None,signer=None,handle=None,count=None,kind='webauthn.get'):
  auth=hashlib.sha256((rp or lc.RP_ID).encode()).digest()+bytes([flags])+struct.pack('>I',self.count if count is None else count); cd=self.client(kind,challenge or opts['challenge'],origin)
  sig=(signer or self).key.sign(auth+hashlib.sha256(cd).digest(),ec.ECDSA(hashes.SHA256()))
  return dict(ask=opts['ask'],id=lc.b64u(self.id),client_data_json=lc.b64u(cd),authenticator_data=lc.b64u(auth),signature=lc.b64u(sig),user_handle=self.handle if handle is None else handle)

class InviteBase(SSOBase):
 def setUp(self):
  super().setUp(); self.said=[]
  for f in ('alert_people','alert_person_new'):
   for m in (inv,sso_ops.invite_ops.store):
    if hasattr(m,f): p=unittest.mock.patch.object(m,f,lambda *a: self.said.append(a)); p.start(); self.addCleanup(p.stop)
  self.admin('invites_set',on=True)
 def tearDown(self):
  with store.connect() as c:
   for t in ('invite_links','person_passkeys','person_ceremonies','hub_admins','login_passkeys'): c.execute(f'DELETE FROM {t}')
   c.execute("DELETE FROM meta WHERE key='invite_links_on'"); c.execute("DELETE FROM login_secrets WHERE kind IN ('portal_login','register_window')")
  super().tearDown()
 def bad(self,op,why,status=400,**args):
  r=self.http.post('/api/rpc',json=dict(op=op,args=args),headers=self.web); self.assertEqual(r.status_code,status,r.text); self.assertRegex(r.json()['error'],why)
 def post(self,path,cookie=None,origin=lc.ORIGIN,**body):
  h={'X-Real-IP':self.ip,**({'Origin':origin} if origin else {}),**({'Cookie':f'{portal.COOKIE}={cookie}'} if cookie else {})}
  return self.http.post('/oauth/'+path,json=body,headers=h)
 def link(self,name=None,**args):
  r=self.admin('invite_link_make',**(dict(name=name or 'Sam '+self.t) if 'user' not in args else {}),**args); return r,r['url'].split('#')[1]
 def join(self,made,token,key=None,code=None,cookie=None):
  key=key or Key(); r=self.post('invite/begin',invite=token,code=made['digits'] if code is None else code); self.assertEqual(r.status_code,200,r.text)
  return key,self.post('invite/finish',cookie=cookie,**key.make(r.json(),invite=token,label='Phone'))
 def joined(self,name=None,**args):
  made,token=self.link(name,**args); key,r=self.join(made,token); self.assertEqual(r.status_code,200,r.text); cookie,sc=_cookie(r,portal.COOKIE); self.assertIn('SameSite=strict',sc); self.assertIn('HttpOnly',sc); self.assertIn('Secure',sc)
  return made,key,cookie
 def sign_in(self,key,cookie=None,begin=None,**over):
  r=self.post('person/begin',cookie=cookie,**(begin or {})); self.assertEqual(r.status_code,200,r.text); return self.post('person/finish',cookie=cookie,**key.sign(r.json(),**over))
 def own(self):
  """The hub's own account has a way to sign in."""
  with store.connect() as c: c.execute('INSERT INTO login_passkeys(id,label,cred_id,public_key,created) VALUES(?,?,?,?,?)',('own'+self.t,'own','x'+self.t,'x',time.time()))
 def out(self,cookie): self.assertIn(self.me(cookie,'me_info').status_code,(401,403))   # signed out
 def refused(self,r,status,why='',trail=''):
  self.assertEqual(r.status_code,status,r.text); self.assertRegex(r.json()['error_description'],why or '.'); self.assertIsNone(_cookie(r,portal.COOKIE)[0])
  if trail: self.assertRegex(json.dumps(store.audit_trail_list(outcome='refused',limit=5)['entries']),trail)

class InviteLinkTests(InviteBase):
 def test_off_until_the_hub_account_turns_it_on_and_off_again_ends_everything(self):
  made,key,cookie=self.joined(); open_,token=self.link('Ines '+self.t); self.assertEqual(self.me(cookie,'me_info').status_code,200)
  self.admin('invites_set',on=False)
  self.out(cookie); self.refused(self.post('invite/look',invite=token),404,'does not work any more','invite links or the portal')
  self.assertEqual(self.http.get('/oauth/person').status_code,404); self.assertNotIn('your own passkey',self.http.get('/oauth/portal').text); self.bad('invite_link_make','off',name='New '+self.t)
  self.admin('invites_set',on=True)
  self.refused(self.post('invite/look',invite=token),404,'does not work any more'); self.assertEqual({l['name']:l['state'] for l in self.admin('invites_get')['links']},{'Ines '+self.t:'ended','Sam '+self.t:'used'})
  self.assertEqual(self.sign_in(key).status_code,200)   # the passkey was kept
  store.hub_mode_set('single',confirm=True); self.bad('invites_set','more than one person',on=True); self.assertEqual(self.sign_in_status(),404)
 def sign_in_status(self): return self.post('person/begin').status_code
 def test_it_needs_portal_sign_in(self):
  self.admin('invites_set',on=False); lc._put('portal_login',{'on':False}); portal.invalidate_cache(); self.bad('invites_set','portal sign-in first',on=True); self.assertFalse(self.admin('invites_get')['portal_login'])
 def test_a_link_lets_one_person_in_once_with_what_was_chosen(self):
  made,token=self.link(role='member',projects=[dict(project=self.p,role='viewer')],hours=1)
  self.assertTrue(made['url'].startswith(o.ISSUER+'/oauth/invite#')); self.assertGreaterEqual(len(token),43); self.assertRegex(made['digits'],r'^\d{6}$'); self.assertAlmostEqual(made['expires'],time.time()+3600,delta=20)
  with store.connect() as c: row=json.dumps([tuple(r) for r in c.execute('SELECT * FROM invite_links')])
  self.assertNotIn(token,row); self.assertNotIn(made['digits'],row); self.assertNotIn(token,json.dumps(self.admin('invites_get')))
  look=self.post('invite/look',invite=token).json(); self.assertEqual((look['name'],look['by'],look['role'],look['projects'],look['code'],look['here']),('Sam '+self.t,'the hub account','member',1,True,'')); self.assertNotIn(self.p,json.dumps(look))
  key,r=self.join(made,token); self.assertEqual(r.json()['redirect'],o.ISSUER+'/me'); cookie=_cookie(r,portal.COOKIE)[0]
  me=self.me(cookie,'me_info').json(); self.assertEqual((me['name'],[(p['project'],p['effective']) for p in me['projects']],me['identities'][0]['name']),('Sam '+self.t,[(self.p,'viewer')],'Passkey'))
  self.assertEqual(self.me(cookie,'people_list').status_code,400)   # a person's page, never the owner's portal
  self.refused(self.post('invite/look',invite=token),404,'does not work any more','link is used'); self.refused(self.post('invite/begin',invite=token,code=made['digits']),403,'does not work any more')
  self.assertTrue(any(a[0]=='Invite accepted' for a in self.said)); self.assertTrue(store.audit_trail_list(op='invite_joined',limit=5)['entries'])
  self.assertNotIn(token,json.dumps(store.audit_trail_list(limit=60)))
 def test_a_made_up_ended_or_withdrawn_link_says_the_same(self):
  made,token=self.link(); words=set()
  for t in ('','x',token[:-1]+('A' if token[-1]!='A' else 'B'),'a'*43,None,['x'],{'a':1},'é'*43):
   r=self.post('invite/look',invite=t); self.assertEqual(r.status_code,404,r.text); words.add(r.json()['error_description'])
  self.admin('invite_link_withdraw',id=made['id']); r=self.post('invite/look',invite=token); words.add(r.json()['error_description']); self.assertEqual(words,{inv.INV_GONE}); self.bad('invite_link_withdraw','not open',id=made['id'])
  made,token=self.link('Ines '+self.t)
  with store.connect() as c: c.execute('UPDATE invite_links SET expires=? WHERE id=?',(time.time()-1,made['id']))
  self.refused(self.post('invite/begin',invite=token,code=made['digits']),403,'does not work any more','the link ended'); self.assertEqual(self.admin('invites_get')['links'][0]['state'],'expired')
 def test_a_forwarded_link_needs_the_code_and_five_wrong_ones_end_it(self):
  made,token=self.link(); wrong=f"{(int(made['digits'])+1)%10**6:06d}"
  for left in (4,3,2,1): self.refused(self.post('invite/begin',invite=token,code=wrong),403,f'{left} tr')
  with store.connect() as c: self.assertEqual(c.execute('SELECT COUNT(*) FROM person_ceremonies').fetchone()[0],0)
  self.refused(self.post('invite/begin',invite=token,code=''),403,'last try','the last try'); self.refused(self.post('invite/begin',invite=token,code=made['digits']),403,'does not work any more')
  self.assertEqual(self.admin('invites_get')['links'][0]['state'],'locked'); self.assertTrue(any(a[0]=='Invite link ended' for a in self.said))
  made,token=self.link(user=made['user']); _,r=self.join(made,token,code=made['digits'][:3]+' '+made['digits'][3:]); self.assertEqual(r.status_code,200)   # the same person, a new link, the code as it is shown
 def test_tries_at_the_same_moment_are_all_counted(self):
  made,token=self.link(); wrong=f"{(int(made['digits'])+1)%10**6:06d}"
  def go(_):
   try: inv.invite_code(token,wrong); return 'in'
   except inv.InviteRefused: return 'no'
  with concurrent.futures.ThreadPoolExecutor(8) as pool: self.assertEqual(set(pool.map(go,range(12))),{'no'})
  with store.connect() as c: r=c.execute('SELECT fails,state FROM invite_links WHERE id=?',(made['id'],)).fetchone()
  self.assertEqual((r['fails'],r['state']),(5,'locked'))
 def test_two_browsers_at_once_and_only_one_is_in(self):
  made,token=self.link(); keys=[Key(),Key()]; opts=[self.post('invite/begin',invite=token,code=made['digits']).json() for _ in keys]
  with concurrent.futures.ThreadPoolExecutor(2) as pool: got=list(pool.map(lambda x:self.post('invite/finish',**x[0].make(x[1],invite=token)).status_code,zip(keys,opts)))
  self.assertEqual(sorted(got),[200,403]); self.assertEqual(len(self.admin('invites_get')['people'][[p['id'] for p in self.admin('invites_get')['people']].index(made['user'])]['passkeys']),1)
 def test_this_is_not_me_ends_it(self):
  made,token=self.link(); self.assertEqual(self.post('invite/refuse',invite=token).status_code,200); self.refused(self.post('invite/look',invite=token),404); self.assertTrue(any('wrong person' in a[0] for a in self.said))
 def test_a_passkey_question_answers_only_its_own_link(self):
  a,ta=self.link(); b,tb=self.link('Ines '+self.t,code=False); self.assertEqual(b['digits'],'')
  opts=self.post('invite/begin',invite=tb,code='').json(); k=Key()
  self.refused(self.post('invite/finish',**k.make(opts,invite=ta)),403,'does not work any more','made for another invite')   # Ines's question, Sam's link
  self.refused(self.post('invite/finish',**k.make(opts,invite=tb)),403,'took too long')   # used up by that
  add=dict(self.post('invite/begin',invite=tb).json())
  for over in (dict(flags=0x41),dict(rp='evil.test'),dict(origin='https://evil.test'),dict(challenge='AAAA'),dict(flags=0x05)):
   opts=self.post('invite/begin',invite=tb).json(); body={**k.make(opts,**over),'invite':tb}; self.refused(self.post('invite/finish',**body),403)
  for junk in ({},dict(id=5),dict(id='x',client_data_json='e30',attestation_object='oA'),dict(attestation_object='')):
   opts=self.post('invite/begin',invite=tb).json(); self.refused(self.post('invite/finish',**{**k.make(opts),'invite':tb,**junk}) if junk else self.post('invite/finish',invite=tb,ask=opts['ask']),403)
  self.assertEqual(self.post('invite/finish',**k.make(add,invite=tb)).status_code,200)   # nothing of that used the link up
 def test_only_the_hubs_own_page_may_post(self):
  made,token=self.link()
  for origin in (None,'https://evil.test','null'):
   for path in ('invite/look','invite/begin','invite/finish','invite/refuse','person/begin','person/finish'): self.assertEqual(self.post(path,origin=origin,invite=token).status_code,403,path)
  self.assertEqual(self.post('invite/look',invite=token).status_code,200); self.assertEqual(self.post('invite/look',invite=token,pad='x'*70000).status_code,413)
 def test_what_a_link_may_be(self):
  for why,args in (('hours',dict(name='A'+self.t,hours=2)),('hours',dict(name='A'+self.t,hours=True)),('Give the name',dict()),('Give the name',dict(name='A',user='u_1')),('role must be',dict(name='A'+self.t,role='owner')),('role must be',dict(name='A'+self.t,projects=[dict(project=self.p,role='boss')])),
   ('[Nn]o such|not found|Unknown',dict(name='A'+self.t,projects=[dict(project='nope',role='member')])),('No such person',dict(user='u_nope'))): self.bad('invite_link_make',why,**args)
  self.assertNotIn('A'+self.t,[p['name'] for p in self.admin('people_list')['people']])   # refused as a whole
  made,_=self.link(); self.bad('invite_link_make','already on this hub',name=made['name'])
  with unittest.mock.patch.object(inv,'INV_OPEN_MAX',1): self.bad('invite_link_make','links are open',name='B'+self.t)
 def test_lost_passkey_forgets_the_old_one_before_the_link_is_sent(self):
  made,key,cookie=self.joined(); asked=self.admin('invite_link_make',user=made['user']); self.assertEqual((asked['state'],asked['passkeys']),('confirm',1)); self.assertNotIn('url',asked); self.assertEqual(self.me(cookie,'me_info').status_code,200)
  new,token=self.link(user=made['user'],confirm=True); self.assertEqual((new['forgotten'],new['kind']),(1,'passkey')); self.out(cookie); self.refused(self.sign_in(key),403,'does not know that passkey')
  newer,t2=self.link(user=made['user']); self.refused(self.post('invite/look',invite=token),404); k2,r=self.join(newer,t2); self.assertEqual(r.status_code,200); self.assertEqual(self.sign_in(k2).status_code,200)
  self.bad('invite_link_make','change',user=made['user'],projects=[dict(project=self.p,role='member')],confirm=True)
 def test_disabled_offboarded_and_the_provider_shut_the_link_and_the_passkey(self):
  made,key,cookie=self.joined(); u=made['user']; other,t2=self.link('Ines '+self.t)
  self.admin('person_set',id=u,disabled=True); self.out(cookie); self.refused(self.sign_in(key),403,'cannot sign in','turned off'); self.bad('invite_link_make','turned off',user=u)
  self.admin('person_set',id=u,disabled=False); self.assertEqual(self.sign_in(key).status_code,200)
  self.admin('person_set',id=other['user'],disabled=True); self.admin('person_set',id=other['user'],disabled=False); self.refused(self.post('invite/look',invite=t2),404)   # turned on again, and the link stays shut
  again,t3=self.link(user=other['user']); plan=self.admin('person_offboard',id=other['user'])['plan']; self.assertEqual(plan['links'],1); self.admin('person_offboard',id=other['user'],confirm=True); self.refused(self.post('invite/look',invite=t3),404)
  cookie=_cookie(self.sign_in(key),portal.COOKIE)[0]
  with store.connect() as c: c.execute('INSERT INTO sso_identities VALUES(?,?,?,?,?,?)',(self.prov['id'],'s-'+self.t,u,'',time.time(),time.time()))
  self.out(cookie); self.refused(self.sign_in(key),403,'cannot sign in','sign-in provider'); self.bad('invite_link_make','sign-in provider',user=u,confirm=True)
  self.admin('person_offboard',id=u,confirm=True)
  with store.connect() as c: self.assertEqual(c.execute('SELECT COUNT(*) FROM person_passkeys WHERE user=?',(u,)).fetchone()[0],0)
 def test_somebody_provisioning_made_gets_no_link(self):
  u=self.admin('person_add',name='Prov '+self.t)['id']
  with store.connect() as c: c.execute('INSERT INTO scim_users(user,user_name,external_id,data,active,created,updated) VALUES(?,?,?,?,1,?,?)',(u,'p@'+self.t,'','{}',1,1))
  self.addCleanup(lambda: self.gone(u)); self.bad('invite_link_make','identity provider',user=u)
 def gone(self,u):
  with store.connect() as c: c.execute('DELETE FROM scim_users WHERE user=?',(u,))
 def test_who_may(self):
  made,key,cookie=self.joined(); u=made['user']; other,_=self.link('Ines '+self.t)
  for role,ok in (('auditor',()),('security',('invite_link_withdraw',)),('people',('invite_link_withdraw','person_passkey_remove')),('owner',('invite_link_withdraw','person_passkey_remove','invite_link_make'))):
   self.admin('admin_role_set',user=u,role=role,confirm=True); cookie=_cookie(self.sign_in(key),portal.COOKIE)[0]; self.assertEqual(self.me(cookie,'invites_get').status_code,200,role)
   self.assertEqual(self.me(cookie,'invites_set',on=False).status_code,403); 
   for op,args in (('invite_link_make',dict(name=f'X {role} '+self.t)),('invite_link_withdraw',dict(id='nope')),('person_passkey_remove',dict(user=other['user']))):
    r=self.me(cookie,op,**args); self.assertEqual(r.status_code==403,op not in ok,(role,op,r.text))
  mine=[l for l in self.admin('invites_get')['links'] if l['name']=='X owner '+self.t][0]; self.assertIn('co-owner',mine['by']); self.assertEqual(self.me(cookie,'invite_link_make',user=u).status_code,403)   # never for oneself
  r=self.me(cookie,'invite_link_make',name='Y '+self.t); tok=r.json()['url'].split('#')[1]; self.assertEqual(self.post('invite/look',invite=tok).status_code,200)
  with store.connect() as c: c.execute('UPDATE sso_sessions SET fresh_until=0')
  self.assertTrue(self.me(cookie,'invite_link_make',name='Z '+self.t).json()['stepup'])
  boss,_=self.link(user=other['user'],code=False); self.admin('admin_role_set',user=other['user'],role='owner'); self.admin('admin_role_set',user=u,role='people',confirm=True); self.refused(self.post('invite/look',invite=tok),404,'','link is ended'); self.admin('admin_role_set',user=u,role='owner'); self.refused(self.post('invite/look',invite=tok),404); self.admin('admin_role_set',user=u,role='people',confirm=True)
  self.assertEqual(self.me(cookie,'invite_link_withdraw',id=boss['id']).status_code,403)   # a narrower admin never on an owner's link
 def test_a_backup_brings_no_open_link_back(self):
  from hubstore import start_from
  path=os.path.join(tempfile.mkdtemp(),'hub.db'); c=sqlite3.connect(path); start_from._end_invites(path)   # one from before the feature
  c.execute("CREATE TABLE invite_links(state TEXT,ended REAL,why TEXT,code TEXT)"); c.execute("INSERT INTO invite_links VALUES('open',NULL,'','x'),('used',5,'','')"); c.commit(); start_from._end_invites(path)
  self.assertEqual([tuple(r)[0::3] for r in c.execute('SELECT * FROM invite_links')],[('ended',''),('used','')]); c.close()
 def test_it_shows_among_what_is_open_to_the_outside(self):
  made,_=self.link(); d=[x for x in self.admin('open_doors')['doors'] if x['kind']=='invite'][0]; self.assertEqual((d['name'],d['state'],d['close']['op']),('Invite for Sam '+self.t,'open','invite_link_withdraw')); self.assertNotIn(made['url'].split('#')[1],json.dumps(d))
  self.admin(d['close']['op'],**d['close']['args']); self.assertEqual([x for x in self.admin('open_doors')['doors'] if x['kind']=='invite'],[])   # closed by its own operation, as open_doors_cases.py asks of every kind

class InviteSignInTests(InviteBase):
 def test_signing_in_later(self):
  made,key,_=self.joined(); page=self.http.get('/oauth/portal').text; self.assertIn('Sign in with your own passkey',page); self.assertIn('sso-start?p=hub%3Apasskey',page)
  r=self.http.get('/oauth/sso-start?p=hub%3Apasskey&next=/ai/me%23me-keys-h'); self.assertEqual((r.status_code,r.headers['location']),(302,o.ISSUER+'/oauth/person?next=%2Fai%2Fme%23me-keys-h')); self.assertEqual(self.http.get('/oauth/person').status_code,200)
  opts=self.post('person/begin').json(); self.assertEqual(opts['allow'],[])   # nobody is named before the passkey answers
  r=self.sign_in(key,begin=dict(next='/ai/me#me-keys-h')); self.assertEqual(r.json()['redirect'],lc.ORIGIN+'/ai/me#me-keys-h'); self.assertEqual(self.me(_cookie(r,portal.COOKIE)[0],'me_info').json()['name'],made['name'])
  for nxt in ('https://evil.test/','//evil.test','/ai//evil.test','/other'): self.assertEqual(self.sign_in(key,begin=dict(next=nxt)).json()['redirect'],o.ISSUER+'/me')
  self.assertEqual(self.sign_in(key,begin=dict(next='/ai/#settings')).json()['redirect'],o.ISSUER+'/me')   # the portal is not theirs
  got=store.audit_trail_list(op='sign_in',limit=3)['entries'][0]; self.assertIn('own passkey',json.dumps(got))
 def test_every_wrong_answer_is_refused(self):
  made,key,_=self.joined(); stranger=Key()
  for over in (dict(flags=1),dict(flags=4),dict(rp='evil.test'),dict(origin='https://evil.test'),dict(challenge='AAAA'),dict(signer=stranger),dict(handle=lc.b64u(b'p:u_other')),dict(kind='webauthn.create')): self.refused(self.sign_in(key,**over),403)
  self.refused(self.sign_in(stranger),403,'does not know')
  opts=self.post('person/begin').json(); self.assertEqual(self.post('person/finish',**key.sign(opts)).status_code,200); self.refused(self.post('person/finish',**key.sign(opts)),403,'took too long')   # once
  opts=self.post('person/begin').json()
  with store.connect() as c: c.execute('UPDATE person_ceremonies SET expires=0')
  self.refused(self.post('person/finish',**key.sign(opts)),403,'took too long')
  self.assertEqual(self.sign_in(key,count=7).status_code,200); self.refused(self.sign_in(key,count=7),403); self.refused(self.sign_in(key,count=0),403); self.assertEqual(self.sign_in(key,count=8).status_code,200)
  opts=self.post('invite/begin',**dict(zip(('code','invite'),[self.link('Ines '+self.t,code=False)[0]['digits'],'']))); self.assertEqual(opts.status_code,403)
 def test_the_hub_accounts_passkey_and_a_persons_never_mix(self):
  with store.connect() as c: c.execute('DELETE FROM login_passkeys')
  made,key,cookie=self.joined(); b=Key()
  with store.connect() as c: c.execute('INSERT INTO login_passkeys(id,label,cred_id,public_key,created) VALUES(?,?,?,?,?)',('own'+self.t,'own',lc.b64u(b.id),'x',time.time()))
  new,token=self.link('Ines '+self.t); _,r=self.join(new,token,b); self.refused(r,403,'already used'); self.assertEqual(self.post('invite/look',invite=token).status_code,200); _,r=self.join(new,token,key); self.refused(r,403,'already used')
  self.refused(self.sign_in(b),403,'does not know'); self.assertFalse(lc.passkey_verify('c',lc.b64u(key.id),'','',''))
 def test_confirming_it_is_you(self):
  made,key,cookie=self.joined(); other,k2,c2=self.joined('Ines '+self.t)
  with store.connect() as c: c.execute('UPDATE sso_sessions SET fresh_until=0')
  r=self.me(cookie,'me_key_create',label='Laptop'); self.assertEqual(r.status_code,403); self.assertEqual(r.json()['url'],o.ISSUER+'/oauth/sso-start?p=hub%3Apasskey&stepup=1')
  page=self.http.get('/oauth/person?stepup=1&next=/ai/me',headers={'Cookie':f'{portal.COOKIE}={cookie}'}); self.assertIn(made['name'],page.text); self.assertEqual(self.http.get('/oauth/person?stepup=1').status_code,401)
  opts=self.post('person/begin',cookie=cookie,stepup=True).json(); self.assertEqual(opts['allow'],[lc.b64u(key.id)]); self.refused(self.post('person/finish',cookie=cookie,**k2.sign(opts)),403,'somebody else'); self.assertEqual(self.me(cookie,'me_key_create',label='Laptop').status_code,403)
  r=self.sign_in(key,cookie,begin=dict(stepup=True,next='/ai/me')); self.assertEqual(r.json()['redirect'],lc.ORIGIN+'/ai/me'); self.assertEqual(self.me(cookie,'me_key_create',label='Laptop').status_code,200); self.assertEqual(self.me(c2,'me_key_create',label='x').status_code,403)
  self.refused(self.post('person/begin',stepup=True),403,'session ended')
 def test_connecting_an_app_as_yourself(self):
  made,key,_=self.joined(projects=[dict(project=self.p,role='viewer')]); portal.connector_window_open()
  client=self.http.post('/oauth/register',json=dict(client_name='Claude <b>',redirect_uris=[CB])).json(); verifier,challenge=pkce()
  page=self.http.get('/oauth/authorize',params=dict(response_type='code',client_id=client['client_id'],redirect_uri=CB,code_challenge=challenge,code_challenge_method='S256',state='st',resource=o.RESOURCE)).text; rid=re.search(r'data-req="([^"]+)"',page)[1]
  r=self.http.get(self.http.get('/oauth/sso-start',params=dict(p=store.PASSKEY,req=rid)).headers['location'].replace(o.ISSUER,'')); self.assertIn('Claude &lt;b&gt;',r.text); self.assertIn(urllib.parse.urlsplit(CB).netloc,r.text)
  back=self.sign_in(key,begin=dict(req=rid)); self.assertIsNone(_cookie(back,portal.COOKIE)[0]); q=urllib.parse.parse_qs(urllib.parse.urlsplit(back.json()['redirect']).query); self.assertEqual(q['state'],['st'])
  tok=self.http.post('/oauth/token',data=dict(grant_type='authorization_code',client_id=client['client_id'],client_secret=client.get('client_secret',''),code=q['code'][0],redirect_uri=CB,code_verifier=verifier)).json(); self.assertIn('access_token',tok,tok)
  self.assertIn('Connector: '+client['client_name'],[k['label'] for k in [p for p in self.admin('people_list')['people'] if p['id']==made['user']][0]['keys']])   # a key of theirs, never the owner's
  self.refused(self.post('person/begin',req=rid),403,'expired'); self.refused(self.post('person/begin',req=['x']),403,'expired')
 def test_a_second_passkey_and_taking_one_away(self):
  made,key,cookie=self.joined(); s=self.me(cookie,'me_passkeys').json(); self.assertTrue(s['shown']); self.assertEqual([k['label'] for k in s['passkeys']],['Phone']); self.assertEqual(self.me(cookie,'me_passkey_remove',id=s['passkeys'][0]['id']).status_code,400)
  k2=Key(); opts=self.me(cookie,'me_passkey_options').json(); self.assertEqual(opts['exclude'],[lc.b64u(key.id)]); s=self.me(cookie,'me_passkey_add',label='  Tablet ',answer=k2.make(opts)).json(); self.assertEqual([k['label'] for k in s['passkeys']],['Phone','Tablet'])
  self.assertEqual(self.me(cookie,'me_passkey_add',label='x',answer=Key().make(opts)).status_code,400); self.assertEqual(self.me(cookie,'me_passkey_add',label='x',answer=None).status_code,400); self.assertEqual(self.sign_in(k2).status_code,200)
  other,k3,c3=self.joined('Ines '+self.t); opts=self.me(cookie,'me_passkey_options').json(); self.assertEqual(self.me(c3,'me_passkey_add',label='x',answer=Key().make(opts)).status_code,400)   # Sam's question on Ines's page
  self.assertEqual(self.me(c3,'me_passkey_remove',id=s['passkeys'][0]['id']).status_code,400)
  self.assertEqual(self.me(cookie,'me_passkey_remove',id=s['passkeys'][0]['id']).status_code,200); self.out(cookie); self.refused(self.sign_in(key),403); self.assertEqual(self.sign_in(k2).status_code,200)
  with store.connect() as c: c.execute('UPDATE sso_sessions SET fresh_until=0')
  self.assertTrue(self.me(c3,'me_passkey_options').json()['stepup'])
  team=self.session('sso-'+self.t,name='Team '+self.t); self.assertFalse(self.me(team,'me_passkeys').json()['shown']); self.assertEqual(self.me(team,'me_passkey_options').status_code,403)   # their provider signs them in
 def test_an_owner_forgets_a_persons_passkeys(self):
  made,key,cookie=self.joined(); self.admin('person_passkey_remove',user=made['user']); self.out(cookie); self.refused(self.sign_in(key),403); self.bad('person_passkey_remove','no such passkey',user=made['user'])
 def test_joining_signs_out_whoever_was_there(self):
  made,key,cookie=self.joined(); new,token=self.link('Ines '+self.t); h={'X-Real-IP':self.ip,'Origin':lc.ORIGIN,'Cookie':f'{portal.COOKIE}={cookie}'}
  self.assertEqual(self.http.post('/oauth/invite/look',json=dict(invite=token),headers=h).json()['here'],made['name']); _,r=self.join(new,token,cookie=cookie); self.out(cookie); self.assertEqual(self.me(_cookie(r,portal.COOKIE)[0],'me_info').json()['name'],new['name'])
  own=portal.create_session(); new,token=self.link('Lee '+self.t); self.assertIn('own account',self.post('invite/look',cookie=own,invite=token).json()['here'])
 def test_a_co_owner_counts_as_one_who_can_sign_in(self):
  made,key,cookie=self.joined(); self.admin('admin_role_set',user=made['user'],role='owner'); a=[x for x in self.admin('admins_list')['admins'] if x['user']==made['user']][0]; self.assertTrue(a['can_sign_in'])
  self.assertEqual(self.sign_in(key).json()['redirect'],o.ISSUER+'/'); self.own(); self.admin('person_passkey_remove',user=made['user']); a=[x for x in self.admin('admins_list')['admins'] if x['user']==made['user']][0]; self.assertFalse(a['can_sign_in'])
 def test_a_call_held_back_since_before_the_way_in_was_taken_finds_nobody(self):
  made,key,cookie=self.joined(); opts=self.me(cookie,'me_passkey_options').json()
  with store.connect() as c: old=c.execute('SELECT key FROM sso_sessions WHERE user=?',(made['user'],)).fetchone()['key']
  new,token=self.link(user=made['user'],confirm=True); k2,r=self.join(new,token); self.assertEqual(r.status_code,200)   # the person is back, and somebody still holds calls of the old browser
  for op,args in (('me_passkeys',{}),('me_passkey_options',{}),('me_passkey_add',dict(label='x',answer=Key().make(opts))),('me_passkey_remove',dict(id='x')),('me_key_create',dict(label='x'))):
   with self.assertRaises((store.Forbidden,ValueError)): sso_ops.PERSON[op](device_id=old,**args)
  self.assertEqual(len(pp.pk_creds(made['user'])),1)
  cookie=_cookie(r,portal.COOKIE)[0]; real=self.server.sso_web.person_auth; seen=[]   # the Guard saw a session, and by the time the body is here it is gone
  def gone(h):
   seen.append(1); return real(h) if len(seen)==1 else None
  with unittest.mock.patch.object(self.server.sso_web,'person_auth',gone): self.assertEqual(self.me(cookie,'me_key_create',label='x').status_code,401)
 def test_a_passkey_taken_away_while_it_signs_in_gives_nothing(self):
  made,key,cookie=self.joined(); row=pp.pk_find(lc.b64u(key.id)); real=store.sso_session_create
  def late(*a,**k): self.admin('person_passkey_remove',user=made['user']); return real(*a,**k)
  with unittest.mock.patch.object(store,'sso_session_create',late): self.refused(self.sign_in(key),403,'any more')
  with store.connect() as c: self.assertEqual(c.execute('SELECT COUNT(*) FROM sso_sessions WHERE user=?',(made['user'],)).fetchone()[0],0)
  new,token=self.link(user=made['user'])
  with unittest.mock.patch.object(store,'sso_session_create',late): _,r=self.join(new,token); self.refused(r,403,'any more')
 def test_moving_to_the_provider_is_for_good(self):
  made,key,cookie=self.joined(); again,tok=self.link('Ines '+self.t); self.admin('sso_invite',user=made['user'],provider=self.prov['id'],email='s'+self.t+'@x.test'); self.assertEqual(self.sign_in(key).status_code,200)
  team=self.session('sub'+self.t,email='s'+self.t+'@x.test'); self.assertEqual(self.me(team,'me_info').json()['user'],made['user']); self.out(cookie); self.refused(self.sign_in(key),403,'does not know')
  self.admin('sso_identity_remove',user=made['user'],provider=self.prov['id']); self.refused(self.sign_in(key),403,'does not know')   # unlinking brings no old passkey back
 def test_an_app_approved_a_moment_before_gets_no_key(self):
  for how in ('forget','offboard'):
   made,key,_=self.joined(f'{how} '+self.t); portal.connector_window_open(); client=self.http.post('/oauth/register',json=dict(client_name='App',redirect_uris=[CB])).json(); verifier,challenge=pkce()
   page=self.http.get('/oauth/authorize',params=dict(response_type='code',client_id=client['client_id'],redirect_uri=CB,code_challenge=challenge,code_challenge_method='S256',state='st',resource=o.RESOURCE)).text; rid=re.search(r'data-req="([^"]+)"',page)[1]
   code=urllib.parse.parse_qs(urllib.parse.urlsplit(self.sign_in(key,begin=dict(req=rid)).json()['redirect']).query)['code'][0]
   if how=='forget': self.admin('person_passkey_remove',user=made['user'])
   else: self.admin('person_offboard',id=made['user'],confirm=True)
   r=self.http.post('/oauth/token',data=dict(grant_type='authorization_code',client_id=client['client_id'],client_secret=client.get('client_secret',''),code=code,redirect_uri=CB,code_verifier=verifier)); self.assertEqual(r.status_code,400,r.text)   # offboarding made it the hub account's own key before 1.332.0
 def test_the_last_owner_who_can_sign_in_keeps_a_way_in(self):
  made,key,cookie=self.joined(); self.admin('admin_role_set',user=made['user'],role='owner'); cookie=_cookie(self.sign_in(key),portal.COOKIE)[0]
  with store.connect() as c: c.execute("DELETE FROM login_secrets WHERE kind IN ('password','totp')")
  self.bad('person_passkey_remove','lock everyone out',user=made['user']); self.bad('invite_link_make','lock everyone out',user=made['user'],confirm=True); self.assertEqual(self.me(cookie,'person_passkey_remove',user=made['user']).status_code,403); self.assertEqual(self.sign_in(key).status_code,200)
  self.own(); self.bad('invite_link_make','asks for the code',user=made['user'],code=False,confirm=True); got=self.admin('invite_link_make',user=made['user']); self.assertIn('hub admin',got['confirm']); self.admin('person_passkey_remove',user=made['user'])
 def test_what_cannot_be_read_is_refused(self):
  made,key,_=self.joined(); h={'X-Real-IP':self.ip,'Origin':lc.ORIGIN,'Content-Type':'application/json'}
  half=chr(92)+'ud800'+'a'*30   # half of a character, as only a script sends it
  for path,raw in (('invite/look','{"invite":"%s"}'%half),('invite/refuse','{"invite":"%s"}'%half),('person/finish','{"ask":"%s"}'%half),('person/begin','{"req":"%s"}'%half),('person/begin','['*20000),('invite/look','[]'),('invite/begin','nope')):
   r=self.http.post('/oauth/'+path,content=raw,headers=h); self.assertIn(r.status_code,(400,403,404),path+raw[:30]+r.text)
  opts=self.post('person/begin').json(); self.refused(self.post('person/finish',ask=opts['ask'],id=lc.b64u(key.id),client_data_json=lc.b64u(b'['*9000),authenticator_data='AA',signature='AA'),403)
 def test_the_questions_kept_are_few(self):
  with unittest.mock.patch.object(pp,'PK_ASKS_MAX',5):
   ask,_=pp.pk_ask('join','u','l')
   for _ in range(9): pp.pk_ask('portal')
  with store.connect() as c: self.assertEqual(c.execute("SELECT COUNT(*) FROM person_ceremonies WHERE purpose='portal'").fetchone()[0],5)
  self.assertTrue(pp.pk_answered(ask,('join',)))   # strangers asking to sign in never push out somebody's invite

class InvitePageTests(InviteBase):
 def test_the_page_is_the_same_for_everyone_and_uses_nothing_up(self):
  made,token=self.link(); a=self.http.get('/oauth/invite'); self.assertEqual(a.status_code,200); self.assertEqual(a.headers['cache-control'],'no-store'); self.assertIn("default-src 'none'",a.headers['content-security-policy']); self.assertEqual(a.headers['referrer-policy'],'no-referrer')
  self.assertNotIn(made['name'],a.text); self.assertNotIn('<script>',a.text); self.assertIn('[hidden]{display:none!important}',self.http.get('/oauth/assets/consent.css').text); self.assertIn('assets/person-passkey.js',a.text); self.assertEqual(self.http.get('/oauth/assets/person-passkey.js').status_code,200); self.assertIsNone(self.admin('invites_get')['links'][0]['opened'])
  self.admin('invites_set',on=False); self.assertEqual(self.http.get('/oauth/invite').text,a.text)
 def test_the_use_notice_comes_first(self):
  with unittest.mock.patch.object(store,'signin_notice',lambda: dict(title='Use notice',text='Only for work.',accept=True)):
   self.assertIn('Only for work.',self.http.get('/oauth/invite').text); self.assertEqual(self.http.get('/oauth/person').status_code,302)
 @unittest.skipUnless(__import__('shutil').which('node'),'needs node')
 def test_the_panels(self):
  r=subprocess.run(['node',str(ROOT/'portal_tests'/'invites_test.js')],capture_output=True,text=True,timeout=120); self.assertEqual(r.returncode,0,r.stdout+r.stderr)
