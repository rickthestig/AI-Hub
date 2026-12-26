"""The receiver keeps its word (client aihub-1.90.0): answers survive an outage, a deploy cut off half way is done again, long jobs run beside
the loop, one bad answer does not end it, failed end-of-turn saves are said and retried, old task folders and logs go. No network."""
import contextlib
import io
import json
import os
import stat
import sys
import tempfile
import time
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aihub
from aihubclient.sync_conflicts import SyncConflict  # noqa: E402
from aihubclient import projects, receiver, receiver_jobs as jobs, receiver_outbox as outbox, receiver_tidy as tidy, save_problems as saves, tasks


def refusal(text, code=400):
    e = RuntimeError(text); e.__cause__ = urllib.error.HTTPError('http://hub', code, text, {}, None)
    return e


def away():
    e = RuntimeError('tasks_report failed after 4 attempts: network error'); e.__cause__ = aihub.TransientError('network error')
    return e


class Stop(BaseException):
    pass


class Base(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.home = Path(d.name).resolve()
        cfg = self.home / 'conf' / 'config.json'; cfg.parent.mkdir()
        cfg.write_text(json.dumps({'url': 'http://127.0.0.1:9', 'token': 'aih_x', 'enrolled': 1}))
        self.logged = []
        self.patch('CONFIG', cfg); self.patch('AGENT_CONFIG', cfg.with_name('agent.json')); self.patch('_NO_ARG', set())
        self.patch('log', lambda *a: self.logged.append(' '.join(map(str, a))))
        self.patch('receiver_notice', lambda text: None)
        receiver.CONF.clear(); jobs._STARTED.clear(); jobs._SILENT.clear()
        self.calls = []

    def patch(self, name, value):
        p = mock.patch.object(aihub, name, value); p.start(); self.addCleanup(p.stop); return value

    def conf(self, **more):
        aihub.save(aihub.AGENT_CONFIG, {'projects': {}, **more})

    def folder(self, name='site', revision=0, **entry):
        root = self.home / name; (root / '.aihub').mkdir(parents=True, exist_ok=True)
        aihub.save(root / '.aihub' / 'state.json', {'project': name, 'revision': revision, 'manifest': {}})
        conf = aihub.agent_config(); conf['projects'][name] = {'dir': str(root), **entry}; aihub.save(aihub.AGENT_CONFIG, conf)
        return root

    def loop(self, api, rounds=1):
        """agent_loop for `rounds` looks, with nothing but the queue in it."""
        n = [0]

        def rest(hub, seconds):
            n[0] += 1; self.rested = getattr(self, 'rested', []) + [seconds]
            if n[0] >= rounds:
                raise Stop()
        with mock.patch.object(aihub, 'api', side_effect=api), mock.patch.object(jobs, 'rest', rest), contextlib.ExitStack() as st:
            for name in ('announce_handoffs', 'announce_tasks', 'show_alerts', 'sync_skills', 'device_info', 'report_agent_models', 'agent_keys_ensure',
                         'signing_register', 'report_conversations', 'report_local_ai', 'report_docker_stacks', 'report_secrets', 'backups_auto', 'worker_stack_tick'):
                st.enter_context(mock.patch.object(aihub, name))
            with self.assertRaises(Stop):
                receiver.agent_loop(aihub.HERE, interval=30)


class CheckInTests(Base):
    def test_a_check_in_passes_on_the_hubs_version(self):
        for answer, want in (({'hub': '1.268.0'}, {'version': '1.268.0'}), ({}, {})):   # an older hub does not say it
            told = []
            with mock.patch.object(receiver, 'contextlib', contextlib), mock.patch.object(aihub, 'report_undo', lambda: told.append(aihub.report_agent_models.call_args.kwargs)):
                self.loop(lambda op, *a, **k: dict(answer) if op == 'device_register' else [])
            self.assertEqual(told, [want])


class OutboxTests(Base):
    def test_an_answer_survives_an_outage_and_is_readable_only_here(self):
        with mock.patch.object(aihub, 'api', side_effect=away()):
            self.assertEqual(outbox.send(aihub.HERE, outbox.keep(aihub.HERE, 'answer', 'h1', 'private words')), 'waiting')
        [path] = (aihub.CONFIG.parent / 'unsent').iterdir()
        if os.name != 'nt':
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600); self.assertEqual(stat.S_IMODE(path.parent.stat().st_mode), 0o700)
        with mock.patch.object(aihub, 'api') as api:
            outbox.resend(aihub.HERE); outbox.resend(aihub.HERE)
        api.assert_called_once_with('prompt_handoff_reply', handoff_id='h1', reply='private words', _retries=False)
        self.assertEqual(list((aihub.CONFIG.parent / 'unsent').iterdir()), [])

    def test_the_maker_has_first_try_and_a_race_is_not_a_refusal(self):
        item = outbox.keep(aihub.HERE, 'answer', 'h1', 'x')
        with mock.patch.object(aihub, 'api') as api:
            outbox.resend(aihub.HERE); api.assert_not_called()   # the process that made it is sending it now
        outbox.drop(aihub.HERE, 'answer', 'h1')
        with mock.patch.object(aihub, 'api', side_effect=refusal('That prompt handoff already has an answer')):
            self.assertEqual(outbox.send(aihub.HERE, item), 'sent')

    def test_a_refused_answer_stays_in_its_task_folder(self):
        folder = aihub.CONFIG.parent / 'tasks' / 'h1'; folder.mkdir(parents=True)
        with mock.patch.object(aihub, 'api', side_effect=refusal('Task lease expired or revoked')):
            self.assertEqual(outbox.send(aihub.HERE, outbox.keep(aihub.HERE, 'answer', 'h1', 'work')), 'refused')
        self.assertEqual((folder / 'answer.txt').read_text(), 'work'); self.assertIsNone(outbox.get(aihub.HERE, 'answer', 'h1'))
        for error in (refusal('Every agent is stopped: cannot claim'), refusal('server error', 500), refusal('key paused', 403), away()):
            self.assertFalse(outbox.refused(aihub.HERE, error), error)

    def test_bounded(self):
        with mock.patch.object(outbox, 'KEEP_ITEMS', 3):
            for i in range(6):
                outbox.keep(aihub.HERE, 'task', f't{i}', 'x', 'done'); time.sleep(0.01)
        self.assertEqual(sorted(p.stem for p in outbox.folder(aihub.HERE).iterdir()), ['task-t3', 'task-t4', 'task-t5'])
        self.assertTrue(outbox._path(aihub.HERE, 'task', '../../evil').parent == outbox.folder(aihub.HERE))

    def test_a_batch_goes_on_after_a_report_fails_and_a_job_offered_again_does_not_run_twice(self):
        self.conf(); ran, sent, down, offers = [], [], [True], [[self.task('a'), self.task('b')], [self.task('b')], []]

        def api(op, **kw):
            if op == 'tasks_claim': return offers.pop(0)
            if op == 'tasks_report':
                if down[0]: raise away()
                if kw['task_id'] == 'b' and offers: raise refusal('No such running task for this device')   # the hub put it back in its queue
                sent.append((kw['task_id'], kw['status']))
            return {}

        def handle(task, conf): ran.append(task['id']); return 'done', 'ok'
        with mock.patch.object(aihub, 'handle_task', side_effect=handle):
            offers.append([]); self.loop(api)
            self.assertEqual(ran, ['a', 'b']); self.assertEqual(sent, [])
            down[0] = False; offers[:] = [[self.task('b')], []]
            real = outbox.send

            def after(hub, item, retries=True):   # the hub offers b again before it takes b's answer
                if item['id'] == 'b' and retries: offers.clear()
                return real(hub, item, retries)
            with mock.patch.object(outbox, 'send', side_effect=after): self.loop(api)
        self.assertEqual(ran, ['a', 'b']); self.assertEqual(sent, [('a', 'done'), ('b', 'done')])

    @staticmethod
    def task(id, kind='sync', **kw): return {'id': id, 'kind': kind, 'name': '', 'project': 'elsewhere', 'revision': 1, **kw}

    def test_a_finished_quick_task_is_not_run_or_asked_again(self):
        self.conf(tasks={'mode': 'auto', 'from': ['*']}); outbox.keep(aihub.HERE, 'answer', 'h1', 'the answer', hold=0)
        with mock.patch.object(aihub, 'api', return_value={'waiting': [{'id': 'h1', 'from_device': 'x'}], 'now': 5}), mock.patch.object(aihub, 'receiver_spawn') as spawn:
            tasks.poll(aihub.HERE, {}); spawn.assert_not_called()
        with mock.patch.object(aihub, 'api') as api, mock.patch.object(tasks, '_run') as run:
            self.assertTrue(tasks.run(aihub.HERE, 'h1')); run.assert_not_called(); self.assertEqual(api.call_args.kwargs['reply'], 'the answer')


class LoopTests(Base):
    def test_a_page_that_is_not_json_is_an_outage(self):
        class Page(io.BytesIO):
            def __exit__(self, *a): pass
        for body in (b'<html>back soon</html>', b'{"half', b'\xff\xfe'):
            with mock.patch.object(aihub.urllib.request, 'urlopen', return_value=Page(body)), self.assertRaises(aihub.TransientError):
                aihub._open('x', 5)

    def test_no_fault_ends_the_loop_and_it_is_logged_once(self):
        self.conf()

        def api(op, **kw):
            if op == 'tasks_claim': raise TypeError('a bad answer')
            return {}
        self.loop(api, rounds=4)
        self.assertEqual(sum('a bad answer' in x for x in self.logged), 1); self.assertEqual(self.rested, [30, 60, 120, 240])

    def test_stop_signals_still_stop_it(self):
        self.conf()
        for stop in (KeyboardInterrupt, SystemExit):
            with mock.patch.object(aihub, 'announce_handoffs', side_effect=stop), mock.patch.object(aihub, 'api', return_value={}), self.assertRaises(stop):
                receiver.agent_loop(aihub.HERE, interval=5)

    def test_a_damaged_agent_json_keeps_the_last_good_settings_and_is_not_written_over(self):
        self.conf(handoffs={'mode': 'off'}); self.assertEqual(aihub.receiver_options()['mode'], 'off')
        for bad in ('{"projects":', '', '{"other": 1}'):
            aihub.AGENT_CONFIG.write_text(bad)
            self.assertEqual(aihub.receiver_options()['mode'], 'off')
            with self.assertRaises(RuntimeError): aihub.apply_modes({'handoffs': 'auto'})
            self.assertEqual(aihub.AGENT_CONFIG.read_text(), bad)
        self.assertTrue(any('last good settings' in x for x in self.logged))
        self.conf(handoffs={'mode': 'auto'}); self.assertEqual(aihub.receiver_options()['mode'], 'auto')
        aihub.AGENT_CONFIG.unlink(); self.assertEqual(aihub.receiver_options(), {})   # taken away on purpose: nothing of it stays in force


class AfterPullTests(Base):
    """The commands after a pull (a deploy): done again by the next sync of the same revision until they succeed."""
    def setUp(self):
        super().setUp(); self.root = self.folder(after_pull=[['deploy']], revision=4)

    def sync(self, ran, revision=5, ok=True, pull=None):
        def do_pull(root, revision=None):
            state = aihub.load(root / '.aihub' / 'state.json')
            if pull: raise pull
            aihub.save(root / '.aihub' / 'state.json', {**state, 'revision': max(state['revision'], 5)})

        def commands(cmds, cwd, **kw):
            if isinstance(ok, BaseException): raise ok
            ran.append('deploy'); return ok, 'out'
        with mock.patch.object(aihub, 'pull', do_pull), mock.patch.object(aihub, 'run_commands', commands):
            return aihub.handle_task({'id': 't', 'kind': 'sync', 'name': '', 'project': 'site', 'revision': revision}, aihub.agent_config())

    def test_a_failed_deploy_is_done_again_and_a_good_one_is_not(self):
        ran = []
        self.assertEqual(self.sync(ran, ok=False)[0], 'failed')
        status, out = self.sync(ran); self.assertEqual(status, 'done'); self.assertTrue(out.startswith('Pulled revision 5 -> 5'), out)   # what the hub reads as live
        self.assertEqual(self.sync(ran), ('done', 'Already at revision 5')); self.assertEqual(ran, ['deploy'] * 2)

    def test_a_deploy_cut_off_half_way_is_done_again(self):
        ran = []
        with self.assertRaises(Stop): self.sync(ran, ok=Stop())
        self.assertEqual(self.sync(ran)[0], 'done'); self.assertEqual(ran, ['deploy'])

    def test_no_surprise_deploy_after_an_update_a_refused_pull_or_a_save_from_this_folder(self):
        ran = []
        self.assertEqual(self.sync(ran, revision=4), ('done', 'Already at revision 4'))   # no marker: an existing folder owes nothing
        with self.assertRaises(RuntimeError): self.sync(ran, pull=RuntimeError('Local edits would be overwritten'))
        state = aihub.load(self.root / '.aihub' / 'state.json'); aihub.save(self.root / '.aihub' / 'state.json', {**state, 'revision': 6})   # its own push
        self.assertEqual(self.sync(ran, revision=6)[1], 'Already at revision 6'); self.assertEqual(ran, [])


class Proc:
    def __init__(self, code=None): self.code = code
    def poll(self): return self.code


class JobTests(Base):
    def setUp(self):
        super().setUp(); self.started = []
        self.patch('receiver_spawn', lambda argv: self.started.append(argv[-1]) or Proc())
        self.root = self.folder('one', after_pull=[['x']]); self.folder('two')

    def job(self, id, kind='run', project='one'):
        task = {'id': id, 'kind': kind, 'name': 'n', 'project': project, 'revision': 1}
        self.assertTrue(jobs.is_long(aihub.HERE, task, aihub.agent_config()))
        jobs.add(aihub.HERE, task, jobs.key_of(task, aihub.agent_config())); time.sleep(0.002)

    def running(self, id): jobs._file(aihub.HERE, id, '.run').write_text(str(os.getpid()))
    def done(self, id): jobs.forget(aihub.HERE, id)

    def test_one_command_job_at_a_time_a_watch_beside_it_and_never_two_in_one_folder(self):
        self.job('w1', 'deploy_observe'); self.job('d1', 'sync'); self.job('a2', 'run', 'two'); self.job('a3', 'run', 'two')
        jobs.tick(aihub.HERE); self.assertEqual(self.started, ['w1', 'a2'])   # d1 waits for the watch of its folder and holds nobody else up
        for id in self.started: self.running(id)
        jobs.tick(aihub.HERE); self.assertEqual(self.started, ['w1', 'a2'])
        self.done('w1'); jobs.tick(aihub.HERE); self.assertEqual(self.started, ['w1', 'a2'])   # one job with commands at a time on this computer
        self.done('a2'); jobs.tick(aihub.HERE); self.assertEqual(self.started, ['w1', 'a2', 'd1'])   # in the hub's order
        self.running('d1'); self.done('d1'); jobs.tick(aihub.HERE); self.assertEqual(self.started[-1], 'a3')

    def test_a_plain_sync_stays_in_the_loop_unless_its_folder_is_busy(self):
        task = {'id': 's1', 'kind': 'sync', 'name': '', 'project': 'two', 'revision': 1}; conf = aihub.agent_config()
        self.assertFalse(jobs.is_long(aihub.HERE, task, conf)); self.job('a2', 'run', 'two'); self.assertTrue(jobs.is_long(aihub.HERE, task, conf))
        self.assertFalse(jobs.is_long(aihub.HERE, {**task, 'id': '../x', 'kind': 'run'}, conf)); self.assertFalse(jobs.is_long(aihub.HERE, {**task, 'kind': 'update'}, conf))

    def test_a_new_receiver_leaves_a_live_job_alone_and_forgets_a_dead_one(self):
        self.job('a1'); self.job('a2', 'run', 'two'); jobs.tick(aihub.HERE); self.running('a1'); jobs._STARTED.clear()   # the receiver restarted
        self.assertEqual([j['id'] for j in jobs.tick(aihub.HERE)], ['a1', 'a2']); self.assertEqual(self.started, ['a1'])
        path = jobs._file(aihub.HERE, 'a1', '.run'); old = time.time() - 1000; os.utime(path, (old, old)); clock = [100.0]
        with mock.patch.object(jobs.time, 'monotonic', lambda: clock[0]):
            jobs.tick(aihub.HERE); self.assertTrue(path.exists())   # it may only have woken from sleep
            clock[0] += jobs.STALE + 1; self.assertEqual([j['id'] for j in jobs.tick(aihub.HERE)], ['a2'])
        self.assertEqual(self.started, ['a1', 'a2'])

    def test_the_loop_hands_long_work_out_and_tells_the_hub_what_still_runs(self):
        asked = []

        def api(op, **kw):
            if op == 'tasks_claim':
                asked.append(kw)
                return [{'id': 'a1', 'kind': 'run', 'name': 'n', 'project': 'one', 'revision': 1}]   # an older hub's second offer included
            return {}
        with mock.patch.object(aihub, 'handle_task') as handle:
            self.loop(api, rounds=2); handle.assert_not_called()
        self.assertEqual(asked, [{}, {'running': ['a1']}]); self.assertEqual(self.started, ['a1'])

    def test_an_older_hub_is_asked_for_nothing_new_near_its_30_minutes(self):
        self.job('a1'); here = jobs.tick(aihub.HERE); self.assertTrue(jobs.room(aihub.HERE, here)); aihub._NO_ARG.add(('tasks_claim', 'running'))
        self.assertTrue(jobs.room(aihub.HERE, here)); here[0]['added'] -= jobs.OLD_HUB + 1; self.assertFalse(jobs.room(aihub.HERE, here))
        aihub._NO_ARG.clear(); self.assertTrue(jobs.room(aihub.HERE, here)); self.assertFalse(jobs.room(aihub.HERE, here * jobs.MOST))

    def test_the_job_itself_reports_and_clears_up(self):
        self.job('a1')
        with mock.patch.object(aihub, 'handle_task', side_effect=RuntimeError('broke')), mock.patch.object(aihub, 'api', side_effect=away()):
            self.assertTrue(jobs.run(aihub.HERE, 'a1'))
        self.assertEqual(jobs.listed(aihub.HERE), []); item = outbox.get(aihub.HERE, 'task', 'a1'); self.assertEqual((item['state'], item['text']), ('failed', 'broke'))
        self.job('a2'); self.running('a2')
        with mock.patch.object(aihub, 'handle_task') as handle:
            self.assertFalse(jobs.run(aihub.HERE, 'a2')); handle.assert_not_called()   # another process has it

    def test_a_job_whose_process_never_starts_is_reported(self):
        self.patch('receiver_spawn', lambda argv: self.started.append(argv[-1]) or Proc(1)); self.job('a1')
        with mock.patch.object(aihub, 'api') as api:
            for _ in range(jobs.STARTS + 2):
                jobs.tick(aihub.HERE); jobs._STARTED.clear()
        self.assertEqual(len(self.started), jobs.STARTS); self.assertEqual(api.call_args.kwargs['status'], 'failed'); self.assertEqual(jobs.listed(aihub.HERE), [])


class SaveProblemTests(Base):
    def setUp(self):
        super().setUp(); self.root = self.folder(); aihub.remember_folder(self.root); self.told = []; self.up = True; self.pushed = []; self.error = None
        self.patch('AGENT_KEY_FOR', '')

        def api(op, **kw):
            if op == 'agent_status_report':
                if not self.up: raise away()
                self.told.append((kw['state'], kw.get('save_problem')))
            return {}

        def push(root, *args):
            aihub.HERE.SAVE_LEFT_OUT = dict(getattr(self, 'left', {}))
            if self.error: raise self.error
            self.pushed.append((aihub.AGENT_KEY_FOR, args))
        self.patch('api', api); self.patch('push_merging', push); self.patch('report_tokens', lambda *a, **k: None)
        self.patch('SAVE_LEFT_OUT', {})

    def stop(self, session='s1'):
        aihub.hook('claude', {'cwd': str(self.root), 'session_id': session, 'last_assistant_message': 'All done'})

    def problem(self): return saves.read(aihub.HERE, self.root)

    def test_the_reason_names_no_path_of_this_computer_and_keeps_its_slashes(self):
        said = RuntimeError(f'Another sync is running (see {self.root}/.aihub/sync.lock).')
        for home in ('/', str(self.root.parent)):   # a service or a container can have / as its home
            with mock.patch.object(Path, 'home', return_value=Path(home)):
                self.assertEqual(saves.why(self.root, said), 'Another sync is running (see .aihub/sync.lock).')

    def test_said_once_the_hub_answers_retried_as_the_agent_and_cleared(self):
        self.error, self.up = RuntimeError(f'Another sync is running (see {self.root}/.aihub/sync.lock).'), False
        with self.assertRaises(RuntimeError): self.stop()
        rec = self.problem(); self.assertEqual(rec['why'], 'Save failed: Another sync is running (see .aihub/sync.lock).'); self.assertFalse(rec['told'])
        self.up = True; self.assertEqual(saves.due(aihub.HERE), []); self.assertEqual(self.told, [('stopped', rec['why'])])   # told; its next try is a minute off
        saves.due(aihub.HERE); self.assertEqual(len(self.told), 1)
        aihub.save(self.root / '.aihub' / saves.FILE, {**self.problem(), 'next': 0}); self.assertEqual(saves.due(aihub.HERE), [self.root])
        saves.again(aihub.HERE, self.root); self.assertEqual(self.problem()['tries'], 2); self.assertEqual(len(self.told), 1)   # still the same: not said again
        self.error = None; saves.again(aihub.HERE, self.root)
        self.assertEqual(self.pushed, [('claude', ('All done', '', '', 'claude', ''))]); self.assertEqual(self.told[-1], ('stopped', '')); self.assertIsNone(self.problem())
        self.assertEqual(aihub.AGENT_KEY_FOR, '')

    def test_not_while_an_agent_is_at_work_there(self):
        self.error = RuntimeError('x')
        with self.assertRaises(RuntimeError): self.stop()
        aihub.save(self.root / '.aihub' / saves.FILE, {**self.problem(), 'next': 0})
        aihub.report_status(self.root, 'claude', 'working', 's2', 'next thing'); self.assertEqual(saves.due(aihub.HERE), [])
        self.error = None; saves.again(aihub.HERE, self.root); self.assertEqual(self.pushed, [])

    def test_a_good_turn_costs_no_extra_call_and_a_cut_off_save_counts(self):
        self.stop(); self.assertEqual(self.told, [('stopped', None)]); self.assertIsNone(self.problem())
        self.error = Stop()   # killed half way
        with self.assertRaises(Stop): self.stop()
        self.assertEqual(self.problem()['state'], 'saving'); self.assertEqual(saves.due(aihub.HERE), [])
        aihub.save(self.root / '.aihub' / saves.FILE, {**self.problem(), 'at': time.time() - aihub.HOOK_TIMEOUT - 100}); saves.due(aihub.HERE)
        self.assertIn('cut off', self.problem()['why'])

    def test_a_save_that_waits_for_a_choice_is_said_and_not_retried(self):
        def waits(*a, **k): raise SyncConflict('choose', ['plan.md', 'b.txt'], 7)
        self.patch('push_merging', waits)
        for _ in range(2):
            with self.assertRaises(SyncConflict): saves.save_turn(aihub.HERE, self.root, 'claude', 'claude', 's1', ('x', '', '', 'claude', ''))
        self.assertEqual([t[1] for t in self.told if t[1]], ['Changed here and on the hub, waiting for a choice (the rest is saved): plan.md, b.txt'])
        self.assertEqual(self.problem()['state'], 'left_out'); self.assertEqual(saves.due(aihub.HERE), [])

    def test_a_file_left_out_is_named_and_not_retried(self):
        self.left = {'video.mp4': 'File is 21.0 MiB'}; self.stop(); self.stop()
        self.assertEqual([t for t in self.told if t[1]], [('stopped', 'Saved, but without video.mp4 (File is 21.0 MiB)')]); self.assertEqual(saves.due(aihub.HERE), [])
        self.left = {}; self.stop(); self.assertEqual(self.told[-1], ('stopped', '')); self.assertIsNone(self.problem())


class ScanTests(Base):
    """One file that cannot be saved is left out, named, and never read as a deletion."""
    def push(self, **kw):
        sent = {}

        def send(root, record): sent.update(record); return {'revision': 2}
        with mock.patch.object(aihub, 'api', return_value={}), mock.patch.object(aihub, 'api_opt', return_value={'revision': 1, 'manifest': self.base}), mock.patch.object(aihub, 'send_checkpoint', send), contextlib.redirect_stdout(io.StringIO()) as out:
            aihub.push(self.root, 'x', **kw)
        return sent, out.getvalue()

    def setUp(self):
        super().setUp(); self.root = self.folder(revision=1); (self.root / 'app.py').write_text('2'); self.patch('MAX_FILE', 100); self.patch('SAVE_LEFT_OUT', {})
        self.base = {'app.py': '0' * 64, 'big.bin': '1' * 64, 'dir/in.txt': '2' * 64}
        aihub.save(self.root / '.aihub' / 'state.json', {'project': 'site', 'revision': 1, 'manifest': self.base})
        (self.root / 'dir').mkdir(); (self.root / 'dir' / 'in.txt').write_text('x'); (self.root / 'big.bin').write_bytes(b'x' * 101)

    def test_too_large(self):
        with self.assertRaisesRegex(RuntimeError, 'limit'): self.push(only=['big.bin'])
        (self.root / 'new.bin').write_bytes(b'x' * 200); sent, out = self.push()
        self.assertEqual((sorted(sent['changed']), sent['deleted']), (['app.py', 'dir/in.txt'], [])); self.assertIn('big.bin', sent['ignored'])   # still on the hub: this folder only stops following it
        self.assertNotIn('new.bin', sent['manifest']); self.assertIn('Left out: big.bin (', out); self.assertNotIn('Now ignored', out); self.assertIn('new.bin', aihub.SAVE_LEFT_OUT)
        with self.assertRaisesRegex(RuntimeError, 'limit'): aihub.scan(self.root)   # without a place to name them the first one is an error, as before

    def test_unreadable_file_and_folder(self):
        real, walk = aihub.sha256_file, os.walk

        def sha(p):
            if Path(p).name == 'app.py': raise PermissionError(13, 'Permission denied', str(p))
            return real(p)

        def no_dir(top, followlinks=False, onerror=None):
            for base, dirs, files in walk(top):
                if Path(base).name == 'dir': onerror(PermissionError(13, 'no', base)); continue
                yield base, dirs, files
        with mock.patch.object(aihub, 'sha256_file', sha), mock.patch.object(projects.os, 'walk', no_dir):
            found = {}; manifest = aihub.scan(self.root, False, found)
        self.assertEqual(manifest, {}); self.assertEqual(set(found), {'app.py', 'big.bin', 'dir/'})

    @unittest.skipUnless(sys.platform.startswith('linux'), 'file names are bytes only on Linux')
    def test_a_name_that_is_not_utf8(self):
        try: fd = os.open(os.fsencode(self.root) + b'/caf\xe9.txt', os.O_CREAT | os.O_WRONLY)
        except OSError: self.skipTest('this disk takes only UTF-8 names')
        os.close(fd); sent, _ = self.push(); self.assertEqual(set(sent['manifest']), {'app.py', 'dir/in.txt'}); self.assertIn('caf\ufffd.txt', aihub.SAVE_LEFT_OUT); json.dumps(aihub.SAVE_LEFT_OUT).encode()

    def test_sync_never_writes_over_a_file_it_could_not_read(self):
        def remote(theirs): return {'revision': 2, 'manifest': theirs}
        with mock.patch.object(aihub, 'api_opt', return_value=remote({'app.py': aihub.sha256_file(self.root / 'app.py'), 'dir/in.txt': aihub.sha256_file(self.root / 'dir' / 'in.txt'), 'big.bin': '9' * 64})), contextlib.redirect_stdout(io.StringIO()) as out:
            aihub.sync(self.root)
        self.assertIn('Left alone', out.getvalue()); self.assertEqual((self.root / 'big.bin').stat().st_size, 101)
        same = {'app.py': aihub.sha256_file(self.root / 'app.py'), 'dir/in.txt': aihub.sha256_file(self.root / 'dir' / 'in.txt'), 'big.bin': '1' * 64}
        with mock.patch.object(aihub, 'api_opt', return_value={**remote(same), 'revision': 3}), contextlib.redirect_stdout(io.StringIO()):
            aihub.sync(self.root)
        self.assertEqual((self.root / 'big.bin').stat().st_size, 101); self.assertEqual(aihub.load(self.root / '.aihub' / 'state.json')['revision'], 3)


class TidyTests(Base):
    def make(self, name, days, end='answered', **files):
        folder = aihub.CONFIG.parent / 'tasks' / name; folder.mkdir(parents=True)
        for f, text in {'TASK_md': 't', 'run_log': 'r', **files}.items():
            p = folder / f.replace('__', '/').replace('_', '.', 1); p.parent.mkdir(exist_ok=True); p.write_text(text)
        if end: aihub.save(folder / tidy.END, {'state': end})
        at = time.time() - days * 86400
        for p in [*folder.rglob('*'), folder]: os.utime(p, (at, at))

    def left(self):
        with mock.patch.object(tidy, 'KEEP_NEWEST', 1): tidy.tick(aihub.HERE)
        return sorted(p.name for p in (aihub.CONFIG.parent / 'tasks').iterdir())

    def test_what_goes_and_what_stays(self):
        self.conf(); self.make('newest', 1); self.make('fresh', 5); self.make('old', 20); self.make('failed', 20, 'failed'); self.make('failedold', 60, 'failed')
        self.make('unknown', 20, None); self.make('patch', 400, 'answered', **{'hub-changes_patch': 'x'}); self.make('checkout', 400, 'answered', **{'workspace-ab__app_py': 'x'})
        self.make('unsent', 400); outbox.keep(aihub.HERE, 'answer', 'unsent', 'x')
        self.assertEqual(self.left(), ['checkout', 'failed', 'fresh', 'newest', 'patch', 'unknown', 'unsent'])
        self.conf(tasks={'keep_days': 0}); self.assertEqual(len(self.left()), 7)
        self.conf(tasks={'clean_kept_days': 90}); self.assertEqual(self.left(), ['failed', 'fresh', 'newest', 'unknown', 'unsent'])

    def test_a_link_is_never_followed_or_removed(self):
        self.conf(); outside = self.home / 'mine'; outside.mkdir(); (outside / 'keep.txt').write_text('x'); self.make('newest', 1); self.make('old', 400)
        try: (aihub.CONFIG.parent / 'tasks' / 'old' / 'shots').symlink_to(outside); (aihub.CONFIG.parent / 'tasks' / 'link').symlink_to(outside)
        except OSError: self.skipTest('no links here')
        at = time.time() - 400 * 86400; os.utime(aihub.CONFIG.parent / 'tasks' / 'old', (at, at))
        self.assertEqual(self.left(), ['link', 'newest', 'old']); self.assertTrue((outside / 'keep.txt').exists())

    def test_the_log_is_turned_over_with_a_writer_still_open(self):
        log = aihub.CONFIG.with_name('receiver.log')
        with log.open('a', encoding='utf-8') as open_one, mock.patch.object(tidy, 'LOG_MAX', 50):
            for n in range(4):
                open_one.write(f'{n}' * 60); open_one.flush(); self.assertTrue(tidy.rotate(aihub.HERE))
            self.assertFalse(tidy.rotate(aihub.HERE))
            open_one.write('new'); open_one.flush()
        self.assertEqual(log.read_text(), 'new'); self.assertEqual(sorted(p.name for p in log.parent.glob('receiver.log*')), ['receiver.log', 'receiver.log.1', 'receiver.log.2'])
        self.assertEqual(log.with_name('receiver.log.1').read_text()[0], '3')


if __name__ == '__main__':
    unittest.main()
