"""Where a secret's value lives when it is kept in the system's own store (--from keyring, the default): the macOS keychain (security, with the
value never on a command line), the Secret Service on Linux (secret-tool) or Windows Credential Manager. Part of secrets_local.py until
client aihub-1.57.0; secrets_local.py still offers every name below."""
import subprocess
import sys


def _mac_set(name, value):
    """Store a value in the macOS keychain without putting it on a command line, where other programs here could read it (aihub-1.57.0):
    the command goes to `security -i` on its input, with the value as hex (-X), and is read back to make sure it was stored."""
    if not secrets_local.NAME_RE.fullmatch(name):
        raise secrets_local.SecretError(f'{name!r} is not a secret name')
    command = f'add-generic-password -a {name} -s {secrets_local.SERVICE} -U -X {value.encode("utf-8").hex()}\n'
    r = subprocess.run(['security', '-i'], input=command, capture_output=True, text=True, timeout=60)
    back = subprocess.run(['security', 'find-generic-password', '-a', name, '-s', secrets_local.SERVICE, '-w'], capture_output=True, text=True, timeout=60)
    stored = back.stdout.rstrip('\n')
    if r.returncode or back.returncode or stored not in (value, value.encode('utf-8').hex()):
        raise secrets_local.SecretError('The keychain refused it: ' + (r.stderr.strip() or back.stderr.strip() or 'it could not be read back'))

# ---- where values live ----------------------------------------------------------------------------------------------------------------
def _keyring_set(name, value):
    if sys.platform == 'win32':
        _win_cred('write', name, value)
    elif sys.platform == 'darwin':
        _mac_set(name, value)
    else:
        try:
            r = subprocess.run(['secret-tool', 'store', '--label', f'AI Hub {name}', 'service', secrets_local.SERVICE, 'account', name],
                               input=value, capture_output=True, text=True)
        except FileNotFoundError:
            raise secrets_local.SecretError('No keychain here (secret-tool is not installed): use --from stored, or install libsecret-tools') from None
        if r.returncode:
            raise secrets_local.SecretError('The Secret Service refused it: ' + (r.stderr.strip() or 'status ' + str(r.returncode)))

def _keyring_get(name):
    if sys.platform == 'win32':
        return _win_cred('read', name)
    if sys.platform == 'darwin':
        r = subprocess.run(['security', 'find-generic-password', '-a', name, '-s', secrets_local.SERVICE, '-w'], capture_output=True, text=True)
    else:
        try:
            r = subprocess.run(['secret-tool', 'lookup', 'service', secrets_local.SERVICE, 'account', name], capture_output=True, text=True)
        except FileNotFoundError:
            return None
    return r.stdout.rstrip('\r\n') if r.returncode == 0 else None

def _keyring_remove(name):
    if sys.platform == 'win32':
        _win_cred('delete', name)
    elif sys.platform == 'darwin':
        subprocess.run(['security', 'delete-generic-password', '-a', name, '-s', secrets_local.SERVICE], capture_output=True)
    else:
        try:
            subprocess.run(['secret-tool', 'clear', 'service', secrets_local.SERVICE, 'account', name], capture_output=True)
        except FileNotFoundError:
            pass

def _win_cred(action, name, value=None):
    """Windows Credential Manager through advapi32 (generic credentials named ai-hub:NAME)."""
    import ctypes
    from ctypes import wintypes

    class CRED(ctypes.Structure):
        _fields_ = [('Flags', wintypes.DWORD), ('Type', wintypes.DWORD), ('TargetName', wintypes.LPWSTR), ('Comment', wintypes.LPWSTR),
                    ('LastWritten', wintypes.FILETIME), ('CredentialBlobSize', wintypes.DWORD), ('CredentialBlob', ctypes.POINTER(ctypes.c_char)),
                    ('Persist', wintypes.DWORD), ('AttributeCount', wintypes.DWORD), ('Attributes', ctypes.c_void_p),
                    ('TargetAlias', wintypes.LPWSTR), ('UserName', wintypes.LPWSTR)]
    adv = ctypes.WinDLL('advapi32', use_last_error=True)
    target = f'{secrets_local.SERVICE}:{name}'
    if action == 'write':
        blob = value.encode('utf-16-le')
        c = CRED(Type=1, TargetName=target, CredentialBlobSize=len(blob), Persist=2, UserName=name)
        c.CredentialBlob = ctypes.cast(ctypes.create_string_buffer(blob, len(blob)), ctypes.POINTER(ctypes.c_char))
        if not adv.CredWriteW(ctypes.byref(c), 0):
            raise secrets_local.SecretError('Windows Credential Manager refused it (error %d)' % ctypes.get_last_error())
        return None
    if action == 'delete':
        adv.CredDeleteW(target, 1, 0)
        return None
    p = ctypes.POINTER(CRED)()
    if not adv.CredReadW(target, 1, 0, ctypes.byref(p)):
        return None
    try:
        return ctypes.string_at(p.contents.CredentialBlob, p.contents.CredentialBlobSize).decode('utf-16-le')
    finally:
        adv.CredFree(p)


# Last, so that either module can be imported first: secrets_local.py imports the names above from here.
from . import secrets_local
