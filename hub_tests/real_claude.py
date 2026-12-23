"""The real Claude Code in a pseudo-terminal against a stand-in for its API on this machine (hub 1.251.0, hub_tests/agent_asks_cases.py). No model is asked
and nothing leaves the machine: the stand-in answers each request from a script, every other address goes to a port nobody listens on, and HOME is a
temporary folder. Only where `claude` is installed, never on the deploy gate."""
import gzip, http.server, json, os, re, signal, threading, time
KEY='sk-ant-standin-'+'0'*24
class _Api(http.server.BaseHTTPRequestHandler):
 protocol_version='HTTP/1.1'
 def log_message(self,*a): pass
 def _send(self,body,kind='application/json'):
  self.send_response(200); self.send_header('Content-Type',kind); self.send_header('Content-Length',str(len(body))); self.end_headers(); self.wfile.write(body)
 def do_HEAD(self): self._send(b'')
 def do_GET(self): self._send(b'{"data":[]}')
 def do_POST(self):
  raw=self.rfile.read(int(self.headers.get('Content-Length') or 0))
  if self.headers.get('Content-Encoding')=='gzip': raw=gzip.decompress(raw)
  try: d=json.loads(raw or b'{}')
  except ValueError: d={}
  if 'count_tokens' in self.path: return self._send(b'{"input_tokens":10}')
  if '/messages' not in self.path: return self._send(b'{}')
  if d.get('tools'): self.server.seen.append(d)
  blocks=self.server.script(d) if d.get('tools') else [dict(type='text',text='{"title":"x"}')]
  stop='tool_use' if any(b['type']=='tool_use' for b in blocks) else 'end_turn'; use=getattr(self.server,'use',None) or dict(input_tokens=5,output_tokens=5)   # use: what each answer says it took (hub 1.257.0)
  msg=dict(id='msg_%d'%time.time_ns(),type='message',role='assistant',model=d.get('model'),content=blocks,stop_reason=stop,stop_sequence=None,usage=use)
  if not d.get('stream'): return self._send(json.dumps(msg).encode())
  ev=[('message_start',dict(message=dict(msg,content=[],stop_reason=None)))]
  for i,b in enumerate(blocks):
   text=b['type']=='text'
   ev+=[('content_block_start',dict(index=i,content_block=dict(type='text',text='') if text else dict(b,input={}))),
    ('content_block_delta',dict(index=i,delta=dict(type='text_delta',text=b['text']) if text else dict(type='input_json_delta',partial_json=json.dumps(b['input'])))),('content_block_stop',dict(index=i))]
  ev+=[('message_delta',dict(delta=dict(stop_reason=stop,stop_sequence=None),usage=dict(output_tokens=use['output_tokens']))),('message_stop',{})]
  self._send(''.join(f'event: {e}\ndata: {json.dumps(dict(x,type=e))}\n\n' for e,x in ev).encode(),'text/event-stream')
def said(message):
 """The person's words in one message of a request (what a tool gave back is not theirs)."""
 c=message.get('content'); return c if isinstance(c,str) else '\n'.join(b.get('text','') for b in c or [] if b.get('type')=='text')
def results(message):
 c=message.get('content'); return [b for b in c if b.get('type')=='tool_result'] if isinstance(c,list) else []
def serve(script):
 s=http.server.ThreadingHTTPServer(('127.0.0.1',0),_Api); s.daemon_threads=True; s.seen=[]; s.script=script; threading.Thread(target=s.serve_forever,daemon=True).start(); return s
def home(path,cwd,settings):
 (path/'.claude').mkdir(parents=True,exist_ok=True)
 (path/'.claude.json').write_text(json.dumps(dict(hasCompletedOnboarding=True,lastOnboardingVersion='99.0.0',theme='dark',customApiKeyResponses=dict(approved=[KEY[-20:]],rejected=[]),
  projects={str(cwd):dict(hasTrustDialogAccepted=True,hasCompletedProjectOnboarding=True,allowedTools=[])})))
 (path/'.claude'/'settings.json').write_text(json.dumps(settings))
def env(home,port,path,**more):
 return dict(HOME=str(home),PATH=path,TERM='xterm-256color',LANG='C.UTF-8',ANTHROPIC_BASE_URL=f'http://127.0.0.1:{port}',ANTHROPIC_API_KEY=KEY,CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC='1',DISABLE_AUTOUPDATER='1',DISABLE_TELEMETRY='1',
  HTTPS_PROXY='http://127.0.0.1:9',NO_PROXY='127.0.0.1,localhost',IS_SANDBOX='1',**more)
class Terminal:
 def __init__(self,argv,cwd,env):
  import fcntl, pty, struct, termios
  self.buf=b''; self.pid,self.fd=pty.fork()
  if self.pid==0:
   try: os.chdir(cwd); os.execvpe(argv[0],argv,env)
   finally: os._exit(127)
  fcntl.ioctl(self.fd,termios.TIOCSWINSZ,struct.pack('HHHH',50,160,0,0)); threading.Thread(target=self._read,daemon=True).start()
 def _read(self):
  while True:
   try: got=os.read(self.fd,65536)
   except OSError: return
   if not got: return
   self.buf+=got
 def text(self): return re.sub(r'\x1b\[[0-9;?>=<]*[A-Za-z]|\x1b\][^\x07]*\x07|\x1b[()][A-Z0-9]|\x1b[=>78]','',self.buf.decode('utf8','replace'))
 def send(self,text): os.write(self.fd,text.encode())
 def prompt(self,text): self.send(text); time.sleep(0.5); self.send('\r')
 def end(self):
  try: os.kill(self.pid,signal.SIGKILL); os.waitpid(self.pid,0)
  except (ProcessLookupError,ChildProcessError): pass
