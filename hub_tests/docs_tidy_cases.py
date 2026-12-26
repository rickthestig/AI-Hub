"""Docs that tidy themselves (hub 1.326.0, hubstore/docs_tidy.py, docs/tidy-docs.md): the merge setting "tidy" folds finished notes, finished work
sections, a history over its limit and old release pages into a line each, keeps what is open, and leaves the full text in a named revision."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import store
from hubstore import docs_tidy as td, project_state as ps
__all__=['DocsTidyTextTests','DocsTidyTests']
NOTE='''# Faster search - 2026-12-01 (Codex)

State: done.

Search reads an index now. It was slow on big projects.

## Checks
- 12 tests pass

## Risks
- The index grows with
  every file.
- none

## Not tried yet

1. A phone.
2. Ten thousand files:
   - on Windows

Next: ask the owner about the index size
- [ ] write the guide
- [x] read the code
```
- [ ] not this one
```
'''
def text(p,path,rev=None): return base64.b64decode(store.read_file(p,path,rev)['content_base64']).decode()
def man(p): return store.get_project(p,history=False)['manifest']
class DocsTidyTextTests(unittest.TestCase):
 def test_what_is_open_in_a_note(self):
  self.assertEqual(td.open_points(NOTE),['The index grows with every file.','A phone.','Ten thousand files: on Windows','ask the owner about the index size','write the guide'])
  self.assertEqual(td.open_points('# A\n\nOpen source tools are used.\n\nBlockers: none\n\n## Opening hours\n- nine\n\n## Next to the button\ntext: here\n')[:1],['text: here'])
  self.assertEqual(td.open_points('# A\nRisks:\n- one\n- two\n\nMore text.\n**Still open:** the colour\n\n## Done\n- three\n'),['one','two','the colour'])
 def test_a_line_says_what_and_where(self):
  self.assertEqual(td.line('2026-12-01','Faster search - 2026-12-01 (Codex)',NOTE,'docs/pending/s.md',7),'- 2026-12-01: **Faster search.** Search reads an index now. It was slow on big projects. (`docs/pending/s.md`, revision 7)')
  self.assertEqual([td._name(x) for x in ('Hub 1.2 (2026-12-01, Codex)','Fix - 2026-12-01 (me)','2026-12-01')],['Hub 1.2','Fix','2026-12-01']); self.assertTrue(ps.ENTRY_LINE.match(td.line('2026-12-01','T','# T\n'+'word '*500,'a.md',1))); self.assertLess(len(td.gist('# T\n'+'word '*500)),310)
 def test_history_entries_and_its_limit(self):
  long=lambda n: f'# Entry {n} - 2026-11-0{n}\n\nDid {n}.\n'+'more words\n'*300
  a='# H\n\n'+ps.HISTORY_MARK+'\n\n- 2026-12-02: **B.** b\n- 2026-12-01: **A.** a\n\n---\n\n'+'\n\n---\n\n'.join(long(n) for n in (3,2,1))
  got=ps._archive_entries(a); self.assertEqual([ps._entry_title(e,'h.md') for e in got],['B','A','Entry 3 - 2026-11-03','Entry 2 - 2026-11-02','Entry 1 - 2026-11-01'])
  self.assertEqual(td.shrink(a,20000,9,'h.md'),a); s=td.shrink(a,6000,9,'h.md'); self.assertLess(len(s),6000); self.assertIn('Did 3.\nmore',s); self.assertIn('- 2026-11-01: **Entry 1.** Did 1.',s); self.assertIn('(`h.md`, revision 9)',s); self.assertEqual(len(ps._archive_entries(s)),5)
  lines='# H\n\n'+ps.HISTORY_MARK+'\n\n'+'\n'.join(f'- 2026-12-01: **N{i}.** {"x"*80}' for i in range(200)); s=td.shrink(lines,8000,9,'h.md'); self.assertLess(len(s),8000); self.assertIn('**N0.**',s); self.assertTrue(s.endswith('- Older entries: read `h.md` at revision 9.\n'))
 def test_links_follow(self):
  t='[a](pending/x.md#part) [b](releases/1.0.0.md) [c](https://e.org/pending/x.md) [d](guide.md)'
  self.assertEqual(td.relink(t,'docs/guide2.md',{'docs/pending/x.md':'docs/history.md','docs/releases/1.0.0.md':'docs/releases/older.md'}),'[a](history.md) [b](releases/older.md) [c](https://e.org/pending/x.md) [d](guide.md)')
  self.assertEqual(td.relink('[r](docs/releases/1.0.0.md "x")','README.md',{'docs/releases/1.0.0.md':td.OLDER}),'[r](docs/releases/older.md "x")')
 def test_finished_sections(self):
  left,gone=td.done_sections('# W\n\n## A\nState: done\n\n## B\nState: building\n\n## C\n- **Status:** shipped in 1.2\n'); self.assertEqual([t for t,_ in gone],['A','C']); self.assertEqual(left,'# W\n\n## B\nState: building\n\n')
class DocsTidyTests(unittest.TestCase):
 def project(self,files,**s):
  p=store.create_project('Tidy '+tag())['id']; save(p,dict({'AI_CONTEXT.md':'# P\n\nSee [the note](docs/pending/a.md).\n\n'+ps.RECENT_OPEN+'\n'+ps.RECENT_CLOSE+'\n'},**files),'start')
  store.project_state_configure(p,merge='tidy',**s); return p
 def aged(self,p,days):
  with store.connect() as c: c.execute('UPDATE checkpoints SET created=created-? WHERE project=?',(days*86400,p))
 def test_pressed_it_folds_everything_and_loses_nothing(self):
  p=self.project({'docs/pending/a.md':NOTE,'docs/pending/empty.md':'\n','docs/in-progress.md':'# Work\n\n## Old\nState: done\n\nBuilt it.\n\nNext: try it on a Mac\n\n## New\nState: building\n','docs/open-items.md':'# Open\n\n- [x] settled\n  more of it\n- [ ] still here\n',
   **{f'docs/releases/1.{i}.0.md':f'# 1.{i}.0\n\nVersion {i} does it.\n' for i in range(5)}},releases_keep=2)
  r=store.project_notes_merge(p,by='web'); self.assertEqual((r['notes'],r['sections'],r['releases'],r['revision'],r['before']),(2,1,3,2,1)); m=man(p)
  self.assertEqual(sorted(f for f in m if f.startswith('docs/')),sorted(['docs/history.md','docs/in-progress.md','docs/open-items.md','docs/releases/1.3.0.md','docs/releases/1.4.0.md','docs/releases/older.md']))
  h=text(p,'docs/history.md'); self.assertIn('**Faster search.** Search reads an index now.',h); self.assertIn('**Old.** Built it.',h)
  o=text(p,'docs/open-items.md'); self.assertNotIn('settled',o); self.assertNotIn('more of it',o)
  for want in ('- [ ] still here','- [ ] A phone. (`docs/pending/a.md`, revision 1)','write the guide','try it on a Mac','(Old, `docs/in-progress.md`, revision 1)'): self.assertIn(want,o)
  self.assertEqual(text(p,'docs/in-progress.md'),'# Work\n\n## New\nState: building\n'); self.assertIn('- **1.2.0** Version 2 does it.\n- **1.1.0**',text(p,'docs/releases/older.md'))
  a=text(p,'AI_CONTEXT.md'); self.assertIn('[the note](docs/history.md)',a); self.assertIn('Faster search (in docs/history.md)',a)
  g=store.get_project(p); self.assertEqual(g['checkpoint']['device'],'AI Hub'); self.assertIn('The full text is in revision 1',g['checkpoint']['summary'])
  self.assertEqual(store.project_notes_merge(p),{'merged':[],'revision':None}); self.assertEqual(text(p,'docs/pending/a.md',1),NOTE)
  for i in range(3): save(p,{'x.py':f'{i}\n'},'work')
  store.checkpoints_prune(p,keep_last=1,dry_run=False); self.assertEqual(text(p,'docs/pending/a.md',1),NOTE)   # the named revision is never pruned
  store.restore_revision(p,1,man_rev(p),'bring back',paths=['docs/pending/a.md']); self.assertIn('docs/pending/a.md',man(p))
 def test_by_itself_only_what_is_finished_and_only_when_enough_waits(self):
  notes={f'docs/pending/n{i}.md':f'# Note {i}\n\nDid {i}.\n' for i in range(12)}; p=self.project(notes); now=time.time()
  self.assertNotIn(p,store.docs_tidy_tick(now+60))                                   # not quiet yet
  td._LOOKED.clear(); self.assertNotIn(p,store.docs_tidy_tick(now+3600)); self.assertIn('docs/pending/n1.md',man(p))   # notes of today stay
  self.aged(p,2); save(p,{'docs/pending/n0.md':'# Note 0\n\nStill at it.\n'},'work goes on'); td._LOOKED.clear(); self.assertIn(p,store.docs_tidy_tick(now+3600))
  self.assertEqual([f for f in man(p) if '/pending/' in f],['docs/pending/n0.md']); self.assertEqual(store.project_state(p)['latest']['summary'],'work goes on')
  with store.connect() as c: self.assertEqual(td.tidy(c,p,auto=True)['skipped'],'it was tidied within the last day')
  q=self.project({'docs/pending/one.md':'# One\n\nDid it.\n'}); self.aged(q,2); td._LOOKED.clear(); self.assertNotIn(q,store.docs_tidy_tick()); self.aged(q,6); td._LOOKED.clear(); self.assertIn(q,store.docs_tidy_tick())   # one that waited a week
  o=store.create_project('Off '+tag())['id']; save(o,notes,'start'); self.aged(o,9); td._LOOKED.clear(); self.assertNotIn(o,store.docs_tidy_tick())   # off as installed
 def test_it_waits_for_locks_and_saves_in_parts(self):
  notes={f'docs/pending/n{i}.md':f'# Note {i}\n\nDid {i}.\n' for i in range(12)}; p=self.project(notes); self.aged(p,2); save(p,{'x.py':'1\n'},'Big, part 1 of 2')
  with store.connect() as c: self.assertEqual(td.tidy(c,p,auto=True)['skipped'],'a save in several parts is under way')
  store.lock_files(p,[dict(path='docs/history.md')]); self.assertEqual(store.project_notes_merge(p)['skipped'],'someone holds a lock on docs/history.md'); self.assertEqual(len([f for f in man(p) if '/pending/' in f]),12)
 def test_a_save_that_makes_a_page_too_long_hears_it(self):
  p=self.project({}); r=save(p,{'AI_CONTEXT.md':'# P\n'+'x'*9000},'long'); self.assertIn('AI_CONTEXT.md is 9,004 bytes, over the 8,000',r['warnings'][0]); self.assertNotIn('warnings',save(p,{'AI_CONTEXT.md':'# P\n'+'x'*8500},'shorter'))
 def test_settings_and_preview(self):
  p=self.project({'docs/pending/a.md':NOTE})
  for bad in (dict(open_file='docs/history.md'),dict(work_file='x.py'),dict(archive_limit=10),dict(releases_keep=-1)):
   with self.assertRaises(ValueError): store.project_state_configure(p,**bad)
  s=store.project_state(p)['settings']; self.assertEqual((s['merge'],s['open_file'],s['releases_keep']),('tidy','docs/open-items.md',30))
  with store.connect() as c: g=td.docs_tidy_preview(c,p)
  self.assertEqual((g['notes'],g['open_items'],g['files_gone']),(1,5,1)); self.assertEqual(store.get_project(p,history=False)['revision'],1); self.assertIn('tidy themselves',store.project_context_tidy(p)['merge_words'])
def man_rev(p): return store.get_project(p,history=False)['revision']
