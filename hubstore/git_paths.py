"""Shared filename exclusions used by Git sync and local release checks. No database imports."""
GL_PRIVATE_PARTS={'.git','.aihub','.ssh','node_modules','web-token','key.txt','client-config.json','credentials.json','config.json','backups','id_rsa','id_ed25519'}
GL_PRIVATE_ENDS=('.zip','.key','.pem','.p12','.pfx','.db','.sqlite','.sqlite3','.db-wal','.db-shm')

def private_path(path):
 parts=path.lower().split('/')
 return bool(GL_PRIVATE_PARTS&set(parts)) or parts[-1].endswith(GL_PRIVATE_ENDS) or any(p.startswith('.env') for p in parts)
