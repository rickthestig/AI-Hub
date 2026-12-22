"""Client aihub-1.70.0 (hub 1.140.0): a Codex sign-in of the worker's own, made on this computer with a device code (docs/plan-signins.md).

A copy of another computer's ~/.codex/auth.json shares that computer's ChatGPT session: when Codex there signs out (`codex logout` revokes
the session) or renews it, the copy stops working. OpenAI's advice for runners is one auth.json per runner, never the same file on two
machines. So the worker signs in by itself:

- `codex login --device-auth` runs in the worker image (aihub-opencode:2.2.6, tools 3, with Codex), as the unprivileged user, with a read-only
  root and an empty Codex folder in /tmp, so nothing of this computer's own Codex is read or changed. Without that image it runs this
  computer's own `codex` with a new, empty CODEX_HOME in a temporary folder, removed afterwards.
- The link and the one-time code Codex prints go to the hub (plan_signin_login_report, state 'waiting'), which shows them in Settings,
  Infrastructure, OpenCode for board workers. The person opens the link on any device, signs in to ChatGPT and types the code. Device code sign-in has to be
  allowed in ChatGPT first (Settings, Security, "Allow device code login"; a workspace admin allows it for a workspace).
- The auth.json the sign-in wrote goes to the hub as the next version of CODEX_AUTH_JSON (state 'done'), and is never written to the log.
  Cancelled in the portal, or not finished in time: the login stops.

The receiver starts it for a 'plan_login' task as a separate process (`aihub.py plan-login codex --login ID`), so the receiver keeps working
while it waits. `aihub.py plan-login` in a terminal does the same and prints the link and the code itself. agent.json "remote_plan_login":
false refuses the task. Standard library only, like the rest of the client."""
import argparse
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from . import development as dev
from . import worker_images

MARK = '@@AIHUB-AUTH@@'
ANSI = re.compile(r'\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07]*\x07|[@-Z\\-_])')
URL_RE = re.compile(r'https://auth\.openai\.com/[A-Za-z0-9/_.\-]{0,120}')
CODE_RE = re.compile(r'(?<![A-Za-z0-9-])[A-Z0-9]{3,6}(?:-[A-Z0-9]{3,6}){1,2}(?![A-Za-z0-9-])')
TIMEOUT = 17 * 60            # a device code lasts 15 minutes
ASK_EVERY = 30               # while it waits, ask the hub whether the person stopped it
TAIL = 30                    # lines of Codex's own output kept for a failure message
CONFIG = 'cli_auth_credentials_store = "file"\n'
SCRIPT = ("umask 077; mkdir -p /tmp/codex && printf 'cli_auth_credentials_store = \"file\"\\n' > /tmp/codex/config.toml && "
          "codex login --device-auth 2>&1 || exit $?; echo; echo " + MARK + "; cat /tmp/codex/auth.json")


def parse(lines):
    """The device link and one-time code in Codex's output (ANSI colours removed), or (None, None) until both are there."""
    url = code = None
    for raw in lines:
        line = ANSI.sub('', raw)
        if not url:
            found = URL_RE.search(line)
            if found:
                url = found.group(0).rstrip('.')
                line = line.replace(found.group(0), ' ')
        if url and not code:
            found = CODE_RE.search(line)
            if found:
                code = found.group(0)
    return (url, code) if url and code else (None, None)


def auth_ok(text):
    """Whether `text` is the auth.json of a ChatGPT sign-in (it has tokens.refresh_token)."""
    try:
        data = json.loads(text)
    except ValueError:
        return False
    tokens = data.get('tokens') if isinstance(data, dict) else None
    return isinstance(tokens, dict) and isinstance(tokens.get('refresh_token'), str) and bool(tokens['refresh_token'])


def plan(name, log=print):
    """How to run the sign-in here: (argv, env, folder to read auth.json from or None, docker cli and container name or None)."""
    try:
        cli = dev.docker_cli()
        info = worker_images.image_info(cli, worker_images.WORKER)
    except RuntimeError:
        cli, info = None, None
    if info and info['tools'] >= 3:
        container = 'aihub-plan-login-' + re.sub(r'[^a-z0-9]', '', name.lower())[:24]
        argv = [cli, 'run', '--rm', '--name', container, '--read-only', '--tmpfs', '/tmp:rw,size=16m', '--user', '65534:65534',
                '--env', 'HOME=/tmp', '--env', 'CODEX_HOME=/tmp/codex', '--label', 'aihub.role=plan-login', '--entrypoint', 'sh',
                worker_images.WORKER, '-c', SCRIPT]
        return argv, None, None, (cli, container)
    codex = shutil.which('codex')
    if not codex:
        raise RuntimeError('Neither the worker image with Codex (' + worker_images.WORKER + ', tools 3: aihub.py worker-stack update) '
                           'nor Codex itself is on this computer')
    log('The worker image has no Codex yet, so this computer\'s own Codex signs in, in a new empty folder')
    home = Path(tempfile.mkdtemp(prefix='aihub-codex-login-'))
    os.chmod(home, 0o700)
    (home / 'config.toml').write_text(CONFIG, encoding='utf-8')
    env = dict(os.environ, CODEX_HOME=str(home))
    return [codex, 'login', '--device-auth'], env, home, None


def run(hub, login='', show=print, log=print, runner=None):
    """Sign Codex in with a device code and send the sign-in to the hub. `login` is the hub's request (from the portal); empty for a
    terminal. show(url, code) tells the person what to do. Returns the hub's answer to the last report, or raises RuntimeError."""
    report = lambda state, **kw: hub.api('plan_signin_login_report', login=login, state=state, **kw)
    try:
        argv, env, home, box = plan(login or 'terminal', log)
    except RuntimeError as error:
        if login:
            report('failed', message=str(error))
        raise
    lines, secret, state = [], [], dict(url=None, code=None, cancelled=False)
    try:
        proc = (runner or subprocess.Popen)(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                            text=True, errors='replace', env=env)
    except OSError as error:
        if home:
            shutil.rmtree(home, ignore_errors=True)
        if login:
            report('failed', message='Codex could not start: ' + str(error))
        raise RuntimeError('Codex could not start: ' + str(error)) from error

    def read():
        after = False
        for line in proc.stdout:
            if after:
                secret.append(line)
            elif line.strip() == MARK:
                after = True
            else:
                lines.append(line)
    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    started, asked = time.monotonic(), 0.0
    try:
        while True:
            reader.join(1)
            ended = proc.poll() is not None and not reader.is_alive()
            now = time.monotonic()
            if now - started > TIMEOUT:
                _stop(proc, box)
                raise RuntimeError('The sign-in did not finish within ' + str(TIMEOUT // 60) + ' minutes')
            if not state['url']:
                url, code = parse(lines)
                if url:
                    state.update(url=url, code=code)
                    show(url, code)
                    if login:
                        answer = report('waiting', url=url, code=code)
                        asked = now
                        if answer.get('cancelled'):
                            state['cancelled'] = True
            elif login and now - asked >= ASK_EVERY and proc.poll() is None:
                asked = now
                try:
                    answer = report('waiting', url=state['url'], code=state['code'])
                except RuntimeError:
                    answer = {}
                if answer.get('cancelled'):
                    state['cancelled'] = True
            if state['cancelled']:
                _stop(proc, box)
                log('The sign-in was stopped in the portal or ran out')
                return dict(state='cancelled')
            if ended:
                break
        code = proc.wait()
        text = ''.join(secret) if box else ((home / 'auth.json').read_text(encoding='utf-8') if (home / 'auth.json').is_file() else '')
        if code or not auth_ok(text):
            tail = ''.join(ANSI.sub('', l) for l in lines[-TAIL:]).strip()
            why = ('Codex stopped (exit ' + str(code) + ')' if code else 'Codex wrote no ChatGPT sign-in') + (': ' + tail[-300:] if tail else '')
            if 'device' in tail.lower() and ('not enabled' in tail.lower() or 'disabled' in tail.lower() or 'not allowed' in tail.lower()):
                why += ' (allow device code login in ChatGPT: Settings, Security)'
            if login:
                report('failed', message=why)
            raise RuntimeError(why)
        return report('done', value=text)
    except BaseException:
        _stop(proc, box)
        raise
    finally:
        secret.clear()
        if home:
            shutil.rmtree(home, ignore_errors=True)


def _stop(proc, box):
    if proc.poll() is None:
        proc.kill()
    if box:
        try:
            dev.docker(box[0], 'rm', '-f', box[1], timeout=30)
        except RuntimeError:
            pass


def task(hub, task, conf):
    """The receiver's 'plan_login' task: start the sign-in as a separate process. Returns (status, output)."""
    if conf.get('remote_plan_login') is False:
        return 'skipped', 'agent.json remote_plan_login is false: this computer signs nothing in for the hub'
    if not re.fullmatch(r'psl_[0-9a-f]{16}', str(task.get('name') or '')):
        return 'skipped', 'Not a sign-in request this client knows'
    hub.receiver_spawn(hub.receiver_argv('plan-login', 'codex', '--login', task['name']))
    return 'done', 'Started the Codex sign-in with a device code; the link and code show in Settings, Infrastructure, OpenCode for board workers'


def main(hub, argv):
    parser = argparse.ArgumentParser(prog='aihub.py plan-login', description=(
        'Sign Codex in with a device code for the hub\'s board workers: a ChatGPT sign-in of the worker\'s own, saved on the hub as '
        'CODEX_AUTH_JSON (docs/plan-signins.md). Allow device code login in ChatGPT first (Settings, Security).'))
    parser.add_argument('engine', nargs='?', default='codex', choices=('codex',))
    parser.add_argument('--login', default='', help='the hub\'s request (the receiver passes it)')
    args = parser.parse_args(argv)
    if args.login and not re.fullmatch(r'psl_[0-9a-f]{16}', args.login):
        parser.error('--login: a sign-in request from the hub')
    if args.login:   # started by the receiver: its output goes to receiver.log, so the link and the code stay out of it
        show = lambda url, code: print('Codex sign-in ' + args.login + ': waiting for the person to enter the code shown in the portal', flush=True)
    else:
        def show(url, code):
            print('Open this link on any device and sign in to ChatGPT:\n  ' + url + '\nThen enter this one-time code (it lasts 15 minutes):\n  '
                  + code + '\n', flush=True)
    try:
        out = run(hub, args.login, show=show, log=lambda m: print(m, flush=True))
    except RuntimeError as error:
        print('Codex sign-in failed: ' + str(error), flush=True)
        return 1
    if out.get('saved'):
        print('Signed in. The hub keeps it as CODEX_AUTH_JSON version ' + str(out['saved'])
              + '. Codex on your own computers is a separate sign-in now: signing in or out there no longer affects the workers.', flush=True)
        return 0
    print('The sign-in ended: ' + str(out.get('state') or 'stopped'), flush=True)
    return 1
