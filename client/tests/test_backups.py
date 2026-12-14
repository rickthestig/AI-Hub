"""aihub.py backups pull (aihubclient/backups.py): a copy is only kept when its SHA-256 matches the hub's, a cut-off or damaged download
leaves nothing behind, only copy files are counted or removed, and the hub is told about each copy that arrived. No network: the hub and
its download route are stand-ins."""
import contextlib
import hashlib
import io
import shutil
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aihub

backups = aihub.client_part('backups')


def sha(data):
    return hashlib.sha256(data).hexdigest()


class FakeHub:
    """The parts of aihub.py that backups.py uses, with copies held in memory."""
    def __init__(self, copies):
        self.copies = dict(copies)   # name -> bytes served
        self.offered = {n: sha(d) for n, d in self.copies.items()}   # name -> SHA-256 the hub states
        self.received = []
        self.CONFIG = Path('/nonexistent/config.json')
        self.urls = []

    def load(self, path):
        return {'url': 'https://hub.test/ai/', 'token': 'aih_test'}

    def auth_headers(self, cfg):
        return {'Authorization': 'Bearer ' + cfg['token']}

    def api(self, op, **args):
        if op == 'offsite_pending':
            return {'copies': [{'name': n, 'bytes': len(self.copies.get(n, b'')), 'sha256': s} for n, s in self.offered.items()]}
        if op == 'offsite_received':
            if self.offered.get(args['name']) != args['sha256']:
                raise RuntimeError('That copy differs from the one the hub sent')
            self.received.append(args['name'])
            return {'ok': True}
        raise RuntimeError('Unknown operation: ' + op)

    def urlopen(self, req, timeout=None):
        self.urls.append(req.full_url)
        name = req.full_url.rsplit('/', 1)[1]
        if name not in self.copies:
            raise urllib.error.HTTPError(req.full_url, 404, 'Not found', {}, io.BytesIO(b'{"error": "Not found"}'))
        return contextlib.closing(io.BytesIO(self.copies[name]))


class PullTests(unittest.TestCase):
    def setUp(self):
        self.dest = Path(tempfile.mkdtemp()) / 'copies'

    def tearDown(self):
        shutil.rmtree(self.dest.parent, ignore_errors=True)

    def pull(self, hub, keep=7):
        with patch.object(backups.urllib.request, 'urlopen', hub.urlopen):
            return backups.pull(hub, self.dest, keep)

    def test_copies_are_fetched_checked_reported_and_pruned(self):
        hub = FakeHub({'hub-20261201-010101.sqlite3.aihb': b'AIHB one', 'hub-20261202-010101.sqlite3.aihb': b'AIHB two'})
        lines = self.pull(hub)
        self.assertEqual(sorted(p.name for p in self.dest.iterdir()), sorted([*hub.copies, backups.LEDGER]))   # aihub-1.54.0: the ledger of what arrived
        self.assertEqual((self.dest / 'hub-20261202-010101.sqlite3.aihb').read_bytes(), b'AIHB two')
        self.assertEqual(sorted(hub.received), sorted(hub.copies))
        self.assertEqual(hub.urls[0], 'https://hub.test/ai/remote/offsite/hub-20261201-010101.sqlite3.aihb')
        self.assertIn('2 copies in', lines[-1])
        # Files that are not copies stay, and only the newest copies are kept.
        (self.dest / 'notes.txt').write_text('mine')
        (self.dest / 'hub-20200101-000000.sqlite3').write_text('not a copy')
        hub.copies = {'hub-20261203-010101.sqlite3.aihb': b'AIHB three'}
        hub.offered = {n: sha(d) for n, d in hub.copies.items()}
        lines = self.pull(hub, keep=2)
        self.assertEqual(sorted(p.name for p in self.dest.iterdir()),
                         [backups.LEDGER, 'hub-20200101-000000.sqlite3', 'hub-20261202-010101.sqlite3.aihb', 'hub-20261203-010101.sqlite3.aihb', 'notes.txt'])
        self.assertEqual(sorted(backups.load_ledger(self.dest)['arrived']), ['hub-20261202-010101.sqlite3.aihb', 'hub-20261203-010101.sqlite3.aihb'])
        self.assertIn('Removed older copies: hub-20261201-010101.sqlite3.aihb', lines)

    def test_a_copy_already_here_is_reported_without_downloading_it_again(self):
        hub = FakeHub({'hub-20261201-010101.sqlite3.aihb': b'AIHB one'})
        self.dest.mkdir(parents=True)
        (self.dest / 'hub-20261201-010101.sqlite3.aihb').write_bytes(b'AIHB one')
        self.pull(hub)
        self.assertEqual((hub.urls, hub.received), ([], ['hub-20261201-010101.sqlite3.aihb']))

    def test_a_damaged_download_is_not_kept_and_not_reported(self):
        hub = FakeHub({'hub-20261201-010101.sqlite3.aihb': b'AIHB one'})
        hub.offered['hub-20261201-010101.sqlite3.aihb'] = sha(b'something else')
        with self.assertRaisesRegex(RuntimeError, 'arrived damaged'):
            self.pull(hub)
        self.assertEqual((list(self.dest.iterdir()), hub.received), ([], []))

    def test_a_copy_the_hub_no_longer_offers_leaves_nothing_behind(self):
        hub = FakeHub({'hub-20261201-010101.sqlite3.aihb': b'AIHB one'})
        del hub.copies['hub-20261201-010101.sqlite3.aihb']
        with self.assertRaisesRegex(RuntimeError, 'no longer offered'):
            self.pull(hub)
        self.assertEqual(list(self.dest.iterdir()), [])

    def test_names_the_client_does_not_recognise_are_refused(self):
        for name in ('../hub-20261201-010101.sqlite3.aihb', 'hub.sqlite3', 'hub-20261201-010101.sqlite3.aihb/x', '.hub-20261201-010101.sqlite3.aihb'):
            with self.subTest(name=name):
                hub = FakeHub({})
                hub.offered = {name: sha(b'x')}
                with self.assertRaisesRegex(RuntimeError, 'does not recognise'):
                    self.pull(hub)
                self.assertEqual(hub.urls, [])

    def test_nothing_waiting_and_an_older_hub_say_so(self):
        self.assertIn('No copy is waiting', self.pull(FakeHub({}))[-1])
        old = SimpleNamespace(api=lambda op, **a: (_ for _ in ()).throw(RuntimeError('Unknown operation: ' + op)))
        with self.assertRaisesRegex(RuntimeError, 'came with hub 1.26'):
            backups.pull(old, self.dest)
        for keep in (0, 1001, '3'):
            with self.assertRaises(ValueError):
                backups.pull(FakeHub({}), self.dest, keep)

    def test_the_command_line(self):
        hub = FakeHub({'hub-20261201-010101.sqlite3.aihb': b'AIHB one'})
        out = io.StringIO()
        with patch.object(backups.urllib.request, 'urlopen', hub.urlopen), contextlib.redirect_stdout(out):
            backups.main(hub, ['pull', '--dest', str(self.dest), '--keep', '3'])
        self.assertIn('Fetched hub-20261201-010101.sqlite3.aihb', out.getvalue())
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            backups.main(hub, ['pull'])
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            backups.main(hub, ['pull', '--dest', str(self.dest), '--keep', '0'])
        self.assertIn('backups', aihub.build_parser().format_help())


if __name__ == '__main__':
    unittest.main()
