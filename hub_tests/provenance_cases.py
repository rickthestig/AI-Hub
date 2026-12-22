"""Signed provenance (hub 1.128.0, hubstore/provenance.py, client/aihubclient/signing.py, static/js/provenance.js, docs/provenance.md): every
save gets a record of who made it (the key, its agent, the person, the model and computer it reported), signed by the hub's own key and chained
to the project's previous record; a computer and each of its agents can also sign the save request itself; the chain check finds a changed or
removed record; owners can require signed saves from computers that registered a key."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import base64, json, time, unittest, urllib.parse
import store
from hubstore import provenance as pv
from hub_tests.teamwork_users_cases import single
from hub_tests.admins_cases import AdminBase
from pathlib import Path
import re
__all__=['ProvenanceStoreTests','ProvenanceServerTests','ClientSigningTests','ProvenanceRoleTests','ProvenanceMcpTests']
ROOT=Path(__file__).resolve().parents[1]
signing=client.client_part('signing')

def computer(name):
 """A computer's key bound to its signature, as an enrolled client has it: (key, secret, signature)."""
 k=store.tokens_create(name); fp=sha(name.encode())
 assert store.token_auth(k['token'],fp)[0]==k['id']
 store.device_enroll(k['id'],{'hostname':name})
 return k['id'],k['token'],fp
def project(): return store.create_project('provenance '+tag())['id']
def settings_off():
 store.provenance_settings_set(require_signed=False)

class ProvenanceStoreTests(unittest.TestCase):
 def setUp(self): single(); settings_off()
 def test_every_save_gets_a_signed_chained_record_and_the_chain_checks(self):
  p=project()
  save(p,{'a.txt':'one'},summary='first',model='model-a',device='pc-a')
  save(p,{'b.txt':'two'},summary='second')
  got=store.provenance(p)
  self.assertEqual([r['revision'] for r in got['records']],[2,1])
  first=got['records'][1]
  self.assertTrue(first['check']['ok']); self.assertEqual(first['check']['hub'],'valid'); self.assertEqual(first['check']['files'],'match')
  self.assertEqual(first['who']['model'],'model-a'); self.assertEqual(first['who']['device'],'pc-a'); self.assertEqual(first['summary'],'first')
  self.assertEqual(got['records'][0]['prev'],first['hash'])
  v=store.provenance_verify(p); self.assertTrue(v['ok'],v); self.assertEqual(v['counts']['signed'],2); self.assertEqual(v['problems'],[])
  one=store.provenance(p,revision=1); self.assertEqual(one['revision'],1); self.assertTrue(one['record']['check']['ok'])
  self.assertIsNone(store.provenance(p,revision=99)['record'])
 def test_a_changed_or_removed_record_is_found(self):
  p=project(); save(p,{'a.txt':'1'},summary='keep'); save(p,{'a.txt':'2'},summary='honest'); save(p,{'a.txt':'3'})
  with store.connect() as c: c.execute("UPDATE provenance_records SET statement=replace(statement,'honest','forged') WHERE project=? AND revision=2",(p,))
  v=store.provenance_verify(p); self.assertFalse(v['ok']); self.assertIn(2,[x['revision'] for x in v['problems']])
  self.assertFalse(store.provenance(p,revision=2)['record']['check']['ok'])
  with store.connect() as c: c.execute('DELETE FROM provenance_records WHERE project=? AND revision=2',(p,))
  v=store.provenance_verify(p); self.assertFalse(v['ok']); self.assertTrue(any('missing' in x['why'] for x in v['problems']),v['problems'])
 def test_history_and_file_history_say_which_saves_are_signed(self):
  p=project(); save(p,{'a.txt':'x'}); save(p,{'a.txt':'y'})
  h=store.get_project(p)['history']
  self.assertTrue(all(e.get('provenance',{}).get('signed') for e in h if e['revision']>0),h)
  fh=store.file_history(p,'a.txt')['versions']; self.assertTrue(fh and all(v['provenance']['signed'] for v in fh),fh)
 def test_a_restore_is_recorded_with_where_it_came_from(self):
  p=project(); save(p,{'a.txt':'x'}); save(p,{'a.txt':'y'})
  store.restore_revision(p,1,2)
  r=store.provenance(p)['records'][0]
  self.assertEqual(r['revision'],3); self.assertTrue(r['check']['ok'])
  with store.connect() as c: st=json.loads(c.execute('SELECT statement FROM provenance_records WHERE project=? AND revision=3',(p,)).fetchone()[0])
  self.assertEqual(st.get('restored_from'),1)
 def test_a_rotated_key_still_checks_older_records_and_the_export_lists_both(self):
  p=project(); save(p,{'a.txt':'x'})
  old=store.provenance_settings()['hub_keys'][0]['fingerprint']
  store.provenance_key_rotate(); save(p,{'a.txt':'y'})
  keys=store.provenance_settings()['hub_keys']; self.assertNotEqual(keys[0]['fingerprint'],old); self.assertIn(old,[k['fingerprint'] for k in keys])
  self.assertTrue(store.provenance_verify(p)['ok'])
  ex=store.provenance_export(p); data=json.loads(ex['text'])
  self.assertEqual(len(data['records']),2); self.assertIn('namespaces="aihub-provenance"',data['allowed_signers'])
  self.assertEqual(len({r['key'] for r in data['records']}),2)
 def test_the_signature_is_a_real_ssh_signature_over_the_statement(self):
  p=project(); save(p,{'a.txt':'x'})
  with store.connect() as c:
   row=c.execute('SELECT * FROM provenance_records WHERE project=? AND revision=1',(p,)).fetchone()
   pub=c.execute('SELECT public FROM provenance_keys WHERE id=?',(row['key_id'],)).fetchone()[0]
  blob=pv.pv_unarmor(row['signature'])
  self.assertTrue(pv.pv_sshsig_verify(blob,row['statement'].encode(),'aihub-provenance',base64.b64decode(pub.split()[1])))
  self.assertFalse(pv.pv_sshsig_verify(blob,row['statement'].encode()+b' ','aihub-provenance',base64.b64decode(pub.split()[1])))
 def test_deleting_a_project_takes_its_records(self):
  p=project(); save(p,{'a.txt':'x'})
  store.project_delete(p,confirm=p)
  with store.connect() as c: self.assertEqual(c.execute('SELECT COUNT(*) FROM provenance_records WHERE project=?',(p,)).fetchone()[0],0)
 def test_signing_keys_are_registered_only_by_a_computer_and_replace_its_earlier_one(self):
  kid,_,_=computer('pv-reg-'+tag()); seed=os.urandom(32); line=signing.public_line(seed)
  r=store.signing_key_set(kid,line); self.assertTrue(r['changed']); self.assertEqual(r['fingerprint'],signing.fingerprint(seed))
  self.assertFalse(store.signing_key_set(kid,line)['changed'])
  r2=store.signing_key_set(kid,signing.public_line(os.urandom(32)))
  with store.connect() as c: live=c.execute('SELECT id FROM provenance_signers WHERE device=? AND agent=? AND retired IS NULL',(kid,'')).fetchall()
  self.assertEqual([x[0] for x in live],[r2['id']])
  for bad in ('web','','oc_x'): self.assertRaises(ValueError,store.signing_key_set,bad,line)
  self.assertRaises(ValueError,store.signing_key_set,kid,'ssh-rsa AAAA')
  self.assertRaises(ValueError,store.signing_key_set,kid,line,agent='bad name!')
  store.provenance_signer_retire(r2['id'])
  with store.connect() as c: self.assertIsNotNone(c.execute('SELECT retired FROM provenance_signers WHERE id=?',(r2['id'],)).fetchone()[0])

class ProvenanceServerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.server=server; cls.http=TestClient(server.app,raise_server_exceptions=False)
 def setUp(self): single(); settings_off(); self.addCleanup(settings_off)
 def rpc(self,token,fp,op,headers=None,body=None,**args):
  data=body if body is not None else json.dumps({'op':op,'args':args}).encode()
  return self.http.post('/api/rpc',content=data,headers={'Authorization':'Bearer '+token,'X-AIHub-Fingerprint':fp,'Content-Type':'application/json',**(headers or {})})
 def signed_save(self,token,fp,p,seed,files,now=None,tamper=False):
  rev=store.get_project(p,history=False)['revision']
  body=json.dumps({'op':'checkpoint','args':dict(project_id=p,base_revision=rev,summary='signed save',files={k:enc(v) for k,v in files.items()})}).encode()
  h={signing.HEADER:signing.header_value(seed,body+(b' ' if tamper else b''),now=now)}
  return self.rpc(token,fp,'checkpoint',headers=h,body=body)
 def agent_state(self,p): return store.provenance(p)['records'][0]['agent_signature']['state']
 def test_a_signed_save_is_verified_and_bad_ones_are_named(self):
  kid,tok,fp=computer('pv-srv-'+tag()); seed=os.urandom(32)
  r=self.rpc(tok,fp,'signing_key_set',public=signing.public_line(seed)); self.assertEqual(r.status_code,200,r.text)
  p=project()
  self.assertEqual(self.signed_save(tok,fp,p,seed,{'a.txt':'1'}).status_code,200); self.assertEqual(self.agent_state(p),'verified')
  rec=store.provenance(p)['records'][0]; self.assertEqual(rec['who']['key_label'],store.provenance(p)['records'][0]['who']['key_label']); self.assertTrue(rec['check']['ok'])
  self.assertEqual(self.signed_save(tok,fp,p,seed,{'a.txt':'2'},tamper=True).status_code,200); self.assertEqual(self.agent_state(p),'bad signature')
  self.assertEqual(self.signed_save(tok,fp,p,os.urandom(32),{'a.txt':'3'}).status_code,200); self.assertEqual(self.agent_state(p),'unknown key')
  self.assertEqual(self.signed_save(tok,fp,p,seed,{'a.txt':'4'},now=time.time()-3600).status_code,200); self.assertEqual(self.agent_state(p),'too old')
  rev=store.get_project(p,history=False)['revision']
  self.assertEqual(self.rpc(tok,fp,'checkpoint',project_id=p,base_revision=rev,summary='plain',files={'a.txt':enc('5')}).status_code,200)
  self.assertEqual(self.agent_state(p),'none')
  self.assertTrue(store.provenance_verify(p)['ok'])   # the hub's own chain holds whatever the request's signature said
 def test_require_signed_refuses_an_unsigned_save_from_a_computer_with_a_key(self):
  kid,tok,fp=computer('pv-req-'+tag()); seed=os.urandom(32); store.signing_key_set(kid,signing.public_line(seed))
  _,other,ofp=computer('pv-nokey-'+tag())
  p=project(); store.provenance_settings_set(require_signed=True)
  rev=store.get_project(p,history=False)['revision']
  r=self.rpc(tok,fp,'checkpoint',project_id=p,base_revision=rev,summary='plain',files={'a.txt':enc('1')}); self.assertNotEqual(r.status_code,200,r.text)
  self.assertEqual(self.signed_save(tok,fp,p,seed,{'a.txt':'1'}).status_code,200)
  self.assertEqual(self.signed_save(tok,fp,p,seed,{'a.txt':'2'},tamper=True).status_code==200,False)
  rev=store.get_project(p,history=False)['revision']   # a computer that registered no key is not held to it
  self.assertEqual(self.rpc(other,ofp,'checkpoint',project_id=p,base_revision=rev,summary='no key yet',files={'a.txt':enc('3')}).status_code,200)
 def test_an_agent_key_signs_with_its_own_signing_key_and_may_not_register_one(self):
  kid,tok,fp=computer('pv-agent-'+tag()); seed=os.urandom(32)
  a=self.rpc(tok,fp,'agent_key_issue',agent='claude').json()
  self.assertEqual(self.rpc(a['token'],fp,'signing_key_set',public=signing.public_line(seed),agent='claude').status_code,403)
  self.assertEqual(self.rpc(tok,fp,'signing_key_set',public=signing.public_line(seed),agent='claude').status_code,200)
  p=project(); self.assertEqual(self.signed_save(a['token'],fp,p,seed,{'a.txt':'1'}).status_code,200)
  rec=store.provenance(p)['records'][0]
  self.assertEqual(rec['agent_signature']['state'],'verified'); self.assertEqual(rec['agent_signature']['signer_agent'],'claude'); self.assertEqual(rec['who']['agent'],'claude')
 def test_reading_provenance_and_the_portal_ops(self):
  kid,tok,fp=computer('pv-read-'+tag()); p=project(); save(p,{'a.txt':'1'})
  self.assertEqual(self.rpc(tok,fp,'provenance',project_id=p).status_code,200)
  self.assertEqual(self.rpc(tok,fp,'provenance_verify',project_id=p).json()['ok'],True)
  for op,args in (('provenance_settings_set',{'require_signed':True}),('provenance_key_rotate',{}),('provenance_signer_retire',{'id':'sk_x'})):
   r=self.rpc(tok,fp,op,**args); self.assertEqual((r.status_code,r.json()['error']),(400,'Unknown operation'),op)   # portal only
  self.assertFalse(store.provenance_settings()['require_signed'])

class ProvenanceMcpTests:
 """A save over the real /mcp endpoint of the live end-to-end server (mixed into EndToEnd like SkillMcpTests: its MCP lifespan runs once per process)."""
 def test_an_mcp_save_is_signed_through_the_bridge_header(self):
  kid,tok,fp=computer('pv-mcp-'+tag()); seed=os.urandom(32); store.signing_key_set(kid,signing.public_line(seed))
  p=project(); host=f'127.0.0.1:{self.port}'
  msg=dict(jsonrpc='2.0',id=7,method='tools/call',params=dict(name='checkpoint',arguments=dict(project_id=p,base_revision=0,summary='by mcp',files={'m.txt':enc('m')})))
  body=json.dumps(msg).encode()
  self.assertTrue(client.client_part('agents').mcp_wants_signature(client.HERE,msg))
  import urllib.request   # the standard library, so this runs wherever the live server does
  req=urllib.request.Request(f'http://127.0.0.1:{self.port}/mcp',data=body,method='POST',headers={'Authorization':'Bearer '+tok,'X-AIHub-Fingerprint':fp,'Content-Type':'application/json','Accept':'application/json, text/event-stream','Host':host,signing.HEADER:signing.header_value(seed,body)})
  with urllib.request.urlopen(req,timeout=30) as r: status,text=r.status,r.read().decode()
  self.assertEqual(status,200,text)
  rec=store.provenance(p)['records'][0]; self.assertEqual(rec['agent_signature']['state'],'verified',rec); self.assertEqual(rec['who']['via'],'mcp')
class ClientSigningTests(unittest.TestCase):
 # RFC 8032 section 7.1, tests 1 to 3: (secret key, public key, message, signature)
 VECTORS=[('9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60','d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a','',
           'e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b'),
          ('4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb','3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c','72',
           '92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00'),
          ('c5aa8df43f9f837bedb7442f31dcb7b166d38535076f094b85ce3a2e0b4458f7','fc51cd8e6218a1a38da47ed00230f0580816ed13ba3303ac5deb911548908025','af82',
           '6291d657deec24024827e69c3abe01a30ce548a284743a445e3680d7db5ac3ac18ff9b538d16f290ae67f760984dc6594a7c15e9716ed28dc027beceea1ec40a')]
 def test_rfc8032_vectors(self):
  for sk,pk,msg,sig in self.VECTORS:
   seed=bytes.fromhex(sk); m=bytes.fromhex(msg)
   self.assertEqual(signing.ed25519_public(seed).hex(),pk); self.assertEqual(signing.ed25519_sign(seed,m).hex(),sig)
   self.assertTrue(signing.ed25519_verify(bytes.fromhex(pk),m,bytes.fromhex(sig)))
   self.assertFalse(signing.ed25519_verify(bytes.fromhex(pk),m+b'x',bytes.fromhex(sig)))
 def test_the_hub_reads_the_clients_ssh_signature(self):
  seed=os.urandom(32); blob=signing.sshsig(seed,b'hello')
  pub=base64.b64decode(signing.public_line(seed).split()[1])
  self.assertTrue(pv.pv_sshsig_verify(blob,b'hello','aihub-request',pub)); self.assertFalse(pv.pv_sshsig_verify(blob,b'hello','other',pub))
  self.assertEqual(pv.pv_fingerprint(pub),signing.fingerprint(seed))
  ts,raw=pv.pv_parse_header(signing.header_value(seed,b'body',now=1000)); self.assertEqual(ts,1000)
  self.assertEqual(pv.pv_request_message(1000,sha(b'body')),signing.request_message(1000,sha(b'body')))
 def test_register_signs_only_saves_and_never_breaks_a_request(self):
  calls=[]
  def fake_api(op,**args): calls.append((op,args)); return {'fingerprint':'SHA256:x'}
  cfg=client.load(client.CONFIG); cfg['agent_keys']={'claude':{'id':'ak_1','token':'aih_agent'}}; client.save(client.CONFIG,cfg)
  keys=signing.keys_file(client.HERE)
  self.addCleanup(lambda: keys.exists() and keys.unlink())
  with unittest.mock.patch.object(client,'api',fake_api), unittest.mock.patch.object(client,'log',lambda *a: None):
   done=client.signing_register(force=True)
   self.assertEqual(sorted(a['agent'] for _,a in calls),['','claude']); self.assertEqual(len(done),2)
   calls.clear(); client.signing_register(); self.assertEqual(calls,[])   # registered already: no call
  if os.name=='posix': self.assertEqual(keys.stat().st_mode&0o777,0o600)
  save_body=json.dumps({'op':'checkpoint','args':{}}).encode(); read_body=json.dumps({'op':'list_projects','args':{}}).encode()
  self.assertIn(signing.HEADER,client._save_signature(save_body)); self.assertEqual(client._save_signature(read_body),{})
  import io
  f=io.BytesIO(b'{"op":"checkpoint","args":{"files":{}}}'); f.seek(0); h=client._save_signature(f); self.assertEqual(f.tell(),0)
  ts,blob=pv.pv_parse_header(h[signing.HEADER])
  pub=base64.b64decode(signing.public_line(signing.key_for(client.HERE,'')).split()[1])
  self.assertTrue(pv.pv_sshsig_verify(blob,pv.pv_request_message(ts,sha(f.getvalue())),'aihub-request',pub))
  with unittest.mock.patch.object(client,'AGENT_KEY_FOR','claude'):   # an agent's run signs with the agent's key
   h=signing.signature_header(client.HERE,save_body); ts,blob=pv.pv_parse_header(h[signing.HEADER])
   pub=base64.b64decode(signing.public_line(signing.key_for(client.HERE,'claude')).split()[1])
   self.assertTrue(pv.pv_sshsig_verify(blob,pv.pv_request_message(ts,sha(save_body)),'aihub-request',pub))
  keys.write_text('not json')
  self.assertEqual(client._save_signature(save_body),{})   # trouble with the keys sends the save unsigned

class ProvenanceRoleTests(AdminBase):
 def setUp(self): super().setUp(); settings_off(); self.addCleanup(settings_off); self.t=tag()
 def ok(self,r): self.assertEqual(r.status_code,200,r.text); return r.json()
 def test_admins_read_owners_set_and_a_person_sees_their_own_saves(self):
  sec,_=self.make_admin('pvs-'+self.t,'security'); aud,_=self.make_admin('pva-'+self.t,'auditor'); own,_=self.make_admin('pvo-'+self.t,'owner')
  plain=self.session('pvn-'+self.t); user=self.person('pvn-'+self.t)
  mine=store.tokens_create('PV mine '+self.t,user)['id']
  p=project(); save(p,{'a.txt':'mine'},summary='mine '+self.t,auth=mine); save(p,{'a.txt':'theirs'},summary='theirs '+self.t)
  for t in (sec,aud,own): self.ok(self.me(t,'provenance_settings'))
  self.assertTrue(self.ok(self.me(own,'provenance_verify',project_id=p))['ok']); self.ok(self.me(own,'provenance_export',project_id=p))
  self.assertEqual(self.me(aud,'provenance',project_id=p).status_code,403)   # a project's records: its members, like its history
  for t in (sec,aud): self.assertEqual(self.me(t,'provenance_settings_set',require_signed=True).status_code,403)
  self.assertEqual(self.me(aud,'provenance_key_rotate').status_code,403)
  self.ok(self.me(own,'provenance_settings_set',require_signed=False))
  self.assertNotEqual(self.me(plain,'provenance_settings').status_code,200)
  got=self.ok(self.me(plain,'me_provenance'))['records']
  self.assertEqual([r['summary'] for r in got],['mine '+self.t]); self.assertTrue(got[0]['signed'])
 def test_the_portal_has_the_panels_and_scripts(self):
  html=(ROOT/'static'/'index.html').read_text(encoding='utf-8')
  self.assertLess(html.index('static/js/provenance.js'),html.index('static/js/settings-page.js'))
  js=(ROOT/'static'/'js'/'provenance.js').read_text(encoding='utf-8')
  for kind,name in re.findall(r'^(?:async\s+)?(const|let|var|class|function)\s+([A-Za-z_$][\w$]*)',js,re.M): self.assertTrue(name.startswith(('provenance','PROVENANCE')),name)
  page=(ROOT/'static'/'js'/'settings-page.js').read_text(encoding='utf-8')
  for name in ('provenanceBuild','provenanceLoad',"'settings-provenance'"): self.assertIn(name,page)
  self.assertIn('provenanceShow',(ROOT/'static'/'js'/'history.js').read_text(encoding='utf-8'))
  self.assertIn('provenancePill',(ROOT/'static'/'js'/'files.js').read_text(encoding='utf-8'))
  me=(ROOT/'static'/'me.html').read_text(encoding='utf-8'); self.assertIn('static/js/me-provenance.js',me); self.assertIn('me-pv-panel',me)
