"""Fixes from the December 2026 security audit (docs/pending/security-audit-1.38.1.md): sign-in redirects, Windows path aliases, edits that
grow a file without end, diffs of text built to be slow to compare, uploads that only know a hash, restricted keys and skills, the Agent Kit's
name, handoffs into protected projects, sign-in requests that pile up, and password checks run in parallel. Store-level, so they also run where
the web server's dependencies are not installed."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
from hubstore import textpatch
from hubstore.access import _referenced
from hub_tests.skill_fixtures import skill_files
from hubweb import login_creds as lc, oauth_store as o
__all__=['SignInRedirects','PathAliases','TextLimits','KeysAndProjects','SignInLoad']
CB='https://claude.ai/api/mcp/auth_callback'

class SignInRedirects(unittest.TestCase):
 def test_only_real_loopback_addresses_and_claude_callbacks(self):
  for good in (CB,'http://127.0.0.1:33418/callback','http://localhost/cb','http://localhost:8080/oauth/callback?x=1','http://[::1]:5173/cb'):
   self.assertTrue(o.redirect_allowed(good),good)
  for bad in ('http://localhost@evil.example/cb','http://evil.example\\@localhost/cb','http://localhost.evil.example/cb','https://evil.example/cb',
              'http://127.0.0.1:99999/cb','http://[::1]@evil.example/','http://localhost/cb#frag','http://[::1/cb','http://user:pw@127.0.0.1/cb',
              'javascript://localhost/%0aalert(1)','http://127.0.0.1.evil.example/','http://0x7f000001/cb',None,'http://localhost/ cb'):
   self.assertFalse(o.redirect_allowed(bad),bad)

class PathAliases(unittest.TestCase):
 def test_windows_short_names_and_trailing_dots_cannot_reach_private_folders(self):
  for bad in ('GIT~1/config','src/.git./hooks/pre-commit','.git /hooks/x','AIHUB~1/config.json','.aihub./config.json','SSH~1/id_rsa','node_m~1/x.js',
              'a/.ENV','a/.env.','keys/server.KEY','keys/server.pem ','creds/Credentials.json','a/ /b','a/../b','a/...','ID_RSA','a/id_ed2~1'):
   with self.assertRaises(ValueError,msg=bad): store.clean_path(bad)
  for good in ('docs/readme.md','src/app~1.py','notes/environment.md','v1.2/notes.txt','gitignore-notes/a.md','a/b.c/d','PROGRA~1.txt'):
   self.assertEqual(store.clean_path(good),good)

class TextLimits(unittest.TestCase):
 def test_a_replacement_may_not_grow_past_its_limit(self):
  self.assertEqual(textpatch.replace('ab'*10,'a','x'*3,True,limit=60),('xxxb'*10,10))
  with self.assertRaisesRegex(textpatch.PatchError,'more than one save may add'): textpatch.replace('ab'*10,'a','x'*100,True,limit=500)
 def test_all_the_replacements_of_one_save_share_one_budget(self):
  p=store.create_project('growth '+tag())['id']; save(p,{'a.txt':'a'*50,'b.txt':'b'*50})
  with unittest.mock.patch.object(store,'MAX_GROWTH',1000):
   with self.assertRaisesRegex(ValueError,'more than one save may add'):   # each file alone would fit, the two together do not
    store.patch_files(p,1,'grow',[{'path':'a.txt','old':'a','new':'aaaaaaaaaaaa','all':True},{'path':'b.txt','old':'b','new':'bbbbbbbbbbbb','all':True}],auth='web')
   r=store.patch_files(p,1,'grow',[{'path':'a.txt','old':'a','new':'aaaaaaaaaaaa','all':True}],auth='web')
  self.assertEqual(r['revision'],2); self.assertEqual(len(store.read_file(p,'a.txt',include_base64=False)['text']),600)
 def test_repetitive_text_is_compared_in_time(self):
  base=['same']*2000; ours=['first']+base[1:]; theirs=base[:-1]+['last']
  t=time.time(); ops=textpatch.line_opcodes(base,ours); self.assertLess(time.time()-t,5)
  self.assertEqual([op for op in ops if op[0]!='equal'],[('replace',0,1,0,1)])
  t=time.time(); text,conflicts=textpatch.merge3(''.join(x+'\n' for x in base),''.join(x+'\n' for x in ours),''.join(x+'\n' for x in theirs))
  self.assertLess(time.time()-t,5)
  self.assertEqual(conflicts,[]); self.assertTrue(text.startswith('first\nsame\n') and text.endswith('same\nlast\n'),text[:40])
  shifted=[str(i%100) for i in range(20000)]; other=[str(99-i%100) for i in range(20000)]   # 50 seconds with an exact diff
  t=time.time(); self.assertIsNone(textpatch.line_opcodes(shifted,other)); self.assertEqual(textpatch.merge3('\n'.join(shifted),'\n'.join(other),'\n'.join(shifted+['x']))[0],None)
  diff=list(textpatch.unified_lines(shifted,other,'a/f','b/f',lineterm=''))
  self.assertLess(time.time()-t,5)
  self.assertEqual(diff[:3],['--- a/f','+++ b/f','@@ -1,20000 +1,20000 @@']); self.assertEqual(len(diff),3+40000)
  self.assertEqual(list(textpatch.unified_lines(['a\n','b\n'],['a\n','c\n'],'x','y')),list(__import__('difflib').unified_diff(['a\n','b\n'],['a\n','c\n'],'x','y')))
  self.assertEqual([textpatch._span(0,0),textpatch._span(0,1),textpatch._span(4,3)],['0,0','1','5,3'])   # the ranges difflib writes

class KeysAndProjects(unittest.TestCase):
 def restricted(self,*projects):
  k=store.tokens_create('audit-'+tag()); store.device_restrict(k['id'])
  for p in projects: store.access_grant(p,k['id'])
  return k['id']
 def test_an_upload_must_match_a_known_hash_before_a_restricted_key_may_use_it(self):
  secret=('secret '+tag()).encode(); h=sha(secret); store.put_blob(h,secret)
  p=store.create_project('upload '+tag())['id']; dev=self.restricted(p)
  spool=Path(tempfile.mkdtemp())/'spool'; spool.write_bytes(b'guess')
  with self.assertRaisesRegex(ValueError,'does not match'): store.put_blob_file(h,spool,dev)
  self.assertEqual(store.allowed_hashes(dev,{h}),set())   # the failed upload claimed nothing
  with self.assertRaisesRegex(store.Forbidden,'Upload the referenced files'):
   store.authorize(dev,'check_interference',{'project_id':p,'edits':[{'path':'x.txt','hash':h}]})   # a dry run cannot test a hash either
  spool.write_bytes(secret); self.assertEqual(store.put_blob_file(h,spool,dev)['stored'],False)
  self.assertEqual(store.allowed_hashes(dev,{h}),{h})
  store.authorize(dev,'check_interference',{'project_id':p,'edits':[{'path':'x.txt','hash':h}]})
  self.assertEqual(_referenced('check_interference',{'edits':[{'path':'a','hash':'h1'},{'path':'b','old':'x','new':'y'}]}),{'h1'})
 def test_a_restricted_key_adds_skills_but_does_not_rewrite_others(self):
  name='audit-skill-'+tag(); mine='audit-own-'+tag(); owner=store.tokens_create('owner-'+tag())['id']; dev=self.restricted()
  store.skill_publish(name,skill_files(name),'first',author=owner)
  with self.assertRaisesRegex(store.Forbidden,'first published'): store.skill_publish(name,skill_files(name,desc='Rewritten. Use when asked to rewrite.'),'take over',author=dev)
  self.assertEqual(store.skill_publish(mine,skill_files(mine),'first',author=dev)['version'],1)
  self.assertEqual(store.skill_publish(mine,skill_files(mine,desc='Better. Use when asked to do better.'),'second',author=dev)['version'],2)
  self.assertEqual(store.skill_publish(name,skill_files(name,desc='Owner again. Use when asked by the owner.'),'second',author=owner)['version'],2)   # an unrestricted key keeps the hub's setting
 def test_only_one_agent_kit_project_at_a_time(self):
  with store.connect() as c: before=[r[0] for r in c.execute("SELECT id FROM projects WHERE lower(name)='ai hub agent kit'")]
  for p in before: store.project_archive(p)
  try:
   kit=store.create_project('AI Hub Agent Kit')['id']
   for name in ('AI Hub Agent Kit','  ai hub  agent KIT '):
    with self.assertRaisesRegex(ValueError,'already exists'): store.create_project(name)
   store.project_archive(kit); again=store.create_project('AI Hub Agent Kit')['id']; store.project_archive(again)   # an archived one does not count
   self.assertTrue(store.create_project('AI Hub Agent Kit notes')['id'])
  finally:
   for p in before: store.project_archive(p,False)
 def test_handing_work_into_a_protected_project_needs_a_grant(self):
  p=store.create_project('protected '+tag())['id']; q=store.create_project('open '+tag())['id']; store.project_protect(p)
  stranger=store.tokens_create('stranger-'+tag())['id']; granted=store.tokens_create('granted-'+tag())['id']; store.access_grant(p,granted)
  with self.assertRaisesRegex(store.Forbidden,'protected'): store.authorize(stranger,'handoff_create',{'project_id':p,'note':'run this'})
  store.authorize(granted,'handoff_create',{'project_id':p,'note':'run this'}); store.authorize(stranger,'handoff_create',{'project_id':q,'note':'run this'})
  store.authorize(stranger,'get_project',{'project_id':p})   # reading stays open

class SignInLoad(unittest.TestCase):
 def setUp(self):
  with store.connect() as c:
   for t in ('oauth_requests','oauth_clients','login_failures','login_ip_failures'): c.execute(f'DELETE FROM {t}')
 tearDown=setUp
 def query(self,client,state='s'):
  return dict(response_type='code',client_id=client['client_id'],redirect_uri=CB,code_challenge='c'*43,code_challenge_method='S256',state=state)
 def test_sign_in_requests_are_capped(self):
  client=o.register_client({'redirect_uris':[CB],'client_name':'audit'})
  with self.assertRaises(o.OAuthError): o.begin_request(self.query(client,state='x'*(o.MAX_STATE+1)))
  with unittest.mock.patch.object(o,'MAX_PENDING',5):
   ids=[o.begin_request(self.query(client))[0] for _ in range(8)]+[o.begin_portal()]
   with store.connect() as c: kept={r[0] for r in c.execute('SELECT id FROM oauth_requests')}
  self.assertLessEqual(len(kept),5); self.assertIn(ids[-1],kept)   # the newest stays
 def test_password_checks_wait_for_a_free_slot(self):
  ip='198.51.100.'+str(int(tag(),16)%250)
  with unittest.mock.patch.object(lc,'_CHECKS',threading.BoundedSemaphore(1)),unittest.mock.patch.object(lc,'CHECK_WAIT',0.05):
   lc._CHECKS.acquire()
   with self.assertRaises(lc.Locked): lc.password_login('wrong password here','000000',ip)
   self.assertEqual(lc.lockout_seconds(ip),0)   # turned away before the check: no failure counted
   lc._CHECKS.release()
   self.assertFalse(lc.password_login('wrong password here','000000',ip))
   self.assertTrue(lc._CHECKS.acquire(timeout=0.1)); lc._CHECKS.release()   # the slot came back
