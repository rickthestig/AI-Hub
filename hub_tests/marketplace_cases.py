"""The skill and plugin marketplace (hub 1.138.0, hubstore/marketplace.py, hubweb/market_web.py, docs/marketplace.md): off by default; a hub
publishes a feed signed with its provenance key to hubs holding a feed key (or anyone, when the owner makes it public); another hub adds it,
pins its key, reads every file before it installs, installs skills into the skill store and plugins off, keeps newer versions waiting (safe
plugin updates may go in by themselves on a one-person hub) and sends signed reviews, one per hub. Tampered feeds and items, and a key that
changed, are refused. The other hub here is a fake with its own Ed25519 key behind the marketplace's fetch hook."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import copy, json, time, unittest, unittest.mock
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
from cryptography.hazmat.primitives.asymmetric import ed25519
import store
from hubstore import marketplace as mk, plugins as pl
from hubstore.git_sign import Signer
from hubstore.policy import Forbidden
from hub_tests.admins_cases import AdminBase
from hub_tests.teamwork_users_cases import single
__all__=['MarketPublishTests','MarketBrowseTests','MarketReviewTests','MarketServerTests','MarketRoleTests']
ROOT=Path(__file__).resolve().parents[1]
SAMPLE=json.loads((ROOT/'docs'/'plugin-example'/'plugin.json').read_text(encoding='utf-8'))
OTHER='https://other.example/ai'
TABLES=('market_listings','market_keys','market_reviews_in','market_sources','market_installs','market_pending','market_reviews_out','market_log')

def clean():
 with store.connect() as c:
  for t in TABLES: c.execute(f'DELETE FROM {t}')
  c.execute('DELETE FROM meta WHERE key=?',(mk.MK_META,))
  for n in [r[0] for r in c.execute("SELECT name FROM skills WHERE name LIKE 'mkt-%'")]:
   c.execute('DELETE FROM skill_versions WHERE name=?',(n,)); c.execute('DELETE FROM skills WHERE name=?',(n,))
  c.execute("DELETE FROM plugins WHERE id LIKE 'mkt-%'"); c.execute("DELETE FROM plugin_log WHERE plugin LIKE 'mkt-%'"); c.execute("DELETE FROM plugin_pending WHERE plugin LIKE 'mkt-%'")
def skill_md(name,body='Do the thing.',desc='A skill from a test'): return f'---\nname: {name}\ndescription: {desc}\n---\n\n{body}\n'
def plugin(pid,version='1.0.0',**kw):
 m=copy.deepcopy(SAMPLE); m.update(id=pid,name='Market '+pid,version=version); m.update(kw); m.pop('source',None)
 m=pl._pl_manifest(m); m['source']={}; return m
def publish(name,files): return store.skill_publish(name,files,author='tester')
def new_key(): return Signer(ed25519.Ed25519PrivateKey.generate())

class FakeHub:
 """Another hub's marketplace, signed with its own key; the marketplace's fetch hook calls it."""
 def __init__(self,name='Other hub'):
  self.name=name; self.signer=new_key(); self.items={}; self.token='mkt_'+'A'*43; self.public=False; self.accepts=True
  self.tamper=''; self.reviews=[]; self.calls=[]
 def put(self,kind,name,version,content): self.items[(kind,name)]=(str(version),content)
 def skill(self,name,version,body='Do the thing.'): self.put('skill',name,version,dict(files={'SKILL.md':skill_md(name,body)},changelog=f'version {version}'))
 def plugin(self,pid,version,**kw): self.put('plugin',pid,version,dict(manifest=plugin(pid,version,**kw)))
 def feed(self):
  items=[dict(kind=k,name=n,version=v,title=n,description='',author='',note='',updated=time.time(),digest=mk._mk_digest(c),reviews=dict(count=0,average=None,newest=[]))
   for (k,n),(v,c) in sorted(self.items.items())]
  return mk.mk_feed(self.name,self.signer.public,self.signer.fingerprint,self.signer,items,self.accepts)
 def __call__(self,method,url,headers,body,allow_local):
  self.calls.append((method,url))
  u=urlsplit(url)
  if not url.startswith(OTHER+'/remote/market/'): return 404,b'{"error":"Not found"}'
  if headers.get('Authorization')!='Bearer '+self.token and not (self.public and 'Authorization' not in headers): return 401,b'{"error":"bad key"}'
  path=u.path[len(urlsplit(OTHER).path):]
  if path=='/remote/market/feed' and method=='GET':
   got=self.feed()
   if self.tamper=='feed': got['feed']=got['feed'].replace(self.name,self.name+'!')
   return 200,json.dumps(got).encode()
  if path=='/remote/market/item' and method=='GET':
   q=parse_qs(u.query); key=(q['kind'][0],q['name'][0])
   if key not in self.items: return 404,b'{"error":"not listed"}'
   v,c=self.items[key]; got=mk.mk_package(self.signer.fingerprint,self.signer,key[0],key[1],v,copy.deepcopy(c))
   if self.tamper=='digest': got['content']['changelog']='changed on the way'
   if self.tamper=='signature': got['signature']=mk.mk_sign(new_key(),got['statement'])
   if self.tamper=='item':
    other=next(k for k in self.items if k!=key); ov,oc=self.items[other]
    got=mk.mk_package(self.signer.fingerprint,self.signer,other[0],other[1],ov,oc)
   return 200,json.dumps(got).encode()
  if path=='/remote/market/review' and method=='POST':
   b=json.loads(body); mk.mk_review_check(b,self.signer.fingerprint); self.reviews.append(b); return 200,b'{"kept":true}'
  return 404,b'{"error":"Not found"}'

class MarketBase(unittest.TestCase):
 def setUp(self):
  single(); clean(); self.addCleanup(clean)
  self.other=FakeHub()
  p=unittest.mock.patch.object(mk,'MK_FETCH',self.other); p.start(); self.addCleanup(p.stop)
 def browse(self,**kw):
  store.market_hub_set(browse=True,**kw)
  return store.market_source_add(OTHER,self.other.token)['added']

class MarketPublishTests(MarketBase):
 def test_off_by_default_and_nothing_is_served_while_off(self):
  s=store.market_get()['settings']
  self.assertEqual({k:s[k] for k in ('publish','public','reviews_in','browse','updates')},dict(publish=False,public=False,reviews_in=False,browse=False,updates='ask'))
  for f in (lambda: store.market_feed_read(''),lambda: store.market_item_read('','skill','x'),lambda: store.market_review_receive('',{})):
   with self.assertRaises(Forbidden): f()
  with self.assertRaises(Forbidden): store.market_source_add(OTHER,self.other.token)
  with self.assertRaises(ValueError): store.market_hub_set(public=True)   # anyone may read only a published feed
 def test_the_feed_needs_a_feed_key_unless_public_and_is_signed(self):
  publish('mkt-alpha',{'SKILL.md':skill_md('mkt-alpha')}); store.market_list_add('skill','mkt-alpha',note='Try it')
  store.market_hub_set(publish=True,name='Test hub')
  self.assertIsNone(store.market_feed_read('')); self.assertIsNone(store.market_feed_read('mkt_'+'B'*43)); self.assertIsNone(store.market_feed_read('nonsense'))
  made=store.market_key_new('Friend hub')['made']; tok=made['key']
  self.assertTrue(mk.MK_TOKEN_RE.fullmatch(tok))
  with store.connect() as c: row=dict(c.execute('SELECT * FROM market_keys WHERE id=?',(made['id'],)).fetchone())
  self.assertNotIn(tok,json.dumps(row)); self.assertNotIn(tok,json.dumps(store.market_get()))
  body=mk.mk_feed_check(store.market_feed_read(tok))
  self.assertEqual(body['publisher']['name'],'Test hub'); self.assertEqual([(i['kind'],i['name'],i['note']) for i in body['items']],[('skill','mkt-alpha','Try it')])
  self.assertEqual(store.market_get()['keys'][0]['reads'],1)
  store.market_hub_set(public=True); self.assertIsNotNone(store.market_feed_read(''))
  store.market_hub_set(publish=False); self.assertFalse(store.market_get()['settings']['public'])
  with self.assertRaises(Forbidden): store.market_feed_read(tok)
  store.market_hub_set(publish=True); self.assertIsNone(store.market_feed_read(''))   # public went off with publishing
  store.market_key_remove(made['id']); self.assertIsNone(store.market_feed_read(tok))
 def test_items_are_signed_as_listed_pinned_or_latest(self):
  for n in (1,2): publish('mkt-beta',{'SKILL.md':skill_md('mkt-beta','Version %d.'%n)})
  store.market_hub_set(publish=True); tok=store.market_key_new('x')['made']['key']
  store.market_list_add('skill','mkt-beta',pin=1)
  got=store.market_item_read(tok,'skill','mkt-beta'); fp=store.market_get()['key']['public']
  version,_digest,content=mk.mk_package_check(got,fp,'skill','mkt-beta')
  self.assertEqual(version,'1'); self.assertIn('Version 1.',content['files']['SKILL.md'])
  store.market_list_add('skill','mkt-beta')
  self.assertEqual(mk.mk_package_check(store.market_item_read(tok,'skill','mkt-beta'),fp,'skill','mkt-beta')[0],'2')
  with self.assertRaises(ValueError): store.market_item_read(tok,'skill','mkt-unlisted')
  with self.assertRaises(ValueError): store.market_list_add('skill','mkt-beta',pin=9)
  with self.assertRaises(ValueError): store.market_list_add('plugin','agent-kit')   # comes with every hub
  store.market_list_remove('skill','mkt-beta')
  with self.assertRaises(ValueError): store.market_item_read(tok,'skill','mkt-beta')

class MarketBrowseTests(MarketBase):
 def test_adding_a_marketplace_pins_its_key_and_seals_the_feed_key(self):
  self.other.skill('mkt-gamma',1)
  sid=self.browse(); s=next(x for x in store.market_get()['sources'] if x['id']==sid)
  self.assertEqual(s['fingerprint'],self.other.signer.fingerprint); self.assertEqual(s['name'],'Other hub'); self.assertEqual(s['count'],1)
  self.assertNotIn(self.other.token,json.dumps(store.market_get()))
  with store.connect() as c: self.assertTrue(c.execute('SELECT sealed FROM market_sources WHERE id=?',(sid,)).fetchone()[0].startswith('sealed:'))
  with self.assertRaises(ValueError): store.market_source_add(OTHER,self.other.token)   # once
  with self.assertRaises(ValueError): store.market_source_add('http://10.0.0.5/ai',self.other.token)
  with self.assertRaises(ValueError): store.market_source_add('https://x.example/ai','not-a-key')
  self.other.tamper='feed'; store.market_source_remove(sid)
  with self.assertRaises(ValueError) as e: store.market_source_add(OTHER,self.other.token)
  self.assertIn('signature',str(e.exception))
 def test_this_hubs_own_marketplace_is_refused(self):
  store.market_hub_set(publish=True,browse=True); tok=store.market_key_new('me')['made']['key']
  own=lambda method,url,headers,body,allow_local:(200,json.dumps(store.market_feed_read(tok)).encode())
  with unittest.mock.patch.object(mk,'MK_FETCH',own), self.assertRaises(ValueError) as e: store.market_source_add(OTHER,tok)
  self.assertIn('own',str(e.exception))
 def test_install_a_skill_and_a_plugin_after_reading_them(self):
  self.other.skill('mkt-delta',3); self.other.plugin('mkt-helper','1.2.0')
  sid=self.browse()
  look=store.market_browse(sid); self.assertEqual({i['name'] for i in look['items']},{'mkt-delta','mkt-helper'})
  pv=store.market_preview(sid,'skill','mkt-delta'); self.assertEqual(pv['version'],'3'); self.assertEqual(pv['preview']['files'][0]['path'],'SKILL.md')
  pp=store.market_preview(sid,'plugin','mkt-helper'); self.assertEqual(pp['preview']['needs'],['widgets','agents','board'])
  got=store.market_install(sid,'skill','mkt-delta')
  sk=store.skill_get('mkt-delta',); self.assertIn('Do the thing.',sk['skill_md']); self.assertTrue(sk['author'].startswith('market:'))
  self.assertEqual(got['installed']['version'],'3')
  store.market_install(sid,'plugin','mkt-helper')
  p=next(x for x in store.plugins_list()['plugins'] if x['id']=='mkt-helper')
  self.assertEqual((p['origin'],p['state'],p['version']),('market','off','1.2.0'))
  with self.assertRaises(ValueError): store.market_install(sid,'plugin','mkt-helper')   # its updates come as updates
  publish('mkt-mine',{'SKILL.md':skill_md('mkt-mine')}); self.other.skill('mkt-mine',1)
  with self.assertRaises(ValueError) as e: store.market_install(sid,'skill','mkt-mine')
  self.assertIn('already on this hub',str(e.exception))
  installs={(x['kind'],x['name']):x for x in store.market_get()['installs']}
  self.assertEqual(set(installs),{('skill','mkt-delta'),('plugin','mkt-helper')})
 def test_tampered_items_are_refused_and_nothing_is_installed(self):
  self.other.skill('mkt-eps',1); self.other.skill('mkt-zeta',1); sid=self.browse()
  for how in ('digest','signature','item'):
   with self.subTest(how=how):
    self.other.tamper=how
    with self.assertRaises(ValueError) as e: store.market_install(sid,'skill','mkt-eps')
    self.assertIn('refused',str(e.exception))
  self.assertEqual(store.market_get()['installs'],[])
  with store.connect() as c: self.assertIsNone(c.execute("SELECT 1 FROM skills WHERE name='mkt-eps'").fetchone())
 def test_a_changed_key_stops_the_marketplace_until_trusted(self):
  self.other.skill('mkt-eta',1); sid=self.browse(); old=self.other.signer.fingerprint
  self.other.signer=new_key(); new=self.other.signer.fingerprint
  s=store.market_browse(sid); self.assertEqual(s['new_key'],new); self.assertEqual(s['fingerprint'],old)
  for f in (lambda: store.market_install(sid,'skill','mkt-eta'),lambda: store.market_preview(sid,'skill','mkt-eta')):
   with self.assertRaises(ValueError): f()
  with self.assertRaises(ValueError): store.market_source_trust(sid,old)
  store.market_source_trust(sid,new)
  s=next(x for x in store.market_get()['sources'] if x['id']==sid); self.assertEqual((s['fingerprint'],s['new_key']),(new,''))
  store.market_install(sid,'skill','mkt-eta')
 def test_updates_wait_go_in_or_are_skipped(self):
  self.other.skill('mkt-theta',1); sid=self.browse(); store.market_install(sid,'skill','mkt-theta')
  store.market_check(sid); self.assertIsNone(store.market_get()['installs'][0]['pending'])
  self.other.skill('mkt-theta',2,'Better.'); store.market_check(sid)
  self.assertEqual(store.market_get()['installs'][0]['pending']['version'],'2')
  store.market_update_apply('skill','mkt-theta')
  x=store.market_get()['installs'][0]; self.assertEqual((x['version'],x['pending']),('2',None))
  self.assertIn('Better.',store.skill_get('mkt-theta')['skill_md'])
  self.other.skill('mkt-theta',3); store.market_check(sid); store.market_update_skip('skill','mkt-theta')
  store.market_check(sid); self.assertIsNone(store.market_get()['installs'][0]['pending'])   # that version is not offered again
  self.other.skill('mkt-theta',4); store.market_check(sid); self.assertEqual(store.market_get()['installs'][0]['pending']['version'],'4')
 def test_safe_plugin_updates_go_in_by_themselves_new_permissions_wait(self):
  self.other.plugin('mkt-safe','1.0.0',jobs=[]); sid=self.browse(updates='safe'); store.market_install(sid,'plugin','mkt-safe')
  store.plugin_turn_on('mkt-safe',approve=['widgets','agents'])
  self.other.plugin('mkt-safe','1.0.1',jobs=[]); store.market_check(sid)
  x=store.market_get()['installs'][0]; self.assertEqual((x['version'],x['pending']),('1.0.1',None))
  self.other.plugin('mkt-safe','1.1.0'); store.market_check(sid)
  x=store.market_get()['installs'][0]; self.assertEqual(x['pending']['version'],'1.1.0'); self.assertEqual(x['pending']['new_perms'],['board'])
  with self.assertRaises(ValueError): store.market_update_apply('plugin','mkt-safe')
  store.market_update_apply('plugin','mkt-safe',approve=['board'])
  p=next(p for p in store.plugins_list()['plugins'] if p['id']=='mkt-safe'); self.assertEqual(p['version'],'1.1.0'); self.assertIn('board',p['approved'])
 def test_skill_updates_always_wait_and_ticks_read_due_sources(self):
  self.other.skill('mkt-iota',1); sid=self.browse(updates='safe',check_hours=1); store.market_install(sid,'skill','mkt-iota')
  self.other.skill('mkt-iota',2); self.other.calls.clear()
  store.market_tick(time.time()+7200)
  self.assertTrue(self.other.calls); self.assertEqual(store.market_get()['installs'][0]['pending']['version'],'2')
  store.market_hub_set(browse=False); self.other.calls.clear(); store.market_tick(time.time()+99999); self.assertEqual(self.other.calls,[])

class MarketReviewTests(MarketBase):
 def setUp(self):
  super().setUp()
  publish('mkt-rev',{'SKILL.md':skill_md('mkt-rev')}); store.market_list_add('skill','mkt-rev')
  store.market_hub_set(publish=True); self.tok=store.market_key_new('Friend')['made']['key']
  store.market_feed_read(self.tok); self.me=store.market_get()['key']['fingerprint']   # the first reading makes this hub's signing key
 def review(self,rating=4,text='Works well',signer=None,at=None,publisher=None,**kw):
  s=signer or self.other.signer
  st=mk.mk_review_statement(publisher or self.me,kw.get('kind','skill'),kw.get('name','mkt-rev'),'1',rating,text,'Other hub',s.fingerprint,at)
  return dict(statement=st,signature=mk.mk_sign(s,st,mk.MK_REVIEW_NS),public=s.public)
 def test_signed_reviews_one_per_hub_newest_wins(self):
  with self.assertRaises(Forbidden): store.market_review_receive(self.tok,self.review())   # not taking reviews
  store.market_hub_set(reviews_in=True)
  self.assertIsNone(store.market_review_receive('mkt_'+'C'*43,self.review()))
  self.assertTrue(store.market_review_receive(self.tok,self.review(4,'Good',at=time.time()-60))['kept'])
  self.assertTrue(store.market_review_receive(self.tok,self.review(2,'Broke later'))['kept'])
  self.assertFalse(store.market_review_receive(self.tok,self.review(5,'Old one',at=time.time()-120))['kept'])
  feed=mk.mk_feed_check(store.market_feed_read(self.tok)); rv=feed['items'][0]['reviews']
  self.assertEqual((rv['count'],rv['average'],rv['newest'][0]['text']),(1,2.0,'Broke later'))
  store.market_review_hide('skill','mkt-rev',self.other.signer.fingerprint)
  self.assertEqual(mk.mk_feed_check(store.market_feed_read(self.tok))['items'][0]['reviews']['count'],0)
 def test_bad_reviews_are_refused(self):
  store.market_hub_set(reviews_in=True)
  bad=self.review(); bad['signature']=mk.mk_sign(new_key(),bad['statement'],mk.MK_REVIEW_NS)
  wrong_ns=self.review(); wrong_ns['signature']=mk.mk_sign(self.other.signer,wrong_ns['statement'],mk.MK_NS)
  cases=[bad,wrong_ns,self.review(publisher='SHA256:someone-else'),self.review(at=time.time()+3600),self.review(name='mkt-unlisted'),
   self.review(text='x'*1001),dict(self.review(),public=new_key().public),{'statement':'{}','signature':'','public':''}]
  rating=self.review(); st=json.loads(rating['statement']); st['rating']=9; rating['statement']=json.dumps(st,sort_keys=True,separators=(',',':'))
  cases.append(dict(rating,signature=mk.mk_sign(self.other.signer,rating['statement'],mk.MK_REVIEW_NS)))
  for b in cases:
   with self.subTest(b=b['statement'][:60]), self.assertRaises(ValueError): store.market_review_receive(self.tok,b)
  self.assertEqual(store.market_get()['reviews'],[])
 def test_this_hub_signs_and_sends_its_review(self):
  self.other.skill('mkt-sent',1); sid=self.browse(); store.market_install(sid,'skill','mkt-sent')
  got=store.market_review_send('skill','mkt-sent',5,'Saved me an hour')
  self.assertTrue(got['sent']); [b]=self.other.reviews
  r=mk.mk_review_check(b,self.other.signer.fingerprint)
  self.assertEqual((r['rating'],r['text'],r['reviewer']),(5,'Saved me an hour',self.me))
  self.other.accepts=False; self.other.token='mkt_'+'D'*43   # the key was removed there
  got=store.market_review_send('skill','mkt-sent',3)
  self.assertFalse(got['sent']); self.assertIn('feed key',got['error'])
  with self.assertRaises(ValueError): store.market_review_send('skill','mkt-rev',5)   # only what came from a marketplace
  with self.assertRaises(ValueError): store.market_review_send('skill','mkt-sent',6)

class MarketServerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app,follow_redirects=False,raise_server_exceptions=False)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}
 def setUp(self): single(); clean(); self.addCleanup(clean)
 def rpc(self,op,**a): return self.http.post('/api/rpc',json={'op':op,'args':a},headers=self.web)
 def test_the_operations_are_wired(self):
  from hubweb import operations, portal_login
  from hubstore import admins
  ops=('market_get','market_hub_set','market_list_add','market_list_remove','market_review_hide','market_key_new','market_key_remove','market_source_add',
   'market_source_remove','market_source_trust','market_browse','market_preview','market_install','market_check','market_update_apply','market_update_skip','market_review_send')
  for op in ops:
   self.assertIn(op,operations.ADMIN); self.assertNotIn(op,operations.OPS); self.assertNotIn(op,operations.DEVICE); self.assertIn(op,admins.ADMIN_ACTOR_OPS)
  for op in ('market_hub_set','market_source_add','market_source_trust','market_install','market_update_apply','market_key_new'): self.assertIn(op,portal_login.STEPUP)
  r=self.rpc('market_get'); self.assertEqual(r.status_code,200,r.text); self.assertFalse(r.json()['settings']['publish'])
 def test_only_a_feed_key_opens_the_feed_and_it_opens_nothing_else(self):
  for base in ('/api/market','/remote/market'): self.assertEqual(self.http.get(base+'/feed').status_code,404)   # not publishing
  publish('mkt-web',{'SKILL.md':skill_md('mkt-web')})
  self.assertEqual(self.rpc('market_list_add',kind='skill',name='mkt-web').status_code,200)
  self.assertEqual(self.rpc('market_hub_set',publish=True,reviews_in=True).status_code,200)
  r=self.rpc('market_key_new',label='Friend'); self.assertEqual(r.status_code,200,r.text); tok=r.json()['made']['key']
  self.assertNotIn(tok,self.rpc('audit_list').text)
  self.assertEqual(self.http.get('/remote/market/feed').status_code,401)
  self.assertEqual(self.http.get('/remote/market/feed',headers={'Authorization':'Bearer mkt_'+'E'*43}).status_code,401)
  auth={'Authorization':'Bearer '+tok}
  for base in ('/api/market','/remote/market'):
   r=self.http.get(base+'/feed',headers=auth); self.assertEqual(r.status_code,200,r.text); self.assertEqual(r.headers['cache-control'],'no-store')
   self.assertEqual(mk.mk_feed_check(r.json())['items'][0]['name'],'mkt-web')
   r=self.http.get(base+'/item',params=dict(kind='skill',name='mkt-web'),headers=auth); self.assertEqual(r.status_code,200,r.text)
   self.assertEqual(self.http.get(base+'/item',params=dict(kind='skill',name='nope'),headers=auth).status_code,404)
  self.assertEqual(self.http.get('/api/rpc',headers=auth).status_code//100,4)   # the feed key is no portal key
  self.assertNotEqual(self.http.post('/api/rpc',json={'op':'market_get','args':{}},headers=dict(auth,**{'X-AI-Request':'1'})).status_code,200)
  me=store.market_get()['key']['fingerprint']; s=new_key()
  st=mk.mk_review_statement(me,'skill','mkt-web','1',5,'Nice','Friend hub',s.fingerprint)
  r=self.http.post('/remote/market/review',json=dict(statement=st,signature=mk.mk_sign(s,st,mk.MK_REVIEW_NS),public=s.public),headers=auth)
  self.assertEqual(r.status_code,200,r.text); self.assertTrue(r.json()['kept'])
  self.assertEqual(self.http.post('/remote/market/review',json=dict(statement=st,signature='x',public=s.public),headers=auth).status_code,400)
  self.assertEqual(self.http.post('/remote/market/review',content=b'{'+b' '*20000+b'}',headers=dict(auth,**{'Content-Type':'application/json'})).status_code,413)
  self.assertEqual(self.http.post('/remote/market/review',content=b'not json',headers=auth).status_code,400)
  self.assertEqual(self.http.post('/remote/market/review',json={},headers={'Authorization':'Bearer mkt_'+'F'*43}).status_code,401)

class MarketRoleTests(AdminBase):
 def setUp(self): super().setUp(); clean(); self.addCleanup(clean)
 def ok(self,r): self.assertEqual(r.status_code,200,r.text); return r.json()
 def test_owners_run_it_security_turns_it_off_auditors_read(self):
  sec,_=self.make_admin('mks-'+self.t,'security'); aud,_=self.make_admin('mka-'+self.t,'auditor'); own,_=self.make_admin('mko-'+self.t,'owner')
  for t in (sec,aud): self.assertNotEqual(self.me(t,'market_hub_set',publish=True).status_code,200)
  self.ok(self.me(own,'market_hub_set',publish=True,browse=True))
  kid=self.ok(self.me(own,'market_key_new',label='Friend'))['made']['id']
  for t in (sec,aud):
   self.assertFalse(self.ok(self.me(t,'market_get'))['may']['manage'])
   for op,a in (('market_key_new',dict(label='x')),('market_list_add',dict(kind='skill',name='x')),('market_source_add',dict(url=OTHER)),('market_install',dict(id='x',kind='skill',name='x'))):
    self.assertNotEqual(self.me(t,op,**a).status_code,200,op)
  self.assertNotEqual(self.me(aud,'market_hub_set',publish=False).status_code,200)
  self.assertNotEqual(self.me(aud,'market_key_remove',id=kid).status_code,200)
  self.ok(self.me(sec,'market_key_remove',id=kid))
  s=self.ok(self.me(sec,'market_hub_set',publish=False,browse=False))['settings']; self.assertFalse(s['publish'] or s['browse'])
