"""Side-by-side compare and the restore preview (hub 1.35.0)."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)

import shutil as _shutil

class RestorePreviewTests(unittest.TestCase):
 def test_preview_lists_what_a_restore_brings_back_takes_away_and_changes(self):
  # The portal's preview is diff_revisions(latest, older): what comes back, what goes, what changes back.
  p=store.create_project('Preview '+tag())['id']
  save(p,{'a.txt':'one\ntwo\n','b.txt':'bee','u.txt':'same'})
  rev=store.get_project(p,history=False)['revision']
  store.checkpoint(p,rev,'step',files={'a.txt':enc('one\nTWO\n'),'c.txt':enc('sea')},deleted=['b.txt'])
  latest=store.get_project(p,history=False)['revision']
  d=store.diff_revisions(p,latest,rev)
  self.assertEqual((d['added'],d['removed'],d['changed'],d['unchanged']),(['b.txt'],['c.txt'],['a.txt'],1))
  f=store.diff_revisions(p,latest,rev,path='a.txt')['file']
  self.assertIn('-TWO',f['diff']); self.assertIn('+two',f['diff'])
  r=store.restore_revision(p,rev,latest)
  after=store.diff_revisions(p,rev,r['revision'])
  self.assertEqual((after['added'],after['removed'],after['changed']),([],[],[]))  # the restore did exactly what the preview showed
 def test_portal_restore_goes_through_the_preview(self):
  actions=(ROOT/'static'/'js'/'actions.js').read_text(encoding='utf-8')
  start=actions.index("$('restore-revision').onclick"); handler=actions[start:actions.index('});',start)]
  self.assertIn('showDiff(current.revision,from,from)',handler)
  self.assertNotIn('confirm(',handler); self.assertNotIn("api('restore_revision'",handler)  # the restore itself waits for the dialog's button
  history=(ROOT/'static'/'js'/'history.js').read_text(encoding='utf-8')
  self.assertIn("$('diff-restore').onclick",history); self.assertIn("api('restore_revision'",history)
  self.assertIn("'aihub-diff-side'",history)  # the side-by-side choice is remembered
  for page in ('index.html',):   # /classic is made from it (hubweb/portal_look.classic_page)
   html=(ROOT/'static'/page).read_text(encoding='utf-8')
   self.assertIn('<button id="diff-restore" class="primary" type="button" hidden>Restore</button><button id="close-diff"',html,page)
  css=(ROOT/'static'/'style.css').read_text(encoding='utf-8')
  for rule in ('.sbs{','.sbs .sd{','.sbs .sa{','.sbs .sh{','.diff-flip{','.restore-note{'): self.assertIn(rule,css)
@unittest.skipUnless(_shutil.which('node'), 'node is not installed')
class SideBySideDiffTests(unittest.TestCase):
 def test_side_by_side_rows(self):
  import subprocess
  r=subprocess.run(['node',str(ROOT/'portal_tests'/'diff_view_test.js'),str(ROOT/'static'/'js'/'history.js')],capture_output=True,text=True,timeout=60)
  self.assertEqual(r.returncode,0,r.stdout+r.stderr)
