"""The updater that ships in the package (update.py and updater/; release/template in the hub's source, the package root in a download): its own
suite checks GitHub releases and pushed branches, keeping this install's changes through an update, snapshots, rollback and the bridge to the
hub (hubstore/updates.py), with a fake GitHub and a fake Docker. Run here so the deploy check covers it."""
from hub_tests.fixtures import *  # noqa: F401,F403
import subprocess
__all__=['UpdaterSuiteTests']

def updater_root():
 for root in (ROOT/'release'/'template',ROOT):
  if (root/'updater'/'tests').is_dir(): return root
 return None

class UpdaterSuiteTests(unittest.TestCase):
 def test_the_updater_suite_passes(self):
  root=updater_root()
  if root is None: self.skipTest('this copy carries no updater')
  # the updater is standard library only and ships on its own: run it without the hub tests' path and settings, and with no input
  env={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','AI_DATA','AIHUB_CONFIG','WEB_TOKEN_FILE','PUBLIC_ORIGIN','AI_SETUP_CODE_FILE','AI_BACKGROUND')}
  r=subprocess.run([sys.executable,'-B','-m','unittest','discover','-s','updater/tests','-t','.'],cwd=root,env=env,stdin=subprocess.DEVNULL,
                   capture_output=True,text=True,timeout=300)
  self.assertEqual(r.returncode,0,r.stdout[-3000:]+r.stderr[-3000:])
  self.assertRegex(r.stderr,r'Ran [1-9]\d* tests')
