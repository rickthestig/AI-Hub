"""Create and show the hub's two secret files: the web token (internal, never shown) and the first-run setup code.
Input: config. Output: files in secrets_dir, readable only by this user where the OS supports it."""
import contextlib
import os
import secrets
from pathlib import Path

CODE_ALPHABET = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789'  # 31 easy-to-read characters; 20 of them are about 99 bits


def _write_private(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    if os.name != 'nt':
        os.chmod(path.parent, 0o700)
    tmp = path.with_name(path.name + '.new')
    data = (text + '\n').encode('utf-8')
    if os.name != 'nt':
        with contextlib.suppress(FileNotFoundError):
            os.unlink(tmp)
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, 'wb') as f:
                f.write(data)
        except Exception:
            with contextlib.suppress(OSError):
                os.unlink(tmp)
            raise
    else:
        tmp.write_bytes(data)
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
    private_data(cfg)
    if not token_path(cfg).exists() or not token_path(cfg).read_text().strip():
        _write_private(token_path(cfg), secrets.token_urlsafe(48))
    if not code_path(cfg).exists() or not code_path(cfg).read_text().strip():
        new_code(cfg)
        return True
    return False


def private_data(cfg):
    """The data folder holds every project, memory and sign-in record: open to this user only, as are the database and the backups in it. Without
    this they follow the computer's umask, which on many systems lets every account there read them. Not for Windows, where a folder under your
    profile already is. Returns the paths that could not be changed (another user owns them), and says so."""
    if os.name == 'nt':
        return []
    data, left = Path(cfg['data_dir']), []
    backups = data / 'backups'
    inside = [p for p in backups.rglob('*') if not p.is_symlink()] if backups.is_dir() and not backups.is_symlink() else []
    for path in [data, *(p for p in data.glob('*.sqlite3*') if p.is_file() and not p.is_symlink()), *([backups] if backups.is_dir() else []), *inside]:
        mode = 0o700 if path.is_dir() else 0o600
        try:
            if path.stat().st_mode & 0o777 != mode:
                os.chmod(path, mode)
        except OSError:
            left.append(path)
    if left:
        print(f'Note: other accounts on this computer may be able to read {left[0]}' + (f' and {len(left) - 1} more' if len(left) > 1 else '')
              + ': it belongs to another user.', flush=True)
    return left


def read_code(cfg):
    return code_path(cfg).read_text(encoding='utf-8').strip() if code_path(cfg).exists() else ''
