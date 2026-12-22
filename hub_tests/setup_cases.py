"""setup.py and deploy/setup/: the three-way choice and what each option runs (always as a dry run or with a recording shell)."""
from hub_tests.fixtures import *  # noqa: F401,F403
import contextlib
import importlib.util
import io
import sys
__all__ = ['SetupChooserTests']
SETUP = ROOT / 'deploy' / 'setup'  # noqa: F405


def _load(name):
    sys.path.insert(0, str(SETUP))
    try:
        spec = importlib.util.spec_from_file_location('setup_' + name, SETUP / (name + '.py'))
        module = importlib.util.module_from_spec(spec); sys.modules['setup_' + name] = module
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.remove(str(SETUP))


class Recorder:
    """A stand-in for shell.Shell that records commands and answers questions from a list."""
    def __init__(self, root, answers=(), docker=True):
        self.root, self.dry, self.cmds, self.answers, self.docker = root, False, [], list(answers), docker

    def run(self, cmd, cwd=None): self.cmds.append([str(c) for c in cmd]); return 0
    def yes(self, question): return self.answers.pop(0) if self.answers else False
    def ask(self, question, default=''): return self.answers.pop(0) if self.answers else default
    def docker_ready(self): return self.docker


class SetupChooserTests(unittest.TestCase):  # noqa: F405
    def test_the_menu_offers_exactly_three_choices_and_maps_answers(self):
        menu = _load('menu')
        self.assertEqual([c['key'] for c in menu.CHOICES], ['host', 'local', 'domain'])
        self.assertEqual([menu.pick(a) for a in ('1', '2', '3', 'Host', ' domain ')], ['host', 'local', 'domain', 'host', 'domain'])
        self.assertEqual([menu.pick(a) for a in ('4', '', 'x', None)], [None] * 4)
        answers = iter(['9', '2'])  # a wrong answer is asked again
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(menu.ask(read=lambda _: next(answers), interactive=True), 'local')
            self.assertIsNone(menu.ask(interactive=False))  # nobody to ask: no choice, no crash

    def test_setup_main_runs_the_chosen_option_and_needs_a_choice_when_not_interactive(self):
        import importlib
        sys.path.insert(0, str(ROOT))  # noqa: F405
        try:
            setup = importlib.import_module('setup')
        finally:
            sys.path.remove(str(ROOT))  # noqa: F405
        calls = []
        with unittest.mock.patch.dict(setup.RUNNERS, {'host': lambda sh: calls.append(('host', sh.dry)) or 0}), contextlib.redirect_stdout(io.StringIO()):  # noqa: F405
            self.assertEqual(setup.main(['--dry-run', 'host']), 0)
            self.assertEqual(calls, [('host', True)])
            with unittest.mock.patch.object(sys.stdin, 'isatty', return_value=False):  # noqa: F405
                self.assertEqual(setup.main([]), 2)
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            setup.main(['nonsense'])

    def test_host_option_installs_creates_secrets_and_starts_only_when_asked(self):
        root = Path(tempfile.mkdtemp())  # noqa: F405  (setup writes update.json into the folder it sets up)
        option = _load('option_host'); rec = Recorder(root)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(option.run(rec), 0)
        self.assertIn('pip', rec.cmds[-2] if len(rec.cmds) == 2 else rec.cmds[1])
        self.assertTrue(rec.cmds[-1][-1] == 'init'); self.assertFalse(any(c[-1] == 'run' for c in rec.cmds))
        rec = Recorder(root, answers=[True])
        with contextlib.redirect_stdout(io.StringIO()):
            option.run(rec)
        self.assertEqual(rec.cmds[-1][-1], 'run')

    def test_domain_option_validates_the_name_and_writes_env_from_the_template(self):
        option = _load('option_domain')
        self.assertEqual([option.valid_domain(d) for d in ('myhub.duckdns.org', 'Hub.Example.com', '192.168.1.5', 'localhost', 'https://a.b.com', 'a.b.com/x', '')],
                         [True, True, False, False, False, False, False])
        text = option.env_text((ROOT / 'deploy/standalone/env.example').read_text(), 'myhub.duckdns.org')  # noqa: F405
        self.assertIn('AI_HUB_DOMAIN=myhub.duckdns.org\n', text); self.assertIn('AI_HUB_ORIGIN=https://myhub.duckdns.org\n', text)
        tmp = Path(tempfile.mkdtemp()); (tmp / 'deploy/standalone').mkdir(parents=True)  # noqa: F405
        (tmp / 'deploy/standalone/env.example').write_text((ROOT / 'deploy/standalone/env.example').read_text())  # noqa: F405
        rec = Recorder(tmp, answers=['myhub.duckdns.org', False])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(option.run(rec), 0)
        self.assertIn('AI_HUB_ORIGIN=https://myhub.duckdns.org', (tmp / '.env').read_text()); self.assertEqual(rec.cmds, [])  # not started without a yes
        rec = Recorder(tmp, answers=['myhub.duckdns.org', False, True])  # .env exists: do not replace it, but do start
        with contextlib.redirect_stdout(io.StringIO()):
            option.run(rec)
        self.assertEqual(rec.cmds[0][:5], ['docker', 'compose', '-f', 'compose.standalone.yaml', 'up'])
        rec = Recorder(tmp, answers=['not a domain'])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(option.run(rec), 1)

    def test_docker_options_stop_early_without_docker_and_refuse_a_full_folder(self):
        local, domain = _load('option_local'), _load('option_domain')
        with contextlib.redirect_stdout(io.StringIO()):
            for option in (local, domain):
                rec = Recorder(ROOT, docker=False); self.assertEqual(option.run(rec), 1); self.assertEqual(rec.cmds, [])  # noqa: F405
            full = Path(tempfile.mkdtemp()); (full / 'x').write_text('y')  # noqa: F405
            source = Path(tempfile.mkdtemp()); (source / 'release').mkdir(); (source / 'release/build_package.py').write_text('')  # noqa: F405  (a package has none, and is started as it is)
            rec = Recorder(source, answers=[str(full)]); self.assertEqual(local.run(rec), 1); self.assertEqual(rec.cmds, [])  # noqa: F405
