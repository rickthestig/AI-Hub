"""aihub-1.18.1 and 1.18.2: what the live check of the unproven paths found. Helpers outside the receiver service's cgroup, downloads that resume,
a handoff that waits for a folder another client is syncing, and the unattended prompt. No network, no real processes or services."""
import contextlib
import hashlib
import io
import os
import socket
import subprocess
import sys
import tempfile
import types
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aihub
import modelswitch

HANDOFF = {'id': 'h1', 'project': 'demo', 'project_name': 'Demo', 'from_label': 'Other PC', 'note': '', 'agent': '', 'revision': 3,
           'created': 0, 'my_state': ''}
SERVICE = '0::/user.slice/user-1000.slice/user@1000.service/app.slice/aihub-agent.service\n'
SCOPE = ['systemd-run', '--user', '--scope', '--collect', '--quiet', '--']


class Base(unittest.TestCase):
    def setUp(self):
        self.temp = Path(tempfile.mkdtemp())
        stack = contextlib.ExitStack(); self.addCleanup(stack.close)
        for name, value in (('CONFIG', self.temp / 'config.json'), ('AGENT_CONFIG', self.temp / 'agent.json'), ('SCOPE_PREFIX', None),
                            ('CGROUP_FILE', self.temp / 'cgroup'), ('BUSY_POLL', 0), ('RETRY_DELAYS', ())):
            stack.enter_context(patch.object(aihub, name, value))
        stack.enter_context(patch.object(aihub, 'fingerprint', lambda: 'f' * 64))
        aihub.save(aihub.CONFIG, {'url': 'http://hub.test', 'token': 't'})
        self.err = stack.enter_context(contextlib.redirect_stderr(io.StringIO())); stack.enter_context(contextlib.redirect_stdout(io.StringIO()))


class ScopeTests(Base):
    def probe(self, cgroup, code=0, platform='linux', which='/usr/bin/systemd-run'):
        (self.temp / 'cgroup').write_text(cgroup)
        with patch.object(aihub.sys, 'platform', platform), patch.object(aihub.shutil, 'which', return_value=which), \
             patch.object(aihub.subprocess, 'run', return_value=types.SimpleNamespace(returncode=code)) as run:
            first, second = aihub.scope_prefix(), aihub.scope_prefix()
        self.assertEqual(first, second)
        return first, run

    def test_under_the_receiver_service_helpers_get_a_scope_of_their_own(self):
        prefix, run = self.probe(SERVICE)
        self.assertEqual(prefix, SCOPE); run.assert_called_once()  # tried once, then remembered
        self.assertEqual(run.call_args.args[0], SCOPE + ['true'])

    def test_no_scope_outside_the_service_or_where_systemd_run_refuses(self):
        for kwargs in ({'cgroup': '0::/user.slice/user-1000.slice/session-2.scope\n'}, {'cgroup': SERVICE, 'which': None},
                       {'cgroup': SERVICE, 'platform': 'win32'}):
            aihub.SCOPE_PREFIX = None
            prefix, run = self.probe(**kwargs); self.assertEqual(prefix, []); run.assert_not_called()
        aihub.SCOPE_PREFIX = None
        prefix, run = self.probe(SERVICE, code=1); self.assertEqual(prefix, []); run.assert_called_once()
        self.assertIn('restart of the receiver service', self.err.getvalue())

    def test_spawned_helper_starts_with_the_scope_words(self):
        aihub.SCOPE_PREFIX = SCOPE
        with patch.object(aihub.sys, 'platform', 'linux'), patch.object(aihub.subprocess, 'Popen') as popen:
            aihub.receiver_spawn(['python3', 'aihub.py', 'receive', '--id', 'h1'])
        self.assertEqual(popen.call_args.args[0], SCOPE + ['python3', 'aihub.py', 'receive', '--id', 'h1'])
        self.assertTrue(popen.call_args.kwargs['start_new_session'])


class Answer(io.BytesIO):
    """A urlopen answer: `status`, `headers`, and an optional network failure after `cut` bytes."""
    def __init__(self, data, status=200, headers=None, cut=None):
        super().__init__(data); self.status = status; self.headers = headers or {}; self.cut = cut

    def read(self, n=-1):
        if self.cut is not None and self.tell() >= self.cut: raise ConnectionResetError('connection reset')
        return super().read(n if self.cut is None else min(n, self.cut - self.tell()))


class DownloadTests(Base):
    def setUp(self):
        super().setUp()
        self.data = os.urandom(3 * 1024 * 1024 + 123); self.h = hashlib.sha256(self.data).hexdigest()
        self.dest = self.temp / 'staged'; self.part = self.temp / 'partial' / self.h; self.part.parent.mkdir()
        self.asked = []

    def serve(self, *answers):
        answers = list(answers)
        def urlopen(req, timeout):
            self.asked.append(req.get_header('Range'))
            answer = answers.pop(0)
            if isinstance(answer, int): raise urllib.error.HTTPError(req.full_url, answer, '', {}, io.BytesIO(b'{}'))
            if isinstance(answer, BaseException): raise answer
            return answer
        return patch.object(aihub.urllib.request, 'urlopen', urlopen)

    def download(self): aihub._download({'url': 'http://hub.test', 'token': 't'}, self.h, self.dest, part=self.part)

    def test_a_cut_download_keeps_its_bytes_and_the_next_try_asks_for_the_rest(self):
        with self.serve(Answer(self.data, cut=2 * 1024 * 1024)), self.assertRaises(aihub.TransientError): self.download()
        self.assertEqual(self.part.read_bytes(), self.data[:2 * 1024 * 1024]); self.assertFalse(self.dest.exists())
        rest = Answer(self.data[2 * 1024 * 1024:], 206, {'Content-Range': f'bytes {2 * 1024 * 1024}-{len(self.data) - 1}/{len(self.data)}'})
        with self.serve(rest): self.download()
        self.assertEqual(self.asked, [None, f'bytes={2 * 1024 * 1024}-']); self.assertEqual(self.dest.read_bytes(), self.data)
        self.assertFalse(self.part.exists()); self.assertIn('Resuming a download at 2 MiB', self.err.getvalue())

    def test_an_answer_that_ends_early_without_an_error_is_kept_and_resumed(self):
        # what a desktop's 2.8-hour pull of the 1.1 GiB file met: the stream just stopped, and 1.18.1 called that a checksum mismatch
        size = len(self.data); short = Answer(self.data[:size // 2], headers={'Content-Length': str(size)})
        with self.serve(short), self.assertRaisesRegex(aihub.TransientError, 'cut off at 1 of 3 MiB'): self.download()
        self.assertEqual(self.part.read_bytes(), self.data[:size // 2]); self.assertFalse(self.dest.exists())
        rest = f'bytes {size // 2}-{size - 1}/{size}'
        with self.serve(Answer(self.data[size // 2:size - 10], 206, {'Content-Range': rest})), self.assertRaises(aihub.TransientError): self.download()
        self.assertEqual(self.part.stat().st_size, size - 10)
        with self.serve(Answer(self.data[size - 10:], 206, {'Content-Range': f'bytes {size - 10}-{size - 1}/{size}'})): self.download()
        self.assertEqual(self.dest.read_bytes(), self.data); self.assertFalse(self.part.exists())

    def test_a_long_download_goes_on_while_each_round_gets_further_and_stops_when_one_brings_nothing(self):
        size = len(self.data); step = 512 * 1024; answers = [Answer(self.data, headers={'Content-Length': str(size)}, cut=step)]
        for start in range(step, size, step):
            answers.append(Answer(self.data[start:], 206, {'Content-Range': f'bytes {start}-{size - 1}/{size}'}, cut=step))
        with self.serve(*answers): aihub._fetch_blob({'url': 'http://hub.test', 'token': 't'}, self.h, self.dest, 'download big', part=self.part)
        self.assertEqual(len(self.asked), 7); self.assertEqual(self.dest.read_bytes(), self.data)  # more cuts than retries, and no retry wasted
        self.dest.unlink(); self.asked.clear()
        down = urllib.error.URLError('hub restarting')
        with self.serve(Answer(self.data, cut=step), down), self.assertRaisesRegex(RuntimeError, 'download big failed after 1 attempts'):
            aihub._fetch_blob({'url': 'http://hub.test', 'token': 't'}, self.h, self.dest, 'download big', part=self.part)
        self.assertEqual(self.part.stat().st_size, step); self.assertIn('got further (0 MiB so far)', self.err.getvalue())

    def test_a_hub_without_ranges_sends_the_whole_file_again(self):
        self.part.write_bytes(self.data[:1000])
        with self.serve(Answer(self.data)): self.download()
        self.assertEqual(self.asked, ['bytes=1000-']); self.assertEqual(self.dest.read_bytes(), self.data); self.assertFalse(self.part.exists())

    def test_a_part_that_is_already_whole_is_used_and_a_wrong_one_is_dropped(self):
        self.part.write_bytes(self.data)
        with self.serve(416): self.download()
        self.assertEqual(self.dest.read_bytes(), self.data); self.assertFalse(self.part.exists())
        self.dest.unlink(); self.part.write_bytes(b'x' * len(self.data))
        with self.serve(416), self.assertRaises(aihub.TransientError): self.download()
        self.assertFalse(self.part.exists()); self.assertFalse(self.dest.exists())

    def test_a_bad_resumed_file_starts_over_and_a_bad_fresh_one_fails(self):
        self.part.write_bytes(b'y' * 1000)  # not the start of this file
        rest = Answer(self.data[1000:], 206, {'Content-Range': f'bytes 1000-{len(self.data) - 1}/{len(self.data)}'})
        with self.serve(rest), self.assertRaisesRegex(aihub.TransientError, 'starting it again'): self.download()
        self.assertFalse(self.part.exists())
        with self.serve(Answer(b'z' * 10)), self.assertRaisesRegex(RuntimeError, 'checksum mismatch'): self.download()
        self.assertFalse(self.part.exists()); self.assertFalse(self.dest.exists())

    def test_without_a_blob_endpoint_nothing_is_kept_and_the_default_part_sits_beside_the_file(self):
        with self.serve(404), self.assertRaises(aihub.Unsupported): self.download()
        with self.serve(Answer(self.data)): aihub._download({'url': 'http://hub.test', 'token': 't'}, self.h, self.dest)
        self.assertEqual(self.dest.read_bytes(), self.data); self.assertFalse((self.temp / 'staged.part').exists())

    def test_pull_resumes_where_the_last_pull_stopped_and_then_clears_the_parts(self):
        root = self.temp / 'project'; aihub.save(root / '.aihub' / 'state.json', {'project': 'demo', 'revision': 1, 'manifest': {}})
        remote = {'revision': 2, 'manifest': {'big.bin': self.h}, 'checkpoint': {}}
        partial = root / '.aihub' / 'partial' / self.h
        with patch.object(aihub, 'api_opt', return_value=remote):
            down = urllib.error.URLError('hub unreachable')
            with self.serve(Answer(self.data, cut=1024 * 1024), down), self.assertRaisesRegex(RuntimeError, 'download big.bin failed'): aihub.pull(root)
            self.assertEqual(partial.stat().st_size, 1024 * 1024); self.assertFalse((root / 'big.bin').exists())
            rest = Answer(self.data[1024 * 1024:], 206, {'Content-Range': f'bytes {1024 * 1024}-{len(self.data) - 1}/{len(self.data)}'})
            with self.serve(rest): aihub.pull(root)
        self.assertEqual(self.asked, [None, f'bytes={1024 * 1024}-', f'bytes={1024 * 1024}-']); self.assertEqual((root / 'big.bin').read_bytes(), self.data)
        self.assertFalse((root / '.aihub' / 'partial').exists()); self.assertEqual(aihub.load(root / '.aihub' / 'state.json')['revision'], 2)


class BusyFolderTests(Base):
    def setUp(self):
        super().setUp()
        stack = contextlib.ExitStack(); self.addCleanup(stack.close)
        self.report = stack.enter_context(patch.object(aihub, 'handoff_report'))
        self.message = stack.enter_context(patch.object(aihub, 'receiver_message', MagicMock(return_value=None)))
        self.notice = stack.enter_context(patch.object(aihub, 'receiver_notice'))
        stack.enter_context(patch.object(aihub, 'receiver_gui_env'))
        self.lock = self.temp / 'project' / '.aihub' / 'sync.lock'; self.lock.parent.mkdir(parents=True)
        self.pending = [[HANDOFF]]

    def api(self, op, **kw):
        assert op == 'handoffs_pending', op
        return self.pending.pop(0) if len(self.pending) > 1 else self.pending[0]

    def receive(self, *effects, headless=False):
        with patch.object(aihub, 'api', side_effect=self.api), patch.object(modelswitch, 'main', side_effect=list(effects)) as main:
            result = aihub.receive_handoff('h1', headless=headless)
        return main, result

    def test_the_lock_says_which_folder_is_busy(self):
        root = self.lock.parent.parent
        with aihub.Lock(root):
            with self.assertRaises(aihub.SyncBusy) as busy:
                with aihub.Lock(root): pass
        self.assertEqual(busy.exception.path, self.lock); self.assertIsInstance(busy.exception, RuntimeError)
        other_copy = type('SyncBusy', (RuntimeError,), {})('busy'); other_copy.path = self.lock  # raised by modelswitch's own import of aihub
        self.assertEqual(aihub.sync_busy(other_copy), self.lock); self.assertIsNone(aihub.sync_busy(RuntimeError('Another sync is running')))

    def test_a_handoff_waits_for_the_other_sync_and_then_opens(self):
        self.lock.write_text(str(os.getpid()))  # held by a live process
        self.pending = [[HANDOFF], [HANDOFF], [HANDOFF]]
        def release(*a): self.lock.unlink()
        with patch.object(aihub.time, 'sleep', side_effect=release):
            main, _ = self.receive(aihub.SyncBusy('Another sync is running', self.lock), None)
        self.assertEqual(main.call_count, 2); self.assertEqual([c.args[1] for c in self.report.call_args_list], ['opened'])
        self.message.assert_not_called(); self.assertIn('another sync is using its folder', self.err.getvalue())

    def test_a_lock_left_by_a_dead_process_counts_as_free(self):
        self.lock.write_text('12345')
        with patch.object(aihub, 'pid_alive', return_value=False):
            main, _ = self.receive(aihub.SyncBusy('busy', self.lock), None, headless=True)
        self.assertEqual(main.call_count, 2); self.report.assert_not_called(); self.notice.assert_not_called()

    def test_when_the_other_client_takes_the_handoff_this_one_stops_quietly(self):
        self.lock.write_text(str(os.getpid())); self.pending = [[HANDOFF], [{**HANDOFF, 'my_state': 'running'}]]
        main, result = self.receive(aihub.SyncBusy('busy', self.lock))
        self.assertIsNone(result); self.assertEqual(main.call_count, 1); self.report.assert_not_called(); self.message.assert_not_called()
        self.pending = [[HANDOFF], []]
        main, _ = self.receive(aihub.SyncBusy('busy', self.lock)); self.report.assert_not_called()

    def test_a_claim_another_client_won_is_not_a_failure(self):
        main, result = self.receive(RuntimeError('That handoff is no longer waiting for this computer'), headless=True)
        self.assertIsNone(result); self.report.assert_not_called(); self.notice.assert_not_called(); self.message.assert_not_called()
        self.assertIn('taken by another AI Hub client', self.err.getvalue())

    def test_a_folder_busy_for_too_long_is_reported_as_failed(self):
        self.lock.write_text(str(os.getpid()))
        with patch.object(aihub, 'BUSY_LIMIT', 0), self.assertRaisesRegex(RuntimeError, 'stayed busy'):
            self.receive(aihub.SyncBusy('busy', self.lock), headless=True)
        self.assertEqual(self.report.call_args.args[:2], ('h1', 'failed')); self.notice.assert_called_once()

    def test_other_failures_still_report_at_once(self):
        with self.assertRaisesRegex(RuntimeError, 'disk full'): self.receive(RuntimeError('disk full'), headless=True)
        self.assertEqual(self.report.call_args.args[:2], ('h1', 'failed'))


if __name__ == '__main__':
    unittest.main()
