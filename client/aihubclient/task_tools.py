"""The tools a project's board work may use, applied to a task's folder before its agent starts (client aihub-1.36.0, hub 1.87.0).

The board's leader lists the tools each item needs (commands, MCP servers, network hosts, credential names) and the project's owner approves
new ones in the portal (Approvals, or the item on the board). Before a board task for a project runs here, this module asks the hub for that
project's approved list (project_tools_get, readable with this computer's own key) and gives Claude Code exactly those commands and MCP
servers as allow rules in .claude/settings.local.json in the task's folder (~/.config/ai-hub/tasks/<id>/), nothing wider:

  command  ->  Bash(<name>:*)       a program name only; shells, wildcards and anything that is not a plain name are skipped here too
  mcp      ->  mcp__<name>          the server still has to be set up on this computer; the rule only lets the agent use it

Network hosts and credential names are listed for the agent in the task itself (the hub adds them to TASK.md); no harness here narrows them per
project. Codex (--sandbox workspace-write) and OpenCode (run --auto) have no per-folder allow list, so their runs are not narrowed: the portal
says so where the owner approves. Nothing here ever turns on a full bypass. When the hub cannot be reached, or is older than 1.87.0, the task
runs as before, with no rules added.
"""
import json
import re

SETTINGS = ('.claude', 'settings.local.json')
NAME = {'command': re.compile(r'[A-Za-z0-9][A-Za-z0-9._+-]{0,63}'), 'mcp': re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}')}
SHELLS = frozenset({'bash', 'sh', 'zsh', 'fish', 'dash', 'ksh', 'csh', 'tcsh', 'pwsh', 'powershell', 'cmd', 'env', 'sudo', 'doas', 'su',
                    'xargs', 'nohup', 'eval', 'exec', 'busybox', 'wsl', 'nice', 'timeout', 'time', 'watch', 'script', 'expect', 'runas'})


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
            if name.lower() in SHELLS:
                continue
            rule = f'Bash({name}:*)'
        else:
            rule = 'mcp__' + name
        if rule not in out:
            out.append(rule)
    return out


def fetch(hub, project):
    """The project's approved tools from the hub, or None when it cannot say (unreachable, older than 1.87.0, or the key may not read it)."""
    try:
        got = hub.api('project_tools_get', project_id=project)
    except Exception:  # noqa: BLE001 - a missing list never stops the task; it runs as before
        return None
    return got.get('tools') if isinstance(got, dict) and isinstance(got.get('tools'), list) else None


def apply(hub, t, folder):
    """Before a board task for a project runs in `folder`: write its project's approved commands and MCP servers as Claude Code allow rules.
    Returns the rules written ([] when there are none or the task is not board work for a project)."""
    project = t.get('project') or ''
    if t.get('from_device') != 'web' or not isinstance(project, str) or not project:
        return []
    allow = rules(fetch(hub, project))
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
    # The list is the project's as it stands now: an earlier run's rules for a tool taken off since are dropped, never kept.
    perms['allow'] = allow
    for wide in ('defaultMode', 'additionalDirectories'):
        perms.pop(wide, None)   # never wider than the approved list
    have['permissions'] = perms
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(have, indent=2) + '\n', encoding='utf-8')
    return allow
