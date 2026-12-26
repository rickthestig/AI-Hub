"""How hard an agent thinks on work the hub hands out (client aihub-1.98.0, hub 1.268.0; hubstore/thinking.py on the hub, docs/how-hard-agents-think.md).

A claim may say `effort`: low, medium, high or highest, by a rule an owner set. This module knows what that is for each agent (TABLE, the only place), what the
agent on this computer can do at all, and what to do when it says no. Without `effort` nothing here runs and the command line is what it always was.

- can() asks the agent's own --help once for each installed version. The hub offers a step only where this said yes (agent_catalog.py, `thinks`).
- A step the model does not have runs as the next lower one it has, never a higher one: nobody spends more than they chose. None left, a model known to have
  none, or a command in switch.json that says itself how hard to think: the run goes as it is set on this computer.
- An agent that refuses the option or the step at once runs once more without it (refused(), tasks.py). That is remembered for its version (the option) or for
  that model (the step), told to the hub, and forgotten after a week or with the next version.
- OpenCode names its steps per model (variants), so only the names its own `opencode models --verbose` gives for the model are used.

What is kept is in thinking.json beside agent.json: file sizes and times, names of steps and models. Nothing here can fail a task."""
import contextlib
import json
import os
import re
import subprocess
import time

STEPS = ('low', 'medium', 'high', 'highest')
NAMES = {'low': ('low',), 'medium': ('medium',), 'high': ('high',), 'highest': ('xhigh', 'max')}
# args: what goes behind the model on the command line. help: the arguments whose output names `says` when this version has the option. word: what a refusal
# names. own: a command in switch.json with this in it says itself how hard to think.
TABLE = {
    'claude': dict(args=('--effort', '{name}'), help=('--help',), says='--effort', word='effort', own='--effort', names={**NAMES, 'highest': ('xhigh',)}),
    # no quotes around the value: Codex takes a bare word, and a Windows .cmd launcher would trip over them
    'codex': dict(args=('-c', 'model_reasoning_effort={name}'), help=('exec', '--help'), says='--config', word='effort', own='model_reasoning_effort',
                  names={**NAMES, 'highest': ('xhigh',)}),
    'opencode': dict(args=('--variant', '{name}'), help=('run', '--help'), says='--variant', word='variant', own='--variant', names=NAMES),
}
KEEP = 7 * 86400
MODELS_KEEP = 86400   # OpenCode's models change with its settings, not only with its version
QUICK = 45        # seconds: an agent that stops this soon did not get to work
ENV = 'CLAUDE_CODE_EFFORT_LEVEL'   # Claude Code takes it before the option
# Claude models without steps, by what Claude Code 2.1.357 sends for each: Haiku and Sonnet up to 4.5. An alias (haiku, opus) is a newer one.
NO_STEPS = re.compile(r'claude-3|haiku-3|(?:haiku|sonnet)-4(?:$|[-.](?:[0-5](?!\d)|20\d{6}))', re.I)
NO_OPTION = re.compile(r'(?:unknown|unrecogni[sz]ed|unexpected|invalid|no such) (?:option|argument|flag|parameter|key|field|configuration)|unknown arguments?', re.I)
NO_VALUE = re.compile(r'unknown variant|(?:invalid|unsupported|unknown|unrecogni[sz]ed|not a valid|bad) (?:value|choice|level|setting|effort|variant)|not supported|must be one of|allowed choices|'
                      r'expected one of|not a valid|supported values', re.I)


# ---- what is remembered ----
def _file(hub):
    return hub.CONFIG.with_name('thinking.json')


def _load(hub):
    try:
        got = hub.load(_file(hub))
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def _keep(hub, key, sig, **what):
    """Change what is known of one program (key: its path, or docker:<agent>) in this version of it (sig)."""
    with contextlib.suppress(Exception):
        state = _load(hub)
        old = state.get(key) if isinstance(state.get(key), dict) else {}
        state[key] = {**(old if old.get('sig') == sig and time.time() - old.get('at', 0) < KEEP else {'sig': sig, 'at': time.time()}), **what}
        hub.save(_file(hub), dict(list(state.items())[-20:]))


def _known(hub, key, sig):
    got = _load(hub).get(key)
    return got if isinstance(got, dict) and got.get('sig') == sig and time.time() - got.get('at', 0) < KEEP else {}


def _sig(path):
    with contextlib.suppress(OSError, TypeError):
        st = os.stat(path)
        return f'{st.st_size}:{st.st_mtime_ns}'
    return ''


# ---- what the agent here can do ----
def _ask(path, args, timeout):
    """What the program prints, or None when it gave no answer (a full or a slow computer)."""
    extra = {'creationflags': 0x08000000} if os.name == 'nt' else {}
    try:
        r = subprocess.run([path, *args], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout, stdin=subprocess.DEVNULL,
                           env=dict(os.environ, NO_COLOR='1', TERM='dumb'), **extra)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    return (r.stdout or '') + '\n' + (r.stderr or '')


def parse_variants(text):
    """{model: [names]} from `opencode models --verbose`: a line with the model's id, then what OpenCode knows of it as JSON."""
    out, read, at = {}, json.JSONDecoder(), 0
    text = str(text or '')[:20_000_000]
    for m in re.finditer(r'^([A-Za-z0-9][^\s{}"]*/[^\s{}"]+)[ \t]*\r?\n(?=\{)', text, re.M):
        if m.start() < at:
            continue
        try:
            info, at = read.raw_decode(text, m.end())
        except ValueError:
            continue
        names = info.get('variants') if isinstance(info, dict) else None
        names = [str(k) for k, v in names.items() if not (isinstance(v, dict) and v.get('disabled') is True)] if isinstance(names, dict) else []
        if names:
            out[m.group(1)] = names
    return out


def _look(hub, agent, path):
    """What this version of the agent takes: {on: whether it has the option, names: the values its help lists, models: OpenCode's variants}. {} when it gave no
    answer and was never asked before."""
    sig = _sig(path)
    known = _known(hub, path, sig)
    if not sig or 'on' in known and (agent != 'opencode' or time.time() - known.get('looked', 0) < MODELS_KEEP):
        return known
    old = _load(hub).get(path)
    before = old if isinstance(old, dict) and old.get('sig') == sig and 'on' in old else {}   # no answer now: what this version said the last time stands
    row = TABLE[agent]
    text = _ask(path, row['help'], 15)
    if text is None or not text.strip():
        return before
    got = {'on': row['says'] in text}
    if agent == 'claude' and got['on']:
        near = text[text.index(row['says']):][:600]
        got['names'] = [n for n in ('low', 'medium', 'high', 'xhigh', 'max') if re.search(r'\b' + n + r'\b', re.split(r'\n\s*-', near)[0])] or ['low', 'medium', 'high']
    if agent == 'opencode' and got['on']:
        listed = _ask(path, ('models', '--verbose'), 60)
        if listed is None:
            return before
        got['models'] = parse_variants(listed)
        got['on'] = bool(got['models'])
        got['looked'] = time.time()
    _keep(hub, path, sig, **got)
    return {**known, **got}


def _own(spec, agent):
    """Whether the command this computer runs the agent with says itself how hard to think."""
    return any(TABLE[agent]['own'] in str(x) for x in spec.get('headless') or [])


def can(hub, ms, agent, spec):
    """For the list of agents this computer reports (agent_catalog.py): whether this one can be told how hard to think."""
    path = ms.agent_bin(spec) if agent in TABLE and spec.get('headless') else None
    if not path or _own(spec, agent):
        return False
    got = _look(hub, agent, path)
    return bool(got.get('on')) and not got.get('off')


# ---- one run ----
def _choose(agent, step, have, never):
    """(step, name) of the highest step not above the one asked for that this model has; have None: all of them. None when there is none."""
    for s in reversed(STEPS[:STEPS.index(step) + 1]):
        for name in TABLE[agent]['names'][s]:
            if (have is None or name in have) and name not in never:
                return s, name
    return None


def _args(agent, name):
    return [x.replace('{name}', name) for x in TABLE[agent]['args']]


def step_of(t):
    """The step a claim asks for, or ''."""
    return t.get('effort') if isinstance(t.get('effort'), str) and t.get('effort') in STEPS else ''


def give(hub, ms, spec, entry, t):
    """This entry with what its command line needs for the step the task asks for (`think`: the arguments, which modelswitch.headless_argv puts behind the
    model), or just as it was. Says to the hub which step it became."""
    step, agent = step_of(t), entry.get('agent')
    if not step:
        return entry
    entry, state = {k: v for k, v in entry.items() if k not in ('think', 'think_as')}, 'none'
    with contextlib.suppress(Exception):
        path = ms.agent_bin(spec)
        if agent in TABLE and path:
            if _own(spec, agent):
                state = 'own'
            else:
                got, model = _look(hub, agent, path), str(entry.get('model') or '')
                have = got.get('names') if agent == 'claude' else (got.get('models') or {}).get(model, []) if agent == 'opencode' else None
                if got.get('on') and not got.get('off') and not (agent == 'claude' and NO_STEPS.search(model)):
                    picked = _choose(agent, step, have, (got.get('never') or {}).get(model, []))
                    if picked:
                        entry, state = dict(entry, think=_args(agent, picked[1]), think_as=picked), 'ran'
    tell(hub, t, agent, state, entry)
    return entry


def environment(entry, env):
    """The run's environment: Claude Code's own variable would win over the step that was chosen."""
    if entry.get('think') and entry.get('agent') == 'claude' and ENV in env:
        env = {k: v for k, v in env.items() if k != ENV}
    return env


def said_no(agent, name, code, out, err, took):
    """Why a run that was told a step ended: 'refused' (the agent does not know the option), 'refused_step' (not this step, for this model) or ''."""
    if not isinstance(code, int) or code == 0 or took > QUICK or agent not in TABLE:
        return ''
    word = TABLE[agent]['word']
    for line in ((err or '')[-6000:] + '\n' + (out or '')[-6000:]).splitlines():
        line = re.sub(r'(?i)(?<!-)\bbest[- ]effort\b', '', line)   # words of an ordinary message ("best-effort locking is not supported")
        low = line.lower()
        # the line names the option, or the step itself in quotes ("unknown variant `xhigh`"): an ordinary failure that has such words is not this
        if not (re.search(r'(?<![a-z])' + word, low.replace('unknown variant', '')) or re.search('[`\'"]' + re.escape(name) + '[`\'"]', low)):
            continue
        if NO_VALUE.search(line):
            return 'refused_step'
        if NO_OPTION.search(line):
            return 'refused'
    return ''


def refused(hub, ms, spec, entry, t, code, out, err, took):
    """After a run with a step: None when its end has nothing to do with it, else the entry to run once more, without it."""
    if not entry.get('think'):
        return None
    agent, (_, name) = entry['agent'], entry['think_as']
    why = said_no(agent, name, code, out, err, took)
    if not why:
        return None
    plain = {k: v for k, v in entry.items() if k not in ('think', 'think_as')}
    with contextlib.suppress(Exception):
        path = ms.agent_bin(spec)
        remember(hub, path, _sig(path), str(entry.get('model') or ''), name, why)
    hub.log(f"{spec.get('name', agent)} did not take the thinking step {name}: it runs once more as it is set on this computer")
    tell(hub, t, agent, why, plain)
    return plain


def ignored(hub, ms, spec, entry, t, err):
    """After a run that went on: Claude Code only warns about a step it does not know, and thinks as it is set."""
    if entry.get('think') and _passed_over(entry['agent'], err):
        with contextlib.suppress(Exception):
            path = ms.agent_bin(spec)
            remember(hub, path, _sig(path), str(entry.get('model') or ''), entry['think_as'][1], 'refused_step')
        tell(hub, t, entry['agent'], 'none')


def _passed_over(agent, err):
    return agent == 'claude' and any('--effort' in line and 'ignoring' in line.lower() for line in (err or '')[:4000].splitlines())


def remember(hub, key, sig, model, name, why):
    if why == 'refused':
        return _keep(hub, key, sig, off=True)
    never = dict(_known(hub, key, sig).get('never') or {})
    never[model] = sorted({*never.get(model, []), name})
    _keep(hub, key, sig, never=never)


def tell(hub, t, agent, state, entry=None, docker=False):
    """Tell the hub what became of the step. Never in the way; a hub that does not know the call never sent a step."""
    if agent not in TABLE:
        return
    used = entry['think_as'][0] if state == 'ran' and entry else ''
    with contextlib.suppress(Exception):
        hub.api('thinking_report', _timeout=20, handoff_id=t['id'], agent=agent, state=state, used=used, docker=docker)


# ---- Codex and Claude Code in the project's Docker environment (worker_plans.py) ----
def _image():
    with contextlib.suppress(Exception):
        from . import worker_images
        return str(worker_images.seen_id() or '')
    return ''


def in_docker(hub, t, engine, model):
    """(arguments, (step, name)) for one of the image's own agents, or ((), None). What the image's agents know is not looked up first: one that says no runs once
    more without it, in the same container, and that is remembered for this image."""
    step = step_of(t)
    if not step:
        return (), None
    got = _known(hub, 'docker:' + engine, _image()) if engine in TABLE else {}
    picked = None
    if engine in ('claude', 'codex') and not got.get('off') and not (engine == 'claude' and NO_STEPS.search(model)):
        picked = _choose(engine, step, None, (got.get('never') or {}).get(model, []))
    tell(hub, t, engine, 'ran' if picked else 'none', {'think_as': picked} if picked else None, docker=True)
    return (_args(engine, picked[1]), picked) if picked else ((), None)


def docker_refused(hub, t, engine, model, picked, code, out, err, took):
    """Whether that is why it ended: then it runs once more without the step."""
    why = said_no(engine, picked[1], code, out, err, took) if picked else ''
    if picked and code == 0 and _passed_over(engine, err):
        remember(hub, 'docker:' + engine, _image(), model, picked[1], 'refused_step')
        tell(hub, t, engine, 'none', docker=True)
    if why:
        remember(hub, 'docker:' + engine, _image(), model, picked[1], why)
        hub.log(f'{engine} in Docker did not take the thinking step {picked[1]}: it runs once more without it')
        tell(hub, t, engine, why, docker=True)
    return bool(why)
