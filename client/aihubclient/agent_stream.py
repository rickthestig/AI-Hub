"""What Claude Code does, line by line, while it runs without a person (client aihub-1.102.0; docs/agent-board.md, Watch and steer).

`claude -p` prints its answer once, at the end, so the live view of a task (task_live.py) stayed empty for the whole run. With --output-format stream-json
--verbose the same run prints one JSON event a line. This reads them:
- line(raw) gives what a person watching sees: what it says, and one short line for each tool it uses ("Runs: python3 -m unittest", "Reads words.py",
  "Changes words.py"). Never what a file or a tool said. The task's secrets are taken out of the whole text before a line is cut from it.
- text() gives what the same run would have printed without this: its final result, and nothing else. Whatever reads the output of a run (its answer, a usage
  limit, a refused option, a lost conversation) reads that. A run that was stopped before it had a result gives the last thing it said.
A line that is no event is passed on as it is, so an agent that prints plain text after all works as before.

start() decides whether this computer's Claude Code can: its own --help says so, asked once for each version of it. The command is only ever the one that is built
in: a command of the person's own in switch.json is left as it is."""
import contextlib
import json
import re

from . import effort

FLAGS = ('--output-format', 'stream-json', '--verbose')
LINE, TOOL = 1000, 180      # characters of one line of what it says, of one line about a tool
REFUSED = re.compile(r'output-format|stream-json|(?:unknown|unrecogni[sz]ed) option.{0,20}--verbose', re.I)
METERS = ('five_hour', 'seven_day')
DOES = {'Read': 'Reads', 'Write': 'Writes', 'Edit': 'Changes', 'MultiEdit': 'Changes', 'NotebookEdit': 'Changes', 'NotebookRead': 'Reads', 'LS': 'Lists'}
QUIET = {'TodoWrite', 'TodoRead', 'ToolSearch', 'BashOutput', 'TaskOutput', 'TaskUpdate', 'TaskCreate', 'TaskList', 'TaskGet', 'ExitPlanMode', 'EnterPlanMode'}


def _cut(text, most):
    """At a space, so that no half of a word is left: half a secret is no longer what anybody looks for."""
    if len(text) <= most:
        return text
    head = text[:most].rsplit(None, 1)
    return (head[0] if len(head) == 2 else '' if text.isascii() else text[:most]).rstrip() + '...'   # other scripts write no spaces


class ClaudeReader:
    """One run's output. scrub: takes the task's secrets out of a text."""

    def __init__(self, scrub=None):
        self.scrub = scrub or (lambda text: text)
        self.events, self.result, self.said, self.shown, self.cwd = 0, None, '', '', ''
        self.plain, self.broken, self.meters = [], [], {}

    def line(self, raw):
        """What the live view shows for this line of output ('' for nothing)."""
        text = raw.strip()
        if text.startswith('{'):
            try:
                event = json.loads(text)
            except ValueError:
                event = None
            if isinstance(event, dict) and isinstance(event.get('type'), str):
                self.events += 1
                try:
                    return self._event(event)
                except Exception:   # an event of another shape than known: the run goes on, this line is not shown
                    return ''
            if event is None and (self.events or text.startswith('{"type"')):   # an event that was cut off may hold what a tool said
                self.broken = (self.broken + [raw])[-3:]
                return ''
        self.plain.append(raw)
        return raw

    def _event(self, e):
        kind = e['type']
        if kind == 'result':
            got = e.get('result')
            if not isinstance(got, str):
                errors = [str(x) for x in e.get('errors') or [] if x]
                got = '\n'.join(errors) or ('' if e.get('subtype') == 'success' else 'Error: ' + str(e.get('subtype') or 'no result').replace('_', ' '))
            self.result = got
            return self._words(got) if got.strip() and got.strip() != self.shown else ''
        if kind == 'assistant':
            return self._assistant(e)
        if kind == 'rate_limit_event':
            self._limits(e.get('rate_limit_info'))
        if kind == 'system':
            if e.get('subtype') == 'init' and isinstance(e.get('cwd'), str):
                self.cwd = e['cwd']
            if e.get('subtype') == 'api_retry':
                status = e.get('error_status')
                return 'Waits for its service and tries again' + (f' ({status})' if type(status) is int else '') + '\n'
        return ''

    def _assistant(self, e):
        helper, out, content = bool(e.get('parent_tool_use_id')), [], (e.get('message') or {}).get('content')
        for block in [dict(type='text', text=content)] if isinstance(content, str) else content or []:
            if not isinstance(block, dict):
                continue
            if block.get('type') == 'text' and not helper and str(block.get('text') or '').strip():
                self.said = str(block['text'])
                out.append(self._words(self.said))
            elif block.get('type') == 'tool_use':
                done = self._tool(str(block.get('name') or ''), block.get('input') if isinstance(block.get('input'), dict) else {})
                if done:
                    out.append(('Helper: ' if helper else '') + done + '\n')
        return ''.join(out)

    def _words(self, text):
        self.shown = text.strip()
        return '\n'.join(_cut(x, LINE) for x in self.scrub(self.shown).split('\n')) + '\n'

    def _tool(self, name, given):
        """One line for a tool it uses, from its input alone. What it writes into a file is in there too: that is never shown."""
        from .circles import _short
        one = lambda *keys: next((given[k] for k in keys if isinstance(given.get(k), str) and given[k].strip()), '')
        if name in QUIET:
            return ''
        if name in ('Bash', 'PowerShell'):
            before, about = 'Runs: ', _short(self.scrub(one('command')), 100_000)
        elif name in DOES:
            before, about = DOES[name] + ' ', self._path(one('file_path', 'notebook_path', 'path')) or 'a file'
        elif name in ('Grep', 'Glob'):
            before, about = 'Searches for ', one('pattern')
        elif name == 'WebSearch':
            before, about = 'Searches the web for ', one('query')
        elif name == 'WebFetch':
            before, about = 'Opens ', re.split(r'[?#]', one('url'), maxsplit=1)[0]   # what follows can hold a key
        elif name in ('Task', 'Agent'):
            before, about = 'Starts a helper: ', one('description') or 'no name'
        else:
            m = re.fullmatch(r'mcp__(.+?)__(.+)', name)
            before, about = 'Uses ', f'{m.group(2)} ({m.group(1)})' if m else name
        about = ' '.join(self.scrub(about).split())
        return before + _cut(about, TOOL) if about else ''

    def _path(self, path):
        base = self.cwd.replace('\\', '/').rstrip('/') + '/'
        there = path.replace('\\', '/')
        return there[len(base):] if len(base) > 1 and there.startswith(base) else path

    def _limits(self, info):
        """What its service says of the plan's meters: the part that is used (0 to 1) and when it starts again, in seconds since 1970."""
        if not isinstance(info, dict):
            return
        rows = [(info.get('rateLimitType'), info)] + [(k, v) for x in info.values() if isinstance(x, dict) for k, v in x.items()]
        for kind, row in rows:
            if kind not in METERS or not isinstance(row, dict):
                continue
            used, resets = row.get('utilization'), row.get('resetsAt')
            if type(used) in (int, float) and used >= 0 and type(resets) in (int, float) and 1e9 < resets < 1e11:
                self.meters[kind] = {'left': 100 * max(0.0, 1 - used), 'resets_at': float(resets)}

    def text(self, stopped=False):
        """The run's output as it would have been without this. stopped: a person, the price or the time ended it, so what it said last stands for the answer."""
        plain = ''.join(self.plain)
        if self.result is not None:
            return plain + self.result + ('' if self.result.endswith('\n') else '\n')
        if stopped and self.said:
            return plain + self.said.rstrip('\n') + '\n'
        return plain if plain.strip() or self.events else ''.join(self.broken)[-4000:]


class Stream:
    """The option for one agent here, and the readers of its runs."""

    def __init__(self, hub=None, key='', sig=''):
        self.hub, self.key, self.sig, self.reader = hub, key, sig, None

    def dress(self, argv):
        """The command with the option, right behind the program: what comes after a "--" or a prompt is left alone."""
        return argv[:1] + list(FLAGS) + argv[1:] if argv else argv

    def new(self, live):
        from .task_save import _scrub
        self.reader = ClaudeReader(lambda text: _scrub(live.hub, text, live.values))
        return self.reader

    def refused(self, code, err):
        """Whether the run ended because this version does not take the option after all: then it did nothing yet, and runs once more without it."""
        if not isinstance(code, int) or code == 0 or not self.reader or self.reader.events or not REFUSED.search((err or '')[-2000:]):
            return False
        if self.key:
            effort._keep(self.hub, self.key, self.sig, stream=False)
        return True

    def report(self, ms):
        """Tell the hub what is left of the plan, when its service said so during the run (hub 1.61.0's usage_left_report)."""
        if self.reader and self.reader.meters:
            with contextlib.suppress(Exception):
                ms.report_usage_left(dict(self.reader.meters), agent='claude', file='usage-left-runs.json')


def start(hub, ms, agent, spec):
    """A Stream when this computer's Claude Code can print its events, else None. Never in the way."""
    with contextlib.suppress(Exception):
        built_in = ms.AGENTS['claude']['headless']
        path = ms.agent_bin(spec) if agent == 'claude' and spec.get('headless') == built_in else None
        sig = effort._sig(path) if path else ''
        if not sig:
            return None
        key = 'stream:' + str(path)
        known = effort._known(hub, key, sig)
        if 'stream' not in known:
            text = effort._ask(path, ('--help',), 15)
            if not text or not text.strip():
                return None   # no answer now: asked again the next time
            known = {'stream': 'stream-json' in text and '--verbose' in text and '--output-format' in text}
            effort._keep(hub, key, sig, **known)
        if known['stream'] is True:
            return Stream(hub, key, sig)
    return None


def codex_left(folder, env, since):
    """The meters Codex wrote into its own record of a run in this folder that began at `since`: {meter: {left, resets_at}}, {} when it did not say (signed in with
    an API key it has none). Its windows are told by their length: five hours, a week."""
    from . import run_cost
    from .token_usage import iso_time
    source, out = run_cost.on_computer('codex', folder, env), {}
    for p in [p for p in source.files() if run_cost._mtime(p) >= since - 2 and run_cost._plain(p)][-1:]:
        for raw in reversed(run_cost._tail(p)):
            if b'"rate_limits"' not in raw:
                continue
            with contextlib.suppress(ValueError, AttributeError, TypeError):
                row = json.loads(raw)
                got = (row.get('payload') or {}).get('rate_limits')
                if not isinstance(got, dict) or got.get('limit_id') not in (None, 'codex'):
                    continue
                at = iso_time(None, row.get('timestamp'))
                if not at or at < since - 2:
                    break
                for w in (got.get('primary'), got.get('secondary')):
                    if not isinstance(w, dict) or type(w.get('used_percent')) not in (int, float) or type(w.get('window_minutes')) not in (int, float):
                        continue
                    kind = 'five_hour' if 290 <= w['window_minutes'] <= 310 else 'seven_day' if 10000 <= w['window_minutes'] <= 10100 else ''
                    resets, wait = w.get('resets_at'), w.get('resets_in_seconds')
                    resets = float(resets) if type(resets) in (int, float) and resets > 1e9 else at + wait if type(wait) in (int, float) and wait >= 0 else None
                    if kind and resets:
                        out[kind] = {'left': max(0.0, min(100.0, 100 - w['used_percent'])), 'resets_at': resets}
                if out:
                    return out
    return out


def report_codex(ms, folder, env, since):
    """After a run of Codex here: what is left of its plan, from its own record. No extra call to the service."""
    with contextlib.suppress(Exception):
        meters = codex_left(folder, env, since)
        if meters:
            ms.report_usage_left(meters, agent='codex', file='usage-left-codex.json')
