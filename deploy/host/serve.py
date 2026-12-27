"""Start the hub: set the environment the hub reads, then run uvicorn on the gateway app.
Input: config. Runs until stopped."""
import os
import socket
import sys
from pathlib import Path

import secrets_files
from config import REPO


def environment(cfg):
    env = {
        'AI_DATA': str(cfg['data_dir']),
        'WEB_TOKEN_FILE': str(secrets_files.token_path(cfg)),
        'AI_SETUP_CODE_FILE': str(secrets_files.code_path(cfg)),
        'PUBLIC_ORIGIN': cfg['origin'],
        'PUBLIC_PREFIX': '/ai',
        'AI_BACKUP_HOURS': str(cfg['backup_hours']),
        'AI_BACKUP_KEEP': str(cfg['backup_keep']),
    }
    if cfg['extra_hosts']:
        env['AI_EXTRA_HOSTS'] = ','.join(str(h) for h in cfg['extra_hosts'])
    if cfg['alert_webhook']:
        env['AI_ALERT_WEBHOOK'] = cfg['alert_webhook']
    return env


def listen(family, host, port):
    s = socket.socket(family, socket.SOCK_STREAM)
    try:
        if family == socket.AF_INET6:
            s.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
        if os.name != 'nt':   # on Windows it would let a second hub take the same port
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind((host, port))
    except OSError:
        s.close()
        raise
    return s


def both_loopbacks(host, port):
    """127.0.0.1 and this computer's other loopback address, ::1 (hub 1.329.0). Windows tries ::1 first for "localhost" and waited two seconds at every
    call of the client before it went on to 127.0.0.1. None where the hub listens elsewhere or there is no IPv6: then uvicorn listens as before."""
    if host not in ('127.0.0.1', 'localhost') or not socket.has_ipv6:
        return None
    try:
        six = listen(socket.AF_INET6, '::1', port)
    except OSError:
        return None
    try:
        return [listen(socket.AF_INET, '127.0.0.1', port or six.getsockname()[1]), six]
    except OSError:
        six.close()
        return None


def run(cfg):
    os.environ.update(environment(cfg))
    os.chdir(REPO)   # server.py finds static/ and client/ from here; started from anywhere else (a systemd entry starts in the home folder) the hub used to stop at once
    if os.name != 'nt':
        os.umask(0o077)   # what the hub writes from here on is this user's only (secrets_files.private_data covers what is there already)
    sys.path.insert(0, str(REPO))
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import uvicorn
    print(f"AI Hub on {cfg['origin']}/ai/  (listening on {cfg['host']}:{cfg['port']}; data in {cfg['data_dir']})", flush=True)
    how = dict(log_level=cfg['log_level'], access_log=False)
    socks = both_loopbacks(cfg['host'], cfg['port'])
    if socks:
        uvicorn.Server(uvicorn.Config('gateway_app:app', **how)).run(sockets=socks)
    else:
        uvicorn.run('gateway_app:app', host=cfg['host'], port=cfg['port'], **how)
