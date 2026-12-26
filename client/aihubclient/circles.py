"""Stop a run that goes in circles (client aihub-1.98.0, hub 1.267.0; hubstore/circles.py on the hub, docs/going-in-circles.md).

When the hub asks for it (`circles` in the claim of a board task: 'ask' or 'tell'), this looks every EVERY seconds at what the run did since, and says when it
repeats itself without getting anywhere. The signs, each only while no file changed in between:
  same    the same tool with the same input SAME times, and the same answer each time
  error   the same error ERRORS times in the last ERROR_IN steps, whatever was tried
  cycle   the same 2 to CYCLE_MOST steps, one after the other, CYCLES times with the same answers
At the first sign the hub hears one line (`told`). When it goes on, for half as many again or in a new repeat after MORE seconds, it hears `ask`, and the hub pauses
the run and asks its owner. This decides about nothing else, and only a cleaned line of at most WHAT characters leaves the computer: which command, file or
search it was, or the line of the error. Never what a file or another tool said. Secrets are taken out of the whole text before a line is cut from it: a value cut in
two is no longer the value anybody looks for.

When unsure it is no sign: an answer that changes (a job at 10%, then at 20%), a step that only waits, a key or a button pressed in a browser (it says the same whatever the
page did; a picture or the text of the page tells), an answer nobody wrote down, another file, an edit or a save
in between, a subagent that does what another one did (each transcript is looked at apart).

Where the steps come from:
  Claude Code, Codex   the lines added to its own transcript, found as run_cost.py finds it. A link, and more than PIECE at once, are left alone
  OpenCode             the lines about its tools that it prints; it prints no answer but that of a command, so only those can repeat
  other agents         not watched
Quick tasks, conversations, plans, reviews and cloud agents are never asked about, so nothing here runs for them."""
import collections
import contextlib
import hashlib
import json
import math
import os
import re
import threading
import time
from pathlib import Path

from . import run_cost
from .token_usage import iso_time

EVERY = 5
SAME, SAME_IN = 6, 5         # times; the i-th last of them may be SAME_IN * i steps back
ERRORS, ERROR_IN = 6, 20
CYCLES, CYCLE_MOST = 5, 4
MORE = 300                   # seconds after the first sign from which another repeat is enough
KEPT = 200                   # steps remembered of one transcript
MOVED_ON = 10                # other steps after which a first sign is taken back
PIECE = 8 * 1024 * 1024      # of a transcript in one look
FILES = 40_000               # files looked at for a change; a bigger folder cannot be told, so nothing is a sign there
WHAT, LABEL = 200, 90
ANSWER = 20_000              # characters of an answer compared: its beginning and its end

# ---- the same answer again: without what differs from run to run ----
_ANSI = re.compile(r'\x1b(?:\[[0-9;:?]*[ -/]*[@-~]|\][^\x07\x1b]{0,300}(?:\x07|\x1b\\)|[@-Z\\-_])')
_CLEAN = (
    (re.compile(r'\b\d{4}-\d\d-\d\dT\d\d[\d_:.-]{4,}Z?'), '<time>'),   # in a name of a log file too
    (re.compile(r'\b\d{4}[-/]\d\d[-/]\d\d(?:[T ]\d\d:\d\d(?::\d\d)?(?:[.,]\d+)?(?:Z|\s?[+-]\d\d:?\d\d)?)?'), '<time>'),
    (re.compile(r'\b(?:(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*,?\s+)?(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+\d{1,2}(?:,?\s+\d{4})?(?:\s+\d\d:\d\d(?::\d\d)?)?\b', re.I), '<time>'),
    (re.compile(r'\b\d{1,2}:\d\d:\d\d(?:[.,]\d+)?\b'), '<time>'),
    (re.compile(r'(?<![\w.])\d+(?:\.\d+)?\s?(?:ms|us|ns|s|secs?|seconds?|m|mins?|minutes?)\b(?:\s?\d+(?:\.\d+)?\s?(?:ms|s|secs?|seconds?)\b)?', re.I), '<time>'),
    (re.compile(r'\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b', re.I), '<id>'),
    (re.compile(r'\b0x[0-9a-f]+\b', re.I), '<id>'),
    (re.compile(r'\b(?=[0-9a-f]*\d)(?=\d*[a-f])[0-9a-f]{7,64}\b', re.I), '<id>'),
    (re.compile(r'(?:/private)?/(?:tmp|var/tmp|var/folders|dev/shm)/[^\s:\'"`)\]>,]+|[A-Z]:\\[^\s:\'"]*\\Temp\\[^\s:\'"`)\]>,]+', re.I), '<tmp>'),
    (re.compile(r'\b(lines?|ln|column|pid|seed|duration_ms|node)([ :=#]{1,3})\d+(?:\.\d+)?\b', re.I), r'\1\2<n>'),
    (re.compile(r'(\.[A-Za-z]\w{0,4})(?::\d+(?::\d+)?\b|\(\d+,\d+\))'), r'\1:<n>'),   # file.py:12:3 and file.ts(12,3)
)
_CODEX_HEAD = re.compile(r'(?m)^Output:[ \t]*\n?')
# ---- what kind of step it is ----
_WRITES = re.compile(r'(?:^|_|\b)(?:edit|multiedit|write|notebookedit|apply_patch|str_replace_\w+|patch_files?|patch|checkpoint|upload_\w+|save\w*|create\w*|update\w*|delete\w*|remove\w*|rename\w*|move\w*|insert\w*|publish\w*|restore\w*|merge\w*|propose\w*|git_propose|\w+_(?:save|set|write|edit|create|update|delete|put|add))$', re.I)
_NOTES = re.compile(r'(?:todo|update_?plan|exit_?plan|enter_?plan|^think|tasklist|taskupdate|taskcreate|toolsearch|^agent_status|^scratchpad|^report_)', re.I)   # its own lists: no step of the work
_WAITS = re.compile(r'^(?:bashoutput|taskoutput|killshell|killbash|taskstop|monitor|wait\w*|write_stdin|sleep|schedulewakeup)$', re.I)
# Keys, buttons and pages: the tools of a browser or a screen. Their answer does not say what the page did.
_PRESSES = re.compile(r'^(?:(?:browser|puppeteer|playwright|page|mobile|chrome|computer|ui)[_-])?(?:(?:left|right|middle|double|triple)[_-])?(?:press|click|type|scroll|keys?|hover|drag|fill|select|navigate|back|go_back|tap|swipe|mouse|form_input|wait)(?:$|[_-])', re.I)
_WAIT_CMD = re.compile(r'(?:^|[;&|]\s*|\bdo\s+)(?:sleep|wait|timeout\s+/t)\b|--watch\b|\btail\s+-[a-zA-Z]*f\b|\bwait-for\b', re.I)
_WAIT_SAID = re.compile(r'\b(?:still (?:running|building|pending|in progress|waiting)|in[ _-]progress|pending|queued|not (?:ready|finished|done|completed?) yet|running with session id|running in (?:the )?background|please wait|waiting for|remaining|eta)\b', re.I)
_ALTERS = re.compile(r'\bsed\s+(?:-\w+\s+)*-\w*i|\bperl\s+-\w*i|(?<![0-9&>=-])>{1,2}\s*(?!/dev/null|&)[\w./~"\'$]|\btee\b|<<|(?:^|[;&|(]\s*)(?:sudo\s+)?(?:mv|cp|rm|mkdir|touch|ln|chmod|patch|install|rsync|unzip|dd|truncate)\b|'
                     r'\bgit\s+(?:-\S+\s+\S+\s+)?(?:apply|checkout|switch|commit|stash|pull|merge|rebase|reset|restore|cherry-pick|revert|am|add|rm|mv|clean|clone|push|fetch)\b|'
                     r'\b(?:npm|pnpm|yarn|bun|pip3?|uv|cargo|go|poetry|composer|gem|bundle|apt(?:-get)?|brew|dnf)\s+(?:-\S+\s+)*(?:i|ci|add|install|uninstall|remove|rm|update|upgrade|get|sync|lock|link|dedupe)\b|'
                     r'\bdocker\s+(?:compose\s+)?(?:up|down|build|run|start|stop|restart|rm|pull)\b|\b(?:kill|pkill|killall|systemctl|service)\b|\bcurl\b.*\s-(?:X|-request|d|-data|F|T)\b', re.I)
_TELLS = re.compile(r"error|exception|\bfail(?:s|ed|ure|ures|ing)?\b|not found|no such|cannot|can't|could not|couldn't|unable to|denied|refused|forbidden|unauthori[sz]ed|\binvalid\b|timed? ?out|unreachable|no space|"
                    r"out of memory|\bkilled\b|\bpanic\b|\bfatal\b|missing|unknown|does not|conflict|no module|undefined|unresolved|segmentation|aborted|expired|rejected|mismatch|haven't|requested permissions", re.I)
# Lines that say only that something failed, or how many did: two different troubles say them alike.
_VAGUE = re.compile(r"^\W*(?:(?:the |this )?(?:command|process|script|task|job|npm err!|npm error|error:?|fatal:?|make(?:\[\d+\])?: \*\*\*) ?)*(?:(?:exited|failed|finished|returned|exit)?\s*(?:with )?(?:non-?zero )?(?:exit )?(?:status|code)[ :=]*-?\d*|"
                    r"\W*|errors?|failed|failures?|\d+ (?:tests? )?(?:failed|failures?|errors?|passed).*|tests?:? .*\d+ (?:failed|passed).*|failed \(.*\)|traceback \(most recent call last\):?|no matches found|no files found|short test summary info|a complete log of this run .*|<\w+>)\W*$", re.I)
_MARKS = ('.log', '.tmp', '.pyc', '.pyo', '.swp', '.lcov', '.tsbuildinfo', '.pid', '.sock')
_MADE = {'coverage', 'htmlcov', 'test-results', 'playwright-report', 'target', '.gradle', 'logs', 'log', 'tmp', '.nyc_output', '.turbo', '.vite', '.parcel-cache', 'shots', '.aihub', '.claude', '.codex', '.opencode', 'obj'}
_OWN = {'TASK.md', 'run.log', 'answer.txt', '.coverage', 'junit.xml', 'report.xml', 'results.xml', 'coverage.xml', '.eslintcache', 'nohup.out', '.DS_Store'}


def clean(text):
    """An answer without colours, times, ids, line numbers and the paths of temporary files. Other numbers stay: they are what may have changed."""
    text = _ANSI.sub('', str(text or '')).replace('\r', '\n')
    if len(text) > 2 * ANSWER:
        text = text[:ANSWER] + f'\n<{len(text) // 1000}>\n' + text[-ANSWER:]
    for pattern, mark in _CLEAN:
        text = pattern.sub(mark, text)
    return '\n'.join(filter(None, (' '.join(x.split()) for x in text.split('\n'))))


def _hash(text):
    return hashlib.sha256(text.encode('utf-8', 'replace')).hexdigest()[:20]


def error_line(text):
    """(the line that says what went wrong, the same cleaned to compare it), or ('', '') when none says more than that something failed."""
    text = str(text or '')
    if len(text) > ANSWER:
        text = re.sub(r'^\S+', '', text[-ANSWER:])   # half a word at the cut may be half a secret
    rows = [' '.join(_ANSI.sub('', x).split()) for x in text.replace('\r', '\n').split('\n')]
    for row in reversed([x for x in rows if x]):
        if _TELLS.search(row[:2000]) and not _VAGUE.match(row[:400]):
            return row, clean(row[:2000]).lower()[:300]
    return '', ''


Step = collections.namedtuple('Step', 'key out err line label at')   # out: None when nobody wrote its answer down; err, line: what went wrong, cleaned (only when the tool said so) and as it came; label: see _label, whole and not for anybody yet
Sign = collections.namedtuple('Sign', 'kind what times since end steps mine ids')   # mine: what must be let go on for it to be no sign any more; ids: all that has to do with it


def _short(text, most=LABEL):
    """One line for a person: the first line of a command, without what a here document holds."""
    text = _ANSI.sub('', str(text or ''))
    text = re.split(r'<<-?\s*[\'"\\]?\w', text, maxsplit=1)[0]
    text = next((x for x in (' '.join(r.split()) for r in text.split('\n')) if x), '').replace('`', "'")
    return text if len(text) <= most else text[:most - 3].rstrip() + '...'


def _brief(label, most=44):
    return label if len(label) <= most else label[:most - 4].rstrip() + '...' + ('`' if '`' in label[:most - 4] else '')


class Kept(Exception):
    """A value that this computer keeps is in the text: nothing of it leaves."""


def _said(label, safe, most=LABEL):
    """A label as a person reads it. safe: takes the secrets out of the whole text (it may raise Kept), and only then it is cut."""
    before, text, after, *upto = label
    text = safe(_ANSI.sub('', str(text or '')))
    return before + _short(text.split(upto[0])[0] if upto else text, most) + after


def _label(tool, args):
    """What a step was, from its input alone: (words, the text it is about, words, where that text ends), for _said."""
    args = args if isinstance(args, dict) else {}
    pick = lambda *names: next((args[n] for n in names if isinstance(args.get(n), str) and args[n].strip()), '')
    command = _command(args)
    if command:
        return 'ran `', command, '`'
    name = tool.rsplit('__', 1)[-1]
    path = pick('file_path', 'path', 'filePath', 'notebook_path', 'filename')
    low = name.lower()
    if low in ('grep', 'glob', 'search', 'websearch', 'web_search', 'search_files', 'codesearch') and pick('pattern', 'query'):
        return 'searched for `', pick('pattern', 'query'), '`'
    if path and low in ('read', 'read_file', 'view', 'cat', 'notebookread'):
        return 'read `', path, '`'
    if pick('url'):
        return 'opened `', pick('url'), '`', '?'
    return (f'used {_short(name, 40)} on `', path, '`') if path else (f'used {_short(name, 40)}', '', '')


def _command(args):
    c = args.get('command', args.get('cmd'))
    if isinstance(c, list):
        c = [x for x in c if isinstance(x, str)]
        return c[-1] if len(c) == 3 and c[1] in ('-lc', '-c', '-Command') else ' '.join(c)
    return c if isinstance(c, str) else ''


class Tracker:
    """The steps of one transcript, one after the other, and whether the last one makes a sign. Knows no clock and no files."""

    def __init__(self, safe=None):
        self.steps, self.muted, self.n = collections.deque(maxlen=KEPT), set(), 0
        self.safe = safe or (lambda text: text)   # Watch._safe

    def clear(self, before=None):
        """A file changed (at `before`, or now): what was done until then is no repeat of what comes after."""
        if before is None:
            self.steps.clear()
        else:
            while self.steps and self.steps[0].at <= before:
                self.steps.popleft()

    def add(self, tool, args, answer, failed, at):
        """One finished step. answer: what the agent got back, None when nobody knows. failed: whether the tool said that it went wrong (None: not known, so its answer
        must tell). True when it changed a file, so that nothing before it counts any more."""
        command = _command(args) if isinstance(args, dict) else ''
        name = tool.rsplit('__', 1)[-1]
        if _NOTES.search(name):
            return False
        sure, failed = failed is not None, bool(error_line(answer[-600:])[0]) if failed is None and answer else failed
        self.n += 1
        if not failed and _PRESSES.match(name) or not failed and name == 'computer' and isinstance(args, dict) and args.get('action') not in ('screenshot', 'zoom'):
            return False   # the page may have moved on: what is looked at next tells
        if answer is not None and not failed and (_WAITS.match(name) or command and _WAIT_CMD.search(command) or len(answer) < 4000 and _WAIT_SAID.search(answer)):
            return False   # it waits: for a build, a test, a job
        key = _hash(name + '\n' + json.dumps(args, sort_keys=True, ensure_ascii=False, default=str))
        wrote = not failed and bool(not command and _WRITES.search(name) or command and _ALTERS.search(command) and not any(s.key == key for s in self.steps))
        if wrote:
            self.clear()
            if not command:
                return True
        line, err = error_line(answer) if failed else ('', '')
        self.steps.append(Step(key, None if answer is None else _hash(clean(answer)), err if sure else '', line, _label(tool, args), at))
        return wrote

    def sign(self):
        """The strongest sign that the newest step makes, or None."""
        found = [s for s in (self._cycle(), self._same(), self._error()) if s and not (s.mine <= self.muted)]
        return max(found, key=lambda s: s.times / BASE[s.kind]) if found else None

    def _made(self, kind, labels, times, rows, end, steps=1, mine=None):
        try:   # aihub-1.98.0: cleaned here, before it is cut; left out whole when a value this computer keeps is in it
            what = _said(labels[0], self.safe, 140 if kind == 'error' else LABEL) if len(labels) == 1 else ', '.join(_brief(_said(x, self.safe)) for x in labels)
        except Kept:
            what = ''
        ids = {('k', s.key) for s in rows} | {('e', s.err) for s in rows if s.err}
        return Sign(kind, what, times, rows[0].at, end, steps, frozenset(mine or {('k', s.key) for s in rows}), frozenset(ids))

    @staticmethod
    def _within(back, base, room):
        """How many of these places (0 is the newest step), newest first, are close enough together."""
        return max((i for i in range(1, len(back) + 1) if back[i - 1] < math.ceil(i * room / base)), default=0)

    def _same(self):
        rows = list(self.steps)
        if not rows or rows[-1].out is None:
            return None
        last, back = rows[-1], []
        for i, s in enumerate(reversed(rows)):
            if s.key == last.key:
                if s.out != last.out:
                    break   # it said something else before: a job that moves on
                back.append(i)
        n = self._within(back, SAME, SAME * SAME_IN)
        return self._made('same', [last.label], n, [rows[-1 - i] for i in back[:n]][::-1], 'error' if last.line else 'answer') if n >= SAME else None

    def _error(self):
        rows = list(self.steps)
        if not rows or not rows[-1].err:
            return None
        err, back = rows[-1].err, [i for i, s in enumerate(reversed(rows)) if s.err == rows[-1].err]
        n = self._within(back, ERRORS, ERROR_IN)
        return self._made('error', [('', rows[-1].line, '')], n, [rows[-1 - i] for i in back[:n]][::-1], 'error', mine={('e', err)}) if n >= ERRORS else None

    def _cycle(self):
        rows = list(self.steps)
        for p in range(2, CYCLE_MOST + 1):
            tail = [(s.key, s.out) for s in rows[-p:]]
            if len(tail) < p or len({k for k, _ in tail}) < 2 or any(o is None for _, o in tail):
                continue
            n = 1
            while len(rows) >= p * (n + 1) and [(s.key, s.out) for s in rows[-p * (n + 1):-p * n]] == tail:
                n += 1
            if n >= CYCLES:
                return self._made('cycle', [s.label for s in rows[-p:]], n, rows[-p * n:], 'error' if any(s.line for s in rows[-p:]) else 'answer', steps=p)
        return None


BASE = {'same': SAME, 'error': ERRORS, 'cycle': CYCLES}


# ---- the steps, from what an agent writes down ----
def _words(content):
    if isinstance(content, str):
        return content
    if isinstance(content, dict):
        return _words(content.get('content') or content.get('output') or content.get('text') or '')
    if not isinstance(content, list):
        return ''
    return '\n'.join(b.get('text') if isinstance(b.get('text'), str) else f"<{b.get('type')} x{_hash(json.dumps(b, sort_keys=True, default=str))}>" for b in content if isinstance(b, dict))   # two pictures are the same only when they are


class ClaudeSteps:
    """Claude Code: a tool_use in an answer, its tool_result in a later line. A subagent has a transcript of its own, or (older versions) lines marked isSidechain."""

    def __init__(self):
        self.calls = {}

    def read(self, row):
        """[(stream, tool, args, answer, failed, at)] that this line finishes."""
        m = row.get('message')
        out = []
        for b in m.get('content') or [] if isinstance(m, dict) and isinstance(m.get('content'), list) else []:
            if not isinstance(b, dict):
                continue
            if b.get('type') == 'tool_use' and isinstance(b.get('id'), str):
                self.calls[b['id']] = (str(b.get('name') or ''), b.get('input'))
            elif b.get('type') == 'tool_result' and b.get('tool_use_id') in self.calls:
                tool, args = self.calls.pop(b['tool_use_id'])
                side = str(row.get('agentId') or row.get('parentUuid') and 'side') if row.get('isSidechain') else ''
                out.append((side, tool, args, _words(b.get('content')), b.get('is_error') is True, iso_time(None, row.get('timestamp')) or time.time()))
        return out


class CodexSteps:
    """Codex: function_call and custom_tool_call, and their output by call_id."""

    def __init__(self):
        self.calls = {}

    def read(self, row):
        p = row.get('payload') if isinstance(row.get('payload'), dict) else row
        kind, call = p.get('type'), p.get('call_id')
        if not isinstance(call, str):
            return []
        if kind in ('function_call', 'custom_tool_call', 'local_shell_call'):
            args = p.get('arguments') if kind == 'function_call' else p.get('input') if kind == 'custom_tool_call' else p.get('action')
            with contextlib.suppress(ValueError, TypeError):
                args = json.loads(args) if kind == 'function_call' else args
            self.calls[call] = (str(p.get('name') or 'shell'), args if isinstance(args, dict) else {'input': args})
            return []
        if kind not in ('function_call_output', 'custom_tool_call_output') or call not in self.calls:
            return []
        tool, args = self.calls.pop(call)
        text, failed = self._said(p.get('output'))
        if tool == 'write_stdin' and str(args.get('chars') or '').strip():
            tool = 'typed'   # it typed something: that is a step, not a wait
        return [('', tool, args, text, failed, iso_time(None, row.get('timestamp')) or time.time())]

    @staticmethod
    def _said(out):
        failed = out.get('success') is False if isinstance(out, dict) else False
        text = _words(out)
        with contextlib.suppress(ValueError, TypeError, AttributeError, KeyError):
            d = json.loads(text)
            return str(d.get('output') or ''), bool(d['metadata']['exit_code'])
        head = text[:2000]
        code = re.search(r'(?m)^(?:Process exited with code|Exit code:?)\s+(-?\d+)', head)
        if re.search(r'(?m)^Process running with session ID', head):
            return 'still running', False
        parts = _CODEX_HEAD.split(text, maxsplit=1)
        return parts[-1] if code else text, failed or bool(code and int(code.group(1)))


# OpenCode prints one line for each tool that is done: "$ npm test" or "|  Bash     npm test", and under it what the command printed.
_PRINTED = re.compile(r'^(?:\|\s{1,3}(?P<old>[A-Z][\w-]{1,30})\s+(?P<title>\S.*)|(?P<icon>[$' + ''.join(map(chr, (0x2192, 0x2190, 0x2731, 0x2699, 0x25c8, 0x25c7))) + r'])\s(?P<text>\S.*))$')
_COLOURS = re.compile(r'\x1b\[[0-9;]*m')


class PrintedSteps:
    """OpenCode's own lines on its error stream. The answers of commands are there, those of other tools are not (None: never a repeat by themselves)."""

    def __init__(self):
        self.open, self.at, self.lock = None, 0, threading.Lock()   # [tool, args, lines, when]
        self.done = []

    def line(self, raw):
        text = _COLOURS.sub('', raw).rstrip('\n')
        m = _PRINTED.match(text)
        with self.lock:
            self.at = time.time()
            if m:
                self._close()
                tool, title = (m['old'], m['title']) if m['old'] else ('Bash', m['text']) if m['icon'] == '$' else (m['text'].split(' ', 1) + [''])[:2]
                self.open = [tool, {'command': title} if tool.lower() in ('bash', 'shell') else {'path': title}, [], self.at]
            elif self.open and sum(map(len, self.open[2])) < 4 * ANSWER:
                self.open[2].append(text)

    def _close(self):
        if self.open:
            tool, args, lines, at = self.open
            command = 'command' in args
            said = '\n'.join(lines).strip()
            self.done.append(('', tool, args, said if command and said else None, None, at))
            self.open = None

    def take(self):
        """The steps that are over: the last one once nothing more came for a moment."""
        with self.lock:
            if self.open and time.time() - self.at > 2:
                self._close()
            out, self.done = self.done, []
        return out


def newest_change(folder):
    """When a file of the project in this folder was last written, None when that cannot be told. What tests and builds leave behind is not looked at."""
    from .worker_wrap import SKIP_DIRS
    newest, seen, todo = 0.0, 0, [str(folder)]
    while todo:
        try:
            with os.scandir(todo.pop()) as rows:
                for e in rows:
                    seen += 1
                    if seen > FILES:
                        return None
                    if e.is_symlink():
                        continue
                    if e.is_dir():
                        if e.name not in SKIP_DIRS and e.name not in _MADE:
                            todo.append(e.path)
                    elif not e.name.endswith(_MARKS) and e.name not in _OWN and not e.name.startswith('.aihub-'):
                        newest = max(newest, e.stat(follow_symlinks=False).st_mtime)
        except FileNotFoundError:
            continue
        except OSError:
            return None
    return newest


class Watch:
    """The looking after one hand-off, over every run it takes (a note, a fallback model). live: its link to the hub (task_live.Live)."""

    def __init__(self, hub, task, live):
        self.hub, self.live, self.id = hub, live, task['id']
        self.mode = task.get('circles') if task.get('circles') in ('ask', 'tell') else ''
        self.muted, self.printed, self.lock, self.notes = set(), None, threading.Lock(), True
        self.trackers, self.readers, self.offsets, self.source, self.folder = {}, {}, {}, None, None
        self.floor = 0   # steps from before are not this run's: a conversation that goes on may be written down anew, whole, in another file
        self._fresh()

    def _fresh(self):
        self.told, self.told_at, self.asked, self.where, self.since_n = None, 0, False, None, 0

    # ---- what a person decided ----
    def go_on(self):
        """A person let it go on: never asked again about this step."""
        with self.lock:
            if self.told:
                self.muted |= self.told.ids
            self._fresh()

    def start_over(self):
        """It got a note: what it does from here on is looked at anew."""
        with self.lock:
            self.floor = time.time() - 5
            for t in self.trackers.values():
                t.clear()
            self._fresh()

    # ---- one run ----
    @contextlib.contextmanager
    def during(self, agent, source, folder):
        """Look after one run of an agent while the body runs it. source: run_cost.on_computer or in_docker, None for an agent whose steps are read from what it
        prints. folder: where its files are."""
        if not self.mode or source is None and agent != 'opencode':
            yield
            return
        stop = threading.Event()
        with self.lock:
            self.trackers, self.readers, self.offsets, self.source, self.folder = {}, {}, {}, source, Path(folder)
            self.printed = PrintedSteps() if source is None else None
            self.floor = time.time() - 5
            self._fresh()
            if source is not None:
                with contextlib.suppress(OSError):
                    self.offsets = {str(p): run_cost._size(p) for p in self._files()}

        def loop():
            while not stop.wait(EVERY):
                if self.live.state != 'running':
                    continue
                try:
                    self.look()
                except Exception as e:   # looking after a run never ends it
                    getattr(self.hub, 'log', print)(f'Board task {self.id}: whether it goes in circles cannot be told: {str(e)[:200]}')
                    return
        thread = threading.Thread(target=loop, name='run-circles', daemon=True)
        thread.start()
        try:
            yield
        finally:
            stop.set()
            thread.join(timeout=10)
            self.printed = None

    def line(self, text):
        """What the agent printed on its error stream (task_live.py)."""
        printed = self.printed
        if printed:
            printed.line(text)

    def _files(self):
        out = []
        for p in self.source.files():
            out.append(p)
            with contextlib.suppress(OSError):
                out += sorted((p.with_suffix('') / 'subagents').glob('*.jsonl'))[-50:]
        return out

    def _new(self):
        """The steps since the last look: [(which transcript, step)]."""
        if self.printed:
            return [('', s) for s in self.printed.take()]
        out = []
        for p in self._files():
            name = str(p)
            if not run_cost._plain(p, self.source.root):
                continue
            size, start = run_cost._size(p), self.offsets.get(name, 0)
            if size < start:
                start = 0
            if size == start:
                continue
            if size - start > PIECE:   # too much to read in one look: nothing is known about what it did
                self.offsets[name] = size
                self.readers.pop(name, None)
                for k in [k for k in self.trackers if k[0] == name]:
                    self.trackers[k].clear()
                continue
            with open(p, 'rb') as f:
                f.seek(start)
                data = f.read(size - start)
            end = data.rfind(b'\n') + 1
            self.offsets[name] = start + end
            reader = self.readers.setdefault(name, ClaudeSteps() if self.source.agent == 'claude' else CodexSteps())
            for raw in data[:end].split(b'\n'):
                if b'tool_' not in raw and b'call' not in raw:
                    continue
                with contextlib.suppress(ValueError, RecursionError, AttributeError, TypeError):
                    row = json.loads(raw)
                    out += [(name, s) for s in reader.read(row)]
        return out

    def look(self):
        """Read what is new, and tell the hub when it goes in circles."""
        with self.lock:
            changed = False   # looked up at most once a look, and only when there is something to ask about
            for name, (side, tool, args, answer, failed, at) in self._new():
                if at < self.floor:
                    continue
                t = self.trackers.setdefault((name, side), Tracker(self._safe))
                t.muted = self.muted
                if t.add(tool, args, answer, failed, at):   # it changed a file: that counts for every transcript
                    for other in self.trackers.values():
                        if other is not t:
                            other.clear()
                    self._moved_on()
                sign = t.sign()
                if sign and changed is False:
                    changed = newest_change(self.folder)
                if sign and changed is None:
                    return
                if sign and changed:
                    t.clear(changed)
                    sign = t.sign()
                    if sign is None and self.told and self.where is t:
                        self._moved_on()
                if sign:
                    self._found(t, sign)
                elif self.told and not self.asked and self.where is t and t.n - self.since_n >= MOVED_ON:
                    self._moved_on()

    def _moved_on(self):
        if self.told and not self.asked:
            self._fresh()
            self.live.say_circle({'over': True})

    def _found(self, t, sign):
        if self.asked:
            return
        first = not (self.told and self.told.ids & sign.ids)
        if first:
            self.told_at = t.steps[-1].at
        self.told, self.where, self.since_n = sign, t, t.n
        more = sign.times >= math.ceil(BASE[sign.kind] * 1.5) or not first and t.steps[-1].at - self.told_at >= MORE
        self.asked = more and self.mode == 'ask'
        self.live.say_circle(dict(kind=sign.kind, what=self._plain(sign.what), times=sign.times, since=sign.since, end=sign.end, steps=sign.steps, ask=self.asked, note=self.notes))

    def _safe(self, text):
        """A whole text without the project's secrets and what looks like one. Raises Kept when a value this computer keeps is in it."""
        from .carry_redact import redact
        from .task_save import _scrub
        text, found = redact(_scrub(self.hub, text, self.live.values)), None
        held = getattr(self.hub, 'secrets_in', None)
        with contextlib.suppress(Exception):
            found = held and held(text)
        if found:
            raise Kept
        return text

    def _plain(self, what):
        """The one line that leaves this computer. Its parts were cleaned before they were cut (Tracker._made); this is the second look, at what became of them."""
        try:
            what = self._safe(what)
        except Kept:
            return ''
        return what if len(what) <= WHAT else what[:WHAT - 3].rstrip() + '...'
