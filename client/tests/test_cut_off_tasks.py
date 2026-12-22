"""A task whose run was cut off (a power cut, a killed process) is answered as failed once the receiver looks again, and one that still runs in
another process never is (client aihub-1.92.0, aihubclient/task_claims.py). No network."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aihub
from aihubclient import receiver_outbox as outbox, task_agents, task_claims, tasks


def refusal(text, code=400):
    e = RuntimeError(text); e.__cause__ = urllib.error.HTTPError('http://hub', code, text, {}, None)
    return e


def away():
    e = RuntimeError('network error'); e.__cause__ = aihub.TransientError('network error')
    return e


class Off(BaseException):
    """The power goes: nothing after this line runs."""


class CutOffTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); home = Path(d.name).resolve()
        cfg = home / 'conf' / 'config.json'; cfg.parent.mkdir(); cfg.write_text(json.dumps({'url': 'http://127.0.0.1:9', 'token': 'aih_x', 'enrolled': 1}))
        for obj, name, value in ((aihub, 'CONFIG', cfg), (aihub, 'AGENT_CONFIG', cfg.with_name('agent.json')), (aihub, 'log', lambda *a: None),
                                 (aihub, 'receiver_notice', lambda t: None), (aihub, 'receiver_gui_env', lambda: None), (tasks, 'ASKING_DIR', home / 'asking')):
            p = mock.patch.object(obj, name, value); p.start(); self.addCleanup(p.stop)
        self.addCleanup(task_claims._NOTE.clear)
        self.status, self.sent, self.fail, self.task = 'pending', [], None, {'id': 'h1', 'from_device': 'web', 'prompt': 'check it'}

    def api(self, op, _retries=True, _timeout=60, **kw):
        if self.fail:
            raise self.fail
        if op == 'prompt_handoff_get':
            return dict(self.task, status=self.status)
        if op == 'prompt_handoff_claim':
            self.status = 'claimed'; return dict(self.task, status='claimed')
        if op == 'prompt_handoff_reply':
            self.sent.append((kw['handoff_id'], kw.get('failed', False), kw['reply'])); self.status = 'failed' if kw.get('failed') else 'answered'
        return {'waiting': [], 'replies': [], 'now': time.time()}

    def run_task(self, work):
        with mock.patch.object(aihub, 'api', self.api), mock.patch.object(aihub, 'api_opt', lambda op, extra, **kw: self.api(op, **kw)), mock.patch.object(tasks, 'execute', work):
            return tasks.run(aihub.HERE, 'h1')

    def look(self):
        with mock.patch.object(aihub, 'api', self.api), mock.patch.object(aihub, 'api_opt', lambda op, extra, **kw: self.api(op, **kw)):
            tasks.poll(aihub.HERE, {})

    def notes(self):
        d = aihub.CONFIG.with_name('claimed'); return sorted(p.name for p in d.iterdir()) if d.is_dir() else []

    def cut(self):
        def work(*a):
            raise Off()
        with self.assertRaises(Off):
            self.run_task(work)

    def gone(self, **more):
        """The computer is on again: the note's process is of before (its number may belong to another process now)."""
        path = aihub.CONFIG.with_name('claimed') / 'h1.json'; note = json.loads(path.read_text()); note.update(start='another boot:1', **more); aihub.save(path, note)

    def test_a_run_cut_off_is_answered_once_the_receiver_is_back(self):
        self.cut(); self.assertEqual((self.status, self.notes()), ('claimed', ['h1.json']))
        self.look(); self.assertEqual(self.sent, [])   # this very process runs still
        self.gone(); self.fail = away()
        with self.assertRaises(RuntimeError):
            self.look()
        self.assertEqual((self.sent, self.notes()), ([], ['h1.json']))   # the hub is away: next time
        self.fail = None; self.look(); self.look()
        [(tid, failed, text)] = self.sent; self.assertEqual((tid, failed), ('h1', True)); self.assertIn('Cut off:', text)
        self.assertEqual((self.notes(), self.status), ([], 'failed'))

    def test_a_run_that_ends_leaves_no_note_and_an_answered_or_waiting_task_is_left_alone(self):
        self.assertTrue(self.run_task(lambda *a: 'done')); self.assertEqual((self.notes(), self.sent), ([], [('h1', False, 'done')]))
        for status in ('pending', 'answered', 'cancelled', 'expired'):
            self.status = 'pending'; self.cut(); self.gone(); self.status = status; self.sent.clear(); self.look()
            self.assertEqual((self.sent, self.notes()), ([], []), status)
        self.status = 'pending'; self.sent.clear()

        def broken(*a):
            raise RuntimeError('no agent')
        self.assertFalse(self.run_task(broken)); self.assertEqual((self.notes(), len(self.sent)), ([], 1))

    def test_an_answer_that_waits_to_be_sent_is_the_answer(self):
        self.cut(); self.gone(); outbox.keep(aihub.HERE, 'answer', 'h1', 'the real answer'); self.look()
        self.assertEqual((self.sent, self.notes()), ([], [])); self.assertEqual(outbox.get(aihub.HERE, 'answer', 'h1')['text'], 'the real answer')

    def test_board_work_and_leased_claims_are_the_hubs_to_end(self):
        for more in ({'background': True}, {'project': 'p1'}, {'board': True}, {'lease_seconds': 600}):
            self.status = 'pending'; self.task = {'id': 'h1', 'from_device': 'web', 'prompt': 'x', **more}
            self.cut() if 'lease_seconds' not in more else self.run_task(lambda *a: 'ok')
            self.assertEqual(self.notes(), [], more)

    def test_a_board_task_the_hub_names_as_such_only_later_is_not_answered(self):
        """The board writes down which hand-off is its task's just after it sent it. An older hub never says so: answered, as before."""
        for board, answers in ((True, 0), (False, 1)):
            self.status = 'pending'; self.sent.clear(); self.task = {'id': 'h1', 'from_device': 'web', 'prompt': 'x', 'background': False, 'project': ''}
            self.cut(); self.gone()
            if board:
                self.task['board'] = True
            self.look(); self.assertEqual((len(self.sent), self.notes()), (answers, []))

    def test_an_agent_that_outlived_its_run_still_works(self):
        agent = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])
        try:
            self.cut(); self.gone(child=agent.pid, child_start=aihub.process_start(agent.pid))
            self.look(); self.assertEqual(self.sent, [])
        finally:
            agent.kill(); agent.wait()
        self.look(); self.assertEqual(len(self.sent), 1)

    def test_the_agent_is_noted_when_it_starts(self):
        seen = []

        def work(hub, t, opts, ms=None):
            real = aihub.save
            with mock.patch.object(aihub, 'save', lambda path, obj: (seen.append(dict(obj)), real(path, obj))):
                return task_agents.run_agent([sys.executable, '-c', 'print("hello")'], aihub.CONFIG.parent, 1)[1]
        self.assertTrue(self.run_task(work)); self.assertEqual(self.sent[0][2].strip(), 'hello'); self.assertIsInstance(seen[0]['child'], int)
        code, out, err = task_agents.run_agent([sys.executable, '-c', 'import time; time.sleep(60)'], aihub.CONFIG.parent, 0.02)
        self.assertEqual((code, out, err), ('stopped after 0.02 minutes', '', ''))

    @unittest.skipIf(os.name == 'nt', 'POSIX signals')
    def test_a_killed_process_nobody_reaped_counts_as_gone(self):
        dead = subprocess.Popen([sys.executable, '-c', 'pass']); time.sleep(0.1)
        try:
            for _ in range(100):
                if not task_claims._runs(aihub.HERE, dead.pid, ''):
                    break
                time.sleep(0.1)
            if sys.platform.startswith('linux'):
                self.assertFalse(task_claims._runs(aihub.HERE, dead.pid, ''))
        finally:
            dead.wait()
        self.assertTrue(task_claims._runs(aihub.HERE, os.getpid(), aihub.process_start(os.getpid())))


if __name__ == '__main__':
    unittest.main()
