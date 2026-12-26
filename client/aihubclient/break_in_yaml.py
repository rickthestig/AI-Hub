"""A project's compose file, read by this client itself (break-in test, client aihub-1.104.0; docs/break-in-test.md, "How the box is sealed").

`docker compose` does things while it only reads a file: it opens other files (include, extends, env_file, label_file), fetches from addresses, and fills in this
computer's settings. So a break-in test never gives it the project's file. This module reads the part of YAML that compose files are written in, refuses the rest,
fills in ${VARIABLES} from the project's own .env and nothing else, and what Docker gets in the end is a new file with only what break_in_box.py put there.
A mistake here can make a wrong copy of the app. It cannot make Docker open anything.

read(text) -> dicts, lists and text (a plain word is a Plain, so that the reader of a field can tell yes from "yes"); fill(tree, env); dotenv(text)."""
import re

MOST = 256 * 1024        # characters of a file
NODES, DEPTH = 20000, 40
FILLED = 4 << 20         # characters of all values together, after filling in
NAME = r'[A-Za-z_][A-Za-z0-9_]*'


class Plain(str):
    """A word without quotes."""


class Unread(ValueError):
    """Something in the file that this reader does not take."""


def _odd(text, what):
    if len(text) > MOST:
        raise Unread(f'{what} is larger than {MOST // 1024} KB')
    m = re.search('[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u2028\u2029\ufffd\ufeff]', text)
    if m:
        raise Unread(f'{what} holds a character that does not belong in it (U+{ord(m.group(0)):04X})')


class _Reader:
    def __init__(self, text):
        text = text.removeprefix('\ufeff').replace('\r\n', '\n').replace('\r', '\n')
        _odd(text, 'The compose file')
        self.rows, self.at, self.anchors, self.count = text.split('\n'), 0, {}, 0

    def bad(self, why, row=None):
        raise Unread(f'line {min(len(self.rows), (self.at if row is None else row) + 1)}: {why}')

    def node(self, depth):
        self.count += 1
        if self.count > NODES or depth > DEPTH:
            self.bad('the file is too large or too deep')

    # -- lines
    def peek(self):
        """(indent, text) of the next line with something on it, without moving past it."""
        while self.at < len(self.rows):
            row = self.rows[self.at]
            body = row.lstrip(' ')
            if not body.strip() or body[0] == '#':
                self.at += 1
                continue
            if body[0] == '\t':
                self.bad('a tab where blanks belong')
            return len(row) - len(body), body
        return -1, ''

    def whole(self):
        n, body = self.peek()
        if n == 0 and re.fullmatch(r'---\s*(?:#.*)?', body):
            self.at += 1
        got = self.block(-1, 0)
        n, body = self.peek()
        if n == 0 and re.fullmatch(r'\.\.\.\s*(?:#.*)?', body):
            self.at += 1
            n, body = self.peek()
        if n >= 0:
            self.bad('this does not belong here')
        return got

    def block(self, parent, depth):
        """The value that starts on the next line, further in than parent."""
        self.node(depth)
        n, body = self.peek()
        if n <= parent:
            return None
        if n == 0 and re.match(r'(?:---|\.\.\.)(?:\s|$)', body):
            return None
        if body.startswith('- ') or body.rstrip() == '-':
            return self.sequence(n, depth)
        if self.key(body):
            return self.mapping(n, depth)
        self.rows[self.at] = ' ' * n + body
        return self.value(n, parent, depth)

    def key(self, body):
        """(key, column after the colon) when this text begins with a key."""
        if body[0] in '"\'':
            text, end = self.quoted_in(body, 0)
            m = re.compile(r'\s*:(?=\s|$)').match(body, end)
            return (text, m.end()) if m else None
        if body[0] in '?&*!|>%@`{[':
            if body[0] in '&*!?%@`' and re.search(r':(?:\s|$)', body):
                self.bad('a key of this kind is not read here')
            return None
        for m in re.finditer(r'\s#|:(?=\s|$)', body):
            if m.group(0) != ':':
                return None
            return body[:m.start()].rstrip(), m.end()
        return None

    def put(self, out, key, value, merges):
        if key == '<<':
            merges.append(value)
            return
        if len(key) > 1000:
            self.bad('a key of more than 1,000 characters')
        if key in out:
            self.bad(f'{key[:60]} stands there twice')
        out[key] = value

    def merged(self, out, merges):
        for value in merges:
            for one in value if isinstance(value, list) else [value]:
                if not isinstance(one, dict):
                    self.bad('<< takes a mapping')
                for k, v in one.items():
                    out.setdefault(k, v)
        return out

    def mapping(self, n, depth):
        out, merges = {}, []
        while True:
            at, body = self.peek()
            if at < n or at == 0 and re.match(r'(?:---|\.\.\.)(?:\s|$)', body):
                break
            got = self.key(body) if at == n else None
            if not got:
                self.bad('this does not line up with the lines above')
            self.put(out, str(got[0]), self.after(n, n + got[1], depth, True), merges)
        return self.merged(out, merges)

    def sequence(self, n, depth):
        out = []
        while True:
            at, body = self.peek()
            if at < n or at == n and not (body.startswith('- ') or body.rstrip() == '-'):
                break
            if at != n:
                self.bad('this does not line up with the lines above')
            rest = body[1:]
            inner = rest.lstrip(' ')
            if inner[:1] == '\t':
                self.bad('a tab where blanks belong')
            col = n + 1 + len(rest) - len(inner)
            if inner and inner[0] != '#' and (inner.startswith('- ') or self.key(inner)):   # "- a: 1", and what follows lines up with a
                self.rows[self.at] = ' ' * col + inner
                out.append(self.block(n, depth + 1))
            else:
                out.append(self.after(n, n + 1, depth, False))
        return out

    def after(self, n, col, depth, is_key):
        """The value behind "key:" or "-" at this column of the line."""
        row = self.rows[self.at]
        body = row[col:].strip(' ')
        if body.startswith('\t'):
            body = body.strip()
        name = None
        m = re.match(r'&([A-Za-z0-9_.-]+)(?=\s|$)', body)
        if m:
            name, body = m.group(1), body[m.end():].strip()
        if not body or body[0] == '#':
            self.at += 1
            at, nxt = self.peek()
            if is_key and at == n and (nxt.startswith('- ') or nxt.rstrip() == '-'):   # a list may stand as far out as its key
                got = self.sequence(n, depth + 1)
            else:
                got = self.block(n, depth + 1)
        else:
            self.rows[self.at] = ' ' * (n + 1) + body
            got = self.value(n + 1, n, depth + 1)
        if name:
            self.anchors[name] = got
        return got

    # -- values
    def value(self, col, parent, depth):
        """A scalar, a flow collection or an alias that begins at this column of the current line; it ends that line."""
        self.node(depth)
        body = self.rows[self.at][col:]
        c = body[0]
        if c in '!%@`':
            self.bad(f'{c} is not read here')
        if c == '*':
            m = re.fullmatch(r'\*([A-Za-z0-9_.-]+)\s*(?:\s#.*)?', body)
            if not m or m.group(1) not in self.anchors:
                self.bad('an alias of something that is not there')
            self.at += 1
            return self.copy(self.anchors[m.group(1)], depth)
        if c in '|>':
            return self.literal(body, parent)
        if c in '[{"\'':
            text, end = self.gather(body, parent), 0
            if c in '"\'':
                got, end = self.quoted_in(text, 0)
            else:
                got, end = self.flow(text, 0, depth)
            rest = text[end:].strip()
            if rest and (rest[0] != '#' or text[end] not in ' \t\n' or '\n' in rest):
                self.bad('there is something behind the end of a value')
            return got
        rows = [self.uncomment(body)]
        if self.key(rows[0]) if rows[0] else False:
            self.bad('a key inside a value')
        self.at += 1
        while rows[-1] == self.last:   # goes on until a comment, or a line further out
            at, nxt = self.peek()
            if at <= parent:
                break
            if self.key(nxt):
                self.bad('this does not line up with the lines above')
            rows.append(self.uncomment(nxt))
            self.at += 1
        text = ' '.join(rows)
        return None if text in ('~', 'null', 'Null', 'NULL', '') else Plain(text)

    last = ''

    def uncomment(self, body):
        m = re.search(r'\s#', body)
        out = (body[:m.start()] if m else body).strip()
        self.last = None if m else out
        return out

    def copy(self, x, depth):
        self.node(depth)
        if isinstance(x, dict):
            return {k: self.copy(v, depth + 1) for k, v in x.items()}
        if isinstance(x, list):
            return [self.copy(v, depth + 1) for v in x]
        return x

    def literal(self, body, parent):
        m = re.fullmatch(r'([|>])([+-]?)([1-9]?)([+-]?)\s*(?:\s#.*)?', body)
        if not m:
            self.bad('| or > with something behind it')
        self.at += 1
        keep, rows, n = m.group(2) or m.group(4), [], parent + int(m.group(3)) if m.group(3) and parent >= 0 else None
        while self.at < len(self.rows):
            row = self.rows[self.at]
            at = len(row) - len(row.lstrip(' '))
            if row.strip():
                if n is None:
                    n = at
                if at < n or at <= parent:
                    break
            rows.append(row[n or 0:] if row.strip() else '')
            self.at += 1
        end = len(rows)
        while end and not rows[end - 1]:
            end -= 1
        tail, rows = len(rows) - end, rows[:end]
        if m.group(1) == '|':
            text = '\n'.join(rows)
        else:
            text = ''
            for i, r in enumerate(rows):
                more = r[:1] in (' ', '\t') or i and rows[i - 1][:1] in (' ', '\t')
                text += r if not i else ('\n' + r if more or not r else (r if not rows[i - 1] else ' ' + r))
        return text + ('' if keep == '-' or not rows else '\n' * (tail + 1) if keep == '+' else '\n')

    def gather(self, body, parent):
        """The text of a value in quotes or brackets, over as many lines as it takes."""
        out, state = [body], self.scan(body, (0, ''))
        self.at += 1
        while state:
            if self.at >= len(self.rows):
                self.bad('quotes or brackets that never close')
            row = self.rows[self.at]
            if row.strip() and len(row) - len(row.lstrip(' ')) <= parent and row.strip()[0] not in ']}':
                self.bad('quotes or brackets that never close')
            state = self.scan(row, state)
            out.append(row)
            self.at += 1
        return '\n'.join(out)

    @staticmethod
    def scan(text, state):
        """(how deep in brackets, in which quotes) after this line, or None when the value ended in it."""
        (deep, quote), i, n = state, 0, len(text)
        while i < n:
            c = text[i]
            if quote:
                if c == '\\' and quote == '"':
                    i += 1
                elif c == quote:
                    if quote == "'" and text[i + 1:i + 2] == "'":
                        i += 1
                    else:
                        quote = ''
                        if not deep:
                            return None
            elif c in '"\'' and (i == 0 or text[i - 1] in ' \t,[{:'):
                quote = c
            elif c == '#' and i and text[i - 1] in ' \t':
                break
            elif c in '[{':
                deep += 1
            elif c in ']}':
                deep -= 1
                if deep <= 0:
                    return None
            i += 1
        return deep, quote

    _ESC = {'0': '\0', 'a': '\a', 'b': '\b', 't': '\t', 'n': '\n', 'v': '\v', 'f': '\f', 'r': '\r', 'e': '\x1b', ' ': ' ', '"': '"', '/': '/', '\\': '\\', '\t': '\t'}

    def quoted_in(self, text, i):
        """(what stands in these quotes, the place behind them)"""
        q, out, i = text[i], [], i + 1
        while True:
            if i >= len(text):
                self.bad('quotes that never close')
            c = text[i]
            if c == q:
                if q == "'" and text[i + 1:i + 2] == "'":
                    out.append("'")
                    i += 2
                    continue
                return ''.join(out), i + 1
            if c == '\n':
                while out and out[-1] in (' ', '\t'):
                    out.pop()
                m = re.compile(r'(?:\s*\n)*[ \t]*').match(text, i)
                lines = text[i:m.end()].count('\n')
                out.append('\n' * (lines - 1) if lines > 1 else ' ')
                i = m.end()
                continue
            if c == '\\' and q == '"':
                e = text[i + 1:i + 2]
                if e == '\n':
                    i = re.compile(r'\s*').match(text, i + 1).end()
                    continue
                if e in 'xuU' and e:
                    n = {'x': 2, 'u': 4, 'U': 8}[e]
                    h = text[i + 2:i + 2 + n]
                    if not re.fullmatch('[0-9a-fA-F]{%d}' % n, h) or int(h, 16) > 0x10ffff or 0xd800 <= int(h, 16) < 0xe000:
                        self.bad('an escape that is none')
                    out.append(chr(int(h, 16)))
                    i += 2 + n
                    continue
                if e not in self._ESC or not e:
                    self.bad('an escape that is not read here')
                out.append(self._ESC[e])
                i += 2
                continue
            out.append(c)
            i += 1

    def skip(self, text, i):
        while i < len(text):
            if text[i] in ' \n\t':
                i += 1
            elif text[i] == '#' and text[i - 1] in ' \n\t':
                i = text.find('\n', i)
                i = len(text) if i < 0 else i
            else:
                break
        return i

    def flow(self, text, i, depth):
        """(a value inside brackets, the place behind it)"""
        self.node(depth)
        i = self.skip(text, i)
        c = text[i:i + 1]
        if c in ('"', "'"):
            return self.quoted_in(text, i)
        if c in ('[', '{'):
            end, out, merges, i = {'[': ']', '{': '}'}[c], [] if c == '[' else {}, [], i + 1
            while True:
                i = self.skip(text, i)
                if text[i:i + 1] == end:
                    return (self.merged(out, merges) if end == '}' else out), i + 1
                got, i = self.flow(text, i, depth + 1)
                i = self.skip(text, i)
                if end == '}':
                    if not isinstance(got, str):
                        self.bad('a key that is no word')
                    value = None
                    if text[i:i + 1] == ':':
                        i = self.skip(text, i + 1)
                        if text[i:i + 1] not in (',', '}'):
                            value, i = self.flow(text, i, depth + 1)
                            i = self.skip(text, i)
                    self.put(out, str(got), value, merges)
                else:
                    if text[i:i + 1] == ':':
                        self.bad('a key inside a list in brackets')
                    out.append(got)
                if text[i:i + 1] == ',':
                    i += 1
                elif text[i:i + 1] != end:
                    self.bad('a comma or the end of the brackets is missing')
        if c == '*':
            m = re.compile(r'\*([A-Za-z0-9_.-]+)').match(text, i)
            if not m or m.group(1) not in self.anchors:
                self.bad('an alias of something that is not there')
            return self.copy(self.anchors[m.group(1)], depth), m.end()
        if not c or c in '&!|>%@`?,]}':
            self.bad('this is not read inside brackets')
        m = re.compile(r'(?:[^,\[\]{}:#\n]|:(?![\s,\[\]{}])|(?<!\s)#)+').match(text, i)
        if not m:
            self.bad('this is not read inside brackets')
        word = m.group(0).strip()
        return (None if word in ('~', 'null') else Plain(word)), m.end()


def read(text):
    """The compose file as dicts, lists and text. Unread says what is in the way."""
    got = _Reader(text).whole()
    if not isinstance(got, dict):
        raise Unread('the compose file is not a list of settings')
    return got


# ---- variables ------------------------------------------------------------------------------------------------------------------------------------
class Filler:
    """${NAME} and its kinds, as compose fills them in, from the names given here only."""

    def __init__(self, env, missing=lambda name, needed: ''):
        self.env, self.missing, self.room = env, missing, FILLED

    def fill(self, text, deep=0):
        if '$' not in text:
            return text
        if deep > 8:
            raise Unread('variables inside variables inside variables')
        out, i, n = [], 0, len(text)
        while i < n:
            j = text.find('$', i)
            if j < 0:
                out.append(text[i:])
                break
            out.append(text[i:j])
            m = re.compile(r'\$(?:(\$)|(' + NAME + r')|\{(' + NAME + r')(:?[-?+])?)').match(text, j)
            if not m:
                raise Unread('a $ that begins no variable: write $$ for a dollar sign')
            i = m.end()
            if m.group(1):
                out.append('$')
                continue
            if m.group(2):
                out.append(self.take(self.get(m.group(2))))
                continue
            name, how, rest = m.group(3), m.group(4), ''
            if how:
                open_, k = 1, i
                while k < n and open_:
                    if text.startswith('${', k):
                        open_ += 1
                        k += 1
                    elif text[k] == '}':
                        open_ -= 1
                    k += 1
                if open_:
                    raise Unread('a ${ that never closes')
                rest, i = text[i:k - 1], k
            elif text[i:i + 1] == '}':
                i += 1
            else:
                raise Unread('a ${ of a kind that is not read here')
            have = self.env.get(name)
            there = have is not None and (have != '' or not (how or '').startswith(':'))
            if how and how[-1] == '+':
                out.append(self.take(self.fill(rest, deep + 1) if there else ''))
            elif how and how[-1] == '-' and not there:
                out.append(self.take(self.fill(rest, deep + 1)))
            else:
                out.append(self.take(have if there else self.missing(name, bool(how))))
        return ''.join(out)

    def get(self, name):
        got = self.env.get(name)
        return self.missing(name, False) if got is None else got

    def take(self, text):
        self.room -= len(text)
        if self.room < 0:
            raise Unread('its variables grow without end')
        return text

    def tree(self, x):
        if isinstance(x, dict):
            return {self.take(k): self.tree(v) for k, v in x.items()}
        if isinstance(x, list):
            return [self.tree(v) for v in x]
        return type(x)(self.take(self.fill(x))) if isinstance(x, str) else x


_LINE = re.compile(r'[ \t]*(?:export[ \t]+)?([A-Za-z_][\w.-]*)[ \t]*(?:=|:[ \t])[ \t]*')


def dotenv_parts(text, what='An .env file'):
    """[(text before the value, name, value, quote or '')], and (line, None, None, '') for what is no setting. Joined again they are the file."""
    text = text.removeprefix('\ufeff').replace('\r\n', '\n').replace('\r', '\n')
    _odd(text, what)
    out, i = [], 0
    while i < len(text):
        m = _LINE.match(text, i)
        end = text.find('\n', i)
        end = len(text) if end < 0 else end
        if not m or m.end() > end:
            out.append((text[i:end + 1], None, None, ''))
            i = end + 1
            continue
        q = text[m.end():m.end() + 1]
        if q in ('"', "'") and q:
            k = m.end() + 1
            while k < len(text) and text[k] != q:
                k += 2 if text[k] == '\\' and q == '"' else 1
            if k < len(text):
                out.append((m.group(0) + q, m.group(1), text[m.end() + 1:k], q))
                i = k
                continue_at = text.find('\n', k)
                continue_at = len(text) if continue_at < 0 else continue_at + 1
                out.append((text[k:continue_at], None, None, ''))
                i = continue_at
                continue
        value = re.split(r'[ \t]#', text[m.end():end], maxsplit=1)[0].rstrip()
        out.append((m.group(0), m.group(1), value, ''))
        out.append((text[m.end() + len(value):end + 1], None, None, ''))
        i = end + 1
    return out


def dotenv(text, env=None, what='An .env file'):
    """{name: value} of an .env file, its variables filled in from itself and env."""
    out = {}
    fill = Filler(dict(env or {}))
    for _, name, value, q in dotenv_parts(text, what):
        if name is None:
            continue
        if q == '"':
            value = re.sub(r'\\(.)', lambda m: {'n': '\n', 'r': '\r', 't': '\t', '$': '$$'}.get(m.group(1), m.group(1) if m.group(1) in '"\\' else m.group(0)), value, flags=re.S)
        if q != "'" and '$' in value:
            try:
                value = fill.fill(value)
            except Unread as e:
                if 'without end' in str(e):
                    raise
        out[name] = fill.env[name] = value
    return out
