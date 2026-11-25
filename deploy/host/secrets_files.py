"""Create and show the hub's two secret files: the web token (internal, never shown) and the first-run setup code.
Input: config. Output: files in secrets_dir, readable only by this user where the OS supports it."""
import os
import secrets
from pathlib import Path

CODE_ALPHABET = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789'  # 31 easy-to-read characters; 20 of them are about 99 bits


def _write_private(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.new')
    tmp.write_text(text + '\n', encoding='utf-8')
    if os.name != 'nt':
        tmp.chmod(0o600)
    os.replace(tmp, path)


def code_path(cfg): return Path(cfg['secrets_dir']) / 'setup-code'
def token_path(cfg): return Path(cfg['secrets_dir']) / 'web-token'


def new_code(cfg):
    raw = ''.join(secrets.choice(CODE_ALPHABET) for _ in range(20))
    code = '-'.join(raw[i:i + 5] for i in range(0, 20, 5))
    _write_private(code_path(cfg), code)
    return code


def ensure(cfg):
    """Create whatever is missing. Returns True when a setup code was just made."""
    Path(cfg['data_dir']).mkdir(parents=True, exist_ok=True)
    if not token_path(cfg).exists() or not token_path(cfg).read_text().strip():
        _write_private(token_path(cfg), secrets.token_urlsafe(48))
    if not code_path(cfg).exists() or not code_path(cfg).read_text().strip():
        new_code(cfg)
        return True
    return False


def read_code(cfg):
    return code_path(cfg).read_text(encoding='utf-8').strip() if code_path(cfg).exists() else ''
