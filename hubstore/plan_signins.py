"""Plan sign-ins for Codex and Claude Code in the OpenCode worker container (hub 1.137.0, client aihub-1.67.0; docs/plan-signins.md).

Erek, Dec 16: "Other agent containers like codex or Claude should be made or be able to add to the open code one so that it can use the other
models", "Can it be added to the opencode container?", "No I want to use subs instead of api keys".

The worker image (deploy/opencode/Dockerfile) carries the Codex CLI and Claude Code next to OpenCode. A board task whose model is one of
PLAN_MODELS runs that program in the same locked-down container, signed in with the account's own plan:

- Codex with a ChatGPT plan: the key file CODEX_AUTH_JSON holds the auth.json that `codex login` wrote (sign in with ChatGPT). Codex
  renews its sign-in now and then and writes the new one into auth.json; the old refresh token then stops working. So the receiver sends
  the renewed file back (plan_signin_return) and it becomes the next version of the key file, and only one board task at a time holds the
  file (a hold for that work, ended by the return or by the end of the claim): OpenAI's own advice for running Codex this way.
- Claude Code with a Claude plan: the key file CLAUDE_CODE_OAUTH_TOKEN holds the token `claude setup-token` prints. It is used only by
  Claude Code itself, never by OpenCode or anything that passes for Claude Code (Anthropic allows a plan in Claude Code and `claude -p`).
- An API key is the fallback for each (OPENAI_API_KEY for Codex, ANTHROPIC_API_KEY for Claude Code), used only when the plan's key file is
  not there.

The key files are the ones Settings, Infrastructure, OpenCode for board workers keeps (hubstore/opencode_setup.py): sealed, versioned,
fetched only by the hub account's computer for board work it holds, each fetch recorded. A key the hub does not hold may be kept on the
computer instead (aihub.py secrets set NAME). New tables only; plain SQL (SQLite and PostgreSQL).

Hub 1.140.0 (client aihub-1.70.0), Erek, Dec 16: "codex may need an auth code instead of the auth.json as when I relogged in it cleared the
old auth file". A copy of a computer's own auth.json shares that computer's ChatGPT session: signing out there (`codex logout` revokes the
session's tokens) or a renewal on either side leaves the other copy dead, and OpenAI's advice is one auth.json per runner, never the same
file on two machines. So the worker now gets a sign-in of its own: Settings, Infrastructure, OpenCode for board workers, "Sign in Codex with
a device code" asks one of the account's Docker worker computers to run `codex login --device-auth` in the worker image with an empty Codex
folder (task kind plan_login). The link and the one-time code show in the portal; the person opens the link on any device, signs in to
ChatGPT and types the code, and the auth.json that login wrote becomes the next version of CODEX_AUTH_JSON. That session belongs to the
worker alone: signing in or out of Codex on another computer no longer touches it. `aihub.py plan-login codex` does the same from a terminal."""
import json, re, secrets as _secrets, time

from hubstore.db import connect
from hubstore.policy import Forbidden
from hubstore import sealed
from hubstore.environments import PLAN_MODELS   # codex/default, claude/sonnet, claude/opus

ENGINES = {
    'codex': dict(label='Codex', plan='CODEX_AUTH_JSON', api='OPENAI_API_KEY', plan_label='ChatGPT plan', renews=True),
    'claude': dict(label='Claude Code', plan='CLAUDE_CODE_OAUTH_TOKEN', api='ANTHROPIC_API_KEY', plan_label='Claude plan', renews=False),
}
PLAN_NAMES = {e['plan'] for e in ENGINES.values()}
HOLD_MAX = 4 * 3600   # a hold ends with the claim's lease, and never lasts longer than this

with connect() as c:
    c.execute('''CREATE TABLE IF NOT EXISTS plan_signin_holds(account TEXT NOT NULL,name TEXT NOT NULL,handoff TEXT NOT NULL,device TEXT NOT NULL,
     since REAL NOT NULL,until REAL NOT NULL,PRIMARY KEY(account,name))''')


with connect() as c:   # hub 1.140.0: Codex sign-ins made on a worker computer with a device code
    c.execute('''CREATE TABLE IF NOT EXISTS plan_signin_logins(id TEXT PRIMARY KEY,account TEXT NOT NULL,engine TEXT NOT NULL,device TEXT NOT NULL,
     task TEXT NOT NULL DEFAULT '',state TEXT NOT NULL,url TEXT NOT NULL DEFAULT '',code TEXT NOT NULL DEFAULT '',message TEXT NOT NULL DEFAULT '',
     version INTEGER NOT NULL DEFAULT 0,created REAL NOT NULL,updated REAL NOT NULL,expires REAL NOT NULL)''')
    # hub 1.323.0: a plan's sign-in that its own service said is over (revoked, expired), by the version of the key file it was
    c.execute('''CREATE TABLE IF NOT EXISTS plan_signin_ended(account TEXT NOT NULL,name TEXT NOT NULL,version INTEGER NOT NULL,device TEXT NOT NULL,
     at REAL NOT NULL,PRIMARY KEY(account,name))''')

LOGIN_TTL = 20 * 60          # a device code lasts 15 minutes; the computer may take a few to pick the request up
LOGIN_OPEN = ('queued', 'waiting')
LOGIN_URL_RE = re.compile(r'https://auth\.openai\.com/[A-Za-z0-9/_.\-]{0,120}')   # the only links shown for a device sign-in
LOGIN_CODE_RE = re.compile(r'[A-Z0-9]{3,6}(?:-[A-Z0-9]{3,6}){1,2}')
REPORT_DAYS = 1              # a computer that reported its Docker worker this recently can be asked


def _engine(engine):
    if engine not in ENGINES:
        raise ValueError('engine: codex or claude')
    return ENGINES[engine]


def shape_problems(name, value):
    """What is wrong with a value for a plan's key file, from its shape alone ([] when it looks right). Nothing is tried live: using a
    ChatGPT or Claude sign-in anywhere but in Codex or Claude Code is what the plans' terms rule out, and a test renewal of a Codex sign-in
    would spend the refresh token the next task needs."""
    if name == 'CODEX_AUTH_JSON':
        try:
            data = json.loads(value)
        except ValueError:
            return ['CODEX_AUTH_JSON is the whole auth.json that `codex login` wrote (JSON); this is not JSON']
        if not isinstance(data, dict):
            return ['CODEX_AUTH_JSON is the whole auth.json that `codex login` wrote (a JSON object)']
        tokens = data.get('tokens')
        if isinstance(tokens, dict) and isinstance(tokens.get('refresh_token'), str) and tokens['refresh_token']:
            return []
        if isinstance(data.get('OPENAI_API_KEY'), str) and data['OPENAI_API_KEY']:
            return ['This auth.json holds an API key, not a ChatGPT sign-in: put the key in OPENAI_API_KEY instead, or run `codex login` '
                    'and choose Sign in with ChatGPT']
        return ['This auth.json has no ChatGPT sign-in (tokens.refresh_token): run `codex login`, choose Sign in with ChatGPT, then add '
                'the file it wrote (~/.codex/auth.json)']
    if name == 'CLAUDE_CODE_OAUTH_TOKEN':
        v = value.strip()
        if not v.startswith('sk-ant-oat') or any(ch.isspace() for ch in v) or len(v) < 40:
            return ['CLAUDE_CODE_OAUTH_TOKEN is the token `claude setup-token` prints (it starts with sk-ant-oat)']
        return []
    return []


def shape_test(name, value):
    """The test a new version of a plan's key file gets instead of the MCP tries (opencode_config_test.key_version_try)."""
    problems = shape_problems(name, value)
    return dict(ok=not problems, tried=0, problems=problems, warnings=[] if problems else
                ['Checked by its shape only: the hub never uses a plan sign-in itself'], at=time.time())


def _hold(c, account, name, h, device_id, now):
    """Take or keep the one hold on a renewing sign-in for this work. Returns None when taken, else (the other work, until when)."""
    row = c.execute('SELECT handoff,until FROM plan_signin_holds WHERE account=? AND name=?', (account, name)).fetchone()
    if row and row['handoff'] != h['id'] and row['until'] > now:
        other = c.execute('SELECT status,lease_until FROM prompt_handoffs WHERE id=?', (row['handoff'],)).fetchone()
        if other and other['status'] == 'claimed' and (not other['lease_until'] or other['lease_until'] > now):
            return row['handoff'], row['until']
    until = min(now + HOLD_MAX, h['lease_until'] or now + HOLD_MAX)
    c.execute('DELETE FROM plan_signin_holds WHERE account=? AND name=?', (account, name))
    c.execute('INSERT INTO plan_signin_holds(account,name,handoff,device,since,until) VALUES(?,?,?,?,?,?)',
              (account, name, h['id'], device_id, now, max(until, now + 60)))
    return None


def plan_signin_fetch(device_id, handoff_id: str, engine: str):
    """Device: the sign-in Codex or Claude Code uses for board work this computer holds: the plan's key file (CODEX_AUTH_JSON,
    CLAUDE_CODE_OAUTH_TOKEN), else the API key fallback (OPENAI_API_KEY, ANTHROPIC_API_KEY). Returns {engine, kind ('plan' or
    'api_key'), name, version, value}; {engine, busy: true, until} while another board task holds the Codex sign-in; {engine, ended: true,
    name, version, missing} when the plan's sign-in is over and nobody signed in again yet (hub 1.323.0: the API key is not used instead, as
    it costs money apart from the plan); or {engine, missing: [names]} when the hub holds neither (the computer's own secret store may)."""
    from hubstore.opencode_setup import _claimed, _device_account, key_version_for, _purpose
    if not device_id or device_id == 'web':
        raise Forbidden('plan_signin_fetch is for a computer key')
    e = _engine(engine)
    now = time.time()
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        h = _claimed(c, device_id, handoff_id)
        account = _device_account(c, device_id)
        for kind, name in (('plan', e['plan']), ('api_key', e['api'])):
            r = key_version_for(c, account, name)
            if not r:
                continue
            if kind == 'plan' and _ended(c, account, name, r['version']):
                return dict(engine=engine, ended=True, name=name, version=r['version'], missing=[name])
            if kind == 'plan' and e['renews']:
                busy = _hold(c, account, name, h, device_id, now)
                if busy:
                    return dict(engine=engine, busy=True, until=busy[1])
            try:
                value = sealed.unseal(r['value'], _purpose(account, name, r['version']))
            except sealed.SealError:
                continue
            c.execute('INSERT INTO opencode_key_uses(account,name,version,device,handoff,at) VALUES(?,?,?,?,?,?)',
                      (account, name, r['version'], device_id, h['id'], now))
            return dict(engine=engine, kind=kind, name=name, version=r['version'], value=value)
        return dict(engine=engine, missing=[e['plan'], e['api']])


def plan_signin_return(device_id, handoff_id: str, engine: str, value: str = ''):
    """Device: the end of a Codex run on a ChatGPT sign-in this computer fetched for board work. `value` is the auth.json Codex left; when
    Codex renewed the sign-in it is saved as the next version of CODEX_AUTH_JSON (the one the next task gets). An empty value only ends
    the hold. Returns {saved: version or 0}."""
    from hubstore.opencode_setup import _device_account, key_version_for, _purpose, _key_put, KEY_MAX
    if not device_id or device_id == 'web':
        raise Forbidden('plan_signin_return is for a computer key')
    e = _engine(engine)
    if not e['renews']:
        raise ValueError(e['label'] + ' does not renew its sign-in, so nothing comes back')
    if not isinstance(value, str) or len(value.encode('utf-8')) > KEY_MAX:
        raise ValueError('value: the auth.json Codex left, or empty')
    name = e['plan']
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        account = _device_account(c, device_id)
        hold = c.execute('SELECT handoff,device FROM plan_signin_holds WHERE account=? AND name=?', (account, name)).fetchone()
        if not hold or hold['handoff'] != handoff_id or hold['device'] != device_id:
            # the hold ended (the claim's lease ran out) and may be another task's now: a late renewal must not replace a newer one
            raise Forbidden('This computer no longer holds the ' + e['label'] + ' sign-in for that work')
        c.execute('DELETE FROM plan_signin_holds WHERE account=? AND name=?', (account, name))
        current = key_version_for(c, account, name)
        before = None
        if current:
            try:
                before = json.loads(sealed.unseal(current['value'], _purpose(account, name, current['version'])))
            except (sealed.SealError, ValueError):
                before = None
    if not value.strip():
        return dict(saved=0)
    if shape_problems(name, value):
        raise ValueError('That is not a ChatGPT sign-in auth.json; nothing was saved')
    if json.loads(value) == before:
        return dict(saved=0)
    out = _key_put(account, name, value, 'Renewed by Codex during board work', 'computer:' + device_id[:12])
    return dict(saved=out['version'])


def plan_signin_holds(c, account):
    """Who holds a renewing sign-in now (for the key files view): {name: {until}}."""
    now = time.time()
    return {r['name']: dict(until=r['until']) for r in
            c.execute('SELECT name,until FROM plan_signin_holds WHERE account=? AND until>?', (account, now))}


# ---- a sign-in that is over (hub 1.323.0) -----------------------------------------------------------------------------------------
def _ended(c, account, name, version):
    """{version, at} when this version of a plan's key file is over, else None. A newer version clears it by itself."""
    r = c.execute('SELECT version,at FROM plan_signin_ended WHERE account=? AND name=?', (account, name)).fetchone()
    return dict(version=r['version'], at=r['at']) if r and r['version'] == version else None


def plan_signins_ended(c, account):
    """{engine: {name, version, at}} of the plan sign-ins workers would get now and that are over."""
    from hubstore.opencode_setup import key_version_for
    out = {}
    for engine, e in ENGINES.items():
        if not c.execute('SELECT 1 FROM plan_signin_ended WHERE account=? AND name=?', (account, e['plan'])).fetchone():
            continue
        r = key_version_for(c, account, e['plan'])
        got = r and _ended(c, account, e['plan'], r['version'])
        if got:
            out[engine] = dict(got, name=e['plan'])
    return out


def plan_signin_failed(device_id, handoff_id: str, engine: str, version: int):
    """Device: Codex or Claude Code said that the plan sign-in it was given for this board work is over (revoked or expired, so only a person
    can sign in again). Taken only from the computer that got this version of the key file for this work, and only while it is the version
    workers get. No worker gets it from then on, the hub says so where the sign-in is made and among its alerts, and a newer version of the
    key file ends that. The key file itself is kept. Returns {ended}."""
    from hubstore.opencode_setup import _device_account, key_version_for
    if not device_id or device_id == 'web':
        raise Forbidden('plan_signin_failed is for a computer key')
    e = _engine(engine)
    if type(version) is not int or not isinstance(handoff_id, str):
        raise ValueError('version: the version of the key file this computer was given')
    now = time.time()
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        account = _device_account(c, device_id)
        if not c.execute('SELECT 1 FROM opencode_key_uses WHERE account=? AND name=? AND version=? AND device=? AND handoff=?',
                         (account, e['plan'], version, device_id, handoff_id)).fetchone():
            raise Forbidden('This computer was not given that sign-in for that work')
        r = key_version_for(c, account, e['plan'])
        if not r or r['version'] != version:
            return dict(ended=False)   # a newer one is there already
        if not _ended(c, account, e['plan'], version):
            c.execute('DELETE FROM plan_signin_ended WHERE account=? AND name=?', (account, e['plan']))
            c.execute('INSERT INTO plan_signin_ended(account,name,version,device,at) VALUES(?,?,?,?,?)', (account, e['plan'], version, device_id, now))
    return dict(ended=True)


def plan_signin_alerts(c):
    """One alert for each plan sign-in of the workers that is over (hubstore/alerts.py)."""
    from hubstore.opencode_setup import OWNER
    return [('plan-signin:' + engine, 'warn', f"{ENGINES[engine]['label']}'s sign-in for the workers has ended: sign in again (Settings, "
             'Infrastructure, OpenCode for board workers). Until then workers use the other models') for engine in plan_signins_ended(c, OWNER)]


# ---- a Codex sign-in of the worker's own (hub 1.140.0) ----------------------------------------------------------------------------
def _login_computers(c, account):
    """The account's computers that run Docker workers now (their worker report says so): [{id, label, age}], the newest report first."""
    from hubstore.opencode_setup import _device_account
    from hubstore.policy import Forbidden as _F
    now = time.time()
    out = []
    for r in c.execute("""SELECT w.device,w.observed,w.report,t.label FROM worker_status w JOIN tokens t ON t.id=w.device
                          WHERE w.observed>? AND (t.expires IS NULL OR t.expires=0 OR t.expires>?) ORDER BY w.observed DESC""",
                       (now - REPORT_DAYS * 86400, now)):
        try:
            report = json.loads(r['report'])
        except ValueError:
            continue
        if not report.get('opencode_stack'):
            continue
        try:
            if _device_account(c, r['device']) != account:
                continue
        except _F:
            continue
        out.append(dict(id=r['device'], label=r['label'] or 'Worker', age=int(now - r['observed'])))
    return out


def _login_view(row, now=None):
    if not row:
        return None
    now = now or time.time()
    out = dict(id=row['id'], engine=row['engine'], state=row['state'], created=row['created'], expires=row['expires'],
               message=row['message'], version=row['version'])
    if row['state'] == 'waiting':
        out.update(url=row['url'], code=row['code'])
    return out


def _login_expire(c, now):
    c.execute("UPDATE plan_signin_logins SET state='expired',updated=?,message=? WHERE state IN ('queued','waiting') AND expires<?",
              (now, 'The code ran out before the sign-in finished: start a new one', now))


def _login_stop(c, login_id, why, now):
    """Cancel a sign-in; its task, if no computer took it yet, is skipped so it never starts."""
    c.execute("UPDATE plan_signin_logins SET state='cancelled',url='',code='',updated=?,message=? WHERE id=?", (now, why, login_id))
    c.execute("UPDATE tasks SET status='skipped',finished=?,result=? WHERE kind='plan_login' AND name=? AND status='pending'",
              (now, why, login_id))


def plan_signin_login_start(engine: str = 'codex', computer: str = '', _actor=None):
    """Sign Codex in with a device code on one of your Docker worker computers, so the worker has a ChatGPT sign-in of its own (not a copy
    of another computer's). The computer runs `codex login --device-auth` in the worker image with an empty Codex folder; the link and the
    one-time code then show here (plan_signin_login_get). Open the link on any device, sign in to ChatGPT and type the code: the sign-in
    becomes the next version of CODEX_AUTH_JSON. Device code sign-in must be allowed in ChatGPT first (Settings, Security)."""
    from hubstore.opencode_setup import _portal_account
    from hubstore.tasks import _queue
    account = _portal_account(_actor)
    if engine != 'codex':
        raise ValueError('Only Codex signs in with a device code; Claude Code uses the token claude setup-token prints')
    if not isinstance(computer, str):
        raise ValueError('computer: one of your computers that runs Docker workers')
    now = time.time()
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        _login_expire(c, now)
        comps = _login_computers(c, account)
        pick = [x for x in comps if x['id'] == computer] if computer else comps
        if not pick:
            raise ValueError('That computer does not run Docker workers for this account' if computer else
                             "None of the hub account's computers reports a Docker worker: set one up first (deploy/opencode/README.md)")
        device = pick[0]['id']
        for (old,) in c.execute("SELECT id FROM plan_signin_logins WHERE account=? AND state IN ('queued','waiting')", (account,)).fetchall():
            _login_stop(c, old, 'A newer sign-in was started', now)
        lid = 'psl_' + _secrets.token_hex(8)
        task = _queue(c, '', device, 'plan_login', lid, None, 'portal')
        c.execute('INSERT INTO plan_signin_logins(id,account,engine,device,task,state,created,updated,expires) VALUES(?,?,?,?,?,?,?,?,?)',
                  (lid, account, engine, device, task, 'queued', now, now, now + LOGIN_TTL))
        row = c.execute('SELECT * FROM plan_signin_logins WHERE id=?', (lid,)).fetchone()
        return dict(_login_view(row, now), computer=pick[0]['label'])


def plan_signin_login_get(id: str = '', _actor=None):
    """Where a device-code sign-in stands (the newest one when no id): queued (the computer has not picked it up yet), waiting (open the
    link and type the code), done (saved as CODEX_AUTH_JSON version N), failed, cancelled or expired. Also the computers that can do it."""
    from hubstore.opencode_setup import _portal_account
    account = _portal_account(_actor)
    if not isinstance(id, str):
        raise ValueError('id: a sign-in')
    now = time.time()
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        _login_expire(c, now)
        if id:
            row = c.execute('SELECT * FROM plan_signin_logins WHERE id=? AND account=?', (id, account)).fetchone()
            if not row:
                raise ValueError('No such sign-in')
        else:
            row = c.execute('SELECT * FROM plan_signin_logins WHERE account=? ORDER BY created DESC LIMIT 1', (account,)).fetchone()
        comps = _login_computers(c, account)
        out = dict(login=_login_view(row, now), computers=[dict(id=x['id'], label=x['label']) for x in comps])
        ended = plan_signins_ended(c, account).get('codex')   # hub 1.323.0
        if ended:
            out['ended'] = ended
        if row:
            t = c.execute('SELECT label FROM tokens WHERE id=?', (row['device'],)).fetchone()
            out['login']['computer'] = (t['label'] if t and t['label'] else 'Worker')
        return out


def plan_signin_login_cancel(id: str, _actor=None):
    """Stop a device-code sign-in that has not finished. The computer stops waiting the next time it asks."""
    from hubstore.opencode_setup import _portal_account
    account = _portal_account(_actor)
    if not isinstance(id, str) or not id:
        raise ValueError('id: a sign-in')
    now = time.time()
    with connect() as c:
        row = c.execute("SELECT id FROM plan_signin_logins WHERE id=? AND account=? AND state IN ('queued','waiting')", (id, account)).fetchone()
        if not row:
            raise ValueError('That sign-in is not waiting')
        _login_stop(c, id, 'Stopped in the portal', now)
        return dict(cancelled=True)


def _new_signin(account, value, note, device_id):
    """Save a fresh Codex sign-in as the next version of CODEX_AUTH_JSON and end any task's hold on the old one, so a late renewal of the
    old session cannot replace it. Returns the version."""
    from hubstore.opencode_setup import _key_put
    if shape_problems('CODEX_AUTH_JSON', value):
        raise ValueError('That is not the auth.json of a ChatGPT sign-in; nothing was saved')
    out = _key_put(account, 'CODEX_AUTH_JSON', value, note, 'computer:' + device_id[:12])
    with connect() as c:
        c.execute('DELETE FROM plan_signin_holds WHERE account=? AND name=?', (account, 'CODEX_AUTH_JSON'))
    return out['version']


def plan_signin_login_report(device_id, login: str = '', state: str = '', url: str = '', code: str = '', message: str = '', value: str = ''):
    """Device: how a device-code sign-in goes on this computer. state 'waiting' with the link and one-time code Codex printed (asked again
    while it waits: the answer says cancelled when the person stopped it or it ran out), 'failed' with what went wrong, 'done' with the
    auth.json the sign-in wrote, which becomes the next version of CODEX_AUTH_JSON. With no login (aihub.py plan-login from a terminal) only
    'done' is taken. Returns {state} or {saved: version}."""
    from hubstore.opencode_setup import _device_account
    from hubstore.redact import redact
    if not device_id or device_id == 'web':
        raise Forbidden('plan_signin_login_report is for a computer key')
    if state not in ('waiting', 'failed', 'done'):
        raise ValueError('state: waiting, failed or done')
    if not isinstance(value, str) or len(value.encode('utf-8')) > 64 * 1024:
        raise ValueError('value: the auth.json the sign-in wrote')
    now = time.time()
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        account = _device_account(c, device_id)
        _login_expire(c, now)
        if not login:
            row = None
        else:
            if not isinstance(login, str):
                raise ValueError('login: the sign-in this computer was asked for')
            row = c.execute('SELECT * FROM plan_signin_logins WHERE id=?', (login,)).fetchone()
            if not row or row['device'] != device_id or row['account'] != account:
                raise Forbidden('That sign-in was not asked of this computer')
            if row['state'] not in LOGIN_OPEN:
                return dict(state=row['state'], cancelled=row['state'] in ('cancelled', 'expired'))
        if state == 'waiting':
            if not row:
                raise ValueError('login: a terminal sign-in reports only when it is done')
            if not isinstance(url, str) or not LOGIN_URL_RE.fullmatch(url) or not isinstance(code, str) or not LOGIN_CODE_RE.fullmatch(code):
                raise ValueError('url and code: the auth.openai.com link and the one-time code Codex printed')
            c.execute("UPDATE plan_signin_logins SET state='waiting',url=?,code=?,updated=? WHERE id=?", (url, code, now, row['id']))
            return dict(state='waiting')
        if state == 'failed':
            if not row:
                return dict(state='failed')
            text = redact(str(message or 'The sign-in did not finish'))[:400]
            c.execute("UPDATE plan_signin_logins SET state='failed',message=?,url='',code='',updated=? WHERE id=?", (text, now, row['id']))
            return dict(state='failed')
    label = ''
    with connect() as c:
        t = c.execute('SELECT label FROM tokens WHERE id=?', (device_id,)).fetchone()
        label = (t['label'] if t and t['label'] else 'a worker computer')[:60]
    version = _new_signin(account, value, 'Signed in on ' + label + ' with a device code (its own session)', device_id)
    if row:
        with connect() as c:
            c.execute("UPDATE plan_signin_logins SET state='done',version=?,url='',code='',message='',updated=? WHERE id=?", (version, time.time(), row['id']))
    return dict(saved=version)
