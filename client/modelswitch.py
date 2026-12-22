#!/usr/bin/env python3
"""AI Hub model switch: when the coding agent you are using runs out (usage limit, billing),
back the work up to the AI Hub and carry on in another agent/model installed on this computer.

  modelswitch.py detect [--models]     list the agent CLIs (and local models) found here
  modelswitch.py choose                ask which agent/model to fall back to, in order
  modelswitch.py install claude        make Claude Code call this program when it hits a limit
  modelswitch.py statusline            Claude status line command: shows what is left and arms a handoff when a meter is low
  modelswitch.py guard claude          Claude hook: when armed, tells the agent to write the handoff, push, and switch
  modelswitch.py now [--from AGENT]    switch right now, by hand (any agent, any reason)
  modelswitch.py run AGENT [ARGS...]   run an agent; offer to switch when it exits
  modelswitch.py back                  return to the agent that ran out, in the same conversation (offered automatically when its limit should have reset)
  modelswitch.py send [--to COMPUTER]  hand this project to another of your computers (hostname or pc-… id reaches every client
                                       enrolled there; a client name or id reaches just that one; see `aihub.py computers`)
  modelswitch.py pickup                on that computer: fetch the project and open an agent on it
  modelswitch.py carry accept on      let handoffs from your other computers bring their agent conversation here (off by default;
                                       send it with `send --with-conversation`; docs/conversation-carry.md)
  modelswitch.py inbox                 list handoffs waiting for this computer
  modelswitch.py status                show the saved choice and what would run next
  modelswitch.py usage [--agent NAME] [--report]   what this computer's own usage stats say about each agent (meters, limits hit,
                                       switches); --report tells the AI Hub about the agents that are out, so its board waits for them

Python 3.10+, standard library only. Lives next to aihub.py and reuses its connection.
Nothing here reads or uploads keys. The transcript excerpt stays in .aihub/ (never uploaded). A whole conversation leaves this computer
only with a handoff you send with --with-conversation, cleaned of secrets and sealed for the other computer (aihubclient/conversation_carry.py).
"""
import argparse, contextlib, hashlib, json, os, re, shlex, shutil, socket, subprocess, sys, time
from pathlib import Path
from urllib.parse import urlencode, quote as urlquote

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aihub  # noqa: E402  (the sync client in the same folder)

SWITCH_CONFIG = aihub.CONFIG.with_name('switch.json')
STATE_DIR = Path(os.environ.get('XDG_STATE_HOME') or Path.home() / '.local' / 'state') / 'ai-hub'
STATE_FILE = STATE_DIR / 'switch-state.json'
BLOCK_BEGIN, BLOCK_END = '<!-- aihub-switch:begin -->', '<!-- aihub-switch:end -->'
DEFAULT_SWITCH_ON = ['rate_limit', 'billing_error']  # Claude Code StopFailure error types that mean "this model is out"
PROJECTS_FILE = aihub.CONFIG.with_name('projects.json')  # project id -> folder on this computer, learned as projects are used
DEFAULT_BACK_HOURS = 5  # used when the limit message gives no reset time (Claude's usage window is five hours)
DEFAULT_LOW_PERCENT = 5   # switch when 5% or less is left
DEFAULT_WATCH = ['five_hour', 'seven_day', 'spend_limit']  # add 'context' to also hand off when the context window is nearly full
LOW_DIR = STATE_DIR / 'low'  # one small file per (session, meter window) that ran low; stops the same warning firing twice
DEBOUNCE = 60          # seconds: a burst of failures from one stuck turn triggers one switch
CASCADE_WINDOW = 6 * 3600  # within this window each new failure moves one step further down the list
USAGE_LEFT_EVERY = 600     # seconds between the status line's reports of usage left (hub 1.61.0, the agent board; STATE_DIR/usage-left.json)
USAGE_LEFT_STEP = 10

# How to start each agent with an opening prompt. `prompt` and `model` are argument templates;
# prompt None means the CLI has no flag for an interactive opening prompt (or it is not verified),
# so the prompt is put on the clipboard and in a file instead. Override or add entries under
# "agents" in switch.json. `verified` records whether the flags were checked against --help.
AGENTS = {
    'claude':       dict(name='Claude Code', bin='claude', prompt=['{prompt}'], model=['--model', '{model}'],
                         models=['opus', 'sonnet', 'haiku', 'fable', 'mythos'], resume=['--resume', '{session}'], continue_=['--continue'],
                         desktop={'scheme': 'claude'}, headless=['-p', '{prompt}', '--permission-mode', 'acceptEdits'], verified=True),
    'codex':        dict(name='Codex', bin='codex', prompt=['{prompt}'], model=['-m', '{model}'],
                         resume=['resume', '{session}'], continue_=['resume', '--last'],
                         desktop={'scheme': 'codex'}, headless=['exec', '--sandbox', 'workspace-write', '--skip-git-repo-check', '{prompt}'], verified=True,
                         models_from='codex_config'),
    # `headless` runs the agent once without a person (unattended handoffs and quick tasks). Checked against the CLIs' own help and a run
    # outside a git repository (Dec 2026: claude 2.1.334, codex-cli 0.173.0, opencode 1.19.6). Codex dropped `exec --full-auto`, and outside a
    # git repository it refuses to start without --skip-git-repo-check (pickup and task folders are not repositories); `--sandbox
    # workspace-write` is what --full-auto set and older versions have it too. Override under agents.<name>.headless if a computer differs.
    # `models`: a fixed list of the names its --model takes (Claude Code's aliases; add more under agents.claude.models in switch.json);
    # `list`: its own command that lists them (OpenCode's includes a bridge's models, such as vibe/mistral-large-4); `models_from`: read
    # them from its own settings (Codex: the model and each profile's model in ~/.codex/config.toml, and its models cache). client aihub-1.29.0
    'opencode':     dict(name='OpenCode', bin='opencode', prompt=['--prompt', '{prompt}'], model=None, headless_model=['-m', '{model}'],
                         resume=['--session', '{session}'], continue_=['--continue'],
                         list=['opencode', 'models'], headless=['run', '--auto', '{prompt}'], verified=True),
    'copilot':      dict(name='GitHub Copilot CLI', bin='copilot', prompt=['-i', '{prompt}'], model=['--model', '{model}'], verified=True),
    'agy':          dict(name='Antigravity', bin='agy', prompt=['-i', '{prompt}'], model=['--model', '{model}'],
                         resume=['--resume', '{session}'], continue_=['--continue'],
                         list=['agy', 'models'], headless=['-p', '{prompt}', '--mode', 'accept-edits'], verified=True),
    'pi':           dict(name='Pi', bin='pi', prompt=['{prompt}'], model=['--model', '{model}'], verified=True),
    'devin':        dict(name='Devin', bin='devin', prompt=['--', '{prompt}'], model=['--model', '{model}'],
                         list=['devin', 'models'], verified=True),
    'gemini':       dict(name='Gemini CLI', bin='gemini', prompt=['-i', '{prompt}'], model=['-m', '{model}'], verified=False),
    'qwen':         dict(name='Qwen Code', bin='qwen', prompt=['-i', '{prompt}'], model=['-m', '{model}'], verified=False),
    'kimi':         dict(name='Kimi Code', bin='kimi', prompt=None, model=['-m', '{model}'], verified=True),
    'crush':        dict(name='Crush', bin='crush', prompt=None, model=None, list=['crush', 'models'], verified=True),
    'amp':          dict(name='Amp', bin='amp', prompt=None, model=None, verified=True),
    'cursor-agent': dict(name='Cursor Agent', bin='cursor-agent', prompt=None, model=None, verified=False),
    'omp':          dict(name='Oh My Pi', bin='omp', prompt=None, model=None, verified=False),
    'grok':         dict(name='Grok CLI', bin='grok', prompt=None, model=None, verified=False),
    'kilo':         dict(name='Kilo Code', bin='kilo', prompt=None, model=None, verified=False),
    'kiro-cli':     dict(name='Kiro CLI', bin='kiro-cli', prompt=None, model=None, verified=False),
    'ori':          dict(name='Ori', bin='ori', prompt=None, model=None, verified=False),
    'dsh':          dict(name='DeepSeek dsh', bin='dsh', prompt=None, model=None, verified=False),
    'freebuff':     dict(name='Freebuff', bin='freebuff', prompt=None, model=None, verified=False),
    'muse':         dict(name='Muse', bin='muse', prompt=None, model=None, verified=False),
    'aider':        dict(name='Aider', bin='aider', prompt=None, model=['--model', '{model}'], verified=False),
    'goose':        dict(name='Goose', bin='goose', prompt=None, model=None, verified=False),
    'vibe':         dict(name='Mistral Vibe', bin='vibe', prompt=None, model=None, verified=False),
}
# Client aihub-1.32.0: an agent with no fixed list and no listing command still gets a model list, from its own --help and its own settings
# files (model keys only); see aihubclient/model_lists.py. Turn that off with "discover_models": false in switch.json.


def say(*a):
    print(*a, file=sys.stderr, flush=True)


# ---------------------------------------------------------------- config and state

def load_config():
    try:
        conf = aihub.load(SWITCH_CONFIG)
    except FileNotFoundError:
        conf = {}
    except (ValueError, OSError) as e:
        raise RuntimeError(f'{SWITCH_CONFIG} is unreadable ({e}); fix or delete it') from e
    conf.setdefault('chain', [])
    conf.setdefault('switch_on', list(DEFAULT_SWITCH_ON))
    conf.setdefault('auto_back', True)              # open a "switch back?" window when the limit should have reset
    conf.setdefault('back_after_hours', DEFAULT_BACK_HOURS)
    conf.setdefault('low_percent', DEFAULT_LOW_PERCENT)   # hand off when this much (or less) is left on a watched meter
    conf.setdefault('watch', list(DEFAULT_WATCH))          # five_hour, seven_day, spend_limit, context
    conf.setdefault('launch_mode', 'auto')  # per agent: its desktop app where one is registered, else its CLI in a terminal
    if conf['launch_mode'] not in ('auto', 'desktop', 'terminal'):
        raise RuntimeError('launch_mode must be auto, desktop or terminal')
    return conf


def registry(conf=None):
    """Built-in agents plus any the user described under "agents" in switch.json."""
    reg = {k: dict(v) for k, v in AGENTS.items()}
    for key, spec in ((conf or {}).get('agents') or {}).items():
        if isinstance(spec, dict):
            reg[key] = {**reg.get(key, {'name': key, 'bin': key, 'prompt': None, 'model': None}), **spec, 'verified': True}
    return reg


def load_state():
    try:
        return aihub.load(STATE_FILE)
    except (FileNotFoundError, ValueError, OSError):
        return {}


def parse_entry(text):
    """'codex' or 'opencode:provider/model' -> {'agent':..., 'model':...}"""
    agent, _, model = text.strip().partition(':')
    if not agent:
        raise RuntimeError('Empty agent name')
    return {'agent': agent.strip(), 'model': model.strip()}


def entry_label(entry, reg):
    spec = reg.get(entry['agent'], {})
    return spec.get('name', entry['agent']) + (f" ({entry['model']})" if entry.get('model') else '')


def entry_key(entry):
    return entry['agent'] + ':' + (entry.get('model') or '')


# ---------------------------------------------------------------- detection

def detect(conf=None):
    """Installed targets: (key, spec, path), each openable the way launch_kind says."""
    conf = load_config() if conf is None else conf
    found = []
    for key, spec in registry(conf).items():
        kind = launch_kind(conf, spec)
        if kind:
            found.append((key, spec, desktop_available(spec) if kind == 'desktop' else agent_bin(spec)))
    return found


def agent_bin(spec):
    """Full path of an agent's CLI. A login service often has a shorter PATH than the user's shell, so the usual
    per-user install folders are checked as well."""
    found = shutil.which(spec['bin'])
    if found or os.sep in spec['bin']:
        return found
    home = Path.home()
    for folder in (home / '.local' / 'bin', home / 'bin', home / '.opencode' / 'bin', home / '.bun' / 'bin', home / '.npm-global' / 'bin',
                   home / '.cargo' / 'bin', home / '.local' / 'share' / 'pnpm', Path('/usr/local/bin'), Path('/opt/homebrew/bin'), Path('/snap/bin')):
        for ext in [''] + (os.environ.get('PATHEXT', '.EXE;.CMD;.BAT').split(';') if os.name == 'nt' else []):
            candidate = folder / (spec['bin'] + ext)
            if candidate.is_file() and os.access(candidate, os.X_OK):
                return str(candidate)
    return None


def launch_kind(conf, spec):
    """How this agent is opened on this computer: 'desktop' (its app), 'terminal' (its CLI) or None (not installed).
    launch_mode auto prefers the app and falls back to the CLI; desktop and terminal allow only that one."""
    mode = conf.get('launch_mode', 'auto')
    if mode in ('auto', 'desktop') and desktop_available(spec):
        return 'desktop'
    if mode in ('auto', 'terminal') and agent_bin(spec):
        return 'terminal'
    return None


def desktop_available(spec):
    desktop = spec.get('desktop') or {}
    command = desktop.get('command')
    if isinstance(command, dict):
        command = command.get(sys.platform)
    if isinstance(command, list) and command:
        return shutil.which(command[0])
    scheme = desktop.get('scheme')
    if scheme not in ('codex', 'claude'):
        return None
    if sys.platform == 'win32':
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, scheme):
                return scheme + '://'
        except OSError:
            return None
    if sys.platform.startswith('linux') and shutil.which('xdg-mime') and shutil.which('xdg-open'):
        rows = _lines(['xdg-mime', 'query', 'default', 'x-scheme-handler/' + scheme], timeout=5)
        return rows[0] if rows else None
    return None


# ---------------------------------------------------------------- handoff material

def project_root(cwd):
    """(root, enrolled). Falls back to the folder itself when it is not an AI Hub project."""
    try:
        return aihub.root_at(cwd), True
    except RuntimeError:
        return Path(cwd).resolve(), False


def quote(text, limit):
    text = (text or '(not recorded)').strip()
    if len(text) > limit:
        text = text[:limit] + ' …[cut]'
    return '\n'.join('> ' + ln for ln in text.splitlines())


# ---------------------------------------------------------------- launching

LAST_SESSION = '--last--'  # a session value meaning "this agent's most recent conversation in the folder" (its `continue_` flags)
CONVERSATIONS = 'conversations.json'  # in a project's .aihub folder: this computer's latest conversation per agent (never uploaded)
SESSION_ID = re.compile(r'[A-Za-z0-9][\w.:-]{0,127}')  # a conversation id an agent's resume flags may be given; never a leading dash
SAFE_ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,127}')  # safe project / handoff identifier for local filenames


# ---------------------------------------------------------------- another computer


def hub(op, **args):
    try:
        return aihub.api(op, **args)
    except RuntimeError as e:
        if 'Unknown operation' in str(e):
            raise RuntimeError('This hub is older than the handoff feature: update the hub first') from e
        raise


# Signs in an agent's output that it stopped because the account is out of usage (not because the task failed).
OUT_OF_USAGE = re.compile(r'rate.?limit|usage limit|quota|billing|insufficient (credit|balance|funds)|out of credit|limit reached|too many requests|\b429\b', re.I)


class OutOfUsage(RuntimeError):
    pass


# ---------------------------------------------------------------- low-usage trigger (status line + hooks)
# Claude Code only shows the remaining usage to the *status line* command (rate_limits.* and context_window.*),
# not to hooks. So: the status line notices a meter is low and arms a flag file; the guard hook (PostToolUse /
# UserPromptSubmit / Stop) sees the flag and tells the agent to write the handoff, push, and run `now`.


METER_NAMES = {'five_hour': '5-hour usage', 'seven_day': 'weekly usage', 'spend_limit': 'spend limit', 'context': 'context window'}


class _Here:
    """This program as an object for its modules in aihubclient/: each attribute is read from (and set in) the live globals, so tests can
    patch them, whatever name the program was loaded under."""
    def __getattr__(self, name):
        try:
            return globals()[name]
        except KeyError:
            raise AttributeError(name) from None

    def __setattr__(self, name, value):
        globals()[name] = value


HERE = _Here()


def client_part(name):
    """A module of this client in aihubclient/ beside this program; aihub.client_part fetches it from the hub when it is missing."""
    return aihub.client_part(name)


# ---- The handoff commands live in aihubclient/ (client aihub-1.17.0 onward). Each name in FORWARDED is made below by _forward: it loads its
# module and passes this program, so aihub.py, the receiver and tests still find every name here, and tests can patch it here.
FORWARDED = {
    'switch_launch': ('start_desktop build_argv to_clipboard notify terminal_command spawn_window start_in_window start_agent launch '
        'spawn_detached via_cmd cmd_safe prompt_file_for pointer cmd_argv'),
    'switch_back': ('pick_next transcript_tail last_prompt mark_context write_note waiting_files backup continuation_prompt out_of_usage usage_line '
        'plan_back switch cmd_hook cmd_now cmd_run'),
    'switch_return': 'parse_reset cmd_back_wait back_session cmd_back',
    'switch_handoffs': ('remember known_folder remember_conversation handoff_conversation cmd_send send_overflow resolve_model cmd_overflow '
        'cmd_handoff_model headless_argv run_headless headless_pickup cmd_sent tasks_waiting_note cmd_inbox cmd_pickup'),
    'switch_usage': ('_lines list_models codex_models ollama_models cmd_detect ask_chain cmd_choose usage_metrics report_usage_left '
        'cmd_statusline low_instruction cmd_guard settle_low_flags cmd_install cmd_status'),
    'usage_here': 'cmd_usage',
    'conversation_carry': 'cmd_carry',
}


def _forward(module, name):
    """A function named `name` that runs aihubclient/<module>.py's own `name` with this program as its first argument."""
    def call(*args, **kwargs): return getattr(client_part(module), name)(HERE, *args, **kwargs)
    call.__name__ = call.__qualname__ = name; call.__doc__ = f'aihubclient/{module}.py: {name}(hub, ...)'
    return call


for _module, _names in FORWARDED.items():
    for _name in _names.split(): globals()[_name] = _forward(_module, _name)
del _module, _names, _name
# aihubclient/usage_here.py under other names (client aihub-1.34.0, hub 1.81.0)
def usage_stats(*args, **kwargs): return client_part('usage_here').stats(HERE, *args, **kwargs)
def report_limit(*args, **kwargs): return client_part('usage_here').report(HERE, *args, **kwargs)


COMMANDS = {'detect': 'cmd_detect', 'choose': 'cmd_choose', 'install': 'cmd_install', 'hook': 'cmd_hook', 'now': 'cmd_now', 'run': 'cmd_run',
            'status': 'cmd_status', 'back': 'cmd_back', 'back-wait': 'cmd_back_wait', 'send': 'cmd_send', 'sent': 'cmd_sent', 'overflow': 'cmd_overflow',
            'handoff-model': 'cmd_handoff_model', 'pickup': 'cmd_pickup', 'inbox': 'cmd_inbox', 'statusline': 'cmd_statusline', 'guard': 'cmd_guard',
            'usage': 'cmd_usage', 'carry': 'cmd_carry'}


def build_parser():
    """The command line (aihubclient/switch_parser.py, client aihub-1.57.0)."""
    return client_part('switch_parser').build_parser(__doc__)


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.cmd == 'launch':
        try:
            code = launch(args.dir, args.from_agent, args.entry, args.session)
        except Exception as e:  # this window was opened for the user: never let it vanish with the reason
            print('AI Hub model switch failed:', e)
            if sys.stdin.isatty():
                input('Press Enter to close. ')
            code = 1
        sys.exit(code or 0)
    code = globals()[COMMANDS[args.cmd]](args)
    if args.cmd == 'usage' and code:
        sys.exit(code)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as e:
        print('AI Hub model switch:', e, file=sys.stderr)
        sys.exit(1)
