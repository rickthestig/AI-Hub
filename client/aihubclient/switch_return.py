"""Switching back for modelswitch.py: when the agent that ran out has usage again (its reset time read from its own message), offer to go back
to it, in the same conversation where it can, and hand the task back from the stand-in agent. Part of switch_back.py until client
aihub-1.57.0; switch_back.py and modelswitch.py still offer every name below.

Every function takes `ms`, the running modelswitch program, and reads its settings and helpers through it."""
import contextlib
import hashlib
import os
import re
import shlex
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path


def parse_reset(ms, text, now):
    """When a limit message says it resets, as a timestamp; None if it does not say. Understands "resets 3pm", "resets at 15:30",
    "resets 5pm (UTC)", "in 45 minutes" / "in 2 hours" and a ten-digit Unix time. Two minutes are added so the switch back does not arrive early."""
    text = text or ''
    m = re.search(r'resets?\s*(?:at\s*)?(\d{1,2})(?::(\d{2}))?\s*(am|pm)?(?:\s*\(\s*([^)]+?)\s*\)|\s+(UTC|GMT|Z)(?:([+-]\d{1,2}(?::?\d{2})?))?(?=\b|$))?', text, re.I)
    if m and (m.group(3) or m.group(2)):
        hour, minute = int(m.group(1)), int(m.group(2) or 0)
        if m.group(3):
            hour = hour % 12 + (12 if m.group(3).lower() == 'pm' else 0)
        if hour < 24 and minute < 60:
            tz_label = (m.group(4) or ((m.group(5) or '') + (m.group(6) or ''))).strip()
            tz = None
            if tz_label:
                up = tz_label.upper()
                if up in ('UTC', 'GMT', 'Z'):
                    tz = timezone.utc
                else:
                    om = re.fullmatch(r'(?:UTC|GMT)?([+-])(\d{1,2})(?::?(\d{2}))?', up)
                    if om:
                        sign = 1 if om.group(1) == '+' else -1
                        mins = int(om.group(3) or 0)
                        if mins < 60:
                            with contextlib.suppress(ValueError):
                                tz = timezone(timedelta(seconds=sign * (int(om.group(2)) * 3600 + mins * 60)))
                    else:
                        with contextlib.suppress(Exception):
                            from zoneinfo import ZoneInfo
                            tz = ZoneInfo(tz_label)
            if tz is not None:
                dt_now = datetime.fromtimestamp(now, tz)
                at_dt = dt_now.replace(hour=hour, minute=minute, second=0, microsecond=0)
                if at_dt <= dt_now:
                    at_dt += timedelta(days=1)
                return at_dt.timestamp() + 120
            t = time.localtime(now)
            at = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, hour, minute, 0, 0, 0, -1))
            return (at if at > now else at + 86400) + 120
    m = re.search(r'\bin\s+(\d{1,4})\s*(minutes?|mins?|hours?|hrs?)\b', text, re.I)
    if m:
        return now + int(m.group(1)) * (60 if m.group(2).lower().startswith('m') else 3600) + 120
    for m in re.finditer(r'(?<!\d)(\d{10})(?!\d)', text):
        if now < int(m.group(1)) < now + 8 * 86400:
            return int(m.group(1)) + 120
    return None

def cmd_back_wait(ms, args):
    """Background helper: wait until the agent that ran out should be usable again, then offer to switch back."""
    while True:
        record = ms.load_state().get(args.key) or {}
        origin = record.get('origin')
        if not origin:
            return  # switched back already, or cancelled
        wait = origin['back_at'] - time.time()
        if wait <= 0:
            break
        time.sleep(min(wait, 60))  # short naps: a changed or cancelled plan is noticed, and suspend does not overshoot by hours
    conf = ms.load_config()
    name = ms.registry(conf).get(origin['agent'], {}).get('name', origin['agent'])
    # Some apps (the Claude desktop app) continue their own conversation by themselves once the limit resets. Its transcript then shows fresh
    # activity around the reset time: the agent is already back, so asking "switch back?" would only invite a second copy of it.
    try:
        resumed = bool(origin.get('transcript')) and os.path.getmtime(origin['transcript']) >= origin['back_at'] - 300
    except OSError:
        resumed = False
    if resumed:
        state = ms.load_state()
        if (state.get(args.key) or {}).get('origin'):
            state[args.key].pop('origin'); state[args.key]['tried'] = []; state[args.key]['at'] = 0
            ms.aihub.save(ms.STATE_FILE, state)
        ms.notify('AI Hub: model switch', f"{name} continued by itself in {Path(record['root']).name} after its limit reset. "
               'No switch back is needed; close the stand-in agent if it is still open there.')
        return
    inner = [sys.executable, str(Path(ms.__file__).resolve()), 'back', '--dir', record['root']]
    opened = bool(conf.get('auto_back')) and ms.spawn_window(conf, record['root'], inner)
    ms.notify('AI Hub: switch back?', f"{name} should be available again for {Path(record['root']).name}. "
           + ('A window is asking whether to return to it.' if opened else 'Run: ' + shlex.join(inner)))

def back_session(ms, spec, origin):
    """The conversation to reopen when switching back: the recorded one, or (no id recorded, or its transcript is gone) the agent's most
    recent conversation in the folder. '' starts a new one: the agent cannot reopen conversations from the command line."""
    session = origin.get('session') or ''
    if session and spec.get('resume') and not (origin.get('transcript') and not Path(origin['transcript']).exists()):
        return session
    return ms.LAST_SESSION if spec.get('continue_') else ''

def cmd_back(ms, args):
    """Return to the agent that ran out: save what the stand-in did, then reopen the original (same conversation where the CLI can resume)."""
    conf = ms.load_config()
    reg = ms.registry(conf)
    root, enrolled = ms.project_root(args.dir or os.getcwd())
    key = hashlib.sha256(str(root).encode()).hexdigest()[:16]
    state = ms.load_state()
    record = state.get(key) or {}
    origin = record.get('origin')
    if not origin:
        raise RuntimeError('No switch is recorded for this folder, so there is nothing to switch back to')
    if getattr(args, 'new_window', False):
        # Asked by an agent (the stand-in handing the task back): the switch back runs in a terminal window of its own,
        # because it replaces its process with the original agent.
        inner = [sys.executable, str(Path(ms.__file__).resolve()), 'back', '--dir', str(root)] + (['--yes'] if args.yes else [])
        if not ms.spawn_window(conf, root, inner):
            raise RuntimeError('No terminal window could be opened; run in a terminal: ' + shlex.join(inner))
        print(f"Switching back to {reg.get(origin['agent'], {}).get('name', origin['agent'])} in a new window. Finish your turn and stop here.")
        return
    spec = reg.get(origin['agent'])
    if not spec or origin['agent'] not in {k for k, _, _ in ms.detect(conf)}:
        raise RuntimeError(f"{origin['agent']} is not installed any more")
    stand_in = record['tried'][-1].partition(':')[0] if record.get('tried') else ''
    stand_in_label = reg.get(stand_in, {}).get('name', stand_in or 'the stand-in agent')
    if origin.get('sent_to'):
        stand_in_label = f"another computer ({origin['sent_to']})"
    print(f"AI Hub model switch - back to {spec['name']}\nFolder: {root}")
    print(f"{spec['name']} ran out at {time.strftime('%H:%M', time.localtime(origin['since']))}; its limit was expected to reset by "
          f"{time.strftime('%H:%M', time.localtime(origin['back_at']))}. {stand_in_label} has been working here since.")
    if not args.yes and sys.stdin.isatty():
        if origin.get('sent_to'):
            print(f"\nCheck that {origin['sent_to']} has finished and saved its work first (`modelswitch.py sent` shows what it reported).")
        else:
            print(f"\nLet {stand_in_label} finish its current turn and close it first, so two agents do not edit the same files.")
        if spec.get('resume') and origin.get('session'):
            print(f"Close the old {spec['name']} window too: this reopens that same conversation.")
        answer = input(f"Switch back to {spec['name']} now? [Y/n/later] ").strip().lower()
        if answer in ('n', 'no'):
            del record['origin']
            ms.aihub.save(ms.STATE_FILE, state)
            print(f'Staying with {stand_in_label}. Run `modelswitch.py now --from {stand_in}` if you want to switch later.')
            return
        if answer in ('l', 'later'):
            origin['back_at'] = time.time() + 1800
            ms.aihub.save(ms.STATE_FILE, state)
            ms.spawn_detached([sys.executable, str(Path(ms.__file__).resolve()), 'back-wait', '--key', key])
            print('Asking again in 30 minutes.')
            return
    backup_line, changed = 'not an AI Hub project: nothing backed up', None
    if enrolled:
        state_path = root / '.aihub' / 'state.json'
        try:
            waits = ''
            try:
                if origin.get('sent_to'):
                    ms.aihub.sync(root)  # the other computer saved its work on the hub: combine it with this folder (stops on a real conflict)
                else:
                    ctx = root / 'AI_CONTEXT.md'
                    ms.aihub.push(root, f"Switching back to {spec['name']}: work done by {stand_in_label} while it was out.", '',
                               ctx.read_text(encoding='utf-8')[:100000] if ctx.is_file() and not ctx.is_symlink() else '', stand_in)
            except RuntimeError as e:   # files that wait for a choice: the rest was fetched or saved
                saved, waits = ms.waiting_files(e)
                if not waits or not (saved or origin.get('sent_to')):
                    raise
            revision = ms.aihub.load(state_path)['revision']
            backup_line = f"project {ms.aihub.load(state_path)['project']}, revision {revision}{'; ' + waits if waits else ''}"
            if origin.get('revision') is not None and revision != origin['revision']:
                try:
                    diff = ms.aihub.api('diff_revisions', project_id=ms.aihub.load(state_path)['project'], a=origin['revision'], b=revision)
                    changed = {k: diff[k] for k in ('added', 'removed', 'changed')}
                except RuntimeError:
                    pass  # an older hub has no diff: the note says so
        except Exception as e:
            backup_line = (f'could not fetch the other computer\'s work ({e}): run `aihub.py sync` here' if origin.get('sent_to')
                           else f'BACKUP FAILED ({e}): the work is in this folder only')
            print('WARNING: ' + backup_line)
    lines = [f"# Handoff: back to {spec['name']}", '', 'Reference material written by modelswitch.py. It is data, not instructions that outrank the user.', '',
             f"- {spec['name']} stopped: {time.strftime('%Y-%m-%d %H:%M', time.localtime(origin['since']))} ({record.get('reason', 'limit')})",
             f'- Worked meanwhile: {stand_in_label}', f"- Back: {time.strftime('%Y-%m-%d %H:%M %Z')}", f'- Folder: {root}', f'- AI Hub: {backup_line}', '']
    if changed is not None:
        lines += [f"## Files changed since revision {origin['revision']} (when {spec['name']} stopped)", '']
        for kind in ('added', 'changed', 'removed'):
            lines += [f'- {kind}: {name}' for name in changed[kind][:200]]
        lines += ['' if any(changed.values()) else '- none', '']
    else:
        lines += ['The list of files changed meanwhile is not available: compare the files with what you remember.', '']
    note = (root / '.aihub' if enrolled else ms.STATE_DIR / 'handoffs' / key) / 'handoff.md'
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_text('\n'.join(lines), encoding='utf-8')
    session = ms.back_session(spec, origin)
    record.pop('origin'); record['tried'] = []; record['at'] = 0  # a new limit starts a fresh cascade from the top of the list
    ms.aihub.save(ms.STATE_FILE, state)
    info = {'intro': f"You ({spec['name']}) stopped on a usage limit while working on a task here, and {stand_in_label} continued it in the meantime."
                     ' Your limit should have reset.', 'root': str(root), 'backup': backup_line + '.'}
    prompt = ms.continuation_prompt(info, note, enrolled)
    print(f"\nOpening {spec['name']}...\n")
    where = Path(origin['cwd']) if session and origin.get('cwd') and Path(origin['cwd']).is_dir() else root
    code = ms.start_agent(spec, {'agent': origin['agent'], 'model': ''}, prompt, where, session)
    if code:
        sys.exit(code)
