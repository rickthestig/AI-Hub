"""Getting around the portal and staying in it (hub 1.231.0, portal only): Back and Forward move inside the hub; a sign-in that ended leaves
one banner instead of a window on every timer, and the four separate pages sign in without losing what was typed; a slow save never pulls
you back to its page; a read that never answers is given up; a panel that cannot be read says so with a Retry; a button pressed twice runs
once. The node tests do the work; the plain reads run where node is missing too."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import re, shutil as _shutil, subprocess
__all__=['PortalNavTests','PortalNavPageTests']


def _node(case, name, *args):
    r = subprocess.run(['node', str(ROOT / 'portal_tests' / name), *map(str, args)], capture_output=True, text=True, timeout=180)
    case.assertEqual(r.returncode, 0, r.stdout + r.stderr); return r.stdout


@unittest.skipUnless(_shutil.which('node'), 'node is not installed')
class PortalNavTests(unittest.TestCase):
    def test_back_and_forward_inside_the_hub(self):
        """portal_tests/route_test.js: an entry per page, project, task, decision; tabs on the same entry; two quick steps; pop-ups with
        typed text stay; the scroll comes back; an Allow link's token is in no entry. The callers of the address still work."""
        self.assertIn('route.js: ok', _node(self, 'route_test.js', ROOT / 'static' / 'js' / 'route.js'))
        for name in ('copy_link_test.js', 'glossary_help_test.js', 'whats_new_test.js', 'part_folds_test.js'): _node(self, name)

    def test_a_sign_in_that_ended(self):
        """portal_tests/signed_out_test.js: one banner, timers pause, a press opens the window, typed text stays, the separate pages too."""
        self.assertIn('ok: a sign-in that ended', _node(self, 'signed_out_test.js'))
        for name in ('offline_banner_test.js', 'frontend_fixes_test.js'): _node(self, name)

    def test_loading_reading_and_pressing(self):
        """portal_tests/portal_nav_test.js: a slow save stays put, timed reads end after 20 s, silent panels speak, one press at a time."""
        self.assertIn('ok: a slow save stays where you are', _node(self, 'portal_nav_test.js'))
        _node(self, 'private_names_test.js')
        for f in ('base', 'reauth', 'route', 'offline-banner', 'helpers', 'me', 'prefs-sync'):
            r = subprocess.run(['node', '--check', str(ROOT / 'static' / 'js' / (f + '.js'))], capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr)


class PortalNavPageTests(unittest.TestCase):
    def read(self, path): return (ROOT / 'static' / path).read_text(encoding='utf-8')

    def test_every_page_loads_the_sign_in_script_before_its_own(self):
        for page, own in (('index.html', 'static/js/base.js'), ('me.html', 'static/js/me.js'), ('alerts.html', 'alerts.js'), ('clashes.html', 'clashes.js'),
                          ('setup-guide.html', 'setup-guide.js'), ('login-setup.html', 'login-setup.js')):
            with self.subTest(page=page):
                html = self.read(page); self.assertEqual(html.count('js/reauth.js"'), 1)
                self.assertLess(html.index('js/reauth.js"'), html.index('src="' + own + '"'))

    def test_only_reads_are_ever_cut_off(self):
        """Every operation base.js gives a time limit is one the hub counts as a read: an unaudited portal read or in access.READ_OPS."""
        from hubstore import access
        from hubweb import operations
        names = re.search(r"API_TIMED=new Set\(\[(.*?)\]\)", self.read('js/base.js'), re.S).group(1)
        ops = re.findall(r"'(\w+)'", names); self.assertGreater(len(ops), 10)
        for op in ops: self.assertTrue(op in access.READ_OPS or op in operations.UNAUDITED, op)

    def test_the_separate_pages_never_leave_to_sign_in(self):
        for f in ('alerts.js', 'clashes.js', 'setup-guide.js', 'login-setup.js'):
            self.assertNotIn('location.assign(signinUrl', self.read(f)); self.assertIn('sessionEnded(signinUrl(false))', self.read(f))
