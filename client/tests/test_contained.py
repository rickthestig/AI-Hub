"""The settings for agents that a project carries stay out of a run with nobody there (client aihub-1.100.0, aihubclient/contained.py; docs/project-agent-settings.md).
What the switches do was tried with the real programs; here: which runs get them, what stays the person's own, and what a yes is good for."""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aihub  # noqa: E402
import modelswitch  # noqa: E402
from aihubclient import contained, project_worker, worker_plans  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.tmp = Path(d.name).resolve(); self.p = self.tmp / 'home' / 'work' / 'demo'; (self.p / '.aihub').mkdir(parents=True)
        aihub.save(self.p / '.aihub' / 'state.json', {'project': 'p1', 'revision': 1, 'manifest': {}}); stack = contextlib.ExitStack(); self.addCleanup(stack.close); self.out = io.StringIO(); stack.enter_context(contextlib.redirect_stdout(self.out)); stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
        for target, name, value in ((aihub, 'CONFIG', self.tmp / 'config.json'), (aihub, 'AGENT_CONFIG', self.tmp / 'agent.json'), (modelswitch, 'SWITCH_CONFIG', self.tmp / 'switch.json'), (modelswitch, 'STATE_DIR', self.tmp / 'state'),
                                    (Path, 'home', lambda: self.tmp / 'home'), (contained, '_knows', lambda program, flag: True), (aihub, 'root_at', lambda *a: self.p)):
            stack.enter_context(patch.object(target, name, value))

    def put(self, name, text='{}'): f = self.p / name; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(text); return f
    def left(self, agent, folder=None, spec=None, project='p1'): return contained.leave_out(aihub, agent, spec or {'headless': ['-p', '{prompt}']}, '/bin/' + agent, folder or self.p, project)


class LeaveOutTests(Base):
    def test_a_project_without_settings_runs_as_before(self):
        self.put('CLAUDE.md', 'notes'); self.put('src/.claude/settings.json')   # below the folder: no agent reads it at the start
        for agent in ('claude', 'codex', 'opencode', 'agy'): self.assertFalse(self.left(agent), agent)

    def test_each_agent_by_its_own_switch(self):
        self.put('.mcp.json'); got = self.left('claude'); self.assertEqual(got.args[:2], ['--setting-sources', 'user,local']); self.assertIn('CLAUDE.md', got.args[3]); self.assertFalse(self.left('codex')); self.assertFalse(self.left('opencode'))
        self.put('.codex/config.toml'); got = self.left('codex'); self.assertEqual(got.args, ['-c', f"projects={{'{self.p}'={{trust_level='untrusted'}}}}"]); self.assertIn('AGENTS.md', got.note)
        self.put('opencode.jsonc'); self.assertEqual(self.left('opencode').env, {'OPENCODE_DISABLE_PROJECT_CONFIG': '1'})

    def test_the_persons_own_local_settings_count_unless_the_project_brings_them(self):
        self.put('.claude/settings.local.json'); self.assertFalse(self.left('claude'))
        self.put('.claude/settings.json'); self.assertEqual(self.left('claude').args[1], 'user,local')
        aihub.save(self.p / '.aihub' / 'state.json', {'project': 'p1', 'manifest': {'.claude/Settings.Local.json': 'x'}}); self.assertEqual(self.left('claude').args[1], 'user')

    def test_the_same_in_a_folder_below(self):
        self.put('sub/.claude/settings.local.json'); sub = self.p / 'sub'; self.assertFalse(self.left('claude', sub)); aihub.save(self.p / '.aihub' / 'state.json', {'project': 'p1', 'manifest': {'sub/.claude/settings.local.json': 'x'}})
        self.assertEqual(self.left('claude', sub).args[1], 'user'); (self.p / '.aihub' / 'state.json').write_text('{'); self.assertTrue(self.left('claude', sub), 'nobody can tell')

    def test_a_skill_with_an_odd_name_counts(self):
        for name in ('worktrees', '__pycache__', 'node_modules'):
            f = self.put(f'.claude/skills/{name}/SKILL.md'); self.assertTrue(self.left('claude'), name); f.unlink()
        self.put('.claude/worktrees/a/.claude/settings.json'); self.put('.claude/hooks/__pycache__/a.pyc'); self.put('.opencode/node_modules/x.js'); self.assertFalse(self.left('claude')); self.assertFalse(self.left('opencode'))

    def test_a_folder_below_the_projects_top_and_one_above_it(self):
        sub = self.p / 'app'; sub.mkdir(); (self.tmp / 'home' / 'work' / '.claude').mkdir(); (self.tmp / 'home' / 'work' / '.claude' / 'settings.json').write_text('{}'); self.assertFalse(self.left('claude', sub))
        self.put('.claude/settings.json'); self.assertTrue(self.left('claude', sub)); self.put('.codex/config.toml'); self.assertIn(f"'{self.p}'=", self.left('codex', sub).args[1])

    def test_the_computers_own_command_wins(self):
        self.put('.mcp.json'); self.assertFalse(self.left('claude', spec={'headless': ['-p', '{prompt}', '--setting-sources', 'user']}))

    def test_a_claude_code_that_cannot_is_not_started(self):
        self.put('.mcp.json')
        with patch.object(contained, '_knows', lambda *a: False), self.assertRaisesRegex(RuntimeError, 'project-settings allow'): self.left('claude')

    def test_a_quote_in_a_folders_name(self):
        import tomllib
        for name in ("it's", 'a"b', "a'b\"c"):
            self.assertEqual(tomllib.loads('projects={' + contained._toml('/x/' + name) + "={trust_level='untrusted'}}")['projects'], {'/x/' + name: {'trust_level': 'untrusted'}})


class YesTests(Base):
    def setUp(self):
        super().setUp(); p = patch.object(aihub.client_part('answers'), 'by_a_person'); self.person = p.start(); self.addCleanup(p.stop)
    def say(self, *a): p = patch('builtins.input', side_effect=a); p.start(); self.addCleanup(p.stop)

    def test_a_yes_is_for_the_files_as_they_are(self):
        self.put('.claude/hooks/a.sh', 'echo'); self.put('.mcp.json'); self.say('n', 'y')
        with self.assertRaisesRegex(RuntimeError, 'Nothing was changed'): contained.main(aihub, ['allow'])
        self.assertTrue(self.left('claude')); contained.main(aihub, ['allow']); self.assertFalse(self.left('claude')); self.assertTrue(self.left('claude', project='p2'))
        (self.p / '.claude/hooks/a.sh').write_text('echo 2'); self.assertTrue(self.left('claude')); contained.main(aihub, []); self.assertIn('They changed', self.out.getvalue())
        (self.p / '.claude/hooks/a.sh').write_text('echo'); self.assertFalse(self.left('claude')); self.put('.codex/config.toml'); self.assertTrue(self.left('claude'), 'one more file')
        (self.p / '.codex/config.toml').unlink(); contained.main(aihub, ['forget']); self.assertTrue(self.left('claude'))

    def test_a_yes_for_a_folder_below(self):
        self.put('sub/.claude/settings.json'); sub = self.p / 'sub'; self.say('y'); was = os.getcwd(); self.addCleanup(os.chdir, was); os.chdir(sub); contained.main(aihub, ['allow']); self.assertFalse(self.left('claude', sub)); self.put('.mcp.json'); self.assertTrue(self.left('claude'))
        self.assertTrue(self.left('claude', sub)); (self.p / '.mcp.json').unlink(); contained.main(aihub, ['forget']); self.assertTrue(self.left('claude', sub)); os.chdir(was)

    def test_only_a_person_allows(self):
        self.put('.mcp.json'); self.person.side_effect = RuntimeError('An agent runs this')
        for verb in ('allow', 'use'):
            with self.assertRaisesRegex(RuntimeError, 'An agent'): contained.main(aihub, [verb])
        self.assertTrue(self.left('claude')); self.person.side_effect = None; contained.main(aihub, ['use']); self.assertFalse(self.left('claude')); contained.main(aihub, ['leave']); self.assertTrue(self.left('claude'))

    def test_the_same_yes_holds_for_a_docker_workers_checkout(self):
        self.put('.mcp.json'); self.say('y'); contained.main(aihub, ['allow']); copy = self.tmp / 'run' / 'source'; copy.mkdir(parents=True); (copy / '.mcp.json').write_text('{}')
        self.assertFalse(contained.in_checkout(aihub, copy, 'p1')); (copy / '.claude').mkdir(); (copy / '.claude/settings.local.json').write_text('{}'); self.assertTrue(contained.in_checkout(aihub, copy, 'p1')); self.assertTrue(contained.in_checkout(aihub, copy, 'p2'))

    @unittest.skipIf(os.name == 'nt', 'symbolic links')
    def test_a_link_counts_by_where_it_leads(self):
        (self.p / '.claude').symlink_to(self.tmp / 'elsewhere'); self.assertTrue(self.left('claude')); a = contained.digest(self.p, contained.found(self.p)); (self.p / '.claude').unlink(); (self.p / '.claude').symlink_to(self.tmp / 'other')
        self.assertNotEqual(a, contained.digest(self.p, contained.found(self.p)))


class RunTests(Base):
    def test_an_unattended_handoff(self):
        self.put('.mcp.json'); self.put('opencode.json'); said = []; ran = []
        reg = {'claude': {'bin': 'claude', 'headless': ['-p', '{prompt}'], 'model': ['--model', '{model}']}, 'opencode': {'bin': 'opencode', 'headless': ['run', '{prompt}']}}
        def run(argv, **k): ran.append((argv, k['env'])); return types.SimpleNamespace(stdout='out', returncode=0)
        with patch.object(subprocess, 'run', run), patch.object(aihub, 'handoff_report', lambda i, state, text='', *a, **k: said.append(text)), patch.object(aihub, 'report_status', lambda *a, **k: None), patch.object(aihub, 'undo_keep', lambda *a, **k: None), \
                patch.object(modelswitch, 'entry_label', lambda e, r: e['agent']), patch.object(modelswitch, 'agent_bin', lambda s: s['bin']):
            for entry in ({'agent': 'claude', 'model': 'opus'}, {'agent': 'opencode', 'model': ''}): modelswitch.run_headless({'handoff_timeout_minutes': 1}, reg, self.p, 'h1', [entry], 'do it')
        self.assertEqual(ran[0][0][:5], ['claude', '--model', 'opus', '--setting-sources', 'user,local']); self.assertEqual(ran[0][0][-2:], ['-p', 'do it']); self.assertNotIn('OPENCODE_DISABLE_PROJECT_CONFIG', ran[0][1])
        self.assertEqual(ran[1][1]['OPENCODE_DISABLE_PROJECT_CONFIG'], '1'); self.assertIn('AGENTS.md', ran[1][0][2]); self.assertIn('without the settings', said[0])

    def test_the_docker_worker(self):
        w = types.SimpleNamespace(model='claude/opus', plan=types.SimpleNamespace(engine='claude'), contained=True, task={}, think=''); self.assertIn(' --setting-sources user --dangerously', worker_plans.command(w)[0])
        w.contained = False; self.assertNotIn('--setting-sources', worker_plans.command(w)[0])
        deploy = Path(__file__).resolve().parents[2] / 'deploy' / 'opencode'
        if deploy.is_dir(): self.assertIn('PROJECT_SETTINGS', (deploy / 'compose.yaml').read_text()); self.assertIn("PROJECT_SETTINGS==='leave'", (deploy / 'start.mjs').read_text())


if __name__ == '__main__':
    unittest.main()
