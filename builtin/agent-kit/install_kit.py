#!/usr/bin/env python3
"""Install the AI Hub Agent Kit into coding agents (Claude Code, Codex, OpenCode, Copilot CLI). Python 3.9+, stdlib only. Idempotent.

It also lets unattended runs (board work, quick tasks) call the hub's own MCP tools in the agents that have a narrow setting for one
server: Claude Code, Antigravity and Gemini CLI. See "Unattended runs" in README.md; turn it off with --no-allow-hub-tools."""
import argparse, json, os, re, shutil, subprocess, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
HOME = Path.home()
BEGIN, END = '<!-- AI-HUB-KIT:BEGIN -->', '<!-- AI-HUB-KIT:END -->'
RULES = (HERE / 'rules' / 'ai-hub-rules.md').read_text(encoding='utf-8')
BLOCK = f'{BEGIN}\n{RULES.strip()}\n{END}\n'
DRY = False
SERVER = 'ai-workspace'   # the hub's MCP server, as `aihub.py install <agent>` registers it
CHOICES = HOME / '.config' / 'ai-hub' / 'kit.json'   # this computer's kit choices (allow_hub_tools), next to the client's config
GEMINI_POLICY = HOME / '.gemini' / 'policies' / 'ai-hub.toml'
GEMINI_RULE = ('# Written by the AI Hub Agent Kit (install_kit.py): lets Gemini CLI call the hub\'s own MCP tools without asking,\n'
               '# so unattended runs can use them. Only this one server. Remove with: install_kit.py --no-allow-hub-tools\n'
               f'[[rule]]\nmcpName = "{SERVER}"\ndecision = "allow"\npriority = 200\n')
# Programs that would amount to running anything at all: never allowed by name through --allow-commands.
SHELLS = {'bash', 'sh', 'zsh', 'fish', 'dash', 'ksh', 'csh', 'tcsh', 'pwsh', 'powershell', 'cmd', 'env', 'sudo', 'doas', 'su',
          'xargs', 'nohup', 'eval', 'exec', 'busybox', 'wsl'}

def say(msg): print(('[dry-run] ' if DRY else '') + msg)

def write_block(path: Path, remove=False, block=BLOCK):
    text = path.read_text(encoding='utf-8') if path.exists() else ''
    pat = re.compile(re.escape(BEGIN) + r'.*?' + re.escape(END) + r'\n?', re.S)
    new = pat.sub('', text) if remove else (pat.sub(lambda _: block, text) if pat.search(text) else (text.rstrip('\n') + '\n\n' if text.strip() else '') + block)
    if new == text: return say(f'unchanged {path}')
    say(f'{"remove from" if remove else "write"} {path}')
    if not DRY:
        path.parent.mkdir(parents=True, exist_ok=True); path.write_text(new, encoding='utf-8')

def copy_tree(src: Path, dst: Path, remove=False):
    if remove:
        say(f'remove {dst}')
        if not DRY: shutil.rmtree(dst, ignore_errors=True)
        return
    say(f'copy {src} -> {dst}')
    if not DRY: shutil.copytree(src, dst, dirs_exist_ok=True)
    if not DRY and (dst / 'SKILL.md').exists(): (dst / 'rules.md').write_text(RULES, encoding='utf-8')  # skills carry a copy; the kit stores only one

def memory_dir(arg):
    if arg: return Path(arg)
    # Claude Code names a project's folder after its path with every character other than a letter or digit turned into '-'
    # (C:\Users\me\x -> C--Users-me-x, /home/me/.x -> -home-me--x). Replacing only '/' left a Windows path absolute,
    # so the memory files landed inside the kit folder itself.
    slug = re.sub(r'[^A-Za-z0-9]', '-', str(Path.cwd()))
    return HOME / '.claude' / 'projects' / slug / 'memory'

def install_memory(mdir: Path, remove=False):
    target = mdir.resolve()
    if not remove and (target == HERE or HERE in target.parents):
        raise SystemExit(f'Refusing to write Claude memory files into the kit folder ({mdir}); pass --memory-dir')
    index = mdir / 'MEMORY.md'
    lines = index.read_text(encoding='utf-8').splitlines() if index.exists() else []
    for f in sorted((HERE / 'claude' / 'memory').glob('*.md')):
        name = f.stem; dst = mdir / f.name
        desc = re.search(r'^description:\s*"?(.*?)"?\s*$', f.read_text(encoding='utf-8'), re.M).group(1).replace('\\"', '"')
        lines = [l for l in lines if f'({f.name})' not in l]
        if remove:
            say(f'remove {dst}')
            if not DRY: dst.unlink(missing_ok=True)
            continue
        lines.append(f'- [{name}]({f.name}) - {desc[:110]}')
        say(f'write {dst}')
        if not DRY: mdir.mkdir(parents=True, exist_ok=True); shutil.copy2(f, dst)
    if not DRY and (lines or index.exists()):
        mdir.mkdir(parents=True, exist_ok=True); index.write_text('\n'.join(lines) + '\n', encoding='utf-8')

def hub_hook(client, aihub):
    if not aihub: return say(f'skip {client} auto-backup hook (no --aihub path; run "aihub.py install {client}")')
    say(f'run: aihub.py install {client}')
    if not DRY:
        r = subprocess.run([sys.executable, aihub, 'install', client], capture_output=True, text=True)
        print((r.stdout + r.stderr).strip() or f'exit {r.returncode}')

# --- Unattended runs: the hub's MCP tools and, only when asked, named commands ------------------------------------------------
# Headless modes approve file edits but not MCP tools, and there is nobody to answer an approval, so every hub tool call was refused
# (Claude Code: `claude -p --permission-mode acceptEdits`; Dec 2026). The narrowest fix is an allow rule for the hub's server alone.
# Settings files are read, changed in place (other keys kept), backed up once per change and never rewritten when they cannot be read.

def load_json(path: Path):
    """(settings, None) for a JSON object file (missing = {}), else (None, why)."""
    if not path.exists(): return {}, None
    try: data = json.loads(path.read_text(encoding='utf-8') or '{}')
    except (OSError, ValueError) as e: return None, f'not readable as JSON ({e})'
    return (data, None) if isinstance(data, dict) else (None, 'not a JSON object')

def save_json(path: Path, data):
    if DRY: return
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists(): shutil.copy2(path, path.with_name(f'{path.name}.aihub-kit-backup-{time.time_ns()}'))
    tmp = path.with_name(path.name + '.aihub-kit-tmp')
    tmp.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8'); os.replace(tmp, path)

def edit_rules(path: Path, rules, matches, remove=False, what='hub tools'):
    """Add `rules` to permissions.allow in a Claude Code or Antigravity settings file (or take them out with remove). Leaves the file
    alone when the user lists a matching rule under deny or ask: that is their choice, and those win over allow anyway."""
    settings, why = load_json(path)
    if settings is None: return say(f'skip {path}: {why}; add {", ".join(rules)} to permissions.allow yourself')
    perms = settings.get('permissions', {})
    if not isinstance(perms, dict) or not all(isinstance(perms.get(k, []), list) for k in ('allow', 'deny', 'ask')):
        return say(f'skip {path}: its "permissions" is not in the usual form; add {", ".join(rules)} to permissions.allow yourself')
    if not remove:
        held = [r for k in ('deny', 'ask') for r in perms.get(k, []) if isinstance(r, str) and matches(r)]
        if held: return say(f'leave {path}: you list {", ".join(held)} under deny or ask, so {what} are not allowed here')
    allow = list(perms.get('allow', []))
    new = [r for r in allow if r not in rules] if remove else allow + [r for r in rules if r not in allow]
    if new == allow: return say(f'unchanged {path} ({what})')
    if new: perms['allow'] = new
    else: perms.pop('allow', None)
    if perms: settings['permissions'] = perms
    else: settings.pop('permissions', None)
    say(f'{"remove from" if remove else "allow in"} {path}: {", ".join(rules)}')
    save_json(path, settings)

def gemini_policy(remove=False):
    path = GEMINI_POLICY
    current = path.read_text(encoding='utf-8') if path.exists() else None
    if remove:
        if current is None: return say(f'unchanged {path} (hub tools)')
        if current != GEMINI_RULE: return say(f'leave {path}: it was edited by hand')
        say(f'remove {path}')
        if not DRY: path.unlink()
        return
    if current == GEMINI_RULE: return say(f'unchanged {path} (hub tools)')
    if current is not None: return say(f'leave {path}: it was edited by hand')
    say(f'write {path}: Gemini CLI may call the {SERVER} tools')
    if not DRY: path.parent.mkdir(parents=True, exist_ok=True); path.write_text(GEMINI_RULE, encoding='utf-8')

def has(program, folder):
    return bool(shutil.which(program)) or folder.exists()

def hub_tools(clients, remove=False):
    """Allow the hub's own MCP server, and nothing else, in each detected agent that has a per-server setting."""
    if 'claude' in clients and (HOME / '.claude').exists():
        edit_rules(HOME / '.claude' / 'settings.json', [f'mcp__{SERVER}'],
                   lambda r: r == f'mcp__{SERVER}' or r.startswith(f'mcp__{SERVER}__'), remove)
    if 'agy' in clients and has('agy', HOME / '.gemini' / 'antigravity-cli'):
        edit_rules(HOME / '.gemini' / 'antigravity-cli' / 'settings.json', [f'mcp({SERVER}/*)'],
                   lambda r: r.replace(' ', '').startswith(f'mcp({SERVER}/') or r.replace(' ', '') == f'mcp({SERVER})', remove)
    if 'gemini' in clients and (shutil.which('gemini') or (HOME / '.gemini' / 'settings.json').exists()):
        gemini_policy(remove)

def choices():
    data, _ = load_json(CHOICES)
    return data or {}

def set_choice(key, value):
    data = choices()
    if data.get(key) == value: return
    data[key] = value; say(f'remember in {CHOICES}: {key} = {json.dumps(value)}')
    if not DRY:
        CHOICES.parent.mkdir(parents=True, exist_ok=True); CHOICES.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')

def command_rules(names):
    rules = []
    for n in (x.strip() for x in names.split(',')):
        if not n: continue
        base = n.replace('\\', '/').rsplit('/', 1)[-1].lower().removesuffix('.exe')
        if not re.fullmatch(r'[A-Za-z0-9._/\\:-]+', n) or '*' in n:
            raise SystemExit(f'--allow-commands: "{n}" is not a program name (letters, digits, . _ - / only; no spaces or wildcards)')
        if base in SHELLS:
            raise SystemExit(f'--allow-commands: "{n}" would let the agent run anything at all, so the kit does not allow it')
        rules.append(f'Bash({n}:*)')
    if not rules: raise SystemExit('--allow-commands: name at least one program, e.g. --allow-commands python3,uv')
    return rules

def allow_commands(names, where, remove=False):
    """Claude Code only: allow the named programs (any arguments) for unattended runs, in one project folder (its
    .claude/settings.local.json, kept off the hub through .aihubignore) or, with --commands-in user, everywhere."""
    rules = command_rules(names)
    if where == 'user':
        return edit_rules(HOME / '.claude' / 'settings.json', rules, lambda r: r in rules, remove, 'these commands')
    folder = Path(where).expanduser().resolve()
    if not folder.is_dir(): raise SystemExit(f'--commands-in: {folder} is not a folder')
    edit_rules(folder / '.claude' / 'settings.local.json', rules, lambda r: r in rules, remove, 'these commands')
    ignore = folder / '.aihubignore'
    if (folder / '.aihub').exists() and not remove:
        lines = ignore.read_text(encoding='utf-8').splitlines() if ignore.exists() else []
        if '.claude/settings.local.json' not in lines:
            say(f'write {ignore}: keep .claude/settings.local.json on this computer')
            if not DRY: ignore.write_text('\n'.join(lines + ['.claude/settings.local.json']) + '\n', encoding='utf-8')

def detect(client):
    return {'claude': (HOME / '.claude').exists(), 'codex': (HOME / '.codex').exists(),
            'opencode': (HOME / '.config' / 'opencode').exists(), 'copilot': (HOME / '.copilot').exists()}[client]

def main():
    global DRY
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--client', choices=['claude', 'codex', 'opencode', 'copilot', 'all'], default='all')
    ap.add_argument('--aihub', help='absolute path to aihub.py; also installs its auto-backup hook')
    ap.add_argument('--memory-dir', help='Claude memory dir (default: for the current working folder)')
    tools = ap.add_mutually_exclusive_group()
    tools.add_argument('--no-allow-hub-tools', action='store_true',
                       help='do not let unattended runs call the hub\'s MCP tools without asking, and take out the rules the kit added (remembered)')
    tools.add_argument('--allow-hub-tools', action='store_true', help='undo --no-allow-hub-tools (the default)')
    ap.add_argument('--allow-commands', metavar='PROGRAMS',
                    help='Claude Code: also let unattended runs start these programs with any arguments, e.g. python3,uv (opt-in; see README)')
    ap.add_argument('--remove-commands', metavar='PROGRAMS', help='take out rules added with --allow-commands')
    ap.add_argument('--commands-in', metavar='FOLDER', default='.',
                    help='project folder for --allow-commands (default: the current folder), or "user" for every folder')
    ap.add_argument('--dry-run', action='store_true'); ap.add_argument('--uninstall', action='store_true')
    a = ap.parse_args(); DRY = a.dry_run; rm = a.uninstall
    if a.allow_commands or a.remove_commands:   # a separate, explicit step: nothing else is installed or changed
        allow_commands(a.allow_commands or a.remove_commands, a.commands_in, remove=bool(a.remove_commands))
        return say('done. Restart Claude Code so it reloads its settings.')
    clients = ['claude', 'codex', 'opencode', 'copilot'] if a.client == 'all' else [a.client]
    for c in clients:
        if a.client == 'all' and not detect(c): say(f'skip {c} (not detected)'); continue
        if c == 'claude':
            write_block(HOME / '.claude' / 'CLAUDE.md', rm)
            copy_tree(HERE / 'claude' / 'skill' / 'ai-hub-workflow', HOME / '.claude' / 'skills' / 'ai-hub-workflow', rm)
            install_memory(memory_dir(a.memory_dir), rm)
        elif c == 'codex': write_block(HOME / '.codex' / 'AGENTS.md', rm)
        elif c == 'copilot': write_block(HOME / '.copilot' / 'copilot-instructions.md', rm)
        else: write_block(HOME / '.config' / 'opencode' / 'AGENTS.md', rm)
        if c in ('codex', 'opencode'):
            skills = HOME / '.agents' / 'skills' if c == 'codex' else HOME / '.config' / 'opencode' / 'skills'
            dest = skills / 'ai-hub-workflow'
            marker = dest / '.hub-managed'
            if dest.is_symlink() or (dest.exists() and not marker.is_file()):
                say(f'skip unmanaged skill {dest}')
            elif rm:
                if not DRY:
                    for name in ('SKILL.md', 'rules.md', '.hub-managed'):
                        (dest / name).unlink(missing_ok=True)
            elif not any((dest / name).is_symlink() for name in ('SKILL.md','rules.md','.hub-managed')):
                copy_tree(HERE / 'claude' / 'skill' / 'ai-hub-workflow', dest)
                if not DRY: marker.touch()
        if not rm and c != 'copilot': hub_hook(c, a.aihub)  # aihub.py has no Copilot hook; rules-only
    if a.client == 'all' and has('agy', HOME / '.gemini' / 'antigravity-cli'):
        path = HOME / '.gemini' / 'GEMINI.md'
        if not path.is_symlink() and (not rm or path.is_file()):
            guidance = RULES.partition('## Delegation for Hub development')[2]
            if guidance:
                write_block(path, rm, f'{BEGIN}\n## Delegation for Hub development{guidance.rstrip()}\n{END}\n')
    if a.no_allow_hub_tools: set_choice('allow_hub_tools', False)
    elif a.allow_hub_tools: set_choice('allow_hub_tools', True)
    targets = ['claude', 'agy', 'gemini'] if a.client == 'all' else [a.client]
    if rm or choices().get('allow_hub_tools') is False: hub_tools(targets, remove=True)
    else: hub_tools(targets)
    say('done. Restart the agent app so it reloads instructions.')

if __name__ == '__main__': main()
