"""Hub 1.283.0: signatures on the client that this hub hands out (hubstore/client_signatures.py, docs/signed-updates.md): what the hub takes and gives out, who sees whose, and that a
computer which asks for a signature waits in a round without counting as a failure."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import base64, hashlib, time, unittest
import store
from hubstore import client_rounds as cr, client_signatures as cs
from hubweb import clients
from hub_tests.client_rounds_cases import NEW, OLD, _Rounds, run, sql
from hub_tests.admins_cases import AdminBase
from hub_tests.teamwork_users_cases import single
__all__=['ClientSignatureTests','ClientSignatureRoundTests','ClientSignaturePeopleTests']
signing=client.client_part('signing'); us=client.client_part('update_signing')
SEED,OTHER=b'\5'*32,b'\6'*32
def armored(blob): return '-----BEGIN SSH SIGNATURE-----\n'+base64.b64encode(blob).decode()+'\n-----END SSH SIGNATURE-----\n'
def made(seed=SEED,at=None,files=None,space=us.NAMESPACE):
 text=us.canonical(dict(v=1,client=NEW,made=int(at or time.time()),files=cs._cs_now() if files is None else files,kit={},stack={}))
 return dict(key=signing.public_line(seed)+' me@desk',statement=text,signature=armored(signing.sshsig(seed,text.encode(),space.encode())))
fp=lambda seed=SEED: us.fingerprint(signing.public_line(seed))
def clear(): run('DELETE FROM client_signatures')

class ClientSignatureTests(unittest.TestCase):
 def setUp(self): single(); clear(); self.addCleanup(clear); self.k=store.tokens_create('signs-'+tag())['id']; self.addCleanup(lambda: store.tokens_revoke(self.k))
 def test_a_signature_that_fits_is_kept_and_a_computer_can_check_it(self):
  self.assertEqual(store.client_signatures(self.k,[fp()]),dict(signatures=[],keys=[])); got=store.client_signature_put(self.k,**made()); self.assertEqual((got['fingerprint'],got['client']),(fp(),NEW))
  one=store.client_signatures(self.k,[fp()])['signatures'][0]; self.assertTrue(us.verify(signing.public_line(SEED),one['statement'].encode(),one['signature'])); self.assertEqual(store.client_signatures(self.k,[fp(OTHER)])['signatures'],[])
  self.assertEqual([(x['fingerprint'],x['key']) for x in store.client_signatures(self.k)['keys']],[(fp(),signing.public_line(SEED))])
 def test_what_does_not_fit_is_refused(self):
  good=made(); other=made(OTHER)
  for name,bad in {'another key':{**good,'key':other['key']},'words changed':{**good,'statement':good['statement'].replace(NEW,OLD)},'another purpose':made(space='git'),'other files':made(files={'aihub.py':'0'*64}),'no files':made(files={}),
    'far ahead':made(at=time.time()+9*86400),'no key':{**good,'key':'ssh-rsa AAAA'},'empty key':{**good,'key':''},'no signature':{**good,'signature':'x'},'a list':{**good,'statement':[1]},'cut':{**good,'signature':armored(b'SSHSIG'+b'\0\0\0\1\xff\xff\xff\xff')}}.items():
   with self.subTest(name),self.assertRaises(ValueError): store.client_signature_put(self.k,**bad)
  self.assertEqual(sql('SELECT * FROM client_signatures'),[])
 def test_the_newest_few_are_kept(self):
  t=int(time.time())
  for n in range(cs.CS_KEEP+3): store.client_signature_put(self.k,**made(at=t-n*60))
  store.client_signature_put(self.k,**made(at=t)); self.assertEqual(len(store.client_signatures(self.k,[fp()])['signatures']),cs.CS_KEEP); self.assertEqual(store.client_signatures(self.k,[fp()])['signatures'][0]['made'],t)
  for bad in ('x',['x'],[fp()]*51,[1]):
   with self.assertRaises(ValueError): store.client_signatures(self.k,bad)
 def test_the_hub_and_the_client_read_a_security_key_alike(self):
  import struct
  s=lambda b: struct.pack('>I',len(b))+b
  public=s(us.SK)+s(signing.ed25519_public(SEED))+s(b'ssh:'); line=us.SK.decode()+' '+base64.b64encode(public).decode(); m=b'hello'; inner=b'SSHSIG'+s(us.NAMESPACE.encode())+s(b'')+s(b'sha512')+s(hashlib.sha512(m).digest())
  for flags,fits in ((1,True),(5,True),(0,False)):
   tail=bytes([flags])+struct.pack('>I',7); sig=signing.ed25519_sign(SEED,hashlib.sha256(b'ssh:').digest()+tail+hashlib.sha256(inner).digest())
   a=armored(b'SSHSIG'+struct.pack('>I',1)+s(public)+s(us.NAMESPACE.encode())+s(b'')+s(b'sha512')+s(s(us.SK)+s(sig)+tail)); self.assertEqual((cs.cs_verify(line,m,a),us.verify(line,m,a)),(fits,fits))
 def test_an_agents_own_key_cannot_bring_one_but_may_read(self):
  import server; self.assertIn('client_signature_put',server.COMPUTER_ONLY); self.assertNotIn('client_signatures',server.COMPUTER_ONLY)
  from hubstore.access import READ_OPS; self.assertIn('client_signatures',READ_OPS); self.assertNotIn('client_signature_put',READ_OPS)

class ClientSignatureRoundTests(_Rounds):
 def setUp(self): super().setUp(); clear(); self.addCleanup(clear)
 def test_a_computer_that_asks_for_a_signature_waits_and_one_that_does_not_goes_on(self):
  self.pc('alpha',update_keys=fp()); self.pc('beta'); self.on(); g=self.look(); rows={x['name'].split('-')[0]:x for x in cr.client_updates_of('')['computers']}
  self.assertEqual(rows['alpha']['words'],'waits for your signature'); self.assertNotEqual(rows['beta']['words'],'waits for your signature'); self.assertEqual((g,self.state()['state']),(['beta'],'going'))
  with store.connect() as c: words=[a for a in cr.cr_alerts(c) if a[0]=='client-signature']
  self.assertEqual(len(words),1); self.assertIn('alpha',words[0][2]); self.assertIn('signed-updates sign',words[0][2]); self.assertIn('alpha',cr.client_updates_of('')['unsigned']['computers'][0])
  store.client_signature_put(self.k['alpha'],**made()); self.assertNotEqual({x['name'].split('-')[0]:x for x in cr.client_updates_of('')['computers']}['alpha']['words'],'waits for your signature')
  with store.connect() as c: self.assertEqual([a for a in cr.cr_alerts(c) if a[0]=='client-signature'],[])
 def test_who_is_not_named_and_who_does_not_wait_for_it(self):
  self.pc('alpha',update_keys=fp(),updates='off'); self.on(); self.look()
  with store.connect() as c: self.assertEqual([a for a in cr.cr_alerts(c) if a[0]=='client-signature'],[])
  self.info('alpha',updates='on'); self.pc('home'); f=unittest.mock.patch.object(cr,'_cr_hub_homes',lambda c: {self.k['home']}); f.start(); self.addCleanup(f.stop); self.assertEqual(self.look(60),['home'])
 def test_when_all_wait_the_round_has_not_started(self):
  self.pc('alpha',update_keys=fp()); self.on(); self.assertEqual(self.look(),[]); self.assertIn('starts when the new client is signed',self.state()['note'])
  store.client_signature_put(self.k['alpha'],**made()); self.assertEqual(self.look(60),['alpha'])
 def test_one_that_was_asked_before_the_key_was_there_is_asked_again_after_the_signature(self):
  self.pc('alpha'); self.on(); self.assertEqual(self.look(),['alpha']); self.info('alpha',update_keys=fp()); self.takes('alpha','skipped',NEW+' is not signed'); self.look(60); self.assertEqual((self.asked(),self.state()['state']),([],'going')); self.assertEqual(self.words()['alpha'],'waits for your signature')
  store.client_signature_put(self.k['alpha'],**made()); self.assertEqual(self.look(60),['alpha'])
 def test_nobody_who_asks_for_none_hears_of_it(self):
  self.pc('alpha'); self.on(); self.look(); self.assertIsNone(cr.client_updates_of('')['unsigned'])
  with store.connect() as c: self.assertEqual([a for a in cr.cr_alerts(c) if a[0]=='client-signature'],[])

class ClientSignaturePeopleTests(AdminBase):
 def setUp(self): super().setUp(); clear(); self.addCleanup(clear)
 def test_a_person_takes_the_owners_signatures_and_nobody_elses(self):
  ann,bob=(self.person(n+'-'+self.t) if self.session(n+'-'+self.t) else None for n in ('ann','bob')); a,b=(store.tokens_create('pc '+n+self.t,u)['id'] for n,u in (('a',ann),('b',bob))); o=store.tokens_create('pc o'+self.t)['id']
  for k in (a,b,o): self.addCleanup(lambda k=k: store.tokens_revoke(k))
  store.client_signature_put(a,**made()); store.client_signature_put(o,**made(OTHER)); keys=[fp(),fp(OTHER)]; got=lambda k: [x['key'] for x in store.client_signatures(k,keys)['signatures']]
  self.assertEqual(got(b),[signing.public_line(OTHER)]); self.assertEqual(set(got(a)),{signing.public_line(SEED),signing.public_line(OTHER)}); self.assertEqual(got(o),[signing.public_line(OTHER)]); self.assertEqual([x['fingerprint'] for x in store.client_signatures(b)['keys']],[])
  with store.connect() as c: self.assertFalse(cs.cs_signed(c,bob,[fp()])); self.assertTrue(cs.cs_signed(c,ann,[fp()])); cs.cs_forget_person(c,ann)
  self.assertEqual(got(a),[signing.public_line(OTHER)])
