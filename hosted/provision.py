"""Making a team's folder and starting or stopping its hub (docs/hosted-hub.md, How a team's hub runs).

Each team's folder (AI_HOSTED_TEAMS/<team id>, readable by this machine's service user only) holds everything of that team and nothing else:
  data/               the team hub's AI_DATA: its database, stored files, keys, encryption key and backups
  secrets/web_token   the team hub's own portal token
  secrets/setup_code  the one-time code its owner signs in with the first time (first-run setup, hubweb/first_run.py)
  hosted/limits.json  what its hub enforces (usage.write_limits; hubstore/hosted_limits.py reads it). The folder, not the file, is mounted
                      read-only in a container, so a rewritten file is seen at once
  team.env            the settings its hub starts with
  compose.yaml        a hardened Docker Compose file for it: its own network, this machine's address only, no added privileges

Three ways to run it (AI_HOSTED_PROVISIONER):
- plan (default): write the folder and stop there. Nothing is started; the operator page shows the command that would start it.
- process: start the hub as a local process on 127.0.0.1:<port> (for trying the service on one machine; no container walls between teams).
- compose: write the folder and, only with AI_HOSTED_RUN_DOCKER=1, run docker compose up -d / stop for it."""
import json, os, secrets, shutil, signal, subprocess, sys, time
from pathlib import Path
from hosted import config

IMAGE_ENV='AI_HOSTED_IMAGE'; DEFAULT_IMAGE='ai-hub:hosted'
KEEP_ENV=('PATH','HOME','LANG','LC_ALL','PYTHONPATH','TZ','SSL_CERT_FILE','REQUESTS_CA_BUNDLE')   # all a team's local process inherits

def folder(team_id):
 """A team's folder, which must stay inside the teams' root (team ids are made here, never typed by a visitor)."""
 root=config.teams_root().resolve(); p=(root/team_id).resolve()
 if p.parent!=root or not team_id.startswith('tm_'): raise ValueError('Bad team folder')
 return p
def setup_code():
 """Sixteen letters and digits in four groups, easy to read aloud (no 0/O or 1/I)."""
 abc='ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
 raw=''.join(secrets.choice(abc) for _ in range(16))
 return '-'.join(raw[i:i+4] for i in range(0,16,4))
def _write(p,text,mode=0o600):
 p.write_text(text,encoding='utf-8'); p.chmod(mode)
def env_for(team,container=False):
 """The settings a team's hub starts with. Inside a container the folder's parts are mounted at fixed paths."""
 f=folder(team['id'])
 base=dict(AI_DATA='/data',WEB_TOKEN_FILE='/run/secrets/web_token',AI_SETUP_CODE_FILE='/run/secrets/setup_code',AI_HOSTED_LIMITS='/run/hosted/limits.json') if container else \
      dict(AI_DATA=str(f/'data'),WEB_TOKEN_FILE=str(f/'secrets'/'web_token'),AI_SETUP_CODE_FILE=str(f/'secrets'/'setup_code'),AI_HOSTED_LIMITS=str(f/'hosted'/'limits.json'))
 return base|dict(PUBLIC_ORIGIN=team['origin'],AI_HUB_NAME=team['name'][:60],AI_HOSTED_TEAM=team['id'],AI_BACKUP_COPY_DIRS='')
COMPOSE='''# The hosted team hub for {name} ({slug}, {id}), made by the hosted control plane (docs/hosted-hub.md). Edit the plan, not this file.
name: aihub-{id_dash}
services:
  hub:
    image: {image}
    restart: unless-stopped
    user: "1000:1000"
    environment:
{env}
    volumes:
      - ./data:/data
      - ./secrets/web_token:/run/secrets/web_token:ro
      - ./secrets/setup_code:/run/secrets/setup_code:ro
      - ./hosted:/run/hosted:ro
    ports:
      - "127.0.0.1:{port}:8790"      # this machine only: a proxy you run in front decides what reaches it
    networks: [team]
    read_only: true
    tmpfs: ["/tmp:size=256m,mode=1777"]
    cap_drop: [ALL]
    security_opt: [no-new-privileges:true]
    mem_limit: {mem}
    cpus: {cpus}
    pids_limit: 256
    logging:
      driver: json-file
      options: {{max-size: "10m", max-file: "3"}}
networks:
  team: {{}}                         # its own network: no other team's hub is on it
'''
def compose_text(team):
 env='\n'.join(f'      {k}: {json.dumps(v)}' for k,v in env_for(team,container=True).items())
 return COMPOSE.format(name=team['name'].replace('\n',' ')[:60],slug=team['slug'],id=team['id'],id_dash=team['id'].replace('_','-'),
                       image=os.environ.get(IMAGE_ENV,DEFAULT_IMAGE),env=env,port=int(team['port']),
                       mem=os.environ.get('AI_HOSTED_TEAM_MEMORY','1g'),cpus=os.environ.get('AI_HOSTED_TEAM_CPUS','1'))
def prepare(team):
 """Make the team's folder (once) and write its files. Returns the setup code when it was made now (shown once), else ''."""
 f=folder(team['id']); new=not f.exists()
 for d in (f,f/'data',f/'secrets',f/'hosted'): d.mkdir(mode=0o700,parents=True,exist_ok=True)
 code=''
 if not (f/'secrets'/'web_token').exists(): _write(f/'secrets'/'web_token',secrets.token_urlsafe(32))
 if new or not (f/'secrets'/'setup_code').exists(): code=setup_code(); _write(f/'secrets'/'setup_code',code)
 _write(f/'team.env',''.join(f'{k}={v}\n' for k,v in env_for(team,container=True).items()))
 _write(f/'compose.yaml',compose_text(team),0o600)
 return code
def start_command(team): return f"cd {folder(team['id'])} && docker compose up -d"

# ---- running it ------------------------------------------------------------------------------------------------------------------------------
def _pid(f):
 try: return int((f/'run.pid').read_text())
 except (OSError,ValueError): return 0
def _alive(pid,port):
 """Whether pid is still this team's hub process (its command line names the hub and its port), so a reused pid is never signalled."""
 try: cmd=Path(f'/proc/{pid}/cmdline').read_bytes().replace(b'\0',b' ').decode(errors='replace')
 except OSError: return False
 return 'server:app' in cmd and f'--port {port}' in cmd
def start(team):
 """Start the team's hub the configured way. Returns (state, note)."""
 how=config.provisioner(); f=folder(team['id'])
 if how=='process':
  pid=_pid(f)
  if pid and _alive(pid,team['port']): return 'running',f'Already running (process {pid})'
  env={k:os.environ[k] for k in KEEP_ENV if k in os.environ}|env_for(team)
  log=open(f/'hub.log','ab')
  p=subprocess.Popen([sys.executable,'-m','uvicorn','server:app','--host','127.0.0.1','--port',str(team['port']),'--no-access-log'],
                     cwd=str(config.hub_source()),env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
  log.close(); _write(f/'run.pid',str(p.pid))
  return 'running',f"Started on 127.0.0.1:{team['port']} (process {p.pid})"
 if how=='compose' and config.run_docker():
  r=subprocess.run(['docker','compose','-f',str(f/'compose.yaml'),'up','-d'],cwd=str(f),capture_output=True,text=True,timeout=300)
  if r.returncode: raise RuntimeError('docker compose up failed: '+(r.stderr or r.stdout)[-600:])
  return 'running','Started with Docker Compose'
 return 'ready','Not started (plan only): '+start_command(team)
def stop(team):
 """Stop the team's hub if this service started it. Returns a note."""
 how=config.provisioner(); f=folder(team['id'])
 if how=='process':
  pid=_pid(f)
  if pid and _alive(pid,team['port']):
   os.kill(pid,signal.SIGTERM)
   for _ in range(50):
    if not _alive(pid,team['port']): break
    time.sleep(0.1)
   return f'Stopped process {pid}'
  return 'It was not running'
 if how=='compose' and config.run_docker():
  r=subprocess.run(['docker','compose','-f',str(f/'compose.yaml'),'stop'],cwd=str(f),capture_output=True,text=True,timeout=300)
  if r.returncode: raise RuntimeError('docker compose stop failed: '+(r.stderr or r.stdout)[-600:])
  return 'Stopped with Docker Compose'
 return 'Nothing was started by this service'
def running(team):
 if config.provisioner()=='process':
  pid=_pid(folder(team['id'])); return bool(pid and _alive(pid,team['port']))
 return None   # not known here (plan only, or Docker run by someone else)
def purge(team):
 """Delete the team's whole folder. Only teams.purge calls this, after the team is closed and the operator typed its slug."""
 f=folder(team['id'])
 if f.exists(): shutil.rmtree(f)
