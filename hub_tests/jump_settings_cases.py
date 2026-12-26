"""Jump to finds settings first (hub 1.227.0; from the owner's look at the live portal on Dec 22, 2026). Typing "infra" listed seven skills
above the Infrastructure setting, and "dates" never offered Settings, General, Dates, times and money. Now pages, actions and settings
come before projects and skills, and Jump to offers every Settings tab and panel that Find a setting finds, by the same words, read from
the one place that keeps them (static/js/settings-page.js). The behaviour is a node test against a small page; the reads of the files
here run where node is missing too."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import shutil as _shutil, subprocess
__all__=['JumpSettingsFileTests','JumpSettingsPortalTests']


def _read(name): return (ROOT / name).read_text(encoding='utf-8')


class JumpSettingsFileTests(unittest.TestCase):
    def test_one_word_list_and_one_way_to_open_a_setting(self):
        page, palette = _read('static/js/settings-page.js'), _read('static/ui/command-palette.js')
        # Find a setting walks the tabs and panels through settingsFindEach; Jump to reads the same walk through settingsFindList.
        self.assertIn('settingsFindEach((key,title,panel,words,name)=>rows.push(', page)
        self.assertIn('settingsFindEach=function(match){', page)
        self.assertIn('function settingsFindList(){', page)
        self.assertIn('window.jumpToExtras.push(settingsJump);', page)
        self.assertLess(page.index('function settingsJump('), page.index('function openHubSettings('))
        # both open a setting with openHubSettings(tab, panel): the tab, the part of the tab, the fold, focus on the heading
        self.assertIn('openHubSettings(key,panel?.id);', page)
        self.assertIn('run:()=>openHubSettings(s.tab,s.panel||undefined)', page)
        # the search words are kept once, and not in Jump to
        self.assertEqual(page.count("'settings-display':'dates times clock"), 1)
        for word in ('12-hour', 'authentik', 'fingerprint'): self.assertNotIn(word, palette)
        # a tab that is not shown, a hidden panel and a panel inside a hidden part are skipped by the walk itself
        walk = page[page.index('settingsFindEach=function(match){'):page.index('search.oninput=update;')]
        self.assertIn("if($('settings-tabs-'+key).hidden)continue;", walk)
        self.assertIn('if(panel.hidden||(ancestor&&ancestor!==pane&&pane.contains(ancestor)))continue;', walk)

    def test_the_order_is_written_down_where_it_is_decided(self):
        palette = _read('static/ui/command-palette.js')
        self.assertIn("const ORDER = {'Go to': 0, 'Actions': 1, 'Projects': 2, 'Skills': 3};", palette)
        self.assertIn('function rank(a, q, loose) {', palette)
        self.assertIn('SETTINGS_MAX = 8', palette)
        self.assertIn('named.concat(found)', palette)   # what the search inside the hub finds still follows the names
        self.assertIn('lines = null;', palette)          # the list is read again each time Jump to opens
        self.assertIn('Jump to a page, setting, project or skill', palette)
        self.assertIn('Since hub 1.227.0', _read('static/ui/README.md'))
        self.assertIn('go to a page, a setting, a project or a skill', _read('static/js/shortcuts.js'))


@unittest.skipUnless(_shutil.which('node'), 'node is not installed')
class JumpSettingsPortalTests(unittest.TestCase):
    def _node(self, name):
        test = ROOT / 'portal_tests' / name
        if not test.exists(): self.skipTest('portal_tests/' + name + ' is not in this copy')
        r = subprocess.run(['node', str(test)], capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_settings_before_skills_by_the_same_words_and_opened_the_same_way(self):
        """portal_tests/jump_settings_test.js: "infra" and "dates", the rule for projects and skills, a narrower admin, a one-person hub's
        folded panels, and the same openHubSettings call as Find a setting."""
        self._node('jump_settings_test.js')

    def test_the_neighbours_still_pass(self):
        self._node('shortcuts_test.js')        # Jump to in the Classic look, with a setting above a skill
        self._node('frontend_fixes_test.js')   # a narrower admin, whatever is typed
        self._node('hub_views_test.js')        # the one-person fold and its lines in Jump to
        self._node('settings_intents_test.js') # Find a setting's suggestions sit on the same search box
        self._node('private_names_test.js')
