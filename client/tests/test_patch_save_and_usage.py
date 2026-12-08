"""Client aihub-1.34.0 (hub 1.81.0): a change a board run could not save itself is saved from its hub-changes.patch (aihubclient/hub_patch.py,
tasks), and this computer's own usage stats say which agent ran out and tell the hub (aihubclient/usage_here.py, the switch's continuation
prompt). No network, no real agents."""
import contextlib
import io
import json
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aihub
import modelswitch
from aihubclient import hub_patch, tasks, usage_here

GIT = """diff --git a/src/app.py b/src/app.py
index 1111111..2222222 100644
--- a/src/app.py
+++ b/src/app.py
@@ -1,3 +1,3 @@
 first
--- a line that starts with two dashes
+changed
 last
diff --git a/docs/new.md b/docs/new.md
new file mode 100644
--- /dev/null
+++ b/docs/new.md
@@ -0,0 +1,2 @@
+# New
+no newline at the end
\\ No newline at end of file
diff --git a/old.txt b/old.txt
deleted file mode 100644
--- a/old.txt
+++ /dev/null
@@ -1 +0,0 @@
-bye
diff --git a/empty.txt b/empty.txt
new file mode 100644
index 0000000..e69de29
"""


class Hub:
    """Stands in for aihub: its api answers each operation from a table and records every call."""
    def __init__(self, answers, folder):
        self.answers, self.calls = answers, []
        self.CONFIG = folder / 'config.json'
        self.logged = []

    def api(self, op, _retries=True, _timeout=60, **args):
        self.calls.append((op, args))
        value = self.answers.get(op)
        if isinstance(value, Exception):
            raise value
        return value(**args) if callable(value) else value

    def ops(self, name):
        return [a for op, a in self.calls if op == name]

    def log(self, text):
        self.logged.append(text)

    load = staticmethod(aihub.load)


class SplitTests(unittest.TestCase):
    def test_a_git_diff_becomes_one_edit_per_file(self):
        edits = hub_patch.split(GIT)
        self.assertEqual([e['path'] for e in edits], ['src/app.py', 'docs/new.md', 'old.txt', 'empty.txt'])
        self.assertIn('--- a line that starts with two dashes\n+changed\n', edits[0]['diff'])  # a removed line is no file header
        self.assertEqual(edits[1], {'path': 'docs/new.md', 'content': '# New\nno newline at the end'})
        self.assertEqual(edits[2], {'path': 'old.txt', 'delete': True})
        self.assertEqual(edits[3], {'path': 'empty.txt', 'content': ''})

    def test_diff_u_output_and_windows_line_endings(self):
        edits = hub_patch.split('--- notes.txt\t2026-12-01 10:00\n+++ notes.txt\t2026-12-02 10:00\n@@ -1 +1 @@\n-old\r\n+new\r\n')
        self.assertEqual(edits, [{'path': 'notes.txt', 'diff': '--- a/notes.txt\n+++ b/notes.txt\n@@ -1 +1 @@\n-old\r\n+new\r\n'}])

    def test_what_cannot_be_saved_this_way_is_refused_whole(self):
        refused = {
            'outside the project': '--- a/../etc/passwd\n+++ b/../etc/passwd\n@@ -1 +1 @@\n-a\n+b\n',
            'absolute': '--- /etc/hosts\n+++ /etc/hosts\n@@ -1 +1 @@\n-a\n+b\n',
            'drive letter': '--- C:/x.txt\n+++ C:/x.txt\n@@ -1 +1 @@\n-a\n+b\n',
            'rename': 'diff --git a/a.txt b/b.txt\nsimilarity index 90%\nrename from a.txt\nrename to b.txt\n',
            'binary': 'diff --git a/i.png b/i.png\nindex 1..2 100644\nBinary files a/i.png and b/i.png differ\n',
            'cut short': '--- a/x\n+++ b/x\n@@ -1,3 +1,3 @@\n a\n',
            'quoted path': '--- "a/sp ace"\n+++ "b/sp ace"\n@@ -1 +1 @@\n-a\n+b\n',
            'empty': '   \n',
            'twice': '--- a/x\n+++ b/x\n@@ -1 +1 @@\n-a\n+b\n--- a/x\n+++ b/x\n@@ -2 +2 @@\n-c\n+d\n',
        }
        for why, text in refused.items():
            with self.subTest(why), self.assertRaises(hub_patch.PatchError):
                hub_patch.split(text)


class SaveTests(unittest.TestCase):
    def setUp(self):
        self.temp = Path(tempfile.mkdtemp())
        self.folder = self.temp / 'tasks' / 'b1'
        self.folder.mkdir(parents=True)
        self.hub = Hub({'list_projects': [{'id': 'p', 'revision': 12}], 'patch_files': {'revision': 13, 'merged_over': 12}}, self.temp)
        stack = contextlib.ExitStack(); self.addCleanup(stack.close)
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        stack.enter_context(patch.object(tasks.socket, 'gethostname', return_value='server'))

    def test_the_note_beside_the_patch_gives_its_base_and_summary(self):
        (self.folder / 'hub-changes.patch').write_text(GIT, encoding='utf-8')
        (self.folder / 'hub-changes.json').write_text(json.dumps({'base_revision': '11', 'summary': 'Source adapters'}), encoding='utf-8')
        hub_patch.save(self.hub, 'p', self.folder / 'hub-changes.patch', event_id='task-b1', device='server')
        sent = self.hub.ops('patch_files')[0]
        self.assertEqual((sent['base_revision'], sent['summary'], sent['merge'], sent['event_id']), (11, 'Source adapters', True, 'task-b1'))
        self.assertEqual(len(sent['edits']), 4)
        self.assertFalse(self.hub.ops('list_projects'))

    def test_without_a_note_it_goes_on_the_latest_revision_and_a_dry_run_saves_nothing(self):
        (self.folder / 'hub-changes.patch').write_text(GIT, encoding='utf-8')
        hub_patch.save(self.hub, 'p', self.folder / 'hub-changes.patch', dry_run=True)
        sent = self.hub.ops('patch_files')[0]
        self.assertEqual(sent['base_revision'], 12)
        self.assertTrue(sent['dry_run'])
        self.assertNotIn('event_id', sent)

    def test_a_board_run_that_left_a_patch_has_it_saved_and_says_so(self):
        (self.folder / 'hub-changes.patch').write_text(GIT, encoding='utf-8')
        line = tasks._hub_save(self.hub, {'id': 'b1', 'project': 'p'}, self.folder)
        self.assertIn('revision 13', line)
        self.assertEqual(self.hub.ops('patch_files')[0]['event_id'], 'task-b1')

    def test_no_project_no_save_and_another_patch_is_only_pointed_out(self):
        (self.folder / 'hub-changes.patch').write_text(GIT, encoding='utf-8')
        self.assertEqual(tasks._hub_save(self.hub, {'id': 'b1', 'project': ''}, self.folder), '')
        (self.folder / 'hub-changes.patch').unlink()
        (self.folder / 'adapters.patch').write_text(GIT, encoding='utf-8')
        line = tasks._hub_save(self.hub, {'id': 'b1', 'project': 'p'}, self.folder)
        self.assertIn('aihub.py task save --id b1 --file adapters.patch', line)
        self.assertFalse(self.hub.ops('patch_files'))

    def test_a_refused_save_keeps_the_patch_and_says_how_to_try_again(self):
        self.hub.answers['patch_files'] = RuntimeError('Git link: nothing saved.')
        (self.folder / 'hub-changes.patch').write_text(GIT, encoding='utf-8')
        line = tasks._hub_save(self.hub, {'id': 'b1', 'project': 'p'}, self.folder)
        self.assertIn('Git link: nothing saved.', line)
        self.assertIn('aihub.py task save --id b1', line)
        self.assertTrue((self.folder / 'hub-changes.patch').exists())

    def test_task_save_by_hand_takes_the_only_patch_and_the_tasks_project(self):
        (self.folder / 'deal-desk.patch').write_text(GIT, encoding='utf-8')
        self.hub.answers['prompt_handoff_get'] = {'id': 'b1', 'project': ''}
        with self.assertRaises(SystemExit):
            tasks.save_left(self.hub, 'b1')   # an older board task names no project
        out = tasks.save_left(self.hub, 'b1', project='p', base=11)
        self.assertIn('Saved deal-desk.patch on the project as revision 13', out)
        self.assertEqual(self.hub.ops('patch_files')[0]['base_revision'], 11)


class UsageTests(unittest.TestCase):
    def setUp(self):
        self.temp = Path(tempfile.mkdtemp())
        (self.temp / 'config.json').write_text('{}', encoding='utf-8')
        self.now = time.time()
        self.hub = Hub({'usage_limit_hit': {'saved': True, 'counts': 'claude counts as out of usage on every computer'}}, self.temp)
        self.ms = types.SimpleNamespace(STATE_DIR=self.temp, LOW_DIR=self.temp / 'low', STATE_FILE=self.temp / 'switch-state.json', aihub=self.hub,
                                        load_config=lambda: {'switch_on': ['usage']},
                                        out_of_usage=lambda conf, reason: reason == 'rate_limit' or reason.endswith('% left'))

    def write(self, name, data):
        (self.temp / name).write_text(json.dumps(data), encoding='utf-8')

    def test_the_stats_say_who_ran_out_and_until_when(self):
        reset = self.now + 7200
        self.write('usage-left.json', {'at': self.now - 60, 'sent': {'five_hour': 0.0},
                                       'meters': {'five_hour': {'left': 0.0, 'resets_at': reset}, 'seven_day': {'left': 40.0, 'resets_at': None}}})
        self.write('switch-state.json', {
            'k1': {'at': self.now - 300, 'from': 'codex', 'reason': 'rate_limit', 'origin': {'agent': 'codex', 'back_at': self.now + 3600}},
            'k2': {'at': self.now - 300, 'from': 'opencode', 'reason': 'manual switch'}})
        found = usage_here.stats(self.ms, now=self.now)
        self.assertEqual((found['claude']['out'], found['claude']['resets_at']), (True, reset))
        self.assertEqual((found['codex']['out'], found['codex']['resets_at']), (True, self.now + 3600))
        self.assertFalse(found['opencode']['out'])   # switched by choice
        self.assertEqual(usage_here.stats(self.ms, 'gemini', now=self.now), {})

    def test_old_meters_and_passed_resets_say_nothing_about_now(self):
        self.write('usage-left.json', {'at': self.now - 2 * 3600, 'meters': {'five_hour': {'left': 0.0, 'resets_at': self.now + 600}}})
        self.write('switch-state.json', {'k': {'at': self.now - 9000, 'from': 'codex', 'reason': 'rate_limit', 'origin': {'agent': 'codex', 'back_at': self.now - 60}}})
        found = usage_here.stats(self.ms, now=self.now)
        self.assertFalse(found['claude']['out'])
        self.assertFalse(found['codex']['out'])

    def test_report_tells_the_hub_and_an_older_hub_still_hears_of_it(self):
        line = usage_here.report(self.ms, 'claude', self.now + 600, {'five_hour': {'left': 0.0, 'resets_at': self.now + 600}})
        self.assertIn('every computer', line)
        sent = self.hub.ops('usage_limit_hit')[0]
        self.assertEqual((sent['agent'], sent['resets_at'], sent['meters']['five_hour']['left']), ('claude', self.now + 600, 0.0))
        self.hub.answers['usage_limit_hit'] = RuntimeError('Unknown operation')
        self.hub.answers['usage_report'] = {'saved': True}
        self.assertIn('older than 1.81.0', usage_here.report(self.ms, 'codex'))
        self.assertEqual(self.hub.ops('usage_report')[0], {'agent': 'codex', 'resets': None})

    def test_usage_report_command_reports_only_the_agents_that_are_out(self):
        self.write('switch-state.json', {'k': {'at': self.now - 60, 'from': 'codex', 'reason': 'rate_limit'}})
        args = types.SimpleNamespace(agent='', report=True, json=False)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(usage_here.cmd_usage(self.ms, args), 0)
        self.assertIn('codex: out of usage, reset time unknown', out.getvalue())
        self.assertEqual([a['agent'] for a in self.hub.ops('usage_limit_hit')], ['codex'])
        self.assertEqual(self.hub.ops('usage_limit_hit')[0]['resets_at'], 0)


class ContinuationTests(unittest.TestCase):
    def test_the_agent_that_takes_over_is_asked_to_check_the_stats_and_tell_the_hub(self):
        with patch.object(modelswitch, 'load_config', return_value={'switch_on': ['usage'], 'chain': []}):
            info = {'from': 'claude', 'from_label': 'Claude Code', 'reason': 'rate_limit', 'root': '/w', 'backup': 'saved'}
            text = modelswitch.continuation_prompt(info, Path('/w/.aihub/handoff.md'), False)
            self.assertIn('usage --agent claude --report', text)
            self.assertIn('usage_limit_hit', text)
            chosen = dict(info, reason='manual switch')
            self.assertNotIn('usage_limit_hit', modelswitch.continuation_prompt(chosen, Path('/w/.aihub/handoff.md'), False))
            self.assertNotIn('usage_limit_hit', modelswitch.continuation_prompt(dict(info, **{'from': 'x; rm -rf /'}), Path('/w/n.md'), False))


if __name__ == '__main__':
    unittest.main()
