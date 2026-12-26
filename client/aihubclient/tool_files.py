"""The files in which Claude Code, Codex, Gemini CLI and OpenCode keep their tool servers (MCP) and their rules on this computer: read, compared and
changed (client aihub-1.99.0; tool_list.py says what goes in; docs/tools-and-permissions.md). Only a person's own files under their home folder, never a
project's.

A settings file belongs to the person. So a JSON file is not written anew: its text is read with the place of every part (parse), and only the entries that
change are put in or taken out there. Comments, spacing, line ends and a byte order mark stay as they are. Codex's TOML gets a whole table at its end, between
two marker lines, and loses exactly those lines again. Every new text is read back (json, tomllib) and must say what the old one said plus the change, or
nothing is written. Rules of Codex and Gemini go into a file of our own beside theirs.

Which entries are ours is known from what tool_list.py remembers, not guessed from a file: an entry of the person's with the same name is shown and left."""
import contextlib
import copy
import json
import os
import re
from json.decoder import scanstring
from pathlib import Path

AGENTS = ('claude', 'codex', 'gemini', 'opencode')
NAMES = {'claude': 'Claude Code', 'codex': 'Codex', 'gemini': 'Gemini CLI', 'opencode': 'OpenCode'}
HUB_SERVER = 'ai-workspace'   # the hub's own entry (agents.py install): not in any list, never touched
MOST = 32 << 20               # bytes of a settings file that is read at all
BOM = chr(0xfeff)
GONE = object()


class Broken(RuntimeError):
    """A file that cannot be read as what it should be: it is left as it is."""


try:
    import tomllib
except ModuleNotFoundError:   # Python before 3.11: the rest of this works, and the receiver must (it loads this module at every check-in)
    class tomllib:
        TOMLDecodeError = ValueError

        @staticmethod
        def loads(_):
            raise Broken('reading it takes Python 3.11 or newer')


# ---- JSON with comments, by position -------------------------------------------------------------------------------------------------------------
class Node:
    __slots__ = ('kind', 'start', 'end', 'value', 'items')

    def __init__(self, kind, start, end, value=None, items=None):
        self.kind, self.start, self.end, self.value, self.items = kind, start, end, value, items   # items: [(key or None, where it starts, Node)]

    def data(self):
        if self.kind == 'object':
            return {k: n.data() for k, _, n in self.items}
        return [n.data() for _, _, n in self.items] if self.kind == 'array' else self.value

    def get(self, key):
        return next((n for k, _, n in self.items if k == key), None) if self.kind == 'object' else None


_SPACE = re.compile(r'(?:[ \t\r\n]+|//[^\n]*|/\*.*?\*/)*', re.S)
_WORD = re.compile(r'true|false|null|-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][-+]?\d+)?')


def parse(text):
    """The text as Nodes. Raises Broken for anything but one JSON value with comments and trailing commas around it."""
    def skip(i):
        return _SPACE.match(text, i).end()

    def value(i, deep):
        if deep > 200:
            raise Broken('it is nested too deep')
        c = text[i:i + 1]
        if c == '"':
            v, end = scanstring(text, i + 1, True)
            return Node('text', i, end, v)
        if c in ('{', '['):
            end, items, seen, j = '}' if c == '{' else ']', [], set(), skip(i + 1)
            while text[j:j + 1] != end:
                key, at = None, j
                if c == '{':
                    if text[j:j + 1] != '"':
                        raise Broken(f'a name in quotes is missing in line {text.count(chr(10), 0, j) + 1}')
                    key, j = scanstring(text, j + 1, True)
                    if key in seen:
                        raise Broken(f'a name is in it twice, in line {text.count(chr(10), 0, at) + 1}')   # which one is not said: the hub hears this sentence
                    seen.add(key)
                    j = skip(j)
                    if text[j:j + 1] != ':':
                        raise Broken(f'a colon is missing in line {text.count(chr(10), 0, j) + 1}')
                    j = skip(j + 1)
                n = value(j, deep + 1)
                items.append((key, at, n))
                j = skip(n.end)
                if text[j:j + 1] == ',':
                    j = skip(j + 1)
                elif text[j:j + 1] != end:
                    raise Broken(f'a comma or a closing bracket is missing in line {text.count(chr(10), 0, j) + 1}')
            return Node('object' if c == '{' else 'array', i, j + 1, None, items)
        m = _WORD.match(text, i)
        if not m:
            raise Broken(f'line {text.count(chr(10), 0, i) + 1} cannot be read')
        return Node('word', i, m.end(), json.loads(m.group()))
    try:
        start = skip(0)
        node = value(start, 0)
    except (ValueError, IndexError) as e:
        raise Broken('it is not valid JSON') from e
    if skip(node.end) != len(text):
        raise Broken(f'something follows its end in line {text.count(chr(10), 0, skip(node.end)) + 1}')
    return node


def _style(text):
    """(line end, one step of indentation) of a file."""
    m = re.search(r'\n([ \t]+)\S', text)
    return '\r\n' if '\r\n' in text else '\n', m.group(1) if m else '  '


def _own_line(text, at):
    """The spaces before `at` when nothing else stands before it in its line, else None."""
    begin = text.rfind('\n', 0, at) + 1
    return text[begin:at] if not text[begin:at].strip(' \t') else None


def _dump(value, step, lead, nl):
    return json.dumps(value, ensure_ascii=False, indent=step).replace('\n', nl + lead)


def _put(text, box, put, first=False):
    """Edits that add entries (key, value) to an object, or (None, value) to a list, at its end or right after a first "*"."""
    nl, step = _style(text)
    base = _own_line(text, box.start)
    if base is None:   # after "name": the line's own indentation counts
        line = text[text.rfind('\n', 0, box.start) + 1:box.start]
        base = line[:len(line) - len(line.lstrip(' \t'))]
    lead = _own_line(text, box.items[0][1]) if box.items else None
    flat = lead is None and bool(box.items)   # all in one line: it stays in one line
    lead = base + step if lead is None else lead
    entry = lambda k, v: ('' if k is None else json.dumps(k, ensure_ascii=False) + ': ') + (json.dumps(v, ensure_ascii=False) if flat else _dump(v, step, lead, nl))
    new = [entry(k, v) for k, v in put]
    if not box.items:   # keep a comment that stands in it
        inside = text[box.start + 1:box.end - 1]
        return [(box.end - 1 - (len(inside) - len(inside.rstrip())), box.end - 1, ''.join((',' if i else '') + nl + lead + x for i, x in enumerate(new)) + nl + base)]
    if first and box.items[0][0] != '*':
        return [(box.items[0][1], box.items[0][1], ''.join(x + (', ' if flat else ',' + nl + lead) for x in new))]
    after = box.items[0] if first else box.items[-1]
    end = after[2].end
    comma = _SPACE.match(text, end).end()
    comma = comma if text[comma:comma + 1] == ',' else -1
    if flat:
        at = comma + 1 if comma >= 0 else end
        return [(at, at, ('' if comma >= 0 else ',') + ' ' + ', '.join(new) + (',' if comma >= 0 else ''))]
    at = comma + 1 if comma >= 0 else end
    rest = re.compile(r'[ \t]*(?://[^\n]*|/\*[^\n]*?\*/[ \t]*(?=\r?\n))?').match(text, at).end()   # what is said about the entry in its own line stays with it
    if text[rest - 1:rest] == '\r':
        rest -= 1
    body = ''.join((',' if i else '') + nl + lead + x for i, x in enumerate(new))
    return ([] if comma >= 0 else [(end, end, ',')]) + [(rest, rest, body + (',' if comma >= 0 else ''))]


def _drop(text, box, gone):
    """Edits that take out entries by their number."""
    edits, left = [], [i for i in range(len(box.items)) if i not in gone]
    for i in sorted(gone):
        _, at, node = box.items[i]
        end = _SPACE.match(text, node.end).end()
        end = end + 1 if text[end:end + 1] == ',' else node.end
        line = text.rfind('\n', 0, at)
        tail = re.compile(r'[ \t]*').match(text, end).end()
        if line >= 0 and _own_line(text, at) is not None and text[tail:tail + 1] in ('\r', '\n', ''):
            at = line - 1 if text[line - 1:line] == '\r' else line   # a line of its own goes whole
        elif i + 1 < len(box.items) and box.items[i + 1][1] > end and not text[end:box.items[i + 1][1]].strip(' \t'):
            end = box.items[i + 1][1]
        edits.append((at, end, ''))
    if left and max(gone) > max(left):   # the last ones went, so the one before needs no comma any more
        node = box.items[max(left)][2]
        at = _SPACE.match(text, node.end).end()
        last = _SPACE.match(text, box.items[-1][2].end).end()
        if text[at:at + 1] == ',' and text[last:last + 1] != ',':
            edits.append((at, at + 1, ''))
    return edits


def _apply(text, edits):
    for _, (start, end, new) in sorted(enumerate(edits), key=lambda e: (e[1][0], e[1][1], e[0]), reverse=True):   # from the end, so that places stay right
        text = text[:start] + new + text[end:]
    return text


def _at(node, path):
    for key in path:
        node = node.get(key) if node is not None else None
    return node


def change_json(text, path, put=None, gone=(), first=False):
    """The text with entries of the object (put: {name: value}, gone: names) or of the list (put: [values], gone: values) at `path` changed; an entry that is
    there already keeps its place. first: new ones go to the front, after a leading "*". Raises Broken when the file cannot be read, or when what would be
    written does not say what was meant."""
    mark = BOM if text.startswith(BOM) else ''
    old = text = text[len(mark):] if text[len(mark):].strip() else '{}\n'
    box = root = parse(text)
    if root.kind != 'object':
        raise Broken('it is not a list of settings')
    put = {} if put is None else put
    meant, many = root.data(), isinstance(put, list)
    spot = meant
    for depth, key in enumerate(path):
        have = box.get(key)
        if have is None:
            if not put:
                return mark + text
            inner = copy.deepcopy(put)
            for k in reversed(path[depth + 1:]):
                inner = {k: inner}
            spot[key] = inner
            return _sure(mark, old, _apply(text, _put(text, box, [(key, inner)])), meant)
        if have.kind != ('array' if many and depth == len(path) - 1 else 'object'):
            raise Broken(f'"{key}" in it is something else than expected')
        box, spot = have, spot[key]
    if many:
        out = {i for i, (_, _, n) in enumerate(box.items) if any(n.data() == g for g in gone)}
        spot[:] = [v for i, v in enumerate(spot) if i not in out]
    else:
        nl, step = _style(text)
        swap = [(put[k], n, _own_line(text, at) or '') for k, at, n in box.items if k in put]
        if swap:
            text = _apply(text, [(n.start, n.end, _dump(v, step, lead, nl)) for v, n, lead in swap])
            box = _at(parse(text), path)
        out = {i for i, (k, _, _) in enumerate(box.items) if k in gone and k not in put}
        for i in out:
            spot.pop(box.items[i][0])
        put = {k: v for k, v in put.items() if spot.get(k, GONE) == GONE or spot.update({k: v})}
    if out:
        text = _apply(text, _drop(text, box, out))
        box = _at(parse(text), path)
    pairs = [(None, v) for v in put] if many else list(put.items())
    if pairs:
        text = _apply(text, _put(text, box, pairs, first and not many))
        spot.extend(put) if many else spot.update(put)
    return _sure(mark, old, text, meant)


def _sure(mark, old, new, meant):
    if parse(new).data() != meant:
        raise Broken('the change could not be written safely')
    strict = True
    with contextlib.suppress(ValueError):
        json.loads(old)
        strict = False
    if not strict:
        json.loads(new)   # a file without comments stays one that every program can read
    return mark + new


# ---- Codex's TOML, by whole tables -------------------------------------------------------------------------------------------------------------------
def _marks(name):
    return f'# >>> AI Hub, Tools and permissions: {name}', f'# <<< AI Hub, Tools and permissions: {name}'


def toml_text(v):
    if isinstance(v, bool):
        return 'true' if v else 'false'
    if isinstance(v, list):
        return '[' + ', '.join(toml_text(x) for x in v) + ']'
    return json.dumps(v, ensure_ascii=False).replace(chr(127), chr(92) + 'u007F')


def toml_block(name, entry, nl):
    start, end = _marks(name)
    key = name if re.fullmatch(r'[A-Za-z0-9_-]+', name) else json.dumps(name)
    return nl.join([start, f'[mcp_servers.{key}]', *(f'{k} = {toml_text(v)}' for k, v in entry.items()), end]) + nl


def change_toml(text, put, gone):
    """config.toml with our blocks for `gone` ({name: what we wrote}) taken out and those for `put` added at the end."""
    mark = BOM if text.startswith(BOM) else ''
    text = text[len(mark):]
    nl = '\r\n' if '\r\n' in text else '\n'
    try:
        meant = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise Broken('it is not valid TOML') from e
    new = text
    for name in [*gone, *(n for n in put if n not in gone)]:
        start, end = _marks(name)
        # Our own lines and no other: Codex puts what it adds (a folder that is trusted) before the comment at the end of the file, so between our two marks.
        ours = r'(?:\[mcp_servers\.[^\n]*(?:\n|\Z)(?:(?:' + '|'.join(map(re.escape, gone[name])) + r')[ \t]*=[^\n]*(?:\n|\Z))*)?' if name in gone else ''
        found = re.search(r'(?m)^' + re.escape(start) + r'\r?(?:\n|\Z)' + ours, new)
        if found:
            begin = found.start() - (len(nl) if new[:found.start()].endswith(nl * 2) else 0)   # with the empty line put before it
            new = new[:begin] + re.sub(r'(?m)^' + re.escape(end) + r'\r?(?:\n|\Z)', '', new[found.end():], count=1)
        elif name in gone:
            raise Broken(f'the lines of {name} are no longer as they were written')
        (meant.get('mcp_servers') or {}).pop(name, None)
        if not meant.get('mcp_servers', True):
            meant.pop('mcp_servers')
    for name, entry in put.items():
        new += ('' if not new or new.endswith('\n') else nl) + (nl if new.strip() else '') + toml_block(name, entry, nl)
        meant.setdefault('mcp_servers', {})[name] = entry
    try:
        got = tomllib.loads(new)
    except tomllib.TOMLDecodeError as e:
        raise Broken('its tool servers are written in a way that nothing can be added to') from e
    if not got.get('mcp_servers', True) and 'mcp_servers' not in meant:
        got.pop('mcp_servers')
    if got != meant:
        raise Broken('the change could not be written safely')
    return mark + new


# ---- where the files are, and reading them ----------------------------------------------------------------------------------------------------------
def places():
    """{part: path} of every file on this computer, also those that are not there yet."""
    home = Path.home()
    claude = os.environ.get('CLAUDE_CONFIG_DIR')
    codex = Path(os.environ.get('CODEX_HOME') or home / '.codex')
    gemini = home / '.gemini'
    config = Path(os.environ.get('XDG_CONFIG_HOME') or home / '.config') / 'opencode'
    opencode = next((config / n for n in ('opencode.jsonc', 'opencode.json') if (config / n).is_file()), config / 'opencode.json')
    if os.environ.get('OPENCODE_CONFIG'):
        opencode = Path(os.environ['OPENCODE_CONFIG'])
    return {'claude.servers': Path(claude) / '.claude.json' if claude else home / '.claude.json', 'claude.rules': Path(claude or home / '.claude') / 'settings.json',
            'codex.servers': codex / 'config.toml', 'codex.rules': codex / 'rules' / 'ai-hub.rules',
            'gemini.servers': gemini / 'settings.json', 'gemini.rules': gemini / 'policies' / 'ai-hub.toml',
            'opencode.servers': opencode, 'opencode.commands': opencode, 'opencode.tools': opencode}


def here():
    """The agents that have settings on this computer."""
    home, p = Path.home(), places()
    config = p['opencode.servers'].parent
    return [a for a, there in (('claude', p['claude.servers'].is_file() or p['claude.rules'].parent.is_dir()), ('codex', p['codex.servers'].parent.is_dir()),
                               ('gemini', (home / '.gemini').is_dir()), ('opencode', config.is_dir())) if there]


def raw(path):
    """The bytes of a settings file, b'' for one that is not there, and whether it was."""
    try:
        with open(path, 'rb') as f:
            data = f.read(MOST + 1)
    except FileNotFoundError:
        return b'', False
    if len(data) > MOST:
        raise Broken('it is too large')
    return data, True


def text_of(data):
    try:
        return data.decode('utf-8')
    except UnicodeDecodeError as e:
        raise Broken('it is not UTF-8 text') from e


def _data(path, kind):
    return _data_of(text_of(raw(path)[0]), kind)


def _data_of(text, kind):
    text = text[len(BOM):] if text.startswith(BOM) else text
    if kind == 'toml':
        try:
            return tomllib.loads(text)
        except tomllib.TOMLDecodeError as e:
            raise Broken('it is not valid TOML') from e
    got = parse(text).data() if text.strip() else {}
    if not isinstance(got, dict):
        raise Broken('it is not a list of settings')
    return got


def _dict(v):
    return v if isinstance(v, dict) else {}


def _words(v):
    return [x for x in v if isinstance(x, str)] if isinstance(v, list) else []


def is_hub(name, entry):
    """The hub's own server, under whatever name it was added."""
    e = _dict(entry)
    words = [*(_words(e.get('command')) or [str(e.get('command') or '')]), *_words(e.get('args'))]
    return name == HUB_SERVER or any(re.split(r'[\\/]', w)[-1] == 'aihub.py' for w in words) and 'mcp' in words


def servers_of(agent):
    """[{name, command, args} or {name, url}, with on and keys: how many values it is given] that this agent has for this person. No value of any key."""
    p = places()[agent + '.servers']
    key = {'claude': 'mcpServers', 'gemini': 'mcpServers', 'codex': 'mcp_servers', 'opencode': 'mcp'}[agent]
    out = []
    for name, e in _dict(_data(p, 'toml' if agent == 'codex' else 'json').get(key)).items():
        e = _dict(e)
        if is_hub(name, e) or not e:
            continue
        keys = sum(len(_dict(e.get(k))) for k in ('env', 'environment', 'headers', 'http_headers', 'env_http_headers')) + len(_words(e.get('env_vars'))) + bool(e.get('bearer_token_env_var'))
        on = e.get('enabled') is not False and e.get('disabled') is not True
        url = e.get('url') or e.get('httpUrl') or e.get('serverUrl')
        if isinstance(url, str) and url:
            out.append(dict(name=str(name), url=url, on=on, keys=keys, values=_values(e)))
            continue
        words = _words(e['command']) if isinstance(e.get('command'), list) else [str(e.get('command') or ''), *_words(e.get('args'))]
        if words and words[0]:
            out.append(dict(name=str(name), command=words[0], args=words[1:], on=on, keys=keys, values=_values(e)))
    return out


def _values(e):
    """The values of an entry's keys, for this program alone: nothing that holds one of them leaves the computer."""
    return [v for k in ('env', 'environment', 'headers', 'http_headers') for v in _dict(e.get(k)).values() if isinstance(v, str) and len(v) > 3]


def rules_of(agent):
    """[(allow, ask or never, the rule as the agent writes it)] of this person's own rules."""
    p, out = places(), []
    if agent == 'claude':
        perm = _dict(_data(p['claude.rules'], 'json').get('permissions'))
        out = [(do, x) for do, k in (('allow', 'allow'), ('ask', 'ask'), ('never', 'deny')) for x in _words(perm.get(k))]
    elif agent == 'opencode':
        perm = _data(p['opencode.servers'], 'json').get('permission')
        say = {'allow': 'allow', 'ask': 'ask', 'deny': 'never'}
        if isinstance(perm, str):
            perm = {'*': perm}
        for k, v in _dict(perm).items():
            for what, do in (_dict(v).items() if isinstance(v, dict) else [('', v)]):
                if isinstance(do, str) and do in say:
                    out.append((say[do], f'{k}: {what}' if what else k))
    elif agent == 'gemini':
        d = _data(p['gemini.servers'], 'json')
        t = _dict(d.get('tools'))
        out = [('allow', x) for x in _words(t.get('allowed')) + _words(d.get('allowedTools'))] + [('never', x) for x in _words(t.get('exclude')) + _words(d.get('excludeTools'))]
        folder = p['gemini.rules'].parent
        for f in sorted(folder.glob('*.toml')) if folder.is_dir() else []:
            with contextlib.suppress(Broken, OSError):
                for r in _data(f, 'toml').get('rule') or []:
                    do = {'allow': 'allow', 'ask_user': 'ask', 'deny': 'never'}.get(_dict(r).get('decision'))
                    what = [str(x) for x in (r.get('mcpName'), r.get('toolName'), r.get('commandPrefix') or r.get('commandRegex')) if isinstance(x, (str, list))] if do else []
                    if what:
                        out.append((do, ' '.join(what)))
    elif agent == 'codex':
        folder = p['codex.rules'].parent
        for f in sorted(folder.glob('*.rules')) if folder.is_dir() else []:
            with contextlib.suppress(Broken, OSError):
                for m in re.finditer(r'prefix_rule\((?:[^()"]|"(?:\\.|[^"\\])*")*\)', text_of(raw(f)[0])):
                    words = re.search(r'pattern\s*=\s*\[((?:[^"\]]|"(?:\\.|[^"\\])*")*)\]', m.group())
                    do = re.search(r'decision\s*=\s*"(\w+)"', m.group())
                    do = {'allow': 'allow', 'prompt': 'ask', 'forbidden': 'never'}.get(do.group(1) if do else 'allow')
                    if words and do:
                        out.append((do, ' '.join(re.findall(r'"((?:\\.|[^"\\])*)"', words.group(1)))))
    return out
