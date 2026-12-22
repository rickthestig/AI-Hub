"""Every hosted-mode setting (docs/hosted-hub.md, Settings), read from the environment each time it is used."""
import ipaddress, os
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]   # the hub's own source: each team's hub runs this same code
BILLING=('test','none')   # the only billing providers built in; a real payment provider is not, and going live with one is the owner's decision
PROVISIONERS=('plan','process','compose')
NOT_PUBLIC=('The hosted service listens only on this machine. Making it reachable from outside is the owner\'s decision: set AI_HOSTED_PUBLIC=1 '
            'together with AI_HOSTED_BIND (docs/hosted-hub.md, Going public).')

def on():
 """Whether the control plane may run at all (AI_HOSTED=1). The ordinary hub never reads this."""
 return os.environ.get('AI_HOSTED','').strip()=='1'
def data():
 """The control plane's own folder: its database, operator token and the teams' folders (unless AI_HOSTED_TEAMS names another)."""
 p=Path(os.environ.get('AI_HOSTED_DATA','/hosted')); p.mkdir(mode=0o700,parents=True,exist_ok=True); return p
def teams_root():
 p=Path(os.environ.get('AI_HOSTED_TEAMS') or data()/'teams'); p.mkdir(mode=0o700,parents=True,exist_ok=True); return p
def db_path(): return data()/'hosted.sqlite3'
def origin():
 """The sign-up site's own address, used in the links the outbox's mail holds."""
 return os.environ.get('AI_HOSTED_ORIGIN','http://127.0.0.1:8792').rstrip('/')
def team_domain():
 """With AI_HOSTED_TEAM_DOMAIN (such as hub.example.com) each team's hub is https://<slug>.<domain>; without it, http://127.0.0.1:<port>."""
 return os.environ.get('AI_HOSTED_TEAM_DOMAIN','').strip().strip('.').lower()
def team_origin(slug,port):
 d=team_domain()
 return f'https://{slug}.{d}' if d else f'http://127.0.0.1:{port}'
def ports():
 """The ports teams' hubs listen on, on this machine (AI_HOSTED_PORTS, default 18800-18999)."""
 raw=os.environ.get('AI_HOSTED_PORTS','18800-18999')
 try:
  a,b=(int(x) for x in raw.split('-',1))
  if 1024<=a<=b<=65535: return a,b
 except ValueError: pass
 raise RuntimeError(f'AI_HOSTED_PORTS must be a range such as 18800-18999, not {raw!r}')
def billing():
 name=os.environ.get('AI_HOSTED_BILLING','test').strip().lower() or 'test'
 if name not in BILLING: raise RuntimeError(f'AI_HOSTED_BILLING={name!r} is not built in: only test (charges nothing) and none. A real payment provider is the owner\'s decision and is not part of this hub.')
 return name
def provisioner():
 name=os.environ.get('AI_HOSTED_PROVISIONER','plan').strip().lower() or 'plan'
 if name not in PROVISIONERS: raise RuntimeError('AI_HOSTED_PROVISIONER must be plan, process or compose')
 return name
def run_docker():
 """Whether the compose provisioner may run docker itself (AI_HOSTED_RUN_DOCKER=1). Without it, it only writes each team's compose file."""
 return os.environ.get('AI_HOSTED_RUN_DOCKER','').strip()=='1'
def bind():
 """Where the front listens. Refuses an address that is not this machine's own unless AI_HOSTED_PUBLIC=1."""
 host=os.environ.get('AI_HOSTED_BIND','127.0.0.1').strip() or '127.0.0.1'
 if host!='localhost':
  try: loop=ipaddress.ip_address(host).is_loopback
  except ValueError: loop=False
  in_container=os.environ.get('AI_HOSTED_CONTAINER','').strip()=='1' and host in ('0.0.0.0','::')   # deploy/hosted: the port is published on 127.0.0.1 only
  if not loop and not in_container and os.environ.get('AI_HOSTED_PUBLIC','').strip()!='1': raise RuntimeError(NOT_PUBLIC)
 return host
def port(): return int(os.environ.get('AI_HOSTED_PORT','8792'))
def operator_token_file(): return Path(os.environ.get('AI_HOSTED_OPERATOR_TOKEN_FILE') or data()/'operator-token')
def hub_source(): return Path(os.environ.get('AI_HOSTED_HUB_SOURCE') or ROOT)
def trust_proxy():
 """Whether to take the visitor's address from X-Forwarded-For (AI_HOSTED_TRUST_PROXY=1, only behind a proxy you run)."""
 return os.environ.get('AI_HOSTED_TRUST_PROXY','').strip()=='1'
