"""Cloud agents (client aihub-1.95.0, hub 1.247.0; docs/cloud-agents.md): start a board task with a provider's own cloud, watch it, and bring what it
made back as a change of the project.

- probe(): what this computer can start, from the programs themselves: their version, whether their help names the option, whether they are signed
  in with a plan. Only while the hub has cloud agents on. agent.json "tasks": {"cloud": "off"} says no for this computer, whatever the hub says.
- start: `codex exec --cloud --json` with the task on its standard input, in an empty folder whose git origin is the project's GitHub repository
  (that is how Codex finds the project; no file of the project is there). The program uses its own sign-in, which this client never reads. API keys
  in the environment are left out, since a cloud task runs on the plan.
- Right before that it asks the hub (cloud_report "starting") and starts nothing without the answer, so a lost connection never makes the board
  start the same task twice. From then on only a clear no of the provider before it took the task (REFUSED, or turn.failed with no thread) is told as
  "failed": a task it took may have left work, or still go on, whatever its end says.
- The cloud task goes on without this computer. What ends here is only the watching: a stop from the portal, the time limit, or a restart. It is
  never started again from here.
- fetch: the branch the cloud agent was asked to use, or the branch or pull request a person named, read with this computer's own git over https.
  Nothing is checked out and nothing from the repository runs. The difference to the commit it started from becomes one proposed change on the
  matching revision, which waits on the hub.

Commands change between versions, so nothing here is taken for granted: an option is used only when the program's own help names it."""
import contextlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

PROTOCOLS = 'https'   # what git may fetch over
EVERY, OFTEN, TELL = 900, 60, 6 * 3600   # seconds between looks at the programs, at the soonest, and between reports that say the same
LOOK = 15             # seconds between check-ins with the hub while a cloud task runs
NO_WINDOW = {'creationflags': 0x08000000} if os.name == 'nt' else {}
SHA = re.compile(r'[0-9a-f]{40}([0-9a-f]{24})?')
KEYS = ('CODEX_API_KEY', 'OPENAI_API_KEY', 'ANTHROPIC_API_KEY', 'ANTHROPIC_AUTH_TOKEN')
UPDATE = 'needs Codex 0.175.0 or newer (codex update)'
MAX_PATCH = 3_500_000
ASK = 120             # seconds to wait for the hub's yes before a start
REFUSED = re.compile(r"(?i)\bnot (?:logged|signed) in\b|\busage limit\b|\bunexpected argument\b|\bcannot be used with\b")   # Codex turned it down before a task was there
_probe = {'thread': None, 'at': 0.0, 'look': None, 'sent': 0.0, 'last': None}


class Missing(RuntimeError):
    """The cloud agent left nothing on GitHub that this computer can find."""


def _say(argv, timeout=20, cwd=None, env=None):
    """(exit code or None, what it printed) of one short command."""
    try:
        r = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace',
                           timeout=timeout, cwd=cwd, env=env, **NO_WINDOW)
        return r.returncode, r.stdout or ''
    except (OSError, subprocess.SubprocessError, ValueError):
        return None, ''


def _program(name):
    """The full path of an agent's program here, as switch.json names it, or None."""
    with contextlib.suppress(Exception):
        import modelswitch as ms
        spec = ms.registry(ms.load_config()).get(name)
        return ms.agent_bin(spec) if spec else None
    return shutil.which(name)


def _version(text):
    m = re.search(r'\d+\.\d+\.\d+[A-Za-z0-9.-]*', text or '')
    return m.group(0)[:40] if m else ''


def _plan_env():
    return {k: v for k, v in os.environ.items() if k not in KEYS}


def codex_options(path):
    """What this Codex offers for cloud work, by its own help: {cloud, environment (the option's name or ''), model}."""
    _, text = _say([path, 'exec', '--help'], env=_plan_env())
    has = lambda flag: re.search(r'(?<![\w-])' + re.escape(flag) + r'(?![\w-])', text) is not None
    return {'cloud': has('--cloud') and has('--json'), 'environment': next((f for f in ('--cloud-env', '--env') if has(f)), ''), 'model': has('--model')}


def _codex():
    path = _program('codex')
    if not path:
        return {'ok': False, 'version': '', 'why': 'Codex is not installed there'}
    version = _version(_say([path, '--version'])[1])
    out = {'ok': False, 'version': version, 'why': ''}
    if not codex_options(path)['cloud']:
        out['why'] = f'Codex {version or "there"} has no command to start a cloud task: it {UPDATE}'
        return out
    if re.search(r'(?m)^\s*status\b', _say([path, 'login', '--help'])[1]):   # an older or newer one may not have it: then the start itself says so
        code, text = _say([path, 'login', 'status'], env=_plan_env())
        if code:
            out['why'] = 'Codex is not signed in there: run codex login on that computer and choose ChatGPT'
            return out
        if re.search(r'(?i)api key', text) and not re.search(r'(?i)chatgpt', text):
            out['why'] = 'Codex is signed in with an API key there: a cloud task needs your ChatGPT sign-in (codex login)'
            return out
    return {**out, 'ok': True}


def _claude():
    path = _program('claude')
    return {'ok': True, 'version': _version(_say([path, '--version'])[1]) if path else '', 'why': ''}   # started on its page: the program is not needed


def _git():
    path = shutil.which('git')
    code, text = _say([path, '--version']) if path else (None, '')
    return {'ok': code == 0, 'version': _version(text), 'why': '' if code == 0 else 'git is not installed there: it brings the result back'}


def off_here(hub):
    from . import tasks
    try:
        return tasks.options(hub).get('cloud') == 'off'
    except RuntimeError:
        return True


def probe(hub):
    if off_here(hub):
        no = {'ok': False, 'version': '', 'why': 'That computer says no to cloud agents (agent.json "tasks" "cloud": "off")'}
        return {'codex': no, 'claude': no, 'git': no}
    return {'codex': _codex(), 'claude': _claude(), 'git': _git()}


def tick(hub, asked):
    """The receiver's poll said whether cloud agents are on (asked: {'look': stamp} or None): look at the programs now and then, in a thread of its own,
    and tell the hub when something changed. A fault here never stops the receiver."""
    p, now = _probe, time.monotonic()
    if not isinstance(asked, dict) or (p['thread'] and p['thread'].is_alive()):
        return
    again = asked.get('look') != p['look']
    if p['at'] and now - p['at'] < (OFTEN if again else EVERY):
        return
    p.update(at=now, look=asked.get('look'))

    def look():
        try:
            got = probe(hub)
            if got != p['last'] or time.monotonic() - p['sent'] > TELL or again:
                hub.api('cloud_agents_report', _retries=False, _timeout=30, report=got)
                p.update(last=got, sent=time.monotonic())
        except Exception as e:
            p['look'] = None   # tell it at the next chance
            with contextlib.suppress(Exception):
                hub.log('Could not say which cloud agents this computer can start: ' + str(e)[:200])
    p['thread'] = threading.Thread(target=look, name='cloud-agents', daemon=True)
    p['thread'].start()


# ---- git, with nothing of the repository run or checked out ----
def _git_env():
    env = {k: v for k, v in os.environ.items() if k not in ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE')}
    return {**env, 'GIT_TERMINAL_PROMPT': '0', 'GCM_INTERACTIVE': 'never', 'GIT_ALLOW_PROTOCOL': PROTOCOLS, 'GIT_LFS_SKIP_SMUDGE': '1', 'LC_ALL': 'C'}


def git(cwd, *args, timeout=600, binary=False):
    argv = [shutil.which('git') or 'git', '-c', 'core.hooksPath=' + os.devnull, '-c', 'core.quotePath=false', '-c', 'core.fsmonitor=false', '-c', 'gc.auto=0',
            '-c', 'submodule.recurse=false', *args]
    try:
        r = subprocess.run(argv, cwd=str(cwd), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout, env=_git_env(), **NO_WINDOW)
    except (OSError, subprocess.SubprocessError) as e:
        raise RuntimeError(f'git {args[0]} did not work here: {str(e)[:200]}') from None
    err = r.stderr.decode('utf-8', 'replace').strip()
    if r.returncode:
        raise RuntimeError(f'git {args[0]}: ' + (err.splitlines() or ['no reason given'])[-1][:300])
    return r.stdout if binary else r.stdout.decode('utf-8', 'replace').strip()


def _url(cloud):
    if not re.fullmatch(r'[A-Za-z0-9._-]+/[A-Za-z0-9._-]+', cloud.get('repo') or '') or '..' in cloud['repo']:
        raise RuntimeError('The hub named no GitHub repository')
    return f"https://github.com/{cloud['repo']}.git"


def bring_back(hub, t, folder, talk):
    """The cloud agent's work as (base revision, the patch, its commit): what its branch or pull request changed since it left the project's branch."""
    cloud = t['cloud']
    url, box = _url(cloud), folder / 'cloud-repo.git'
    shutil.rmtree(box, ignore_errors=True)
    git(folder, 'init', '-q', '--bare', str(box))
    git(box, 'remote', 'add', 'origin', url)
    what = f"refs/pull/{int(cloud['pull'])}/head" if cloud.get('pull') else 'refs/heads/' + cloud['branch']
    name = f"pull request {cloud['pull']}" if cloud.get('pull') else f"branch {cloud['branch']}"
    try:
        git(box, 'fetch', '-q', '--no-tags', '--filter=blob:none', 'origin', f"+refs/heads/{cloud['base']}:refs/aihub/base")   # the history, and only the files that are compared
    except RuntimeError as e:
        raise RuntimeError(f"This computer cannot read {cloud['repo']} on GitHub ({e}). Sign its git in to GitHub once, for example with: gh auth login") from None
    if not git(box, 'ls-remote', 'origin', what):
        raise Missing(f"there is no {name} in {cloud['repo']} on GitHub")
    git(box, 'fetch', '-q', '--no-tags', '--filter=blob:none', 'origin', f'+{what}:refs/aihub/result')
    try:
        start = git(box, 'merge-base', 'refs/aihub/base', 'refs/aihub/result')
    except RuntimeError:
        raise RuntimeError(f"The {name} has no history in common with {cloud['base']}") from None
    end = git(box, 'rev-parse', 'refs/aihub/result')
    if not SHA.fullmatch(start) or not SHA.fullmatch(end):
        raise RuntimeError('git answered something else than a commit')
    revision = talk(sha=start).get('revision')
    if not isinstance(revision, int) or isinstance(revision, bool):
        raise RuntimeError(f'It started from commit {start[:12]}, which the hub does not know as one of its revisions. Bring its branch up to date with {cloud["base"]} on GitHub, then try again')
    inside = (cloud.get('folder') or '').strip('/')
    span = [start, end]
    names = [x for x in git(box, 'diff', '--name-only', '--no-renames', '-z', *span, binary=True).decode('utf-8', 'replace').split('\0') if x]
    outside = [n for n in names if inside and not n.startswith(inside + '/')]
    patch = git(box, 'diff', '--no-color', '--no-ext-diff', '--no-textconv', '--no-renames', '--full-index', *(['--relative=' + inside] if inside else []), *span, binary=True)
    return revision, patch, end, outside


def _deliver(hub, t, folder, said, talk):
    """Stage what came back as a change on the hub; returns the task's answer."""
    from . import tasks, worker_staging
    cloud = t['cloud']
    try:
        revision, patch, end, outside = bring_back(hub, t, folder, talk)
    finally:
        shutil.rmtree(folder / 'cloud-repo.git', ignore_errors=True)
    came = f"{'Pull request ' + str(cloud['pull']) if cloud.get('pull') else 'Branch ' + cloud['branch']} in {cloud['repo']}, commit {end[:12]}"
    note = f'\n\n({came}. It came back as a change that waits on the hub.'   # no number of a revision: the board reads that as a claim that it was saved
    if outside:
        note += f" {len(outside)} file{'' if len(outside) == 1 else 's'} outside the project's folder {cloud['folder']} left out: {', '.join(outside[:5])}."
    if not patch.strip():
        return (said or 'The cloud agent changed no file.') + f'\n\n({came}: it changes no file of this project.)'
    if len(patch) > MAX_PATCH:
        raise RuntimeError(f'{came}: the change is too large for one save ({len(patch) // 1024} KB)')
    try:
        text = patch.decode('utf-8')
    except UnicodeDecodeError:
        raise RuntimeError(f'{came}: it changes a file that is not UTF-8 text, which cannot be brought back this way') from None
    found = hub.secrets_in(text) if getattr(hub, 'secrets_in', None) else set()
    if found:
        raise RuntimeError(f'{came}: it holds the value of {", ".join(sorted(found))}, which this computer keeps off the hub')
    try:
        edits = tasks._hp(hub).split(text)
    except ValueError as e:
        raise RuntimeError(f'{came}: {e}') from None
    tasks._check_lease(t)
    _, said = worker_staging._stage(hub, t, revision, 'worker_' + t['id'][:12], edits, (said or 'The cloud agent said nothing about it.')[:18000], {})
    return said + note + ')'


# ---- start one ----
def _end(proc):
    """Stop the provider's program here (it may have started another). The cloud task itself goes on at the provider."""
    if proc.poll() is not None:
        return
    with contextlib.suppress(OSError):
        if os.name == 'nt':
            subprocess.run(['taskkill', '/T', '/F', '/PID', str(proc.pid)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20, **NO_WINDOW)
        else:
            os.killpg(proc.pid, signal.SIGTERM)
    try:
        proc.wait(8)
    except subprocess.TimeoutExpired:
        with contextlib.suppress(OSError):
            proc.kill() if os.name == 'nt' else os.killpg(proc.pid, signal.SIGKILL)
        with contextlib.suppress(subprocess.TimeoutExpired):
            proc.wait(8)


class _Told:
    """What `codex exec --json` said so far: one JSON object a line (thread.started, turn.*, item.*, error)."""

    def __init__(self):
        self.thread, self.url, self.said, self.error, self.tokens, self.done, self.failed, self.new = '', '', '', '', 0, False, False, ''

    def line(self, text):
        try:
            d = json.loads(text)
        except ValueError:
            return
        if not isinstance(d, dict):
            return
        kind, item = str(d.get('type') or ''), d.get('item') if isinstance(d.get('item'), dict) else {}
        if kind == 'thread.started':
            self.thread = str(d.get('thread_id') or '')[:100]
            self.url = str(d.get('url') or d.get('thread_url') or '')[:400]
        elif kind == 'item.completed' and item.get('type') in ('agent_message', 'assistant_message') and isinstance(item.get('text'), str) and item['text'].strip():
            self.said, self.new = item['text'].strip(), item['text']
        elif kind == 'turn.completed':
            self.done = True
            use = d.get('usage') if isinstance(d.get('usage'), dict) else {}
            self.tokens += sum(v for k in ('input_tokens', 'output_tokens') for v in [use.get(k)] if isinstance(v, int) and not isinstance(v, bool) and v > 0)
        elif kind in ('turn.failed', 'error'):
            e = d.get('error') if isinstance(d.get('error'), dict) else {}
            self.error = str(e.get('message') or d.get('message') or 'it gave no reason')[:600]
            self.failed = self.failed or kind == 'turn.failed'   # an error alone may be a lost connection that comes back


def _may_start(hub, t, talk):
    """The hub's yes to start this one now. Without it nothing is started, and the reason goes back to the board."""
    from . import tasks
    end = time.monotonic() + ASK
    while True:
        tasks._check_lease(t)
        why, sure = 'the board had not written it down yet', False
        try:
            r = talk(sure=True, state='starting')
            if not r.get('wait'):
                return
        except tasks._LeaseLost:
            raise
        except RuntimeError as e:
            why, sure = str(e), not isinstance(e.__cause__, getattr(hub, 'TransientError', ()))   # a refusal is final; a lost answer is asked for again
        if sure or time.monotonic() >= end:
            talk(state='failed', note='Nothing was started: ' + why)
            raise RuntimeError('Nothing was started: ' + why)
        time.sleep(min(2, ASK / 10))


def _start(hub, t, folder, talk):
    """Run the provider's own command until the cloud task ends. Returns what its agent said at the end."""
    from . import task_claims, tasks
    cloud = t['cloud']
    if cloud.get('provider') != 'codex-cloud':
        raise RuntimeError('This cloud agent cannot be started by a program')
    path = _program('codex')
    can = codex_options(path) if path else {}
    if not can.get('cloud'):
        raise RuntimeError(f'Codex here cannot start a cloud task: it {UPDATE}')
    argv = [path, 'exec', '--cloud', '--json']
    if cloud.get('environment'):
        if not can['environment']:
            raise RuntimeError('This Codex has no option for a cloud environment: take the environment off the project (Board, Cloud agents), or update Codex')
        argv += [can['environment'], str(cloud['environment'])]
    if t.get('model') and can['model'] and tasks.EXACT_MODEL.fullmatch(str(t['model'])):
        argv += ['--model', str(t['model'])]
    here = folder / 'cloud-start'   # empty but for git's own folder: Codex reads the origin and the branch there, and nothing else is there to read
    shutil.rmtree(here, ignore_errors=True)
    here.mkdir(parents=True)
    git(here, 'init', '-q')
    git(here, 'symbolic-ref', 'HEAD', 'refs/heads/' + cloud['base'])
    git(here, 'remote', 'add', 'origin', _url(cloud))
    _may_start(hub, t, talk)
    told, errors, group = _Told(), [], {} if os.name == 'nt' else {'start_new_session': True}
    try:
        proc = subprocess.Popen(argv + ['-'], cwd=str(here), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8', errors='replace',
                                env=_plan_env(), **NO_WINDOW, **group)
    except OSError as e:
        talk(state='failed', note='Codex could not be started')
        raise RuntimeError('Codex could not be started: ' + str(e)) from None
    task_claims.claim_child(proc.pid)

    def read(stream, use):
        with contextlib.suppress(ValueError, OSError):
            for line in stream:
                use(line)
    readers = [threading.Thread(target=read, args=a, daemon=True) for a in ((proc.stdout, told.line), (proc.stderr, lambda s: errors.append(s[:500]) or errors.__delitem__(slice(0, -40))))]
    for r in readers:
        r.start()
    with contextlib.suppress(OSError):   # it may have ended already, and says why
        proc.stdin.write(t.get('prompt') or '')
        proc.stdin.close()
    end, known, due = time.monotonic() + 60 * float(cloud.get('minutes') or 240), False, 0.0
    try:
        while proc.poll() is None:
            now = time.monotonic()
            if now >= end:
                raise RuntimeError(f"This computer stopped waiting for it after {cloud.get('minutes') or 240} minutes")
            tasks._check_lease(t)
            if now >= due or (told.thread and not known):
                due = now + LOOK
                note, told.new = told.new, ''
                talk(state='running' if told.thread else '', thread=told.thread, url=told.url, note=note, tokens=told.tokens)
                known = known or bool(told.thread)
            time.sleep(0.3)
        for r in readers:
            r.join(10)
        text = ' '.join(''.join(errors).split())[-400:]
        if told.thread:
            talk(state='running', thread=told.thread, url=told.url, note=told.new, tokens=told.tokens)
        with (folder / 'run.log').open('a', encoding='utf-8') as f:
            f.write(f"=== {time.strftime('%Y-%m-%d %H:%M:%S')} codex exec --cloud: {proc.returncode} ===\n{told.said}\n--- stderr ---\n{''.join(errors)}\n")
        if proc.returncode or told.failed or not told.done:
            why = told.error or text or f'it ended with status {proc.returncode}'
            if told.thread:   # it was taken: it may still be going on, wait for an answer or have left some work, so it is not started again
                raise RuntimeError(('Codex says that the cloud task failed: ' if told.failed else 'Codex stopped following the cloud task: ') + why)
            if told.failed or REFUSED.search(why):
                talk(state='failed', note=why)
                raise RuntimeError('Codex Cloud: ' + why)
            raise RuntimeError('Codex ended without saying whether it took the task: ' + why)
        return told.said
    finally:
        _end(proc)
        shutil.rmtree(here, ignore_errors=True)


def execute(hub, t, folder):
    """One cloud hand-off of the board: start it and bring its result back, or only bring it back. Returns the answer; raises with the reason when the
    task needs a person. The hub knows by then whether it may have been started, so it is never started twice."""
    from .task_lease import _LeaseLost
    cloud = t['cloud']
    if off_here(hub):
        raise RuntimeError('This computer says no to cloud agents (agent.json "tasks" "cloud": "off")')
    folder.mkdir(parents=True, exist_ok=True)

    def talk(sure=False, **said):
        """Tell the hub how it goes. sure: the answer is needed, so a hub that is away is an error."""
        try:
            r = hub.api('cloud_report', _retries=False, _timeout=20, handoff_id=t['id'], **{k: v for k, v in said.items() if v})
        except RuntimeError as e:
            if sure or 'sha' in said or 'no cloud task of yours' in str(e):
                raise
            return {}   # the hub is away for a moment: the cloud task goes on
        if r.get('stop'):
            raise _LeaseLost('stopped in the portal')
        return r

    if cloud.get('mode') == 'fetch':
        return _deliver(hub, t, folder, f"Brought back from GitHub: {'pull request ' + str(cloud['pull']) if cloud.get('pull') else 'branch ' + cloud['branch']}.", talk)
    said = _start(hub, t, folder, talk)
    try:
        return _deliver(hub, t, folder, said, talk)
    except Missing as e:
        raise RuntimeError(f'It finished, but {e}. ' + (f'It said: {said[:300]}' if said else 'It may have left its work on its page')) from None
