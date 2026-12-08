"""The models each agent offers on this computer, for the board's leader and worker lists (client aihub-1.32.0, hub 1.73.0).

modelswitch.list_models(spec) merges, in this order (at most 400 names, each up to 120 printable characters with no spaces):
  1. the agent's fixed list: `models` under agents.<name> in switch.json, or built in (Claude Code's aliases);
  2. its own listing command (`list`: opencode models, agy models, devin models, crush models), one model id per line; headings, table
     headers and notes are left out;
  3. its own settings (`models_from`: Codex's config.toml, its profiles and its models cache);
  4. for an agent with neither 1 nor 2, its own --help: the names its --model option offers (its choices, its default and its examples), and,
     when the help lists a `models` command (under its commands) or a `--list-models` option that needs nothing, that command's output.
     The help is read once for each installed version of the agent (STATE_DIR/model-help.json) and at most ten agents' a few minutes.
     Nothing the help does not list is ever run, since some agents take any word they do not know as a prompt;
  5. its settings files (~/.<agent>/, ~/.config/<agent>/ and, on Windows, %APPDATA%\\<agent>\\: settings.json, config.json, config.toml,
     config.yaml ...), read only, files under 256 KB, and only under keys that name a model (model, models, default_model, defaultModel,
     active_model, modelId, GOOSE_MODEL ...). A key that may hold a secret (key, token, auth, env, headers ...) is never read into, and no
     other value leaves the file.

switch.json "discover_models": false turns 4 and 5 off for every agent; agents.<name>.discover: false for one agent. To add models by hand, list
them under agents.<name>.models in switch.json (they come first). Names only: never paths, keys or other settings.
"""
import contextlib
import json
import os
import re
import subprocess
import time
from pathlib import Path

MAX_MODELS = 400
MAX_LEN = 120
HELP_RUNS = 10            # --help runs allowed in HELP_WINDOW seconds (the rest wait for the next look, an hour later)
HELP_WINDOW = 300
HELP_KEEP = 7 * 86400     # read the help again after a week even if the agent did not change
CONFIG_MAX = 256 * 1024
ANSI = re.compile(r'\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07')
MODEL_OK = re.compile(r'[A-Za-z0-9][A-Za-z0-9._:/@+\-\[\]]*')
SECRET = re.compile(r'key|token|secret|auth|pass|credential|cookie|session|env|header|bearer|account|cert', re.I)
NOT_MODELS = {'none', 'default', 'model', 'models', 'available', 'total', 'loading', 'error', 'warning', 'usage', 'options', 'commands',
              'name', 'id', 'provider', 'providers', 'true', 'false', 'null', 'string', 'auto-detect', 'unknown', 'list', 'help'}
ROLES = {'large', 'small', 'default', 'fast', 'main', 'weak', 'strong', 'editor', 'planner', 'reasoning', 'chat', 'code', 'coder', 'task',
         'title', 'summary', 'background', 'primary', 'secondary', 'architect', 'review', 'reviewer'}
CONFIG_FILES = ('settings.json', 'config.json', 'user-settings.json', 'cli-config.json', 'config.toml', 'settings.toml', 'config.yaml',
                'config.yml', 'settings.yaml')
_help_runs = []


def ok(name):
    """name as a model id, or None: one word of letters, digits and . _ : / @ + - [ ], up to 120 characters, not a heading word."""
    if not isinstance(name, str):
        return None
    name = name.strip().strip('\'"`').rstrip('.,;')
    if not name or len(name) > MAX_LEN or not MODEL_OK.fullmatch(name) or name.lower() in NOT_MODELS:
        return None
    if not re.search(r'[a-z0-9]', name) or not re.search(r'[A-Za-z]', name):   # NAME, MODEL ID (a header), 1234 (a count)
        return None
    return name


def model_id(line):
    """The model id on one line of an agent's model listing, or None for a heading, a table header, a separator or a note."""
    s = ANSI.sub('', str(line)).strip()
    if s.startswith('|'):
        s = s.strip('|').split('|')[0]
    s = re.sub(r'^(?:[-*•·>→❯✓✔●○]+\s*)+', '', s).strip()
    if not s or s.endswith(':') or set(s) <= set('-=_+|: '):
        return None
    first = re.split(r'\s{2,}|\t| - | — | – | \(| \[|\s\|', s, maxsplit=1)[0].strip()
    if ' ' in first:   # "Claude Sonnet 4.5 (claude-sonnet-4.5)": the id is in brackets or backticks
        inner = re.findall(r'[(`\[]([^()`\[\]\s]+)[)`\]]', s)
        return next((x for x in (ok(i) for i in inner) if x), None)
    return ok(first.rstrip(','))


def ids(lines):
    out = []
    for ln in lines or []:
        m = model_id(ln)
        if m and m not in out:
            out.append(m)
    return out


def _run(argv, timeout):
    env = dict(os.environ, NO_COLOR='1', TERM='dumb', FORCE_COLOR='0')
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL, env=env, errors='replace')
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None
    return r


# ---------------------------------------------------------------- 4. the agent's own --help

def _tokens(text, strict=False):
    quoted = re.findall(r'["\'`]([^"\'`]{1,120})["\'`]', text)
    parts = quoted or re.split(r',|\s+or\s+|\s+and\s+|\s+', text)
    out = [x for x in (ok(p) for p in parts) if x]
    if strict and not quoted:   # unquoted examples in prose: only words that look like a model id (gpt-5, sonnet-4, grok-4-latest)
        out = [x for x in out if re.search(r'[0-9/:.-]', x)]
    return out


BOX = re.compile('[' + chr(0x2500) + '-' + chr(0x257f) + ']')   # rich and box-drawn help panels (U+2500 to U+257F): their frames become spaces


def _listing(desc):
    return not desc.strip() or re.search(r'\b(list|lists|listing|show|shows|available|print|prints)\b', desc, re.I)


def parse_help(text, prog=''):
    """(names, lister) from an agent's --help: the names its --model option offers, and the arguments of the command that lists its models
    (['models'] or ['--list-models']) when the help lists one that needs nothing and says it lists them, else None. prog: the program's
    own name, which some help shows before each command (gemini mcp ...)."""
    text = ANSI.sub('', text or '')[:200000]
    lines = [BOX.sub(' ', ln).rstrip() for ln in text.splitlines()]
    pre = r'(?:' + re.escape(prog) + r'\s+)?' if prog else ''
    names, lister, in_commands = [], None, False
    for i, ln in enumerate(lines):
        s = ln.strip()
        head = s.rstrip(':').strip().lower()
        if not s:
            continue
        if head in ('commands', 'subcommands', 'available commands', 'command'):
            in_commands = True
            continue
        if head in ('options', 'flags', 'global options', 'arguments', 'positionals'):
            in_commands = False
        indent = len(ln) - len(ln.lstrip(' '))
        m = re.match(pre + r'(models|list-models)(?:\s+\[[^\]<>]*\])*(?:\s{2,}(\S.*)|\s*$)', s)
        if lister is None and in_commands and indent <= 8 and m and _listing(m.group(2) or ''):
            lister = [m.group(1)]
        m = re.match(r'(?:-\w,\s*)?--(list-models|models)(?:\s+\[[^\]<>]*\])?(?:\s{2,}(\S.*)|\s*$)', s)
        if lister is None and m and _listing(m.group(2) or ''):
            lister = ['--' + m.group(1)]
        if not s.startswith('-') or not re.search(r'(?:^|[\s,])(?:--model|-m)(?![\w-])', s.split('  ')[0] + ' '):
            continue
        block = [s]   # the option line and the lines that carry on its description
        for nxt in lines[i + 1:i + 7]:
            if not nxt.strip() or nxt.strip().startswith('-') or len(nxt) - len(nxt.lstrip(' ')) <= indent:
                break
            block.append(nxt.strip())
        b = ' '.join(block)
        for pat in (r'\(choices:\s*([^)]*)\)', r'\[choices:\s*([^\]]*)\]', r'\[possible values:\s*([^\]]*)\]', r'--model[ =]\{([^}]*)\}',
                    r'(?:e\.g\.|for example|such as)[,:]?\s*([^)\]]*)', r'\[default:\s*([^\]]*)\]', r'default(?:s to)?:?\s*(["\'`][^"\'`]+["\'`])'):
            for m in re.finditer(pat, b, re.I):
                seg = m.group(1)
                if pat.startswith('(?:e'):   # an example list ends at the sentence's end
                    seg = re.split(r'\.\s|\.$|;', seg)[0]
                for t in _tokens(seg, strict=pat.startswith('(?:e')):
                    if t not in names:
                        names.append(t)
    return names, lister


def _help_cache(ms):
    return Path(ms.STATE_DIR) / 'model-help.json'


def help_models(ms, spec, path):
    """Names from the agent's --help, and its listing command's output when the help lists one. The help itself is read once per installed
    version (path, size and time of the program) and kept; the listing command runs each time, like a `list` command."""
    if not path or not os.path.isfile(path):
        return []
    try:
        st = os.stat(path)
    except OSError:
        return []
    sig = f'{st.st_size}:{st.st_mtime_ns}'
    cache_file = _help_cache(ms)
    try:
        cache = json.loads(cache_file.read_text(encoding='utf-8'))
        cache = cache if isinstance(cache, dict) else {}
    except (OSError, ValueError):
        cache = {}
    entry = cache.get(path)
    now = time.time()
    if not (isinstance(entry, dict) and entry.get('sig') == sig and now - entry.get('at', 0) < HELP_KEEP):
        _help_runs[:] = [t for t in _help_runs if now - t < HELP_WINDOW]
        if len(_help_runs) >= HELP_RUNS:
            return []
        _help_runs.append(now)
        r = _run([path, '--help'], 8)
        prog = re.sub(r'\.(exe|cmd|bat)$', '', os.path.basename(path), flags=re.I)
        names, lister = parse_help(((r.stdout or '') + '\n' + (r.stderr or '')) if r else '', prog)
        entry = {'sig': sig, 'at': now, 'names': names[:MAX_MODELS], 'lister': lister}
        cache[path] = entry
        with contextlib.suppress(OSError):
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(dict(list(cache.items())[-100:])), encoding='utf-8')
    out = [n for n in (ok(x) for x in entry.get('names') or []) if n]
    lister = entry.get('lister')
    if isinstance(lister, list) and lister in (['models'], ['list-models'], ['--list-models'], ['--models']):
        r = _run([path] + lister, 20)
        if r is not None and not r.returncode:
            for m in ids(r.stdout.splitlines()):
                if m not in out:
                    out.append(m)
    return out


# ---------------------------------------------------------------- 5. the agent's settings files

def _norm(k):
    return re.sub(r'[^a-z]', '', str(k).lower())


def _modelish(k):
    n = _norm(k)
    return n.endswith('model') or n.endswith('models') or n in ('modelid', 'modelname', 'modelslug')


def _pick(d, add):
    for f in ('alias', 'model', 'modelId', 'model_id', 'id', 'name', 'slug'):
        if isinstance(d.get(f), str):
            add(d[f])
            if f != 'alias':
                return


def _take(key, v, add):
    if isinstance(v, str):
        add(v)
    elif isinstance(v, list):
        for x in v[:MAX_MODELS]:
            if isinstance(x, str):
                add(x)
            elif isinstance(x, dict):
                _pick(x, add)
    elif isinstance(v, dict):
        if not _norm(key).endswith('models'):
            _pick(v, add)   # "model": {"name": "gemini-2.5-pro"}, "model": {"modelId": "gpt-5"}
            return
        for name, inner in list(v.items())[:MAX_MODELS]:
            if SECRET.search(str(name)):
                continue
            if isinstance(inner, dict) and _norm(name) in ROLES:
                _pick(inner, add)   # "models": {"large": {"model": "..."}}
            else:
                add(name)           # [models."kimi-for-coding"], "models": {"gpt-5": {...}}


def scan(x, add, depth=0):
    """Take model names from parsed settings: only values under keys that name a model; never a value under a key that may hold a secret."""
    if depth > 6:
        return
    if isinstance(x, dict):
        for k, v in list(x.items())[:500]:
            if not isinstance(k, str) or SECRET.search(k):
                continue
            if _modelish(k):
                _take(k, v, add)
            elif isinstance(v, (dict, list)):
                scan(v, add, depth + 1)
    elif isinstance(x, list):
        for v in x[:200]:
            scan(v, add, depth + 1)


def _toml(text, add):
    try:
        import tomllib
    except ImportError:
        tomllib = None
    if tomllib:
        with contextlib.suppress(ValueError):
            scan(tomllib.loads(text), add)
            return
    for m in re.finditer(r'^\s*\[\s*models\.\s*(?:"([^"\n]+)"|([\w.-]+))\s*\]', text, re.M):   # no tomllib (Python before 3.11)
        add(m.group(1) or m.group(2))
    for m in re.finditer(r'^\s*([A-Za-z_][\w-]*)\s*=\s*["\']([^"\'\n]{1,120})["\']', text, re.M):
        if _modelish(m.group(1)) and not SECRET.search(m.group(1)):
            add(m.group(2))


def _yaml(text, add):
    under = None
    for ln in text.splitlines()[:5000]:
        if not ln.strip() or ln.lstrip().startswith('#'):
            continue
        m = re.match(r'^(\s*)([A-Za-z_][\w.-]*)\s*:\s*(.*?)\s*(?:#.*)?$', ln)
        if m:
            key, val = m.group(2), m.group(3).strip('\'"')
            under = (len(m.group(1)), key) if not val and _modelish(key) and not SECRET.search(key) else None
            if val and _modelish(key) and not SECRET.search(key):
                add(val)
            continue
        item = re.match(r'^(\s*)-\s+(.+?)\s*(?:#.*)?$', ln)
        if under and item and len(item.group(1)) >= under[0]:
            add(item.group(2).strip('\'"'))
        else:
            under = None


def _json(text, add):
    try:
        data = json.loads(text)
    except ValueError:   # settings that allow comments (JSONC): drop whole-line comments and trailing commas
        text = re.sub(r'^\s*//.*$', '', text, flags=re.M)
        text = re.sub(r',(\s*[}\]])', r'\1', text)
        try:
            data = json.loads(text)
        except ValueError:
            return
    scan(data, add)


def config_dirs(spec, home=None):
    given = bool(home)
    home = Path(home) if home else Path.home()
    names = []
    for n in [spec.get('bin') or ''] + list(spec.get('config_names') or []):
        n = os.path.basename(str(n)).lower()
        n = re.sub(r'\.(exe|cmd|bat)$', '', n)
        for v in (n, re.sub(r'-(agent|cli|code)$', '', n)):
            if v and re.fullmatch(r'[a-z0-9][a-z0-9._-]{0,39}', v) and v not in names:
                names.append(v)
    dirs = []
    for n in names:
        dirs += [home / ('.' + n), home / '.config' / n]
        for var in ('APPDATA', 'LOCALAPPDATA'):
            if os.environ.get(var) and not given:
                dirs.append(Path(os.environ[var]) / n)
    return names, dirs


def config_models(spec, home=None):
    """Model names from the agent's own settings files (read only, model keys only)."""
    found = []

    def add(m):
        m = ok(m)
        if m and m not in found and len(found) < MAX_MODELS:
            found.append(m)

    names, dirs = config_dirs(spec, home)
    files = [d / f for d in dirs for f in CONFIG_FILES] + [d / (n + '.json') for d in dirs for n in names]
    base = Path(home) if home else Path.home()
    files += [base / ('.' + n + '.conf.yml') for n in names]   # Aider: ~/.aider.conf.yml
    seen = set()
    for f in files:
        with contextlib.suppress(OSError, UnicodeError, RecursionError):
            if f in seen or not f.is_file() or f.stat().st_size > CONFIG_MAX:
                continue
            seen.add(f)
            text = f.read_text(encoding='utf-8')
            if f.suffix == '.toml':
                _toml(text, add)
            elif f.suffix in ('.yaml', '.yml'):
                _yaml(text, add)
            else:
                _json(text, add)
    return found


# ---------------------------------------------------------------- all of it

def list_models(ms, spec):
    """Every model name this agent offers here, from the sources in this module's docstring, merged in that order. None if none is known."""
    found = []

    def add(m):
        m = str(m).strip() if m is not None else ''
        if m and len(m) <= MAX_LEN and m.isprintable() and m not in found and len(found) < MAX_MODELS:
            found.append(m)

    for m in spec.get('models') or []:
        add(m)
    if spec.get('list'):
        cmd = list(spec['list'])
        if cmd and cmd[0] == spec.get('bin'):
            cmd[0] = ms.agent_bin(spec) or cmd[0]
        lines = ms._lines(cmd)
        for m in (ids(lines) or lines or []):   # a listing whose lines hold no id (only display names) is taken as it is, as before
            add(m)
    if spec.get('models_from') == 'codex_config':
        for m in ms.codex_models() or []:
            add(m)
    discover = spec.get('discover', True) is not False
    with contextlib.suppress(Exception):
        discover = discover and ms.load_config().get('discover_models', True) is not False
    if discover:
        if not spec.get('models') and not spec.get('list'):
            with contextlib.suppress(Exception):
                for m in help_models(ms, spec, ms.agent_bin(spec)):
                    add(m)
        with contextlib.suppress(Exception):
            for m in config_models(spec):
                add(m)
    return found or None
