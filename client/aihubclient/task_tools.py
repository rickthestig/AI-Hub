"""The tools a project's board work may use, applied to a task's folder before its agent starts (client aihub-1.36.0, hub 1.87.0).

The board's leader lists the tools each item needs (commands, MCP servers, network hosts, credential names) and the project's owner approves
new ones in the portal (Approvals, or the item on the board). Before a board task for a project runs here, this module asks the hub for that
project's approved list (project_tools_get, readable with this computer's own key) and gives Claude Code exactly those commands and MCP
servers as allow rules in .claude/settings.local.json in the task's folder (~/.config/ai-hub/tasks/<id>/), nothing wider:

  command  ->  Bash(<name>:*)       a program name only; shells, wildcards and anything that is not a plain name are skipped here too
  mcp      ->  mcp__<name>          the server still has to be set up on this computer; the rule only lets the agent use it

The hub's own MCP server (ai-workspace) never needs an approval, so every task run here also gets mcp__ai-workspace (client aihub-1.37.2):
board work, quick tasks and handoffs alike. Before that, an unattended Claude Code run could only call the hub's tools when the Agent Kit had
added the same rule to ~/.claude/settings.json on this computer, and a computer that never ran the kit (or ran an older one) refused every
brief_me, read_file, patch_files and checkpoint with "you haven't granted it yet". The kit's opt-out still holds: when
~/.config/ai-hub/kit.json says "allow_hub_tools": false (install_kit.py --no-allow-hub-tools), the rule is left out here too.

Network hosts and credential names are listed for the agent in the task itself (the hub adds them to TASK.md); no harness here narrows them per
project. Codex (--sandbox workspace-write) and OpenCode (run --auto) have no per-folder allow list, so their runs are not narrowed: the portal
says so where the owner approves. Nothing here ever turns on a full bypass. When the hub cannot be reached, or is older than 1.87.0, the
task runs with the hub's own rule alone.

Client aihub-1.38.0 (hub 1.98.0): tools no longer wait for the owner's OK; the leader's list is the project's at once. Before a board task
runs, the client asks the hub what it may use beyond its folder (board_task_access, only for a task this computer's key has claimed):

  use_tools false  ->  the project's tools are left out (the owner turned Use tools off for the board, the item or the task)
  folders          ->  each folder outside the task's own that the owner allowed, read or write:
                       read   Read(//path/**)                       Claude Code may read and search there, nothing else
                       write  Read(//path/**) and Edit(//path/**),  and the folder in permissions.additionalDirectories, so the
                                                                    unattended run may change files there too

A reviewer or a breakdown gets every folder read only. Each folder is checked here again before it is written: an absolute path, never the
root, a drive's root, the home folder or a folder above it, a folder that holds keys (.ssh, .gnupg, .aws ...), the AI Hub client's own
settings, or a folder inside the task's own. Windows paths (C:/x) are written as //c/x. Codex and OpenCode are not narrowed to folders.

Client aihub-1.40.1: an unattended Claude Code run here gets ENABLE_CLAUDEAI_MCP_SERVERS=false in its environment (run_env). Claude Code also
loads the connectors of the claude.ai account it is signed in to, and where that account has the AI Hub connector, the run used it
(mcp__claude_ai_Ai_Hub__...) instead of this computer's own ai-workspace server, so every brief_me, read_file and patch_files was refused:
the rule written here names only mcp__ai-workspace. With the account's connectors off, the run uses the server its rule allows. This narrows
the run and widens nothing. The connectors stay on when the project approved one (an mcp__claude_ai_ rule) or when this computer's own
environment already sets ENABLE_CLAUDEAI_MCP_SERVERS. MCP_TIMEOUT is set to 90 seconds unless already set: on a busy computer the local
server once took longer than Claude Code's 30 seconds to connect.
"""
import json
import os
import re
from pathlib import Path, PurePosixPath

SETTINGS = ('.claude', 'settings.local.json')
HUB_SERVER = 'ai-workspace'   # the hub's MCP server, as `aihub.py install claude` registers it (and install_kit.py allows it)
CLAUDE_AI = 'mcp__claude_ai_'   # how Claude Code names the tools of the claude.ai account's connectors
MCP_TIMEOUT = '90000'           # milliseconds an unattended Claude run waits for an MCP server to connect (client aihub-1.40.1)
KIT_CHOICES = ('.config', 'ai-hub', 'kit.json')   # under the home folder: this computer's Agent Kit choices (allow_hub_tools)
NAME = {'command': re.compile(r'[A-Za-z0-9][A-Za-z0-9._+-]{0,63}'), 'mcp': re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}')}
GUARDED = frozenset({'.ssh', '.gnupg', '.aws', '.azure', '.kube', '.docker', '.password-store', '.claude', '.codex', 'appdata', 'keychains'})
SYSTEM = frozenset({'etc', 'root', 'boot', 'proc', 'sys', 'dev', 'bin', 'sbin', 'usr', 'lib', 'lib32', 'lib64', 'libx32', 'run'})
DRIVE = re.compile(r'([A-Za-z]):(/.*)?')
SHELLS = frozenset({'bash', 'sh', 'zsh', 'fish', 'dash', 'ksh', 'csh', 'tcsh', 'pwsh', 'powershell', 'cmd', 'env', 'sudo', 'doas', 'su',
                    'xargs', 'nohup', 'eval', 'exec', 'busybox', 'wsl', 'nice', 'timeout', 'time', 'watch', 'script', 'expect', 'runas'})
# Programs that reach past this user or out of the task's container: a rule for any of them would let a task become root on the computer
# (`docker run --privileged -v /:/host`). A task with a development container gets one narrow rule for that container instead (apply).
HOST_ESCAPES = frozenset({'docker', 'podman', 'nerdctl', 'kubectl', 'lxc', 'incus', 'virsh', 'systemd-run', 'systemctl', 'pkexec', 'chroot',
                          'nsenter', 'unshare', 'mount', 'machinectl', 'flatpak-spawn'})
CONTAINER_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}')


def rules(tools):
    """The Claude Code allow rules for a list of approved tools (each {kind, name}). Anything that is not a plain, safe name is left out."""
    out = []
    for t in tools or []:
        if not isinstance(t, dict):
            continue
        kind, name = t.get('kind'), t.get('name')
        if kind not in NAME or not isinstance(name, str) or not NAME[kind].fullmatch(name):
            continue
        if kind == 'command':
            name = name[:-4] if name.lower().endswith('.exe') else name
            if name.lower() in SHELLS or name.lower() in HOST_ESCAPES:
                continue
            rule = f'Bash({name}:*)'
        else:
            rule = 'mcp__' + name
        if rule not in out:
            out.append(rule)
    return out


def run_env(agent, allow, env=None):
    """The environment for one unattended run of `agent` (client aihub-1.40.1): env (or this process's own) unchanged for any agent but Claude
    Code; for Claude Code, the claude.ai account's connectors off (unless `allow`, the rules written for the run, names one, or the environment
    already says) and a longer MCP connect timeout, so the run reaches the hub through the ai-workspace server its rule allows."""
    if agent != 'claude':
        return env
    out = dict(os.environ if env is None else env)
    if 'ENABLE_CLAUDEAI_MCP_SERVERS' not in out and not any(isinstance(r, str) and r.startswith(CLAUDE_AI) for r in allow or []):
        out['ENABLE_CLAUDEAI_MCP_SERVERS'] = 'false'
    out.setdefault('MCP_TIMEOUT', MCP_TIMEOUT)
    return out


def hub_tools_allowed(home=None):
    """False only when this computer opted out of letting unattended runs call the hub's tools (install_kit.py --no-allow-hub-tools)."""
    path = Path(home or Path.home()).joinpath(*KIT_CHOICES)
    try:
        data = json.loads(path.read_text(encoding='utf-8') or '{}')
    except (OSError, ValueError):
        return True
    return not (isinstance(data, dict) and data.get('allow_hub_tools') is False)


def fetch(hub, project):
    """The project's approved tools from the hub, or None when it cannot say (unreachable, older than 1.87.0, or the key may not read it)."""
    try:
        got = hub.api('project_tools_get', project_id=project)
    except Exception:  # noqa: BLE001 - a missing list never stops the task; it runs as before
        return None
    return got.get('tools') if isinstance(got, dict) and isinstance(got.get('tools'), list) else None


def access(hub, t):
    """What a board task may use beyond its folder ({use_tools, folders}), or None when the hub cannot say (older than 1.98.0, not a board task,
    or unreachable): then it runs as before."""
    if t.get('from_device') != 'web' or not t.get('id'):
        return None
    try:
        got = hub.api('board_task_access', handoff_id=t['id'])
    except Exception:  # noqa: BLE001 - an older hub or a quick task from the portal: nothing beyond the folder
        return None
    return got if isinstance(got, dict) and got.get('board') else None


def folder_rule_path(path, folder, home=None):
    """The folder as Claude Code's rules write an absolute path (//abs/path or //c/x), or None when it is never given here."""
    if not isinstance(path, str) or not path or len(path) > 400 or any(c in path for c in '*?$~' + chr(0) + chr(10)):
        return None
    p = path.replace(chr(92), '/')
    m = DRIVE.fullmatch(p)
    if m:
        rest = PurePosixPath(m.group(2) or '/')
        parts = [x for x in rest.parts if x != '/']
        if not parts or '..' in parts:
            return None
        rule = '//' + m.group(1).lower() + '/' + '/'.join(parts)
        local = Path(m.group(1) + ':/' + '/'.join(parts))
    else:
        if not p.startswith('/') or p.startswith('//'):
            return None
        pp = PurePosixPath(p)
        parts = [x for x in pp.parts if x != '/']
        if not parts or '..' in parts:
            return None
        rule = '//' + '/'.join(parts)
        local = Path('/' + '/'.join(parts))
    if any(x.lower() in GUARDED for x in parts):
        return None
    if not m and parts[0] in SYSTEM:
        return None
    home = Path(home or Path.home())
    for near, wide in ((home, False), (home / '.config' / 'ai-hub', True), (Path(folder), True)):
        try:
            near = near.resolve()
        except OSError:
            continue
        if _under(near, local) or (wide and _under(local, near)):   # the home folder or above it; inside or above the client's own
            return None
    return rule


def _under(a, b):
    """Whether folder a is folder b or inside it (by path parts, without touching the disk)."""
    pa = [x.lower() for x in Path(a).parts]
    pb = [x.lower() for x in Path(b).parts]
    return len(pa) >= len(pb) and pa[:len(pb)] == pb


def apply(hub, t, folder, home=None, container=''):
    """Before a task runs in `folder`: write the hub's own MCP server and, for board work for a project, its project's commands and MCP servers
    as Claude Code allow rules (unless Use tools is off for it), and the folders outside its own that the owner allowed. Returns the rules
    written ([] when there are none). container: the task's own development container, which gets one rule, docker exec into it."""
    project = t.get('project') or ''
    web = t.get('from_device') == 'web'
    board = web and isinstance(project, str) and bool(project)
    got = access(hub, t) if web else None
    use = not (got and got.get('use_tools') is False)
    allow = [f'mcp__{HUB_SERVER}'] if hub_tools_allowed(home) else []
    allow += [r for r in (rules(fetch(hub, project)) if board and use else []) if r not in allow]
    if isinstance(container, str) and CONTAINER_NAME.fullmatch(container):
        allow.append(f'Bash(docker exec {container}:*)')
    dirs = []
    for f in (got or {}).get('folders') or []:
        if not isinstance(f, dict):
            continue
        rule = folder_rule_path(f.get('path'), Path(folder).resolve(), home)
        if not rule:
            continue
        add = [f'Read({rule}/**)'] + ([f'Edit({rule}/**)'] if f.get('access') == 'write' else [])
        allow += [r for r in add if r not in allow]
        if f.get('access') == 'write' and f['path'] not in dirs:
            dirs.append(f['path'].replace(chr(92), '/'))
    path = folder.joinpath(*SETTINGS)
    if not allow and not path.exists():
        return []
    try:
        have = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    except (OSError, ValueError):
        have = {}
    if not isinstance(have, dict):
        have = {}
    perms = have.get('permissions') if isinstance(have.get('permissions'), dict) else {}
    # The list is the project's as it stands now: an earlier run's rules for a tool or folder taken off since are dropped, never kept.
    perms['allow'] = allow
    perms.pop('defaultMode', None)   # never a bypass
    if dirs:
        perms['additionalDirectories'] = dirs   # only the folders the owner allowed for writing
    else:
        perms.pop('additionalDirectories', None)
    have['permissions'] = perms
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(have, indent=2) + '\n', encoding='utf-8')
    return allow
