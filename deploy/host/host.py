"""AI Hub without Docker: run the hub directly on this computer.

    python deploy/host/host.py [--config PATH] VERB

Settings: --config PATH, else config.json in this folder, else ~/.ai-hub/config.json (beside the data, so it stays when you replace this folder).

Verbs: init (create the secrets if missing and show the setup code, without starting), run (init, then start the hub), show (where to sign up and the setup code), new-code (replace the setup code),
service (write a start-at-login entry and print the command that enables it). settings and bridge are for update.py.
Orchestrator only: config.py loads settings, secrets_files.py makes the secrets, serve.py starts the hub, service.py writes the login entry."""
import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402
import secrets_files  # noqa: E402
import service  # noqa: E402
import serve  # noqa: E402


def sign_up_text(cfg):
    code = secrets_files.read_code(cfg)
    if not code:
        return 'No setup code yet: run "host.py run" once first.'
    return (f"Create your sign-in at {cfg['origin']}/ai/ with this setup code:\n  {code}\n"
            'The code only works until your sign-in (passkey, or password plus authenticator) exists. After that, just sign in.\n'
            'Moving an existing hub here? Choose "Start from a saved backup" on that page (docs/start-from-backup.md).')


def say_kept(cfg, path):
    said = config.keep_copy(cfg, path)
    if said:
        print(said, flush=True)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--config', help='settings file merged over config.default.json')
    p.add_argument('verb', choices=['init', 'run', 'show', 'new-code', 'service', 'settings', 'bridge'])
    p.add_argument('what', nargs='?', choices=['state', 'report'], help='bridge: what to ask the hub (UPDATING.md)')
    args = p.parse_args(argv)
    cfg = config.load(args.config)
    if args.verb == 'show':
        print(sign_up_text(cfg))
    elif args.verb == 'settings':
        print(json.dumps(dict(host=cfg['host'], port=cfg['port'], origin=cfg['origin'], data_dir=str(cfg['data_dir']))))
    elif args.verb == 'bridge':
        os.environ.update(serve.environment(cfg))
        os.chdir(config.REPO)
        sys.path.insert(0, str(config.REPO))
        import update_bridge
        return update_bridge.main([args.what or ''])
    elif args.verb == 'init':
        secrets_files.ensure(cfg)
        say_kept(cfg, args.config)
        print(sign_up_text(cfg))
    elif args.verb == 'new-code':
        secrets_files.ensure(cfg)
        secrets_files.new_code(cfg)
        print(sign_up_text(cfg))
    elif args.verb == 'service':
        print(service.install_text(args.config))
    else:
        if secrets_files.ensure(cfg):
            print(sign_up_text(cfg), flush=True)
        say_kept(cfg, args.config)
        serve.run(cfg)
    return 0


if __name__ == '__main__':
    sys.exit(main())
