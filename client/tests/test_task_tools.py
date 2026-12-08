"""The tools a project's owner approved for board work reach a task's folder as Claude Code allow rules, nothing wider (client aihub-1.36.0,
hub 1.87.0). No network, no real agents."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from aihubclient import task_tools


class FakeHub:
    def __init__(self, tools=None, fail=False):
        self.tools, self.fail, self.calls = tools or [], fail, []

    def api(self, op, **args):
        self.calls.append((op, args))
        if self.fail:
            raise RuntimeError("Unknown operation 'project_tools_get'")
        return {'project': args.get('project_id'), 'tools': self.tools}


class TaskToolsTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp()).resolve()
        self.board = {'id': 'h1', 'from_device': 'web', 'project': 'proj-1'}

    def settings(self):
        return json.loads((self.folder / '.claude' / 'settings.local.json').read_text())

    def test_approved_commands_and_mcp_servers_become_narrow_allow_rules(self):
        hub = FakeHub([{'kind': 'command', 'name': 'pytest'}, {'kind': 'command', 'name': 'npm.exe'}, {'kind': 'mcp', 'name': 'github'},
                       {'kind': 'network', 'name': 'pypi.org'}, {'kind': 'credential', 'name': 'API_TOKEN'}])
        self.assertEqual(task_tools.apply(hub, self.board, self.folder), ['Bash(pytest:*)', 'Bash(npm:*)', 'mcp__github'])
        self.assertEqual(hub.calls, [('project_tools_get', {'project_id': 'proj-1'})])
        s = self.settings()
        self.assertEqual(s['permissions']['allow'], ['Bash(pytest:*)', 'Bash(npm:*)', 'mcp__github'])
        self.assertNotIn('defaultMode', s['permissions'])

    def test_shells_wildcards_and_odd_names_never_become_rules(self):
        tools = [{'kind': 'command', 'name': n} for n in ('bash', 'PowerShell', 'sudo', '*', 'rm -rf', 'a;b', '../x', '')]
        tools += [{'kind': 'mcp', 'name': 'x*'}, {'kind': 'other', 'name': 'git'}, 'pytest', {'kind': 'command', 'name': 'git'}]
        self.assertEqual(task_tools.apply(FakeHub(tools), self.board, self.folder), ['Bash(git:*)'])

    def test_only_board_work_for_a_project_asks(self):
        hub = FakeHub([{'kind': 'command', 'name': 'pytest'}])
        for t in ({'id': 'a', 'from_device': 'pc-1', 'project': 'proj-1'}, {'id': 'b', 'from_device': 'web', 'project': ''},
                  {'id': 'c', 'from_device': 'web'}):
            self.assertEqual(task_tools.apply(hub, t, self.folder), [])
        self.assertEqual(hub.calls, [])
        self.assertFalse((self.folder / '.claude').exists())

    def test_an_older_or_unreachable_hub_leaves_the_task_as_before(self):
        self.assertEqual(task_tools.apply(FakeHub(fail=True), self.board, self.folder), [])
        self.assertFalse((self.folder / '.claude').exists())

    def test_a_rerun_takes_the_list_as_it_stands_and_drops_wider_settings(self):
        path = self.folder / '.claude' / 'settings.local.json'
        path.parent.mkdir()
        path.write_text(json.dumps({'permissions': {'allow': ['Bash(*)', 'Bash(uv:*)'], 'defaultMode': 'bypassPermissions'}, 'model': 'x'}))
        self.assertEqual(task_tools.apply(FakeHub([{'kind': 'command', 'name': 'pytest'}]), self.board, self.folder), ['Bash(pytest:*)'])
        s = self.settings()
        self.assertEqual(s['permissions'], {'allow': ['Bash(pytest:*)']})
        self.assertEqual(s['model'], 'x')
        self.assertEqual(task_tools.apply(FakeHub([]), self.board, self.folder), [])
        self.assertEqual(self.settings()['permissions'], {'allow': []})


if __name__ == '__main__':
    unittest.main()
