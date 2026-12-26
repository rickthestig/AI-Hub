"""Five small portal features (hub 1.220.0 to 1.224.0): the shortcut sheet and Jump to everywhere, the offline banner, the count in the
tab and recent messages, copy buttons and a link to this view, and What's new after an update. The portal parts are node tests against
a small page (portal_tests/smalls_env.js); the server part is the release notes read (hubstore/release_notes.py)."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import shutil as _shutil, subprocess
__all__=['SmallsPortalTests','SmallsStyleTests','ReleaseNotesTests']
SMALLS_SCRIPTS=('shortcuts.js','offline-banner.js','waiting-count.js','recent-messages.js','copy.js','view-link.js','whats-new.js')   # in the order static/index.html loads them, after polish.js


def _node(case, name):
    test = ROOT / 'portal_tests' / name
    if not test.exists(): case.skipTest('portal_tests/' + name + ' is not in this copy')
    r = subprocess.run(['node', str(test)], capture_output=True, text=True, timeout=120)
    case.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class SmallsStyleTests(unittest.TestCase):
    """Two things only a real browser showed (Dec 22, 2026, the first signed-in look at hub 1.226.0). Plain reads of the stylesheet, so they
    run where node is missing too."""
    def test_shortcut_sheet_scrolls_in_one_place_and_plugin_switches_stand_apart(self):
        css = (ROOT / 'static' / 'style.css').read_text(encoding='utf-8')
        # The sheet's tables carry screen-reader-only headings (position:absolute). The list they are in has to be their box, or they
        # hang off the pop-up itself and give it a second scroll bar beside the list's own.
        self.assertIn('.shortcuts-dialog .dialog-body{position:relative}', css)
        # Settings, Plugins: three tick boxes in a row with nothing between them.
        self.assertIn('#plugins-hub-body>label.inline{display:flex;margin:0 0 var(--s2)}', css)

    def test_what_the_test_drive_found_around_home(self):
        """Hub 1.307.0: rows of Approvals on Home start at one place (a grid on a button takes justify-content:center from the button), its title is
        no capitals, a pop-up with a search box keeps its height, Newest skills waits while the list is filtered, one gap between closed cards."""
        css, menu = ((ROOT / 'static' / n).read_text(encoding='utf-8') for n in ('style.css', 'settings-menu.css'))
        line = lambda start: next(x for x in css.split('\n') if x.startswith(start))
        self.assertIn('justify-content:start', line('.approvals-widget-open{'))
        self.assertNotIn('uppercase', line('.approvals-widget h2{'))
        self.assertRegex(css, r'\.widgets-dialog:has\(\.widget-picks\),\.help-dialog\{height:')
        self.assertIn('#skills-view.is-filtered #newest-skills{display:none}', css)
        self.assertIn('.settings-slot>.panel:is(.part-fold,.settings-fold).is-closed{margin-top:var(--s2)}', menu)
        self.assertIn('#settings-view .panel>h2{font-size:var(--fs-md)', menu)


    def test_what_the_second_test_drive_found_in_settings(self):
        """Hub 1.312.6: one gap after a closed panel in a place of its own, the two panels of Checks at one height, buttons no taller than buttons beside a number
        field, tick boxes on lines of their own, number boxes of a row on one line, and a texture that repeats downwards in its small sample."""
        css, menu, pal = ((ROOT / 'static' / n).read_text(encoding='utf-8') for n in ('style.css', 'settings-menu.css', 'palettes.css'))
        self.assertIn('.settings-slot:has(>.panel.is-closed:last-child)+.panel{margin-top:var(--s2)}', menu)
        self.assertIn(':not(.columns,.checks-cols)>.panel+.panel{margin-top:var(--s5)}', css)
        self.assertIn('.meaning-sets{align-items:end}', css); self.assertIn('.market-ticks{display:grid', css)
        self.assertRegex(css, r'\n\.board-settings-grid\{[^}]*align-items:end\}')
        for l in pal.splitlines():   # a sample shows its mask from 110 px down: one as high as the sample has to repeat
            if '.tex-swatch.tex-' in l and '--tx-size' in l and '100%;' in l.split('--tx-size:')[1]: self.assertTrue(l.endswith('--tx-repeat:repeat}'), l[:60])
        self.assertIn("f'{p}px 100%','repeat')", (ROOT / 'portal_tests' / 'palette_contrast.py').read_text(encoding='utf-8'))

    def test_a_line_of_code_is_one_line_and_only_what_goes_is_struck_through(self):
        """Hub 1.307.0, seen in a browser on Dec 26: a file opened at a line was a grid of its coloured words; every found place was struck through, those without a
        tick too; a line under the search results stood in their grid."""
        css = (ROOT / 'static' / 'style.css').read_text(encoding='utf-8')
        rules = [l for l in css.splitlines() if l.startswith('.fd-code .ww-line')]
        self.assertEqual(len(rules), 2); self.assertNotIn('grid', rules[0]); self.assertNotIn('flex', rules[0])
        self.assertIn('position:relative', rules[0]); self.assertIn('padding-left:4.6em', rules[0]); self.assertIn('position:absolute', rules[1])
        self.assertIn('.fd-replacing .fd-was mark:not(.fd-stays){text-decoration:line-through}', css); self.assertNotIn('.fd-was mark{text-decoration', css)
        self.assertIn('#search-results>:is(.results-note,.empty,.similar-head,.search-ask){grid-column:1/-1}', css)


@unittest.skipUnless(_shutil.which('node'), 'node is not installed')
class SmallsPortalTests(unittest.TestCase):
    def test_shortcut_sheet_goto_keys_and_jump_to_in_both_looks(self):
        """Hub 1.220.0 (portal_tests/shortcuts_test.js): the sheet on "?", g then a key, Ctrl or Cmd and Enter, Jump to in the Classic look."""
        _node(self, 'shortcuts_test.js')
        _node(self, 'private_names_test.js')   # the new scripts call nothing that a wrapped script keeps to itself
        _node(self, 'frontend_fixes_test.js')  # Jump to still hides what a narrower admin cannot open
        _node(self, 'word_match_test.js')      # hub 1.307.0: what a person types, and what must come first
        _node(self, 'around_test.js')          # hub 1.307.0: Review, the Work Log, what waits, skill files, figures, words
        _node(self, 'test_drive_settings_test.js')   # hub 1.312.6: stored days, encryption's own line, deploy targets, colours

    def test_what_the_test_drive_found_in_projects_and_files(self):
        """Hub 1.307.0 (portal_tests/files_found_test.js)."""
        _node(self, 'files_found_test.js')

    def test_offline_banner(self):
        """Hub 1.221.0 (portal_tests/offline_banner_test.js): one banner, gentle retries, a clean recovery, real errors kept."""
        _node(self, 'offline_banner_test.js')
        _node(self, 'pending_outcomes_test.js')   # lost answers still work under the banner's wrapper
        _node(self, 'offline_reconcile_test.js')

    def test_count_in_the_tab_and_recent_messages(self):
        """Hub 1.222.0 (portal_tests/waiting_count_test.js): the title counts what waits; the bell keeps the last messages, never a secret."""
        _node(self, 'waiting_count_test.js')
        _node(self, 'polish_test.js')   # the title without a count reads as before

    def test_copy_buttons_and_link_to_this_page(self):
        """Hub 1.223.0 (portal_tests/copy_link_test.js): Copy buttons, never on a secret; a link and a QR code; a board task in the address."""
        _node(self, 'copy_link_test.js')
        route = ROOT / 'portal_tests' / 'route_test.js'
        if route.exists():
            r = subprocess.run(['node', str(route), str(ROOT / 'static' / 'js' / 'route.js')], capture_output=True, text=True, timeout=120)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_whats_new_card(self):
        """Hub 1.224.0 (portal_tests/whats_new_test.js): a card once per person after an update, notes drawn as Markdown.
        Hub 1.227.0: the notes again from the Settings menu (just above Help) and from Help, for someone who may read them."""
        _node(self, 'whats_new_test.js')
        md = ROOT / 'portal_tests' / 'markdown_test.js'
        if md.exists():
            r = subprocess.run(['node', str(md), str(ROOT / 'static' / 'js' / 'markdown.js')], capture_output=True, text=True, timeout=120)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_classic_page_and_bundle_still_hold_every_script(self):
        """The new scripts are on both pages, in order, and in the core bundle; the classic page still names no layer file."""
        import server
        from hubweb import portal_look
        html = (ROOT / 'static' / 'index.html').read_text(encoding='utf-8')
        classic = portal_look.classic_page(html)
        order = ['polish.js'] + list(SMALLS_SCRIPTS) + ['../app.js']
        for page in (html, classic):
            for name in SMALLS_SCRIPTS: self.assertEqual(page.count('<script src="static/js/' + name + '" defer></script>'), 1, name)
            self.assertNotIn('static/ui/', page)   # Jump to is added by script, never named on the page
        at = [html.index('static/js/' + n if not n.startswith('../') else 'static/' + n[3:]) for n in order]
        self.assertEqual(at, sorted(at), 'after polish.js, in their own order, before app.js')
        core = server._core_js_files(html)
        for name in SMALLS_SCRIPTS:
            self.assertIn('js/' + name, core)
            self.assertTrue((ROOT / 'static' / 'js' / name).is_file())
        # Served as one script (bundle-core.js), every top-level name has to be the only one of its kind: two scripts declaring the same
        # const would stop the whole portal. node --check reads the bundle the way a browser would.
        raw = server._build_assets()['bundles']['bundle-core.js'][0]
        for name in SMALLS_SCRIPTS: self.assertIn(('// === js/' + name + ' ===').encode(), raw)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'bundle-core.js'; path.write_bytes(raw)
            r = subprocess.run(['node', '--check', str(path)], capture_output=True, text=True, timeout=120)
            self.assertEqual(r.returncode, 0, r.stderr[-800:])
        self.assertIn('ui/command-palette.js', server.UI_JS_BUNDLE_FILES)   # the Animated look still gets it with its layer
        self.assertTrue((ROOT / 'static' / 'ui' / 'command-palette.js').is_file())


NOTE = """# AI Hub {v}

What this version is about, in a line.

## New

- **First thing.** It does something useful. A second sentence that says more than a card has room for, and keeps going for a while so
  that the line is long enough to need cutting when it is picked for the card, which wants one short line and no more than that.
- **Second thing.** Short.
  - a nested point that is not a line of its own

## Fixed

- **A fix.** It no longer breaks.

```
- not a bullet, this is code
## Not a section
```
"""


class ReleaseNotesTests(unittest.TestCase):
    """The release notes read (hub 1.224.0, hubstore/release_notes.py): versions in number order, capped, only that folder's own notes."""

    def setUp(self):
        from hubstore import release_notes as rn
        self.rn = rn
        self.dir = Path(tempfile.mkdtemp(prefix='aihub-notes-'))
        self.addCleanup(__import__('shutil').rmtree, self.dir, True)
        p = unittest.mock.patch.object(rn, 'REL_DIR', self.dir); p.start(); self.addCleanup(p.stop)
        e = unittest.mock.patch.dict(os.environ, {'AI_HUB_VERSION': '1.224.0'}); e.start(); self.addCleanup(e.stop)

    def put(self, *versions, text=None):
        for v in versions: (self.dir / (v + '.md')).write_text(text if text is not None else NOTE.format(v=v), encoding='utf-8')

    def test_versions_after_the_one_seen_in_number_order_up_to_the_one_running(self):
        self.put('1.9.0', '1.10.0', '1.99.3', '1.100.0', '1.223.0', '1.224.0', '1.225.0', '2.0.0')
        got = store.release_notes('1.9.0')
        self.assertEqual(got['version'], '1.224.0'); self.assertEqual(got['after'], '1.9.0'); self.assertTrue(got['available'])
        self.assertEqual([n['version'] for n in got['notes']], ['1.224.0', '1.223.0', '1.100.0', '1.99.3', '1.10.0'])   # by number, not by letter; nothing newer than what runs
        self.assertEqual(got['more'], 0)
        self.assertEqual([n['version'] for n in store.release_notes('1.223.0')['notes']], ['1.224.0'])
        self.assertEqual(store.release_notes('1.224.0')['notes'], [])
        self.assertEqual(store.release_notes('3.0.0')['notes'], [])      # the hub went back a version
        note = got['notes'][0]
        self.assertEqual(note['title'], 'AI Hub 1.224.0'); self.assertFalse(note['cut']); self.assertIn('## New', note['text'])

    def test_someone_new_gets_no_backlog_and_no_folder_gives_nothing(self):
        self.put('1.223.0', '1.224.0')
        got = store.release_notes('')
        self.assertEqual((got['version'], got['notes'], got['highlights'], got['more']), ('1.224.0', [], [], 0)); self.assertTrue(got['available'])
        self.assertEqual(store.release_notes()['notes'], [])
        with unittest.mock.patch.object(self.rn, 'REL_DIR', self.dir / 'not-there'):
            got = store.release_notes('1.200.0')
            self.assertEqual((got['version'], got['notes'], got['highlights'], got['available']), ('1.224.0', [], [], False))   # a packaged install: nothing, no error

    def test_a_fix_is_named_by_what_changed(self):
        self.put('1.224.0', text='# AI Hub 1.224.0\n\n## Fixed\n\n- **Projects and files.** A file shows whole lines.\n- **On a phone** the row stays.\n')
        self.assertEqual([h['text'] for h in store.release_notes('1.223.0')['highlights']], ['A file shows whole lines.', '**On a phone** the row stays.'])

    def test_capped_in_count_and_size(self):
        self.put(*['1.%d.0' % i for i in range(180, 225)])
        got = store.release_notes('1.100.0')
        self.assertEqual(len(got['notes']), 12); self.assertEqual(got['notes'][0]['version'], '1.224.0'); self.assertEqual(got['more'], 45 - 12)
        self.assertEqual(len(store.release_notes('1.100.0', limit=3)['notes']), 3)
        self.assertEqual(len(store.release_notes('1.100.0', limit=500)['notes']), 12); self.assertEqual(len(store.release_notes('1.100.0', limit=0)['notes']), 1)
        for bad in ('3', 2.5, None, True):
            with self.assertRaises(ValueError): store.release_notes('1.100.0', limit=bad)
        # one long note is cut at a line end and says so; many long notes stop at the total
        self.put('1.224.0', text='# AI Hub 1.224.0\n\n' + ('A line of words that fills the page.\n' * 2000))
        long = store.release_notes('1.223.0')['notes'][0]
        self.assertTrue(long['cut']); self.assertLessEqual(len(long['text']), self.rn.REL_NOTE_MAX + 1); self.assertTrue(long['text'].endswith('page.\n'))
        self.put(*['1.%d.0' % i for i in range(210, 225)], text='# T\n\n' + ('Words and more words here.\n' * 400))
        got = store.release_notes('1.100.0')
        self.assertLessEqual(sum(len(n['text']) for n in got['notes']), self.rn.REL_TOTAL_MAX); self.assertLess(len(got['notes']), 12)
        self.assertEqual(got['more'], 45 - len(got['notes']))

    def test_only_this_folders_own_notes_are_ever_read(self):
        self.put('1.224.0')
        secret = self.dir.parent / ('outside-' + tag() + '.md'); secret.write_text('# Outside\n\n## New\n\n- **Private.** Not a note.\n', encoding='utf-8'); self.addCleanup(secret.unlink)
        for name in ('1.223.0.md.bak', 'notes.md', '1.223.md', '1.223.0.txt', 'v1.223.0.md', '01.223.0.md', '1.223.0 .md', '1.223.0.MD', '..1.223.0.md', '1.223.0-rc1.md'):
            (self.dir / name).write_text('# Not a note\n\n## New\n\n- **Wrong file.** Never shown.\n', encoding='utf-8')
        (self.dir / '1.222.0.md').mkdir()                                   # a folder with a note's name
        try: os.symlink(secret, self.dir / '1.221.0.md')                    # a link out of the folder with a note's name
        except (OSError, NotImplementedError): pass
        got = store.release_notes('1.0.0')
        self.assertEqual([n['version'] for n in got['notes']], ['1.224.0'])
        self.assertNotIn('Wrong file', str(got)); self.assertNotIn('Private', str(got))
        # what the caller sends is a version or nothing: it never becomes part of a path
        for bad in ('../../etc/passwd', '1.224', '1.224.0.md', '1.224.0/..', 'latest', '1.2.3.4', ' 1.2.3', '1.2.3\n', 7, ['1.2.3'], {'a': 1}):
            with self.assertRaises(ValueError, msg=repr(bad)): store.release_notes(bad)

    def test_the_lines_picked_for_the_card(self):
        self.put('1.223.0', '1.224.0')
        got = store.release_notes('1.222.0')['highlights']
        self.assertEqual(len(got), 4)
        self.assertEqual([h['version'] for h in got], ['1.224.0', '1.223.0', '1.224.0', '1.223.0'])   # every version's first line before any version's second
        self.assertEqual(got[0]['text'], '**First thing.** It does something useful.')                # the lead and the first sentence of a long bullet
        self.assertEqual(got[2]['text'], '**Second thing.** Short.')                                  # New before Fixed; the nested point is not a line
        self.assertTrue(all(len(h['text']) <= self.rn.REL_LINE_MAX for h in got))
        self.assertNotIn('not a bullet', str(got)); self.assertNotIn('nested', str(got))
        one = store.release_notes('1.223.0')['highlights']
        self.assertEqual([h['text'] for h in one], ['**First thing.** It does something useful.', '**Second thing.** Short.', 'It no longer breaks.'])
        # a note with no such sections gives its opening paragraph; an empty one gives nothing
        self.put('1.224.0', text='# AI Hub 1.224.0\n\nTwo fixes from a first look\nin a real browser.\n\nMore words further down.\n')
        self.assertEqual([h['text'] for h in store.release_notes('1.223.0')['highlights']], ['Two fixes from a first look in a real browser.'])
        self.put('1.224.0', text='')
        got = store.release_notes('1.223.0'); self.assertEqual(got['highlights'], []); self.assertEqual(got['notes'][0]['title'], 'Version 1.224.0')

    def test_the_hubs_own_notes_parse(self):
        with unittest.mock.patch.object(self.rn, 'REL_DIR', ROOT / 'docs' / 'releases'), unittest.mock.patch.dict(os.environ, {'AI_HUB_VERSION': '999.0.0'}):
            if not (ROOT / 'docs' / 'releases').is_dir(): self.skipTest('this copy has no docs/releases')
            got = store.release_notes('1.209.0')
            self.assertGreaterEqual(len(got['notes']), 1); self.assertTrue(1 <= len(got['highlights']) <= 4)
            self.assertTrue(all(h['text'] and len(h['text']) <= self.rn.REL_LINE_MAX for h in got['highlights']))
        with unittest.mock.patch.dict(os.environ, {'AI_HUB_VERSION': ''}):
            import server
            self.assertEqual(self.rn._rel_current(), server.VERSION)   # the version /healthz gives

    def test_wiring_portal_only_unaudited_and_every_role(self):
        from hubweb import operations
        from hubstore import admins
        self.assertIn('release_notes', operations.ADMIN); self.assertNotIn('release_notes', operations.OPS); self.assertNotIn('release_notes', operations.DEVICE)
        self.assertIn('release_notes', operations.UNAUDITED)
        for role in ('owner', 'security', 'people', 'auditor'): self.assertTrue(admins.admin_may(role, 'release_notes'), role)
        self.assertFalse(hasattr(self.rn, 'connect'))   # it reads files only: no database, nothing written

    def test_over_the_portals_own_route_only(self):
        from starlette.testclient import TestClient
        import server
        http = TestClient(server.app, follow_redirects=False, raise_server_exceptions=False)
        from hubweb import login_creds as lc
        web = {'Authorization': 'Bearer web-secret', 'X-AI-Request': '1', 'Origin': lc.ORIGIN}
        self.put('1.223.0', '1.224.0')
        r = http.post('/api/rpc', json={'op': 'release_notes', 'args': {'after': '1.223.0'}}, headers=web)
        self.assertEqual(r.status_code, 200, r.text); self.assertEqual([n['version'] for n in r.json()['notes']], ['1.224.0'])
        r = http.post('/api/rpc', json={'op': 'release_notes', 'args': {'after': '../../x'}}, headers=web)
        self.assertEqual(r.status_code, 400); self.assertIn('version', r.json()['error'])
        self.assertEqual(http.post('/api/rpc', json={'op': 'release_notes', 'args': {}}).status_code, 401)   # nobody signed in: no answer
        key = store.tokens_create('Notes reader ' + tag())['token']
        r = http.post('/api/rpc', json={'op': 'release_notes', 'args': {}}, headers={'Authorization': 'Bearer ' + key, 'X-AI-Request': '1'})
        self.assertIn(r.status_code, (400, 403))   # a computer's key: the portal's read is not its to call
