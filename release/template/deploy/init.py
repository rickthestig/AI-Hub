"""Initialize a standalone test instance; credentials persist in a private volume.
There is no default login: the first step in the browser is creating your own sign-in, which needs the setup code made here.
  python deploy/init.py --show-login   also print where to go and the setup code
  python deploy/init.py --new-code     replace the setup code (it only works until your sign-in exists)"""
import ipaddress
import os
import re
from pathlib import Path
import secrets
import sys
import subprocess
from urllib.parse import urlsplit

ROOT=Path('/secrets')
ALPHABET='ABCDEFGHJKMNPQRSTUVWXYZ23456789'   # no 0/O or 1/I/L to confuse

def _write_secret(path, text):
    tmp = path.with_name(path.name + '.new')
    try:
        os.unlink(tmp)
    except FileNotFoundError:
        pass
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(text)
        os.chmod(tmp, 0o400)
        os.chown(tmp, 1000, 1000)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise

HUB_PATH=re.compile(r'^(?:/[A-Za-z0-9_-]+)+$')   # /ai, /tools/hub: plain names only, because the path goes into nginx locations and a regex

# HTTPS at the gateway itself, for the FIPS image (hub 1.281.0, deploy/fips/compose.yaml, docs/fips.md): TLS 1.2 and 1.3 with approved suites and curves.
TLS_LINES='''listen 8443 ssl;
    ssl_certificate /tls/fullchain.pem;
    ssl_certificate_key /tls/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers ECDHE-ECDSA-AES256-GCM-SHA384:ECDHE-RSA-AES256-GCM-SHA384:ECDHE-ECDSA-AES128-GCM-SHA256:ECDHE-RSA-AES128-GCM-SHA256;
    ssl_ecdh_curve SecP256r1MLKEM768:prime256v1:secp384r1;
    ssl_session_cache shared:hub:2m;'''

def gateway_conf(template,path='/ai',trusted='',tls=False):
    """The gateway's nginx.conf (hub 1.85.0): the hub under `path` (AI_HUB_PATH, default /ai; the hub reads the same value as PUBLIC_PREFIX)
    and, when `trusted` names your own proxy (AI_TRUSTED_PROXY: addresses or networks, comma separated), the client address it forwards, so
    sign-in lockouts count each person and not the proxy. tls: the gateway takes HTTPS on 8443 and says so to the hub."""
    if tls: template=template.replace('listen 8080;',TLS_LINES).replace('proxy_set_header X-Real-IP $remote_addr;','proxy_set_header X-Real-IP $remote_addr; proxy_set_header X-Forwarded-Proto https;')
    path=(path or '/ai').rstrip('/') or '/ai'
    if not HUB_PATH.match(path): raise SystemExit('AI_HUB_PATH must look like /ai or /tools/hub (letters, digits, - and _)')
    lines=[]
    for item in (x.strip() for x in (trusted or '').split(',')):
        if not item: continue
        try: net=ipaddress.ip_network(item,strict=False)
        except ValueError: raise SystemExit('AI_TRUSTED_PROXY must list IP addresses or networks, such as 172.18.0.0/16: '+item)
        lines.append(f'set_real_ip_from {net};')
    if lines: lines+=['real_ip_header X-Forwarded-For;','real_ip_recursive on;']
    return template.replace('__AI_HUB_PATH__',path).replace('# __TRUSTED_PROXY__','\n  '.join(lines) or '# AI_TRUSTED_PROXY is not set')

def new_code(path):
    code=''.join(secrets.choice(ALPHABET) for _ in range(20))   # about 99 bits
    _write_secret(path, '-'.join(code[i:i+5] for i in range(0,20,5))+'\n')

def main():
    os.umask(0o077)
    if os.environ.get('AI_HUB_FIPS'):   # the web token and the setup code come from the FIPS module's generator, or nothing is made (docs/fips.md)
        sys.path.insert(0,'/app'); from hubstore import fips; fips.start()
    ROOT.mkdir(exist_ok=True); ROOT.chmod(0o755)
    origin=os.environ.get('PUBLIC_ORIGIN','http://localhost:8080').rstrip('/')
    url=urlsplit(origin)
    if url.scheme not in ('http','https') or not url.hostname or url.username or url.password or url.path or url.query or url.fragment:
        raise SystemExit('AI_HUB_ORIGIN must be an http(s) origin with no path or credentials')
    if url.scheme=='http' and url.hostname not in ('localhost','127.0.0.1','::1'):
        raise SystemExit('Use HTTPS for non-loopback access')
    token_file=ROOT/'web-token'
    if not token_file.exists(): _write_secret(token_file, secrets.token_urlsafe(48))
    else: os.chown(token_file, 1000, 1000); token_file.chmod(0o400)
    code_file=ROOT/'setup-code'
    if not code_file.exists() or '--new-code' in sys.argv: new_code(code_file)
    path=(os.environ.get('AI_HUB_PATH') or '/ai').rstrip('/') or '/ai'
    (ROOT/'nginx.conf').write_text(gateway_conf(Path('/app/deploy/nginx.conf.template').read_text(),path,os.environ.get('AI_TRUSTED_PROXY',''),os.environ.get('AI_HUB_TLS','')=='1'))
    (ROOT/'nginx.conf').chmod(0o644)
    data=Path('/data');data.mkdir(exist_ok=True);os.chown(data,1000,1000);data.chmod(0o700)
    def as_owner():
        os.setgid(1000); os.setuid(1000)
    subprocess.run([sys.executable,'/app/deploy/seed.py'],check=True,env={**os.environ,'AI_DATA':'/data'},preexec_fn=as_owner)
    if '--show-login' in sys.argv or '--new-code' in sys.argv:
        print('Open: '+origin+path+'/\nCreate your sign-in there with this setup code: '+code_file.read_text().strip()+'\nThe code only works until your sign-in exists. After that, just sign in.')
    else: print('Initialized. Show the setup code with: docker compose run --rm init python deploy/init.py --show-login')

if __name__=='__main__': main()
