"""Fixes from a look at the live portal in a real browser (hub 1.227.0): the Dates, times and money form in even rows, buttons that read as
buttons, the Add a provider button away while its form is open, and a Copy button beside each computer's id. Portal only: nothing on the
hub changed. The node tests do the work (portal_tests/browser_look_fixes_test.js, and the parts added to display_choices_test.js and
worker_providers_test.js); the plain reads below run where node is missing too."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import os, shutil as _shutil, subprocess, unittest
from pathlib import Path
__all__=['BrowserLookFixesPortalTests','BrowserLookFixesStyleTests']
ROOT=Path(__file__).resolve().parents[1]


def _node(case, name, env=None):
    r = subprocess.run(['node', str(ROOT / 'portal_tests' / name)], capture_output=True, text=True, timeout=180, env=dict(os.environ, **(env or {})))
    case.assertEqual(r.returncode, 0, r.stdout + r.stderr); return r.stdout


@unittest.skipUnless(_shutil.which('node'), 'node is not installed')
class BrowserLookFixesPortalTests(unittest.TestCase):
    def test_a_copy_button_per_computer_id_and_buttons_that_read_as_buttons(self):
        """portal_tests/browser_look_fixes_test.js: Copy beside each computer's id, named for its computer, there after every redraw; the
        Home, project heading and project Settings buttons that were borderless text are ordinary outlined buttons."""
        self.assertIn('browser look fixes: ok', _node(self, 'browser_look_fixes_test.js'))
        _node(self, 'private_names_test.js')   # connections.js reaches copyButton and countNoun, both shared names

    def test_the_dates_form_stands_in_even_rows(self):
        """portal_tests/display_choices_test.js, section 11: three rows of two, the tick box under the time zone, equal widths."""
        self.assertRegex(_node(self, 'display_choices_test.js', dict(TZ='UTC')), r'Display choices: \d{3,} checks passed')

    def test_add_a_provider_is_away_while_a_form_is_open(self):
        """portal_tests/worker_providers_test.js: hidden while the Add, Rename or Remove form is open, back with the focus afterwards."""
        self.assertIn('worker providers: ok', _node(self, 'worker_providers_test.js'))

    def test_the_tests_that_read_the_changed_scripts_still_pass(self):
        for name in ('project_rename_test.js', 'copy_link_test.js', 'ask_test.js', 'frontend_fixes_test.js', 'home_calm_test.js', 'hub_views_test.js'):
            _node(self, name)


class BrowserLookFixesStyleTests(unittest.TestCase):
    def read(self, name): return (ROOT / 'static' / name).read_text(encoding='utf-8')

    def test_the_dates_form_is_two_equal_columns_and_one_on_a_phone(self):
        css = self.read('style.css'); at = css.index('/* ---- Dates, times and money (hub 1.217.0) ---- */'); block = css[at:css.index('/* ---- ', at + 10)]
        self.assertIn('.display-row{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,17rem),1fr))', block)
        self.assertNotIn('display-wide', block); self.assertNotIn('22rem', block)   # no choice alone in a row, no narrower drop-down
        js = self.read('js/display-settings.js')
        self.assertIn("row('Clock and lists',clockC.box,listsC.box),row('Time zone and week',zoneCol,weekC.box),row('Money',usdC.box,curC.box)", js)
        self.assertIn("displaySettingsEl('button','Use the defaults','sm')", js)

    def test_the_buttons_are_outlined_and_the_shared_classes_are_as_they_were(self):
        css = self.read('style.css'); index = self.read('index.html')
        self.assertIn('.ghost{background:transparent;border-color:transparent;color:var(--text-2)}', css)   # not restyled: other buttons use it
        self.assertIn('<button id="home-task" type="button" hidden>New task</button>', index)
        self.assertIn('<button class="ghost sm" id="home-refresh" type="button">Refresh</button>', index)
        self.assertIn("el('button','File explorer','chip')", self.read('js/file-explorer.js'))
        self.assertIn("prButton('project-edit','sm')", self.read('js/project-rename.js'))
        self.assertNotIn("'sm ghost'", self.read('js/project-templates.js'))

    def test_the_provider_form_and_the_computer_id(self):
        providers = self.read('js/worker-providers.js')
        self.assertIn('if(add)add.hidden=true;', providers); self.assertIn('if(add)add.hidden=false;', providers)
        self.assertEqual(providers.count('workerProviderShow(box,form);'), 2)   # the add, change and rename form, and the remove form
        conn = self.read('js/connections.js')
        self.assertIn("copyButton(()=>pc.id,'computer id of '+pc.name)", conn); self.assertIn("typeof copyButton==='function'", conn)
        self.assertIn('.computer-head{flex-wrap:wrap;row-gap:2px}', self.read('style.css'))
