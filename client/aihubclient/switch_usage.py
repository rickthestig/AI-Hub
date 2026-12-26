"""Usage meters and setup for modelswitch.py: the Claude status line and guard, `install`, `status`, `detect` and `choose`.

Moved out of modelswitch.py when the client was split (client aihub-1.17.0). Every function takes `ms`, the running modelswitch
program, and reads its settings and helpers through it (ms.CONFIG, ms.api, ...): those are the live values, so tests can
patch them on modelswitch. modelswitch.py keeps a function under each of these names that loads this module and passes itself.
"""
import contextlib
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path


def _lines(ms, argv, timeout=20):
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode:
        return None
    return [ln.strip() for ln in r.stdout.splitlines() if ln.strip()]


def list_models(ms, spec):
    """Model names an agent offers here, None if none is known. Since client aihub-1.32.0 (hub 1.73.0) every source is merged: its fixed list,
    its own listing command, its own settings (Codex), and for the other agents their --help and settings files (aihubclient/model_lists.py)."""
    return ms.client_part('model_lists').list_models(ms, spec)


def codex_models(ms, home=None):
    """The models Codex is set up to use here: `model = "..."` at the top of its config.toml and in each [profiles.*], then the ids in its models
    cache (models_cache.json, "slug"), if it keeps one. Read only; no other setting leaves the file. [] when there is none."""
    root = Path(home or os.environ.get('CODEX_HOME') or (Path.home() / '.codex'))
    found = []

    def add(m):
        m = str(m).strip()
        if m and len(m) <= 120 and m.isprintable() and m not in found and len(found) < 400:
            found.append(m)

    with contextlib.suppress(OSError, UnicodeError):
        for m in re.findall(r'^\s*model\s*=\s*["\']([^"\'\n]{1,120})["\']', (root / 'config.toml').read_text(encoding='utf-8')[:200000], re.M):
            add(m)
    cache = root / 'models_cache.json'
    with contextlib.suppress(OSError, ValueError, RecursionError):
        if cache.is_file() and cache.stat().st_size < 5 * 1024 * 1024:
            stack = [json.loads(cache.read_text(encoding='utf-8'))]
            while stack and len(found) < 400:
                x = stack.pop()
                if isinstance(x, dict):
                    if isinstance(x.get('slug'), str):
                        add(x['slug'])
                    stack.extend(reversed(list(x.values())))
                elif isinstance(x, list):
                    stack.extend(reversed(x))
    return found


def ollama_models(ms):
    """Models pulled into a local Ollama, if it is installed and answering."""
    if not shutil.which('ollama'):
        return None
    lines = ms._lines(['ollama', 'list'], timeout=10)
    if lines is None:
        return None
    return [ln.split()[0] for ln in lines[1:] if ln.split()]


def cmd_detect(ms, args):
    conf = ms.load_config()
    found = ms.detect(conf)
    if args.json:
        out = {'agents': [{'key': k, 'name': s['name'], 'path': p, 'launch': ms.launch_kind(conf, s), 'opening_prompt': s.get('prompt') is not None,
                           'models': ms.list_models(s) if args.models else None} for k, s, p in found],
               'ollama_models': ms.ollama_models()}
        print(json.dumps(out, indent=2))
        return
    print(f"{len(found)} agent(s) found for {conf['launch_mode']} launch on this computer:")
    for key, spec, path in found:
        how = ('standalone desktop app' if ms.launch_kind(conf, spec) == 'desktop' else 'terminal, ' +
               ('opening prompt passed automatically' if spec.get('prompt') is not None else 'prompt is pasted (clipboard + file)'))
        if not spec.get('verified'):
            how += '; flags not verified here'
        print(f"  {key:<13} {spec['name']:<20} {how}")
        if args.models:
            models = ms.list_models(spec)
            if models:
                shown = models[:12]
                print('                models: ' + ', '.join(shown) + (f' ... (+{len(models) - len(shown)} more)' if len(models) > len(shown) else ''))
    local = ms.ollama_models()
    if local is not None:
        print('Local Ollama models: ' + (', '.join(local) if local else 'none pulled'))
        print('  (use them through an agent that supports Ollama, e.g. "opencode:ollama/<model>")')
    missing = [e for e in conf['chain'] if e['agent'] not in {k for k, _, _ in found}]
    if missing:
        print('Warning: in your saved list but not installed: ' + ', '.join(e['agent'] for e in missing))


def ask_chain(ms, conf, exclude=None):
    """Ask on the terminal which agents to fall back to, in order. Returns a list of entries."""
    reg = ms.registry(conf)
    found = [(k, s, p) for k, s, p in ms.detect(conf)]
    if not found:
        raise RuntimeError(f"No agent is installed for {conf['launch_mode']} mode; run modelswitch.py detect")
    print('\nAgents available on this computer:')
    for i, (key, spec, _) in enumerate(found, 1):
        note = '' if spec.get('prompt') is not None else '  [prompt pasted by hand]'
        cur = '  <- the one that ran out' if key == exclude else ''
        print(f"  {i:>2}. {spec['name']} ({key}){note}{cur}")
    if conf['chain']:
        print('Current choice: ' + ' -> '.join(ms.entry_label(e, reg) for e in conf['chain']))
    print('\nWhich should take over when the current one runs out? Give one or more numbers in order of')
    print('preference, e.g. "2" or "2,5,1". Add a model with a colon, e.g. "1:sonnet,2".')
    while True:
        raw = input('Next model(s): ').strip()
        if not raw:
            if conf['chain']:
                return conf['chain']
            continue
        try:
            chain = []
            for part in raw.replace(' ', ',').split(','):
                if not part:
                    continue
                ref, _, model = part.partition(':')
                key = found[int(ref) - 1][0] if ref.isdigit() else ref
                if ref.isdigit() and int(ref) < 1:
                    raise IndexError
                if key not in reg:
                    raise KeyError(key)
                chain.append({'agent': key, 'model': model})
            if chain:
                return chain
        except (IndexError, KeyError, ValueError):
            print('  Not understood; use the numbers shown above.')


def cmd_choose(ms, args):
    conf = ms.load_config()
    if args.mode:
        conf['launch_mode'] = args.mode
    if args.set:
        reg = ms.registry(conf)
        chain = [ms.parse_entry(x) for x in args.set.split(',') if x.strip()]
        unknown = [e['agent'] for e in chain if e['agent'] not in reg]
        if unknown:
            raise RuntimeError('Unknown agent(s): ' + ', '.join(unknown) + '. Known: ' + ', '.join(reg))
    else:
        if not sys.stdin.isatty():
            raise RuntimeError('choose needs a terminal; or use --set codex,opencode:provider/model')
        chain = ms.ask_chain(conf)
    conf['chain'] = chain
    ms.aihub.save(ms.SWITCH_CONFIG, conf)
    print('Saved. When a model runs out: ' + ' -> '.join(ms.entry_label(e, ms.registry(conf)) for e in chain))
    print(f'({ms.SWITCH_CONFIG})')


def usage_metrics(ms, data):
    """{meter: {'left': percent left, 'resets_at': epoch or None}} from a status line payload."""
    out = {}
    limits = data.get('rate_limits') or {}
    for kind in ('five_hour', 'seven_day', 'spend_limit'):
        w = limits.get(kind)
        if isinstance(w, dict) and isinstance(w.get('used_percentage'), (int, float)):
            out[kind] = {'left': 100 - w['used_percentage'], 'resets_at': w.get('resets_at')}
    left = (data.get('context_window') or {}).get('remaining_percentage')
    if isinstance(left, (int, float)):
        out['context'] = {'left': left, 'resets_at': None}
    return out


def report_usage_left(ms, metrics, now=None, agent='claude', file='usage-left.json'):
    """Tell the hub how much of Claude Code's usage is left (hub 1.61.0: the agent board hands work to the agent with the most left). At most
    every USAGE_LEFT_EVERY seconds, sooner when a meter moved by USAGE_LEFT_STEP points (never twice in a minute); one quick try that never
    prints and never fails the status line. A hub that does not know usage_left_report (before 1.61.0) is left alone for a day.
    agent, file (aihub-1.102.0): runs with nobody there report too (agent_stream.py), each with a file of its own for what was sent last.
    Returns True when a report was sent."""
    meters = {}
    for kind in ('five_hour', 'seven_day', 'spend_limit'):
        m = metrics.get(kind)
        if not m or isinstance(m.get('left'), bool) or not isinstance(m.get('left'), (int, float)):
            continue
        resets = m.get('resets_at')
        meters[kind] = {'left': round(max(0.0, min(100.0, float(m['left']))), 1),
                        'resets_at': float(resets) if isinstance(resets, (int, float)) and not isinstance(resets, bool) and resets > 0 else None}
    if not meters or not ms.aihub.CONFIG.exists():
        return False
    now = time.time() if now is None else now
    try:
        last = ms.aihub.load(ms.STATE_DIR / file)
    except (OSError, ValueError):
        last = {}
    last = last if isinstance(last, dict) else {}
    with contextlib.suppress(TypeError, ValueError):
        if now < float(last.get('quiet_until') or 0):
            return False
    sent = last.get('sent') if isinstance(last.get('sent'), dict) else {}
    try:
        age = now - float(last.get('at') or 0)
    except (TypeError, ValueError):
        age = now
    moved = any(not isinstance(sent.get(k), (int, float)) or abs(m['left'] - float(sent[k])) >= ms.USAGE_LEFT_STEP for k, m in meters.items())
    if age < 60 or (age < ms.USAGE_LEFT_EVERY and not moved):
        return False
    record = {'at': now, 'sent': {k: m['left'] for k, m in meters.items()}, 'meters': meters}   # meters: for `modelswitch.py usage` (aihub-1.34.0)
    try:
        ms.aihub.api('usage_left_report', _retries=False, _timeout=2, agent=agent, meters=meters)
    except RuntimeError as e:
        if 'Unknown operation' in str(e):
            record['quiet_until'] = now + 86400
    except Exception:  # offline or slow: tried again at the next report time
        pass
    with contextlib.suppress(OSError):
        ms.aihub.save(ms.STATE_DIR / file, record)
    return True


def cmd_statusline(ms, args):
    """Claude Code status line command: records what is left, arms the handoff when a watched meter is low,
    prints a short status. If an earlier status line was in place it is run too (switch.json "statusline_inner")."""
    raw = sys.stdin.read()
    try:
        data = json.loads(raw or '{}')
    except ValueError:
        data = {}
    conf = ms.load_config()
    text = []
    inner = conf.get('statusline_inner')
    if inner:
        try:
            r = subprocess.run(inner, shell=True, input=raw, capture_output=True, text=True, timeout=5)
            text.append(r.stdout.strip())
        except (OSError, subprocess.SubprocessError):
            pass
    metrics = ms.usage_metrics(data)
    with contextlib.suppress(Exception):
        ms.report_usage_left(metrics)   # the agent board (hub 1.61.0); best effort
    threshold = float(conf['low_percent'])
    session = str(data.get('session_id') or '')
    cwd = data.get('cwd') or (data.get('workspace') or {}).get('current_dir') or os.getcwd()
    bits, armed = [], False
    for kind in ('five_hour', 'seven_day', 'spend_limit', 'context'):
        m = metrics.get(kind)
        if not m:
            continue
        label = {'five_hour': '5h', 'seven_day': '7d', 'spend_limit': '$', 'context': 'ctx'}[kind]
        bits.append(f"{label} {m['left']:.0f}% left")
        if kind in conf['watch'] and m['left'] <= threshold and session:
            flag = None
            if m['resets_at'] is not None and ms.LOW_DIR.exists():
                for existing in sorted(ms.LOW_DIR.glob('*.json')):
                    try:
                        rec = ms.aihub.load(existing)
                    except (ValueError, OSError):
                        continue
                    if (rec.get('session') == session and rec.get('kind') == kind and rec.get('resets_at') is not None
                            and abs(float(rec['resets_at']) - float(m['resets_at'])) <= 60):
                        flag = existing
                        break
            if flag is None:
                window = f"{kind}-{m['resets_at'] or 'session'}"
                flag = ms.LOW_DIR / f"{hashlib.sha256((session + window).encode()).hexdigest()[:20]}.json"
            if not flag.exists():
                try:
                    ms.aihub.save(flag, {'state': 'armed', 'kind': kind, 'left': m['left'], 'resets_at': m['resets_at'],
                                      'session': session, 'cwd': str(cwd), 'transcript': data.get('transcript_path') or '',
                                      'at': time.time(), 'attempts': 0, 'last_attempt': 0})
                except OSError:
                    pass
            try:
                armed = armed or ms.aihub.load(flag).get('state') == 'armed'
            except (ValueError, OSError):
                pass
    if bits:
        text.append(' | '.join(bits) + ('  !! HANDOFF ARMED' if armed else ''))
    print(' '.join(t for t in text if t))
    try:  # tidy files from old sessions
        for f in ms.LOW_DIR.glob('*.json'):
            if time.time() - f.stat().st_mtime > 3 * 86400:
                f.unlink()
    except OSError:
        pass


def low_instruction(ms, flag, enrolled, conf):
    kind, left = flag['kind'], flag['left']
    def q(val):
        s = str(val)
        if os.name == 'nt':
            return '"' + s.replace('\\', '/').replace('"', '\\"') + '"'
        return shlex.quote(s)
    me = f'python3 {q(Path(ms.__file__).resolve())}'
    hub = f'python3 {q(Path(ms.aihub.__file__).resolve())}'
    back = ''
    if flag.get('resets_at'):
        hours = max((float(flag['resets_at']) - time.time()) / 3600, 0.1)
        back = f' --back-in {hours:.2f}'
    steps = [
        f"AI HUB AUTO-HANDOFF: your {ms.METER_NAMES.get(kind, kind)} is down to {left:.0f}% (switch threshold {conf['low_percent']}%). "
        'Stop starting new work and hand off now, in this order:',
        '1. Finish or clearly mark the current unit as partial. Do not begin anything new.',
        '2. Update AI_CONTEXT.md so it is true: set the State line to `HANDOFF - USAGE LOW`, and list what is done, what is partial,'
        ' what was validated, what remains, and the exact next action.',
    ]
    if enrolled:
        steps += [f'3. Push: `{hub} push --summary "<what changed>" --prompt "<the current request>" --next-steps "<next action>"`'
                  f' then `{hub} status`; confirm it returned a revision and nothing is pending.']
    else:
        steps += ['3. This folder is not an AI Hub project, so there is nothing to push; make sure AI_CONTEXT.md or a handoff note is saved in the folder.']
    sess = str(flag.get('session') or '')
    same = f' --session {q(sess)}' if ms.SESSION_ID.fullmatch(sess) else ''
    tr = flag.get('transcript')
    if same and isinstance(tr, str) and tr and not any(c in tr for c in '\n\r\x00'):
        if os.name != 'nt' or not any(c in tr for c in '"%!'):
            same += f' --transcript {q(tr)}'
    reason = f"{ms.METER_NAMES.get(kind, kind)} at {left:.0f}% left"
    steps += [f'4. Switch agents: `{me} now --from claude --new-window --reason {q(reason)}{back}{same}`'
              ' (opens the next agent in a new window with the continuation prompt).',
              '5. Tell the user briefly that you switched and the checkpoint number. Then stop.']
    return '\n'.join(steps)


def cmd_guard(ms, args):
    """Hook (PostToolUse, UserPromptSubmit, Stop): if the status line armed a low-usage flag for this session, tell the agent to hand off."""
    try:
        payload = json.loads(sys.stdin.read() or '{}')
    except ValueError:
        return
    session = str(payload.get('session_id') or '')
    event = str(payload.get('hook_event_name') or args.event or '')
    if not session or not ms.LOW_DIR.exists():
        return
    conf = ms.load_config()
    now = time.time()
    for path in sorted(ms.LOW_DIR.glob('*.json')):
        try:
            flag = ms.aihub.load(path)
        except (ValueError, OSError):
            continue
        if flag.get('session') != session or flag.get('state') != 'armed':
            continue
        if flag.get('attempts', 0) >= 3 or now - flag.get('last_attempt', 0) < 20:
            continue
        if event == 'Stop' and payload.get('stop_hook_active'):
            continue  # already continuing because of a stop hook: do not loop
        flag['attempts'] = flag.get('attempts', 0) + 1
        flag['last_attempt'] = now
        ms.aihub.save(path, flag)
        _, enrolled = ms.project_root(flag.get('cwd') or os.getcwd())
        text = ms.low_instruction(flag, enrolled, conf)
        if event == 'Stop':
            print(json.dumps({'decision': 'block', 'reason': text}))
        else:
            print(json.dumps({'hookSpecificOutput': {'hookEventName': event or 'PostToolUse', 'additionalContext': text}}))
        return


def settle_low_flags(ms, cwd):
    """A switch happened: mark armed low-usage flags for this project as handled."""
    if not ms.LOW_DIR.exists():
        return
    root = ms.project_root(cwd)[0]
    for path in ms.LOW_DIR.glob('*.json'):
        try:
            flag = ms.aihub.load(path)
            if flag.get('state') == 'armed' and ms.project_root(flag.get('cwd') or cwd)[0] == root:
                flag['state'] = 'done'
                ms.aihub.save(path, flag)
        except (ValueError, OSError):
            continue


def cmd_install(ms, args):
    if args.agent != 'claude':
        raise RuntimeError('Only Claude Code reports a usage limit to a hook. For other agents use '
                           '`modelswitch.py run AGENT` or `modelswitch.py now --from AGENT`.')
    path = Path.home() / '.claude' / 'settings.json'
    conf = ms.aihub.load(path) if path.exists() else {}
    me = str(Path(ms.__file__).resolve())

    def cmd(*extra):
        parts = [sys.executable, me, *extra]
        return ' '.join('"' + p.replace('\\', '/').replace('"', '\\"') + '"' for p in parts) if os.name == 'nt' else shlex.join(parts)

    def mine(entries):
        return [e for e in entries if any('modelswitch.py' in str(h.get('command', '')) for h in e.get('hooks', []))]

    wanted = {'StopFailure': cmd('hook', 'claude'), 'PostToolUse': cmd('guard', 'claude'),
              'UserPromptSubmit': cmd('guard', 'claude'), 'Stop': cmd('guard', 'claude')}
    changed = False
    for event, command in wanted.items():
        entries = conf.setdefault('hooks', {}).setdefault(event, [])
        own = mine(entries)
        have = any(command == h.get('command') for e in own for h in e.get('hooks', []))
        if args.uninstall:
            if own:
                conf['hooks'][event] = [e for e in entries if e not in own]
                changed = True
        elif not have:
            conf['hooks'][event] = [e for e in entries if e not in own] + [
                {'hooks': [{'type': 'command', 'command': command, 'timeout': 60 if event != 'StopFailure' else ms.aihub.HOOK_TIMEOUT}]}]
            changed = True
        if not conf['hooks'][event]:
            del conf['hooks'][event]
    # status line: the only place Claude Code exposes remaining usage. Keep any status line already in use by running it inside ours.
    sl_cmd = cmd('statusline')
    sl = conf.get('statusLine') or {}
    sw = ms.aihub.load(ms.SWITCH_CONFIG) if ms.SWITCH_CONFIG.exists() else {}
    if args.uninstall:
        if 'modelswitch.py' in str(sl.get('command', '')):
            if sw.get('statusline_inner'):
                conf['statusLine'] = {'type': 'command', 'command': sw.pop('statusline_inner')}
            else:
                conf.pop('statusLine', None)
            ms.aihub.save(ms.SWITCH_CONFIG, sw)
            changed = True
    elif sl.get('command') != sl_cmd:
        if sl.get('command') and 'modelswitch.py' not in str(sl['command']):
            sw['statusline_inner'] = sl['command']
            ms.aihub.save(ms.SWITCH_CONFIG, sw)
        conf['statusLine'] = {'type': 'command', 'command': sl_cmd}
        changed = True
    if not changed:
        print('Already installed.' if not args.uninstall else 'Not installed.')
        return
    if path.exists():
        shutil.copy2(path, path.with_name(path.name + '.aihub-backup-' + str(time.time_ns())))
    tmp = path.with_suffix('.tmp')  # keep the file's own permissions; aihub.save would force 0600, which is fine here too
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_text(json.dumps(conf, indent=2), encoding='utf-8')
    os.replace(tmp, path)
    print(('Removed the model-switch hooks and status line from ' if args.uninstall else
           'Installed the model-switch hooks (limit hit) and the low-usage status line/guard (hand off at '
           f"{ms.load_config()['low_percent']}% left) in ") + str(path))
    if not args.uninstall:
        print('It takes effect in new Claude Code sessions. Run `modelswitch.py choose` if you have not picked a fallback yet.')


def cmd_status(ms, args):
    conf = ms.load_config()
    reg = ms.registry(conf)
    available = {k for k, _, _ in ms.detect(conf)}
    print('Fallback order: ' + (' -> '.join(ms.entry_label(e, reg) + ('' if e['agent'] in available else ' [NOT INSTALLED]')
                                            for e in conf['chain']) or 'not chosen yet (run: modelswitch.py choose)'))
    print('Launch mode: ' + conf['launch_mode'] + {'desktop': ' (standalone app; no terminal fallback)', 'terminal': ' (CLI in a terminal only)',
                                                   'auto': ' (desktop app where registered, else the CLI in a terminal)'}[conf['launch_mode']])
    print('Switches on Claude errors: ' + ', '.join(conf['switch_on']))
    settings = Path.home() / '.claude' / 'settings.json'
    hooked = settings.exists() and 'modelswitch.py' in settings.read_text(encoding='utf-8', errors='replace')
    print('Claude Code hook: ' + ('installed' if hooked else 'not installed (run: modelswitch.py install claude)'))
    root, enrolled = ms.project_root(os.getcwd())
    print(f"This folder: {root} ({'AI Hub project' if enrolled else 'not an AI Hub project: a switch here would not be backed up'})")
    print('Switch back: ' + (f"offered automatically when the limit should have reset (default after {conf['back_after_hours']} h"
                             ' if the message gives no time)' if conf['auto_back'] else 'notification only (auto_back is off)'))
    for item in sorted(ms.load_state().values(), key=lambda r: r.get('origin', {}).get('since', r.get('at', 0)), reverse=True)[:3]:
        if not item.get('from'):
            continue
        print(f"Last switch: {time.strftime('%Y-%m-%d %H:%M', time.localtime(item.get('origin', {}).get('since', item.get('at', 0))))} {item.get('root')}"
              f" from {item.get('from')} ({item.get('reason')}); backup {'ok' if item.get('backup_ok') else 'NOT saved'}")
        if item.get('origin'):
            print(f"  back to {item['origin']['agent']} expected at {time.strftime('%Y-%m-%d %H:%M', time.localtime(item['origin']['back_at']))}"
                  f"  (now: modelswitch.py back --dir {shlex.quote(str(item.get('root')))})")
