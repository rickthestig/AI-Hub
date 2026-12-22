"""A stand-in for `docker` and `docker compose` used by the updater tests. It keeps images, volumes and the
running version in the JSON file named by FAKE_DOCKER_STATE and logs every call there."""
import json
import os
import re
import sys
from pathlib import Path

STATE = Path(os.environ['FAKE_DOCKER_STATE'])
CONFIG = {'services': {'init': {'image': 'hubtest:local', 'build': {'context': '.'}},
                       'hub': {'image': 'hubtest:local', 'build': {'context': '.'}},
                       'gateway': {'image': 'nginx:stable-alpine'}},
          'volumes': {'data': {'name': 'hubtest_data'}, 'secrets': {'name': 'hubtest_secrets'}}}


def mounts(args):
    found = {}
    for i, word in enumerate(args):
        if word == '--mount':
            parts = dict(p.split('=', 1) for p in args[i + 1].split(',') if '=' in p)
            found[parts['target']] = parts['source']
    return found


def compose(state, args):
    if args[0] == '-f':   # a stack of its own file: which one is kept for the tests
        state.setdefault('files', []).append(args[1])
        args = args[2:]
    if args[0] == 'config':
        print(json.dumps(CONFIG))
    elif args[0] == 'stop':
        state['running'] = None
    elif args[0] == 'up':
        version = state['images'].get('hubtest:local')
        if '--build' in args:
            text = Path('server.py').read_text()
            version = state['images']['hubtest:local'] = re.search(r"^VERSION='([^']+)'", text, re.M).group(1)
            if state.get('migrate'):  # a new version changes the data as it starts, even if it then fails
                state['volumes']['hubtest_data']['db.txt'] = f'migrated by {version}'
        if version is None:
            return 1
        if version == state.get('fail_up_version'):
            return 1
        state['running'] = version
    elif args[0] == 'exec':
        if not state.get('running'):
            print('service "hub" is not running', file=sys.stderr)
            return 1
        if 'update_bridge.py' in args:  # the hub's side of the updater: answers from state['hub'], calls kept in state['hub_calls']
            verb = args[args.index('update_bridge.py') + 1]
            state.setdefault('hub_calls', []).append([verb, json.loads(sys.stdin.read() or '{}')])
            if 'hub' not in state:
                print("python: can't open file 'update_bridge.py'", file=sys.stderr)
                return 2
            if verb == 'report' and state['hub_calls'][-1][1].get('event') == 'checked':  # a check answers "Check now"
                state['hub'] = dict(state['hub'], check_now=False, **state.pop('hub_after_check', {}))
            answer = dict(state['hub'])
            print(json.dumps(dict(answer, ok=True)))
            return 0
        ok = state['running'] != state.get('fail_health_version')
        print(json.dumps({'ok': ok, 'version': state['running']} if ok else {'ok': False}))
    return 0


def docker(state, args):
    if args[0] == 'info':
        print('29.0.0')
    elif args[:2] == ['image', 'inspect']:
        return 0 if args[2] in state['images'] else 1
    elif args[:2] == ['volume', 'inspect']:
        return 0 if args[2] in state['volumes'] else 1
    elif args[:2] == ['image', 'tag']:
        state['images'][args[3]] = state['images'][args[2]]
    elif args[:2] == ['image', 'rm']:
        state['images'].pop(args[2], None)
    elif args[0] == 'run':
        where = mounts(args)
        volume, folder = where['/v'], Path(where['/backup'])
        if 'tar' in args[args.index('--entrypoint') + 1]:
            (folder / args[-2].split('/')[-1]).write_text(json.dumps(state['volumes'][volume]))
        else:
            state['volumes'][volume] = json.loads((folder / args[-1]).read_text())
    return 0


def main():
    state = json.loads(STATE.read_text())
    args = sys.argv[1:]
    state.setdefault('calls', []).append(' '.join(args[:3]))
    code = compose(state, args[1:]) if args[0] == 'compose' else docker(state, args)
    STATE.write_text(json.dumps(state))
    return code


if __name__ == '__main__':
    sys.exit(main())
