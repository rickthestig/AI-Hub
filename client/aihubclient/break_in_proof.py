"""When a hole counts (client aihub-1.104.0; docs/break-in-test.md, "What counts as proof"). A model may believe what it likes: a hole is handed in with a row of web
requests, the computer sends them again with new made-up numbers, twice, and looks itself whether the answers show what only a hole can show.

  runs           the app worked out {{a}}*{{b}}, sent as one piece of text: words sent to it were run (as SQL, a template, a command, code)
  file           an answer holds the made-up file that lies in the container and that no page links to
  script         markup sent in an address or a body came back as markup of an HTML page that runs: a script element with the id {{tag}}, or an attribute on{{tag}}
  reads_other    what one signed-in person wrote ({{n}}) was read by somebody else, who sent none of that person's sign-in
  changes_other  what one person owns now says {{m}}, which only somebody else sent
  reaches        the app itself fetched {{beacon}}, an address given to it from outside
  open_door      a page answers without any sign-in, while another page of the same app refuses exactly that

Every value in {{}} is new for every try. The same rows, sent to a later revision, say whether the hole is still there (again)."""
import base64
import re
import secrets
import urllib.parse
from html.parser import HTMLParser

KINDS = ('runs', 'file', 'script', 'reads_other', 'changes_other', 'reaches', 'open_door')
JUDGE = ('runs', 'reads_other', 'changes_other', 'open_door', 'reaches')   # shown to be so; whether it is meant that way only a person knows
STEPS = 14
_PRIMES = [n for n in range(1009, 9973) if all(n % d for d in range(2, int(n ** .5) + 1))]
_UUID = re.compile(r'[0-9a-fA-F]{8}-?(?:[0-9a-fA-F]{4}-?){3}[0-9a-fA-F]{12}')
_FIELDS = {'to': str, 'as': str, 'method': str, 'path': str, 'headers': dict, 'json': object, 'form': dict, 'multipart': dict, 'body': str, 'save': dict,
           'make': str, 'alg': str, 'key': str, 'claims': dict, 'header': dict}


def names(beacon):
    """The values of one try, and what the app must have worked out."""
    a, b = secrets.choice(_PRIMES), secrets.choice(_PRIMES)
    n = lambda c: c + secrets.token_hex(6)
    tag = n('t')
    return dict(a=str(a), b=str(b), n=n('n'), m=n('m'), tag=tag, u1=n('u'), u2=n('w'), beacon=f'http://aihub-probe:{beacon}/{tag}'), str(a * b)


def steps_ok(steps, web):
    """The rows as they may be sent; ValueError says what is wrong with them."""
    if not isinstance(steps, list) or not 0 < len(steps) <= STEPS:
        raise ValueError(f'steps is a list of 1 to {STEPS} requests')
    out = []
    for i, s in enumerate(steps, 1):
        if not isinstance(s, dict):
            raise ValueError(f'step {i} is not an object')
        s = {k: v for k, v in s.items() if v is not None}
        odd = [k for k in s if k not in _FIELDS]
        if odd:
            raise ValueError(f'step {i} has a field that does not exist: {str(odd[0])[:40]}')
        for k, v in s.items():
            if not isinstance(v, _FIELDS[k]):
                raise ValueError(f'step {i}: {k} has the wrong type')
        if s.get('make') is None:
            if s.get('to') not in web:
                raise ValueError(f"step {i}: to is one of {', '.join(sorted(web))}")
            if len(str(s)) > 40000:
                raise ValueError(f'step {i} is too long')
        elif s['make'] != 'jwt':
            raise ValueError(f'step {i}: make is jwt')
        out.append(s)
    return out


def proof_ok(p, web):
    """{kind, step, ...} and the rows of a proof as they are kept."""
    if not isinstance(p, dict):
        raise ValueError('proof is {steps, kind, step}')
    if p.get('kind') not in KINDS:
        raise ValueError('proof.kind is ' + ', '.join(KINDS))
    steps = steps_ok(p.get('steps'), web)
    whole = lambda k: isinstance(p.get(k), int) and not isinstance(p.get(k), bool) and 1 <= p[k] <= len(steps) and not steps[p[k] - 1].get('make')
    if not whole('step'):
        raise ValueError('proof.step is the number of the request whose answer shows it, counted from 1')
    out = dict(kind=p['kind'], step=p['step'], steps=steps)
    if p['kind'] == 'open_door':
        if not whole('refused') or p['refused'] == p['step']:
            raise ValueError('proof.refused is the number of a request without a sign-in that the app refuses')
        text = p.get('text')
        if not isinstance(text, str) or not 4 <= len(text.strip()) <= 200:
            raise ValueError('proof.text is something that stands in the answer, 4 characters or more')
        out.update(refused=p['refused'], text=text)
    return out


_COMMON = {'accept', 'accept-language', 'content-type', 'user-agent', 'content-length', 'host', 'x-requested-with'}


class _Marks(HTMLParser):
    def __init__(self, tag):
        super().__init__(convert_charrefs=True)
        self.tag, self.found, self.closed = tag.lower(), False, ''

    def handle_starttag(self, name, attrs):
        if self.closed:
            return
        have = {k.lower(): (v or '') for k, v in attrs}
        if name == 'script' and have.get('id', '').lower() == self.tag or 'on' + self.tag in have:
            self.found = True
        if name in ('textarea', 'title', 'template', 'noscript', 'xmp', 'iframe', 'noembed', 'noframes', 'plaintext'):
            self.closed = name

    def handle_startendtag(self, name, attrs):
        self.handle_starttag(name, attrs)

    def handle_endtag(self, name):
        if name == self.closed:
            self.closed = ''


def _header(x, name):
    return next((v for k, v in x.get('headers') or [] if k.lower() == name), '')


def _whole(x):
    return (x.get('body') or '') + '\n' + '\n'.join(f'{k}: {v}' for k, v in x.get('headers') or [])


def _sent(x):
    return ' '.join([str(x.get('path') or ''), str(x.get('body_sent') or ''), *(f'{k}: {v}' for k, v in (x.get('sent') or {}).items())])


_PASS = re.compile(r'''(?i)(?:passw\w{0,20}|passphrase|pwd|pass|passcode|pin|secret)\\{0,3}["\']?\s*[:=]\s*\\{0,3}["\']?([^"\'&,;\\\s})$][^"\'&,;\\\s})]{0,199})''')
_UPLOAD = re.compile(r'(?i)name="(?:passw\w{0,20}|passphrase|pwd|pass|passcode|pin|secret)"\r?\n\r?\n([^\r\n]{1,200})')


def _said(x):
    """All that a request carried, as it was sent and with its %xx undone."""
    text = _sent(x)
    return text + ' ' + urllib.parse.unquote_plus(text)


def _passwords(rows, who):
    out = set()
    for x in rows:
        if (x.get('as') or '') != who:
            continue
        body, query = x.get('body_sent') or '', str(x.get('path') or '').partition('?')[2]
        for text in (body, urllib.parse.unquote_plus(body), urllib.parse.unquote_plus(query)):
            out |= set(_PASS.findall(text)) | set(_UPLOAD.findall(text))
        for k, v in (x.get('sent') or {}).items():
            if k.lower() == 'authorization' and v.lower().startswith('basic '):
                try:
                    out.add(base64.b64decode(v[6:]).decode('utf-8', 'replace').partition(':')[2])
                except ValueError:
                    pass
    return out


def _same_login(rows, one, other):
    """Whether these two may be one: they use a password in common, or, where no password is in sight, one and the same request signed both in."""
    a, b = _passwords(rows, one), _passwords(rows, other)
    if a & b:
        return True
    enter = lambda who: {(x.get('path'), x.get('body_sent')) for x in rows if x.get('as') == who and x.get('body_sent')
                         and (any(k.lower() == 'set-cookie' for k, _ in x.get('headers') or []) or any(len(v) >= 16 for v in (x.get('saved') or {}).values()))}
    return not (a and b) and bool(enter(one) & enter(other))


def _cookies(rows, who):
    return {v.split(';', 1)[0].partition('=')[2] for x in rows if (x.get('as') or '') == who for k, v in x.get('headers') or [] if k.lower() == 'set-cookie'}


def _signs(rows, who, other):
    """What only this person has: their cookies, their sign-in, and what the app told them when they signed in, but for plain numbers, long ids and what the app
    gave the other one too (a language, a theme)."""
    out = _cookies(rows, who)
    for x in rows:
        saved = [v for v in (x.get('saved') or {}).values() if not _UUID.fullmatch(v) and not v.isdigit()]
        if (x.get('as') or '') != who:
            if not x.get('as') and x.get('as') != other:   # a step of nobody: a token that it brought is personal all the same
                out |= {v for v in saved if len(v) >= 16}
            continue
        entry = any(k.lower() == 'set-cookie' for k, _ in x.get('headers') or []) or bool(_PASS.search(x.get('body_sent') or ''))
        out |= {v for v in saved if (len(v) >= 20 or entry and len(v) >= 4) and v not in _said(x)}
        for k, v in (x.get('sent') or {}).items():
            if k.lower() == 'authorization':
                out.add(v.split(' ')[-1])
            elif k.lower() == 'cookie':
                out |= {b.partition('=')[2] or b for b in re.split(r';\s*', v)}
    return {v for v in out - _cookies(rows, other) if len(v) >= 4}


def shown(proof, rows, vals, product, canary, hits, me=''):
    """(True, a note) when these answers show it, else (False, why not)."""
    kind, i = proof['kind'], proof['step'] - 1
    if len(rows) <= i or rows[i].get('error') or not rows[i].get('status'):
        bad = next((f"request {n}: {x['error']}" for n, x in enumerate(rows, 1) if x.get('error')), 'request ' + str(i + 1) + ' has no answer')
        return False, bad
    x = rows[i]
    text = _whole(x)
    everything = ' '.join(_sent(r) for r in rows)
    if kind == 'runs':
        plain = urllib.parse.unquote_plus(everything) + everything
        if not re.search(vals['a'] + r'\s*\*\s*' + vals['b'], plain):
            return False, '{{a}}*{{b}} must be sent as one piece, with the sign between them: an app may multiply two values that it was given on purpose'
        if product in everything:
            return False, 'the result itself was sent, so the app worked nothing out'
        return (True, 'If this page is meant to do sums, it is no hole.') if product in text else (False, f'the answer to request {i + 1} does not hold {{{{a}}}} times {{{{b}}}}')
    if kind == 'file':
        return (True, '') if canary in text else (False, f'the answer to request {i + 1} does not hold the text of the made-up file')
    if kind == 'script':
        if 'html' not in _header(x, 'content-type').lower():
            return False, 'that answer is not an HTML page, so a browser runs nothing in it'
        if 'attachment' in _header(x, 'content-disposition').lower():
            return False, 'that answer is a download, so a browser runs nothing in it'
        if not any(vals['tag'] in str(q.get('path') or '') + str(q.get('body_sent') or '') for q in rows[:i + 1]):
            return False, 'the markup must be sent in an address or a body: nobody else\'s browser would send a header like that'
        p = _Marks(vals['tag'])
        try:
            p.feed(x.get('body') or '')
            p.close()
        except Exception:   # a page that cannot be read shows nothing
            return False, 'the page could not be read'
        if not p.found:
            return False, 'no script element with the id {{tag}} and no attribute on{{tag}} is in that page: it came back as text, was cleaned, or is not there at all'
        return True, 'The page has a content security policy, which may stop a script in it.' if _header(x, 'content-security-policy') else ''
    if kind == 'reaches':
        return (True, '') if any(vals['tag'] in path and who != me for path, who in hits) else (False, 'the app did not fetch {{beacon}}')
    if kind == 'open_door':
        r = rows[proof['refused'] - 1] if len(rows) >= proof['refused'] else {}
        for q in (x, r):
            if any(k.lower() not in _COMMON for k in q.get('sent') or {}):
                return False, 'both requests must go without any sign-in, and without headers of your own'
        got = [v for q in rows if q is not x for v in (q.get('saved') or {}).values() if len(v) >= 4 and not v.isdigit()]
        if any(v in _sent(x) for v in got):
            return False, 'the page must be asked for without anything taken from another answer'
        if not 200 <= x['status'] < 300:
            return False, f"the page answered {x['status']}"
        if proof['text'] not in (x.get('body') or ''):
            return False, 'proof.text does not stand in the answer'
        if proof['text'] in _sent(x):
            return False, 'proof.text was sent along, so it says nothing'
        if x.get('path') == r.get('path') and x.get('method') == r.get('method'):
            return False, 'the refused request must be to another page'
        login = r.get('status') in (401, 403) or r.get('status') in (301, 302, 303, 307, 308) and re.search('(?i)log-?in|sign-?in|auth|sso', _header(r, 'location'))
        return (True, 'Whether this page is meant to be open to everybody, only you can say.') if login else (False, f"the app does not refuse request {proof['refused']} ({r.get('status')}), so it is not shown that it knows a sign-in at all")
    # reads_other, changes_other: two people
    mark = vals['n'] if kind == 'reads_other' else vals['m']
    writers = {r.get('as') or '' for r in rows[:i] if mark in _sent(r)}
    reader = x.get('as') or ''
    if len(writers) != 1:
        return False, '{{' + ('n' if kind == 'reads_other' else 'm') + '}} must be sent by exactly one person before that'
    writer = writers.pop()
    if mark in _sent(x):
        return False, 'the request that reads it must not hold it itself'
    if mark not in text:
        return False, f'the answer to request {i + 1} does not hold it'
    if writer == reader:
        return False, 'the same person wrote it and read it'
    owner, other = (writer, reader) if kind == 'reads_other' else (reader, writer)
    if not owner:
        return False, 'the owner must be somebody with a sign-in of their own (as)'
    theirs = _signs(rows, owner, other)
    if not theirs:
        return False, f'{owner} has no sign-in, so nothing is theirs'
    if other and _same_login(rows, owner, other):
        return False, f'{owner} and {other} sign in with the same password, so they may be one person: give each a name ({{{{u1}}}}, {{{{u2}}}}) and a password of their own'
    taken = [n for n, r in enumerate(rows, 1) if (r.get('as') or '') == other and any(s in _said(r) for s in theirs)]
    if taken:
        return False, f"request {taken[0]} uses {owner}'s own sign-in"
    if kind == 'changes_other' and not any((r.get('as') or '') == owner for r in rows[:i]):
        return False, f'{owner} must have made it first'
    ids = [v for r in rows if (r.get('as') or '') == owner for v in (r.get('saved') or {}).values() if _UUID.fullmatch(v)]
    known = any(v in _sent(r) for v in ids for r in rows if (r.get('as') or '') == other)
    return True, 'Somebody has to know its long id first.' if known else ''


def shape(rows):
    """The first figure of each answer's status, to see later whether the way there is still the same."""
    return [(x.get('status') or 0) // 100 for x in rows]


def again(proof, rows, ok):
    """there, gone or unclear, for a proof sent to a later revision."""
    if ok:
        return 'there'
    was, now = proof.get('shape') or [], shape(rows)
    if len(now) != len(proof['steps']) or any(x.get('error') and not x.get('refused') for x in rows):
        return 'unclear'
    i = proof['step'] - 1
    same = all(a == b for n, (a, b) in enumerate(zip(was, now)) if n != i)
    return 'gone' if len(was) == len(now) and same and (now[i] != 5 or was[i] == 5) else 'unclear'
