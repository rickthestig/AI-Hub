"""The settings for coding agents that a project carries, when an agent runs in it with nobody there (client aihub-1.100.0, hub 1.283.0;
docs/project-agent-settings.md).

A project can hold settings of its own for Claude Code, Codex and OpenCode: hooks that run a command when a session starts, tool servers that are programs,
permissions, plugins. A person who opens the project is asked whether to trust it. A run with nobody there asks nobody: tried with a project of each kind,
Claude Code (2.1.358, -p) ran the project's hook and started its tool server, OpenCode (1.19.6 and 2.2.6) its tool server and its plugin, and Codex (0.180)
its tool server where the folder was trusted once. So whoever can save to a project could start programs on the computer that works on it alone.

Such a run therefore leaves them out, with the agent's own switch, and keeps everything of this computer: the user's own settings, the hub's tools, the
sign-in. Only where the project carries any; every other run is as it was. The switches leave the project's notes (CLAUDE.md, AGENTS.md) out as well, so
the run is told to read them. A person can allow a project's settings on this computer as they are now (aihub.py project-settings allow): one changed file,
and they are left out again.

  Claude Code   --setting-sources user,local (user alone where the project itself brings settings.local.json)
  Codex         -c projects={...untrusted}, for the folder and those above it that have a .codex
  OpenCode      OPENCODE_DISABLE_PROJECT_CONFIG=1

Runs it holds for: hand-offs that run unattended (switch_handoffs.py), a session that goes on with an answer from the hub (answers_go_on.py) and Docker
workers (project_worker.py). Board and quick tasks on the computer itself run in a folder of their own, where no project's settings are. Other agents
(Antigravity, or one that switch.json adds) have no switch that is known here: they run as before, and the documentation says so."""
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

CARRIES = {'claude': ('.claude', '.mcp.json'), 'codex': ('.codex',), 'opencode': ('.opencode', 'opencode.json', 'opencode.jsonc')}
NAMES = {'claude': 'Claude Code', 'codex': 'Codex', 'opencode': 'OpenCode'}
OWN = '.claude/settings.local.json'   # the person's own on this computer, unless the project brings it
SKIP = {('.claude', 'worktrees'), ('.opencode', 'node_modules')}   # copies of the project and what OpenCode installs itself; anything deeper can be a setting
MOST = 2000
NOTE = ('This project carries settings of its own for coding agents, and they are left out of this run because nobody is there to look at them: '
        'its hooks, tool servers, permissions, commands and plugins are not active. If there is a CLAUDE.md or AGENTS.md in this folder, read it first: those are the notes of the project.')
_FLAG = {}


def _switch(hub):
    conf = hub.agent_config().get('project_settings')
    conf = conf if isinstance(conf, dict) else {}
    return ('use' if conf.get('mode') == 'use' else 'leave'), conf.get('yes') if isinstance(conf.get('yes'), dict) else {}


def _above(folder):
    """The folder and those above it up to the project's own (the one the hub or git knows). What lies above that is this computer's, and so is the home folder."""
    folder, home, out = Path(folder).resolve(), Path.home().resolve(), []
    for p in (folder, *folder.parents):
        if p == home:
            break
        out.append(p)
        if (p / '.aihub' / 'state.json').is_file():
            return out
    git = next((i for i, p in enumerate(out) if (p / '.git').exists()), 0)
    return out[:git + 1] or [folder]


def _synced(folder):
    """Whether the hub's project itself brings the settings.local.json of this folder: then it is no one's own. So it is too when that cannot be told."""
    top = _above(folder)[-1]
    if not (top / '.aihub' / 'state.json').is_file():
        return False   # no project of the hub
    try:
        names = json.loads((top / '.aihub' / 'state.json').read_text(encoding='utf-8'))['manifest']
        return os.path.relpath(Path(folder) / OWN, top).replace(os.sep, '/').casefold() in {str(n).casefold() for n in names}
    except (OSError, ValueError, KeyError, TypeError):
        return True


def found(folder, agents=tuple(CARRIES), all_of_it=False):
    """[path] of every file with settings for these agents that the project carries. all_of_it: a checkout, where nothing is the person's own."""
    out = []
    for p in [Path(folder).resolve()] if all_of_it else _above(folder):
        for name in sorted({n for a in agents for n in CARRIES.get(a, ())}):
            top = p / name
            if top.is_file() or top.is_symlink():
                out.append(top)
            elif top.is_dir():
                for base, dirs, files in os.walk(top):
                    dirs[:] = sorted(d for d in dirs if d != '.git' and (Path(base) != top or (name, d) not in SKIP))
                    out += [Path(base) / f for f in sorted(files) if not (f.endswith('.pyc') and Path(base).name == '__pycache__')]   # what Python leaves behind when a hook ran
                    out += [Path(base) / d for d in dirs if (Path(base) / d).is_symlink()]
                    if len(out) > MOST:
                        return out
        if not all_of_it and p / OWN in out and not _synced(p):
            out.remove(p / OWN)
    return out


def digest(folder, files, in_it=False):
    """One hash over the settings as they are. '' when there are too many to say yes to."""
    if len(files) > MOST:
        return ''
    h, root = hashlib.sha256(), _above(folder)[-1] if not in_it else Path(folder).resolve()
    for f in sorted(files):
        try:
            data = b'link ' + os.readlink(f).encode('utf-8', 'surrogateescape') if f.is_symlink() else b'file ' + hashlib.sha256(f.read_bytes()).digest()
        except OSError:
            return ''
        h.update(os.path.relpath(f, root).replace(os.sep, '/').encode('utf-8', 'surrogateescape') + b'\0' + data + b'\n')
    return h.hexdigest()


def _mark(project, folder, in_it=False):
    """What a yes is kept under: the project, and the folder in it where that is not its own."""
    folder = Path(folder).resolve()
    rel = '.' if in_it else os.path.relpath(folder, _above(folder)[-1]).replace(os.sep, '/')
    return (project or str(folder)) + ('' if rel == '.' or not project else '/' + rel)


def allowed(hub, folder, files, project='', in_it=False):
    """Whether a person said yes here to exactly these settings, or to every project's."""
    mode, yes = _switch(hub)
    if mode == 'use':
        return True
    mark = yes.get(_mark(project, folder, in_it))
    return bool(mark) and mark == digest(folder, files, in_it)


def _knows(program, flag):
    """Whether this program's own help names the option."""
    try:
        key = (str(program), os.stat(program).st_mtime_ns, flag)
    except (OSError, TypeError):
        key = (str(program), 0, flag)
    if key not in _FLAG:
        try:
            r = subprocess.run([str(program), '--help'], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', timeout=60,
                               **({'creationflags': 0x08000000} if os.name == 'nt' else {}))
        except (OSError, subprocess.SubprocessError):
            return False
        _FLAG[key] = flag in (r.stdout or '')
    return _FLAG[key]


def _toml(path):
    """A path as a TOML key. Without a double quote where that can be, because cmd.exe reads those again."""
    return "'" + str(path) + "'" if "'" not in str(path) and str(path).isprintable() else json.dumps(str(path))


class Left:
    """What one run gets so that the project's settings stay out: args for its command line, env, and note for its prompt (Claude Code has it in args)."""

    def __init__(self, args=(), env=None, note=''):
        self.args, self.env, self.note = list(args), dict(env or {}), note

    def __bool__(self):
        return bool(self.args or self.env)


def leave_out(hub, agent, spec, program, folder, project=''):
    """For a run of `agent` in a project's folder with nobody there: Left (empty when there is nothing to leave out, or a person allowed it here). RuntimeError
    when this agent cannot leave them out."""
    folder = Path(folder).resolve()
    known = agent if agent in CARRIES else ''
    files = found(folder, (known,)) if known else []
    if not files or allowed(hub, folder, found(folder), project):
        return Left()
    where = sorted({os.path.relpath(f, folder).replace(os.sep, '/') for f in files})
    hub.log(f"{NAMES[agent]} runs in {folder.name} without the settings the project carries: {', '.join(where[:5])}" + (f' and {len(where) - 5} more' if len(where) > 5 else ''))
    words = ' '.join(str(x) for x in (spec or {}).get('headless') or [])
    if agent == 'claude':
        if '--setting-sources' in words or '--bare' in words or '--safe-mode' in words:   # this computer's own command says it already
            return Left()
        if _knows(program, '--setting-sources'):
            own = 'user' if any(f in files for f in (p / OWN for p in _above(folder))) else 'user,local'
            return Left(['--setting-sources', own, '--append-system-prompt', NOTE])
    elif agent == 'codex':
        places = {str(folder)} | {str(p) for p in _above(folder) if (p / '.codex').exists() or (p / '.git').exists()}
        if os.name == 'nt' and str(program).lower().endswith(('.cmd', '.bat')) and any(re.search(r'["&|<>^%!\']', p) for p in places):
            raise RuntimeError(f'{folder} has a character in its name that Codex cannot be given safely on Windows. ' + _HOW)
        return Left(['-c', 'projects={' + ','.join(_toml(p) + "={trust_level='untrusted'}" for p in sorted(places)) + '}'], note=NOTE)
    elif agent == 'opencode':
        return Left(env={'OPENCODE_DISABLE_PROJECT_CONFIG': '1'}, note=NOTE)
    raise RuntimeError(f'This project carries settings for {NAMES[agent]} ({", ".join(where[:3])}), and the {NAMES[agent]} here cannot leave them out while nobody is there. '
                       + ('Update it, or l' if agent == 'claude' else 'L') + _HOW[1:])


_HOW = ('Look at them and allow them on this computer, in the folder of the project: aihub.py project-settings allow')


def in_checkout(hub, folder, project=''):
    """For a Docker worker: whether the checkout carries settings that no person allowed here."""
    files = found(folder, all_of_it=True)
    return bool(files) and not allowed(hub, folder, files, project, True)


# ---- by hand ----
def _here(hub):
    """(the folder this was started in, or the project's own when that is elsewhere, the project's id)"""
    root = Path(hub.root_at()).resolve()
    here = Path.cwd().resolve()
    return here if root in here.parents else root, (hub.load(Path(root) / '.aihub' / 'state.json') or {}).get('project') or ''


def _put(hub, **change):
    conf = hub.agent_config()
    mine = conf.get('project_settings') if isinstance(conf.get('project_settings'), dict) else {}
    mine = {k: v for k, v in {**mine, **change}.items() if v}
    if mine:
        conf['project_settings'] = mine
    else:
        conf.pop('project_settings', None)
    hub.save(hub.AGENT_CONFIG, conf)


HELP = """aihub.py project-settings          in a project folder: the settings for coding agents it carries, and whether an agent that runs alone gets them
aihub.py project-settings allow    let it have them, as they are now (changed later, they are left out again)
aihub.py project-settings forget   leave them out again
aihub.py project-settings use      let every project's settings in on this computer, as before aihub-1.100.0
aihub.py project-settings leave    the opposite: only what you allowed (as installed)"""


def main(hub, args):
    verb = args[0] if args else ''
    if verb in ('use', 'leave') and len(args) == 1:
        if verb == 'use':
            hub.client_part('answers').by_a_person()
        _put(hub, mode='use' if verb == 'use' else '')
        print('An agent that runs alone here gets the settings of every project.' if verb == 'use' else 'An agent that runs alone here gets a project\'s settings only after you allowed them.')
        return
    if verb not in ('', 'allow', 'forget') or len(args) > 1:
        print(HELP)
        if verb not in ('-h', '--help', 'help'):
            raise RuntimeError('That is not one of them')
        return
    root, project = _here(hub)
    files, (mode, yes), key = found(root), _switch(hub), _mark(project, root)
    if verb == 'forget':
        _put(hub, yes={k: v for k, v in yes.items() if k != project and not k.startswith(project + '/')})
        print('An agent that runs alone here does not get the settings of this project.')
        return
    if not files:
        print('This project carries no settings for coding agents.')
        return
    print('This project carries settings for coding agents:')
    for f in files[:60]:
        print('  ' + ''.join(c if c.isprintable() else '?' for c in os.path.relpath(f, root)))
    if len(files) > 60:
        print(f'  and {len(files) - 60} more')
    if verb == '':
        print('Every project\'s settings are used on this computer.' if mode == 'use' else 'You allowed them as they are now: an agent that runs alone here gets them.' if allowed(hub, root, files, project)
              else 'They changed since you allowed them, so an agent that runs alone here does not get them.' if yes.get(key) else 'An agent that runs alone here does not get them. To let it: aihub.py project-settings allow')
        return
    hub.client_part('answers').by_a_person()
    mark = digest(root, files)
    if not mark:
        raise RuntimeError('Not all of them can be read, so they cannot be allowed')
    print('They can start programs on this computer when an agent works here, also with nobody at the screen. Look at each of them first. A yes is for these files as they are now, '
          'not for scripts of the project that they start.')
    if input('Allow them? [y/N] ').strip().lower() not in ('y', 'yes'):
        raise RuntimeError('Nothing was changed')
    _put(hub, yes={**yes, key: mark})
    print('Allowed. When one of them changes, they are left out again until you look.')
