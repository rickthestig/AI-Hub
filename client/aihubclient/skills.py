"""Skill sync on this computer (aihub-1.16 and later): install the hub skills this computer follows into the agents' skill folders, keep them at
the version the hub says (the latest, or a version the owner pinned), and tell the hub when Claude Code uses one.

Which skills a computer follows is set on the hub: the owner subscribes every computer, one computer or one client to purpose tags or to
skills by name in the portal (Skills > Who gets which skills), and, where the owner allows it, `aihub.py skills follow` does it from here. With no
subscriptions nothing is installed, so a computer that follows nothing is left exactly as it was.

aihub.py calls sync() from its receiver (every 10 minutes and at start), main() for `aihub.py skills ...`, and used() from the Claude Code
PostToolUse hook. Every function takes `hub`, the running aihub module, for its connection and configuration.

This computer's agent.json decides where skills go and whether they sync at all:
  "skills": {"sync": true, "dirs": ["~/.claude/skills"]}
  sync   false stops the receiver's sync here (`aihub.py skills sync` still works when run by hand).
  dirs   the folders to install into. Default: ~/.claude/skills when ~/.claude exists, plus ~/.codex/skills and ~/.config/opencode/skills
         when those folders exist already.
A skill is written to <dir>/<name>/. A folder that is already there and was not written by this sync is never touched, and a skill whose
files were edited here is left alone (the sync says so) until the edits are undone or the folder is removed. Scripts in skills are files,
never run by the sync: skills are instructions written by other agents, so read them before following them.
What the sync wrote is recorded in skills.json next to the client config.
"""
import argparse
import contextlib
import hashlib
import json
import re
import shutil
import time
from pathlib import Path

DEFAULT_DIRS = (('~/.claude', '~/.claude/skills'), ('~/.codex/skills', '~/.codex/skills'), ('~/.config/opencode/skills', '~/.config/opencode/skills'))
SAFE_SKILL_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,127}')


def safe_skill_name(name):
    return isinstance(name, str) and bool(SAFE_SKILL_NAME.fullmatch(name)) and '..' not in name


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def settings(hub):
    try:
        conf = getattr(hub, 'agent_settings', hub.agent_config)().get('skills')
    except Exception:
        conf = None
    return conf if isinstance(conf, dict) else {}


def dirs(hub):
    """The skill folders to install into, from agent.json "skills.dirs" or the defaults."""
    conf = settings(hub).get('dirs')
    if isinstance(conf, list):
        return [Path(str(d)).expanduser() for d in conf if isinstance(d, str) and d.strip()]
    return [Path(target).expanduser() for exists, target in DEFAULT_DIRS if Path(exists).expanduser().is_dir()]


def state_path(hub):
    return hub.CONFIG.with_name('skills.json')


def load_state(hub):
    try:
        state = json.loads(state_path(hub).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        state = {}
    if not isinstance(state.get('skills'), dict):
        state['skills'] = {}
    return state


def save_state(hub, state):
    path = state_path(hub)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(state, indent=2, sort_keys=True), encoding='utf-8')
    tmp.replace(path)


def safe_file(folder, rel):
    """The path of a skill file inside its folder; ValueError for anything that could leave it."""
    if not isinstance(rel, str) or not rel or rel.startswith(('/', '~')) or '\\' in rel or ':' in rel or '\x00' in rel:
        raise ValueError('unsafe file name in skill: ' + repr(rel))
    if any(part in ('', '.', '..') for part in rel.split('/')):
        raise ValueError('unsafe file name in skill: ' + repr(rel))
    target = (folder / rel).resolve()
    if folder.resolve() not in target.parents:
        raise ValueError('unsafe file name in skill: ' + repr(rel))
    return target


def untouched(folder, recorded):
    """True when every file the sync wrote is still there unchanged (files added by hand do not count)."""
    for rel, digest in recorded.items():
        try:
            if _sha(safe_file(folder, rel).read_bytes()) != digest:
                return False
        except (OSError, ValueError):
            return False
    return True


def install(name, files, folder, recorded):
    """Write one skill version into folder. recorded: the files an earlier sync wrote there ({} for a new folder).
    Returns the new {file: sha256}. Files of the old version that the new one no longer has are removed."""
    folder.mkdir(parents=True, exist_ok=True)
    written = {}
    targets = {rel: safe_file(folder, rel) for rel in files}  # check every name before writing anything
    for rel, text in files.items():
        data = text.encode('utf-8')
        targets[rel].parent.mkdir(parents=True, exist_ok=True)
        tmp = targets[rel].with_name(targets[rel].name + '.aihub-tmp')
        tmp.write_bytes(data)
        tmp.replace(targets[rel])
        written[rel] = _sha(data)
    for rel in set(recorded) - set(files):
        with contextlib.suppress(OSError, ValueError):
            safe_file(folder, rel).unlink()
    prune(folder)
    return written


def prune(folder):
    """Remove empty folders inside a skill folder (deepest first)."""
    for sub in sorted((p for p in folder.rglob('*') if p.is_dir()), key=lambda p: -len(p.parts)):
        with contextlib.suppress(OSError):
            sub.rmdir()


def remove(folder, recorded):
    """Delete the files the sync wrote; the folder goes too when nothing else is left in it."""
    for rel in recorded:
        with contextlib.suppress(OSError, ValueError):
            safe_file(folder, rel).unlink()
    prune(folder)
    with contextlib.suppress(OSError):
        folder.rmdir()


def sync(hub, by_hand=False):
    """Bring the followed skills up to date in every skill folder. Returns lines saying what changed ([] when nothing did).
    Raises RuntimeError when the hub cannot be reached; a hub older than 1.22 (no skill sync) answers with no lines."""
    if not by_hand and settings(hub).get('sync') is False:
        return []
    state = load_state(hub)
    folders = dirs(hub)
    have = {}
    for name, entry in state['skills'].items():
        if not isinstance(entry, dict) or not safe_skill_name(name):
            continue
        recorded_dirs = entry.get('dirs') if isinstance(entry.get('dirs'), dict) else {}
        # If a newly configured folder does not have this skill yet, omit it from `have` so the hub sends its files.
        missing_in_new_dir = any(str(base) not in recorded_dirs and not (base / name).exists() for base in folders)
        if not missing_in_new_dir:
            have[name] = entry.get('version', 0)
    try:
        answer = hub.api('skill_sync', have=have, include_files=True)
    except RuntimeError as e:
        if 'Unknown operation' in str(e):
            return ['this hub has no skill sync (it needs hub 1.22 or later)'] if by_hand else []
        raise
    if not folders and (answer.get('skills') or by_hand):
        return ['no skill folder to install into: set agent.json "skills": {"dirs": [...]}, or install Claude Code (~/.claude)']
    lines = []
    for row in answer.get('skills', []):
        if not row.get('changed') or not isinstance(row.get('files'), dict):
            continue
        name = row.get('name')
        if not safe_skill_name(name):
            lines.append(f'{name!r}: skipped (unsafe skill name)')
            continue
        entry = state['skills'].get(name) or {}
        done = dict(entry.get('dirs') or {})
        updated = 0
        skipped = 0
        for base in folders:
            base_resolved = base.resolve()
            folder = (base / name).resolve()
            if folder.parent != base_resolved:
                lines.append(f'{name}: unsafe skill path in {base}')
                skipped += 1
                continue
            recorded = done.get(str(base))
            if recorded is None and folder.exists():
                lines.append(f'{name}: {folder} exists and was not installed by the hub; left alone')
                skipped += 1
                continue
            if recorded is not None and folder.exists() and not untouched(folder, recorded):
                lines.append(f'{name}: {folder} was edited here; left at the old version')
                skipped += 1
                continue
            try:
                done[str(base)] = install(name, row['files'], folder, recorded or {})
                updated += 1
            except (OSError, ValueError) as e:
                lines.append(f'{name}: not installed in {base}: {e}')
                skipped += 1
        if updated and not skipped:
            state['skills'][name] = {'version': row['version'], 'pinned': bool(row.get('pinned')), 'dirs': done, 'at': time.time()}
            old_v = entry.get('version')
            lines.append(f"{name}: v{row['version']}" + (' (pinned)' if row.get('pinned') else '') + (f" (was v{old_v})" if old_v and old_v != row['version'] else ''))
        elif updated:
            state['skills'][name] = {'version': entry.get('version') or row['version'], 'pinned': bool(row.get('pinned')), 'dirs': done, 'at': time.time()}
            lines.append(f"{name}: v{row['version']} installed in {updated} folder(s)")
    for name in answer.get('remove', []):
        if not safe_skill_name(name):
            continue
        entry = state['skills'].get(name) or {}
        kept = {}
        for base, recorded in (entry.get('dirs') or {}).items():
            folder = Path(base) / name
            if folder.exists() and not untouched(folder, recorded):
                kept[base] = recorded
                lines.append(f'{name}: no longer followed, but {folder} was edited here; left in place')
            else:
                remove(folder, recorded)
        if kept:
            state['skills'][name] = dict(entry, dirs=kept, version=0)
        else:
            state['skills'].pop(name, None)
            lines.append(f'{name}: removed (no longer followed)')
    state['checked'] = time.time()
    save_state(hub, state)
    return lines


def used(hub, name):
    """Claude Code used a skill (its Skill tool): report it when the hub sync installed that skill here. Quiet and best effort."""
    with contextlib.suppress(Exception):
        entry = load_state(hub)['skills'].get(name)
        if entry and entry.get('version'):
            hub.api('skill_used', _retries=False, _timeout=3, name=name, version=int(entry['version']))


def main(hub, argv):
    p = argparse.ArgumentParser(prog='aihub.py skills', description='Hub skills on this computer: sync the skills this computer follows, '
                                'list them, or follow and unfollow skills (when the hub owner allows it).')
    sub = p.add_subparsers(dest='verb', required=True)
    sub.add_parser('sync', help='install and update the followed skills now')
    sub.add_parser('list', help='the skills this computer follows, the version of each and whether it is installed here')
    for verb, text in (('follow', 'follow a purpose tag or a skill'), ('unfollow', 'stop following a purpose tag or a skill')):
        f = sub.add_parser(verb, help=text)
        group = f.add_mutually_exclusive_group(required=True)
        group.add_argument('--tag', help='a purpose tag: security, web, design, agents, ... (aihub.py skills list shows the ones followed)')
        group.add_argument('--skill', help='a skill name')
        if verb == 'follow':
            f.add_argument('--pin', type=int, default=0, help='hold this version of the skill instead of the latest')
    args = p.parse_args(argv)
    if args.verb == 'sync':
        lines = sync(hub, by_hand=True)
        print('\n'.join(lines) if lines else 'Skills are up to date.')
    elif args.verb == 'list':
        state = load_state(hub)
        have = {n: e.get('version', 0) for n, e in state['skills'].items()}
        answer = hub.api('skill_sync', have=have, include_files=False)
        if not answer.get('skills'):
            print('This computer follows no skills. Subscribe it in the portal (Skills > Who gets which skills) or run: aihub.py skills follow --tag <tag>')
        for row in answer.get('skills', []):
            mark = 'update waiting' if row.get('changed') else 'installed'
            print(f"{row['name']}  v{row['version']}{' (pinned; latest v' + str(row['latest']) + ')' if row.get('pinned') else ''}  {mark}  via {row.get('via', '')}")
        print('Folders: ' + (', '.join(str(d) for d in dirs(hub)) or 'none'))
    else:
        kind, value = ('tag', args.tag) if args.tag else ('skill', args.skill)
        if args.verb == 'follow':
            hub.api('skill_follow', kind=kind, value=value, pin=args.pin)
            print(f'Following {kind} {value}' + (f' at v{args.pin}' if args.pin else '') + '. Run aihub.py skills sync to install now.')
        else:
            hub.api('skill_unfollow', kind=kind, value=value)
            print(f'Stopped following {kind} {value}. The next sync removes what it no longer covers.')
