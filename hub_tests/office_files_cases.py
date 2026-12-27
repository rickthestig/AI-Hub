"""Word, Excel and PowerPoint files in the file preview (hub 1.334.0; static/js/office-read.js, static/js/office-files.js, docs/office-files.md). The browser
reads the file, so the checks are in portal_tests/office_files_test.js: what is shown, and what a harmful or broken file cannot do. Here: that it runs, that
the scripts are on the page in their order, and that they hold nothing that could run or fetch what a file says."""
import re, shutil, subprocess, unittest
from pathlib import Path
__all__=['OfficeFilesTests']
ROOT=Path(__file__).resolve().parents[1]
class OfficeFilesTests(unittest.TestCase):
 def test_nothing_in_them_runs_or_fetches(self):
  page=(ROOT/'static/index.html').read_text('utf-8'); self.assertLess(page.index('js/office-read.js'),page.index('js/office-files.js'))
  for f in ('office-read.js','office-files.js'):
   s=(ROOT/'static/js'/f).read_text('utf-8')
   for word in ('innerHTML','insertAdjacentHTML','eval(','Function(','fetch(','XMLHttpRequest','iframe','createObjectURL','DOMParser','import('): self.assertNotIn(word,s,f)
   self.assertEqual(set(re.findall(r"api\('(\w+)'",s)),{'read_file'} if f=='office-files.js' else set())
  self.assertTrue((ROOT/'docs/office-files.md').is_file())
 @unittest.skipUnless(shutil.which('node'),'needs node')
 def test_real_broken_and_harmful_files(self):
  r=subprocess.run(['node',str(ROOT/'portal_tests'/'office_files_test.js')],capture_output=True,text=True,timeout=120); self.assertEqual(r.returncode,0,r.stderr[-3500:]+r.stdout[-300:]); self.assertIn('office files: ok',r.stdout)
