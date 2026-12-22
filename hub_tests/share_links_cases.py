"""Read-only share links (hub 1.116.0, hubstore/share_links.py, hubweb/share_web.py, docs/share-links.md): off by default; a link shows one
project's files read-only to someone with no hub access, never private files or files the secret checks flag; it ends, can be turned off
and removed; only its own token opens the page, and the token opens nothing else."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, re, time, unittest
from pathlib import Path
import store
from hubstore import share_links as sl
from hubstore.policy import Forbidden
from hub_tests.admins_cases import AdminBase
from hub_tests.teamwork_users_cases import single
__all__=['ShareLinkStoreTests','ShareLinkMarkdownTests','ShareLinkServerTests','ShareLinkRoleTests']
ROOT=Path(__file__).resolve().parents[1]
SECRET='ghp_aB3kL9mN2pQ7rS5tV8wX1yZ4cD6fG0hJ2kL4'  # aihub:allow-secret (made-up test value)
PNG=b'\x89PNG\r\n\x1a\n'+b'\x00'*24
FILES={'README.md':'# Demo\n\nSee [the code](src/app.py), ![shot](docs/shot.png) and [out](https://example.com).\n\n- one\n- two\n',
 'src/app.py':'print("hi")\n','src/settings.py':'API_KEY = "'+SECRET+'"\n','docs/shot.png':PNG,'docs/logo.svg':'<svg onload="alert(1)"></svg>',
 'notes/private.txt':'mine','data.bin':b'\x00\x01\x02','deploy/agent.json':'{}','backup.sql':'select 1;'}

def clean():
 with store.connect() as c:
  c.execute('DELETE FROM share_visits'); c.execute('DELETE FROM share_links'); c.execute('DELETE FROM meta WHERE key=?',(sl.SL_META,))
def project(files=FILES,summary='first'):
 p=store.create_project('Share '+tag(),'A demo project')['id']; save(p,files,summary=summary); return p
def token_of(made): return made['path'].rsplit('/',1)[-1]
def hidden(test,tok,**kw):
 with test.assertRaises(ValueError): store.share_view(tok,**kw)

class ShareLinkStoreTests(unittest.TestCase):
 def setUp(self): single(); clean(); self.addCleanup(clean)
 def test_off_by_default_and_nothing_opens_while_off(self):
  p=project(); self.assertFalse(store.share_links_get()['on'])
  with self.assertRaises(Forbidden): store.share_link_create(p)
  store.share_links_hub_set(True); made=store.share_link_create(p); tok=token_of(made)
  self.assertIsNotNone(store.share_view(tok))
  store.share_links_hub_set(False); self.assertIsNone(store.share_view(tok))
  with self.assertRaises(Forbidden): store.share_link_set(made['link']['id'],on=True)
  store.share_links_hub_set(True); self.assertIsNotNone(store.share_view(tok))
 def test_the_hub_keeps_only_a_hash_and_a_sealed_copy(self):
  store.share_links_hub_set(True); p=project(); made=store.share_link_create(p,label='Recruiter'); tok=token_of(made)
  self.assertTrue(sl.SL_TOKEN_RE.fullmatch(tok)); self.assertTrue(made['path'].startswith('remote/share/shr_'))
  with store.connect() as c: row=dict(c.execute('SELECT * FROM share_links WHERE id=?',(made['link']['id'],)).fetchone())
  self.assertNotIn(tok,json.dumps(row)); self.assertTrue(row['sealed'].startswith('sealed:v1:'))
  self.assertNotIn(tok,json.dumps(store.share_links_get()))
  self.assertEqual(store.share_link_copy(made['link']['id'])['path'],made['path'])
 def test_private_files_left_out_files_and_files_with_secrets_never_show(self):
  store.share_links_hub_set(True); p=project(); tok=token_of(store.share_link_create(p,exclude=['notes/']))
  top=store.share_view(tok); names={e['name'] for e in top['entries']}
  self.assertEqual(names,{'README.md','src','docs','data.bin'}); self.assertTrue(top['readme'])
  src=store.share_view(tok,'src'); self.assertEqual([e['name'] for e in src['entries']],['app.py']); self.assertEqual(src['held'],1)
  self.assertEqual(store.share_view(tok,file='src/app.py')['text'],'print("hi")\n')
  for kw in (dict(file='src/settings.py'),dict(file='deploy/agent.json'),dict(file='backup.sql'),dict(file='notes/private.txt'),dict(folder='notes'),
   dict(folder='deploy'),dict(file='missing.txt'),dict(folder='../src'),dict(picture='src/app.py'),dict(picture='docs/logo.svg'),dict(history=True)):
   with self.subTest(kw=kw): hidden(self,tok,**kw)
  pic=store.share_view(tok,picture='docs/shot.png'); self.assertEqual((pic['type'],pic['data']),('image/png',PNG))
  self.assertEqual(store.share_view(tok,file='docs/logo.svg')['shows'],'text')   # shown as text on the page, never served as a picture
  self.assertEqual(store.share_view(tok,file='data.bin')['shows'],'binary')
 def test_only_the_folders_picked_and_one_revision(self):
  store.share_links_hub_set(True); p=project(); first=store.get_project(p,history=False)['revision']
  tok=token_of(store.share_link_create(p,include=['src'],revision=first))
  self.assertEqual([e['name'] for e in store.share_view(tok)['entries']],['src']); hidden(self,tok,file='README.md')
  save(p,{'src/new.py':'x=1\n'})
  self.assertEqual([e['name'] for e in store.share_view(tok,'src')['entries']],['app.py'])   # still the revision it was made for
  with self.assertRaises(ValueError): store.share_link_create(p,revision=999)
  with self.assertRaises(ValueError): store.share_link_create(p,include=['../etc'])
  with self.assertRaises(ValueError): store.share_link_create(p,expires_days=3)
 def test_history_only_when_ticked_and_redacted(self):
  store.share_links_hub_set(True); p=project(summary='first with '+SECRET)
  hidden(self,token_of(store.share_link_create(p)),history=True)
  saves=store.share_view(token_of(store.share_link_create(p,history=True)),history=True)['saves']
  self.assertEqual(len(saves),1); self.assertNotIn(SECRET,json.dumps(saves))
 def test_turned_off_ended_and_removed_links_stop(self):
  store.share_links_hub_set(True); p=project(); made=store.share_link_create(p,expires_days=7); id=made['link']['id']; tok=token_of(made)
  store.share_link_off(id); self.assertIsNone(store.share_view(tok)); self.assertEqual(store.share_links_get()['links'][0]['state'],'off')
  store.share_link_set(id,on=True); self.assertIsNotNone(store.share_view(tok))
  with store.connect() as c: c.execute('UPDATE share_links SET expires=? WHERE id=?',(time.time()-1,id))
  self.assertIsNone(store.share_view(tok)); self.assertEqual(store.share_links_get()['links'][0]['state'],'ended')
  store.share_link_set(id,expires_days=30); self.assertIsNotNone(store.share_view(tok))
  never=store.share_link_create(p,expires_days=0); self.assertIsNone(never['link']['expires'])
  store.share_link_remove(id); self.assertIsNone(store.share_view(tok))
  with self.assertRaises(ValueError): store.share_link_copy(id)
  self.assertIsNone(store.share_view('shr_'+'x'*43)); self.assertIsNone(store.share_view('not a token'))
 def test_views_are_counted_and_only_the_last_ones_kept(self):
  store.share_links_hub_set(True); p=project(); made=store.share_link_create(p); tok=token_of(made); id=made['link']['id']
  store.share_view(tok); store.share_view(tok,file='src/app.py')
  v=store.share_link_visits(id); self.assertEqual(v['views'],2); self.assertEqual([x['kind'] for x in v['visits']],['file','folder'])
  with store.connect() as c: c.executemany('INSERT INTO share_visits(link,at,kind,path) VALUES(?,?,?,?)',[(id,1000.0+i,'folder','') for i in range(sl.SL_VISITS_KEEP+30)])
  store.share_view(tok)
  with store.connect() as c: self.assertLessEqual(c.execute('SELECT COUNT(*) FROM share_visits WHERE link=?',(id,)).fetchone()[0],sl.SL_VISITS_KEEP)
 def test_preview_says_what_is_kept_off_and_why(self):
  store.share_links_hub_set(True); p=project()
  r=store.share_link_preview(project_id=p,exclude=['notes/'])
  self.assertEqual(r['held'],['src/settings.py']); self.assertEqual((r['private'],r['left_out'],r['outside']),(2,1,0))
  self.assertNotIn('src/settings.py',r['shown']); self.assertIn('README.md',r['shown'])
  self.assertEqual(r['total'],len(FILES))
 def test_the_hub_keeps_at_most_SL_MAX_links(self):
  store.share_links_hub_set(True); p=project()
  with store.connect() as c: c.executemany('INSERT INTO share_links(id,hash,project,made) VALUES(?,?,?,?)',[(f'sl_x{i}',f'share:x{i}',p,1.0) for i in range(sl.SL_MAX)])
  with self.assertRaises(ValueError): store.share_link_create(p)

class ShareLinkMarkdownTests(unittest.TestCase):
 def test_only_its_own_tags_come_out(self):
  from hubweb.share_web import markdown
  out=markdown('<script>alert(1)</script> [x](javascript:alert(1)) <img src=x onerror=alert(1)> ![a](docs/a.svg) ![b](docs/b.png) [c](../../etc/passwd) [d](//evil.test) `<i>`')
  self.assertNotIn('<script',out); self.assertNotIn('onerror',out); self.assertNotIn('javascript:',out); self.assertNotIn('//evil.test',out)
  self.assertNotIn('a.svg',out); self.assertIn('src="?p=docs/b.png"',out); self.assertNotIn('href="../',out)
  self.assertIn('&lt;i&gt;',out)
  allowed={'p','a','img','code','pre','h1','h2','h3','h4','h5','h6','ul','ol','li','blockquote','table','tr','td','th','strong','em','hr','br'}
  for f in ['README.md']+sorted(str(x.relative_to(ROOT)) for x in (ROOT/'docs').glob('*.md')):
   tags={t.lower() for t in re.findall(r'<\s*/?\s*([A-Za-z0-9]+)',markdown((ROOT/f).read_text(encoding='utf-8')))}
   self.assertLessEqual(tags,allowed,f)

class ShareLinkServerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app,follow_redirects=False,raise_server_exceptions=False)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}
 def setUp(self): single(); clean(); self.addCleanup(clean)
 def rpc(self,op,**a): return self.http.post('/api/rpc',json={'op':op,'args':a},headers=self.web)
 def test_only_the_links_token_opens_the_page_and_it_opens_nothing_else(self):
  from hubweb import operations, portal_login
  for op in ('share_links_get','share_links_hub_set','share_link_create','share_link_set','share_link_off','share_link_remove','share_link_copy','share_link_visits','share_link_preview'):
   self.assertIn(op,operations.ADMIN); self.assertNotIn(op,operations.OPS); self.assertNotIn(op,operations.DEVICE)
  for op in ('share_link_create','share_link_set'): self.assertIn(op,portal_login.STEPUP)
  self.assertEqual(self.rpc('share_link_create',project_id=project()).status_code,403)   # off by default
  self.assertEqual(self.rpc('share_links_hub_set',on=True).status_code,200)
  p=project(); r=self.rpc('share_link_create',project_id=p,label='Recruiter'); self.assertEqual(r.status_code,200,r.text); path=r.json()['path']; tok=path.rsplit('/',1)[-1]
  self.assertNotIn(tok,self.rpc('audit_list').text); self.assertNotIn(tok,self.rpc('share_links_get').text)
  for base in ('/api/share/','/remote/share/'):
   r=self.http.get(base+tok); self.assertEqual(r.status_code,200,r.text)
   self.assertIn('<h1>Share',r.text); self.assertIn('README.md',r.text); self.assertNotIn('settings.py',r.text); self.assertNotIn('<script',r.text)
   self.assertEqual(r.headers['cache-control'],'no-store'); self.assertEqual(r.headers['referrer-policy'],'no-referrer')
   self.assertIn('noindex',r.headers['x-robots-tag']); csp=r.headers['content-security-policy']
   self.assertIn("default-src 'none'",csp); self.assertNotIn('script-src',csp); self.assertIn("frame-ancestors 'none'",csp)
  self.assertEqual(self.http.get('/remote/share/'+tok+'?f=src/app.py').status_code,200)
  self.assertIn('print(&quot;hi&quot;)',self.http.get('/remote/share/'+tok+'?f=src/app.py').text)
  pic=self.http.get('/remote/share/'+tok+'?p=docs/shot.png'); self.assertEqual(pic.status_code,200); self.assertEqual(pic.headers['content-type'],'image/png')
  self.assertIn('sandbox',pic.headers['content-security-policy']); self.assertEqual(pic.content,PNG)
  for q in ('?f=src/settings.py','?f=deploy/agent.json','?d=notes2','?p=docs/logo.svg','?h=1'):
   with self.subTest(q=q): self.assertEqual(self.http.get('/remote/share/'+tok+q).status_code,404)
  for bad,headers in (('shr_'+'y'*43,{}),('shr_'+'y'*43,self.web),('',{}),(tok[:-1],{})):
   r=self.http.get('/remote/share/'+bad,headers=headers); self.assertIn(r.status_code,(404,405)); self.assertNotIn('README.md',r.text)
  # the token opens nothing else
  for headers in ({'Authorization':'Bearer '+tok},{'Authorization':'Bearer '+tok,'X-AI-Request':'1','Origin':'https://hub.test'}):
   self.assertIn(self.http.post('/api/rpc',json={'op':'list_projects','args':{}},headers=headers).status_code,(401,403))
  self.assertEqual(self.rpc('share_links_hub_set',on=False).status_code,200)
  self.assertEqual(self.http.get('/remote/share/'+tok).status_code,404)
 def test_the_portal_has_the_panel_and_its_script(self):
  html=(ROOT/'static'/'index.html').read_text(encoding='utf-8')
  self.assertIn('id="share-links-panel"',html); self.assertLess(html.index('static/js/share-links.js'),html.index('static/js/handoffs.js'))
  js=(ROOT/'static'/'js'/'share-links.js').read_text(encoding='utf-8')
  for kind,name in re.findall(r'^(?:async\s+)?(const|let|var|class|function)\s+([A-Za-z_$][\w$]*)',js,re.M): self.assertTrue(name.startswith(('shareLinks','SHARE_LINKS','renderShareLinks')),name)
  self.assertIn("renderShareLinks",(ROOT/'static'/'js'/'handoffs.js').read_text(encoding='utf-8'))
  self.assertIn("shareLinksLoad",(ROOT/'static'/'js'/'settings-page.js').read_text(encoding='utf-8'))

class ShareLinkRoleTests(AdminBase):
 def setUp(self): super().setUp(); clean(); self.addCleanup(clean)
 def ok(self,r): self.assertEqual(r.status_code,200,r.text); return r.json()
 def test_owners_make_links_security_stops_them_auditors_only_read(self):
  sec,_=self.make_admin('sls-'+self.t,'security'); aud,_=self.make_admin('sla-'+self.t,'auditor'); own,_=self.make_admin('slo-'+self.t,'owner')
  p=project()
  for tok in (sec,aud): self.assertNotEqual(self.me(tok,'share_links_hub_set',on=True).status_code,200)
  self.ok(self.me(own,'share_links_hub_set',on=True))
  made=self.ok(self.me(own,'share_link_create',project_id=p,label='Recruiter')); id=made['link']['id']; tok=token_of(made)
  self.assertTrue(made['link']['by']); self.assertNotEqual(made['link']['by'],'the hub account')
  for t in (sec,aud):
   self.assertNotEqual(self.me(t,'share_link_create',project_id=p).status_code,200)
   self.assertNotEqual(self.me(t,'share_link_copy',id=id).status_code,200)
   self.assertNotEqual(self.me(t,'share_link_preview',id=id).status_code,200)
   self.assertNotEqual(self.me(t,'share_link_set',id=id,history=True).status_code,200)
   self.assertEqual(len(self.ok(self.me(t,'share_links_get'))['links']),1)
   self.ok(self.me(t,'share_link_visits',id=id))
  self.assertNotEqual(self.me(aud,'share_link_off',id=id).status_code,200)
  self.assertNotEqual(self.me(aud,'share_links_hub_set',on=False).status_code,200)
  self.ok(self.me(sec,'share_link_off',id=id)); self.assertIsNone(store.share_view(tok))
  self.ok(self.me(sec,'share_link_remove',id=id)); self.assertEqual(store.share_links_get()['links'],[])
  self.ok(self.me(sec,'share_links_hub_set',on=False)); self.assertFalse(store.share_links_get()['on'])
