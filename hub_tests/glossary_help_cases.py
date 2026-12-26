"""The glossary, help on the hub's own words and the guides read in the portal (hub 1.225.0; static/js/glossary-terms.js,
static/js/glossary.js, static/js/help.js, hubweb/help_docs.py, docs/help-and-glossary.md).
help_docs_list names only the guides written for people that this copy ships, by an allow-list checked before the disk is touched;
help_doc_read returns one of them and refuses everything else: other folders, traversal, other endings, links out of the hub's folder,
files past the size cap and guides a packaged hub does not carry. Both are portal reads, unaudited, open to every admin role and to no
computer's key. The portal side runs in node (portal_tests/glossary_help_test.js)."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import re, shutil, subprocess, tempfile, unittest.mock
import store
from hubstore import admins, demo
from hubweb import operations, help_docs
__all__=['GlossaryHelpTests']

class GlossaryHelpTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app); cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}
 def rpc(self,headers,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=headers)
 def copy(self,files):
  """A stand-in hub folder holding these files ({path: text or bytes}); help_docs reads it for the rest of the test."""
  root=Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree,root,True)
  for path,body in files.items():
   f=root/path; f.parent.mkdir(parents=True,exist_ok=True)
   f.write_bytes(body if isinstance(body,bytes) else body.encode())
  p=unittest.mock.patch.object(help_docs,'ROOT',root); p.start(); self.addCleanup(p.stop)
  help_docs._TITLES.clear(); self.addCleanup(help_docs._TITLES.clear)
  return root
 def test_the_list_holds_the_guides_for_people_and_nothing_internal(self):
  got=help_docs.help_docs_list(); paths=[g['path'] for g in got['guides']]
  self.assertEqual(got['max_bytes'],help_docs.HELP_MAX)
  for must in ('docs/agent-board.md','docs/accounts.md','docs/share-links.md','docs/setup-guide.md','docs/clashes.md','docs/help-and-glossary.md','client/SETUP.md','UPDATING.md','docs/releases/1.210.1.md'):
   if (ROOT/must).is_file(): self.assertIn(must,paths)   # a packaged hub ships fewer guides: what is there is listed
  self.assertIn('docs/agent-board.md',paths); self.assertIn('client/SETUP.md',paths)   # every copy has these two
  for never in ('docs/open-items.md','docs/known-limits.md','docs/in-progress.md','docs/work-items.md','docs/plan-archive.md','docs/orchestration-roadmap.md','docs/generalization-plan.md','docs/history.md','docs/ui-redesign.md',
    'docs/design.md','docs/design-teamwork.md','docs/design-skills-and-state.md','README.md','AI_CONTEXT.md','SECURITY.md'): self.assertNotIn(never,paths)
  self.assertFalse([p for p in paths if p.startswith(('docs/pending/','docs/audits/','docs/images/','docs/plugin-example/')) or not p.endswith('.md')])
  self.assertEqual(len(paths),len(set(paths)))
  groups=[g['group'] for g in got['guides']]
  self.assertEqual(groups,sorted(groups,key=['setup','guide','release'].index))   # setting up first, release notes last
  guides=[g['title'].casefold() for g in got['guides'] if g['group']=='guide']; self.assertEqual(guides,sorted(guides))
  notes=[tuple(map(int,re.findall(r'\d+',g['path']))) for g in got['guides'] if g['group']=='release' and not g['path'].endswith('/older.md')]; self.assertEqual(notes,sorted(notes,reverse=True))   # newest first
  by={g['path']:g for g in got['guides']}
  if 'docs/accounts.md' in by: self.assertEqual(by['docs/accounts.md']['title'],'Accounts, keys and synced choices')   # the first heading without its "(hub 1.107.0)"
  if 'docs/releases/1.210.1.md' in by: self.assertEqual(by['docs/releases/1.210.1.md']['title'],'Release 1.210.1')
  self.assertEqual(by['client/SETUP.md']['group'],'setup'); self.assertEqual(by['docs/agent-board.md']['title'],'The agent board')
  for g in got['guides']:
   self.assertTrue(g['title'].strip() and len(g['title'])<=120,g); self.assertLessEqual(g['bytes'],help_docs.HELP_MAX); self.assertTrue(help_docs.help_group(g['path']),g)
  if 'docs/releases/older.md' in by: self.assertEqual((paths[-1],by[paths[-1]]['title']),('docs/releases/older.md','Older versions'))   # 1.326.0: the versions folded to a line each, last
  for g in got['guides'][:6]+got['guides'][-2:]:   # what is listed can be read, whole
   r=help_docs.help_doc_read(g['path']); self.assertEqual((r['path'],r['title'],r['group'],r['bytes']),(g['path'],g['title'],g['group'],g['bytes']))
   self.assertEqual(r['text'],(ROOT/g['path']).read_text(encoding='utf-8'))
 def test_everything_outside_the_allow_list_is_refused_before_the_disk_is_touched(self):
  bad=['','docs','docs/','../server.py','docs/../server.py','docs/../../etc/passwd','/etc/passwd','docs/pending/x.md','docs/audits/qol-2026-12-21/usability.md','docs/in-progress.md',
   'docs/work-items.md','docs/design.md','docs/design-teamwork.md','docs/orchestration-roadmap.md','docs\\agent-board.md','docs/agent-board.MD','docs/agent-board.md/','docs//agent-board.md',
   'DOCS/agent-board.md','docs/agent-board.md\x00','docs/agent-board.md\n','docs/agent-board.txt','docs/agent-board','docs/.hidden.md','docs/images/hero.svg','docs/releases/../in-progress.md',
   'docs/releases/latest.md','docs/releases/1.2.md','README.md','server.py','hubweb/help_docs.py','client/aihub.py','client/setup.md','file:///etc/passwd','https://example.org/x.md',
   'docs/%2e%2e/server.py','docs/a'*40+'.md',None,5,True,['docs/clashes.md'],{'path':'docs/clashes.md'}]
  with unittest.mock.patch.object(help_docs,'_help_file',side_effect=AssertionError('the disk was looked at')):
   for path in bad:
    self.assertEqual(help_docs.help_group(path),'',repr(path))
    with self.assertRaises(ValueError,msg=repr(path)) as e: help_docs.help_doc_read(path)
    self.assertEqual(str(e.exception),'That is not one of the guides shown here')
 def test_a_copy_with_few_guides_links_out_of_the_folder_and_the_size_cap(self):
  outside=Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree,outside,True); (outside/'secret.md').write_text('# Not for the portal\n')
  root=self.copy({'docs/agent-board.md':'# The agent board (hub 1.61.0)\n\nText.\n','docs/in-progress.md':'# Work in progress\n','docs/pending/note.md':'# A note\n',
   'docs/no-title.md':'just text\n','docs/big.md':b'# Big\n'+b'x'*help_docs.HELP_MAX,'docs/at-the-cap.md':b'# Cap\n'+b'y'*(help_docs.HELP_MAX-6),'docs/bytes.md':b'# Odd \xff bytes\n\n\xfe\n',
   'docs/releases/1.2.3.md':'# AI Hub 1.2.3\n','docs/releases/1.10.0.md':'# AI Hub 1.10.0\n','docs/releases/notes.txt':'no'})
  (root/'docs/folder.md').mkdir()   # a folder with a guide's name is not a guide
  try: (root/'docs/linked.md').symlink_to(outside/'secret.md'); linked=True
  except OSError: linked=False
  got=help_docs.help_docs_list(); paths=[g['path'] for g in got['guides']]
  self.assertEqual(paths,['docs/at-the-cap.md','docs/no-title.md','docs/bytes.md','docs/agent-board.md','docs/releases/1.10.0.md','docs/releases/1.2.3.md'])   # no client guide here: only what exists
  by={g['path']:g for g in got['guides']}
  self.assertEqual(by['docs/agent-board.md']['title'],'The agent board'); self.assertEqual(by['docs/no-title.md']['title'],'No title'); self.assertEqual(by['docs/at-the-cap.md']['bytes'],help_docs.HELP_MAX)
  self.assertEqual(help_docs.help_doc_read('docs/agent-board.md')['text'],'# The agent board (hub 1.61.0)\n\nText.\n')
  self.assertIn('\ufffd',help_docs.help_doc_read('docs/bytes.md')['text'])   # bytes that are not text are shown as such, never an error
  for path,why in (('docs/big.md','That guide is too long to show here'),('docs/clashes.md','This hub does not ship that guide'),('client/SETUP.md','This hub does not ship that guide'),
    ('docs/folder.md','This hub does not ship that guide'),('docs/releases/9.9.9.md','This hub does not ship that guide'),('docs/in-progress.md','That is not one of the guides shown here')):
   with self.assertRaises(ValueError,msg=path) as e: help_docs.help_doc_read(path)
   self.assertEqual(str(e.exception),why,path)
  if linked:   # a link that leaves the hub's folder is not followed
   self.assertNotIn('docs/linked.md',paths)
   with self.assertRaises(ValueError) as e: help_docs.help_doc_read('docs/linked.md')
   self.assertEqual(str(e.exception),'This hub does not ship that guide')
  empty=self.copy({}); self.assertEqual(help_docs.help_docs_list()['guides'],[])   # no docs folder at all: an empty list, no error
 def test_the_portal_reads_them_and_no_computer_key_does(self):
  r=self.rpc(self.web,'help_docs_list'); self.assertEqual(r.status_code,200,r.text); self.assertIn('docs/agent-board.md',[g['path'] for g in r.json()['guides']])
  r=self.rpc(self.web,'help_doc_read',path='docs/agent-board.md'); self.assertEqual(r.status_code,200,r.text); self.assertTrue(r.json()['text'].startswith('# The agent board'))
  for path in ('../server.py','docs/pending/x.md','docs/in-progress.md'):
   r=self.rpc(self.web,'help_doc_read',path=path); self.assertEqual((r.status_code,r.json()['error']),(400,'That is not one of the guides shown here'),path)
  r=self.rpc(self.web,'help_doc_read',path='docs/clashes.md',_root='/etc'); self.assertEqual(r.status_code,400,r.text)   # nothing a caller sends moves the folder
  key=store.tokens_create('Help '+tag())['token']; device={'Authorization':'Bearer '+key,'X-AI-Request':'1'}
  for op in ('help_docs_list','help_doc_read'): self.assertEqual(self.rpc(device,op,path='docs/clashes.md').status_code,400,op)   # unknown to a computer's key
 def test_a_visitor_to_the_demo_hub_reads_the_guides_and_nothing_else_of_the_disk(self):
  from hub_tests.demo_cases import demo_on
  visitor={'X-AI-Request':'1','Origin':'https://hub.test'}; http=__import__('starlette.testclient',fromlist=['TestClient']).TestClient(__import__('server').app,base_url='https://hub.test')
  post=lambda op,**args: http.post('/api/rpc',json={'op':op,'args':args},headers=visitor)
  self.assertEqual(post('help_docs_list').status_code,401)   # a hub that is not a demo: no key, no guides
  with demo_on():
   r=post('help_docs_list'); self.assertEqual(r.status_code,200,r.text); self.assertIn('docs/agent-board.md',[g['path'] for g in r.json()['guides']])
   r=post('help_doc_read',path='docs/agent-board.md'); self.assertEqual(r.status_code,200,r.text)
   r=post('help_doc_read',path='../server.py'); self.assertEqual(r.status_code,400,r.text)
   self.assertIn('help_doc_read',post('portal_whoami').json()['ops'])   # so the demo's portal offers the guides
 def test_wiring(self):
  for op in ('help_docs_list','help_doc_read'):
   self.assertIn(op,operations.ADMIN); self.assertNotIn(op,operations.OPS); self.assertNotIn(op,operations.DEVICE); self.assertIn(op,operations.UNAUDITED)
   for role in ('auditor','people','security'): self.assertEqual(admins.admin_refusal(role,op),'',(role,op))   # every admin role may read the guides
   self.assertEqual(demo.visitor_refusal(op),'',op)   # and a visitor to the demo hub
  index=(ROOT/'static/index.html').read_text(encoding='utf-8')
  order=[index.index(f'<script src="static/js/{name}" defer></script>') for name in ('markdown.js','route.js','glossary-terms.js','glossary.js','help.js','polish.js')]+[index.index('<script src="static/app.js" defer>')]
  self.assertEqual(order,sorted(order))   # after the renderer and the address handling they use, before app.js starts the page
  for name in ('glossary-terms.js','glossary.js','help.js'):
   text=(ROOT/'static/js'/name).read_text(encoding='utf-8'); self.assertNotIn('innerHTML',text.split('*/',1)[1],name); self.assertNotRegex(text,r'style="|eval\(',name)
  css=(ROOT/'static/style.css').read_text(encoding='utf-8'); block=css[css.index('/* ---- Glossary, word help and Help (hub 1.225.0) ---- */'):]
  self.assertNotRegex(block.split('/* ----',2)[1] if block.count('/* ----')>1 else block,r'#[0-9a-fA-F]{3,8}\b|rgb\(')   # the themes' own colours only
  self.assertIn('.gloss-term',block); self.assertIn('prefers-reduced-motion',block)
  views=(ROOT/'static/js/views.js').read_text(encoding='utf-8'); self.assertIn("board:['','Board','']",views); self.assertIn("status:['','Status','']",views)   # Q-26: the heading says what the sidebar says
 @unittest.skipUnless(shutil.which('node'),'node is not installed')
 def test_the_glossary_the_word_help_and_the_guide_reader_in_node(self):
  """portal_tests/glossary_help_test.js: the words are whole and point at real guides and headings; what is marked and what never is, once a
  panel, fast on a large page; the tip with keys and taps; Help's addresses, the Glossary, the guides and their links. Hub 1.227.0: the tip
  keeps clear of a tile's figure, a pressed tab or menu entry loses its tip until it is left and come back to, and Help offers What's new."""
  test=ROOT/'portal_tests'/'glossary_help_test.js'
  if not test.exists(): self.skipTest('portal_tests/glossary_help_test.js is not in this copy')
  r=subprocess.run(['node',str(test)],capture_output=True,text=True,timeout=180)
  self.assertEqual(r.returncode,0,r.stdout+r.stderr)
  names=ROOT/'portal_tests'/'private_names_test.js'
  if names.exists():
   r=subprocess.run(['node',str(names)],capture_output=True,text=True,timeout=120); self.assertEqual(r.returncode,0,r.stdout+r.stderr)
 def test_every_word_points_at_a_guide_the_hub_lists(self):
  node=shutil.which('node')
  if not node: self.skipTest('node is not installed')
  r=subprocess.run([node,'-e',"process.stdout.write(JSON.stringify(require(process.argv[1]).GLOSSARY))",str(ROOT/'static/js/glossary-terms.js')],capture_output=True,text=True,timeout=60)
  self.assertEqual(r.returncode,0,r.stderr); words=json.loads(r.stdout)
  self.assertTrue(25<=len(words)<=45,len(words))
  listed={g['path'] for g in help_docs.help_docs_list()['guides']}
  for w in words:
   if not w['doc']: continue
   self.assertIn(help_docs.help_group(w['doc']),('guide','setup'),w['id'])   # a path the allow-list takes
   if (ROOT/w['doc']).is_file(): self.assertIn(w['doc'],listed,w['id'])   # and listed wherever this copy ships it
