"""Initialize a standalone test instance; credentials persist in a private volume."""
import base64
import hashlib
import os
from pathlib import Path
import secrets
import sys
import subprocess
from urllib.parse import urlsplit

ROOT=Path('/secrets')

def main():
    os.umask(0o077)
    ROOT.mkdir(exist_ok=True); ROOT.chmod(0o755)
    origin=os.environ.get('PUBLIC_ORIGIN','http://localhost:8080').rstrip('/')
    url=urlsplit(origin)
    if url.scheme not in ('http','https') or not url.hostname or url.username or url.password or url.path or url.query or url.fragment:
        raise SystemExit('AI_HUB_ORIGIN must be an http(s) origin with no path or credentials')
    if url.scheme=='http' and url.hostname not in ('localhost','127.0.0.1','::1'):
        raise SystemExit('Use HTTPS for non-loopback access')
    password_file=ROOT/'admin-password'
    if not password_file.exists(): password_file.write_text(secrets.token_urlsafe(32))
    password=password_file.read_text().strip()
    token_file=ROOT/'web-token'
    if not token_file.exists(): token_file.write_text(secrets.token_urlsafe(48))
    token_file.chmod(0o444)
    # Random 256-bit password; nginx supports the RFC 2307 SHA format.
    digest=base64.b64encode(hashlib.sha1(password.encode()).digest()).decode()
    (ROOT/'htpasswd').write_text('admin:{SHA}'+digest+'\n'); (ROOT/'htpasswd').chmod(0o444)
    template=Path('/app/deploy/nginx.conf.template').read_text()
    (ROOT/'nginx.conf').write_text(template.replace('__WEB_TOKEN__',token_file.read_text().strip()))
    (ROOT/'nginx.conf').chmod(0o644)
    data=Path('/data');data.mkdir(exist_ok=True);os.chown(data,1000,1000);data.chmod(0o700)
    def as_owner():
        os.setgid(1000); os.setuid(1000)
    subprocess.run([sys.executable,'/app/deploy/seed.py'],check=True,env={**os.environ,'AI_DATA':'/data'},preexec_fn=as_owner)
    if '--show-login' in sys.argv:
        print('Open: '+origin+'/ai/\nUsername: admin\nPassword: '+password)
    else: print('Initialized. Show login with: docker compose run --rm init python deploy/init.py --show-login')

if __name__=='__main__': main()
