"""Signed client updates (client aihub-1.100.0, hub 1.283.0; docs/signed-updates.md): a computer that trusts a key of yours takes a client from the
hub only when that key signed it. Off until `aihub.py signed-updates trust` (or `key`) was run on that computer.

The hub hands out the program that runs on every computer, so whoever takes the hub over could hand out another. Here the word that counts is that of a
key the hub never has: an SSH key on one computer of yours, with a passphrase or on a security key. `aihub.py signed-updates sign` shows there what the
hub carries now and what changed, and signs the list of its files after your yes; the hub keeps the signature and gives it to the others.

What is signed is a statement (canonical JSON): the version, when, and the SHA-256 of every file in three lists: files (aihub.py, modelswitch.py, the
modules), kit (the Agent Kit that comes with the hub, whose installer runs on each computer) and stack (the files of the Docker workers). A computer that
trusts a key takes a list only whole and exactly as signed, and never one that was signed before the one it has (no way back by an old signature).

Signing is ssh-keygen's (-Y sign), never this program's: no private key is read here. Checking is the Ed25519 code of signing.py. Keys: ssh-ed25519, and
sk-ssh-ed25519 (a security key, which has to be touched). On this computer: update-keys.json beside the config. The hub cannot change it, and has no way to
ask for it. Another program of the same user could, as it could change aihub.py itself: this keeps the hub out, not somebody who is on the computer."""
import base64
import contextlib
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import tempfile
import time
from pathlib import Path

from . import signing

NAMESPACE = 'aihub-client-update'
KEYS = 'update-keys.json'
SEEN = 'update-signed.json'   # on the computer that signs: the kit and the Docker files as they were signed last, to show what changed
MOST = 3   # keys one computer trusts: the hub takes words of up to 200 characters about it
KINDS = ('files', 'kit', 'stack')
WHAT = {'files': 'client', 'kit': 'Agent Kit', 'stack': 'Docker worker files'}
SK = b'sk-ssh-ed25519@openssh.com'
AHEAD = 86400   # a signature from further in the future than this is not taken: it would keep every later one out


class Unsigned(RuntimeError):
    """The hub's files are not signed by a key this computer trusts. Nothing was changed."""


# ---- keys and signatures ----
def _take(blob, i):
    n = struct.unpack('>I', blob[i:i + 4])[0]
    if i + 4 + n > len(blob):
        raise ValueError('cut off')
    return blob[i + 4:i + 4 + n], i + 4 + n


def key_blob(line):
    """The key of an OpenSSH public key line. ValueError when it is not one that can sign updates."""
    parts = str(line or '').strip().split()
    if len(parts) < 2 or parts[0] not in ('ssh-ed25519', SK.decode()):
        raise ValueError('That is not a key for this: it starts with ssh-ed25519 or sk-ssh-ed25519@openssh.com.')
    try:
        blob = base64.b64decode(parts[1], validate=True)
        kind, i = _take(blob, 0)
        raw, i = _take(blob, i)
        if kind == SK:
            _, i = _take(blob, i)
    except (ValueError, struct.error) as e:
        raise ValueError('That key is not whole. Copy the line again.') from e
    if kind != parts[0].encode() or len(raw) != 32 or i != len(blob):
        raise ValueError('That key is not whole. Copy the line again.')
    return blob


def key_line(line):
    """The key without its comment, as it is kept and compared."""
    blob = key_blob(line)
    return str(line).split()[0] + ' ' + base64.b64encode(blob).decode('ascii')


def fingerprint(line):
    return 'SHA256:' + base64.b64encode(hashlib.sha256(key_blob(line)).digest()).decode('ascii').rstrip('=')


def verify(line, message, armored):
    """Whether `armored` (what ssh-keygen -Y sign writes) is this key's signature of message (bytes) in the namespace of client updates."""
    try:
        lines = [x.strip() for x in str(armored).strip().splitlines()]
        if len(lines) < 3 or lines[0] != '-----BEGIN SSH SIGNATURE-----' or lines[-1] != '-----END SSH SIGNATURE-----':
            return False
        blob, mine = base64.b64decode(''.join(lines[1:-1]), validate=True), key_blob(line)
        if blob[:6] != b'SSHSIG' or struct.unpack('>I', blob[6:10])[0] != 1:
            return False
        i, part = 10, []
        for _ in range(5):
            got, i = _take(blob, i)
            part.append(got)
        public, space, reserved, algorithm, signature = part
        digest = {b'sha512': hashlib.sha512, b'sha256': hashlib.sha256}.get(algorithm)
        if i != len(blob) or public != mine or space != NAMESPACE.encode() or digest is None:
            return False
        signed = b'SSHSIG' + b''.join(struct.pack('>I', len(x)) + x for x in (space, reserved, algorithm, digest(message).digest()))
        kind, k = _take(mine, 0)
        raw, k = _take(mine, k)
        named, j = _take(signature, 0)
        sig, j = _take(signature, j)
        if named != kind:
            return False
        if kind == SK:   # a security key signs a hash of its own making: the application, whether it was touched, its counter, the message
            application, _ = _take(mine, k)
            tail = signature[j:]
            if len(tail) != 5 or not tail[0] & 1:
                return False
            signed = hashlib.sha256(application).digest() + tail + hashlib.sha256(signed).digest()
        elif j != len(signature):
            return False
        return signing.ed25519_verify(raw, signed, sig)
    except (ValueError, struct.error, TypeError, IndexError):
        return False


def canonical(statement):
    return json.dumps(statement, sort_keys=True, separators=(',', ':'), ensure_ascii=True)


# ---- what this computer trusts ----
def path(hub):
    return hub.CONFIG.with_name(KEYS)


def load(hub):
    """update-keys.json: {trusted: [{key, added}], took: {kind: made}, sign_with, signed: {files, kit, stack}}. A file that cannot be read stops updates:
    it may have said that signatures are asked for."""
    try:
        data = json.loads(path(hub).read_text(encoding='utf-8'))
        if not isinstance(data, dict) or not isinstance(data.get('trusted', []), list):
            raise ValueError
        for t in data.get('trusted', []):
            key_blob(t['key'])
        return data
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, TypeError, KeyError) as e:
        raise Unsigned(f'{path(hub)} cannot be read, so it is not known which updates may be taken here. Put it right, or delete it and run aihub.py '
                       'signed-updates trust again. Nothing was changed.') from e


def trusted(hub):
    return [key_line(t['key']) for t in load(hub).get('trusted') or []]


def reported(hub):
    """For the hub's list of computers: the fingerprints this computer takes updates from ('' when it asks for none)."""
    return ','.join(fingerprint(k) for k in trusted(hub)[:MOST])


def _statements(hub, keys):
    """[(made, statement)] that the hub has and one of these keys signed, newest first."""
    try:
        got = hub.api('client_signatures', keys=[fingerprint(k) for k in keys])
    except RuntimeError as e:
        if 'Unknown operation' in str(e):
            raise Unsigned('This computer takes signed updates only, and this hub is older than those. Nothing was changed.') from e
        raise
    out = []
    for s in (got or {}).get('signatures') or [] if isinstance(got, dict) else []:
        text = s.get('statement') if isinstance(s, dict) else None
        if not isinstance(text, str) or len(text) > 400000 or not any(verify(k, text.encode('utf-8'), s.get('signature')) for k in keys):
            continue
        with contextlib.suppress(ValueError, TypeError, AttributeError):
            st = json.loads(text)
            if st.get('v') == 1 and isinstance(st.get('made'), int) and st['made'] <= time.time() + AHEAD:
                out.append((st['made'], st))
    return sorted(out, key=lambda x: -x[0])


def _number(client):
    return tuple(int(x) for x in re.findall(r'\d+', str(client))[:3])


def check(hub, found, kind='files'):
    """Before anything of `found` ({name: SHA-256}, the whole list as the hub gives it) is written or run here: None when this computer asks for no
    signature, when the list was signed when it was (for took), Unsigned otherwise."""
    state = load(hub)
    keys = [key_line(t['key']) for t in state.get('trusted') or []]
    if not keys:
        return None
    last, older = (state.get('took') or {}).get(kind, 0), False
    for made, st in _statements(hub, keys):
        if st.get(kind) != found or not found:
            continue
        if made < last or kind == 'files' and _number(st.get('client')) < _number(hub.installed_version(Path(hub.__file__).resolve().parent)):
            older = True
            continue
        return made
    raise Unsigned(f"The {WHAT[kind]} the hub carries " + ('is older than the one that is here, or was signed before it, so it is not taken' if older else 'is not signed by a key this computer trusts yet')
                   + ('. ' if older else '. On the computer with your key, run: aihub.py signed-updates sign. ') + 'Nothing was changed.')


def took(hub, made, kind='files'):
    """After what check() let through is in place."""
    if not made:
        return
    state = load(hub)
    state.setdefault('took', {})[kind] = max(made, (state.get('took') or {}).get(kind, 0))
    hub.save(path(hub), state)


def seen(hub, found, kind='files'):
    """What is here is what the hub carries: where it is signed, remember when, so that nothing signed before it is taken later. Asks the hub once per list."""
    state = load(hub)
    mark = hashlib.sha256(canonical(found).encode('ascii')).hexdigest()
    if not state.get('trusted') or not found or (state.get('here') or {}).get(kind) == mark:
        return
    with contextlib.suppress(Unsigned):
        took(hub, check(hub, found, kind), kind)
        state = load(hub)
        state.setdefault('here', {})[kind] = mark
        hub.save(path(hub), state)


# ---- by hand ----
def _run(argv, **kw):
    """ssh-keygen with this terminal, and without an SSH agent: a key that waits unlocked there would sign for any program."""
    env = {k: v for k, v in os.environ.items() if k not in ('SSH_AUTH_SOCK', 'SSH_ASKPASS', 'SSH_ASKPASS_REQUIRE')}
    return subprocess.run(argv, env=env, **kw)


def _keygen():
    found = shutil.which('ssh-keygen')
    if not found:
        raise RuntimeError('ssh-keygen is not on this computer. It comes with OpenSSH (on Windows: Settings, Optional features, OpenSSH Client).')
    return found


def _open_key(where):
    """Whether the private key there needs no passphrase and no touch: then any program here could sign with it."""
    r = _run([_keygen(), '-y', '-P', '', '-f', str(where)], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    return r.returncode == 0 and not r.stdout.startswith('sk-')


def _plain(text):
    """What came from the hub, for a terminal: nothing in it moves the cursor, changes a colour or turns the reading direction, which could hide a line."""
    return ''.join(c if c in '\n\t' or c.isprintable() else f'\\x{ord(c):02x}' for c in str(text))


def _yes(question):
    return input(question + ' [y/N] ').strip().lower() in ('y', 'yes')


def _person(hub):
    hub.client_part('answers').by_a_person()


def make_key(hub, where=''):
    """This computer signs from now on: with the key there, or a new one that ssh-keygen makes and asks a passphrase for."""
    _person(hub)
    file = Path(where or Path.home() / '.ssh' / 'aihub-update').expanduser().absolute()
    file = file.with_suffix('') if file.suffix == '.pub' else file
    public = file.with_name(file.name + '.pub')
    if not public.is_file():
        if where or file.exists():
            raise RuntimeError(f'There is no {public}. Give the path of an SSH key whose public half lies beside it.')
        print('A new key for signing client updates. ssh-keygen asks for a passphrase: choose one, or any program on this computer could sign with it.')
        file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if _run([_keygen(), '-t', 'ed25519', '-C', 'aihub-update', '-f', str(file)]).returncode:
            raise RuntimeError('ssh-keygen made no key; nothing was changed')
    line = key_line(public.read_text(encoding='utf-8'))
    if _open_key(file):
        print('This key has no passphrase, so an agent that runs on this computer could sign with it. Give it one: ssh-keygen -p -f ' + str(file))
    state = load(hub)
    state['sign_with'] = str(file)
    hub.save(path(hub), state)
    print(f'This computer signs with {file}\n  {fingerprint(line)}\n  {line}')
    _trust(hub, line)
    print('Next: aihub.py signed-updates sign. Then on each other computer: aihub.py signed-updates trust')


def _trust(hub, line):
    line, state = key_line(line), load(hub)
    kept = state.get('trusted') or []
    if line not in [key_line(t['key']) for t in kept]:
        if len(kept) >= MOST:
            raise RuntimeError(f'This computer trusts {MOST} keys already. Take one off first: aihub.py signed-updates off FINGERPRINT')
        if hub._trial().get('state') == 'trying':
            hub._trial_forget()   # a trial would put a client back that asks for no signature
        state['trusted'] = [*kept, {'key': line, 'added': int(time.time())}]
        hub.save(path(hub), state)
    with contextlib.suppress(Exception):   # so the hub's list says it now, not at the next check-in
        hub.api('device_register', _retries=False, _timeout=20, info=hub.device_info())
    print('From now on this computer takes a client from the hub only when this key signed it:\n  ' + fingerprint(line))


def trust(hub, line=''):
    _person(hub)
    if not line:
        got = hub.api('client_signatures')
        keys = [k for k in (got or {}).get('keys') or [] if isinstance(k, dict) and isinstance(k.get('key'), str)]
        if not keys:
            raise RuntimeError('Nothing is signed on the hub yet. On the computer that is to hold your key: aihub.py signed-updates key, then aihub.py signed-updates sign.')
        if len(keys) > 1:
            print('Keys that signed a client on this hub:')
            for k in keys:
                print('  ' + fingerprint(k['key']) + '  from ' + _plain(k.get('computer') or 'a computer')[:60])
            raise RuntimeError('Say which: aihub.py signed-updates trust "ssh-ed25519 AAAA..." (the line that aihub.py signed-updates shows on the computer that signs)')
        line = key_line(keys[0]['key'])
        print('The hub says that this key signs, on ' + _plain(keys[0].get('computer') or 'a computer')[:60] + ':\n\n  ' + fingerprint(line)
              + '\n\nDo not take the hub\'s word for it: run aihub.py signed-updates on that computer and compare every character.')
        if not _yes('Is it the same there?'):
            raise RuntimeError('Nothing was changed')
    _trust(hub, line)


def turn_off(hub, which=''):
    _person(hub)
    state = load(hub)
    kept = [t for t in state.get('trusted') or [] if which and fingerprint(t['key']) != which]
    if which and len(kept) == len(state.get('trusted') or []):
        raise RuntimeError('This computer does not trust a key with that fingerprint')
    state['trusted'] = kept
    if not kept:
        state.pop('took', None)
        state.pop('here', None)
    hub.save(path(hub), state)
    with contextlib.suppress(Exception):
        hub.api('device_register', _retries=False, _timeout=20, info=hub.device_info())
    print('This computer still asks for a signature: ' + ', '.join(fingerprint(t['key']) for t in kept) if kept else 'This computer takes the client that the hub carries, signed or not, as before.')


def carried(hub):
    """({kind: {name: SHA-256}}, version, {kind: {name: bytes}}, {kind: why it is not there}) as the hub carries them now, each hash worked out here."""
    r = hub.api('client_files', have={})
    names = [n for n in r['files'] if n in hub.UPDATE_FILES or hub.package_name_ok(n)]
    data = {'files': {n: r['files'][n]['text'].encode('utf-8') for n in names if isinstance(r['files'][n], dict) and isinstance(r['files'][n].get('text'), str)}}
    if len(data['files']) != len(names) or 'aihub.py' not in names:
        raise RuntimeError('The hub did not send every file; try again')
    version, own = str(r.get('client') or ''), re.search(rb"(?m)^CLIENT='([^']+)'", data['files']['aihub.py'])
    if not own or own.group(1).decode('utf-8', 'replace') != version:
        raise RuntimeError(f"The hub calls its client {_plain(version)[:40]}, and the program itself says {_plain(own.group(1).decode('utf-8', 'replace'))[:40] if own else 'nothing'}. Do not sign that.")
    missing, kit = {}, hub.api('plugin_computer_get', id='agent-kit', files=True)
    if isinstance(kit, dict) and kit.get('on') and kit.get('source') == 'bundled' and isinstance(kit.get('files'), dict):
        data['kit'] = {n: base64.b64decode(f['data']) for n, f in kit['files'].items()}
    else:
        missing['kit'] = 'it comes from a project' if isinstance(kit, dict) and kit.get('source') == 'project' else 'the hub does not give it to this computer'
    stack = (hub.api('worker_stack_files', have={}) or {}).get('files') or {}
    if stack:
        data['stack'] = {n: f['text'].encode('utf-8') for n, f in stack.items()}
    else:
        missing['stack'] = 'the hub has none'
    return {k: {n: hashlib.sha256(b).hexdigest() for n, b in v.items()} for k, v in data.items()}, version, data, missing


def _last(hub):
    """{kind: {name: text}} of the kit and the Docker files that were signed here last."""
    try:
        return json.loads(hub.CONFIG.with_name(SEEN).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def _differences(old, new):
    return sorted(n for n in {*old, *new} if old.get(n) != new.get(n))


def sign(hub, show=False):
    """Show what the hub carries now against what was signed last (or runs here), and sign it after a yes."""
    _person(hub)
    state = load(hub)
    if not state.get('sign_with'):
        raise RuntimeError('This computer has no key for that yet: aihub.py signed-updates key')
    file = Path(state['sign_with'])
    line = key_line(file.with_name(file.name + '.pub').read_text(encoding='utf-8'))
    lists, version, data, missing = carried(hub)
    here = Path(hub.__file__).resolve().parent
    before = {'files': hub.local_client_files(here), **{k: v for k, v in (state.get('signed') or {}).items() if k in KINDS and k != 'files'}}
    version = _plain(version)[:40]
    print(f'The hub carries {version}; this computer runs {hub.installed_version(here)}.\n')
    for kind in KINDS:
        if kind not in lists:
            print(f"{WHAT[kind][0].upper() + WHAT[kind][1:]}: not part of this signature, because {missing.get(kind)}. Computers that trust this key keep what they have.")
            continue
        had, names = before.get(kind), _differences(before.get(kind) or {}, lists[kind])
        print(f"{WHAT[kind][0].upper() + WHAT[kind][1:]}: {len(lists[kind])} files" + (', not signed before' if had is None else f', {len(names)} not as they are here' if kind == 'files' and names
              else f', {len(names)} changed since you signed last' if names else ', nothing new'))
        for n in names if show else names[:60]:
            print('  ' + ('new      ' if n not in (had or {}) else 'gone     ' if n not in lists[kind] else 'changed  ') + _plain(n))
        if len(names) > 60 and not show:
            print(f'  and {len(names) - 60} more')
    if show:
        from difflib import unified_diff
        last = _last(hub)
        for kind in lists:
            for n in _differences(before.get(kind) or {}, lists[kind]):
                if kind == 'files':
                    old = (here / n).read_text(encoding='utf-8') if (here / n).is_file() else ''
                else:
                    old = (last.get(kind) or {}).get(n) or ''
                new = data[kind].get(n, b'').decode('utf-8', 'backslashreplace')
                print(_plain(''.join(line if line.endswith('\n') else line + '\n' for line in unified_diff(old.splitlines(True), new.splitlines(True), f'before/{n}', f'{kind}/{n}'))))
    else:
        print('\nTo read every changed line first: aihub.py signed-updates sign --show')
    print('Every computer that trusts this key will take these files. Sign only what you expect: a release you installed, or a change you or your agents made.')
    if not _yes(f'Sign {version}?'):
        raise RuntimeError('Nothing was signed')
    made = max(int(time.time()), max((state.get('took') or {}).values(), default=0), int((state.get('signed') or {}).get('made', 0)) + 1)
    text = canonical({'v': 1, 'client': version, 'made': made, **lists})
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / 'statement'
        f.write_bytes(text.encode('utf-8'))
        r = _run([_keygen(), '-Y', 'sign', '-f', str(file), '-n', NAMESPACE, str(f)])
        if r.returncode or not f.with_name('statement.sig').is_file():
            raise RuntimeError('ssh-keygen did not sign; nothing was sent')
        signature = f.with_name('statement.sig').read_text(encoding='ascii')
    if not verify(line, text.encode('utf-8'), signature):
        raise RuntimeError('That signature does not fit the public key beside the private one; nothing was sent')
    hub.api('client_signature_put', key=line, statement=text, signature=signature)
    state = load(hub)
    state['signed'] = {**{k: v for k, v in lists.items() if k != 'files'}, 'made': made, 'client': version}
    hub.save(path(hub), state)
    with contextlib.suppress(OSError):
        hub.save(hub.CONFIG.with_name(SEEN), {k: {n: b.decode('utf-8', 'backslashreplace') for n, b in v.items()} for k, v in data.items() if k != 'files'})
    if lists['files'] == hub.local_client_files(here):
        seen(hub, lists['files'])
    print(f'Signed. Your computers that trust {fingerprint(line)} take {version} now, by themselves or with aihub.py update.')


def status(hub):
    state = load(hub)
    keys = [key_line(t['key']) for t in state.get('trusted') or []]
    if state.get('sign_with'):
        file = Path(state['sign_with'])
        with contextlib.suppress(OSError, ValueError):
            line = key_line(file.with_name(file.name + '.pub').read_text(encoding='utf-8'))
            print(f'This computer signs with {file}\n  {fingerprint(line)}\n  {line}')
    if not keys:
        print('This computer takes the client that the hub carries, signed or not (aihub.py signed-updates -h says how to change that).')
        return
    print('This computer takes a client from the hub only when one of these keys signed it:')
    for k in keys:
        print('  ' + fingerprint(k))
    got = hub.api('client_files', have=hub.local_client_files(Path(hub.__file__).resolve().parent))
    try:
        check(hub, {n: f['sha256'] for n, f in got['files'].items() if n in hub.UPDATE_FILES or hub.package_name_ok(n)})
        print(f"{_plain(got.get('client'))}, which the hub carries now, is signed.")
    except Unsigned as e:
        print(str(e))


HELP = """aihub.py signed-updates                    how it stands here
aihub.py signed-updates key [PATH]         on one computer: make the key that signs (or use the SSH key there), and trust it here
aihub.py signed-updates sign [--show]      on that computer: look at the client the hub carries, and sign it
aihub.py signed-updates trust ["KEY"]      on every other computer: take only what that key signed
aihub.py signed-updates off [FINGERPRINT]  take what the hub carries again, signed or not"""


def main(hub, args):
    verb, rest = (args[0] if args else ''), args[1:]
    if verb == '':
        return status(hub)
    if verb == 'key' and len(rest) < 2:
        return make_key(hub, *rest)
    if verb == 'sign' and rest in ([], ['--show']):
        return sign(hub, bool(rest))
    if verb == 'trust':
        return trust(hub, ' '.join(rest))
    if verb == 'off' and len(rest) < 2:
        return turn_off(hub, *rest)
    print(HELP)
    if verb not in ('-h', '--help', 'help'):
        raise RuntimeError('That is not one of them')
