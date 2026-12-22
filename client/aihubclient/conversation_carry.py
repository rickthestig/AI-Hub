"""Carry a conversation to another computer with a handoff (client aihub-1.86.0, hub 1.171.0 or newer; docs/conversation-carry.md).

Off by default. Three switches must all be on, because a transcript can hold anything the agent read:
- the project (an owner turns it on in the portal: project Settings, Conversations);
- the receiving computer: `modelswitch.py carry accept on` makes this computer's key pair (conversation-key.json beside the client config,
  readable by you only) and sends the hub the public half; `carry accept off` takes it away and deletes the private half;
- the sending computer: `modelswitch.py send --to COMPUTER --with-conversation`, `modelswitch.py carry send` for the latest handoff of the
  project in this folder, or "carry_conversations": "always" in switch.json (then every send does it when the project allows).

What travels: the agent's own transcript of this computer's latest conversation on the project (.aihub/conversations.json, which its hooks
write): Claude Code's and Codex's session files, or what an agent's own export command writes (OpenCode, or agents.<name>.carry in
switch.json). Before it leaves this computer every string in it is cleaned: the hub's secret patterns (carry_redact.py) and the values of the
secrets this computer keeps (aihub.py secrets) are replaced; if a kept value is still found the conversation is not sent. Thinking blocks
whose text had to change are left out (their signature would no longer match). Then it is compressed and sealed for the receiving
computer's public key, so the hub stores something it cannot open, and deletes it once fetched.

On the receiving computer `pickup` fetches it after claiming the handoff, opens it, writes it where the agent keeps its conversations (the
sending computer's project folder in it is changed to this computer's), and records it as the conversation the pickup carries on.

Encryption, standard library only (the client has no packages): X25519 (RFC 7748) for each receiving client, HKDF-SHA256 (RFC 5869), and
for the content SHAKE256 as the key stream with HMAC-SHA256 over everything (encrypt, then MAC; the tag is checked before anything is
opened). Each sealing uses a new random content key and nonce. This is not a FIPS-validated module. The private key is used in plain Python
arithmetic, which is not constant-time: it opens conversations sent to this computer and nothing else.

Every function takes `ms`, the running modelswitch program (as switch_handoffs.py does).
"""
import base64
import contextlib
import hashlib
import hmac
import json
import os
import re
import secrets as _secrets
import shutil
import subprocess
import sys
import tempfile
import time
import zlib
from pathlib import Path

FORMAT = 'aihub-carry-v1'
MAGIC = b'AHC1'
KEY_FILE = 'conversation-key.json'
MAX_SEALED = 24 << 20            # the hub's limit (hubstore/conversation_carry.py CC_MAX)
MAX_TRANSCRIPT = 256 << 20       # a transcript larger than this is not read at all

# ---- X25519 (RFC 7748, section 5) -----------------------------------------------------------------------------------------------------
_P = 2 ** 255 - 19
_A24 = 121665


def _clamp(k):
    k = bytearray(k)
    k[0] &= 248
    k[31] &= 127
    k[31] |= 64
    return int.from_bytes(k, 'little')


def x25519(k, u):
    """The X25519 function: scalar k (32 bytes) times point u (32 bytes), as 32 bytes."""
    if len(k) != 32 or len(u) != 32:
        raise ValueError('X25519 takes 32-byte values')
    scalar = _clamp(k)
    x1 = int.from_bytes(u, 'little') & ((1 << 255) - 1)
    x2, z2, x3, z3, swap = 1, 0, x1, 1, 0
    for t in range(254, -1, -1):
        bit = (scalar >> t) & 1
        swap ^= bit
        if swap:
            x2, x3, z2, z3 = x3, x2, z3, z2
        swap = bit
        a = (x2 + z2) % _P
        aa = a * a % _P
        b = (x2 - z2) % _P
        bb = b * b % _P
        e = (aa - bb) % _P
        c = (x3 + z3) % _P
        d = (x3 - z3) % _P
        da = d * a % _P
        cb = c * b % _P
        x3 = (da + cb) ** 2 % _P
        z3 = x1 * (da - cb) ** 2 % _P
        x2 = aa * bb % _P
        z2 = e * (aa + _A24 * e) % _P
    if swap:
        x2, x3, z2, z3 = x3, x2, z3, z2
    return (x2 * pow(z2, _P - 2, _P) % _P).to_bytes(32, 'little')


def public_of(private):
    return x25519(private, (9).to_bytes(32, 'little'))


def _b64(b):
    return base64.urlsafe_b64encode(b).decode().rstrip('=')


def _unb64(s):
    return base64.urlsafe_b64decode(str(s) + '=' * (-len(str(s)) % 4))


def hkdf(secret, salt, info, length=64):
    prk = hmac.new(salt or b'\0' * 32, secret, hashlib.sha256).digest()
    out, block, n = b'', b'', 1
    while len(out) < length:
        block = hmac.new(prk, block + info + bytes([n]), hashlib.sha256).digest()
        out += block
        n += 1
    return out[:length]


def _xor(data, stream):
    n = len(data)
    return (int.from_bytes(data, 'little') ^ int.from_bytes(stream, 'little')).to_bytes(n, 'little') if n else b''


def seal(key, plain, label=b'content'):
    """MAGIC + nonce + ciphertext + tag, under a 32-byte key."""
    keys = hkdf(key, b'aihub-carry-v1', b'aihub-carry-keys ' + label)
    nonce = _secrets.token_bytes(16)
    ct = _xor(plain, hashlib.shake_256(b'aihub-carry-stream-v1' + keys[:32] + nonce).digest(len(plain)))
    tag = hmac.new(keys[32:], MAGIC + label + nonce + ct, hashlib.sha256).digest()
    return MAGIC + nonce + ct + tag


def unseal(key, sealed, label=b'content'):
    if len(sealed) < 4 + 16 + 32 or sealed[:4] != MAGIC:
        raise ValueError('That is not a sealed conversation')
    keys = hkdf(key, b'aihub-carry-v1', b'aihub-carry-keys ' + label)
    nonce, ct, tag = sealed[4:20], sealed[20:-32], sealed[-32:]
    if not hmac.compare_digest(tag, hmac.new(keys[32:], MAGIC + label + nonce + ct, hashlib.sha256).digest()):
        raise ValueError('The conversation does not open with this computer\'s key, or it was changed on the way')
    return _xor(ct, hashlib.shake_256(b'aihub-carry-stream-v1' + keys[:32] + nonce).digest(len(ct)))


def wrap_key(content_key, recipient_public):
    """The content key sealed for one receiving client: a new X25519 key pair each time, its public half sent along."""
    rpub = _unb64(recipient_public)
    if len(rpub) != 32:
        raise ValueError('A receiving key is 32 bytes')
    eph = _secrets.token_bytes(32)
    epub = public_of(eph)
    shared = x25519(eph, rpub)
    if shared == bytes(32):
        raise ValueError('That receiving key is not usable')
    return _b64(epub + seal(hkdf(shared, epub + rpub, b'aihub-carry-wrap', 32), content_key, b'wrap'))


def unwrap_key(wrapped, private):
    raw = _unb64(wrapped)
    epub, sealed = raw[:32], raw[32:]
    shared = x25519(private, epub)
    if shared == bytes(32):
        raise ValueError('The conversation was sealed with an unusable key')
    return unseal(hkdf(shared, epub + public_of(private), b'aihub-carry-wrap', 32), sealed, b'wrap')


# ---- this computer's key --------------------------------------------------------------------------------------------------------------
def key_path(ms):
    return ms.aihub.CONFIG.with_name(KEY_FILE)


def load_key(ms):
    """(private, public) bytes, or None when this computer does not accept conversations."""
    try:
        rec = json.loads(key_path(ms).read_text(encoding='utf-8'))
        private = _unb64(rec['private'])
        if len(private) == 32:
            return private, public_of(private)
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def _write_private(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        json.dump(obj, f)
    with contextlib.suppress(OSError):
        os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def accept(ms, on):
    """Turn accepting conversations here on (make or keep the key pair, publish its public half) or off (withdraw it, delete the private half)."""
    path = key_path(ms)
    if not on:
        ms.hub('conversation_key_set', public='')
        with contextlib.suppress(FileNotFoundError):
            path.unlink()
        return False
    pair = load_key(ms)
    if not pair:
        private = _secrets.token_bytes(32)
        _write_private(path, {'private': _b64(private), 'created': time.time()})
        pair = (private, public_of(private))
    ms.hub('conversation_key_set', public=_b64(pair[1]))
    return True


# ---- finding and cleaning the transcript ----------------------------------------------------------------------------------------------
def claude_home():
    return Path(os.environ.get('CLAUDE_CONFIG_DIR') or Path.home() / '.claude')


def codex_home():
    return Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex')


def claude_folder_name(path):
    """The folder name Claude Code keeps a working folder's conversations under: every character but a letter or digit becomes '-'."""
    return re.sub(r'[^A-Za-z0-9]', '-', str(path))


def carry_spec(ms, agent):
    """How an agent's conversation travels: ('file', None) for Claude Code and Codex, ('export', {'export': argv, 'import': argv}) for an
    agent with export and import commands (OpenCode, or agents.<name>.carry in switch.json), else (None, None)."""
    try:
        conf = ms.load_config()
        spec = ms.registry(conf).get(agent) or {}
    except Exception:
        spec = {}
    own = spec.get('carry')
    if isinstance(own, dict) and isinstance(own.get('export'), list) and isinstance(own.get('import'), list):
        return 'export', own
    if agent in ('claude', 'codex'):
        return 'file', None
    if agent == 'opencode':   # `opencode export ID` prints the session as JSON; `opencode import FILE` reads it (not yet tried between two computers)
        return 'export', {'export': ['opencode', 'export', '{session}'], 'import': ['opencode', 'import', '{file}']}
    return None, None


def latest_record(ms, root, agent=''):
    """(agent, record) of this computer's latest conversation in the project folder, or that agent's; (agent, None) when there is none."""
    try:
        known = ms.aihub.load(Path(root) / '.aihub' / ms.CONVERSATIONS)
    except (OSError, ValueError):
        known = {}
    known = known if isinstance(known, dict) else {}
    rows = [(a, r) for a, r in known.items() if isinstance(r, dict) and (not agent or a == agent)]
    if not rows:
        return agent, None
    return max(rows, key=lambda x: float(x[1].get('at') or 0))


def find_transcript(ms, agent, rec, root):
    """The transcript file of a recorded conversation (its session id, the file), or ('', None)."""
    session = str(rec.get('session') or '')
    session = session if ms.SESSION_ID.fullmatch(session) and session != ms.LAST_SESSION else ''
    given = Path(str(rec.get('transcript') or '')) if rec.get('transcript') else None
    if given and given.is_file():
        if not session:
            session = given.stem.split('rollout-')[-1] if agent == 'codex' else given.stem
        return session, given
    if agent == 'claude':
        base = claude_home() / 'projects'
        where = Path(str(rec.get('cwd') or root))
        if session:
            hits = sorted(base.glob(f'*/{session}.jsonl'))
            return (session, hits[0]) if hits else ('', None)
        folder = base / claude_folder_name(where)
        files = sorted(folder.glob('*.jsonl'), key=lambda p: p.stat().st_mtime) if folder.is_dir() else []
        return (files[-1].stem, files[-1]) if files else ('', None)
    if agent == 'codex' and session:
        hits = sorted((codex_home() / 'sessions').glob(f'**/rollout-*{session}.jsonl'))
        return (session, hits[-1]) if hits else ('', None)
    return session, None


class _Cleaner:
    """Cleans every string of a transcript: the hub's secret patterns, then this computer's kept values (longest first)."""
    def __init__(self, redact, values):
        self.redact = redact
        self.values = sorted(((v, k) for k, v in values.items() if isinstance(v, str) and len(v) >= 4), key=lambda p: -len(p[0]))
        self.counts = {}
        self.dropped = 0

    def text(self, s):
        out = self.redact(s, self.counts)
        for v, k in self.values:
            if v in out:
                self.counts['secret ' + k] = self.counts.get('secret ' + k, 0) + out.count(v)
                out = out.replace(v, f'[secret {k}]')
        return out

    def walk(self, x):
        if isinstance(x, str):
            return self.text(x)
        if isinstance(x, list):
            out = []
            for item in x:
                if isinstance(item, dict) and item.get('type') == 'thinking' and isinstance(item.get('thinking'), str):
                    if self.text(item['thinking']) != item['thinking']:   # a changed thinking block no longer matches its signature
                        self.dropped += 1
                        continue
                    out.append(item)
                    continue
                out.append(self.walk(item))
            return out
        if isinstance(x, dict):
            return {k: self.walk(v) for k, v in x.items()}
        return x

    def lines(self, text):
        """A JSON Lines transcript, every line cleaned value by value (a line that is not JSON is cleaned as text)."""
        out = []
        for line in text.splitlines():
            if not line.strip():
                continue
            try:
                out.append(json.dumps(self.walk(json.loads(line)), ensure_ascii=False, separators=(',', ':')))
            except ValueError:
                out.append(self.text(line))
        return '\n'.join(out) + '\n'


def kept_values(ms, project):
    """{name: value} of the secrets this computer keeps that it allows for the project (aihub.py secrets), read here only."""
    sl = ms.aihub.client_part('secrets_local')
    hub = getattr(ms.aihub, 'HERE', ms.aihub)
    out = {}
    with contextlib.suppress(Exception):
        if not sl.paths(hub)[0].exists():
            return out
        rec = sl.load(hub)
        for name, entry in (rec.get('names') or {}).items():
            if isinstance(entry, dict) and sl.allowed(entry, project):
                value = sl.value_of(hub, name, entry)
                if value:
                    out[name] = value
    return out


def still_holds(ms, text):
    """The names of secrets kept on this computer whose value is still in text (by fingerprint), so the conversation is not sent."""
    with contextlib.suppress(Exception):
        return sorted(ms.aihub.client_part('secrets_local').guard_text(getattr(ms.aihub, 'HERE', ms.aihub), text))
    return []


def package(ms, root, project, agent, rec):
    """The cleaned conversation as a dict (the payload sealed for the other computer) and a short summary for the person sending."""
    kind, spec = carry_spec(ms, agent)
    if not kind:
        raise RuntimeError(f'{agent} conversations cannot travel yet: add agents.{agent}.carry {{"export": [...], "import": [...]}} in switch.json')
    cleaner = _Cleaner(ms.aihub.client_part('carry_redact').redact, kept_values(ms, project))
    where = Path(str(rec.get('cwd') or root))
    folder = ''
    with contextlib.suppress(ValueError):
        folder = where.resolve().relative_to(Path(root).resolve()).as_posix()
    folder = '' if folder == '.' else folder
    if kind == 'file':
        session, path = find_transcript(ms, agent, rec, root)
        if not path:
            raise RuntimeError(f'No {agent} conversation file was found for this project on this computer')
        if path.stat().st_size > MAX_TRANSCRIPT:
            raise RuntimeError(f'That conversation is too big to carry ({path.stat().st_size >> 20} MiB)')
        text = cleaner.lines(path.read_bytes().decode('utf-8', 'replace'))
        name = path.name
    else:
        session = str(rec.get('session') or '')
        if not ms.SESSION_ID.fullmatch(session) or session == ms.LAST_SESSION:
            raise RuntimeError(f'This computer does not know the id of its latest {agent} conversation here, so it cannot export it')
        argv = [a.replace('{session}', session) for a in spec['export']]
        r = subprocess.run(argv, cwd=str(root), capture_output=True, timeout=300, stdin=subprocess.DEVNULL)
        if r.returncode:
            raise RuntimeError(f'{agent} could not export the conversation: ' + r.stderr.decode('utf-8', 'replace')[-300:].strip())
        raw = r.stdout.decode('utf-8', 'replace')
        try:
            text = json.dumps(cleaner.walk(json.loads(raw)), ensure_ascii=False)
        except ValueError:
            text = cleaner.text(raw)
        name = f'{session}.json'
    left = still_holds(ms, text)
    if left:
        raise RuntimeError('Not sent: the conversation still holds the value of ' + ', '.join(left) + ' (kept on this computer). '
                           'Hand off without it, or start a new conversation for the other computer.')
    payload = dict(format=FORMAT, agent=agent, kind=kind, session=session, name=name, root=str(Path(root).resolve()), folder=folder,
                   text=text, made=time.time())
    summary = dict(format=FORMAT, kind=kind, lines=text.count('\n'), bytes=len(text.encode('utf-8')), redacted=cleaner.counts,
                   dropped=cleaner.dropped, client=getattr(ms.aihub, 'CLIENT', ''))
    return payload, summary


def send(ms, root, project, handoff_id, agent=''):
    """Attach this computer's latest conversation on the project (or `agent`'s) to a pending handoff. Returns what was said to the person."""
    keys = ms.hub('handoff_conversation_keys', handoff_id=handoff_id)
    if not keys.get('allowed'):
        return 'The conversation stays here: ' + str(keys.get('why') or 'the hub did not allow it')
    agent, rec = latest_record(ms, root, agent)
    if not rec:
        return 'The conversation stays here: no agent conversation on this project is recorded on this computer'
    payload, summary = package(ms, root, project, agent, rec)
    packed = zlib.compress(json.dumps(payload, ensure_ascii=False).encode('utf-8'), 9)
    content_key = _secrets.token_bytes(32)
    sealed = seal(content_key, packed)
    if len(sealed) > int(keys.get('max_bytes') or MAX_SEALED):
        return f'The conversation stays here: it is {len(sealed) >> 20} MiB once packed, over the hub\'s limit'
    wrapped = {r['device']: wrap_key(content_key, r['public']) for r in keys['recipients']}
    res = ms.hub('handoff_conversation_put', handoff_id=handoff_id, agent=agent, wrapped=wrapped,
                 content=base64.b64encode(sealed).decode(), sha256=hashlib.sha256(sealed).hexdigest(), meta=summary)
    cleaned = sum(summary['redacted'].values())
    return (f"The {agent} conversation goes with it, sealed for {', '.join(res.get('recipients') or [])} "
            f"({len(sealed) >> 10} KiB; {cleaned} secret-looking value(s) replaced"
            + (f", {summary['dropped']} thinking block(s) left out" if summary['dropped'] else '') + ').')


def _rewrite(x, old, new):
    """Every string in x with the sending computer's project folder changed to this one's (as written, and with / or \\ separators)."""
    if isinstance(x, str):
        for a, b in old:
            if a in x:
                x = x.replace(a, b)
        return x
    if isinstance(x, list):
        return [_rewrite(i, old, new) for i in x]
    if isinstance(x, dict):
        return {k: _rewrite(v, old, new) for k, v in x.items()}
    return x


def _pairs(sender_root, root):
    old = str(sender_root or '')
    if len(old) < 2:
        return []
    new = str(root)
    out = [(old, new)]
    if '\\' in old:
        out.append((old.replace('\\', '/'), new.replace('\\', '/')))
    return out


def install(ms, root, payload):
    """Write the opened conversation where its agent keeps conversations on this computer. Returns (session, where, file or '')."""
    agent, kind, session = payload['agent'], payload['kind'], str(payload.get('session') or '')
    if not ms.SESSION_ID.fullmatch(session):
        raise RuntimeError('The conversation came without a usable id')
    root = Path(root).resolve()
    where = root
    folder = str(payload.get('folder') or '')
    if folder and not folder.startswith(('/', '\\')) and '..' not in folder.replace('\\', '/').split('/'):
        cand = (root / folder).resolve()
        if root in cand.parents and cand.is_dir():
            where = cand
    pairs = _pairs(payload.get('root'), root)
    text = payload['text']
    if kind == 'file':
        lines = []
        for line in text.splitlines():
            try:
                lines.append(json.dumps(_rewrite(json.loads(line), pairs, root), ensure_ascii=False, separators=(',', ':')))
            except ValueError:
                lines.append(line)
        body = ('\n'.join(lines) + '\n').encode('utf-8')
        if agent == 'claude':
            dest = claude_home() / 'projects' / claude_folder_name(where) / f'{session}.jsonl'
        elif agent == 'codex':
            name = Path(str(payload.get('name') or '')).name
            if not re.fullmatch(r'rollout-[\w.:-]+\.jsonl', name) or session not in name:
                name = f"rollout-{time.strftime('%Y-%m-%dT%H-%M-%S')}-{session}.jsonl"
            dest = codex_home() / 'sessions' / time.strftime('%Y') / time.strftime('%m') / time.strftime('%d') / name
        else:
            raise RuntimeError(f'{agent} conversations are not written as files here')
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists() and dest.read_bytes() != body:
            shutil.copy2(dest, dest.with_name(dest.name + '.before-aihub'))   # one copy of what this computer had under the same id
        dest.write_bytes(body)
        return session, where, str(dest)
    _kind, spec = carry_spec(ms, agent)
    if _kind != 'export':
        raise RuntimeError(f'{agent} has no import command here (agents.{agent}.carry in switch.json)')
    try:
        data = json.dumps(_rewrite(json.loads(text), pairs, root), ensure_ascii=False)
    except ValueError:
        data = text
    tmp = Path(tempfile.mkdtemp(prefix='aihub-carry-'))
    try:
        f = tmp / f'{session}.json'
        fd = os.open(str(f), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as out:
            out.write(data)
        argv = [a.replace('{file}', str(f)) for a in spec['import']]
        r = subprocess.run(argv, cwd=str(where), capture_output=True, timeout=300, stdin=subprocess.DEVNULL)
        if r.returncode:
            raise RuntimeError(f'{agent} could not import the conversation: ' + r.stderr.decode('utf-8', 'replace')[-300:].strip())
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return session, where, ''


def receive(ms, root, handoff):
    """At pickup, once the handoff is claimed: fetch, open and install the conversation that came with it. Returns (agent or '', message)."""
    conv = handoff.get('conversation') or {}
    if not conv:
        return '', ''
    if conv.get('state') != 'waiting':
        return '', f"A {conv.get('agent', 'agent')} conversation came with this handoff but can no longer be fetched ({conv.get('state')})."
    pair = load_key(ms)
    if not pair:
        return '', ('A conversation came with this handoff, but this computer does not accept conversations '
                    '(`modelswitch.py carry accept on`); it starts a new one.')
    got = ms.hub('handoff_conversation_get', handoff_id=handoff['id'])
    sealed = base64.b64decode(got['content'])
    if hashlib.sha256(sealed).hexdigest() != got['sha256']:
        raise RuntimeError('The conversation was damaged on the way')
    packed = unseal(unwrap_key(got['wrapped'], pair[0]), sealed)
    payload = json.loads(zlib.decompress(packed, bufsize=1 << 20).decode('utf-8'))
    if not isinstance(payload, dict) or payload.get('format') != FORMAT or payload.get('agent') != got.get('agent'):
        raise RuntimeError('The conversation is in a form this client does not know: update it with aihub.py update')
    session, where, path = install(ms, root, payload)
    ms.remember_conversation(root, payload['agent'], session, where, path)
    return payload['agent'], f"Carried over the {payload['agent']} conversation from {got.get('sender') or 'the other computer'}."


def cmd_carry(ms, args):
    """modelswitch.py carry accept on|off | carry status | carry send [--handoff ID] [--agent NAME] [--dir DIR]"""
    if args.what == 'accept':
        if args.value not in ('on', 'off'):
            raise RuntimeError('carry accept on, or carry accept off')
        on = accept(ms, args.value == 'on')
        print('This computer now accepts conversations sent with handoffs (only from your own computers, for projects whose owner allows it).'
              if on else 'This computer no longer accepts conversations; its key is deleted.')
        return
    if args.what == 'status':
        conf = ms.load_config()
        print('Accepting conversations here: ' + ('yes' if load_key(ms) else 'no (modelswitch.py carry accept on)'))
        print('Sending with every handoff: ' + ('yes' if conf.get('carry_conversations') == 'always' else
                                                'no (send --with-conversation, or "carry_conversations": "always" in switch.json)'))
        return
    root, enrolled = ms.project_root(args.dir or os.getcwd())
    if not enrolled:
        raise RuntimeError(f'{root} is not an AI Hub project')
    project = ms.aihub.load(root / '.aihub' / 'state.json')['project']
    hid = args.handoff
    if not hid:
        rows = [h for h in ms.hub('handoffs_sent') if h.get('project') == project and h.get('status') == 'pending']
        if not rows:
            raise RuntimeError('No handoff of this project is waiting: send one first (modelswitch.py send --to COMPUTER)')
        hid = rows[0]['id']
    print(send(ms, root, project, hid, args.agent or ''))
