"""Secrets stay on computers (client aihub-1.39.0, hub 1.99.0; docs/secrets.md).

A project on the hub lists the NAMES of the secrets its runs need (like OPENAI_API_KEY). This computer keeps the values in its own store and
hands them to a run as environment variables: an agent's task or board work, an unattended handoff, a deploy after a pull, an action, a check
before going live, or a command you start yourself with `aihub.py secrets run`. The hub never sees a value; it only hears which names this
computer has (never a value, never a fingerprint), so the portal can show where a name is missing.

  aihub.py secrets list                       the names here, where each value lives, and which projects may use it
  aihub.py secrets set NAME [--project ID | --all-projects] [--from keyring|stored|env|file|command] [--ref REF] [--agent NAME...]
                                              asks for the value (hidden) or reads it from stdin; never from the command line
  aihub.py secrets remove NAME                forget it here (and in the keychain when it lives there)
  aihub.py secrets check [--project ID]       which names the project asks for and whether this computer can fill each
  aihub.py secrets run [--project ID] -- COMMAND...   run a command with the project's secrets filled in
  aihub.py secrets report                     tell the hub which names this computer has now (the agent does this by itself)

Where a value lives (--from):
  keyring   the system's own store (default): Windows Credential Manager, the macOS keychain, or the Secret Service on Linux (secret-tool)
  stored    a file beside this client's config, readable only by you (secrets-values.json, mode 600); for a computer with no keychain
  env       another environment variable of this computer (--ref THE_VARIABLE)
  file      the first line of a file (--ref PATH), like a file your password manager writes
  command   the output of a command (--ref "op read op://vault/item/field"), run each time a value is needed

Two gates decide whether a value is filled: the hub must list the name for that project (and for this computer, that kind of run and that
agent), AND this computer must allow that project for the value (--project, set again to add a project, or --all-projects). A name the hub
lists that this computer has not allowed for the project is not filled, so a project someone else added on a shared hub cannot ask for your
keys. Values filled into a run are replaced by [secret NAME] in what the run sends back to the hub (answers, logs, command output), and
`aihub.py push` refuses to save a file that holds one (checked with a keyed fingerprint kept here, so the value is not read for it).
"""
import argparse
import getpass
import hashlib
import hmac
import json
import os
import re
import secrets as _secrets
import shlex
import subprocess
import sys
import time
from pathlib import Path

NAME_RE = re.compile(r'[A-Z_][A-Z0-9_]{0,63}')
RESERVED = {'PATH', 'HOME', 'USER', 'SHELL', 'PWD', 'LANG', 'TERM', 'TMPDIR', 'TEMP', 'TMP', 'PYTHONPATH', 'PYTHONHOME', 'LD_PRELOAD',
            'LD_LIBRARY_PATH', 'DYLD_INSERT_LIBRARIES', 'DYLD_LIBRARY_PATH', 'NODE_OPTIONS', 'SYSTEMROOT', 'COMSPEC', 'USERPROFILE', 'APPDATA'}
SOURCES = ('keyring', 'stored', 'env', 'file', 'command')
SERVICE = 'ai-hub'
MIN_GUARD = 8               # shorter values are filled but not looked for in pushed files (too many false matches)
GUARD_MAX = 4 * 1024 * 1024  # files larger than this are not scanned by the push guard
REPORT_EVERY = 540          # the agent tells the hub about every ten minutes (each check-in), and when the names here change
TOKEN_START = re.compile(r'(?:^|(?<=[^A-Za-z0-9_\-]))', re.M)


class SecretError(RuntimeError):
    pass


# ---- the local record -----------------------------------------------------------------------------------------------------------------
def paths(hub):
    base = Path(hub.CONFIG)
    return base.with_name('secrets.json'), base.with_name('secrets-values.json')


def _write_private(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        json.dump(obj, f, indent=1, sort_keys=True)
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    os.replace(tmp, path)


def load(hub):
    rec_path, _ = paths(hub)
    try:
        rec = json.loads(rec_path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        rec = {}
    if not isinstance(rec, dict):
        rec = {}
    rec.setdefault('version', 1)
    rec.setdefault('names', {})
    if not rec.get('key'):
        rec['key'] = _secrets.token_hex(32)
    return rec


def save(hub, rec):
    _write_private(paths(hub)[0], rec)


def _values(hub):
    try:
        v = json.loads(paths(hub)[1].read_text(encoding='utf-8'))
        return v if isinstance(v, dict) else {}
    except (OSError, ValueError):
        return {}


def fingerprint(rec, value):
    return hmac.new(bytes.fromhex(rec['key']), value.encode('utf-8'), hashlib.sha256).hexdigest()[:32]


def check_name(name):
    if not isinstance(name, str) or not NAME_RE.fullmatch(name):
        raise SecretError(f'{name!r} is not an environment variable name: capital letters, digits and _, like OPENAI_API_KEY')
    if name in RESERVED or name.startswith(('AIHUB_', 'AI_HUB_')):
        raise SecretError(f'{name} is kept for the system or for AI Hub itself')
    return name


# ---- where values live ----------------------------------------------------------------------------------------------------------------
def _keyring_set(name, value):
    if sys.platform == 'win32':
        _win_cred('write', name, value)
    elif sys.platform == 'darwin':
        r = subprocess.run(['security', 'add-generic-password', '-a', name, '-s', SERVICE, '-U', '-w', value], capture_output=True, text=True)
        if r.returncode:
            raise SecretError('The keychain refused it: ' + (r.stderr.strip() or 'status ' + str(r.returncode)))
    else:
        try:
            r = subprocess.run(['secret-tool', 'store', '--label', f'AI Hub {name}', 'service', SERVICE, 'account', name],
                               input=value, capture_output=True, text=True)
        except FileNotFoundError:
            raise SecretError('No keychain here (secret-tool is not installed): use --from stored, or install libsecret-tools') from None
        if r.returncode:
            raise SecretError('The Secret Service refused it: ' + (r.stderr.strip() or 'status ' + str(r.returncode)))


def _keyring_get(name):
    if sys.platform == 'win32':
        return _win_cred('read', name)
    if sys.platform == 'darwin':
        r = subprocess.run(['security', 'find-generic-password', '-a', name, '-s', SERVICE, '-w'], capture_output=True, text=True)
    else:
        try:
            r = subprocess.run(['secret-tool', 'lookup', 'service', SERVICE, 'account', name], capture_output=True, text=True)
        except FileNotFoundError:
            return None
    return r.stdout.rstrip('\r\n') if r.returncode == 0 else None


def _keyring_remove(name):
    if sys.platform == 'win32':
        _win_cred('delete', name)
    elif sys.platform == 'darwin':
        subprocess.run(['security', 'delete-generic-password', '-a', name, '-s', SERVICE], capture_output=True)
    else:
        try:
            subprocess.run(['secret-tool', 'clear', 'service', SERVICE, 'account', name], capture_output=True)
        except FileNotFoundError:
            pass


def _win_cred(action, name, value=None):
    """Windows Credential Manager through advapi32 (generic credentials named ai-hub:NAME)."""
    import ctypes
    from ctypes import wintypes

    class CRED(ctypes.Structure):
        _fields_ = [('Flags', wintypes.DWORD), ('Type', wintypes.DWORD), ('TargetName', wintypes.LPWSTR), ('Comment', wintypes.LPWSTR),
                    ('LastWritten', wintypes.FILETIME), ('CredentialBlobSize', wintypes.DWORD), ('CredentialBlob', ctypes.POINTER(ctypes.c_char)),
                    ('Persist', wintypes.DWORD), ('AttributeCount', wintypes.DWORD), ('Attributes', ctypes.c_void_p),
                    ('TargetAlias', wintypes.LPWSTR), ('UserName', wintypes.LPWSTR)]
    adv = ctypes.WinDLL('advapi32', use_last_error=True)
    target = f'{SERVICE}:{name}'
    if action == 'write':
        blob = value.encode('utf-16-le')
        c = CRED(Type=1, TargetName=target, CredentialBlobSize=len(blob), Persist=2, UserName=name)
        c.CredentialBlob = ctypes.cast(ctypes.create_string_buffer(blob, len(blob)), ctypes.POINTER(ctypes.c_char))
        if not adv.CredWriteW(ctypes.byref(c), 0):
            raise SecretError('Windows Credential Manager refused it (error %d)' % ctypes.get_last_error())
        return None
    if action == 'delete':
        adv.CredDeleteW(target, 1, 0)
        return None
    p = ctypes.POINTER(CRED)()
    if not adv.CredReadW(target, 1, 0, ctypes.byref(p)):
        return None
    try:
        return ctypes.string_at(p.contents.CredentialBlob, p.contents.CredentialBlobSize).decode('utf-16-le')
    finally:
        adv.CredFree(p)


def value_of(hub, name, entry):
    """The value of one name here, or None when it cannot be read now."""
    src, ref = entry.get('source'), entry.get('ref') or ''
    try:
        if src == 'keyring':
            return _keyring_get(name)
        if src == 'stored':
            return _values(hub).get(name)
        if src == 'env':
            return os.environ.get(ref) or None
        if src == 'file':
            text = Path(ref).expanduser().read_text(encoding='utf-8')
            return text.splitlines()[0].strip() if text.strip() else None
        if src == 'command':
            r = subprocess.run(shlex.split(ref, posix=sys.platform != 'win32'), capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
            return r.stdout.strip() or None if r.returncode == 0 else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    return None


def has(hub, name, entry):
    """Whether this computer has the name, without reading its value where that could prompt (keychain, command)."""
    src, ref = entry.get('source'), entry.get('ref') or ''
    if src == 'stored':
        return name in _values(hub)
    if src == 'env':
        return bool(os.environ.get(ref))
    if src == 'file':
        return Path(ref).expanduser().is_file()
    return True


# ---- changing the record --------------------------------------------------------------------------------------------------------------
def set_secret(hub, name, value=None, source='keyring', ref='', projects=(), all_projects=False, agents=()):
    check_name(name)
    if source not in SOURCES:
        raise SecretError('--from is one of ' + ', '.join(SOURCES))
    rec = load(hub)
    old = rec['names'].get(name) or {}
    entry = {'source': source, 'ref': ref, 'updated': time.time(),
             'projects': ['*'] if all_projects or old.get('projects') == ['*'] else sorted(set(old.get('projects', [])) | set(projects)),
             'agents': sorted(set(agents)) if agents else old.get('agents', [])}
    if not entry['projects']:
        raise SecretError('Name the project that may use it (--project ID, or run this in the project\'s folder), or --all-projects')
    if source in ('env', 'file', 'command'):
        if not ref:
            raise SecretError(f'--from {source} needs --ref (the variable, the file or the command)')
        value = value_of(hub, name, entry)
    else:
        if not value:
            raise SecretError('No value given')
        if source == 'keyring':
            _keyring_set(name, value)
        else:
            vals = _values(hub)
            vals[name] = value
            _write_private(paths(hub)[1], vals)
        if old.get('source') == 'stored' and source != 'stored':
            _forget_stored(hub, name)
    if value:
        entry['fp'] = fingerprint(rec, value)
        entry['len'] = len(value)
    rec['names'][name] = entry
    save(hub, rec)
    return entry


def _forget_stored(hub, name):
    vals = _values(hub)
    if vals.pop(name, None) is not None:
        _write_private(paths(hub)[1], vals)


def remove_secret(hub, name):
    rec = load(hub)
    entry = rec['names'].pop(name, None)
    if entry is None:
        raise SecretError(f'{name} is not kept here')
    if entry.get('source') == 'keyring':
        _keyring_remove(name)
    _forget_stored(hub, name)
    save(hub, rec)


# ---- filling a run --------------------------------------------------------------------------------------------------------------------
def allowed(entry, project, agent=None):
    """Whether this computer lets the project use the value (and, when agent is given, that agent's runs)."""
    ps = entry.get('projects') or []
    if '*' not in ps and project not in ps:
        return False
    ag = entry.get('agents') or []
    return agent is None or not ag or agent in ag


def fill(hub, project, use='', agent=''):
    """(names and values to add to the run's environment, the names the project asked for that this computer could not fill). Nothing when
    no project, no names, an older hub, or the hub cannot be reached. A required name that cannot be filled stops the run (SecretError)."""
    if not project:
        return {}, []
    rec = load(hub)
    try:
        want = hub.api('secret_names_for', _retries=False, _timeout=30, project_id=project, use=use, agent=(agent or '')[:40])
    except RuntimeError as e:
        if 'Unknown operation' not in str(e):
            hub.log('Secrets: could not ask the hub which names this run needs: ' + str(e)[:200])
        return {}, []
    except Exception as e:   # the hub could not answer (or answered something this client cannot read): the run goes ahead without
        hub.log('Secrets: could not ask the hub which names this run needs: ' + str(e)[:200])
        return {}, []
    if not isinstance(want, dict):
        return {}, []
    env, missing = {}, []
    for name in want.get('names') or []:
        if not isinstance(name, str) or not NAME_RE.fullmatch(name) or name in RESERVED or name.startswith(('AIHUB_', 'AI_HUB_')):
            continue
        entry = rec['names'].get(name)
        value = value_of(hub, name, entry) if entry and allowed(entry, project, agent or '') else None
        if value:
            env[name] = value
        else:
            missing.append(name)
    need = [n for n in (want.get('required') or []) if n in missing]
    if need:
        raise SecretError(f'This run needs {", ".join(need)}, which this computer does not have for project {project}. '
                          f'Set it here with: aihub.py secrets set {need[0]} --project {project}')
    if env:
        env['AIHUB_SECRET_NAMES'] = ','.join(sorted(env))
    return env, missing


def environ(hub, project, use='', agent=''):
    """os.environ with the project's secrets for this run, and {name: value} to scrub from what goes back. (None, {}) when nothing is added."""
    add, _ = fill(hub, project, use, agent)
    if not add:
        return None, {}
    return {**os.environ, **add}, {k: v for k, v in add.items() if k != 'AIHUB_SECRET_NAMES'}


def scrub(text, values, names=None):
    """text with each filled value replaced by [secret NAME] (or [secret]), longest first so a value inside another goes too."""
    if not text or not values:
        return text
    if isinstance(values, dict):
        pairs = [(v, k) for k, v in values.items() if v and k != 'AIHUB_SECRET_NAMES']
    else:
        pairs = [(v, '') for v in values if v]
    for v, k in sorted(pairs, key=lambda p: -len(p[0])):
        if len(v) >= 4:
            text = text.replace(v, f'[secret {k}]' if k else '[secret]')
    return text


# ---- the push guard -------------------------------------------------------------------------------------------------------------------
def found_in(rec, text):
    """The names whose value appears in text, found by fingerprint (the values are not read)."""
    lens = {}
    for name, e in rec['names'].items():
        if e.get('fp') and int(e.get('len') or 0) >= MIN_GUARD:
            lens.setdefault(int(e['len']), {})[e['fp']] = name
    if not lens or not text:
        return set()
    key = bytes.fromhex(rec['key'])
    hits = set()
    starts = [m.start() for m in TOKEN_START.finditer(text)]
    for n, fps in lens.items():
        for i in starts:
            part = text[i:i + n]
            if len(part) < n:
                continue
            fp = hmac.new(key, part.encode('utf-8'), hashlib.sha256).hexdigest()[:32]
            if fp in fps:
                hits.add(fps[fp])
    return hits


def guard(hub, root, rel_paths):
    """Refuse a push whose changed files hold a value this computer keeps (by name and file, never the value)."""
    rec_path, _ = paths(hub)
    if not rec_path.exists():
        return
    rec = load(hub)
    if not any(e.get('fp') for e in rec['names'].values()):
        return
    bad = []
    for rel in rel_paths:
        p = Path(root) / rel
        try:
            if p.stat().st_size > GUARD_MAX:
                continue
            text = p.read_bytes().decode('utf-8', 'ignore')
        except OSError:
            continue
        for name in sorted(found_in(rec, text)):
            bad.append(f'{rel} holds the value of {name}')
    if bad:
        raise SecretError('Not saved: ' + '; '.join(bad[:10]) + '. Read it from the environment instead (the run gets it as $NAME), '
                          'then push again.')


def guard_text(hub, text):
    """The names whose value appears in text (for a patch a task left before it is saved on the hub)."""
    rec_path, _ = paths(hub)
    if not rec_path.exists():
        return set()
    return found_in(load(hub), text)


# ---- telling the hub what is here -----------------------------------------------------------------------------------------------------
def _presence(hub, rec, wanted):
    rows = []
    for name in wanted.get('hub') or []:
        e = rec['names'].get(name)
        rows.append({'project': '', 'name': name, 'has': bool(e) and has(hub, name, e), 'store': (e or {}).get('source', '')})
    for pid, names in (wanted.get('projects') or {}).items():
        for name in names:
            e = rec['names'].get(name)
            ok = bool(e) and allowed(e, pid) and has(hub, name, e)
            rows.append({'project': pid, 'name': name, 'has': ok, 'store': (e or {}).get('source', '') if ok else ''})
    return rows[:2000]


def report(hub, force=False):
    """Tell the hub which of the names it lists this computer has (never a value). The hub answers with the names it lists for this
    computer; when they changed since last time, the report goes again at once. Returns the hub's answer, or None when not sent."""
    rec_path, _ = paths(hub)
    rec = load(hub) if rec_path.exists() else None
    state = (rec or {}).get('report') or {}
    sig = hashlib.sha256(json.dumps(sorted((k, v.get('source'), v.get('projects')) for k, v in ((rec or {}).get('names') or {}).items())).encode()).hexdigest()
    if not force and time.time() - float(state.get('at') or 0) < REPORT_EVERY and state.get('sig') == sig:
        return None
    wanted = state.get('wanted') or {}
    try:
        answer = None
        for _ in range(2):
            rows = _presence(hub, rec or {'names': {}}, wanted)
            answer = hub.api('secret_presence_report', _retries=False, _timeout=30, presence=rows)
            got = {'hub': answer.get('hub') or [], 'projects': answer.get('projects') or {}}
            if got == wanted:
                break
            wanted = got
    except RuntimeError as e:
        if 'Unknown operation' in str(e):
            return None   # an older hub
        hub.log('Secrets: could not tell the hub which names are here: ' + str(e)[:200])
        return None
    except Exception:   # unreachable, or an answer this client cannot read: try again at the next check-in
        return None
    if rec is not None or wanted:
        rec = rec or load(hub)
        rec['report'] = {'at': time.time(), 'sig': sig, 'wanted': wanted}
        save(hub, rec)
    return answer


# ---- the command line -----------------------------------------------------------------------------------------------------------------
def _here_project(hub):
    try:
        root = hub.root_at()
        return hub.load(Path(root) / '.aihub' / 'state.json').get('project') or ''
    except (RuntimeError, OSError, ValueError):
        return ''


def _read_value(name):
    if not sys.stdin.isatty():
        v = sys.stdin.read().rstrip('\r\n')
    else:
        v = getpass.getpass(f'Value of {name} (not shown): ')
        if v and getpass.getpass('Again: ') != v:
            raise SecretError('The two did not match; nothing was changed')
    if not v:
        raise SecretError('No value given; nothing was changed')
    return v


def parser():
    p = argparse.ArgumentParser(prog='aihub.py secrets', description='Secrets stay on this computer: the hub lists names, this computer keeps values.')
    sub = p.add_subparsers(dest='verb', required=True)
    sub.add_parser('list', help='the names kept here')
    s = sub.add_parser('set', help='keep a value here for a name (asks for it, or reads stdin)')
    s.add_argument('name')
    s.add_argument('--project', action='append', default=[], help='a project that may use it (repeat for more; default: this folder\'s project)')
    s.add_argument('--all-projects', action='store_true', help='every project the hub lists it for may use it')
    s.add_argument('--from', dest='source', choices=SOURCES, default='keyring')
    s.add_argument('--ref', default='', help='for env, file or command: the variable, the path or the command')
    s.add_argument('--agent', action='append', default=[], help='only runs of this agent get it (repeat for more)')
    r = sub.add_parser('remove', help='forget a name here')
    r.add_argument('name')
    c = sub.add_parser('check', help='which names a project asks for and whether this computer fills them')
    c.add_argument('--project', default='')
    c.add_argument('--use', default='terminal')
    c.add_argument('--agent', default='')
    run = sub.add_parser('run', help='run a command with the project\'s secrets filled in')
    run.add_argument('--project', default='')
    run.add_argument('command', nargs=argparse.REMAINDER)
    sub.add_parser('report', help='tell the hub now which names this computer has')
    return p


def main(hub, argv):
    args = parser().parse_args(list(argv))
    try:
        return _main(hub, args)
    except SecretError as e:
        print(str(e), file=sys.stderr)
        return 1


def _main(hub, args):
    if args.verb == 'list':
        rec = load(hub)
        if not rec['names']:
            print('No secrets kept here. Add one with: aihub.py secrets set NAME --project ID')
        for name, e in sorted(rec['names'].items()):
            where = e.get('source', '?') + (f' ({e["ref"]})' if e.get('source') in ('env', 'file') else ' (a command)' if e.get('source') == 'command' else '')
            ps = 'every project' if e.get('projects') == ['*'] else ', '.join(e.get('projects') or []) or 'no project'
            ag = (' · agents: ' + ', '.join(e['agents'])) if e.get('agents') else ''
            print(f'{name}: {where} · {ps}{ag}' + ('' if has(hub, name, e) else ' · MISSING'))
        return 0
    if args.verb == 'set':
        projects = args.project or ([] if args.all_projects else [p for p in [_here_project(hub)] if p])
        value = _read_value(args.name) if args.source in ('keyring', 'stored') else None
        e = set_secret(hub, args.name, value, args.source, args.ref, projects, args.all_projects, args.agent)
        ps = 'every project' if e['projects'] == ['*'] else ', '.join(e['projects'])
        print(f'Kept {args.name} in {e["source"]} on this computer, for {ps}. The hub only hears that this computer has it.')
        if e.get('len', MIN_GUARD) < MIN_GUARD:
            print(f'It is shorter than {MIN_GUARD} characters, so a push does not look for it in your files.')
        report(hub, force=True)
        return 0
    if args.verb == 'remove':
        remove_secret(hub, args.name)
        print(f'Removed {args.name} from this computer.')
        report(hub, force=True)
        return 0
    if args.verb == 'check':
        project = args.project or _here_project(hub)
        if not project:
            raise SecretError('Name the project (--project ID) or run this in its folder')
        want = hub.api('secret_names_for', project_id=project, use=args.use, agent=args.agent)
        rec = load(hub)
        if not want.get('names'):
            print(f'Project {project} asks for no secrets from this computer for {args.use} runs.')
        for name in want.get('names') or []:
            e = rec['names'].get(name)
            state = ('ready' if has(hub, name, e) else 'kept here but not readable now') if e and allowed(e, project, args.agent) else \
                f'kept here, not allowed for this project (aihub.py secrets set {name} --project {project})' if e else \
                f'missing (aihub.py secrets set {name} --project {project})'
            print(f'{name}: {state}' + (' · required' if name in (want.get('required') or []) else ''))
        return 0
    if args.verb == 'run':
        cmd = args.command[1:] if args.command[:1] == ['--'] else args.command
        if not cmd:
            raise SecretError('Give the command after --, like: aihub.py secrets run -- npm test')
        project = args.project or _here_project(hub)
        if not project:
            raise SecretError('Name the project (--project ID) or run this in its folder')
        env, _ = environ(hub, project, 'terminal')
        return subprocess.call(cmd, env=env)
    if args.verb == 'report':
        a = report(hub, force=True)
        if a is None:
            print('This hub does not take secret reports yet (it needs hub 1.99.0).')
        else:
            n = len(a.get('hub') or []) + sum(len(v) for v in (a.get('projects') or {}).values())
            print(f'Told the hub. It lists {n} name{"s" if n != 1 else ""} for this computer.')
        return 0
    return 2
