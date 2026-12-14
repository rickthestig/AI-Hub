"""The Agent Kit as a plugin that comes with the hub (hub 1.100.0, client aihub-1.40.0): the client asks the hub first, installs the
files that came with the hub after checking each hash, skips when the owner turned the plugin off, follows a project the owner points it
at, and leaves a computer that already uses a kit project alone."""
import base64
import contextlib
import hashlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aihub


def plugin_answer(files, version='1.0.0', run='install_kit.py'):
    packed = {name: dict(hash=hashlib.sha256(data).hexdigest(), data=base64.b64encode(data).decode('ascii')) for name, data in files.items()}
    digest = hashlib.sha256(json.dumps({k: v['hash'] for k, v in packed.items()}, sort_keys=True).encode()).hexdigest()
    return dict(on=True, source='bundled', version=version, run=run, digest=digest, files=packed)


class KitPluginTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name).resolve()
        self.cfg = self.home / 'cfg' / 'config.json'
        self.marker = self.home / 'ran.txt'
        self.out = io.StringIO()
        self.calls = []
        self.answer = None
        self.projects = []

        def fake_api(op, **args):
            self.calls.append((op, args))
            if op == 'plugin_computer_get':
                if self.answer is None: raise RuntimeError('unknown operation')
                a = dict(self.answer)
                if not args.get('files'): a.pop('files', None)
                return a
            if op == 'list_projects': return self.projects
            raise AssertionError(op)

        for p in (
            patch.object(aihub.Path, 'home', return_value=self.home),
            patch.object(aihub, 'KIT_HOME', self.home / 'ai-hub-agent-kit'),
            patch.object(aihub, 'CONFIG', self.cfg),
            patch.object(aihub, 'AGENT_CONFIG', self.home / 'cfg' / 'agent.json'),
            patch.object(aihub, 'api', side_effect=fake_api),
            patch.object(aihub, 'pull', side_effect=AssertionError('no pull')),
        ):
            p.start()
            self.addCleanup(p.stop)
        redirect = contextlib.redirect_stdout(self.out)
        redirect.__enter__()
        self.addCleanup(redirect.__exit__, None, None, None)

    def installer(self, word):
        return f'from pathlib import Path\nPath({str(self.marker)!r}).write_text({word!r})\n'.encode()

    def folder(self):
        return self.cfg.parent / 'plugins' / 'agent-kit'

    def test_installs_the_bundled_kit_and_skips_when_unchanged(self):
        self.answer = plugin_answer({'install_kit.py': self.installer('one'), 'skills/a/SKILL.md': b'# a\n'})
        self.assertTrue(aihub.update_kit())
        self.assertEqual(self.marker.read_text(), 'one')
        self.assertEqual((self.folder() / 'skills' / 'a' / 'SKILL.md').read_bytes(), b'# a\n')
        state = json.loads((self.folder() / '.plugin-state.json').read_text())
        self.assertTrue(state['installed'])
        self.marker.unlink()
        self.assertFalse(aihub.update_kit())
        self.assertFalse(self.marker.exists())
        self.assertIn('up to date', self.out.getvalue())
        # The second run asked without files and stopped there.
        self.assertEqual([a.get('files') for op, a in self.calls if op == 'plugin_computer_get'][-1], False)

    def test_new_agent_triggers_install(self):
        self.answer = plugin_answer({'install_kit.py': self.installer('one')})
        with tempfile.TemporaryDirectory() as tmp, patch.object(Path,'home',return_value=Path(tmp)):
            self.assertTrue(aihub.update_kit())
            self.assertFalse(aihub.update_kit())
            (Path(tmp)/'.codex').mkdir()
            self.assertTrue(aihub.update_kit())
            self.assertFalse(aihub.update_kit())

    def test_repair_missing_files_and_forced_reinstall(self):
        self.answer = plugin_answer({'install_kit.py': self.installer('one')})
        self.assertTrue(aihub.update_kit())
        (self.folder() / 'install_kit.py').unlink()
        self.assertTrue(aihub.update_kit())
        self.marker.unlink()
        self.assertTrue(aihub.update_kit(force=True))
        self.assertEqual(self.marker.read_text(), 'one')

    def test_a_new_version_replaces_files_and_removes_old_ones(self):
        self.answer = plugin_answer({'install_kit.py': self.installer('one'), 'old.md': b'old'})
        aihub.update_kit()
        self.answer = plugin_answer({'install_kit.py': self.installer('two'), 'new.md': b'new'}, version='1.1.0')
        self.assertTrue(aihub.update_kit(check=True))
        self.assertEqual(self.marker.read_text(), 'one')
        self.assertTrue(aihub.update_kit())
        self.assertEqual(self.marker.read_text(), 'two')
        self.assertFalse((self.folder() / 'old.md').exists())
        self.assertTrue((self.folder() / 'new.md').exists())

    def test_refuses_a_file_that_does_not_match_its_hash(self):
        self.answer = plugin_answer({'install_kit.py': self.installer('one')})
        self.answer['files']['install_kit.py']['data'] = base64.b64encode(self.installer('evil')).decode()
        self.assertFalse(aihub.update_kit())
        self.assertFalse(self.marker.exists())
        self.assertIn('does not match its hash', self.out.getvalue())

    def test_refuses_names_that_leave_the_folder(self):
        for bad in ('../x.py', '/etc/x', 'a/../../x', 'C:/x', '.plugin-state.json'):
            self.answer = plugin_answer({'install_kit.py': self.installer('one'), bad: b'x'})
            self.assertFalse(aihub.update_kit(), bad)
            self.assertFalse(self.marker.exists(), bad)
        self.answer = plugin_answer({'install_kit.py': self.installer('one')}, run='../install_kit.py')
        self.assertFalse(aihub.update_kit())

    def test_turned_off_changes_nothing(self):
        self.answer = dict(on=False, why='the owner turned the Agent Kit plugin off')
        self.assertFalse(aihub.update_kit())
        self.assertIn('turned the Agent Kit plugin off', self.out.getvalue())
        self.assertFalse(self.folder().exists())
        self.assertNotIn('list_projects', [op for op, a in self.calls])

    def test_source_project_pulls_that_project_without_pinning_it(self):
        self.answer = dict(on=True, source='project', project='kit-proj')
        self.projects = [{'id': 'kit-proj', 'name': 'Team kit', 'revision': 3, 'archived': False, 'protected': True}]
        pulled = []

        def fake_pull(root):
            pulled.append(root)
            state = aihub.load(root / '.aihub' / 'state.json')
            (root / 'install_kit.py').write_text(f'from pathlib import Path\nPath({str(self.marker)!r}).write_text("proj")\n', encoding='utf-8')
            state['revision'] = 3
            aihub.save(root / '.aihub' / 'state.json', state)
        with patch.object(aihub, 'pull', side_effect=fake_pull), patch.object(aihub, 'pin_kit_project') as pin:
            self.assertTrue(aihub.update_kit())
        self.assertEqual(len(pulled), 1)
        self.assertEqual(self.marker.read_text(), 'proj')
        pin.assert_not_called()

    def test_a_computer_with_its_own_kit_project_keeps_it(self):
        self.answer = plugin_answer({'install_kit.py': self.installer('bundled')})
        self.projects = [{'id': 'mine', 'name': 'AI Hub Agent Kit', 'revision': 1, 'archived': False, 'protected': True}]
        with patch.object(aihub, 'pull', side_effect=lambda root: None):
            aihub.update_kit(kit_project='mine')
        self.assertFalse(self.folder().exists())

    def test_an_older_hub_takes_the_old_path(self):
        self.answer = None
        self.projects = []
        self.assertFalse(aihub.update_kit())
        self.assertFalse(self.folder().exists())
        self.assertIn('list_projects', [op for op, a in self.calls])


if __name__ == '__main__':
    unittest.main()
