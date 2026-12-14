"""aihub.py backups auto, status and check (aihubclient/backups.py, aihub-1.54.0): the computer's own choice to fetch off-disk copies by
itself, kept in agent.json; the SHA-256 each copy arrived with, kept beside the copies, finds a copy damaged on this disk later; and the hub is
told what is kept (never the folder's path). No network: the hub and its download route are stand-ins."""
import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import aihub
from test_backups import FakeHub, sha

backups = aihub.client_part('backups')


class AutoHub(FakeHub):
    def __init__(self, copies, root):
        super().__init__(copies)
        self.AGENT_CONFIG = root / 'agent.json'
        self.held = []

    def agent_config(self):
        return json.loads(self.AGENT_CONFIG.read_text()) if self.AGENT_CONFIG.exists() else {'projects': {}}

    def save(self, path, obj):
        path.write_text(json.dumps(obj))

    def api(self, op, **args):
        if op == 'offsite_held':
            self.held.append(args)
            return {'ok': True}
        if op == 'offsite_pending':   # like the hub: a copy reported as received is no longer offered
            return {'copies': [c for c in super().api(op, **args)['copies'] if c['name'] not in self.received]}
        return super().api(op, **args)


class AutoTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.dest = self.root / 'copies'
        self.hub = AutoHub({'hub-20261201-010101.sqlite3.aihb': b'AIHB one'}, self.root)

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def tick(self, now=None):
        with patch.object(backups.urllib.request, 'urlopen', self.hub.urlopen):
            return backups.auto_tick(self.hub, now)

    def test_nothing_happens_until_this_computer_chooses_it(self):
        self.assertEqual(self.tick(), [])
        self.assertEqual(self.hub.urls, [])
        self.assertIn('off here', backups.status(self.hub)[0])

    def test_auto_fetches_records_reports_and_rechecks(self):
        lines = backups.set_auto(self.hub, str(self.dest), keep=3, check_days=7)
        self.assertIn('by itself', lines[0])
        conf = self.hub.agent_config()['backups']
        self.assertEqual((conf['keep'], conf['check_days']), (3, 7))
        self.assertTrue(Path(conf['dest']).is_absolute())
        got = self.tick(now=0)
        self.assertEqual(got, ['Fetched hub-20261201-010101.sqlite3.aihb (8 bytes)'])
        self.assertEqual(backups.load_ledger(self.dest)['arrived'], {'hub-20261201-010101.sqlite3.aihb': sha(b'AIHB one')})
        report = self.hub.held[-1]
        self.assertEqual((report['count'], report['newest'], report['damaged']), (1, 'hub-20261201-010101.sqlite3.aihb', []))
        self.assertNotIn(str(self.dest), json.dumps(self.hub.held))   # no path goes to the hub
        # The kept copy changes on this disk: the next re-check finds it and the hub is told.
        (self.dest / 'hub-20261201-010101.sqlite3.aihb').write_bytes(b'AIHB 0ne')
        got = self.tick(now=8 * 86400)
        self.assertIn('no longer match', got[-1])
        self.assertEqual(self.hub.held[-1]['damaged'], ['hub-20261201-010101.sqlite3.aihb'])
        self.assertEqual(self.hub.held[-1]['checked'], 1)
        self.assertIn('damaged', backups.status(self.hub)[-1])
        # Not due yet: no re-check, but the damage is still reported with the next pull.
        self.hub.held.clear()
        self.tick(now=8 * 86400 + 60)
        self.assertEqual([h['damaged'] for h in self.hub.held], [['hub-20261201-010101.sqlite3.aihb']])

    def test_check_and_off_from_the_command_line(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                backups.main(self.hub, ['auto'])   # needs --dest or --off
            backups.main(self.hub, ['auto', '--dest', str(self.dest), '--keep', '2'])
            with patch.object(backups.urllib.request, 'urlopen', self.hub.urlopen):
                backups.main(self.hub, ['pull', '--dest', str(self.dest)])
            backups.main(self.hub, ['check'])
            backups.main(self.hub, ['auto', '--off'])
        text = out.getvalue()
        self.assertIn('Re-checked 1 copies: all match what arrived.', text)
        self.assertIn('Automatic fetching is off', text)
        self.assertNotIn('backups', self.hub.agent_config())
        self.assertTrue((self.dest / 'hub-20261201-010101.sqlite3.aihb').exists())   # turning it off leaves the copies
        with self.assertRaises(ValueError):
            backups.set_auto(self.hub, str(self.dest), keep=0)

    def test_an_older_hub_without_the_report_is_fine(self):
        hub = FakeHub({'hub-20261201-010101.sqlite3.aihb': b'AIHB one'})
        with patch.object(backups.urllib.request, 'urlopen', hub.urlopen):
            backups.pull(hub, self.dest)
        self.assertEqual(hub.received, ['hub-20261201-010101.sqlite3.aihb'])

    def test_the_receiver_calls_it_and_a_fault_is_only_logged(self):
        logged = []
        with patch.object(aihub, 'log', logged.append), patch.object(aihub, 'client_part', side_effect=OSError('disk gone')):
            aihub.backups_auto()
        self.assertEqual(logged, ['AI Hub backups: disk gone'])
        src = (Path(aihub.__file__).resolve().parent / 'aihubclient' / 'receiver.py').read_text(encoding='utf-8')
        self.assertIn("getattr(hub,'backups_auto',None)", src)


if __name__ == '__main__':
    unittest.main()
