"""Start the hub: set the environment the hub reads, then run uvicorn on the gateway app.
Input: config. Runs until stopped."""
import os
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


def run(cfg):
    os.environ.update(environment(cfg))
    os.chdir(REPO)   # server.py finds static/ and client/ from here; started from anywhere else (a systemd entry starts in the home folder) the hub used to stop at once
    if os.name != 'nt':
        os.umask(0o077)   # what the hub writes from here on is this user's only (secrets_files.private_data covers what is there already)
    sys.path.insert(0, str(REPO))
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import uvicorn
    print(f"AI Hub on {cfg['origin']}/ai/  (listening on {cfg['host']}:{cfg['port']}; data in {cfg['data_dir']})", flush=True)
    uvicorn.run('gateway_app:app', host=cfg['host'], port=cfg['port'], log_level=cfg['log_level'], access_log=False)
