"""The command line of aihub.py: what each verb does (main). Its verbs and options are in cli_parser.py.

Moved out of aihub.py in client aihub-1.57.0, with the same verbs, options and behaviour. Every function takes `hub`, the running aihub
program, and reads its settings and helpers through it (hub.CONFIG, hub.api, ...): those are the live values, so tests can patch them on
aihub. aihub.py keeps build_parser, split_verb, push_agent and doctor under their old names, and runs `update` by itself when this module
cannot be loaded, so a computer can always bring its client back whole.
"""
import contextlib
import getpass
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


def push_agent(hub, explicit=None):
    """The agent label a save carries: --agent, AIHUB_AGENT, or the one agent whose own variables are set, else CLI."""
    label = explicit or os.environ.get('AIHUB_AGENT')
    if label:
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9 ._+-]{0,63}', label):
            raise RuntimeError('Use a short agent label with letters, numbers, spaces, dots, +, _ or -.')
        return label.strip()
    signals = {'Codex': ('CODEX_THREAD_ID', 'CODEX_SESSION_ID'), 'Claude Code': ('CLAUDECODE', 'CLAUDE_CODE_SESSION_ID'),
               'OpenCode': ('OPENCODE', 'OPENCODE_SESSION_ID')}
    active = [name for name, keys in signals.items() if any(os.environ.get(k) for k in keys)]
    return active[0] if len(active) == 1 else 'CLI'


# ---- doctor: read-only checks

def doctor(hub):
    """Read-only checks. Do not echo server bodies, credentials or configuration."""
    print('Installed client:', hub.CLIENT)
    url, port = _configured_hub(hub)
    _reach(url.hostname, port)
    latest = _doctor_call(hub, 'client_latest')['client']
    print('Authenticated. Hub offers:', latest)
    problem = mcp_problem(hub)   # agents use another path (/mcp) than this program (/remote/): a hub or a proxy can refuse that one alone
    if not problem: print("MCP OK: agents can use the hub's tools")
    _doctor_project(hub)
    if problem: raise RuntimeError('This program can use the hub, but agents cannot (MCP): ' + problem)


def _doctor_project(hub):
    try: root = hub.root_at()
    except RuntimeError:
        print('Project check skipped outside an enrolled folder.')
        return
    state = hub.load(root / '.aihub' / 'state.json')
    project = _doctor_call(hub, 'get_project', project_id=state['project'], history=False)
    print('Project read access OK. Local revision:', state['revision'], 'Server revision:', project['revision'])


def _configured_hub(hub):
    try:
        cfg = hub.load(hub.CONFIG)
        url = urllib.parse.urlsplit(cfg['url'])
        port = url.port or (443 if url.scheme == 'https' else 80)
        if not url.hostname or url.scheme not in ('http', 'https') or not cfg.get('token'): raise ValueError()
    except (OSError, KeyError, TypeError, ValueError, RuntimeError):
        raise RuntimeError('Missing or invalid client configuration. Run setup.') from None
    return url, port


def _reach(host, port):
    try: socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError: raise RuntimeError('DNS lookup failed. Check the hub address and network access.') from None
    print('DNS OK')
    try:
        with socket.create_connection((host, port), timeout=8): pass
    except OSError: raise RuntimeError('Connection failed. Check the hub port and network access.') from None
    print('TCP connection OK')


def _doctor_call(hub, op, **args):
    try: return hub.api(op, _retries=False, _timeout=10, **args)
    except (RuntimeError, ValueError) as error:
        cause = error.__cause__
        if isinstance(cause, urllib.error.HTTPError):
            if cause.code == 401: raise RuntimeError('Authentication failed. Check device enrollment.') from None
            if cause.code == 403: raise RuntimeError('Access denied for ' + op + '. Check device permissions.') from None
            raise RuntimeError(f'{op} failed with HTTP {cause.code}.') from None
        if 'CERTIFICATE_VERIFY_FAILED' in str(error): raise RuntimeError('TLS certificate verification failed.') from None
        raise RuntimeError('No valid hub response for ' + op + '. Check the URL and gateway.') from None


def mcp_problem(hub):
    """'' when the hub's MCP endpoint answers an agent's first message as it should, else what is wrong and what to do."""
    cfg = hub.load(hub.CONFIG); url = cfg['url'].rstrip('/') + '/mcp'
    body = json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {
        'protocolVersion': '2025-06-18', 'capabilities': {}, 'clientInfo': {'name': 'aihub-doctor', 'version': hub.CLIENT}}}).encode()
    request = urllib.request.Request(url, data=body, headers={'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream', **hub.auth_headers(cfg)})
    try:
        with urllib.request.urlopen(request, timeout=15) as answer: text = answer.read(200000).decode('utf-8', 'replace')
    except urllib.error.HTTPError as error:
        error.close()
        return mcp_refused(cfg['url'], error.code)
    except (OSError, ValueError): return 'no answer at ' + url + '. Check the gateway or proxy in front of the hub.'
    lines = [x[5:].strip() for x in text.splitlines() if x.startswith('data:')] or [text]
    for line in lines:
        with contextlib.suppress(ValueError, AttributeError):
            if 'serverInfo' in json.loads(line).get('result', {}): return ''
    return url + ' answered with something that is not the hub\'s MCP server. Check the gateway or proxy in front of the hub.'


def mcp_refused(url, code):
    """What an HTTP error from the MCP endpoint means, for doctor and the bridge."""
    host = urllib.parse.urlsplit(url).netloc.rsplit('@', 1)[-1]
    return {421: f'the hub does not know the address {host} as its own. On the hub\'s computer, add {urllib.parse.urlsplit(url).hostname} to extra_hosts (a hub without Docker) or '
                 'AI_EXTRA_HOSTS (Docker) and restart the hub, or use its own address here: aihub.py setup --url ADDRESS. See docs/other-computers.md.',
            401: 'the key was refused. Run aihub.py setup again.',
            403: 'this key may not use the hub\'s tools. Check its permissions in the portal (Connect devices).',
            404: 'nothing answers at /mcp there. The proxy in front of the hub must pass that path on too.'}.get(code, f'the hub answered HTTP {code}.')


# ---- What each verb does. Verbs in STANDALONE run anywhere; ENROLL_FIRST verbs first offer to enroll this client; FOLDER verbs work in the
# enrolled project folder they run in.

def main(hub, argv):
    argv, rest = hub.split_verb(argv)
    args = hub.build_parser().parse_args(argv)
    if rest is not None: args.rest = rest
    if args.config: use_config(hub, args.config)
    if args.cmd == 'push' and args.offline:
        hub.push(hub.root_at(), args.summary, args.prompt, args.next_steps, model=hub.push_agent(args.agent), only=args.only, offline=True)
        return
    if args.cmd in STANDALONE: return STANDALONE[args.cmd](hub, args)
    if args.cmd in ENROLL_FIRST: hub.enroll_prompt()
    if args.cmd in OUTSIDE_FOLDER: return OUTSIDE_FOLDER[args.cmd](hub, args)
    root = hub.root_at(); hub.remember_folder(root)
    FOLDER[args.cmd](hub, root, args)


def use_config(hub, path):
    """--config: this run (and the aihub/modelswitch it imports) uses that device connection."""
    hub.CONFIG = Path(path).expanduser().resolve(); hub.AGENT_CONFIG = hub.CONFIG.with_name('agent.json')
    os.environ['AIHUB_CONFIG'] = str(hub.CONFIG)


def _logged(hub, run):
    """Run `run` with its output going to receiver.log beside the config (a detached helper has no terminal)."""
    logfile = hub.CONFIG.with_name('receiver.log'); logfile.parent.mkdir(parents=True, exist_ok=True)
    with logfile.open('a', encoding='utf-8', buffering=1) as output, contextlib.redirect_stdout(output), contextlib.redirect_stderr(output): run()


def cmd_docker_host(hub, args):
    if args.setup and args.disable: raise RuntimeError('Choose setup or disable')
    dev = hub.client_part('development')
    if not args.disable:
        cli, version = dev.check()
        print('Local engine:', version)
        if not args.setup:
            print('Run docker-host --setup to pull the supported build images and enable capability reports.')
            return
    conf = hub.agent_config()
    opts = dict(hub.client_part('tasks').options(hub))
    if args.setup:
        if opts.get('mode') == 'off': raise RuntimeError('Task pickup is disabled. Select a receiver with tasks.mode ask or auto.')
        for image in dev.IMAGES.values():
            print('Pulling', image)
            dev.docker(cli, 'pull', image, timeout=900)
        if 'mode' not in opts: opts.update(mode='ask', board='ask')
    opts['report_capabilities'] = args.setup
    conf['tasks'] = opts
    hub.save(hub.AGENT_CONFIG, conf)
    print('Docker reporting enabled.' if args.setup else 'Docker reporting disabled.')
    print('Start the enrolled receiver with aihub.py agent if it is not running. Check Infrastructure after the next report.')


def cmd_doctor(hub, args):
    if args.docker:
        cli, version = hub.client_part('development').check()
        print('Docker ready:', version)
    else: hub.doctor()


def cmd_mcp(hub, args):
    hub.AGENT_KEY_FOR = hub.agent_of_run(args.agent)   # aihub-1.56.0: the bridge signs in with that agent's own key
    hub.mcp_bridge()


def _held(hub, on, fn):
    """aihub-1.97.0: a computer that may be woken stays awake while a job from the hub runs with nobody at it (wake.py)."""
    if not on: return fn()
    with hub.client_part('wake').awake(hub): return fn()


def cmd_receive(hub, args):
    _logged(hub, lambda: _held(hub, args.headless, lambda: hub.receive_handoff(args.id, args.ask, args.headless)))


def _module_main(hub, loader, needs):
    mod = loader()
    if not mod: raise RuntimeError(needs + ' need the aihubclient folder beside aihub.py: run aihub.py update')
    return mod


def cmd_task(hub, args):
    rest = args.rest or ['-h']; tasks = _module_main(hub, hub.prompt_tasks, 'Prompt handoffs')
    _held(hub, rest[0] == 'job' or rest[0] == 'run' and '--ask' not in rest, lambda: tasks.main(hub, rest))


def cmd_skills(hub, args):
    _module_main(hub, hub.skills_module, 'Skill sync').main(hub, args.rest or ['-h'])


def cmd_agent(hub, args):
    run = lambda: hub.agent(args.once, max(5, args.interval))
    if args.background: _logged(hub, run)
    else: run()


def cmd_whoami(hub, args):
    print(json.dumps({**hub.device_info(), 'computer': 'pc-' + hub.fingerprint()[:12], 'enrolled': hub.load(hub.CONFIG).get('enrolled', 0) >= hub.ENROLL_REV}, indent=2))


def cmd_update(hub, args):
    here = Path(hub.__file__).resolve()
    if args.versions: print('\n'.join(hub.client_versions(here.parent)) or 'No earlier client version is saved here'); return
    if args.rollback is not None: hub.rollback(args.rollback); return
    if args.pin is not None: hub.pin_client(args.pin); return
    if args.unpin: hub.unpin_client(); return
    if args.keep_mine and args.take_hub: raise SystemExit('Choose --keep-mine or --take-hub, not both')
    if not args.kit_only and hub.update(args.check, prefer='mine' if args.keep_mine else 'hub' if args.take_hub else '') and not args.check and not args.no_kit:
        # The client was just replaced: the kit step runs in the new program, so it follows the newest kit logic.
        cmd = [sys.executable, str(here), '--config', str(hub.CONFIG), 'update', '--kit-only']
        if args.kit_project: cmd += ['--kit-project', args.kit_project]
        if args.force_kit: cmd.append('--force-kit')
        subprocess.run(cmd, check=True); return
    if not args.no_kit: hub.update_kit(args.check, force=args.force_kit, kit_project=args.kit_project)


def cmd_computers(hub, args):
    for pc in hub.api('computers_list'):
        print(f"{pc['name']}  {pc['id'] or '(not bound to a computer yet)'}")
        for c in pc['clients']:
            how = c.get('launch') or {}
            names = [a + (f" ({'app' if how[a] == 'desktop' else 'terminal'})" if a in how else '') for a in c['agents']] or ([c['agent']] if c['agent'] else [])
            print(f"    {c['label']}  {c['id']}  " + ('agents: ' + ', '.join(names) if names else 'agents unknown') + ('' if c['enrolled'] else '  [not enrolled]'))


def cmd_setup(hub, args):
    why = hub.hub_url_problem(args.url, args.allow_http)
    if why: raise RuntimeError(why)
    if urllib.parse.urlsplit(args.url).scheme == 'http' and args.allow_http:
        print('Warning: plain HTTP. This computer\'s key travels unencrypted on your network; use HTTPS when the hub has an address with a certificate.')
    token = _setup_token(hub, args)
    if not token.startswith('aih_') or any(c.isspace() for c in token): raise RuntimeError('Invalid device token')
    cfg = {'url': args.url, 'token': token}
    with contextlib.suppress(OSError, ValueError, AttributeError):   # keep this computer's signature (machine_id's fallback seed) however the key came, or a key file would change it
        if hub.load(hub.CONFIG).get('device_seed'): cfg['device_seed'] = hub.load(hub.CONFIG)['device_seed']
    hub.save(hub.CONFIG, cfg); print('Connection saved')
    try: hub.enroll(args.agent)  # first contact binds the key to this computer's signature and lists the client under it
    except RuntimeError as e: print('Not enrolled yet (no connection?):', e, '- run `aihub.py enroll` later')


def _setup_token(hub, args):
    got = None if args.key_file or args.paste else hub.device_signin(args.url)   # no key given: this computer asks the hub for its own
    if got:
        print(f"Approved as {got.get('label', 'this computer')} ({got.get('mode', 'write')} access)")
        return got['access_token']
    if not (args.key_file or args.paste): print('This hub does not offer device sign-in yet: create a key in the portal (Connect devices) and paste it.')
    return Path(args.key_file).read_text(encoding='utf-8').strip() if args.key_file else getpass.getpass('Device token from the web portal: ').strip()


STANDALONE = {
    'docker-host': cmd_docker_host,
    'doctor': cmd_doctor,
    'preview': lambda hub, args: print(json.dumps(hub.preview(hub.root_at(), args.only), indent=2)),
    'mcp': cmd_mcp,
    'install': lambda hub, args: hub.install_agent(args.handoff_mode) if args.client == 'agent' else hub.install(args.client),
    'notice': lambda hub, args: hub.receiver_message(args.text),
    'receive': cmd_receive,
    'task': cmd_task,
    'skills': cmd_skills,
    'backups': lambda hub, args: hub.client_part('backups').main(hub, args.rest or ['-h']),
    'usage': lambda hub, args: hub.client_part('token_usage').main(hub, args.rest or ['-h']),
    'worker-stack': lambda hub, args: sys.exit(hub.client_part('worker_stack').main(hub, args.rest or ['status'])),   # aihub-1.66.0
    'deploys': lambda hub, args: sys.exit(hub.client_part('docker_deploy').main(hub, args.rest)),   # aihub-1.78.0: aihub.py deploys docker on|off|status
    'rehearse': lambda hub, args: sys.exit(hub.client_part('rehearsal').main(hub, args.rest)),   # aihub-1.83.0: aihub.py rehearse [--online] [--json]
    'answers': lambda hub, args: hub.client_part('answers').main(hub, args.rest or []),   # aihub-1.96.0: aihub.py answers on|off|status
    'wake': lambda hub, args: hub.client_part('wake').main(hub, args.rest or []),   # aihub-1.97.0: aihub.py wake on|off|status
    'undo': lambda hub, args: hub.client_part('undo_back').main(hub, args.rest or []),   # aihub-1.98.0: aihub.py undo, undo show N, undo N, undo on|off|status|clear
    'unsaved': lambda hub, args: hub.client_part('unsaved').main(hub, args.rest or []),   # aihub-1.99.0: aihub.py unsaved, unsaved on|off
    'tools': lambda hub, args: hub.client_part('tool_list').main(hub, args.rest or []),   # aihub-1.99.0: aihub.py tools, tools apply, undo, off, report on|off, check
    'signed-updates': lambda hub, args: hub.client_part('update_signing').main(hub, args.rest or []),   # aihub-1.100.0: aihub.py signed-updates, key, sign, trust, off
    'project-settings': lambda hub, args: hub.client_part('contained').main(hub, args.rest or []),   # aihub-1.100.0: aihub.py project-settings, allow, forget, use, leave
    'find': lambda hub, args: hub.client_part('talk_find').main(hub, args.rest or ['-h']),   # aihub-1.99.0: aihub.py find WORDS, find open MARK, find on|off|status
    'talks': lambda hub, args: hub.client_part('talk_here').main(hub, args.rest or []),   # aihub-1.107.0: aihub.py talks on|off|status
    'plan-login': lambda hub, args: sys.exit(hub.client_part('plan_login').main(hub, args.rest or [])),   # aihub-1.70.0
    'worker-timings': lambda hub, args: sys.exit(hub.client_part('worker_timings').main(hub, args.rest or [])),   # aihub-1.71.0
    **{verb: (lambda hub, args: hub.client_part('teamwork').main(hub, args.cmd, args.rest)) for verb in ('lock', 'unlock', 'locks', 'scratchpad')},   # aihub-1.30.0
    'secrets': lambda hub, args: sys.exit(hub.client_part('secrets_local').main(hub, args.rest or ['-h'])),   # aihub-1.39.0
    'agent': cmd_agent,
    'rotate-key': lambda hub, args: print('New key saved for ' + hub.rotate_key() + '; the old one stops working in a few minutes.'),
    'whoami': cmd_whoami,
    'enroll': lambda hub, args: hub.enroll(args.agent),
    'update': cmd_update,
    'computers': cmd_computers,
    'setup': cmd_setup,
}

ENROLL_FIRST = ('list', 'init', 'pull', 'push', 'sync', 'status', 'link', 'checks')


def cmd_hook(hub, args):
    hub.AGENT_KEY_FOR = hub.hook_agent(args.client)   # aihub-1.56.0: the agent's own key
    hub.hook(args.client, json.loads(args.payload or sys.stdin.read()))


def cmd_init(hub, args):
    root = Path.cwd().resolve(); path = root / '.aihub' / 'state.json'
    if path.exists(): hub.folder_state(root); raise RuntimeError('Already enrolled')
    project = hub.api('create_project', name=args.project) if args.create else hub.api('get_project', project_id=args.project)
    hub.save(path, {'project': project['id'], 'revision': 0, 'manifest': {}})
    hub.remember_folder(root)
    print('Enrolled', project['id']); print('Run pull to retrieve existing work, or push --summary "Initial import" for a new project.')


OUTSIDE_FOLDER = {
    'list': lambda hub, args: print(json.dumps(hub.api('list_projects'), indent=2)),
    'hook': cmd_hook,
    'init': cmd_init,
}


def cmd_push(hub, root, args):
    hub.SAVED = None
    try: _push(hub, root, args)
    finally: hub.client_part('talk_here').saved(hub)   # aihub-1.107.0: an agent that runs this itself


def _push(hub, root, args):
    model = hub.push_agent(args.agent)
    if args.after_restore:
        if args.only or args.remove_ignored is not None: raise RuntimeError('--after-restore sends the whole folder: use it without --only and --remove-ignored')
        if not hub.after_restore(root): print('The hub still has the revision this folder is based on, so it was not put back from a backup: saving as usual.')
    if args.remove_ignored is not None:
        if args.only or args.no_merge: raise RuntimeError('Use --remove-ignored without --only and --no-merge')
        hub.push_merging(root, args.summary, args.prompt, args.next_steps, model=model, allow_empty=args.allow_empty, remove_ignored=args.remove_ignored); return
    if args.only: hub.push(root, args.summary, args.prompt, args.next_steps, model=model, allow_empty=args.allow_empty, only=args.only)
    else: (hub.push if args.no_merge else hub.push_merging)(root, args.summary, args.prompt, args.next_steps, model=model, allow_empty=args.allow_empty)
    if not args.only: hub.client_part('save_problems').worked(hub, root)   # aihub-1.90.0: a failed end-of-turn save this one made good


def cmd_sync(hub, root, args):
    how = next((h for h in ('mine', 'theirs', 'resolved') if getattr(args, h) is not None), None)
    if args.all and (not how or getattr(args, how)): raise RuntimeError('--all goes with --mine, --theirs or --resolved and no file names')
    if not how: return hub.sync(root)
    if not getattr(args, how) and not args.all: raise RuntimeError(f'Name the files, or --all for every waiting one: aihub.py sync --{how} FILE')
    hub.sync(root, how, None if args.all else getattr(args, how))


def cmd_retry(hub, root, args):
    if not (root / '.aihub' / 'pending.json').exists(): print('Nothing waits to be sent: aihub.py push saves this folder.'); return
    while True:
        try:
            with hub.Lock(root):
                state = hub.folder_state(root)
                if state['revision']: hub.check_restored(state, hub.api_opt('get_project', {'history': False}, project_id=state['project']))
                hub.finish_pending(root, state)
            return
        except RuntimeError as error:
            if not args.wait or not isinstance(error.__cause__, hub.TransientError): raise
            hub.log('Connection interrupted. Retrying in 30 seconds. Ctrl+C keeps the checkpoint.')
            time.sleep(30)


def cmd_status(hub, root, args):
    rules = hub.client_part('sync_rules'); left = {}; state = hub.folder_state(root); manifest = hub.scan(root, hub.project_rule(root, offline=True), left)
    state, stopped, _, changed, deleted = hub.folder_plan(root, state, manifest)
    print(json.dumps({'project': state['project'], 'local_revision': state['revision'], 'pending': (root / '.aihub' / 'pending.json').exists(),
                      'changed_files': changed, 'deleted_files': deleted,
                      'conflicts': {n: c['why'] for n, c in sorted((state.get('conflicts') or {}).items())},
                      'left_out': left, 'ignored_here_still_on_hub': sorted(state['ignored']),
                      **{k: v for k, v in (('left_out_by_gitignore', rules.left_out_by_gitignore(hub, root)),
                                           ('on_hub_although_in_gitignore', rules.on_hub_anyway(hub, root, state['manifest']))) if v}}, indent=2))
    remote = hub.api_opt('get_project', {'history': False}, project_id=state['project'])
    print('Server revision:', remote['revision']); print('Latest checkpoint:', remote['checkpoint'].get('summary', 'None'))
    try: hub.check_restored(state, remote)
    except RuntimeError as e: print('Warning:', e)


FOLDER = {
    'pull': lambda hub, root, args: hub.pull(root, after_restore=args.after_restore),
    'repair': lambda hub, root, args: hub.repair(root, args.project),
    'sync': cmd_sync,
    'link': lambda hub, root, args: hub.link(root, args.after_pull, args.action),
    'headless': lambda hub, root, args: hub.headless_set(root, args.state == 'on'),
    'checks': lambda hub, root, args: hub.checks_set(root, args.action, args.name, args.commands),
    'unlink': lambda hub, root, args: hub.unlink(root),
    'push': cmd_push,
    'retry': cmd_retry,
    'status': cmd_status,
}
