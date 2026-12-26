"""Condensing a README (hub 1.306.4, hubstore/readme_condense.py, docs/readme-refresh.md): versions are counted, those saved together too, the count
survives a restart and starts again after a condense; the refresh that is due condenses too, or one asked for by hand; and what a reader needs that
went missing is named before the review."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import hashlib, shutil, subprocess
import store
from hubstore import readme_condense as rc, readme_refresh as rr
from hub_tests.git_link_cases import rev
from hub_tests.readme_refresh_cases import clean, finish, pyver, runs, tasks
__all__=['ReadmeCondenseTextTests','ReadmeCondenseTests','ReadmeCondensePanelTests']

BEFORE='''# App

![A picture](docs/hero.svg)

A small app. See [the site](https://example.com/app).

## Install

Get Python 3.11 or newer first, then run the two commands below in the folder where you unpacked the app, and answer its questions.

```sh
pip install app
app start --port 8080
```

## Features

| | |
|---|---|
| **Boards** | Boards hold cards. See [boards](docs/boards.md). |
| **Search** | Search finds things. See [search](docs/search.md). |

<!-- readme:keep -->
Written by hand for my grandmother.
<!-- /readme:keep -->

## What's new

<details open>
<summary><b>1.3.0</b>: search</summary>

Search was added.
</details>

<details>
<summary><b>1.2.0</b>: boards</summary>

Boards were added.

```sh
app board
```
</details>

<details>
<summary><b>1.0.0 to 1.1.0</b>: the start</summary>

The start of it.
</details>

## License

MIT, see [LICENSE](LICENSE). Mail help@example.com.
'''
CUT=BEFORE[:BEFORE.index('<details>')]+'Older versions: [release notes](docs/releases/).\n\n'+BEFORE[BEFORE.index('## License'):]
def long(text): return text+'\n## More\n\n'+'words and words\n\n'*2000

class ReadmeCondenseTextTests(unittest.TestCase):
 def test_versions_are_counted_the_way_the_refresh_is_triggered(self):
  for old,new,want in (('1.9.0','2.0.0',(1,1,1)),('1.9.0','2.3.0',(4,4,1)),('1.4.0','1.7.2',(3,5,0)),('1.4.0','1.4.3',(0,3,0)),('2.0.0','1.0.0',(0,0,0)),('','1.0.0',(0,0,0)),('1.0.0','',(0,0,0))):
   self.assertEqual(tuple(rc.steps(old,new,t) for t in ('minor','patch','major')),want,(old,new))
 def test_a_trimmed_changelog_with_release_notes_or_an_archive_loses_nothing(self):
  noted=lambda v: v in ('1.2.0','1.3.0')
  self.assertEqual(rc.missing(BEFORE,BEFORE),[])
  self.assertEqual(rc.missing(BEFORE,CUT,'## 1.0.0 to 1.1.0\n\nThe start of it.',noted),[])
  got=rc.missing(BEFORE,CUT,'',noted); self.assertEqual(len(got),1); self.assertIn('1.0.0 to 1.1.0',got[0]); self.assertNotIn('1.2.0',got[0])
  self.assertIn('1.2.0',rc.missing(BEFORE,CUT,'1.0.0 and 1.1.0')[0])
  self.assertEqual(rc.missing(BEFORE.replace('\n','\r\n'),CUT,'1.0.0 1.1.0',noted),[])   # line endings are no loss
 def test_what_a_reader_needs_is_named_when_it_is_gone(self):
  for old,new,want in (('## Features\n','','Sections that are gone: features'),('app start --port 8080','app start','Commands or examples'),('![A picture](docs/hero.svg)','','docs/hero.svg'),
    ('See [search](docs/search.md).','','docs/search.md'),('**Search** | Search finds things.','**Find** | Finds.','Named in the README before and nowhere now: Search'),
    ('for my grandmother','for you','keep marks'),(' Mail help@example.com.','','help@example.com'),('first, then run the two commands below in the folder where you unpacked the app, and answer its questions','first','Sections a reader needs whole')):
   self.assertIn(old,BEFORE); got=rc.missing(BEFORE,BEFORE.replace(old,new)); self.assertTrue(any(want in x for x in got),(want,got))
 def test_a_guide_that_only_an_old_version_linked_is_named(self):   # 1.306.5: the first real condense dropped 24 of them
  a=BEFORE.replace('Boards were added.','Boards were added. See [cards](docs/cards.md#new), [boards](docs/boards.md), [notes](docs/releases/1.2.0.md) and [the site](https://example.com/x).'); noted=lambda v: v!='1.1.0'
  got=rc.missing(a,CUT,'1.0.0 to 1.1.0',noted); self.assertEqual(len(got),1,got); self.assertIn('nothing links now: docs/cards.md',got[0]); self.assertNotIn('boards.md',got[0])
  self.assertEqual(rc.missing(a,CUT.replace('A small app.','A small app. Further guides: [cards](docs/cards.md).'),'1.0.0 to 1.1.0',noted),[])
  self.assertEqual(rc.missing(a,CUT,'1.0.0 to 1.1.0: [cards](cards.md)',noted),[])
 def test_versions_as_headings_and_as_list_items(self):
  a='# App\n\n## Changelog\n\n### 1.2.0\n\nTwo.\n\n### 1.1.0\n\nOne.\n\n## License\n\nMIT\n'; b=a.replace('### 1.1.0\n\nOne.\n\n','')
  self.assertEqual(rc.read(a)['heads'],['app','changelog','license']); self.assertEqual(rc.read(a)['versions'],['1.2.0','1.1.0'])
  self.assertIn('1.1.0',rc.missing(a,b)[0]); self.assertEqual(rc.missing(a,b,noted=lambda v: True),[])
  c='# App\n\n## Changes\n\n- **1.2** two\n- **1.1** one\n'
  self.assertEqual(rc.read(c)['versions'],['1.2','1.1']); self.assertIn('1.1',rc.missing(c,c.replace('- **1.1** one\n',''))[0])
  self.assertEqual(rc.read('# App\n\n## 2.0.0 - 2026-01-01\n\nx\n\n## 1.0.0\n\ny\n')['heads'],['app'])   # versions as main headings are not sections
 def test_text_that_grew_into_a_wall_is_named(self):   # 1.312.4: the first condense left a bullet of 3,475 characters at the top
  many=', '.join(f'thing {i}' for i in range(140)); a=BEFORE.replace('A small app.','- **Around it:** '+many+'.\n\nA small app.')
  got=rc.swollen(a); self.assertEqual(len(got),1); self.assertIn('Around it: thing 0',got[0]); self.assertEqual(rc.swollen(BEFORE),[])
  self.assertIn('Boards',rc.swollen(BEFORE.replace('Boards hold cards.',many))[0])   # a table row
  wrapped=BEFORE.replace('A small app.',many.replace(', ',',\n')); self.assertEqual(len(rc.swollen(wrapped)),1)   # one paragraph over many lines
  for fine in (BEFORE.replace('A small app.','A small app.\n\n'+'\n'.join('- '+x for x in many.split(', '))),BEFORE.replace('for my grandmother',many),BEFORE.replace('answer its questions',many),BEFORE.replace('Search was added.',many),
    BEFORE.replace('app start --port 8080',many),BEFORE.replace('https://example.com/app','https://example.com/'+'a'*1200)): self.assertEqual(rc.swollen(fine),[])   # a list, kept text, install steps, the changelog, code, an address
 def test_a_refresh_that_adds_to_a_wall_is_named(self):
  many=', '.join(f'thing {i}' for i in range(140)); a=BEFORE.replace('A small app.','Around it there is '+many+'.')
  got=rc.grown(a,a.replace('thing 139','thing 139, a new thing')); self.assertEqual(len(got),1); self.assertIn('Around it there is',got[0])
  self.assertEqual(rc.grown(a,a),[]); self.assertEqual(rc.grown(a,BEFORE),[]); self.assertEqual(rc.grown(BEFORE,BEFORE.replace('A small app.','A small app for boards.')),[])
 def test_a_long_readme_is_read_quickly(self):
  t=BEFORE+'\n'.join(x*20000 for x in ('| **a** [x](y) `code` | ','[[','<img ','](','![','<summary>','x.x','# ','**','<','a@'))+'\n# '+' '*40000+'x'; at=time.time(); rc.missing(t,t); rc.swollen(t); rc.grown(t,t); self.assertLess(time.time()-at,5)

class ReadmeCondenseTests(unittest.TestCase):
 def setUp(self):
  self.p=store.create_project('Condense '+tag())['id']
  save(self.p,{'server.py':pyver('1.4.0'),'README.md':long(BEFORE)},'start'); self.addCleanup(clean)
 def on(self,**kw): return store.readme_refresh_set(self.p,dict(on=True,**kw))
 def rise(self,v): save(self.p,{'server.py':pyver(v)}); rr.readme_refresh_tick()
 def state(self): return store.readme_refresh_get(self.p)['condense']
 def test_the_refresh_after_enough_versions_condenses_and_the_count_starts_again(self):
  g=self.on(condense_after=3); self.assertEqual(g['settings']['condense_after'],3); self.assertEqual((g['condense']['versions'],g['condense']['due']),(0,False))
  self.rise('1.5.0'); t=tasks(self.p)[0]; self.assertEqual((t['title'],t['size']),('Refresh the README for 1.5.0','small')); self.assertNotIn('Condense the README',t['detail'])
  self.assertIn('layout, pictures and length',t['detail']); self.assertIn('never add it to a sentence, paragraph or list item that sums up',t['detail']); finish(t['id'],'README: refreshed'); rr.readme_refresh_tick(); self.assertEqual(self.state()['versions'],1)
  self.rise('1.7.0')   # two versions saved together
  t=tasks(self.p)[-1]; self.assertEqual((t['title'],t['size']),('Refresh and condense the README for 1.7.0','big'))
  for part in ('3 versions have passed','grown into a list of features','Nothing stays longer than 900','docs/readme-archive.md','newest 5 versions','docs/releases/{version}.md','readme:keep','README: refreshed','BEGIN COMMIT MESSAGE'): self.assertIn(part,t['detail'])
  r=runs(self.p)[0]; self.assertTrue(r['condense']); self.assertEqual(r['words'],'an agent refreshes and condenses it'); self.assertTrue(store.readme_refresh_get(self.p)['holds_push'])
  self.rise('1.8.0'); save(self.p,{'README.md':CUT})   # a version that comes while it is out counts for the next time
  finish(t['id'],'README: refreshed'); rr.readme_refresh_tick()
  c=self.state(); self.assertEqual((c['versions'],c['version'],c['due']),(1,'1.7.0',False))
  done=next(r for r in runs(self.p) if r['state']=='done' and r['condense']); self.assertGreater(done['size_from'],30000); self.assertEqual(done['size_to'],len(CUT.encode()))
  self.assertEqual(tasks(self.p)[-1]['title'],'Refresh the README for 1.8.0')
 def test_the_count_survives_a_cancelled_task_and_is_kept_with_the_project(self):
  self.on(condense_after=1); self.rise('1.5.0'); store.board_task_set(tasks(self.p)[0]['id'],status='cancelled'); rr.readme_refresh_tick()
  self.assertEqual(self.state()['versions'],1)
  with store.connect() as c: self.assertEqual(c.execute('SELECT since_condense FROM readme_refresh WHERE project=?',(self.p,)).fetchone()[0],1)
  self.rise('1.6.0'); self.assertIn('condense',tasks(self.p)[-1]['title'])   # still due, so the next refresh does it
 def test_a_project_refreshed_before_the_hub_counted_starts_from_its_oldest_run(self):
  self.on(condense_after=20); self.rise('1.5.0'); finish(tasks(self.p)[0]['id'],'README: refreshed'); rr.readme_refresh_tick()
  with store.connect() as c: c.execute('UPDATE readme_refresh SET since_condense=-1,seen_version=? WHERE project=?',('1.40.0',self.p))
  self.assertEqual((self.state()['versions'],self.state()['due']),(36,True))
  self.rise('1.41.0'); self.assertEqual(self.state()['versions'],37); self.assertIn('37 versions',tasks(self.p)[-1]['detail'])
 def test_a_short_readme_and_zero_are_left_alone(self):
  self.on(condense_after=1); save(self.p,{'README.md':BEFORE}); self.rise('1.5.0'); self.assertEqual(tasks(self.p)[-1]['title'],'Refresh the README for 1.5.0')
  self.assertEqual((self.state()['versions'],self.state()['due']),(1,False)); store.readme_refresh_release(self.p)
  save(self.p,{'README.md':long(BEFORE)}); self.assertTrue(self.state()['due']); self.on(condense_after=0); self.assertFalse(self.state()['due'])
  for bad in (-1,1001,True,'20',None,2.5):
   with self.assertRaisesRegex(ValueError,'condense_after'): self.on(condense_after=bad)
 def test_by_hand_whatever_the_count(self):
  self.on(condense_after=0); g=store.readme_refresh_now(self.p,condense=True); t=tasks(self.p)[-1]; self.assertEqual(t['title'],'Refresh and condense the README for 1.4.0')
  self.assertIn('as the owner asked',t['detail']); self.assertIn('nothing since then, so only condense it',t['detail']); self.assertTrue(g['runs'][0]['condense'])
  finish(t['id'],'README: refreshed'); rr.readme_refresh_tick(); self.assertEqual(self.state()['version'],'1.4.0')
  save(self.p,{'a.py':'x\n'}); store.readme_refresh_now(self.p,full=True,condense=True); t=tasks(self.p)[-1]; self.assertIn('Full README run',t['title']); self.assertIn('Condense the README too',t['detail'])
  q=store.create_project('No readme '+tag())['id']; save(q,{'server.py':pyver('1.0.0')},'start'); store.readme_refresh_set(q,dict(on=True))
  with self.assertRaisesRegex(ValueError,'no README to condense'): store.readme_refresh_now(q,condense=True)
 def test_the_longest_task_still_fits_the_board(self):
  self.on(condense_after=1,guidance='g'*rr.GUIDANCE_MAX,readmes=['docs/'+'r'*60+f'{i}.md' for i in range(9)]+['README.md']); self.rise('1.5.0'); t=tasks(self.p)[-1]; self.assertLess(len(t['detail']),8000)
  finish(t['id'],'x '*3000+'\nREADME: full run needed - '+'y '*200); rr.readme_refresh_tick(); t2=tasks(self.p)[-1]; self.assertIn('Full README run',t2['title']); self.assertLess(len(t2['detail']),8000)
  self.assertIn('keep it that short',t2['detail']); finish(t2['id'],'README: full run done'); rr.readme_refresh_tick(); self.assertEqual(self.state()['version'],'1.5.0')
  self.on(full_next=True); self.rise('1.6.0'); self.assertIn('Full README run',tasks(self.p)[-1]['title']); self.assertLess(len(tasks(self.p)[-1]['detail']),8000)
 def findings(self,after,archive=None,staged=False):
  t=tasks(self.p)[-1]; before=store.get_project(self.p,history=False)['manifest']; files={'README.md':after}
  if archive is not None: files[rc.ARCHIVE]=archive
  files['docs/releases/1.5.0.md']='Notes.\n'
  sha=lambda s: hashlib.sha256(s.encode()).hexdigest()
  if staged:
   ev=dict(touched=sorted(files),before={'README.md':before['README.md']},after={p:sha(x) for p,x in files.items()},staged=files,staged_files={**before,**{p:sha(x) for p,x in files.items()}})
  else:
   save(self.p,files); now=store.get_project(self.p,history=False)['manifest']
   ev=dict(touched=sorted(files),before={'README.md':before['README.md']},after={p:now[p] for p in files},full_after=now)
  with store.connect() as c: return rr._rr_requirements(c,dict(t,result='README: refreshed'),ev)
 def test_the_check_before_the_review(self):
  save(self.p,{'docs/releases/1.2.0.md':'Boards.\n'}); self.on(condense_after=1); self.rise('1.5.0')
  for staged in (True,False):
   got=self.findings(long(CUT),'1.0.0 to 1.1.0: the start of it.\n',staged=staged)
   self.assertEqual([(f['kind'],f['state']) for f in got],[('condense','verified')],(staged,got)); self.assertIn('KB before',got[0]['evidence'])
   if staged:
    got=self.findings(long(CUT.replace('docs/boards.md','')),staged=True); self.assertEqual({f['state'] for f in got},{'mismatch'}); said=' '.join(f['evidence'] for f in got)
    self.assertIn('docs/boards.md',said); self.assertIn('1.0.0 to 1.1.0',said)
 def test_a_wall_of_text_is_named_before_the_review(self):
  many=', '.join(f'thing {i}' for i in range(140)); wall=lambda t,x='': t.replace('A small app.','Around it there is '+many+x+'.')
  save(self.p,{'docs/releases/1.2.0.md':'Boards.\n','README.md':long(wall(BEFORE))}); self.on(condense_after=1); self.rise('1.5.0')
  got=self.findings(long(wall(CUT)),'1.0.0 to 1.1.0: the start of it.\n',staged=True); self.assertEqual([(f['state'],'wall of text' in f['claim']) for f in got],[('mismatch',True),('verified',False)])
  self.on(condense_after=0); store.board_task_set(tasks(self.p)[-1]['id'],status='cancelled'); rr.readme_refresh_tick(); self.rise('1.6.0'); self.assertEqual(tasks(self.p)[-1]['title'],'Refresh the README for 1.6.0')
  got=[f for f in self.findings(long(wall(BEFORE,', a new thing')),staged=True) if f['kind']=='readme']; self.assertEqual(len(got),1); self.assertIn('Added to text',got[0]['evidence'])
 def test_a_plain_refresh_is_not_compared_and_may_not_write_the_archive(self):
  self.on(condense_after=0); self.rise('1.5.0'); got=self.findings(CUT,'x\n',staged=True)
  self.assertEqual([f['kind'] for f in got],['paths']); self.assertIn(rc.ARCHIVE,got[0]['evidence'])

class ReadmeCondensePanelTests(unittest.TestCase):
 def test_the_panel_has_the_setting_and_the_button(self):
  root=os.path.dirname(store.__file__)
  with open(os.path.join(root,'static','js','readme-refresh.js'),encoding='utf-8') as f: js=f.read()
  for part in ('readme-condense-now','condense:true','readme-condense-after','condense_after:',rc.ARCHIVE,rc.KEEP,rc.KEEP_END): self.assertIn(part,js)
 @unittest.skipUnless(shutil.which('node'),'needs Node')
 def test_the_page(self):
  root=os.path.dirname(store.__file__); r=subprocess.run(['node',os.path.join(root,'portal_tests','readme_condense_test.js')],capture_output=True,text=True,timeout=60)
  self.assertEqual(r.returncode,0,r.stdout+r.stderr)
