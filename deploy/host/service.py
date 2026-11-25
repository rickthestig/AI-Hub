"""Write (never enable) a start-at-login entry for the hub and print the one command that turns it on.
Linux: a systemd user unit. Windows: a .cmd launcher plus the schtasks command. Input: config, config path. Output: files and text."""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _command(config_path):
    cmd = [sys.executable, str(HERE / 'host.py')]
    if config_path:
        cmd += ['--config', str(Path(config_path).resolve())]
    return cmd + ['run']


def _quote(parts):
    return ' '.join(f'"{p}"' if ' ' in p else p for p in parts)


def install_text(config_path=None):
    """Create the launcher file and return the instructions to show the user."""
    if os.name == 'nt':
        launcher = HERE / 'aihub-host.cmd'
        launcher.write_text('@echo off\r\n' + _quote(_command(config_path)) + '\r\n', encoding='utf-8')
        return (f'Wrote {launcher}\nTo start the hub at every sign-in, run this once in PowerShell:\n'
                f'  schtasks /Create /TN "AI Hub" /TR "{launcher}" /SC ONLOGON /RL LIMITED\n'
                'To remove it: schtasks /Delete /TN "AI Hub" /F')
    unit_dir = Path.home() / '.config' / 'systemd' / 'user'
    unit_dir.mkdir(parents=True, exist_ok=True)
    unit = unit_dir / 'aihub-host.service'
    unit.write_text('[Unit]\nDescription=AI Hub (no Docker)\nAfter=network.target\n\n[Service]\n'
                    f'ExecStart={_quote(_command(config_path))}\nRestart=on-failure\nRestartSec=5\n\n'
                    '[Install]\nWantedBy=default.target\n', encoding='utf-8')
    return (f'Wrote {unit}\nTo start it now and at every boot, run:\n'
            '  systemctl --user daemon-reload && systemctl --user enable --now aihub-host.service\n'
            '  loginctl enable-linger $USER   # keep it running when you are signed out\n'
            'Logs: journalctl --user -u aihub-host.service')
