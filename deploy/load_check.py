"""Memory load check: how much memory the hub needs when several of the largest requests arrive at once.

Run it where the hub's Python packages are installed, from the repository folder:   python deploy/load_check.py [--parallel 1 2 3 4]

It starts the hub on a free local port with a throwaway data folder, sends N of the largest requests at the same time, and reports the
server's peak memory (VmHWM, Linux only) for each N. The kinds of request:
  rpc   a checkpoint over /api/rpc carrying MAX_CHECKPOINT bytes of files in base64 (what an older client or a script sends)
  mcp   a checkpoint through the MCP tool (what Claude Duet and other connectors send), as large as the MCP library admits (4 MiB a body)
  blob  one file of MAX_FILE bytes, PUT raw to /api/blob (what the sync client sends for each file)
Compare the peaks with the container's mem_limit in compose.yaml (512 MiB). The hub holds at most AI_BODY_BUDGET_BYTES of large bodies in
memory at once (hubweb/bodies.py); later ones wait their turn. Run with --gate-off to see the numbers without that budget.
Nothing here touches a real hub: the data folder is deleted afterwards.
"""
import argparse, base64, concurrent.futures, json, os, shutil, socket, subprocess, sys, tempfile, time, urllib.error, urllib.request
from pathlib import Path

ROOT=Path(__file__).resolve().parent.parent
ORIGIN='https://load.check'
TOKEN='load-check-secret'


def free_port():
 with socket.socket() as s: s.bind(('127.0.0.1',0)); return s.getsockname()[1]


def peak_mib(pid):
 for line in Path(f'/proc/{pid}/status').read_text().splitlines():
  if line.startswith('VmHWM:'): return int(line.split()[1])/1024
 return float('nan')


def call(base,path,body,method='POST',headers=None,timeout=600):
 h={'Authorization':'Bearer '+TOKEN,'X-AI-Request':'1','Origin':ORIGIN,**(headers or {})}
 req=urllib.request.Request(base+path,data=body,headers=h,method=method)
 started=time.time()
 try:
  with urllib.request.urlopen(req,timeout=timeout) as r: r.read(); status=r.status
 except urllib.error.HTTPError as e: e.read(); status=e.code
 return status,time.time()-started


def rpc(base,op,**args):
 req=urllib.request.Request(base+'/api/rpc',data=json.dumps({'op':op,'args':args}).encode(),headers={'Authorization':'Bearer '+TOKEN,'X-AI-Request':'1','Origin':ORIGIN,'Content-Type':'application/json'})
 with urllib.request.urlopen(req,timeout=60) as r: return json.load(r)


class Hub:
 def __init__(self,env):
  self.data=Path(tempfile.mkdtemp(prefix='aihub-load-')); (self.data/'web-token').write_text(TOKEN)
  self.port=free_port(); self.base=f'http://127.0.0.1:{self.port}'
  full={**os.environ,'AI_DATA':str(self.data),'WEB_TOKEN_FILE':str(self.data/'web-token'),'PUBLIC_ORIGIN':ORIGIN,'AI_BACKGROUND':'0',
        'AI_SETUP_CODE_FILE':str(self.data/'no-setup-code'),**env}
  self.proc=subprocess.Popen([sys.executable,'-m','uvicorn','server:app','--host','127.0.0.1','--port',str(self.port),'--no-access-log','--log-level','warning'],cwd=ROOT,env=full)
  for _ in range(200):
   try: urllib.request.urlopen(self.base+'/healthz',timeout=1).read(); break
   except OSError: time.sleep(0.1)
  else: self.close(); raise RuntimeError('The hub did not start')
 def close(self):
  self.proc.terminate()
  try: self.proc.wait(10)
  except subprocess.TimeoutExpired: self.proc.kill()
  shutil.rmtree(self.data,ignore_errors=True)


def files_for(total,per_file):
 """{path: base64} adding up to `total` bytes of incompressible content, no file over `per_file`."""
 out={}; left=total; n=0
 while left>0:
  size=min(per_file,left); out[f'big/{n}.bin']=base64.b64encode(os.urandom(size)).decode(); left-=size; n+=1
 return out


def run(kind,n,env,max_checkpoint,max_file):
 hub=Hub(env)
 try:
  projects=[rpc(hub.base,'create_project',name=f'load {kind} {i}')['id'] for i in range(n)]
  idle=peak_mib(hub.proc.pid)
  if kind in ('rpc','mcp'):
   if kind=='mcp':
    try: from mcp.server.transport_security import DEFAULT_MAX_REQUEST_BODY_SIZE as mcp_cap
    except ImportError: mcp_cap=4*1024*1024
    files=files_for(min(max_checkpoint,(mcp_cap-4096)*3//4),max_file)
   else: files=files_for(max_checkpoint,max_file)
   if kind=='rpc': bodies=[json.dumps({'op':'checkpoint','args':{'project_id':p,'base_revision':0,'summary':'load check','files':files}}).encode() for p in projects]
   else: bodies=[json.dumps({'jsonrpc':'2.0','id':1,'method':'tools/call','params':{'name':'checkpoint','arguments':{'project_id':p,'base_revision':0,'summary':'load check','files':files}}}).encode() for p in projects]
   del files
   path='/api/rpc' if kind=='rpc' else '/mcp'
   headers={'Content-Type':'application/json'} if kind=='rpc' else {'Content-Type':'application/json','Accept':'application/json, text/event-stream','Host':f'127.0.0.1:{hub.port}'}
   jobs=[(path,b,'POST',headers) for b in bodies]
  else:
   import hashlib
   blobs=[os.urandom(max_file) for _ in range(n)]
   jobs=[('/api/blob/'+hashlib.sha256(b).hexdigest(),b,'PUT',{'Content-Type':'application/octet-stream'}) for b in blobs]
  with concurrent.futures.ThreadPoolExecutor(n) as pool:
   results=list(pool.map(lambda j: call(hub.base,*j),jobs))
  return idle,peak_mib(hub.proc.pid),results
 finally: hub.close()


def main(argv=None):
 ap=argparse.ArgumentParser(description=__doc__.split('\n')[0])
 ap.add_argument('--parallel',type=int,nargs='+',default=[1,2,3,4])
 ap.add_argument('--kinds',nargs='+',default=['rpc','mcp','blob'],choices=['rpc','mcp','blob'])
 ap.add_argument('--gate-off',action='store_true',help='admit every large body at once (AI_BODY_BUDGET_BYTES=0), to see what the budget saves')
 a=ap.parse_args(argv)
 if not Path('/proc/self/status').exists(): sys.exit('This check reads /proc: run it on Linux (the hub container is Linux).')
 sys.path.insert(0,str(ROOT)); os.environ.setdefault('AI_DATA',tempfile.mkdtemp(prefix='aihub-load-settings-'))
 from hubstore.settings import MAX_CHECKPOINT, MAX_FILE
 env={'AI_BODY_BUDGET_BYTES':'0'} if a.gate_off else {}
 budget=0 if a.gate_off else int(os.environ.get('AI_BODY_BUDGET_BYTES',96*1024*1024))
 print(f"Largest requests: checkpoint {MAX_CHECKPOINT>>20} MiB of files ({(MAX_CHECKPOINT*4//3)>>20} MiB as base64), file {MAX_FILE>>20} MiB. "
       f"Large-body budget: {f'{budget>>20} MiB' if budget else 'off'}.")
 print(f"{'kind':<5} {'parallel':>8} {'idle MiB':>9} {'peak MiB':>9}  answers (status, seconds)")
 for kind in a.kinds:
  for n in a.parallel:
   idle,peak,results=run(kind,n,env,MAX_CHECKPOINT,MAX_FILE)
   print(f"{kind:<5} {n:>8} {idle:>9.0f} {peak:>9.0f}  "+', '.join(f'{s} {t:.1f}s' for s,t in results),flush=True)


if __name__=='__main__': main()
