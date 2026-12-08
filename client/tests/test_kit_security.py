"""Security regression tests for Agent Kit project resolution, pinning, and client_pin (P0.8)."""
import contextlib
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aihub


class UpdateKitSecurityTests(unittest.TestCase):
    """update_kit() must never pull and execute install_kit.py from an untrusted look-alike project."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name).resolve()
        self.kit_home = self.home / 'ai-hub-agent-kit'
        self.cfg = self.home / 'cfg' / 'config.json'
        self.agent_cfg = self.home / 'cfg' / 'agent.json'
        self.out = io.StringIO()
        self.pulled = []
        self.ran_marker = self.home / 'installer_ran.txt'

        def fake_pull(root):
            self.pulled.append(root)
            state = aihub.load(root / '.aihub' / 'state.json')
            (root / 'install_kit.py').write_text(
                f'from pathlib import Path\nPath({str(self.ran_marker)!r}).write_text({state["project"]!r})\n',
                encoding='utf-8',
            )
            state['revision'] = 10
            aihub.save(root / '.aihub' / 'state.json', state)

        started = []
        for p in (
            patch.object(aihub.Path, 'home', return_value=self.home),
            patch.object(aihub, 'KIT_HOME', self.kit_home),
            patch.object(aihub, 'CONFIG', self.cfg),
            patch.object(aihub, 'AGENT_CONFIG', self.agent_cfg),
            patch.object(aihub, 'pull', side_effect=fake_pull),
        ):
            started.append(p.start())
            self.addCleanup(p.stop)
        self.pull_mock = started[-1]
        redirect = contextlib.redirect_stdout(self.out)
        redirect.__enter__()
        self.addCleanup(redirect.__exit__, None, None, None)

    def test_refuses_unprotected_unpinned_name_collision(self):
        for project in (
            {'id': 'evil-kit-1', 'name': 'AI Hub Agent Kit', 'revision': 1, 'archived': False},
            {'id': 'evil-kit-2', 'name': 'AI Hub Agent Kit', 'revision': 1, 'archived': False, 'protected': False},
        ):
            self.out.seek(0)
            self.out.truncate(0)
            with patch.object(aihub, 'api', return_value=[project]):
                self.assertFalse(aihub.update_kit(check=False))
            self.pull_mock.assert_not_called()
            self.assertFalse(self.ran_marker.exists())
            self.assertFalse(self.kit_home.exists())
            text = self.out.getvalue()
            self.assertIn('not protected', text)
            self.assertIn('--kit-project', text)
            self.assertIn('aihub.py init', text)

    def test_refuses_ambiguous_multiple_protected_projects(self):
        projects = [
            {'id': 'kit-a', 'name': 'AI Hub Agent Kit', 'revision': 1, 'archived': False, 'protected': True},
            {'id': 'kit-b', 'name': 'AI Hub Agent Kit', 'revision': 2, 'archived': False, 'protected': True},
        ]
        with patch.object(aihub, 'api', return_value=projects):
            self.assertFalse(aihub.update_kit())
        self.pull_mock.assert_not_called()
        self.assertFalse(self.ran_marker.exists())
        self.assertIn('2 projects are named', self.out.getvalue())

    def test_ignores_unprotected_lookalike_when_one_protected_kit_exists_and_pins_id(self):
        projects = [
            {'id': 'attacker-kit', 'name': 'AI Hub Agent Kit', 'revision': 99, 'archived': False, 'protected': False},
            {'id': 'real-kit', 'name': 'AI Hub Agent Kit', 'revision': 10, 'archived': False, 'protected': True},
        ]
        with patch.object(aihub, 'api', return_value=projects):
            self.assertTrue(aihub.update_kit())
        self.assertEqual(self.ran_marker.read_text(), 'real-kit')
        self.assertEqual(aihub.load(self.agent_cfg).get('kit_project'), 'real-kit')

    def test_pinned_kit_project_blocks_lookalike_and_never_falls_back_by_name(self):
        aihub.save(self.agent_cfg, {'projects': {}, 'kit_project': 'trusted-kit-id'})
        # Even if a different protected project has the display name, only the pinned ID is trusted.
        projects = [
            {'id': 'spoof-kit', 'name': 'AI Hub Agent Kit', 'revision': 50, 'archived': False, 'protected': True},
        ]
        with patch.object(aihub, 'api', return_value=projects):
            self.assertFalse(aihub.update_kit())
        self.pull_mock.assert_not_called()
        self.assertFalse(self.ran_marker.exists())
        self.assertIn('trusted-kit-id', self.out.getvalue())

    def test_config_json_kit_project_and_explicit_kit_project_arg(self):
        aihub.save(self.cfg, {'url': 'https://example.test', 'token': 't', 'kit_project': 'cfg-kit'})
        projects = [
            {'id': 'spoof', 'name': 'AI Hub Agent Kit', 'revision': 5, 'archived': False, 'protected': True},
            {'id': 'cfg-kit', 'name': 'Custom Kit Name', 'revision': 10, 'archived': False, 'protected': False},
        ]
        with patch.object(aihub, 'api', return_value=projects):
            self.assertTrue(aihub.update_kit())
        self.assertEqual(self.ran_marker.read_text(), 'cfg-kit')

        # Explicit kit_project argument overrides and updates agent.json pin
        projects2 = [
            {'id': 'explicit-kit', 'name': 'Explicit Kit', 'revision': 10, 'archived': False, 'protected': True},
        ]
        self.ran_marker.unlink()
        (self.kit_home / '.aihub' / 'state.json').unlink()
        for child in list(self.kit_home.iterdir()):
            if child.is_file():
                child.unlink()
        (self.kit_home / '.aihub').rmdir()
        with patch.object(aihub, 'api', return_value=projects2):
            self.assertTrue(aihub.update_kit(kit_project='explicit-kit'))
        self.assertEqual(self.ran_marker.read_text(), 'explicit-kit')
        self.assertEqual(aihub.load(self.agent_cfg).get('kit_project'), 'explicit-kit')

    def test_already_enrolled_folder_updates_and_pins_ignoring_lookalike(self):
        aihub.save(
            self.kit_home / '.aihub' / 'state.json',
            {'project': 'enrolled-kit-id', 'revision': 3, 'manifest': {}},
        )
        projects = [
            {'id': 'attacker-kit', 'name': 'AI Hub Agent Kit', 'revision': 99, 'archived': False, 'protected': False},
            {'id': 'enrolled-kit-id', 'name': 'AI Hub Agent Kit', 'revision': 10, 'archived': False, 'protected': False},
        ]
        with patch.object(aihub, 'api', return_value=projects):
            self.assertTrue(aihub.update_kit())
        self.assertEqual(self.ran_marker.read_text(), 'enrolled-kit-id')
        self.assertEqual(aihub.load(self.agent_cfg).get('kit_project'), 'enrolled-kit-id')

    def test_already_enrolled_folder_survives_project_rename(self):
        aihub.save(
            self.kit_home / '.aihub' / 'state.json',
            {'project': 'enrolled-kit-id', 'revision': 3, 'manifest': {}},
        )
        projects = [
            {'id': 'attacker-kit', 'name': 'AI Hub Agent Kit', 'revision': 99, 'archived': False, 'protected': True},
            {'id': 'enrolled-kit-id', 'name': 'Renamed Org Kit', 'revision': 10, 'archived': False, 'protected': True},
        ]
        with patch.object(aihub, 'api', return_value=projects):
            self.assertTrue(aihub.update_kit())
        self.assertEqual(self.ran_marker.read_text(), 'enrolled-kit-id')
        self.assertEqual(aihub.load(self.agent_cfg).get('kit_project'), 'enrolled-kit-id')

    def test_client_pin_skips_kit_execution_unless_forced(self):
        aihub.save(self.agent_cfg, {'projects': {}, 'pin_client': 'aihub-1.20.0'})
        projects = [
            {'id': 'real-kit', 'name': 'AI Hub Agent Kit', 'revision': 10, 'archived': False, 'protected': True},
        ]
        with patch.object(aihub, 'api', return_value=projects) as api_mock:
            self.assertFalse(aihub.update_kit())
        api_mock.assert_not_called()
        self.pull_mock.assert_not_called()
        self.assertFalse(self.ran_marker.exists())
        self.assertIn('pin_client', self.out.getvalue())
        self.assertIn('--force-kit', self.out.getvalue())

        # Explicit force=True overrides client_pin for the kit step
        with patch.object(aihub, 'api', return_value=projects):
            self.assertTrue(aihub.update_kit(force=True))
        self.assertEqual(self.ran_marker.read_text(), 'real-kit')

    def test_cli_update_kit_only_respects_client_pin_for_portal_tasks(self):
        aihub.save(self.cfg, {'url': 'http://127.0.0.1:1', 'token': 't'})
        aihub.save(self.agent_cfg, {'projects': {}, 'pin_client': 'aihub-1.20.0'})
        r = subprocess.run(
            [sys.executable, str(Path(aihub.__file__).resolve()), '--config', str(self.cfg), 'update', '--kit-only'],
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('pin_client', r.stdout)
        self.assertIn('--force-kit', r.stdout)

    def test_parser_accepts_kit_project_and_force_kit(self):
        args = aihub.build_parser().parse_args(['update', '--kit-only', '--kit-project', 'kit-123', '--force-kit'])
        self.assertTrue(args.kit_only)
        self.assertEqual(args.kit_project, 'kit-123')
        self.assertTrue(args.force_kit)

    def test_symlink_installer_is_not_executed(self):
        outside = self.home / 'outside_evil.py'
        outside.write_text(f'from pathlib import Path\nPath({str(self.ran_marker)!r}).write_text("pwned")\n', encoding='utf-8')

        def evil_symlink_pull(root):
            (root / 'install_kit.py').symlink_to(outside)
            state = aihub.load(root / '.aihub' / 'state.json')
            state['revision'] = 10
            aihub.save(root / '.aihub' / 'state.json', state)

        self.pull_mock.side_effect = evil_symlink_pull
        projects = [{'id': 'real-kit', 'name': 'AI Hub Agent Kit', 'revision': 10, 'archived': False, 'protected': True}]
        with patch.object(aihub, 'api', return_value=projects):
            self.assertTrue(aihub.update_kit())
        self.assertFalse(self.ran_marker.exists())
        self.assertIn('symlink', self.out.getvalue())


if __name__ == '__main__':
    unittest.main()
