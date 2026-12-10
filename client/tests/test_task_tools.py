"""The tools a project's owner approved for board work reach a task's folder as Claude Code allow rules, nothing wider (client aihub-1.36.0,
hub 1.87.0), and every task here may call the hub's own MCP server (client aihub-1.37.2). Client aihub-1.38.0 (hub 1.98.0): Use tools off
leaves the project's tools out, and folders the owner allowed outside the task's own become read or edit rules. No network, no real agents."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from aihubclient import task_tools

HUB = 'mcp__ai-workspace'


class FakeHub:
    def __init__(self, tools=None, fail=False, access=None):
        self.tools, self.fail, self.calls, self.access = tools or [], fail, [], access

    def api(self, op, **args):
        self.calls.append((op, args))
        if op == 'board_task_access':
            if self.access is None:
                raise RuntimeError("Unknown operation 'board_task_access'")   # a hub older than 1.98.0
            return self.access
        if self.fail:
            raise RuntimeError("Unknown operation 'project_tools_get'")
        return {'project': args.get('project_id'), 'tools': self.tools}


class TaskToolsTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp()).resolve()
        self.home = Path(tempfile.mkdtemp()).resolve()   # no kit.json: the hub's tools are allowed, as on a computer that never opted out
        self.board = {'id': 'h1', 'from_device': 'web', 'project': 'proj-1'}

    def apply(self, hub, t):
        return task_tools.apply(hub, t, self.folder, home=self.home)

    def settings(self):
        return json.loads((self.folder / '.claude' / 'settings.local.json').read_text())

    def opt_out(self, value=False):
        path = self.home / '.config' / 'ai-hub' / 'kit.json'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({'allow_hub_tools': value}))

    def test_approved_commands_and_mcp_servers_become_narrow_allow_rules(self):
        hub = FakeHub([{'kind': 'command', 'name': 'pytest'}, {'kind': 'command', 'name': 'npm.exe'}, {'kind': 'mcp', 'name': 'github'},
                       {'kind': 'network', 'name': 'pypi.org'}, {'kind': 'credential', 'name': 'API_TOKEN'}])
        want = [HUB, 'Bash(pytest:*)', 'Bash(npm:*)', 'mcp__github']
        self.assertEqual(self.apply(hub, self.board), want)
        self.assertEqual(hub.calls, [('board_task_access', {'handoff_id': 'h1'}), ('project_tools_get', {'project_id': 'proj-1'})])
        s = self.settings()
        self.assertEqual(s['permissions']['allow'], want)
        self.assertNotIn('defaultMode', s['permissions'])

    def test_shells_wildcards_and_odd_names_never_become_rules(self):
        tools = [{'kind': 'command', 'name': n} for n in ('bash', 'PowerShell', 'sudo', '*', 'rm -rf', 'a;b', '../x', '')]
        tools += [{'kind': 'mcp', 'name': 'x*'}, {'kind': 'other', 'name': 'git'}, 'pytest', {'kind': 'command', 'name': 'git'}]
        self.assertEqual(self.apply(FakeHub(tools), self.board), [HUB, 'Bash(git:*)'])

    def test_the_hub_server_approved_again_is_listed_once(self):
        self.assertEqual(self.apply(FakeHub([{'kind': 'mcp', 'name': 'ai-workspace'}]), self.board), [HUB])

    def test_other_tasks_get_the_hub_server_alone_without_asking_the_hub(self):
        hub = FakeHub([{'kind': 'command', 'name': 'pytest'}])
        for t in ({'id': 'a', 'from_device': 'pc-1', 'project': 'proj-1'}, {'id': 'b', 'from_device': 'web', 'project': ''},
                  {'id': 'c', 'from_device': 'web'}):
            self.assertEqual(self.apply(hub, t), [HUB])
            self.assertEqual(self.settings()['permissions'], {'allow': [HUB]})
        self.assertEqual([op for op, _ in hub.calls], ['board_task_access', 'board_task_access'])   # board work with no project: no tool list

    def test_an_older_or_unreachable_hub_leaves_the_hub_server_alone(self):
        self.assertEqual(self.apply(FakeHub(fail=True), self.board), [HUB])
        self.assertEqual(self.settings()['permissions'], {'allow': [HUB]})

    def test_the_kit_opt_out_leaves_the_hub_server_out(self):
        self.opt_out()
        self.assertEqual(self.apply(FakeHub([{'kind': 'command', 'name': 'pytest'}]), self.board), ['Bash(pytest:*)'])
        self.assertEqual(self.apply(FakeHub(), {'id': 'a', 'from_device': 'pc-1'}), [])
        self.assertEqual(self.settings()['permissions'], {'allow': []})

    def test_an_opt_out_taken_back_or_an_unreadable_choice_allows_it(self):
        self.opt_out(True)
        self.assertEqual(self.apply(FakeHub(), {'id': 'a', 'from_device': 'pc-1'}), [HUB])
        (self.home / '.config' / 'ai-hub' / 'kit.json').write_text('{not json')
        self.assertEqual(self.apply(FakeHub(), {'id': 'a', 'from_device': 'pc-1'}), [HUB])

    def test_a_rerun_takes_the_list_as_it_stands_and_drops_wider_settings(self):
        path = self.folder / '.claude' / 'settings.local.json'
        path.parent.mkdir()
        path.write_text(json.dumps({'permissions': {'allow': ['Bash(*)', 'Bash(uv:*)'], 'defaultMode': 'bypassPermissions',
                                                    'additionalDirectories': ['/']}, 'model': 'x'}))
        self.assertEqual(self.apply(FakeHub([{'kind': 'command', 'name': 'pytest'}]), self.board), [HUB, 'Bash(pytest:*)'])
        s = self.settings()
        self.assertEqual(s['permissions'], {'allow': [HUB, 'Bash(pytest:*)']})
        self.assertEqual(s['model'], 'x')
        self.assertEqual(self.apply(FakeHub([]), self.board), [HUB])
        self.assertEqual(self.settings()['permissions'], {'allow': [HUB]})

    def access(self, folders=(), use_tools=True):
        return {'task': 'bt_1', 'board': True, 'use_tools': use_tools, 'folders': [dict(path=p, access=a) for p, a in folders]}

    def test_use_tools_off_leaves_the_project_tools_out(self):
        hub = FakeHub([{'kind': 'command', 'name': 'pytest'}], access=self.access(use_tools=False))
        self.assertEqual(self.apply(hub, self.board), [HUB])
        self.assertEqual([op for op, _ in hub.calls], ['board_task_access'])

    def test_allowed_folders_become_read_and_edit_rules(self):
        hub = FakeHub([{'kind': 'command', 'name': 'pytest'}], access=self.access([('/srv/www/site', 'write'), ('/data/ref', 'read'),
                                                                                    ('D:/Sites/x', 'write')]))
        want = [HUB, 'Bash(pytest:*)', 'Read(//srv/www/site/**)', 'Edit(//srv/www/site/**)', 'Read(//data/ref/**)',
                'Read(//d/Sites/x/**)', 'Edit(//d/Sites/x/**)']
        self.assertEqual(self.apply(hub, self.board), want)
        s = self.settings()['permissions']
        self.assertEqual(s['allow'], want)
        self.assertEqual(s['additionalDirectories'], ['/srv/www/site', 'D:/Sites/x'])   # write only
        self.assertNotIn('defaultMode', s)
        hub.access = self.access()   # taken off since: gone on the next run
        self.assertEqual(self.apply(hub, self.board), [HUB, 'Bash(pytest:*)'])
        self.assertNotIn('additionalDirectories', self.settings()['permissions'])

    def test_folders_never_given_here_even_when_the_hub_says_so(self):
        bad = ['/', '/etc', '/etc/nginx', str(self.home), str(self.home.parent), str(self.home / '.ssh'), str(self.home / 'x' / '.aws' / 'y'),
               str(self.home / '.config' / 'ai-hub'), str(self.home / '.config'), str(self.folder), str(self.folder / 'sub'), 'srv/x',
               '/srv/../etc', '/srv/*', '~/x', '//server/share', 'C:', 'C:/', '/srv/$HOME', 5, '']
        hub = FakeHub(access=self.access([(p, 'write') for p in bad] + [(str(self.home / 'projects' / 'site'), 'write')]))
        got = self.apply(hub, self.board)
        rule = '//' + str(self.home / 'projects' / 'site').lstrip('/')
        self.assertEqual(got, [HUB, f'Read({rule}/**)', f'Edit({rule}/**)'])
        self.assertEqual(self.settings()['permissions']['additionalDirectories'], [str(self.home / 'projects' / 'site')])

    def test_a_task_from_another_computer_never_asks_for_access(self):
        hub = FakeHub(access=self.access([('/srv/www', 'write')]))
        self.assertEqual(self.apply(hub, {'id': 'a', 'from_device': 'pc-1', 'project': 'proj-1'}), [HUB])
        self.assertEqual(hub.calls, [])

    def test_the_default_home_is_the_users_own(self):
        self.assertEqual(task_tools.hub_tools_allowed(self.home), True)
        self.opt_out()
        self.assertEqual(task_tools.hub_tools_allowed(self.home), False)


class RunEnvTests(unittest.TestCase):
    """Client aihub-1.40.1: an unattended Claude Code run uses this computer's ai-workspace server, not the claude.ai account's AI Hub
    connector, whose tools the rule written for the run never covered."""
    def test_claude_runs_without_the_accounts_connectors(self):
        got = task_tools.run_env('claude', [HUB], {'PATH': '/bin'})
        self.assertEqual(got, {'PATH': '/bin', 'ENABLE_CLAUDEAI_MCP_SERVERS': 'false', 'MCP_TIMEOUT': '90000'})

    def test_other_agents_and_their_environment_are_left_alone(self):
        env = {'PATH': '/bin'}
        self.assertIs(task_tools.run_env('codex', [HUB], env), env)
        self.assertIsNone(task_tools.run_env('opencode', [HUB], None))

    def test_an_approved_connector_or_a_choice_already_made_keeps_them(self):
        got = task_tools.run_env('claude', [HUB, 'mcp__claude_ai_Gmail'], {})
        self.assertNotIn('ENABLE_CLAUDEAI_MCP_SERVERS', got)
        got = task_tools.run_env('claude', [HUB], {'ENABLE_CLAUDEAI_MCP_SERVERS': 'true', 'MCP_TIMEOUT': '5000'})
        self.assertEqual(got, {'ENABLE_CLAUDEAI_MCP_SERVERS': 'true', 'MCP_TIMEOUT': '5000'})

    def test_with_no_environment_given_it_starts_from_this_process(self):
        got = task_tools.run_env('claude', [], None)
        self.assertEqual(got.get('PATH'), task_tools.os.environ.get('PATH'))
        self.assertIn('MCP_TIMEOUT', got)


if __name__ == '__main__':
    unittest.main()
