"""Plugin development and compatibility (hub 1.193.0; EXTENSION-LAB of the roadmap's longer-term features; hubstore/extension_lab.py,
docs/extension-lab.md). The sample plugins in docs/plugin-example are checked and tried in the lab; an update that asks for more access
waits for consent while the version in use keeps running."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import copy, json
from pathlib import Path
import store
from hubstore import extension_lab as lab
from hubweb import operations
__all__=['ExtensionLabTests']
ROOT = Path(__file__).resolve().parent.parent
HELPER = json.loads((ROOT / 'docs' / 'plugin-example' / 'plugin.json').read_text(encoding='utf-8'))
COLLECTOR = json.loads((ROOT / 'docs' / 'plugin-example' / 'collector' / 'plugin.json').read_text(encoding='utf-8'))


class ExtensionLabTests(unittest.TestCase):
    def test_compatibility_names_the_exact_incompatibility_before_install(self):
        m = copy.deepcopy(COLLECTOR); m['id'] = 'lab-col-' + tag()[:6]; m['hub'] = '>=1.100.0'
        got = store.ext_check(manifest=m, versions=['1.100.0', '1.113.0', '1.120.0'])
        self.assertTrue(got['accepted'])
        by = {v['version']: v for v in got['compatibility']}
        self.assertFalse(by['1.100.0']['ok']); self.assertIn('data collectors ("collect") came in hub 1.113.0', by['1.100.0']['problems'])
        self.assertTrue(by['1.113.0']['ok']); self.assertTrue(by['1.120.0']['ok'])
        self.assertIn('read_agents', [p['id'] for p in got['permissions']])
        m['hub'] = '>=1.150.0'
        by = {v['version']: v for v in store.ext_check(manifest=m, versions=['1.113.0', '1.160.0'])['compatibility']}
        self.assertEqual(by['1.113.0']['problems'], ['plugin.json says it needs hub 1.150.0 or newer']); self.assertTrue(by['1.160.0']['ok'])
        self.assertIn('not checked', store.ext_check(manifest=m, versions=['99.0.0'])['compatibility'][0]['note'])
        bad = store.ext_check(manifest=dict(m, computer=dict(dir='builtin/x', run='i.py')))
        self.assertFalse(bad['accepted']); self.assertIn('Only plugins that come with the hub', bad['problem'])
        self.assertFalse(any(p['id'] == m['id'] for p in store.plugins_list()['plugins']))   # nothing was installed

    def test_the_lab_runs_a_plugin_in_a_hub_of_its_own_and_keeps_evidence(self):
        before = len(store.list_projects()) if hasattr(store, 'list_projects') else None
        for sample in (HELPER, COLLECTOR):
            m = copy.deepcopy(sample)
            got = store.ext_lab_run(manifest=m, timeout=300)
            self.assertTrue(got['ok'], got['steps'])
            self.assertEqual([s['step'] for s in got['steps']], list(lab.STEPS))
            self.assertEqual(store.ext_check(manifest=m)['evidence']['id'], got['evidence'])
        steps = {s['step']: s['detail'] for s in got['steps']}
        self.assertIn('read agents', steps['collect']); self.assertIn('board', got['samples'])
        helper = {s['step']: s['detail'] for s in store.ext_runs_list(HELPER['id'])[0]['steps']}
        self.assertIn('2 of 2 widget(s)', helper['widgets']); self.assertIn('1 board job run(s)', helper['jobs'])
        if before is not None: self.assertEqual(len(store.list_projects()), before)   # this hub is untouched

    def test_an_update_asking_more_waits_and_the_old_version_keeps_running(self):
        m = copy.deepcopy(HELPER); m['id'] = 'lab-up-' + tag()[:6]; m['version'] = '1.0.0'; m['source'] = {'github': 'example/helper'}
        store.plugin_install(manifest=m); store.plugin_turn_on(m['id'], approve=['widgets', 'agents', 'board'])
        self.addCleanup(store.plugin_remove, m['id'])
        new = copy.deepcopy(m); new['version'] = '1.1.0'; new['collect'] = dict(reads=['board'], why='Counts board tasks for a weekly report kept on your computer.')
        with store.connect() as c:
            c.execute('INSERT OR REPLACE INTO plugin_pending(plugin,manifest,found,source,checked) VALUES(?,?,?,?,?)', (m['id'], json.dumps(__import__('hubstore.plugins', fromlist=['x'])._pl_manifest(new)), 0, 'test', 0))
        r = store.ext_update_review(m['id'])
        self.assertTrue(r['waiting']); self.assertEqual((r['version'], r['new_version']), ('1.0.0', '1.1.0'))
        self.assertEqual([x['id'] for x in r['added']], ['read_board']); self.assertEqual(r['needs_consent'], ['read_board'])
        self.assertFalse(r['goes_in_by_itself']); self.assertTrue(r['compatibility'][0]['ok'])
        with self.assertRaises(ValueError): store.plugin_update_apply(m['id'])   # no consent: refused
        p = next(x for x in store.plugins_list()['plugins'] if x['id'] == m['id'])
        self.assertEqual((p['version'] if 'version' in p else p.get('manifest', {}).get('version')), '1.0.0'); self.assertEqual(p['state'], 'on')
        store.plugin_update_apply(m['id'], approve=['read_board'])
        self.assertFalse(store.ext_update_review(m['id'])['waiting'])

    def test_wiring(self):
        for op in ('ext_check', 'ext_lab_run', 'ext_runs_list', 'ext_update_review', 'ext_settings', 'ext_settings_set'):
            self.assertIn(op, operations.ADMIN)
        with self.assertRaises(ValueError): store.ext_lab_run(manifest=HELPER, timeout=5)
        with self.assertRaises(ValueError): store.ext_settings_set(['one'])
        self.assertEqual(store.ext_settings_set(['1.113.0', '1.100.0'])['versions'], ['1.100.0', '1.113.0'])
        with store.connect() as c: c.execute("DELETE FROM meta WHERE key='extension_lab'")
