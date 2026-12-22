"""Client aihub-1.77.0 (hub 1.152.0): a Docker worker's patch is checked against the revision it started from before it goes to the hub, and a
file whose edit does not fit is taken from the worker's copy of the project. Before, the hub refused such a patch ("Hunk 1 (@@ -40) does not
match the current file", "not in this revision; add it with content") after the whole run, and the board sent the task round again to fail the
same way (Jobsite, Dec 16 and 17)."""
import hashlib
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from aihubclient import hub_patch, project_worker as pw, worker_patch_fit as fit  # noqa: E402

APP = 'def results():\n    return []\n\n\ndef detail(job):\n    return job\n'


def sha(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode()).hexdigest()


class _FakeHub:
    def __init__(self, originals):
        self.originals = originals
        self.fetched = []

    def sha256_file(self, path):
        return sha(Path(path).read_bytes())

    def fetch_file(self, project, name, digest, revision, dest, opts):
        self.fetched.append((project, name, revision))
        Path(dest).write_text(self.originals[name], encoding='utf-8', newline='')


class FitTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.copy = Path(tmp.name) / 'src'
        (self.copy / 'app').mkdir(parents=True)
        self.originals = {'app/views.py': APP, 'README.md': 'Jobsite\n'}
        for name, text in self.originals.items():
            (self.copy / name).write_text(text, encoding='utf-8')
        self.files = {n: sha(t) for n, t in self.originals.items()}
        self.hub = _FakeHub(self.originals)

    def run_fit(self, patch_text):
        return fit.fit(self.hub, 'jobsite', 28, self.files, self.copy, patch_text)

    def test_a_patch_that_fits_is_kept_as_it_is(self):
        good = ('diff --git a/app/views.py b/app/views.py\n--- a/app/views.py\n+++ b/app/views.py\n@@ -1,2 +1,2 @@\n def results():\n'
                '-    return []\n+    return [1]\n'
                'diff --git a/tests/test_views.py b/tests/test_views.py\nnew file mode 100644\n--- /dev/null\n+++ b/tests/test_views.py\n'
                '@@ -0,0 +1 @@\n+import app\n')
        out, note = self.run_fit(good)
        self.assertEqual(out, good)
        self.assertEqual(note, '')
        self.assertEqual(self.hub.fetched, [('jobsite', 'app/views.py', 28)])

    def test_a_hunk_that_does_not_match_is_taken_from_the_copy(self):
        # the worker diffed against its own commit: the - line is not in revision 28
        bad = ('--- a/app/views.py\n+++ b/app/views.py\n@@ -5,2 +5,2 @@\n def detail(job):\n-    return job.summary\n'
               '+    return job.detail\n'
               '--- a/README.md\n+++ b/README.md\n@@ -1 +1,2 @@\n Jobsite\n+Job results page\n')
        (self.copy / 'app/views.py').write_text(APP.replace('return job\n', 'return job.detail\n'), encoding='utf-8')
        (self.copy / 'README.md').write_text('Jobsite\nJob results page\n', encoding='utf-8')
        (self.copy / 'scratch.txt').write_text('notes the worker kept\n', encoding='utf-8')
        out, note = self.run_fit(bad)
        edits = {e['path']: e for e in hub_patch.split(out)}
        self.assertEqual(sorted(edits), ['README.md', 'app/views.py'])   # scratch.txt is not in the patch, so it stays out
        self.assertIn('-    return job\n+    return job.detail', edits['app/views.py']['diff'])
        self.assertIn('+Job results page', edits['README.md']['diff'])   # the file that fit keeps the worker's own edit
        self.assertIsNone(fit.applies(APP, edits['app/views.py']['diff']))
        self.assertIn('did not fit revision 28', note)
        self.assertIn('app/views.py (hunk 1 (@@ -5) does not match)', note)
        self.assertNotIn('README.md', note)

    def test_a_diff_to_a_file_the_revision_lacks_becomes_a_new_file(self):
        bad = ('diff --git a/tests/test_job_detail.py b/tests/test_job_detail.py\n--- a/tests/test_job_detail.py\n'
               '+++ b/tests/test_job_detail.py\n@@ -1,1 +1,2 @@\n import app\n+assert app\n')
        (self.copy / 'tests').mkdir()
        (self.copy / 'tests/test_job_detail.py').write_text('import app\nassert app\n', encoding='utf-8')
        out, note = self.run_fit(bad)
        self.assertEqual(hub_patch.split(out), [{'path': 'tests/test_job_detail.py', 'content': 'import app\nassert app\n'}])
        self.assertIn('revision 28 does not have it', note)

    def test_a_file_that_fits_neither_way_stops_with_a_clear_error(self):
        bad = '--- a/app/views.py\n+++ b/app/views.py\n@@ -5,2 +5,2 @@\n def detail(job):\n-    return job.summary\n+    return job.x\n'
        with self.assertRaisesRegex(RuntimeError, r"does not fit revision 28.*app/views.py \(hunk 1 \(@@ -5\) does not match; the worker's "
                                                  r"copy has it unchanged\)\. Nothing was staged"):
            self.run_fit(bad)
        missing = '--- a/gone.py\n+++ /dev/null\n@@ -1 +0,0 @@\n-x\n'
        with self.assertRaisesRegex(RuntimeError, r"gone.py \(the patch removes it, but revision 28 does not have it; the worker's copy does "
                                                  r"not have it either\)"):
            self.run_fit(missing)

    def test_a_patch_that_cannot_be_read_falls_back_to_the_whole_copy(self):
        (self.copy / 'README.md').write_text('Jobsite\nmore\n', encoding='utf-8')
        out, note = self.run_fit('--- a/README.md\n+++ b/README.md\n@@ -1,3 +1,4 @@\n Jobsite\n')   # cut short
        self.assertEqual([e['path'] for e in hub_patch.split(out)], ['README.md'])
        self.assertIn('could not be read', note)
        (self.copy / 'README.md').write_text('Jobsite\n', encoding='utf-8')
        with self.assertRaisesRegex(RuntimeError, 'cannot be read .* no changes'):
            self.run_fit('--- a/README.md\n+++ b/README.md\n@@ -1,3 +1,4 @@\n Jobsite\n')

    def test_the_fit_rules_match_the_hubs(self):
        # a hunk a few lines off, or with trailing spaces changed, still fits, as on the hub (hubstore/textpatch.apply_diff)
        text = 'a\nb\nc\nd  \ne\n'
        self.assertIsNone(fit.applies(text, '@@ -1,2 +1,2 @@\n c\n-d\n+D\n'))
        self.assertIsNone(fit.applies(text.replace('\n', '\r\n'), '@@ -3,1 +3,1 @@\n-c\n+C\n'))
        self.assertEqual(fit.applies(text, '@@ -1 +1 @@\n-z\n+y\n'), 'hunk 1 (@@ -1) does not match')
        self.assertEqual(fit.applies(text, 'no hunks'), 'no @@ hunks')
        hub_root = Path(__file__).resolve().parents[2]
        if (hub_root / 'hubstore' / 'textpatch.py').is_file():   # beside the hub's own code: the same answers
            sys.path.insert(0, str(hub_root))
            try:
                from hubstore import textpatch
            finally:
                sys.path.remove(str(hub_root))
            cases = [(APP, '@@ -5,2 +5,2 @@\n def detail(job):\n-    return job\n+    return 1\n'),
                     (APP, '@@ -9,2 +9,2 @@\n def detail(job):\n-    return job\n+    return 1\n'),
                     (APP, '@@ -5,2 +5,2 @@\n def detail(job):\n-    return job.summary\n+    return 1\n'),
                     (text, '@@ -1,2 +1,2 @@\n c\n-d\n+D\n'), (text, '@@ -2 +2,2 @@\n b\n+x\n@@ -1 +1 @@\n-a\n+A\n')]
            for body, diff in cases:
                with self.subTest(diff=diff):
                    try:
                        textpatch.apply_diff(body, diff)
                        hub_ok = True
                    except textpatch.PatchError:
                        hub_ok = False
                    self.assertEqual(fit.applies(body, diff) is None, hub_ok)


class ResultTests(unittest.TestCase):
    """_result checks the worker's patch before it is kept and staged."""

    def test_result_takes_a_misfit_from_the_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            out = folder / 'out'
            out.mkdir()
            src = folder / 'src'
            src.mkdir()
            (src / 'a.py').write_text('x = 2\n', encoding='utf-8')
            (out / 'hub-changes.patch').write_text('--- a/a.py\n+++ b/a.py\n@@ -1 +1 @@\n-x = 9\n+x = 2\n', encoding='utf-8')
            (out / 'report.txt').write_text('tests passed', encoding='utf-8')
            hub = _FakeHub({'a.py': 'x = 1\n'})
            hub.secrets_in = lambda text: set()
            w = types.SimpleNamespace(hub=hub, out=out, session='s3ss10n', folder=folder, review=None, model='m', key_values=[],
                                      task={'id': 't1', 'project': 'p'},
                                      runtime={'revision': 28, 'files': {'a.py': sha('x = 1\n')}, 'folder': 'src'})
            with patch.object(pw.task_live, 'current', return_value=None), patch('aihubclient.worker_shots.keep'):
                result, kept, revision = pw._result(w, 'done', False, [])
            self.assertEqual(revision, 28)
            self.assertEqual(hub_patch.split(kept), [{'path': 'a.py', 'diff': '--- a/a.py\n+++ b/a.py\n@@ -1 +1 @@\n-x = 1\n+x = 2\n'}])
            self.assertIn('taken from its copy of the project', result)
            self.assertEqual((folder / 'hub-changes.patch').read_text(encoding='utf-8'), kept)

    def test_a_review_run_is_not_checked(self):
        hub = MagicMock()
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / 'out').mkdir()
            (folder / 'out' / 'report.txt').write_text('looks fine', encoding='utf-8')
            hub.secrets_in = lambda text: set()
            w = types.SimpleNamespace(hub=hub, out=folder / 'out', session='s3ss10n', folder=folder, review=(28, 'diff'), model='m',
                                      key_values=[], task={'id': 't1', 'project': 'p'},
                                      runtime={'revision': 28, 'files': {'a.py': 'h'}, 'folder': 'src'})
            result, kept, _ = pw._result(w, 'APPROVE', False, [])
        self.assertEqual(kept, '')
        hub.fetch_file.assert_not_called()


if __name__ == '__main__':
    unittest.main()
