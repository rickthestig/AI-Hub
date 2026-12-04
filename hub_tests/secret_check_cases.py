"""Secret checks on every save, memory, scratchpad post and handoff (hub 1.41.0, hubstore/secret_checks.py): what is found and what is not,
warn and refuse by area, by project and for other people's keys, only what a save adds, the audit trail entries and the portal panels.
Every key in here is made up at run time, so this file holds none."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)
import json, secrets as _secrets
from hubstore import notify
from hubstore import secret_checks as sc
from hubstore.redact import redact
from hubweb import audit_web, operations
__all__=['SecretCheckFindTests','SecretCheckStoreTests','SecretCheckServerTests']

def _made_up(make,least=0.0):
 # Random letters now and then spell a placeholder word (tbd, todo, fake: about one key in 600), which the checks rightly pass over,
 # so draw again until the made-up value is one they take for real.
 for _ in range(1000):
  v=make()
  if sc._random_enough(v,least): return v
 raise AssertionError('no made-up key looked real')
def _alnum(n): return _made_up(lambda:''.join(_secrets.choice('ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789') for _ in range(n)))
def gh(): return _made_up(lambda:'ghp_'+_alnum(36),3.0)
def aws(): return _made_up(lambda:'AKIA'+''.join(_secrets.choice('ABCDEFGHIJKLMNOPQRSTUVWXYZ234567') for _ in range(16)),2.5)
def _rev(p): return store.get_project(p,history=False)['revision']
def _reset():
 store.secret_check_settings_set({k:None for k in ('mode','saves','memories','scratchpad','handoffs','guesses','markers','skip_paths')})
 for x in store.secret_check_settings()['projects']: store.secret_check_project_set(x['project'],'')   # no project keeps its own mode
def kinds(text,**kw): return [k for k,_l,_g,_v in sc.find(text,**kw)]

class SecretCheckFindTests(unittest.TestCase):
 def test_known_formats_are_found_and_fakes_are_not(self):
  self.assertEqual(kinds(f'TOKEN = "{gh()}"\n'),['GitHub token'])
  self.assertEqual(kinds('key = "'+aws()+'"'),['AWS access key'])
  self.assertEqual(kinds('x = "ghp_'+'a'*36+'"'),[])            # not random: a test fixture
  self.assertEqual(kinds('key=AKIAIOSFODNN7EXAMPLE'),[])          # the documentation's own example
  pem='-----BEGIN RSA PRIVATE KEY-----\n'+_secrets.token_urlsafe(300)+'\n-----END RSA PRIVATE KEY-----'
  self.assertEqual(kinds(pem),['private key']); self.assertEqual(kinds('-----BEGIN PRIVATE KEY-----\nabc\n-----END PRIVATE KEY-----'),[])
  self.assertEqual(kinds('curl -H "Authorization: Bearer '+_secrets.token_hex(20)+'"'),['bearer token'])
  self.assertEqual(kinds('headers={"Authorization": f"Bearer {token}"}'),[])
  self.assertEqual(kinds('postgres://app:'+_alnum(12)+'@db.local/app'),['password in a URL'])
  self.assertEqual(kinds('postgres://user:password@localhost/db'),[])
 def test_settings_that_look_like_passwords_are_guesses(self):
  pw='Zx9!'+_alnum(8)
  self.assertEqual(sc.find(f'password = "{pw}"\n',prose=False)[0][:3],('password or key setting',1,True))
  self.assertEqual(kinds(f'DB_PASSWORD={pw}\n',prose=True),['password or key setting'])
  self.assertEqual(kinds(f'DB_PASSWORD={pw}\n',prose=False),[])       # unquoted in code is an expression, not a value
  for safe in ('password = get_password()','token = "GITHUB_TOKEN"','password: your-password-here','max_tokens = "4096abcdEFG"',
               'secret.autocomplete="new-password"','token = "layout-check-" + suffix','password_hint = "Gr33n!tea42x"'):
   self.assertEqual(kinds(safe,prose=True),[],safe)
  self.assertEqual(kinds(f'password = "{pw}"',guesses=False),[])
 def test_a_marked_line_is_skipped_and_lines_are_counted(self):
  t=gh(); text=f'a\nb\nTOKEN = "{t}"\nOTHER = "{gh()}"  # aihub:allow-secret\n'
  self.assertEqual([(k,l) for k,l,_g,_v in sc.find(text)],[('GitHub token',3)])
  self.assertEqual(len(sc.find(text,markers=False)),2)
 def test_redact_shares_the_formats(self):
  stripe='sk_live_'+_alnum(24)
  out=redact(f'key {stripe} and -----BEGIN PGP PRIVATE KEY BLOCK-----\nabc\n-----END PGP PRIVATE KEY BLOCK----- done')
  self.assertNotIn(stripe,out); self.assertIn('[redacted private key] done',out)
  self.assertEqual(kinds(stripe),['Stripe key'])

class SecretCheckStoreTests(unittest.TestCase):
 def setUp(self):
  _reset(); self.addCleanup(_reset)
  self.key=store.tokens_create('Secret key '+tag())['id']; self.p=store.create_project('Secrets '+tag())['id']
  save(self.p,{'app.py':'print(1)\n'})
 def put(self,files,auth=None,**kw):
  return store.checkpoint(self.p,_rev(self.p),'step',files={k:enc(v) for k,v in files.items()},auth=self.key if auth is None else auth,**kw)
 def test_a_warned_save_is_kept_and_names_kind_file_and_line_never_the_value(self):
  t=gh(); r=self.put({'app.py':f'print(1)\nTOKEN = "{t}"\n'})
  self.assertEqual(r['revision'],2)
  self.assertEqual(r['secrets'],[{'path':'app.py','line':2,'kind':'GitHub token','area':'saves'}])
  self.assertIn('This save adds 1 possible secret: app.py line 2 (GitHub token)',r['warnings'][0])
  self.assertNotIn(t,json.dumps(r))
 def test_only_what_a_save_adds_counts(self):
  t=gh(); self.put({'app.py':f'TOKEN = "{t}"\n'})
  r=self.put({'app.py':f'TOKEN = "{t}"\nprint(2)\n'}); self.assertNotIn('secrets',r)      # an edit next to an old key
  r=store.checkpoint(self.p,_rev(self.p),'move',files={'lib/app.py':enc(f'TOKEN = "{t}"\nprint(2)\n')},deleted=['app.py'],auth=self.key)
  self.assertNotIn('secrets',r)                                                            # a move
  self.assertNotIn('secrets',self.put({'notes.md':'nothing here\n'}))
  gone=self.put({'lib/app.py':'print(2)\n'})['revision']
  r=store.restore_revision(self.p,gone-1,gone,auth=self.key); self.assertEqual(r['secrets'][0]['path'],'lib/app.py')   # a restore puts it back
 def test_refuse_saves_nothing_but_the_portal_is_only_warned_and_the_hub_not_checked(self):
  store.secret_check_settings_set({'mode':'refuse'}); rev=_rev(self.p); t=gh()
  with self.assertRaises(sc.SecretRefused) as e: self.put({'app.py':f'TOKEN = "{t}"\n'})
  self.assertTrue(str(e.exception).startswith('Secret: nothing saved.')); self.assertNotIn(t,str(e.exception))
  self.assertIsInstance(e.exception,ValueError)
  self.assertEqual(e.exception.details['secrets'][0]['kind'],'GitHub token'); self.assertEqual(_rev(self.p),rev)
  with self.assertRaises(sc.SecretRefused):
   store.patch_files(self.p,rev,'edit',[{'path':'app.py','old':'print(1)','new':f'TOKEN = "{t}"'}],auth=self.key)
  self.assertEqual(_rev(self.p),rev)
  r=self.put({'app.py':f'TOKEN = "{t}"\n'},auth='web'); self.assertEqual(r['secrets'][0]['kind'],'GitHub token')
  r=self.put({'b.py':f'TOKEN = "{gh()}"\n'},auth=''); self.assertNotIn('secrets',r)
 def test_save_notes_are_checked_too(self):
  r=self.put({'c.txt':'c\n'},prompt='use the key '+gh()+' for this'); self.assertEqual(r['secrets'][0]['field'],'prompt')
  store.secret_check_settings_set({'saves':'refuse'})
  with self.assertRaises(sc.SecretRefused): self.put({'d.txt':'d\n'},next_steps='rotate '+aws())
 def test_skip_paths_guesses_binary_and_parts(self):
  store.secret_check_settings_set({'skip_paths':['fixtures/*'],'guesses':'off'})
  self.assertNotIn('secrets',self.put({'fixtures/keys.py':f'T = "{gh()}"\n'}))
  self.assertNotIn('secrets',self.put({'conf.env':'DB_PASSWORD=Zx9!'+_alnum(8)+'\n'}))
  self.assertNotIn('secrets',self.put({'blob.bin':b'\x00\x01'+gh().encode()}))
  with unittest.mock.patch.object(sc,'SC_FILE_MAX',16): self.assertNotIn('secrets',self.put({'big.py':f'T = "{gh()}"\n'}))
  store.secret_check_settings_set({'guesses':None})
  self.assertEqual(self.put({'conf2.env':'DB_PASSWORD=Zx9!'+_alnum(8)+'\n'})['secrets'][0]['kind'],'password or key setting')
 def test_each_area_and_a_project_can_have_its_own_mode(self):
  store.secret_check_settings_set({'memories':'refuse','scratchpad':'off'})
  with self.assertRaises(sc.SecretRefused) as e: store.memory_save(self.p,'creds','token '+gh(),author=self.key)
  self.assertTrue(str(e.exception).startswith('Secret: nothing saved.'))
  self.assertEqual(store.memory_search(self.p,'creds'),[])
  r=store.scratchpad_post(self.p,'note','key is '+gh(),auth=self.key); self.assertNotIn('secrets',r)
  r=self.put({'e.py':f'T = "{gh()}"\n'}); self.assertIn('secrets',r)   # saves follow mode: warn
  store.secret_check_project_set(self.p,'off'); self.assertNotIn('secrets',self.put({'f.py':f'T = "{gh()}"\n'}))
  store.secret_check_project_set(self.p,'refuse'); self.assertEqual(store.project_rule(self.p)['secret_checks'],'refuse')
  with self.assertRaises(sc.SecretRefused): store.scratchpad_post(self.p,'note','key is '+gh(),auth=self.key)   # the project wins over the area
  self.assertEqual(store.secret_check_project_get(self.p),{'own':'refuse','saves':'refuse','hub':'warn'})
  self.assertEqual([x['project'] for x in store.secret_check_settings()['projects']],[self.p])
  store.secret_check_project_set(self.p,''); self.assertEqual(store.project_rule(self.p)['secret_checks'],'warn')
  store.secret_check_project_set(self.p,'refuse'); store.project_delete(self.p,self.p)
  with store.connect() as c: self.assertIsNone(c.execute('SELECT 1 FROM secret_check_projects WHERE project=?',(self.p,)).fetchone())
 def test_memories_and_hub_wide_memories_warn_by_default(self):
  r=store.memory_save('','box',f'login {aws()}',hub_wide=True,author=self.key)
  self.assertEqual((r['saved'],r['secrets'][0]['field'],r['secrets'][0]['area']),(True,'body','memories'))
  self.assertNotIn('secrets',store.memory_save(self.p,'plain','nothing secret here',author=self.key))
 def test_handoffs_prompts_and_replies(self):
  pc=store.tokens_create('Secret receiver '+tag())['id']
  r=store.prompt_handoff_create(self.key,'deploy with '+gh(),pc); self.assertEqual(r['secrets'][0]['field'],'prompt')
  store.secret_check_settings_set({'handoffs':'refuse'})
  with self.assertRaises(sc.SecretRefused) as e: store.prompt_handoff_create(self.key,'deploy with '+gh(),pc)
  self.assertTrue(str(e.exception).startswith('Secret: nothing sent.'))
  with self.assertRaises(sc.SecretRefused): store.handoff_create(self.key,self.p,'','use '+gh())
  t=gh(); out=store.prompt_handoff_reply(pc,r['id'],f'done, the new key is {t}')   # a reply keeps the work and drops the value
  self.assertTrue(out['secrets'][0]['redacted']); got=store.prompt_handoff_get(self.key,r['id'])
  self.assertNotIn(t,got['reply']); self.assertIn('the new key is [redacted]',got['reply'])
 def test_settings_are_checked_and_null_goes_back_to_the_default(self):
  for bad in ({'mode':'loud'},{'nope':'warn'},{'skip_paths':'tests/*'},{'skip_paths':['']},{'people':'refuse'},{}):
   with self.assertRaises(ValueError,msg=bad): store.secret_check_settings_set(bad)
  s=store.secret_check_settings_set({'mode':'refuse','skip_paths':['a/*','a/*']})
  self.assertEqual((s['settings']['mode'],s['settings']['skip_paths'],s['own']),('refuse',['a/*'],['mode','skip_paths']))
  self.assertNotIn('people',s['choices'])
  s=store.secret_check_settings_set({'mode':None,'skip_paths':None}); self.assertEqual((s['settings']['mode'],s['own']),('warn',[]))
  with self.assertRaises(ValueError): store.secret_check_project_set(self.p,'loud')
 def test_other_peoples_keys_can_be_held_to_refuse_on_a_multi_user_hub(self):
  store.hub_mode_set('multi'); self.addCleanup(lambda:store.hub_mode_set('single',confirm=True))
  self.addCleanup(lambda:store.secret_check_settings_set({'people':None}))
  sam=store.person_add('Secret Sam '+tag()); sk=store.tokens_create('Sam secret key '+tag(),sam['id'])['id']
  store.secret_check_settings_set({'people':'refuse'})
  with self.assertRaises(sc.SecretRefused): self.put({'g.py':f'T = "{gh()}"\n'},auth=sk)
  self.assertIn('secrets',self.put({'h.py':f'T = "{gh()}"\n'}))   # the owner's own key: warned
  self.assertEqual(store.secret_check_settings()['choices']['people'],['same','warn','refuse'])

class SecretCheckServerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  from hubweb import login_creds as lc
  import server
  cls.server=server; cls.http=TestClient(server.app,raise_server_exceptions=False)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':lc.ORIGIN}
 def setUp(self):
  _reset(); self.addCleanup(_reset); audit_web.forget()
  k=store.tokens_create('Secret http '+tag()); self.key=k['id']; self.h={'Authorization':'Bearer '+k['token'],'X-Real-IP':'203.0.113.41'}
  self.p=store.create_project('Secret http '+tag())['id']; save(self.p,{'a.txt':'a\n'})
 def rpc(self,headers,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=headers)
 def test_warned_and_refused_saves_are_in_the_audit_trail_without_the_value(self):
  self.assertGreaterEqual(tuple(map(int,self.server.VERSION.split('.'))),(1,41,0))
  t=gh(); r=self.rpc(self.h,'checkpoint',project_id=self.p,base_revision=1,summary='add',files={'cfg.py':enc(f'TOKEN = "{t}"\n')})
  self.assertEqual(r.status_code,200,r.text); self.assertEqual(r.json()['secrets'][0]['path'],'cfg.py')
  e=store.audit_trail_list(op='secret_found',who=self.key)['entries'][0]
  self.assertEqual((e['outcome'],e['project'],e['detail']['during'],e['detail']['area'],e['detail']['places']),('ok',self.p,'checkpoint','saves',['cfg.py:1']))
  store.secret_check_settings_set({'mode':'refuse'}); t2=gh()
  r=self.rpc(self.h,'checkpoint',project_id=self.p,base_revision=2,summary='add',files={'cfg2.py':enc(f'TOKEN = "{t2}"\n')})
  self.assertEqual(r.status_code,400,r.text); self.assertTrue(r.json()['error'].startswith('Secret:')); self.assertEqual(r.json()['details']['secrets'][0]['line'],1)
  got=store.audit_trail_list(who=self.key,limit=5)['entries']
  self.assertEqual([(x['op'],x['outcome']) for x in got[:2]],[('secret_found','refused'),('checkpoint','refused')])
  trail=json.dumps(store.audit_trail_list(who=self.key)); self.assertNotIn(t,trail); self.assertNotIn(t2,trail)
  r=self.rpc(self.h,'memory_save',project_id=self.p,name='m',body='key '+gh()); self.assertEqual(r.status_code,400)
  self.assertEqual(store.audit_trail_list(op='secret_found',who=self.key)['entries'][0]['detail']['area'],'memories')
 def test_any_key_reads_the_settings_and_only_the_portal_changes_them(self):
  self.assertIn('secret_check_settings',operations.OPS)
  for op in ('secret_check_settings_set','secret_check_project_set','secret_check_project_get'): self.assertIn(op,operations.ADMIN); self.assertNotIn(op,operations.OPS)
  self.assertIn('secret_check_project_get',operations.UNAUDITED)
  self.assertEqual(self.rpc(self.h,'secret_check_settings').json()['settings']['mode'],'warn')
  self.assertEqual(self.rpc(self.h,'secret_check_settings_set',settings={'mode':'off'}).status_code,400)
  r=self.rpc(self.web,'secret_check_settings_set',settings={'mode':'off'}); self.assertEqual(r.status_code,200,r.text)
  self.assertEqual(self.rpc(self.h,'project_rule',project_id=self.p).json()['secret_checks'],'off')
  self.assertEqual(self.rpc(self.web,'secret_check_project_set',project_id=self.p,mode='refuse').json()['own'],'refuse')
 def test_the_alert_is_opt_in(self):
  self.assertIn('secrets',notify.NT_EVENTS); self.assertIn('secrets',notify.NT_OPT_IN); self.assertNotIn('secrets',notify._nt_events(None))
 def test_the_portal_has_both_panels(self):
  html=(ROOT/'static/index.html').read_text()
  self.assertIn('<div id="secret-checks-project"></div>',html)
  self.assertLess(html.index('static/js/secret-checks.js'),html.index('static/js/settings-page.js'))
  js=(ROOT/'static/js/secret-checks.js').read_text()
  for call in ("api('secret_check_settings')","api('secret_check_settings_set'","api('secret_check_project_get'","api('secret_check_project_set'"): self.assertIn(call,js)
  self.assertIn('secretChecksBuild()',(ROOT/'static/js/settings-page.js').read_text()); self.assertIn('secretChecksLoad()',(ROOT/'static/js/settings-page.js').read_text())
  self.assertIn('renderSecretChecksProject()',(ROOT/'static/js/handoffs.js').read_text()); self.assertIn('secretChecksNotice(data)',(ROOT/'static/js/base.js').read_text())
  self.assertIn("secret_found:'Possible secret found'",(ROOT/'static/js/audit.js').read_text())
