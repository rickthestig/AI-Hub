"""The models each agent offers on a computer (client aihub-1.32.0, hub 1.73.0): beyond Claude Code's aliases, OpenCode's list and Codex's settings,
the board's lists fill in from every agent's own listing command, its --help and its settings files. Fake agents only: small scripts in a
temporary folder; no real agent, no network, nothing outside the temporary home."""
import contextlib
import io
import json
import os
import stat
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import modelswitch
from aihubclient import model_lists


def fake_agent(folder, name, help_text, listing=None, log=None):
    """A program that prints help_text for --help, `listing` for `models` or --list-models, and records every call in log."""
    path = Path(folder) / name
    path.write_text('#!' + sys.executable + '\n' + textwrap.dedent(f'''
        import sys
        if {str(log)!r} != 'None':
            open({str(log)!r}, 'a').write(' '.join(sys.argv[1:]) + '\\n')
        a = sys.argv[1:]
        if a == ['--help']:
            print({help_text!r})
        elif a in (['models'], ['--list-models']) and {listing!r} is not None:
            print({listing!r})
        else:
            sys.exit(3)
        '''))
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return str(path)


@unittest.skipIf(os.name == 'nt', 'fake agents are scripts with a #! line')
class ModelListTests(unittest.TestCase):
    def setUp(self):
        self.temp = Path(tempfile.mkdtemp()).resolve()
        self.home = self.temp / 'home'; self.home.mkdir()
        self.bin = self.temp / 'bin'; self.bin.mkdir()
        self.log = self.temp / 'calls.log'
        stack = contextlib.ExitStack(); self.addCleanup(stack.close)
        stack.enter_context(patch.object(modelswitch, 'STATE_DIR', self.temp / 'state'))
        stack.enter_context(patch.object(modelswitch, 'load_config', return_value={}))
        stack.enter_context(patch.object(model_lists.Path, 'home', return_value=self.home))
        stack.enter_context(patch.dict(os.environ, {'APPDATA': '', 'LOCALAPPDATA': '', 'CODEX_HOME': str(self.home / '.codex')}))
        stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
        model_lists._help_runs.clear()

    def spec(self, key, **extra):
        return {**modelswitch.registry({}).get(key, {'name': key, 'bin': key, 'prompt': None, 'model': None}), **extra}

    def models(self, spec, path=None):
        with patch.object(modelswitch, 'agent_bin', return_value=path):
            return modelswitch.list_models(spec)

    def calls(self):
        return self.log.read_text().split('\n')[:-1] if self.log.exists() else []

    def test_choices_default_and_examples_in_the_help_become_the_list(self):
        copilot = fake_agent(self.bin, 'copilot', 'Usage: copilot [options]\n\nOptions:\n'
                             '  --model <model>   Set the AI model to use (choices: "claude-sonnet-4.5", "gpt-5", "gpt-5-mini")\n'
                             '  -p, --prompt <text>  Run a prompt', log=self.log)
        self.assertEqual(self.models(self.spec('copilot'), copilot), ['claude-sonnet-4.5', 'gpt-5', 'gpt-5-mini'])
        cursor = fake_agent(self.bin, 'cursor-agent', 'Options:\n  --model <model>          Model to use (e.g., gpt-5, sonnet-4, sonnet-4-thinking)\n'
                            '  --resume [chatId]        Resume a chat', log=self.log)
        self.assertEqual(self.models(self.spec('cursor-agent'), cursor), ['gpt-5', 'sonnet-4', 'sonnet-4-thinking'])
        clap = fake_agent(self.bin, 'ori', 'Options:\n  -m, --model <MODEL>  Model\n          [default: ori-large]\n'
                          '          [possible values: ori-large, ori-small]\n  -h, --help  Print help')
        self.assertEqual(self.models(self.spec('ori'), clap), ['ori-large', 'ori-small'])
        prose = fake_agent(self.bin, 'muse', 'Options:\n  -m, --model TEXT  The model, such as the one your plan allows.\n')
        self.assertIsNone(self.models(self.spec('muse'), prose))   # plain words are not model names
        self.assertEqual(self.calls(), ['--help', '--help'])       # only --help was run: no command the help does not list

    def test_a_models_command_the_help_lists_is_run_and_its_ids_taken(self):
        kilo = fake_agent(self.bin, 'kilo', 'Usage: kilo [command]\n\nCommands:\n  kilo run [message..]   run kilo with a message\n'
                          '  kilo models [provider]  list all available models\n\nOptions:\n  -m, --model  model to use',
                          listing='Available models:\nkilo/anthropic/claude-sonnet-4.5\nkilo/z-ai/glm-5.3\n\nNAME   PROVIDER\n', log=self.log)
        self.assertEqual(self.models(self.spec('kilo'), kilo), ['kilo/anthropic/claude-sonnet-4.5', 'kilo/z-ai/glm-5.3'])
        self.assertEqual(self.calls(), ['--help', 'models'])
        grok = fake_agent(self.bin, 'grok', 'Options:\n  --list-models   List the models you can use\n  -m, --model <model>  AI model',
                          listing='* grok-4-latest (current)\n  grok-code-fast-1  fast coding model\n')
        self.assertEqual(self.models(self.spec('grok'), grok), ['grok-4-latest', 'grok-code-fast-1'])
        # a `models` command that needs an argument, or does not say it lists them, is never run
        for text in ('Commands:\n  models <command>  Manage models', 'Commands:\n  models   Pick the default model',
                     'Usage: x [prompt]\n  models   list models (in a description, not under Commands)'):
            self.log.unlink(missing_ok=True)
            p = fake_agent(self.bin, 'freebuff', text, listing='never-run', log=self.log)
            model_lists._help_runs.clear(); (self.temp / 'state' / 'model-help.json').unlink(missing_ok=True)
            self.assertIsNone(self.models(self.spec('freebuff'), p))
            self.assertEqual(self.calls(), ['--help'])

    def test_box_drawn_help_panels_are_read(self):
        text = ('Usage: kimi [OPTIONS] COMMAND\n╭─ Options ─────╮\n'
                '│ --model  -m  TEXT  LLM model to use (e.g. kimi-k2-turbo) │\n╰────╯\n'
                '╭─ Commands ───╮\n│ models   Show the models you can use   │\n╰──╯')
        names, lister = model_lists.parse_help(text, 'kimi')
        self.assertEqual((names, lister), (['kimi-k2-turbo'], ['models']))

    def test_the_help_is_read_once_per_installed_version(self):
        p = fake_agent(self.bin, 'amp', 'Options:\n  --model <m>  model (choices: "amp-smart", "amp-rush")', log=self.log)
        for _ in range(3):
            self.assertEqual(self.models(self.spec('amp'), p), ['amp-smart', 'amp-rush'])
        self.assertEqual(self.calls(), ['--help'])
        os.utime(p, (1, 1))   # a new version of the agent: its help is read again
        self.models(self.spec('amp'), p)
        self.assertEqual(self.calls(), ['--help', '--help'])
        cache = json.loads((self.temp / 'state' / 'model-help.json').read_text())
        self.assertEqual(set(cache[p]), {'sig', 'at', 'names', 'lister'})   # names only: no help text, no paths beyond the program's

    def test_agents_with_their_own_list_are_not_asked_for_help(self):
        p = fake_agent(self.bin, 'opencode', 'should not run', log=self.log)
        with patch.object(modelswitch, '_lines', return_value=['opencode/deepseek-v4-flash-free', 'vibe/mistral-large-4  (bridge)', '']):
            self.assertEqual(self.models(self.spec('opencode'), p), ['opencode/deepseek-v4-flash-free', 'vibe/mistral-large-4'])
        with patch.object(modelswitch, '_lines', return_value=['Gemini 3 Pro', 'Gemini 3 Flash']):   # display names only: kept as before
            self.assertEqual(self.models(self.spec('agy'), p), ['Gemini 3 Pro', 'Gemini 3 Flash'])
        self.assertEqual(self.models(self.spec('claude'), p)[:5], ['opus', 'sonnet', 'haiku', 'fable', 'mythos'])
        self.assertEqual(self.calls(), [])

    def test_settings_files_give_model_names_and_nothing_else(self):
        (self.home / '.gemini').mkdir()
        (self.home / '.gemini' / 'settings.json').write_text(json.dumps(
            {'model': {'name': 'gemini-2.5-pro', 'maxSessionTurns': 20}, 'security': {'auth': {'selectedType': 'oauth-personal'}},
             'mcpServers': {'x': {'env': {'MODEL_KEY': 'not-a-model'}, 'headers': {'model': 'leak-1'}}}}))
        (self.home / '.kimi').mkdir()
        (self.home / '.kimi' / 'config.toml').write_text('default_model = "kimi-for-coding"\napi_key = "sk-secret-1"\n'
                                                       '[models."kimi-for-coding"]\nprovider = "kimi"\nmodel = "kimi-k2-provider-id"\n'
                                                       '[models.kimi-k2-turbo]\nprovider = "kimi"\n[providers.kimi]\napi_key = "sk-secret-2"\n')
        (self.home / '.config' / 'goose').mkdir(parents=True)
        (self.home / '.config' / 'goose' / 'config.yaml').write_text('GOOSE_PROVIDER: openai\nGOOSE_MODEL: gpt-5.1  # main\n'
                                                                     'OPENAI_API_KEY: sk-secret-3\nextra_models:\n  - o4-mini\n')
        (self.home / '.grok').mkdir()
        (self.home / '.grok' / 'user-settings.json').write_text(json.dumps(
            {'apiKey': 'xai-secret-4', 'defaultModel': 'grok-code-fast-1', 'models': ['grok-code-fast-1', 'grok-4-latest']}))
        (self.home / '.config' / 'crush').mkdir(parents=True)
        (self.home / '.config' / 'crush' / 'crush.json').write_text(
            '{\n  // my picks\n  "models": {"large": {"model": "claude-opus-4", "provider": "anthropic"}, "small": {"model": "gpt-5-mini"}},\n'
            '  "providers": {"openai": {"api_key": "sk-secret-5", "models": [{"id": "gpt-5", "name": "GPT 5"}]}},\n}\n')
        (self.home / '.cursor').mkdir()
        (self.home / '.cursor' / 'cli-config.json').write_text(json.dumps({'model': {'modelId': 'sonnet-4', 'displayName': 'Sonnet 4'}}))
        (self.home / '.vibe').mkdir()
        (self.home / '.vibe' / 'config.toml').write_text('active_model = "devstral-2"\n[[models]]\nname = "mistral-vibe-cli-latest"\n'
                                                       'provider = "mistral"\nalias = "devstral-2"\n')
        got = {k: model_lists.config_models(self.spec(k)) for k in ('gemini', 'kimi', 'goose', 'grok', 'crush', 'cursor-agent', 'vibe')}
        self.assertEqual(got['gemini'], ['gemini-2.5-pro'])
        self.assertEqual(got['kimi'], ['kimi-for-coding', 'kimi-k2-turbo'])
        self.assertEqual(got['goose'], ['gpt-5.1', 'o4-mini'])
        self.assertEqual(got['grok'], ['grok-code-fast-1', 'grok-4-latest'])
        self.assertEqual(got['crush'], ['claude-opus-4', 'gpt-5-mini', 'gpt-5'])
        self.assertEqual(got['cursor-agent'], ['sonnet-4'])
        self.assertEqual(got['vibe'], ['devstral-2', 'mistral-vibe-cli-latest'])
        everything = json.dumps(got)
        for secret in ('secret', 'leak', 'oauth', 'not-a-model', 'provider-id'):
            self.assertNotIn(secret, everything)
        with patch.object(modelswitch, 'load_config', return_value={'discover_models': False}):   # turned off: settings files are not read
            self.assertIsNone(self.models(self.spec('gemini')))
        self.assertIsNone(self.models(self.spec('gemini', discover=False)))
        self.assertEqual(self.models(self.spec('gemini')), ['gemini-2.5-pro'])

    def test_the_help_runs_at_most_ten_agents_a_few_minutes(self):
        paths = [fake_agent(self.bin, f'agent{n}', f'Options:\n  --model <m>  model (choices: "m{n}-a")', log=self.log) for n in range(12)]
        got = [self.models(self.spec(f'agent{n}'), p) for n, p in enumerate(paths)]
        self.assertEqual(sum(1 for g in got if g), 10)
        self.assertEqual(len(self.calls()), 10)

    def test_model_ids_on_listing_lines(self):
        for line, want in [('gpt-5', 'gpt-5'), ('  - openai/gpt-5.1-codex (default)', 'openai/gpt-5.1-codex'), ('MODEL ID   PROVIDER', None),
                           ('Available models:', None), ('----------', None), ('| glm-5.3 | Z.ai |', 'glm-5.3'), ('opus[1m]', 'opus[1m]'),
                           ('Claude Sonnet 4.5 (claude-sonnet-4.5)', 'claude-sonnet-4.5'), ('No models found', None), ('✓ \x1b[1mgrok-4\x1b[0m', 'grok-4'),
                           ('12', None), ('default', None), ('x' * 121, None)]:
            self.assertEqual(model_lists.model_id(line), want, line)


if __name__ == '__main__':
    unittest.main()
