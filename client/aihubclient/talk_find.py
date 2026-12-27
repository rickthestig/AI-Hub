"""`aihub.py find`: find an old conversation with an agent by a few of its words (client aihub-1.99.0, hub 1.280.0; docs/find-a-conversation.md).

  aihub.py find WORDS...        the conversations on this computer that hold all of these words, best first
  aihub.py find open MARK       go on with one of them here, in its folder, with its agent
  aihub.py find on              let the hub's owner search this computer's conversations from the portal too
  aihub.py find off | status

Conversations stay where the agents keep them: Claude Code's and Codex's files, OpenCode's database. This computer reads its own when asked and keeps no list of
them. Looked through is what you and the agent said, not what tools printed and not what a program put in your place.

From the portal: off until a person types `find on` here. While it is on, the receiver keeps one waiting call open to the hub (as preview_line.py does), so a
question is answered in seconds. Only a signed-in owner can ask; no agent and no key can. What goes back, for at most HITS conversations: agent, the last name
of its folder, title, when, how many messages of yours, one line around the words and a mark. Never the conversation's id, a path or more of its text. The line
is cleaned first, whole message at a time, by the patterns of carry_redact.py and by the values this computer keeps, and then cut, so a secret cannot slip
through as half of one."""
import argparse
import contextlib
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import threading
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

BUDGET = 8.0          # seconds for one search
HITS = 20
LINE = 160
CHUNK = 1 << 20
MOST = 64 << 20       # bytes read of one conversation: of a longer one its end, where one goes on
ROW = 8 << 20         # a longer line in a file is not read as one
SAID = 200000         # characters of one message
TITLE = 4000          # characters kept of the first one, for a title
WORDS = 12
NAMES = {'claude': 'Claude Code', 'codex': 'Codex', 'opencode': 'OpenCode'}
MARK = re.compile(r'[0-9a-f]{12}')
_LINE = [None]


# ---- words ----------------------------------------------------------------------------------------------------------------------------------------
_ONE = {}
_ALSO = str.maketrans({'ł': 'l', 'ø': 'o', 'đ': 'd', 'ð': 'd', 'þ': 'th', 'æ': 'ae', 'œ': 'oe', 'ı': 'i'})   # letters with no plain one inside, as people type them without


def _fold_one(c):
    got = _ONE.get(c)
    if got is None:
        got = ''.join(x for x in unicodedata.normalize('NFKD', c.casefold()) if not unicodedata.combining(x)).translate(_ALSO)
        if len(_ONE) < 50000:
            _ONE[c] = got
    return got


def fold(text):
    """Without case and accents: Café, CAFE and cafe are the same."""
    if text.isascii():
        return text.lower()
    return ''.join(x for x in unicodedata.normalize('NFKD', text.casefold()) if not unicodedata.combining(x)).translate(_ALSO)


def words_of(text):
    """The words to look for, as text: no character in them means anything else than itself."""
    out = []
    for w in str(text).split():
        w = fold(w)[:80]
        if w and w not in out:
            out.append(w)
    if not out or len(out) > WORDS or max(map(len, out)) < 2:
        raise RuntimeError(f'Give one to {WORDS} words, one of them with two letters or more')
    return out


# A quick look at raw bytes before anything is read as JSON: letters small, and the accented ones of western languages as their letter. It may see a word that
# is not there. A piece with other letters that fold to plain ones (Polish, Turkish, full width) is folded in full.
_LATIN = {}
for _code in range(0xc0, 0x100):
    _b, _f = chr(_code).encode('utf-8')[1], _fold_one(chr(_code))
    if len(_f) == 1 and _f.isascii():
        _LATIN[_b] = ord(_f)
_TABLE = bytes(_LATIN.get(i, ord(chr(i).lower()) if i < 128 else i) for i in range(256))
_LEADS = [bytes([b]) for b in (*range(0xc4, 0xca), 0xcc, 0xcd, 0xe1)]
_PAIRS = {c.encode('utf-8'): _fold_one(c).encode() for c in map(chr, (0xdf, 0xaa, 0xb2, 0xb3, 0xb9, 0xba, 0xe6, 0xc6, 0xf8, 0xd8, 0xf0, 0xd0, 0xfe, 0xde))}
_ESCAPED = re.compile(rb'\\u0(?:0[c-fC-F]|[1-3])')


def _other(data, pairs):
    """Whether letters are in it that the table does not know (many short looks: one pattern for all of them takes thirty times as long)."""
    return (any(b in data for b in _LEADS) or any(p in data for p in pairs) or data.count(b'\xef') > data.count(b'\xef\xb8\x8f') + data.count(b'\xef\xbf\xbd')
            or b'\\u0' in data and bool(_ESCAPED.search(data)))


class _Raw:
    """Whether bytes hold the words, piece by piece."""
    def __init__(self, words):
        self.plain = [w.encode() for w in words if w.isascii() and not re.search(r'["\\/]', w)]
        self.every = len(self.plain) == len(words)   # a word with other letters, or one JSON writes in another way, is only looked for in the text itself
        self.pairs = [p for p, f in _PAIRS.items() if any(set(f) & set(w) for w in self.plain)]
        self.keep = max([len(w) for w in self.plain] or [1]) * 6

    def left(self, data, want):
        """The words of `want` that are not in this piece."""
        if not want:
            return want
        low = data.translate(_TABLE, b'\xc3')
        want = [w for w in want if w not in low]
        if want and _other(data, self.pairs):
            low = fold(re.sub(r'\\u([0-9a-fA-F]{4})', lambda m: chr(int(m.group(1), 16)), data.decode('utf-8', 'replace'))).encode('utf-8', 'replace')
            want = [w for w in want if w not in low]
        return want


# ---- the conversations here -----------------------------------------------------------------------------------------------------------------------
class Late(Exception):
    """The time for this search is over."""


def _files():
    """[(when written, agent, path)] of the conversations kept as files."""
    from .conversation_carry import claude_home, codex_home
    out = []

    def walk(folder, agent, deep):
        with contextlib.suppress(OSError):
            with os.scandir(folder) as it:
                for e in it:
                    with contextlib.suppress(OSError):
                        if e.is_dir(follow_symlinks=False):
                            if deep:
                                walk(e.path, agent, deep - 1)
                        elif e.name.endswith('.jsonl') and e.is_file(follow_symlinks=False) and (e.name.startswith('rollout-') if agent == 'codex' else not e.name.startswith('agent-')):
                            out.append((e.stat(follow_symlinks=False).st_mtime, agent, e.path))
    walk(claude_home() / 'projects', 'claude', 1)
    walk(codex_home() / 'sessions', 'codex', 3)
    walk(codex_home() / 'archived_sessions', 'codex', 0)
    return out


def _open_db():
    """OpenCode's own database, to read only, or None."""
    path = Path(os.environ.get('XDG_DATA_HOME') or Path.home() / '.local' / 'share') / 'opencode' / 'opencode.db'
    if not path.is_file():
        return None
    try:
        import sqlite3
        db = sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True, timeout=1, check_same_thread=False)
        try:
            db.execute('SELECT s.id,s.parent_id,s.title,s.directory,s.time_updated,p.data,m.data FROM session s,message m,part p WHERE m.session_id=s.id AND p.message_id=m.id LIMIT 0')
        except Exception:
            db.close()
            raise
        return db
    except Exception:   # no sqlite3 here, or another shape than the one known
        return None


def _older_opencode():
    """Before its database OpenCode kept a small file for every part."""
    base = Path(os.environ.get('XDG_DATA_HOME') or Path.home() / '.local' / 'share') / 'opencode' / 'storage'
    with contextlib.suppress(OSError):
        for f in (base / 'session').glob('*/ses_*.json'):
            with contextlib.suppress(OSError):
                yield f.stat().st_mtime, 'opencode', str(f)


def _row(raw):
    with contextlib.suppress(ValueError, RecursionError):
        d = json.loads(raw)
        if isinstance(d, dict):
            return d
    return None


class Talk:
    """One conversation as it was read: who said what, and what is known of it."""
    def __init__(self, agent, session='', cwd='', title=''):
        self.agent, self.session, self.cwd, self.title, self.first, self.said, self.mine, self.part = agent, session, cwd, title, '', [], 0, False

    def add(self, person, text, words, raw):
        from .session_excerpt import NOT_SAID, REMINDER
        if len(text) > SAID:
            text = text[:SAID].rsplit(None, 1)[0]   # never half a word, which could be half a secret
        if person:
            text = REMINDER.sub('', text).strip()
            if not text or NOT_SAID.match(text):
                return
            self.mine += 1
            self.first = self.first or (text if len(text) <= TITLE else text[:TITLE].rsplit(None, 1)[0])   # never half a word either
        low = fold(text)
        has = [w for w in words if w in low]
        if has:
            self.said.append((has, text, low))


def _claude(t, r, words):
    from .session_excerpt import _words
    m = r.get('message')
    if r.get('type') == 'custom-title' and isinstance(r.get('customTitle'), str):
        t.title = r['customTitle']
    elif r.get('type') == 'summary' and isinstance(r.get('summary'), str):
        t.first = t.first or r['summary']
    if isinstance(r.get('cwd'), str):
        t.cwd = t.cwd or r['cwd']
    if not isinstance(m, dict) or r.get('isSidechain') or r.get('isMeta') or r.get('isCompactSummary') or r.get('type') not in ('user', 'assistant'):
        return
    text = _words(m.get('content'))
    if text.strip():
        t.add(r['type'] == 'user', text, words, r)


def _codex(t, r, words):
    from .session_excerpt import _words
    p = r.get('payload') if isinstance(r.get('payload'), dict) else r
    if r.get('type') == 'session_meta' or 'cwd' in p and 'id' in p and not t.session:
        t.session, t.cwd = str(p.get('id') or t.session), str(p.get('cwd') or t.cwd)
    if p.get('type') == 'user_message' and isinstance(p.get('message'), str):
        if not getattr(t, 'events', False):
            t.events, t.said, t.mine = True, [s for s in t.said if s[1] != p['message'].strip()], 0   # what the person typed, by itself: what the model got says it again
        t.add(True, p['message'], words, r)
    elif p.get('type') == 'message' and p.get('role') in ('user', 'assistant') and not (p['role'] == 'user' and getattr(t, 'events', False)):
        text = _words(p.get('content'))
        if text.strip():
            t.add(p['role'] == 'user', text, words, r)


def _lines(f, begin, end, late):
    """The lines of a part of a file, in bounded memory: one that is too long is passed over, a last one that is not whole is given as it is."""
    f.seek(begin)
    left, held, long = end - begin, b'', False
    while left > 0:
        late()
        data = f.read(min(CHUNK, left))
        if not data:
            break
        left -= len(data)
        parts = (held + data).split(b'\n')
        held = parts.pop()
        for p in parts:
            if long:
                long = False   # the end of the one that was passed over
            elif p.strip():
                yield p
        if len(held) > ROW:
            held, long = b'', True
    if held.strip() and not long:
        yield held


def _read_file(agent, path, words, raw, late):
    """The Talk in a file when it holds all the words, else None."""
    with open(path, 'rb') as f:
        size = f.seek(0, 2)
        begin = max(0, size - MOST)
        f.seek(begin)
        want, tail, got = raw.plain, b'', 0
        while want and got < MOST:
            late()
            data = f.read(CHUNK)
            if not data:
                break
            got += len(data)
            want = raw.left(tail + data, want)
            tail = data[-raw.keep:]
        if want:
            return None
        t = Talk(agent, os.path.basename(path)[:-6] if agent == 'claude' else '')
        t.part = begin > 0
        read = _claude if agent == 'claude' else _codex
        without = lambda line: raw.every and len(raw.left(line, raw.plain)) == len(raw.plain)
        if begin:   # who and where stands at its beginning
            for line in _lines(f, 0, min(65536, begin), late):
                r = _row(line)
                if r:
                    read(t, r, ())
            t.mine = 0
        for line in _lines(f, begin, size, late):
            if (len(line) > 65536 or b'tool_result' in line or b'function_call_output' in line) and without(line):
                continue   # what a tool printed, mostly
            r = _row(line)
            if r:
                read(t, r, words)
    if agent == 'codex':
        m = re.search(r'-([0-9a-f]{8}-[0-9a-f-]{27})\.jsonl$', path)
        t.session = m.group(1) if m else t.session
    return t


def _read_db(db, session, title, folder, words, late):
    t = Talk('opencode', session, folder or '', title or '')
    for part, message in db.execute("SELECT p.data,m.data FROM part p JOIN message m ON m.id=p.message_id WHERE m.session_id=? AND p.data LIKE '%\"text\"%' ORDER BY m.id,p.id", (session,)):
        late()
        p, m = _row(part if isinstance(part, (str, bytes)) else ''), _row(message if isinstance(message, (str, bytes)) else '')
        if p and m and p.get('type') == 'text' and isinstance(p.get('text'), str) and not p.get('synthetic') and not p.get('ignored') and m.get('role') in ('user', 'assistant'):
            t.add(m['role'] == 'user', p['text'], words, None)
    return t


def _read_older(path, words, late):
    s = _row(Path(path).read_bytes()) or {}
    t, base = Talk('opencode', str(s.get('id') or ''), str(s.get('directory') or ''), str(s.get('title') or '')), Path(path).parents[2]
    if s.get('parentID') or not re.fullmatch(r'ses_[A-Za-z0-9]+', t.session):
        return None
    for f in sorted((base / 'message' / t.session).glob('msg_*.json')):
        late()
        m = _row(f.read_bytes()) or {}
        for g in sorted((base / 'part' / f.stem).glob('prt_*.json')) if m.get('role') in ('user', 'assistant') else ():
            p = _row(g.read_bytes()) or {}
            if p.get('type') == 'text' and isinstance(p.get('text'), str) and not p.get('synthetic'):
                t.add(m['role'] == 'user', p['text'], words, None)
    return t


# ---- one search -----------------------------------------------------------------------------------------------------------------------------------
def _near(low, has):
    """The length of the shortest stretch of a message that holds these words, and where it begins."""
    spots = []
    for w in has:
        at, n = low.find(w), 0
        while at >= 0 and n < 200:
            spots.append((at, w))
            at, n = low.find(w, at + 1), n + 1
    spots.sort()
    best, start, count, i = len(low), spots[0][0], {}, 0
    for at, w in spots:
        count[w] = count.get(w, 0) + 1
        while len(count) == len(has):
            a, v = spots[i]
            if at + len(w) - a < best:
                best, start = at + len(w) - a, a
            count[v] -= 1
            if not count[v]:
                del count[v]
            i += 1
    return best, start


def _score(t, words, at, now):
    """(how good, the message to show, where in its folded text)."""
    top = None
    for has, text, low in t.said:
        near, start = _near(low, has)
        s = 3 * len(has) / len(words) + 2 / (1 + near / 80)
        if top is None or s > top[0]:
            top = (s, text, start)
    if top is None:
        return None
    name = fold(t.title or t.first[:80])
    return top[0] + 2 * sum(w in name for w in words) / len(words) + 1.5 * math.exp(-max(0, now - at) / (30 * 86400)), top[1], top[2]


def _place(text, spot):
    """Where in the text a place of its folded form is."""
    if text.isascii():
        return spot
    n = 0
    for i, c in enumerate(text):
        n += len(_fold_one(c))
        if n > spot:
            return i
    return 0


def line_around(text, words, start, clean):
    """(one line of at most LINE characters around the words, whether something was left out of it)."""
    from .tool_list import _random
    whole = clean(text)
    low = fold(whole)
    has = [w for w in words if w in low]
    if whole == text:
        at = _place(whole, start)
    elif has:
        at = _place(whole, _near(low, has)[1])
    else:
        return '(The words stand in something that looks like a secret.)', True
    begin, end, half = max(0, at - 1500), at + 1500, False   # words are taken whole, long before the cut
    if begin:
        m = re.search(r'\s', whole[begin:at])
        begin, half = (begin + m.end(), False) if m else (at, True)
    out, spot = [], 0
    for m in re.finditer(r'\S+', whole[begin:end]):
        if m.start() + begin <= at:
            spot = sum(len(x) + 1 for x in out)
        w = m.group()
        cut_off = half and not out or m.end() + begin >= end and end < len(whole)   # half a word: nobody can tell what it is
        out.append('[left out]' if cut_off or _random(w) else w)
    text = ''.join(c for c in ' '.join(out) if c.isprintable())
    a = max(0, min(spot - 40, len(text) - LINE + 2))
    if a:
        a = text.find(' ', a, spot) + 1 or a
    part = text[a:a + LINE - (2 if a else 0) - 2]
    more = a + len(part) < len(text)
    if more and ' ' in part[60:]:
        part = part[:part.rindex(' ')]
    part = ('… ' if a else '') + part + (' …' if more else '')
    return part, any(x in part for x in ('[redacted', '[secret ', '[left out]'))


def mark_of(agent, session):
    return hashlib.sha256(f'aihub-find:{agent}:{session}'.encode()).hexdigest()[:12]


def _candidates(db):
    rows = _files()
    if db is not None:
        with contextlib.suppress(Exception):
            rows += [((at or 0) / 1000 if (at or 0) > 1e11 else at or 0, 'opencode', (sid, title, folder)) for sid, title, folder, at in db.execute("SELECT id,title,directory,time_updated FROM session WHERE parent_id IS NULL OR parent_id=''")]
    else:
        rows += list(_older_opencode())
    return sorted(rows, key=lambda r: (-r[0], str(r[2])))


def _read(db, agent, what, words, raw, late):
    if isinstance(what, tuple):
        return _read_db(db, *what, words, late)
    return _read_older(what, words, late) if agent == 'opencode' else _read_file(agent, what, words, raw, late)


def search(hub, text, budget=BUDGET, gone=lambda: False):
    """{hits, looked, all, back}: back is until when it looked when the time was over first (newest first), None when it saw everything."""
    from .tool_list import _random
    words = words_of(text)
    raw, until, now = _Raw(words), time.monotonic() + budget, time.time()

    def late():
        if time.monotonic() > until or gone():
            raise Late
    db, found, looked, back = _open_db(), [], 0, None
    if db is not None:   # one slow query does not go on when the time is over
        db.set_progress_handler(lambda: time.monotonic() > until or gone(), 20000)
    tasks = os.path.realpath(hub.CONFIG.with_name('tasks')) + os.sep
    try:
        rows = _candidates(db)
        try:
            for at, agent, what in rows:
                late()
                back = at
                try:
                    t = _read(db, agent, what, words, raw, late)
                except Late:
                    raise
                except Exception:
                    t = None   # it went meanwhile, or cannot be read
                looked += 1
                if t is None or not t.session or {w for has, _, _ in t.said for w in has} != set(words):
                    continue
                s = _score(t, words, at, now)
                t.said = []
                found.append((s[0], at, t, s[1], s[2]))
                if len(found) > 4 * HITS:   # only the best keep their words in memory
                    found = sorted(found, key=lambda x: (-x[0], -x[1]))[:HITS]
            back = None
        except Late:
            back = back or now
        found = sorted(found, key=lambda x: (-x[0], -x[1]))[:HITS]
        clean, hits = hub.client_part('session_excerpt').cleaner(hub, None), []
        for _, at, t, said, start in found:
            line, hid = line_around(said, words, start, clean)
            title = clean(t.title or t.first)
            title = hub.conversation_title(' '.join('[left out]' if _random(w) else w for w in title.strip().split('\n')[0].split())) if title else ''
            folder = os.path.realpath(t.cwd) if t.cwd else ''
            hit = dict(agent=t.agent, folder=''.join(c for c in clean(re.split(r'[\\/]', t.cwd.rstrip('\\/'))[-1])[:80] if c.isprintable()), title=title, at=round(at), messages=t.mine, line=line, hid=hid, mark=mark_of(t.agent, t.session), part=t.part)
            if (folder + os.sep).startswith(tasks):   # work the hub gave: its folder's name is the task's id
                hit['task'] = folder[len(tasks):].split(os.sep)[0][:80]
                hit['folder'] = ''
            hits.append(hit)
        return dict(hits=hits, looked=looked, all=back is None, back=None if back is None else round(back))
    finally:
        if db is not None:
            db.close()


# ---- on this computer -----------------------------------------------------------------------------------------------------------------------------
def on(hub):
    try:
        return getattr(hub, 'agent_settings', hub.agent_config)().get('find') is True
    except Exception:
        return False


def line_on(hub):
    """Whether anything here answers the hub: a search (find on) or the conversations in Talk (talks on, aihub-1.107.0, talk_here.py)."""
    from . import talk_here
    return on(hub) or talk_here.on(hub)


def switch(hub, value):
    conf = hub.agent_config()
    conf.pop('find', None)
    if value:
        conf['find'] = True
    hub.save(hub.AGENT_CONFIG, conf)


def day(t):
    return datetime.fromtimestamp(t).strftime('%d %B %Y').lstrip('0')


def cmd_find(hub, text):
    got = search(hub, text)
    from .tool_list import shown
    for h in got['hits']:
        where = f" in {h['folder']}" if h['folder'] else ' (work from the hub)' if h.get('task') else ''
        print(f"\n{shown(h['title'] or '(no title)')}\n  {NAMES[h['agent']]}{shown(where)}, {day(h['at'])}, {h['messages']} message{'' if h['messages'] == 1 else 's'} of yours\n  {shown(h['line'])}\n  aihub.py find open {h['mark']}")
    if not got['hits']:
        print('No conversation here holds all of these words.' if got['all'] else 'Nothing found yet.')
    if not got['all']:
        print(f"\nLooked back to {day(got['back'])}, then the {round(BUDGET)} seconds were over. Rarer words are found faster.")


def cmd_open(hub, mark):
    """Go on with a conversation in its own folder."""
    if not MARK.fullmatch(mark):
        raise RuntimeError('That is not a mark: aihub.py find WORDS shows them')
    db = _open_db()
    try:
        for _, agent, what in _candidates(db):
            session, cwd = what[0] if isinstance(what, tuple) else '', what[2] if isinstance(what, tuple) else ''
            if not session:
                with contextlib.suppress(OSError):
                    if agent == 'claude':
                        session = os.path.basename(what)[:-6]
                    elif agent == 'codex':
                        m = re.search(r'-([0-9a-f]{8}-[0-9a-f-]{27})\.jsonl$', what)
                        session = m.group(1) if m else ''
                    else:
                        d = _row(Path(what).read_bytes()) or {}
                        session, cwd = str(d.get('id') or ''), str(d.get('directory') or '')
            if not session or mark_of(agent, session) != mark:
                continue
            if not cwd:
                with open(what, 'rb') as f:
                    t = Talk(agent)
                    for line in _lines(f, 0, min(1 << 20, os.path.getsize(what)), lambda: None):
                        (_claude if agent == 'claude' else _codex)(t, _row(line) or {}, ())
                        if t.cwd:
                            break
                    cwd = t.cwd
            return _go(hub, agent, session, cwd)
    finally:
        if db is not None:
            db.close()
    raise RuntimeError('That conversation is not on this computer, or not any more')


def _go(hub, agent, session, cwd):
    import modelswitch as ms
    spec = ms.registry(ms.load_config()).get(agent) or {}
    path = ms.agent_bin(spec)
    if not path:
        raise RuntimeError(f'{NAMES[agent]} is not installed here any more')
    if not cwd or not os.path.isdir(cwd):
        raise RuntimeError('Its folder is no longer on this computer' + (': ' + cwd if cwd else ''))
    if not re.fullmatch(r'[A-Za-z0-9][\w.:-]{0,127}', session):
        raise RuntimeError('That conversation cannot be opened')
    argv = [path, *(x.replace('{session}', session) for x in spec.get('resume') or [])]
    from .tool_list import shown
    print(f'{NAMES[agent]} in {shown(cwd)}')
    os.chdir(cwd)
    if os.name == 'nt':
        sys.exit(subprocess.call(argv))
    sys.stdout.flush()
    os.execv(path, argv)


def main(hub, argv):
    p = argparse.ArgumentParser(prog='aihub.py find', description='Find an old conversation with Claude Code, Codex or OpenCode by its words. Case and accents make no difference; all words must be in one conversation.',
                                epilog='find open MARK: go on with it here. find on: let the hub\'s owner search here from the portal too. find off, find status. To look for the word on by itself: find -- on')
    p.add_argument('words', nargs='+', metavar='WORDS | open MARK | on | off | status')
    plain = argv[:1] == ['--']
    a = p.parse_args(argv)
    if plain or a.words not in (['on'], ['off'], ['status']) and not (len(a.words) == 2 and a.words[0] == 'open' and MARK.fullmatch(a.words[1])):
        return cmd_find(hub, ' '.join(a.words))
    if a.words[0] == 'open':
        return cmd_open(hub, a.words[1])
    if a.words[0] == 'on':
        from . import answers
        answers.by_a_person()
        switch(hub, True)
        print("On. A signed-in owner of the hub (on a hub for several people: only you) can search this computer's conversations from the portal while its receiver runs.")
        print('What goes to the hub, only when asked: title, folder name, time and one cleaned line for each conversation found. The hub keeps it for ten minutes at most, in memory.')
        return
    if a.words[0] == 'off':
        switch(hub, False)
        print('Off. This computer answers no search from the hub. aihub.py find WORDS still works here.')
        return
    print('Searching this computer from the portal is ' + ('on' if on(hub) else 'off. Switch it on with: aihub.py find on'))


# ---- the portal's questions ------------------------------------------------------------------------------------------------------------------------
class FindLine(threading.Thread):
    """The one waiting call. The hub answers it with questions; each answer goes back in a call of its own."""
    def __init__(self, hub):
        super().__init__(daemon=True, name='aihub-find-line')
        from .preview_line import Hub

        class Http(Hub):
            AT = '/remote/find-line/'
        self.hub, self.http, self.failed = hub, Http(hub), 0

    def run(self):
        pool = ThreadPoolExecutor(2, thread_name_prefix='aihub-find')
        try:
            while line_on(self.hub):
                pause = self.once(pool)
                end = time.monotonic() + pause
                while time.monotonic() < end and line_on(self.hub):
                    time.sleep(min(5, max(0.05, end - time.monotonic())))
        except Exception as e:   # the receiver's next look starts a new one
            self.hub.log('Find a conversation: ' + repr(e)[:200])
        finally:
            pool.shutdown(wait=False, cancel_futures=True)

    def what(self):
        from . import talk_here
        return dict(find=on(self.hub), talks=talk_here.on(self.hub))

    def once(self, pool):
        """One waiting call. Returns the seconds to rest before the next."""
        import http.client
        from .preview_line import WAIT_TIMEOUT
        try:
            status, got = self.http.post('wait', json.dumps(self.what()).encode(), WAIT_TIMEOUT)
        except (OSError, http.client.HTTPException):
            self.failed += 1
            return min(60, 2 ** min(self.failed, 6))
        if status != 200:   # a hub before 1.280.0, a paused key, or a proxy's own answer
            self.failed += 1
            return 600 if status in (400, 403, 404, 405) else min(60, 2 ** min(self.failed, 6))
        self.failed = 0
        for ask in got.get('asks') or []:
            if isinstance(ask, dict) and isinstance(ask.get('id'), str) and (isinstance(ask.get('words'), str) or ask.get('kind') in ('talks', 'talk')):
                pool.submit(self.one, ask)
        again = got.get('again')
        return min(600, again) if type(again) in (int, float) and again > 0 else 0

    def one(self, ask):
        import urllib.parse
        from . import talk_here
        talks = ask.get('kind') in ('talks', 'talk')   # aihub-1.107.0
        off = lambda: not (talk_here.on if talks else on)(self.hub)
        try:
            got = dict(error='It is switched off there') if off() else talk_here.answer(self.hub, ask) if talks else search(self.hub, ask['words'], gone=off)
        except Late:
            got = dict(error='That took too long there')
        except RuntimeError as e:
            got = dict(error=str(e)[:200])
        except Exception as e:
            self.hub.log('Find a conversation: ' + type(e).__name__)   # never a word of it in the log
            got = dict(error='It could not look through its conversations')
        if off():
            got = dict(error='It was switched off there meanwhile')
        with contextlib.suppress(Exception):
            self.http.post('answer/' + urllib.parse.quote(ask['id'], safe=''), json.dumps(got).encode(), 30)


def tick(hub):
    """The receiver's look, every half minute: keep the waiting call going while `find on` or `talks on` holds."""
    line = _LINE[0]
    if not (line and line.is_alive()) and line_on(hub):
        _LINE[0] = FindLine(hub)
        _LINE[0].start()
