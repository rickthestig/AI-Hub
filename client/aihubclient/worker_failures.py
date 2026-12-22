"""Why an OpenCode board attempt failed, said safely: the gateway's diagnostics, the end of OpenCode's error stream and of Compose's output (the
session password taken out, any line that names a credential withheld), and a copy kept in the task's failed-run folder for this account
only. Part of project_worker.py until client aihub-1.57.0; project_worker.py still offers every name below."""
import contextlib
import re
from pathlib import Path


def _usage(logs, limit):
    lines = logs.splitlines()
    if 'HUB_GATEWAY budget' in lines:
        return limit
    return min(limit, lines.count('HUB_GATEWAY accepted'))

def _gateway_summary(logs):
    events = [line[12:] for line in logs.splitlines()
              if re.fullmatch(r'HUB_GATEWAY (?:(?:upstream|local) [1-5]\d\d|budget|transport|malformed)',line)]
    if not events:
        return 'no gateway events captured'
    if 'budget' in events:
        return 'gateway request limit reached'
    upstream = [e for e in events if e.startswith('upstream ')]
    failures = [e for e in events if e in ('transport','malformed') or e.startswith('upstream ') and e!='upstream 200']
    return f'{len(upstream)} provider responses, last diagnostic: '+(failures or events)[-1]

TROUBLE = re.compile(r'upstream (?:40[1-4]|408|409|429|5\d\d)|transport|malformed')

def _provider_trouble(logs):
    """aihub-1.58.0: the gateway's last word when it shows the provider itself failed (payment, access, a missing model, a limit, an
    outage, a broken connection), which another provider may get round; '' otherwise, and always for the gateway's own request limit.
    aihub-1.61.1: the gateway's own "local NNN" lines are skipped. It prints one right after every failed provider answer, as it passes
    the error on to OpenCode ("upstream 402" then "local 402"), so reading the very last line missed every real Vibe 402."""
    events = [line[12:] for line in (logs or '').splitlines()
              if re.fullmatch(r'HUB_GATEWAY (?:(?:upstream|local) [1-5]\d\d|budget|transport|malformed)',line)]
    if not events or 'budget' in events:
        return ''
    provider = [e for e in events if not e.startswith('local ')]
    return provider[-1] if provider and TROUBLE.fullmatch(provider[-1]) else ''

# aihub-1.69.0 (hub 1.139.2): OpenCode does not always end its run when the provider refuses. After a Vibe Bridge 402 it sometimes sat for
# over half an hour with no further request, so the attempt never fell back. A refusal of payment or access (401 to 404) that nothing
# followed for STALL_HARD seconds, any other provider trouble for STALL_SOFT, or STREAK_MOST failed answers in a row stop the run.
# aihub-1.70.1 (hub 1.140.1): a 429 (a rate limit, or DeepRelay's allowance used up) is a refusal too. OpenCode retried one eleven times
# before giving up, so a refusal answered twice in a row now stops the run at once, and a lone 429 after STALL_LIMIT seconds.
HARD = re.compile(r'upstream (?:40[1-4]|429)')
LIMIT = re.compile(r'upstream 429')
STALL_HARD, STALL_SOFT, STALL_LIMIT, STREAK_MOST, STREAK_HARD = 60, 180, 20, 6, 2


def _stall_trouble(logs):
    """aihub-1.69.0: (the gateway's last word, seconds to wait with nothing new before stopping OpenCode) when its last provider event is
    trouble that no request followed; ('', 0) when a request is in flight, the last answer was good, or the gateway's own limit ended it."""
    events = [line[12:] for line in (logs or '').splitlines()
              if re.fullmatch(r'HUB_GATEWAY (?:(?:upstream|local) [1-5]\d\d|accepted|budget|transport|malformed)', line)]
    if 'budget' in events:
        return '', 0
    events = [e for e in events if not e.startswith('local ')]
    if not events or not TROUBLE.fullmatch(events[-1]):
        return '', 0
    streak = hard = 0
    for event in reversed(events):
        if event == 'accepted':
            continue
        if not TROUBLE.fullmatch(event):
            break
        streak += 1
        hard += hard == streak - 1 and bool(HARD.fullmatch(event))   # refusals in a row at the end
    if streak >= STREAK_MOST or hard >= STREAK_HARD:
        return events[-1], 0
    return events[-1], STALL_LIMIT if LIMIT.fullmatch(events[-1]) else STALL_HARD if HARD.fullmatch(events[-1]) else STALL_SOFT

# aihub-1.68.0 (hub 1.139.0): what Codex or Claude Code prints when the plan itself failed (its usage limit, a sign-in it refused, the
# service down), which another provider may get round. Each pattern gives a fixed reason, so nothing the program printed is passed on.
PLAN_TROUBLE = (
    (re.compile(r"usage limit|hit your limit|limit (?:has been )?reached|rate_limit_error|insufficient_quota|exceeded your current quota"
                r"|(?:api error|unexpected status|last status):? 429|credit balance is too low|out of credits", re.I), 'plan limit reached'),
    (re.compile(r"not logged in|please run /?login|(?:api error|unexpected status):? 40[13]|authentication_error|invalid api key"
                r"|token (?:has )?expired|refresh token", re.I), 'plan sign-in refused'),
    (re.compile(r"overloaded_error|\boverloaded\b|(?:api error|unexpected status|last status):? 5\d\d|stream disconnected before completion",
                re.I), 'plan service failed'),
)


def _plan_trouble(error, answer=''):
    """aihub-1.68.0: a fixed reason when the end of a Codex or Claude Code run shows its plan or service failed, '' otherwise."""
    tail = '\n'.join((str(error or '') + '\n' + str(answer or '')).splitlines()[-60:])[-6000:]
    for pattern, why in PLAN_TROUBLE:
        if pattern.search(tail):
            return why
    return ''

ASKED = 'cancelled a request for input this run cannot answer'   # aihub-1.54.4: what `opencode run --auto` prints when it asked

def _asked_after_finishing(code, error, out, review):
    """aihub-1.54.4: OpenCode ended with exit 1 only because it asked for a permission (a web search, on a Jobsite task) that an
    unattended run cannot give, after it had already written its patch. The work is whole, so it is staged as usual and the
    answer says what happened, rather than throwing the run away."""
    if code == 0 or review or type(code) is not int:
        return False
    tail = [line for line in str(error).strip().splitlines() if line.strip()][-1:]
    patch = Path(out)/'hub-changes.patch'
    return bool(tail) and ASKED in tail[0].lower() and patch.is_file() and not patch.is_symlink() and patch.stat().st_size > 0

class WorkerExit(RuntimeError):
    """Only bounded error categories and model names may be returned."""

def _failure(model, code, error, output=''):
    # Categorize locally. The CLI stream can include source, headers or secrets.
    # aihub-1.54.2: only the error stream and the very end of the output count. A long run's output holds
    # the model's own code and notes (a web app says "Forbidden" for its 403 page), which said nothing about
    # why OpenCode stopped.
    # aihub-1.54.4: the error stream also carries the tools' own output (diffs, source), so only its end counts too.
    text = (str(error)[-600:]+' '+str(output)[-600:]).lower()
    reason = 'worker exit'
    if str(code).startswith('stopped after'):   # aihub-1.54.1: the run hit its time limit; the output may still say 401 somewhere
        reason = 'time limit: '+str(code)
    elif ASKED in str(error)[-600:].lower():   # aihub-1.54.4: OpenCode asked for a permission nobody can give in an unattended run
        reason = 'asked for a permission the unattended run cannot give'
    else:
        for word,category in [(r'\bunauthorized\b','authentication'),(r'\b401\b','authentication'),
                              (r'\bforbidden\b','access denied'),(r'\b429\b','rate limit'),
                              (r'\bnot found\b','model or command unavailable'),(r'\btimeout\b','timeout'),
                              ('econnrefused','connection refused')]:
            if re.search(word, text) or re.search(word, str(code).lower()):
                reason = category
                break
    status = str(code) if type(code) is int else 'interrupted'
    return f'OpenCode task failed for {model} ({status}, {reason}). Inspect the retained checkout.'

SECRETISH = ('authorization', 'bearer ', 'api_key', 'apikey', 'api-key', 'token', 'password', 'secret', 'cookie', 'session=')

def _error_tail(hub, error, session, lines=30, width=240, most=3000):
    """aihub-1.54.4: the last lines OpenCode printed to its error stream, so the agent that tries the task next (and the person) can
    see why this try failed (Erek, Dec 15: agents should see their task failure logs). Only the end of the stream, each line cut
    short; the session password is taken out, and any line the hub's secret check flags or that names a credential is withheld."""
    secret = getattr(hub, 'secrets_in', lambda text: set())
    kept = []
    for line in [x for x in str(error or '').replace(session, '[session]').splitlines() if x.strip()][-lines:]:
        low = line.lower()
        kept.append('[line withheld]' if secret(line) or any(w in low for w in SECRETISH) else line[:width])
    text = '\n'.join(kept)[-most:]
    return '\n\nLast lines OpenCode printed (its error stream):\n' + text if text.strip() else ''

def _clean_tail(hub, text, session, lines=20, width=240, most=2000):
    """aihub-1.55.1: the last lines of some Docker output, cut short, with the session password taken out and any line that
    the hub's secret check flags or that names a credential withheld (as _error_tail does for OpenCode's own output)."""
    secret = getattr(hub, 'secrets_in', lambda text: set())
    kept = []
    for line in [x for x in str(text or '').replace(session, '[session]').splitlines() if x.strip()][-lines:]:
        low = line.lower()
        kept.append('[line withheld]' if secret(line) or any(w in low for w in SECRETISH) else line[:width])
    return '\n'.join(kept)[-most:]

def _startup_failure(hub, run, folder, up_out, up_err, session):
    """aihub-1.55.1: why `docker compose up` failed for a board attempt. Before this the client threw compose's own words away,
    so \"OpenCode stack failed to start\" said nothing about the cause (Jobsite tasks, Dec 15). Gathers compose's output, the
    containers' states and their last log lines (before the stack is taken down), keeps them in the task folder's failed-run
    (this account only) and returns a short, cleaned copy for the board."""
    parts = []
    said = _clean_tail(hub, str(up_err or '') + '\n' + str(up_out or ''), session)
    if said.strip():
        parts.append('Compose said:\n' + said)
    with contextlib.suppress(RuntimeError, OSError):
        rc, states, _ = run(['ps', '-a', '--format', '{{.Service}} {{.State}} {{.Status}}'], 10)
        if rc == 0 and str(states).strip():
            parts.append('Containers:\n' + _clean_tail(hub, states, session, lines=6))
    with contextlib.suppress(RuntimeError, OSError):
        rc, logs, logerr = run(['logs', '--no-color', '--tail', '15', 'opencode', 'gateway'], 10)
        if rc == 0:
            text = _clean_tail(hub, str(logs or '') + '\n' + str(logerr or ''), session, lines=30)
            if text.strip():
                parts.append('Container logs (last lines):\n' + text)
    detail = '\n\n'.join(parts)
    if detail:
        with contextlib.suppress(OSError):
            keep = Path(folder)/'failed-run'
            keep.mkdir(mode=0o700, exist_ok=True)
            log = keep/'stack-startup.log'
            log.write_text(detail + '\n', encoding='utf-8')
            log.chmod(0o600)
    return detail[-1800:]

def _keep_failed_run(hub, folder, out, error, answer, session):
    """aihub-1.54.2: keep a failed run's output on this computer so the cause can be found later.

    Nothing here goes to the hub. The folder is the task's own folder beside the retained checkout,
    readable by this account only. The session password is taken out, and any line the hub's own
    secret check flags is withheld."""
    import shutil
    keep = Path(folder)/'failed-run'
    shutil.rmtree(keep, ignore_errors=True)
    keep.mkdir(mode=0o700)
    secret = getattr(hub, 'secrets_in', lambda text: set())
    def clean(text, tail=400):
        lines = str(text or '').replace(session, '[session]').splitlines()
        return '\n'.join('[line withheld]' if secret(line) else line for line in (lines[-tail:] if tail else lines))
    log = keep/'opencode-output.log'
    log.write_text('--- error stream (last 400 lines) ---\n'+clean(error)+'\n--- output (last 400 lines) ---\n'+clean(answer)+'\n',
                   encoding='utf-8')
    log.chmod(0o600)
    for name in ('report.txt','hub-changes.patch','recovery.txt'):
        source = Path(out)/name
        if source.is_file() and not source.is_symlink():
            target = keep/name
            target.write_text(clean(source.read_text(encoding='utf-8',errors='replace'),0), encoding='utf-8')
            target.chmod(0o600)
    return keep
