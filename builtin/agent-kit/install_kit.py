#!/usr/bin/env python3
"""Install the AI Hub Agent Kit into coding agents (Claude Code, Codex, OpenCode, Copilot CLI). Python 3.9+, stdlib only. Idempotent."""
import argparse, os, re, shutil, subprocess, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
HOME = Path.home()
BEGIN, END = '<!-- AI-HUB-KIT:BEGIN -->', '<!-- AI-HUB-KIT:END -->'
RULES = (HERE / 'rules' / 'ai-hub-rules.md').read_text(encoding='utf-8')
BLOCK = f'{BEGIN}\n{RULES.strip()}\n{END}\n'
DRY = False

def say(msg): print(('[dry-run] ' if DRY else '') + msg)

def write_block(path: Path, remove=False):
    text = path.read_text(encoding='utf-8') if path.exists() else ''
    pat = re.compile(re.escape(BEGIN) + r'.*?' + re.escape(END) + r'\n?', re.S)
    new = pat.sub('', text) if remove else (pat.sub(BLOCK, text) if pat.search(text) else (text.rstrip('\n') + '\n\n' if text.strip() else '') + BLOCK)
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

def detect(client):
    return {'claude': (HOME / '.claude').exists(), 'codex': (HOME / '.codex').exists(),
            'opencode': (HOME / '.config' / 'opencode').exists(), 'copilot': (HOME / '.copilot').exists()}[client]

def main():
    global DRY
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--client', choices=['claude', 'codex', 'opencode', 'copilot', 'all'], default='all')
    ap.add_argument('--aihub', help='absolute path to aihub.py; also installs its auto-backup hook')
    ap.add_argument('--memory-dir', help='Claude memory dir (default: for the current working folder)')
    ap.add_argument('--dry-run', action='store_true'); ap.add_argument('--uninstall', action='store_true')
    a = ap.parse_args(); DRY = a.dry_run; rm = a.uninstall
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
        if not rm and c != 'copilot': hub_hook(c, a.aihub)  # aihub.py has no Copilot hook; rules-only
    say('done. Restart the agent app so it reloads instructions.')

if __name__ == '__main__': main()
