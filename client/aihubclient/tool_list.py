"""`aihub.py tools`: the same tool servers (MCP) and the same rules on every computer (client aihub-1.99.0, hub 1.279.0; docs/tools-and-permissions.md).

The hub's owner keeps one list there: which tool servers the agents may use, and which commands and tools they may use without asking, after asking, or never.
This computer compares that list with the settings of Claude Code, Codex, Gemini CLI and OpenCode here (tool_files.py) and shows what would change, to the
word. Nothing is written before a person says yes in a terminal on this computer: the hub cannot make it, and an agent that runs this is turned away.
The one thing that may go by itself, where `tools apply --tighten-only on` was typed here, is less: a server that goes, a rule that is stricter.

  aihub.py tools                      what would change here, file by file, and what an agent cannot keep
  aihub.py tools apply                the same, then a question, then it is written
  aihub.py tools undo                 the files as they were before the last apply
  aihub.py tools off                  no list and no report any more; what was written stays until `tools undo`
  aihub.py tools report on|off        tell the hub the names of the servers and rules each agent has here, so its page can compare computers
  aihub.py tools check [--ok]         ask the list's servers for their tools and say what changed since they were allowed (tool_check.py)
  aihub.py tools check --weekly on|off

What is ours is remembered in tools/state.json beside this client's config, with a copy of every file as it was before each apply (tools/before/). Both are
for this user alone and never part of a save. A person's own entry is never written over: one with the same name is shown and stays.

Keys: the list names them, this computer has them. A server that is started here gets them from this computer's own store (aihub.py secrets), through
`aihub.py tools run`, which starts the one command that was said yes to and no other. No value is written into an agent's file and none goes to the hub."""
import argparse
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
import unicodedata
import urllib.parse
from pathlib import Path

from . import tool_files as files
from .tool_files import AGENTS, NAMES, Broken

DOS = ('allow', 'ask', 'never')
SERVER = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,39}')
COMMAND = re.compile(r'[A-Za-z0-9_./~@+][A-Za-z0-9 _./:=@+,~-]{0,119}')   # how a command begins: plain words, nothing a shell or a pattern would read as its own
TOOL = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,79}')
KEY = re.compile(r'[A-Z_][A-Z0-9_]{0,63}')
KEPT = 10            # applies that can be undone
REPORT_AGAIN = 86400
LEFT_OUT = '(left out)'
BLANK = ''.join(map(chr, (0x115f, 0x1160, 0x2800, 0x3164, 0xffa0)))   # letters that look like nothing
LONG = 500           # a longer line of the preview says how long it is
OLD_HUB = 'This hub does not keep a list of tools and permissions yet (it needs 1.279.0)'
FOR = 'tools:'       # aihub.py secrets set NAME --project tools:<server>: this computer lets that server have the key


class Changed(RuntimeError):
    """A file is not what it was when the person looked."""


def shown(text):
    """For the terminal: nothing a name from elsewhere holds may steer it."""
    return ''.join(c if c.isprintable() else '\\x%02x' % ord(c) if ord(c) < 256 else '\\u%04x' % ord(c) for c in str(text))


def exactly(text):
    """For the lines a yes is given to: also what is printed as nothing, or on top of another letter, is written out."""
    return ''.join('\\u%04x' % ord(c) if ord(c) > 126 and (unicodedata.combining(c) or c in BLANK) else c for c in shown(text))


def line_of(words):
    return shlex.join(words)


# ---- the list ------------------------------------------------------------------------------------------------------------------------------------
def _plain(v, most):
    return isinstance(v, str) and 0 < len(v) <= most and v.isprintable()


def address_problem(url):
    """'' for an address a server may have: https, or http on this computer itself; no name, password or question in it."""
    try:
        u = urllib.parse.urlsplit(url)
        host, _ = u.hostname or '', u.port
    except ValueError:
        return 'it cannot be read'
    if not host or not url.isascii() or ' ' in url:
        return 'it cannot be read'
    if u.scheme != 'https' and not (u.scheme == 'http' and host in ('127.0.0.1', 'localhost', '::1')):
        return 'it is not an https address'
    return 'it has a name, a password or a key in it' if u.username is not None or u.password is not None or u.query or u.fragment or '$' in url or '{' in url else ''


def checked(got):
    """The hub's list with nothing in it that is not looked at here again. Raises RuntimeError when anything is not as it must be."""
    def no(what):
        raise RuntimeError('The hub sent a list this client does not take: ' + shown(what)[:200])
    servers, rules, names = [], [], set()
    if not isinstance(got, dict) or not isinstance(got.get('servers'), list) or not isinstance(got.get('rules'), list) or len(got['servers']) > 100 or len(got['rules']) > 500:
        no('it is not a list of servers and rules')
    for s in got['servers']:
        name = s.get('name') if isinstance(s, dict) else None
        if not isinstance(name, str) or not SERVER.fullmatch(name) or name.lower() in names or name == files.HUB_SERVER:
            no(f'the server name {name!r}')
        names.add(name.lower())
        agents = [a for a in AGENTS if isinstance(s.get('agents'), list) and a in s['agents']]
        if s.get('url'):
            token = s.get('token') or ''
            if not _plain(s['url'], 500) or address_problem(s['url']) or (token and not (isinstance(token, str) and KEY.fullmatch(token))):
                no(f'the address of {name}')
            servers.append(dict(name=name, url=s['url'], token=token, agents=agents))
            continue
        args, keys = s.get('args') or [], s.get('keys') or []
        if not _plain(s.get('command'), 300) or not isinstance(args, list) or len(args) > 60 or not all(a == '' or _plain(a, 1000) for a in args):
            no(f'the command of {name}')
        if not isinstance(keys, list) or len(keys) > 20 or not all(isinstance(k, str) and KEY.fullmatch(k) for k in keys):
            no(f'the names of the keys of {name}')
        servers.append(dict(name=name, command=s['command'], args=list(args), keys=sorted(set(keys)), agents=agents))
    seen = set()
    for r in got['rules']:
        kind = r.get('kind') if isinstance(r, dict) else None
        if kind == 'command' and isinstance(r.get('text'), str) and COMMAND.fullmatch(r['text']) and '  ' not in r['text'] and r['text'] == r['text'].strip():
            rule = dict(kind=kind, text=r['text'], do=r.get('do'))
        elif kind == 'tool' and isinstance(r.get('server'), str) and SERVER.fullmatch(r['server']) and r['server'] != files.HUB_SERVER and isinstance(r.get('tool'), str) and (r['tool'] == '' or TOOL.fullmatch(r['tool'])):
            rule = dict(kind=kind, server=r['server'], tool=r['tool'], do=r.get('do'))
        else:
            no(f'the rule {r!r}')
        if rule['do'] not in DOS or rule_key(rule) in seen:
            no(f'the rule {r!r}')
        seen.add(rule_key(rule))
        rules.append(rule)
    return dict(servers=sorted(servers, key=lambda s: s['name']), rules=sorted(rules, key=lambda r: (DOS.index(r['do']), rule_key(r))))


def rule_key(r):
    return (r['kind'], r.get('text', ''), r.get('server', ''), r.get('tool', ''))


def tighter(was, new):
    """The strictest mix of the list that was said yes to and a newer one: what went from it, and every rule that got stricter. No new server, no other
    command or address, no looser rule."""
    now = {s['name']: s for s in new['servers']}
    servers = [dict(s, agents=[a for a in s['agents'] if a in now[s['name']]['agents']]) for s in was['servers'] if s['name'] in now]
    level = {'allow': 0, None: 1, 'ask': 2, 'never': 3}
    a, b = {rule_key(r): r for r in was['rules']}, {rule_key(r): r for r in new['rules']}
    rules = []
    for k in {**a, **b}:
        r = max((x for x in (a.get(k), b.get(k))), key=lambda x: level[x['do'] if x else None])
        if r:
            rules.append(r)
    return dict(servers=[s for s in servers if s['agents']], rules=sorted(rules, key=lambda r: (DOS.index(r['do']), rule_key(r))))


# ---- what each agent's files should hold ----------------------------------------------------------------------------------------------------------
def _home(word):
    """~ at the front of a word means this person's own folder, on each computer another one."""
    return str(Path.home()) + word[1:].replace('/', os.sep) if word == '~' or word.startswith('~/') else word


def _starts(hub, s):
    """The words that start a server here."""
    words = [_home(w) for w in (s['command'], *s['args'])]
    if s.get('keys'):
        return [*hub_words(hub), 'tools', 'run', '--keys', ','.join(s['keys']), '--server', s['name'], '--', *words]   # which keys: part of what is said yes to
    return _windows(words)


def hub_words(hub):
    return [sys.executable, str(Path(hub.__file__).resolve()), '--config', str(hub.CONFIG.resolve())]


def _windows(words):
    """On Windows npx and the like are batch files, which agents can only start through cmd. A word cmd would read as its own cannot go there."""
    if os.name != 'nt':
        return words
    path = shutil.which(words[0]) or ''
    if not path.lower().endswith(('.cmd', '.bat')):
        return words
    if any(re.search(r'[&|<>^%!"\r\n]', w) for w in words):
        raise Broken('its command has a character in it that the Windows command line would read as its own')
    return ['cmd', '/c', *words]


def _asks_program(name, words, wanted):
    """Whether the installed program knows something, by its own help. None when it is not there or does not answer."""
    path = shutil.which(name)
    if not path:
        return None
    try:
        r = subprocess.run([path, *words], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', timeout=25,
                           **({'creationflags': 0x08000000} if os.name == 'nt' else {}))
    except (OSError, subprocess.SubprocessError):
        return None
    return r.returncode == 0 and wanted in r.stdout


def codex_rules():
    return _asks_program('codex', ['execpolicy', '--help'], 'check')


def gemini_rules():
    return _asks_program('gemini', ['--help'], '--policy')


def rule_text(r):
    return r['text'] if r['kind'] == 'command' else (f"{r['tool']} of {r['server']}" if r['tool'] else f"every tool of {r['server']}")


def wants(hub, agent, lst):
    """({part: what we would have in it}, [(whether a never is not kept, sentence)]) for one agent."""
    out, notes = {}, []
    servers = {}
    never = {}   # server -> its tools that are never to be used, '' for all
    for r in lst['rules']:
        if r['kind'] == 'tool' and r['do'] == 'never':
            never.setdefault(r['server'], []).append(r['tool'])
    for s in lst['servers']:
        if agent not in s['agents']:
            continue
        name, url = s['name'], s.get('url')
        try:
            words = None if url else _starts(hub, s)
        except Broken as e:
            notes.append((False, f'The server {name} is not written for {NAMES[agent]}: {e}'))
            continue
        bearer = lambda form: {'headers': {'Authorization': 'Bearer ' + form.replace('NAME', s['token'])}} if s.get('token') else {}
        no = never.get(name, [])
        if agent == 'claude':
            e = dict(type='http', url=url, **bearer('${NAME}')) if url else dict(type='stdio', command=words[0], args=words[1:])
        elif agent == 'codex':
            e = dict(url=url, **({'bearer_token_env_var': s['token']} if s.get('token') else {})) if url else dict(command=words[0], args=words[1:])
            e.update({'enabled': False} if '' in no else {'disabled_tools': sorted(no)} if no else {})
        elif agent == 'gemini':
            e = dict(httpUrl=url, **bearer('$NAME')) if url else dict(command=words[0], args=words[1:])
            e.update({'excludeTools': sorted(no)} if no and '' not in no else {})
        else:
            e = dict(type='remote', url=url, **bearer('{env:NAME}'), enabled=True) if url else dict(type='local', command=words, enabled=True)
        servers[name] = e
    out[agent + '.servers'] = servers
    if agent == 'claude':
        form = lambda r: f"Bash({r['text']}:*)" if r['kind'] == 'command' else f"mcp__{r['server']}" + (f"__{r['tool']}" if r['tool'] else '')
        out['claude.rules'] = {k: [form(r) for r in lst['rules'] if r['do'] == do] for do, k in (('allow', 'allow'), ('ask', 'ask'), ('never', 'deny'))}
    elif agent == 'codex':
        out['codex.rules'] = _codex_text(lst, servers, notes)
    elif agent == 'gemini':
        out['gemini.rules'] = _gemini_text(lst, notes)
    else:
        say = {'allow': 'allow', 'ask': 'ask', 'never': 'deny'}
        out['opencode.commands'] = {p: say[r['do']] for r in lst['rules'] if r['kind'] == 'command' for p in (r['text'], r['text'] + ' *')}
        out['opencode.tools'] = {f"{r['server']}_{re.sub(r'[^A-Za-z0-9_-]', '_', r['tool']) or '*'}": say[r['do']] for r in lst['rules'] if r['kind'] == 'tool'}
    return out, notes


HEAD = '# Written by AI Hub, Tools and permissions (aihub.py tools). Changes made here by hand are kept, and then this file is left alone.'


def _codex_text(lst, servers, notes):
    rows = [r for r in lst['rules'] if r['kind'] == 'command']
    for r in lst['rules']:
        if r['kind'] == 'tool' and not (r['do'] == 'never' and r['server'] in servers):
            if r['do'] == 'never' and r['server'] not in {s['name'] for s in _mine('codex')}:
                continue   # Codex does not have that server
            notes.append((r['do'] == 'never', f"Codex cannot keep \"{r['do']}\" for {rule_text(r)}: " + (
                'that server is an entry of your own there. Take it out there, or name the tool under its disabled_tools' if r['do'] == 'never' else 'it asks about the tools of a server by settings of its own')))
    if rows and codex_rules() is not True:
        notes.append((any(r['do'] == 'never' for r in rows), 'Codex here ' + ('did not say whether it reads rules for commands' if codex_rules() is None else 'is a version that reads no rules for commands: update it') + ', so do not count on them there'))
    say = {'allow': 'allow', 'ask': 'prompt', 'never': 'forbidden'}
    return '\n'.join([HEAD, *(f"prefix_rule(pattern={json.dumps(r['text'].split(), ensure_ascii=False)}, decision=\"{say[r['do']]}\")" for r in rows)]) + '\n' if rows else ''


def _gemini_text(lst, notes):
    # Priorities: a never above everything a person wrote, allow and ask below it, so that their own entries count first.
    if lst['rules'] and gemini_rules() is not True:
        notes.append((any(r['do'] == 'never' for r in lst['rules']), 'Gemini CLI here ' + ('did not say whether it reads policy files' if gemini_rules() is None else 'is a version that reads no policy files: update it') + ', so do not count on these rules there'))
    say = {'allow': ('allow', 1), 'ask': ('ask_user', 2), 'never': ('deny', 999)}
    rows = []
    for r in lst['rules']:
        do, n = say[r['do']]
        what = [f"toolName = \"run_shell_command\"\ncommandPrefix = {json.dumps(r['text'])}"] if r['kind'] == 'command' else [f"mcpName = {json.dumps(r['server'])}" + (f"\ntoolName = {json.dumps(r['tool'])}" if r['tool'] else '')]
        rows.append('\n'.join(['[[rule]]', *what, f'decision = "{do}"', f'priority = {n}']))
    return '\n\n'.join([HEAD, *rows]) + '\n' if rows else ''


def _mine(agent):
    with contextlib.suppress(Broken, OSError):
        return files.servers_of(agent)
    return []


# ---- comparing with the files here ---------------------------------------------------------------------------------------------------------------
KEYS = {'claude.servers': ('mcpServers',), 'gemini.servers': ('mcpServers',), 'opencode.servers': ('mcp',), 'opencode.commands': ('permission', 'bash'), 'opencode.tools': ('permission',)}
EMPTY = {'codex.rules': '', 'gemini.rules': ''}


class File:
    """One settings file: how it is, how it would be, and what that means in words. held: something waits for a yes (less, below). broken: it cannot be read."""
    held = broken = False

    def __init__(self, path):
        self.path, self.lines, self.left, self.owned = path, [], [], {}
        self.raw, self.had = files.raw(path)
        self.new = self.raw

    @property
    def changes(self):
        return self.new != self.raw


def _server_line(e):
    if e.get('url') or e.get('httpUrl'):
        name = e.get('bearer_token_env_var') or (re.search(r'[A-Z_][A-Z0-9_]*\b(?=}?$)', str(files._dict(e.get('headers')).get('Authorization'))) or [''])[0]
        return (e.get('url') or e.get('httpUrl')) + (f', which is sent the value of your variable {name}' if name else '')
    words = e['command'] if isinstance(e['command'], list) else [e['command'], *e.get('args', [])]
    return line_of(words) + (', switched off' if e.get('enabled') is False else '') + (', without ' + ', '.join(e.get('disabled_tools') or e['excludeTools']) if e.get('disabled_tools') or e.get('excludeTools') else '')


def _entries(f, part, have, owned, want, say):
    """Names: what to put, what to take out, and what is ours afterwards. have: what stands in the file."""
    put, gone, ours = {}, [], {}
    for name, was in owned.items():
        if name in want:
            continue
        if name not in have:
            continue
        if have[name] == was:
            gone.append(name)
            f.lines.append(('-', say(name, was)))
        else:
            f.left.append(f'{say(name, None)} was changed here by hand, so it stays. It is yours now')
    for name, v in want.items():
        if name in have and have[name] == v:
            if name in owned:
                ours[name] = v
        elif name not in have:
            put[name] = ours[name] = v
            f.lines.append(('+', say(name, v)))
        elif name in owned and have[name] == owned[name]:
            put[name] = ours[name] = v
            f.lines.append(('+', say(name, v) + ' (instead of: ' + say(name, owned[name], True) + ')'))
        else:
            hard = part == 'codex.servers' and (v.get('disabled_tools') or v.get('enabled') is False)   # there a never stands in the entry itself
            f.left.append(('NOT KEPT: "never" for ' + (', '.join(v['disabled_tools']) if v.get('disabled_tools') else 'every tool') + f' of {name}. ' if hard else '')
                          + f'{say(name, None)}: {"it was changed here by hand" if name in owned else "you have one of your own by that name"}, so it stays as it is')
            if name in owned:
                ours[name] = owned[name]
    return put, gone, ours


def _covers(pattern, text):
    """Whether a pattern of OpenCode's is for a command or a tool. A " *" at its end is also for the bare command."""
    p = re.escape(pattern).replace(r'\*', '.*').replace(r'\?', '.')
    return re.fullmatch(p[:-4] + '(?: .*)?' if pattern.endswith(' *') else p, text, re.S) is not None


def _undone_by(have, name):
    """An entry behind this "deny" that lets through what it is for: in OpenCode the last one that fits counts."""
    order = list(have)
    return next((p for p in order[order.index(name) + 1:] if have[p] in ('allow', 'ask') and (_covers(p, name) or _covers(name, p))), None)


def _less(f, part, have, owned, want):
    """What of `want` may come without a yes (tools apply --tighten-only on): no server and no allow that is not in the file now, also one that the person took
    out or that is for an agent which was not here when the yes was given."""
    if part in EMPTY:
        cut = '\n\n' if part == 'gemini.rules' else '\n'
        was, rows = have.rstrip('\n').split(cut), want.rstrip('\n').split(cut)
        kept = [r for r in rows if r in was or 'decision = "allow"' not in r and 'decision="allow"' not in r]
        f.held = f.held or kept != rows
        return cut.join(kept) + '\n' if [r for r in kept if r and r != HEAD] else ''
    if part == 'claude.rules':
        kept = dict(want, allow=[x for x in want.get('allow', []) if x in have])
    elif part.endswith('.servers'):
        kept = {n: v for n, v in want.items() if n in have}
    else:
        last = lambda n: next((v for p, v in reversed(have.items()) if isinstance(v, str) and _covers(p, n)), None)
        kept = {n: v for n, v in want.items() if n in have or v == 'deny' or v == 'ask' and last(n) != 'deny'}
    f.held = f.held or kept != want
    return kept


def compare(hub, path, parts, less=False):
    """A File for the parts {part: (ours now, ours then)} that lie in it."""
    f = File(path)
    for part, (owned, want) in parts.items():
        if part in EMPTY:
            text = files.text_of(f.raw)
            want = _less(f, part, text, owned, want) if less else want
            if want == owned and text == want:
                f.owned[part] = want
                continue
            if f.had and text != owned:
                f.owned[part] = '' if not owned else owned
                if want != text:
                    f.left.append('this file was changed here by hand, so it stays as it is' if owned else 'there is a file of that name that AI Hub did not write, so it stays as it is')
                continue
            f.new, f.owned[part] = want.encode('utf-8'), want
            rows = lambda t: [x for x in re.split(r'\n\n' if part == 'gemini.rules' else r'\n', t.strip()) if x and x != HEAD]
            now, then = rows(owned if f.had else ''), rows(want)
            one = lambda x: ' '.join(x.replace('[[rule]]', '').split('\n')).strip()
            f.lines += [('-', one(x)) for x in now if x not in then] + [('+', one(x)) for x in then if x not in now]
            continue
        text = files.text_of(f.new)
        if part == 'codex.servers':
            have = files._dict(files._data_of(text, 'toml').get('mcp_servers'))
            want = _less(f, part, have, owned, want) if less else want
            put, gone, ours = _entries(f, part, have, owned, want, lambda n, e, short=False: _server_line(e) if short else f'server {n}' + (f': {_server_line(e)}' if e else ''))
            if put or gone:
                f.new = files.change_toml(text, put, {n: owned[n] for n in [*gone, *(n for n in put if n in owned and n in have)]}).encode('utf-8')
            f.owned[part] = ours
            continue
        data = files._data_of(text, 'json')
        if part == 'claude.rules':
            _claude_rules(f, data, owned, _less(f, part, files._words(files._dict(data.get('permissions')).get('allow')), owned, want) if less else want)
            continue
        have, way = data, []
        for k in KEYS[part]:
            if isinstance(have, dict):
                have, way = have.get(k, {}), [*way, k]
        if not isinstance(have, dict):   # OpenCode: one word for everything
            f.owned[part] = {}
            hard = [n for n, v in want.items() if v == 'deny']
            if want:
                f.left.append(('NOT KEPT: ' if hard else '') + f'"{".".join(way)}" is one word there ({json.dumps(have)}), so ' + ('never does not hold for: ' + ', '.join(n for n in hard if not n.endswith(' *')) if hard else 'the rules are not written') + '. Write it as {"*": ' + json.dumps(have) + '} and they are')
            continue
        want = _less(f, part, have, owned, want) if less else want
        if part.endswith('.servers'):
            say = lambda n, e, short=False: _server_line(e) if short else f'server {n}' + (f': {_server_line(e)}' if e else '')
        else:
            say = lambda n, v, short=False: str(v) if short else (f'{v} ' if v else 'the rule for ') + (n if part == 'opencode.tools' else f'"{n}"')
        put, gone, ours = _entries(f, part, have, owned, want, say)
        for n in () if part.endswith('.servers') else [n for n, v in want.items() if v == 'deny' and have.get(n) == v]:
            by = _undone_by(have, n)
            if by and n in owned:
                put[n] = 'deny'
                f.lines.append(('+', say(n, 'deny') + f' again, at the end: "{by}" stands behind it and undoes it'))
            elif by:
                f.left.append(f'NOT KEPT: "never" for "{n}". You have it there, but "{by}" stands behind it and undoes it. Put yours at the end')
        if put or gone:
            front = {k: v for k, v in put.items() if v in ('allow', 'ask')} if not part.endswith('.servers') else {}   # before the person's own, which count first; never comes last, where it holds
            gone += [] if part.endswith('.servers') else [k for k in put if k in have]   # another word may need another place
            text = files.change_json(text, KEYS[part], {}, gone) if gone else text
            text = files.change_json(text, KEYS[part], front, first=True) if front else text
            text = files.change_json(text, KEYS[part], {k: v for k, v in put.items() if k not in front})
            f.new = text.encode('utf-8')
        f.owned[part] = ours
    return f


def _claude_rules(f, data, owned, want):
    text, ours = files.text_of(f.new), {}
    for key, do in (('deny', 'never'), ('ask', 'ask'), ('allow', 'allow')):
        have = files._dict(data.get('permissions')).get(key, [])
        if not isinstance(have, list):
            raise Broken(f'"permissions.{key}" in it is something else than expected')
        gone = [x for x in owned.get(key, []) if x not in want.get(key, []) and x in have]
        put = [x for x in want.get(key, []) if x not in have]
        ours[key] = put + [x for x in want.get(key, []) if x in have and x in owned.get(key, [])]
        f.lines += [('-', f'{do} {x}') for x in gone] + [('+', f'{do} {x}') for x in put]
        if put or gone:
            text = files.change_json(text, ('permissions', key), put, gone)
    f.new, f.owned['claude.rules'] = text.encode('utf-8'), ours


def look(hub, owned, lst=None, then=None, agents=None, at=None, less=False):
    """[File] for this computer, and the notes. lst: the list to have; or then: the entries themselves, for a way back. at: {part: the file ours were written
    into}: a variable such as CODEX_HOME may be set in the terminal of the yes and not for the receiver. less: only what may come without a yes."""
    places, notes, whole, out = {**files.places(), **{p: Path(x) for p, x in (at or {}).items() if owned.get(p) and os.path.isfile(x)}}, [], {}, []
    for agent in agents if agents is not None else sorted({*files.here(), *(p.split('.')[0] for p, v in owned.items() if v)}, key=AGENTS.index):
        if then is not None:
            want = {p: then.get(p) or (EMPTY[p] if p in EMPTY else {}) for p in places if p.startswith(agent + '.')}
        else:
            want, said = wants(hub, agent, lst)
            notes += said
        for part, v in want.items():
            whole.setdefault(places[part], {})[part] = (owned.get(part) or (EMPTY[part] if part in EMPTY else {}), v)
    for path, parts in whole.items():
        try:
            out.append(compare(hub, path, parts, less))
        except (Broken, OSError) as e:
            f = File.__new__(File)
            f.path, f.raw, f.new, f.had, f.lines, f.owned, f.broken = path, b'', b'', True, [], {p: o for p, (o, _) in parts.items()}, True
            why = str(e) if isinstance(e, Broken) else (os.strerror(e.errno).lower() if e.errno else 'it cannot be read')
            f.left = [f'this file is left as it is, because {why}'] if any(w or o for o, w in parts.values()) else []
            hard = any(isinstance(w, dict) and (w.get('deny') or 'deny' in w.values() or p == 'codex.servers' and any(e.get('disabled_tools') or e.get('enabled') is False for e in w.values())) or isinstance(w, str) and ('forbidden' in w or '"deny"' in w) for p, (_, w) in parts.items())
            f.left = ['NOT KEPT: the "never" rules in it. ' + x for x in f.left] if hard else f.left
            out.append(f)
    return out, notes


# ---- keeping, writing, bringing back -----------------------------------------------------------------------------------------------------------------
def box(hub):
    return hub.CONFIG.with_name('tools')


def load_state(hub):
    try:
        s = hub.load(box(hub) / 'state.json')
    except FileNotFoundError:
        s = {}
    except (OSError, ValueError) as e:
        raise RuntimeError(f"{box(hub) / 'state.json'} cannot be read ({e}). What AI Hub wrote into the agents' files is remembered there: put it back from a backup, or take the entries out by hand and delete it") from e
    s = s if isinstance(s, dict) else {}
    return {'owned': {}, 'list': dict(servers=[], rules=[]), 'digest': '', 'version': 0, 'history': [], 'paths': {}, **s}


def save_state(hub, s):
    folder = box(hub)
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not (folder / '.gitignore').exists():   # also where the client's folder lies in an enrolled project: it holds copies of the agents' settings
        (folder / '.gitignore').write_text('*\n', encoding='utf-8')
    hub.save(folder / 'state.json', s)


@contextlib.contextmanager
def alone(hub):
    """One at a time on this computer."""
    save_state(hub, load_state(hub)) if not box(hub).is_dir() else None
    fd = os.open(box(hub) / 'lock', os.O_RDWR | os.O_CREAT, 0o600)
    try:
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise RuntimeError('Another aihub.py tools is at work on this computer. Try again in a moment') from None
        yield
    finally:
        os.close(fd)   # which lets it go


def _sha(data):
    return hashlib.sha256(data).hexdigest()


@contextlib.contextmanager
def _claude_waits(path):
    """Claude Code writes .claude.json while it runs, under a lock of its own (a folder beside it): taken here too, so that neither writes over the other."""
    lock = Path(str(path) + '.lock')
    mine = False
    if path.name == '.claude.json':
        for _ in range(50):
            try:
                lock.mkdir()
                mine = True
                break
            except FileExistsError:
                with contextlib.suppress(OSError):
                    if time.time() - lock.stat().st_mtime > 15:   # left by a program that is gone
                        lock.rmdir()
                        continue
                time.sleep(0.1)
            except OSError:
                break
    try:
        yield
    finally:
        if mine:
            with contextlib.suppress(OSError):
                lock.rmdir()


def write(path, data, expect=None):
    """Put bytes in a file, whole or not at all, with its rights as they were; behind a link, in the file it leads to. data None: take it away. expect: the
    bytes it must still have."""
    real = Path(os.path.realpath(path))
    if data is not None:
        real.parent.mkdir(parents=True, exist_ok=True)
    with _claude_waits(real):
        now, had = files.raw(real)
        if expect is not None and now != expect:
            raise Changed(str(path))
        if data is None:
            with contextlib.suppress(FileNotFoundError):
                real.unlink()
            return
        tmp = real.with_name(f'{real.name}.aihub-{os.getpid()}.tmp')
        try:
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, 'wb') as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            if had:
                os.chmod(tmp, os.stat(real).st_mode & 0o7777)
            for wait in (0, 0.2, 0.5, 1, 2):   # Windows: a program may have it open for a moment
                time.sleep(wait)
                try:
                    os.replace(tmp, real)
                    break
                except PermissionError:
                    if os.name != 'nt' or wait == 2:
                        raise
        finally:
            with contextlib.suppress(OSError):
                tmp.unlink()


def _recover(hub, s):
    """An apply that was cut off half way (a power cut) is taken back."""
    going = s.pop('going', None)
    if not going:
        return s
    back = 0
    for f in going['files']:
        with contextlib.suppress(OSError, Broken):
            if _sha(files.raw(Path(f['path']))[0]) == f['after']:
                write(Path(f['path']), (box(hub) / 'before' / going['id'] / f['copy']).read_bytes() if f['had'] else None)
                back += 1
    save_state(hub, s)
    if back:
        print('The last change was cut off half way, so it was taken back first.')
    return s


def commit(hub, s, changed, after, keep=True, auto=False):
    """Write the files: copies of them as they were first, then each one, and all back when one fails. after: what the state says then. auto: nobody said yes
    to this one (tighten)."""
    changed = [f for f in changed if f.changes]
    item = dict(id=time.strftime('%Y%m%d-%H%M%S-') + os.urandom(3).hex(), at=time.time(), owned=s['owned'], list=s['list'], digest=s['digest'], version=s['version'], paths=s['paths'], auto=auto, files=[])
    folder = box(hub) / 'before' / item['id']
    folder.mkdir(mode=0o700, parents=True)
    for i, f in enumerate(changed):
        (folder / str(i)).touch(mode=0o600)
        (folder / str(i)).write_bytes(f.raw)
        item['files'].append(dict(path=str(f.path), had=f.had, copy=str(i), after=_sha(f.new)))
    save_state(hub, {**s, 'going': item})
    done = []
    try:
        for f in changed:
            write(f.path, f.new if f.new or f.had and not str(f.path).endswith(('ai-hub.rules', 'ai-hub.toml')) else None, f.raw)
            done.append(f)
    except (OSError, Changed, Broken) as e:
        for f in done:
            with contextlib.suppress(OSError, Changed, Broken):
                write(f.path, f.raw if f.had else None, f.new)
        save_state(hub, s)
        shutil.rmtree(folder, ignore_errors=True)
        if isinstance(e, Changed):
            raise
        raise RuntimeError(f'Nothing was changed: {shown(e)}') from e
    history = [item] + s['history'] if keep else list(s['history'])
    while len(history) > KEPT:   # what came by itself goes first: a hub that makes many versions does not push out how it was before a yes
        history.pop(max([i for i, h in enumerate(history) if h.get('auto')], default=len(history) - 1))
    save_state(hub, {**s, **after, 'history': history})
    for old in (box(hub) / 'before').iterdir():
        if old.name not in {h['id'] for h in history}:
            shutil.rmtree(old, ignore_errors=True)


def _owned_after(s, looked):
    """{owned, paths} for the state."""
    out, paths = dict(s['owned']), dict(s['paths'])
    for f in looked:
        out.update(f.owned)
        paths.update({p: str(f.path) for p in f.owned})
    return dict(owned={k: v for k, v in out.items() if v}, paths={k: v for k, v in paths.items() if out.get(k)})


def in_force(s):
    """The servers of the list that stand in an agent's file here as they were said yes to. Only these are ever started or given a key by this program: the list
    may name others, for an agent that is not here or behind an entry of the person's own, and those were not shown."""
    out = []
    for srv in s['list']['servers']:
        for part, entries in s['owned'].items():
            e = entries.get(srv['name']) if part.endswith('.servers') else None
            if not e or e.get('enabled') is False:
                continue
            if srv.get('url'):
                same = srv['url'] in (e.get('url'), e.get('httpUrl')) and (not srv.get('token') or srv['token'] in json.dumps(e))
            else:
                have = e['command'] if isinstance(e.get('command'), list) else [e.get('command'), *(e.get('args') or [])]
                want = [*(['--keys', ','.join(srv['keys']), '--server', srv['name'], '--'] if srv.get('keys') else []), *(_home(w) for w in (srv['command'], *srv['args']))]
                same = have[-len(want):] == want
            if same:
                out.append(srv)
                break
    return out


# ---- the hub ----------------------------------------------------------------------------------------------------------------------------------------
def fetch(hub):
    """(the list for this computer, its digest, its version). Raises RuntimeError with a sentence when there is none to have."""
    try:
        got = hub.api('tool_list_get', _retries=False, _timeout=30)
    except RuntimeError as e:
        raise RuntimeError(OLD_HUB) if 'Unknown operation' in str(e) else e
    if not isinstance(got, dict) or got.get('not_yours'):
        raise RuntimeError("The hub keeps this list for the computers of its owner's own account, and this one belongs to somebody else")
    return checked(got), str(got.get('digest') or '')[:64], got.get('version') if isinstance(got.get('version'), int) else 0


def settings(hub, change=None):
    """agent.json "tools": {"report", "tighten", "weekly"}, all off until somebody types otherwise here."""
    conf = hub.agent_config()
    have = conf.get('tools') if isinstance(conf.get('tools'), dict) else {}
    if change is not None:
        have = {k: True for k, v in {**have, **change}.items() if v is True}
        conf.pop('tools', None)
        if have:
            conf['tools'] = have
        hub.save(hub.AGENT_CONFIG, conf)
    return {k: have.get(k) is True for k in ('report', 'tighten', 'weekly')}


SECRET_FLAG = re.compile(r'(?i:key|token|secret|pass|pwd|auth|credential|bearer|header|cookie|connection|connstr|(?:^|[-_])(?:pat|pw|pin|sig|dsn)$)|^-H$')
# Where people put a password into a command without calling it one. Each ends with the first letter of what may be one.
_NOT_YET = r'(?!\(left out)\S'
SPOKEN = re.compile(r'(?i:(?:^|\s)--?(?:[a-z0-9]+-)*(?:pass(?:word|wd|phrase)?|pwd|pw|pat|pin|sig|dsn)[ =]|[?;&\s](?:pwd|pass|pw|sig)\s*=\s*|\bsshpass\b.*?\s-p\s*|\b(?:mysql|mariadb)\w*\b.*?\s-p|\bredis-cli\b.*?\s-a\s*)' + _NOT_YET
                    + r'|(?:^|\s)(?:-u|--user)[ =]?[^\s:]+:(?!\*)' + _NOT_YET + r'|(?:^|[\s;("\'])[A-Z][A-Z0-9_]*=["\']?' + _NOT_YET)


def _random(word):
    """Whether a word looks like a key nobody named: long, without a word's shape."""
    for part in re.split(r'[/\\.,:=@?&\s]+', word):
        if len(part) >= 20 and re.search(r'\d', part) and re.search(r'[A-Za-z]', part) and len(set(part)) >= 10 and not re.fullmatch(r'[a-z]+(?:-[a-z0-9]{1,14})+|(?:[A-Za-z]+[-_]){2,}[A-Za-z0-9]+', part):
            return True
    return False


def told_words(words, values, clean):
    """The words of a command as the hub may read them: whatever may be a secret is left out, before and after cutting."""
    out, flag = [], False
    home = str(Path.home())
    for w in words:
        name, eq, value = w.partition('=')
        if any(v == w or len(v) > 5 and v in w for v in values) or flag and not w.startswith('-') or clean(w) != w or _random(w):
            out.append(name + '=' + LEFT_OUT if eq and re.fullmatch(r'-{0,2}[A-Za-z][A-Za-z0-9_-]{0,60}', name) and not _random(name) else LEFT_OUT)
        elif eq and value and re.fullmatch(r'[A-Z][A-Z0-9_]*', name) or eq and SECRET_FLAG.search(name):
            out.append(name + '=' + LEFT_OUT)
        elif '://' in w:
            out.append(name + '=' + told_address(value, clean) if eq and '://' in value and re.fullmatch(r'-{0,2}[A-Za-z][A-Za-z0-9_-]{0,60}', name) else told_address(w, clean))
        else:
            out.append('~' + w[len(home):].replace('\\', '/') if len(home) > 1 and (w == home or w.startswith(home + os.sep)) else w[:200])
        flag = w.startswith('-') and not eq and bool(SECRET_FLAG.search(w))
    for _ in out:   # what only the words before it give away
        m = SPOKEN.search(' '.join(out))
        if not m:
            break
        at = 0
        for i, w in enumerate(out):
            if m.end() - 1 <= at + len(w):
                out[i] = LEFT_OUT
                break
            at += len(w) + 1
    return [''.join(c for c in w if c.isprintable()) for w in out[:40]]


def told_address(url, clean):
    try:
        u = urllib.parse.urlsplit(url)
        host = '.'.join(LEFT_OUT if _random(p) else p for p in (u.hostname or '').split('.')) + (f':{u.port}' if u.port else '')
    except ValueError:
        return LEFT_OUT
    path = '/'.join(LEFT_OUT if _random(p) or clean(p) != p or len(p) > 60 else p for p in u.path.split('/'))
    return f'{u.scheme}://{host}{path}'[:300] + ('?' + LEFT_OUT if u.query or u.fragment or u.username is not None else '')


def told(hub):
    """All the hub hears: which list holds here, and with report on the names of each agent's servers and rules, never a value."""
    s, conf = load_state(hub), settings(hub)
    from .tool_check import news
    out = dict(report=conf['report'], tighten=conf['tighten'], weekly=conf['weekly'], applied=bool(s['digest']), digest=s['digest'], version=s['version'], agents={}, left=[x[:300] for x in s.get('left', [])][:30],
               changed=news(hub))
    if not conf['report']:
        return out
    clean = hub.client_part('session_excerpt').cleaner(hub, None)
    for agent in files.here():
        got = dict(servers=[], rules=[], more=0, why='')
        try:
            ours = {n for n in s['owned'].get(agent + '.servers') or {}}
            for e in files.servers_of(agent)[:60]:
                words = [] if e.get('url') else told_words([e['command'], *e['args']], e['values'], clean)
                if words and re.search(r'[\\/]', e['command']) and not words[0].startswith('~'):
                    words[0] = re.split(r'[\\/]', e['command'])[-1][:100]
                name = clean(e['name'])[:60]
                got['servers'].append(dict(name=''.join(c for c in name if c.isprintable()), on=e['on'], keys=min(e['keys'], 99), ours=e['name'] in ours, **({'url': told_address(e['url'], clean)} if e.get('url') else {'command': words[0], 'args': words[1:]})))
            rules = files.rules_of(agent)
            got['more'] = max(0, len(rules) - 200)
            for do, text in rules[:200]:
                text = ' '.join(text.split())
                got['rules'].append([do, LEFT_OUT if clean(text) != text or _random(text) or re.search(r'\b[A-Z][A-Z0-9_]*=\S', text) or SPOKEN.search(text) else ''.join(c for c in text if c.isprintable())[:160]])
        except (Broken, OSError) as e:
            got['why'] = 'Its settings cannot be read there' + (': ' + str(e) if isinstance(e, Broken) else '')
        out['agents'][agent] = got
    return out


def report(hub, force=False):
    """Tell the hub, when something changed or once a day. Nothing at all where neither report nor an apply was ever typed."""
    if not hub.CONFIG.exists():
        return None
    conf, mark = settings(hub), hub.CONFIG.with_name('tools-told.json')
    if not conf['report'] and not (box(hub) / 'state.json').exists() and not mark.exists():
        return None
    data = told(hub)
    if not data['report'] and not data['applied']:   # switched off: the hub forgets this computer, once
        if not mark.exists():
            return None
        data = {}
    at = _sha((json.dumps(data, sort_keys=True) + str(hub.load(hub.CONFIG).get('url'))).encode())
    last = {}
    with contextlib.suppress(OSError, ValueError):
        last = hub.load(mark)
    if not force and last.get('told') == at and 0 <= time.time() - (last.get('when') or 0) < REPORT_AGAIN:
        return None
    try:
        hub.api('tool_list_report', _retries=False, _timeout=20, data=data)
    except RuntimeError as e:
        if 'Unknown operation' in str(e):
            return False   # a hub before 1.279.0
        raise
    hub.save(mark, {'told': at, 'when': time.time()}) if data else mark.unlink(missing_ok=True)
    return True


def report_tools(hub):
    """At check-in: what got stricter, where that was switched on here; the weekly look; the hub hears how it stands. Logged, never fatal."""
    try:
        conf = settings(hub)
        if conf['tighten']:
            tighten(hub)
        if conf['weekly']:
            from .tool_check import weekly
            weekly(hub)
        return report(hub)
    except Exception as e:
        if str(e) != OLD_HUB:
            hub.log('Tools and permissions: ' + shown(str(e) or repr(e))[:200])


def tighten(hub):
    """Only less than what was said yes to here, by itself."""
    s = load_state(hub)
    if not s['digest']:
        return False   # nothing was ever said yes to
    new, digest, version = fetch(hub)
    if digest == s['digest']:
        return False
    mix = tighter(s['list'], new)
    if mix == s['list']:
        return False
    with alone(hub):
        for _ in range(3):
            s = _recover(hub, load_state(hub))
            mix = tighter(s['list'], new)
            looked, notes = look(hub, s['owned'], mix, at=s['paths'], less=True)
            after = dict(_owned_after(s, looked), list=mix, left=_left(looked, notes), **(dict(digest=digest, version=version) if mix == new and not any(f.held for f in looked) else dict(digest='-' + _sha(json.dumps(mix, sort_keys=True).encode())[:16])))
            try:
                commit(hub, s, looked, after, keep=any(f.changes for f in looked), auto=True)
            except Changed:
                continue
            hub.log('Tools and permissions: made stricter here, as the hub\'s list now says: ' + '; '.join(shown(t) for f in looked for _, t in f.lines)[:500])
            return True
    return False


# ---- the command -------------------------------------------------------------------------------------------------------------------------------------
def _left(looked, notes):
    return [('NOT KEPT: ' if hard else '') + text for hard, text in notes] + [f'{NAMES[agent_of(f)]}: {x}' for f in looked for x in f.left]


def agent_of(f):
    return next(iter(f.owned)).split('.')[0]


def tell(looked, notes):
    """Print what would change. Returns whether anything would."""
    for f in looked:
        if not f.lines and not f.left:
            continue
        print(f'\n{NAMES[agent_of(f)]}, {shown(f.path)}')
        for sign, text in f.lines:
            print(f'  {sign} {exactly(text)}')
            odd = sorted({c for c in text if ord(c) > 126 and c.isprintable()})
            if odd:
                print('    Not plain letters, and they may look like others: ' + ', '.join(f'{exactly(c)} is U+{ord(c):04X}' for c in odd[:12]) + (f' and {len(odd) - 12} more' if len(odd) > 12 else ''))
            if len(text) > LONG:
                print(f'    That line has {len(text)} characters. Read it to its end.')
        for text in f.left:
            print(f'  ! {shown(text)}')
    for hard, text in sorted(notes, key=lambda n: not n[0]):
        print(('\nNOT KEPT: ' if hard else '\nNote: ') + shown(text))
    return any(f.changes for f in looked)


def _ask(text):
    try:
        return input(text).strip().lower() in ('y', 'yes')
    except EOFError:
        return False


def cmd_show(hub):
    s = load_state(hub)
    lst, digest, version = fetch(hub)
    if not lst['servers'] and not lst['rules'] and not s['owned']:
        print('The list on the hub is empty for this computer. It is filled on the hub: Settings, Tools and permissions.')
        return None
    if not files.here():
        print('None of the agents this works with (Claude Code, Codex, Gemini CLI, OpenCode) has settings on this computer.')
        return None
    looked, notes = look(hub, s['owned'], lst, at=s['paths'])
    print(f'The list on the hub (version {version}) and this computer. + goes in, - goes out, ! stays as it is.')
    if not tell(looked, notes):
        print('\nEverything is as the list says.' if not any(f.left for f in looked) else '\nNothing else differs.')
    return s, lst, digest, version, looked, notes


def _keys_missing(hub, servers):
    from . import secrets_local as sl
    rec = sl.load(hub)
    out = []
    for srv in servers:
        for k in srv.get('keys') or []:
            e = rec['names'].get(k)
            if not (e and sl.allowed(e, FOR + srv['name']) and sl.has(hub, k, e)):
                out.append((srv['name'], k))
    return out


def cmd_apply(hub):
    from . import answers
    answers.by_a_person()
    with alone(hub):
        _recover(hub, load_state(hub))
        got = cmd_show(hub)
        if not got:
            return
        s, lst, digest, version, looked, notes = got
        if any(f.changes for f in looked):
            if any(x[0] == '+' and x[1].startswith('server') for f in looked for x in f.lines):
                print('\nThe servers above run as programs on this computer, with your rights, when an agent starts.')
            if _ask('Write this into the files above? [y/N] ') is False:
                print('Nothing was changed.')
                return
        yes = [(f.path, f.lines) for f in looked]
        for _ in range(5):
            try:
                commit(hub, s, looked, dict(_owned_after(s, looked), list=lst, digest=digest, version=version, left=_left(looked, notes)), keep=any(f.changes for f in looked))
                break
            except Changed:   # a running agent wrote its file meanwhile: again on what it is now, as long as the change is the same
                looked, notes = look(hub, s['owned'], lst, at=s['paths'])
                if [(f.path, f.lines) for f in looked] != yes:
                    raise RuntimeError('A settings file changed while you were reading, and the change would be another one now. Nothing was changed: run aihub.py tools apply again') from None
        else:
            raise RuntimeError('An agent keeps writing its settings file. Nothing was changed: close it and run aihub.py tools apply again')
    print('Done. Agents that are open take it up when they start again. Back to how it was: aihub.py tools undo' if any(f.changes for f in looked) else 'Nothing had to be written. This version of the list counts here now.')
    servers = in_force(load_state(hub))
    _ask_keys(hub, servers)
    for srv in servers:
        if srv.get('token'):
            print(f"{srv['name']}: the agents read its key from the variable {srv['token']} of the terminal or session they are started in.")
    report(hub, True)


def _ask_keys(hub, servers):
    from . import secrets_cli, secrets_local as sl
    for server, name in _keys_missing(hub, servers):
        entry = sl.load(hub)['names'].get(name)
        if entry and sl.has(hub, name, entry):
            if _ask(f'{shown(server)} asks for {name}, which this computer has for something else. May it have it? [y/N] '):
                sl.set_secret(hub, name, sl.value_of(hub, name, entry), entry['source'], entry.get('ref') or '', [FOR + server])
            continue
        print(f'{shown(server)} needs {name}. Its value stays on this computer. Press Enter to leave it for later: aihub.py secrets set {name} --project {FOR}{server}')
        with contextlib.suppress(sl.SecretError):
            sl.set_secret(hub, name, secrets_cli._read_value(name), projects=[FOR + server])
            print(f'Kept {name}.')


def cmd_undo(hub):
    from . import answers
    answers.by_a_person()
    with alone(hub):
        s = _recover(hub, load_state(hub))
        if not s['history']:
            print('There is nothing to undo here.')
            return
        item, folder = s['history'][0], box(hub) / 'before' / s['history'][0]['id']
        whole, partly = [], []
        for f in item['files']:
            now, had = files.raw(Path(f['path']))
            (whole if _sha(now) == f['after'] else partly).append((f, now, had))
        for f, _, _ in whole:
            print(f"{shown(f['path'])}: back to the byte as it was" if f['had'] else f"{shown(f['path'])}: goes away again")
        some = lambda these: [f for f in look(hub, s['owned'], then=item['owned'], at={**s['paths'], **item.get('paths', {})})[0] if str(f.path) in these]
        again = {x[0]['path'] for x in partly}
        if partly:
            looked = some(again)
            print('Changed since, so only what AI Hub wrote is taken back there:')
            tell(looked, [])
        if not _ask('Do this? [y/N] '):
            print('Nothing was changed.')
            return
        for f, now, _ in whole:
            try:
                write(Path(f['path']), (folder / f['copy']).read_bytes() if f['had'] else None, now)
            except Changed:   # an agent wrote it while you read: then only ours goes out of it
                print(f"{shown(f['path'])} changed just now, so only what AI Hub wrote is taken back there.")
                again.add(f['path'])
        broken = []
        for _ in range(5):
            looked, again = some(again) if again else [], set()
            broken += [f.path for f in looked if f.broken]
            for f in looked:
                try:
                    if f.changes:
                        write(f.path, f.new or None, f.raw)
                except Changed:
                    again.add(str(f.path))
            if not again:
                break
        else:
            raise RuntimeError('An agent keeps writing its settings file, so not everything was taken back: close it and run aihub.py tools undo again')
        if broken:
            raise RuntimeError(f'Not everything was taken back: {shown(broken[0])} cannot be read. Put it right and run aihub.py tools undo again')
        save_state(hub, {**{k: v for k, v in s.items() if k != 'left'}, **{k: item[k] for k in ('owned', 'list', 'digest', 'version')}, 'paths': item.get('paths', {}), 'history': s['history'][1:]})
        shutil.rmtree(folder, ignore_errors=True)
    print('Done. Agents that are open take it up when they start again.')
    if item.get('auto') and settings(hub)['tighten']:
        print('That had come by itself, and it will again within about ten minutes. To stop that: aihub.py tools apply --tighten-only off')
    report(hub, True)


def cmd_off(hub):
    settings(hub, dict(report=False, tighten=False, weekly=False))
    s = load_state(hub)
    if s['digest'] or s['history']:
        save_state(hub, {**s, 'digest': '', 'version': 0})
    print("Off: this computer takes no list from the hub and tells it nothing of its agents' settings." + (' What was written before stays; aihub.py tools undo takes it back.' if s['owned'] else ''))
    with contextlib.suppress(RuntimeError):   # else at the next check-in
        report(hub, True)


def cmd_switch(hub, what, on):
    if on:
        from . import answers
        answers.by_a_person()
    settings(hub, {what: on})
    print({('report', True): "On. The hub hears the names of the tool servers and rules of this computer's agents, and how each server starts. Values of keys, and words that look like a secret, are left out.",
           ('report', False): 'Off. The hub forgets what this computer said, but for which version of the list holds here.',
           ('tighten', True): 'On. A server that leaves the list goes here by itself, and stricter rules come by themselves, within about ten minutes. New servers and looser rules still wait for: aihub.py tools apply',
           ('tighten', False): 'Off. Every change of the list waits for: aihub.py tools apply',
           ('weekly', True): 'On. Once a week this computer starts the servers of the list, asks each for its tools and stops it again. A change is shown here and on the hub.',
           ('weekly', False): 'Off.'}[(what, on)])
    if what == 'tighten' and on and not load_state(hub)['digest']:
        print('Nothing of the list was applied here yet, so there is nothing to make stricter. Start with: aihub.py tools apply')
    with contextlib.suppress(RuntimeError):
        report(hub, True)


def cmd_run(hub, argv):
    """`tools run --keys NAMES --server NAME -- command...`: how an agent starts a server that needs keys. Nothing is printed here but on the error line: the agent reads the rest."""
    from . import secrets_local as sl
    server = argv[3] if len(argv) > 5 and (argv[0], argv[2], argv[4]) == ('--keys', '--server', '--') else ''
    words = argv[5:]
    s = next((x for x in in_force(load_state(hub)) if x['name'] == server and x.get('keys')), None)
    if not s or argv[1] != ','.join(s['keys']) or [_home(w) for w in (s['command'], *s['args'])] != words:
        raise RuntimeError('This is not a command that was said yes to on this computer (aihub.py tools apply), so it gets no keys and does not run')
    rec, add = sl.load(hub), {}
    for name in s['keys']:
        e = rec['names'].get(name)
        value = sl.value_of(hub, name, e) if e and sl.allowed(e, FOR + server) else None
        if not value:
            raise RuntimeError(f'{server} needs {name}: aihub.py secrets set {name} --project {FOR}{server}')
        add[sl.check_name(name)] = value
    words = _windows(words)
    if os.name == 'nt':
        sys.exit(subprocess.call(words, env={**os.environ, **add}))
    os.execvpe(words[0], words, {**os.environ, **add})


def main(hub, argv):
    if argv[:1] == ['run']:
        return cmd_run(hub, list(argv[1:]))
    p = argparse.ArgumentParser(prog='aihub.py tools', description="The hub's list of tool servers and permissions, and the agents on this computer. Nothing is written without your yes here.",
                                epilog='tools: what would change. tools apply: write it, after a question. tools undo: back to how it was. tools report on: let the hub compare your computers. '
                                       'tools check: whether the tools of a server changed. tools off: no more of this here.')
    p.add_argument('what', nargs='?', default='show', choices=['show', 'apply', 'undo', 'off', 'report', 'check'])
    p.add_argument('on', nargs='?', choices=['on', 'off'], help='with report')
    p.add_argument('--tighten-only', choices=['on', 'off'], help='with apply: let removals and stricter rules come by themselves here, and nothing else')
    p.add_argument('--weekly', choices=['on', 'off'], help='with check: look once a week')
    p.add_argument('--ok', action='store_true', help='with check: the tools as they are now are fine')
    p.add_argument('--quiet', action='store_true', help=argparse.SUPPRESS)
    a = p.parse_args(argv)
    if (a.on is not None) != (a.what == 'report') or a.tighten_only and a.what != 'apply' or (a.weekly or a.ok or a.quiet) and a.what != 'check':
        p.error('say apply, undo, off, report on, report off or check')
    if a.what == 'show':
        if cmd_show(hub):
            print('\nTo write it: aihub.py tools apply')
    elif a.what == 'report':
        cmd_switch(hub, 'report', a.on == 'on')
    elif a.what == 'apply' and a.tighten_only:
        cmd_switch(hub, 'tighten', a.tighten_only == 'on')
    elif a.what == 'check' and a.weekly:
        cmd_switch(hub, 'weekly', a.weekly == 'on')
    elif a.what == 'check':
        from .tool_check import cmd_check
        return cmd_check(hub, a.ok, a.quiet)
    else:
        {'apply': cmd_apply, 'undo': cmd_undo, 'off': cmd_off}[a.what](hub)
