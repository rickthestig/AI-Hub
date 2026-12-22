"""The unattended recovery drill (hub 1.162.0; December 20 review, reliability item 5; hubstore/recovery_drill.py, docs/recovery-drill.md)."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import store
from hubstore import recovery_drill
from hubweb import operations
__all__=['RecoveryDrillTests']


class RecoveryDrillTests(unittest.TestCase):
 def test_the_drill_passes_every_step_in_a_folder_of_its_own(self):
  before=len(store.list_projects()) if hasattr(store,'list_projects') else None
  got=store.recovery_drill_run(120)
  self.assertTrue(got['ok'],got['steps'])
  self.assertEqual([s['step'] for s in got['steps']],list(recovery_drill.STEPS))
  steps={s['step']:s['detail'] for s in got['steps']}
  self.assertIn('cannot report or answer',steps['stale_refused']); self.assertIn('1 proposal landed',steps['one_result'])
  self.assertIn('1 sync task in all',steps['one_action']); self.assertIn('expired',steps['work_log'])
  if before is not None: self.assertEqual(len(store.list_projects()),before)   # this hub's own data is never touched
 def test_it_is_an_audited_admin_call_with_a_bounded_timeout(self):
  self.assertIs(operations.ADMIN['recovery_drill_run'],store.recovery_drill_run); self.assertNotIn('recovery_drill_run',operations.UNAUDITED)
  for bad in (5,601,True,'60'):
   with self.assertRaises(ValueError): store.recovery_drill_run(bad)
 def test_a_drill_that_cannot_finish_says_so(self):
  with unittest.mock.patch('subprocess.run',side_effect=__import__('subprocess').TimeoutExpired('python',10)):
   got=store.recovery_drill_run(10)
  self.assertFalse(got['ok']); self.assertEqual(got['steps'][0]['step'],'timeout')
