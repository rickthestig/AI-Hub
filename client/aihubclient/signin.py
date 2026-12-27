"""Getting this computer its hub key: device sign-in at setup (hub 1.18), the check on the hub address, and replacing the key (hub 1.51.0).

Moved out of aihub.py in client aihub-1.57.0, unchanged. Each function takes `hub`, the running aihub program, and reads its settings and
helpers through it, so tests can patch them on aihub; aihub.py keeps the names.
"""
import contextlib
import http.client
import json
import socket
import time
import urllib.error
import urllib.parse
import urllib.request


def _signin_post(hub,url,path,body):
 """POST JSON to the hub's device sign-in endpoint (no key yet). Returns (HTTP status, JSON answer)."""
 req=urllib.request.Request(url.rstrip('/')+'/oauth/device/'+path,data=json.dumps(body).encode(),headers={'Content-Type':'application/json','User-Agent':hub.USER_AGENT})
 try:
  with urllib.request.urlopen(req,timeout=30) as r: return r.status,json.load(r)
 except urllib.error.HTTPError as e:
  try: data=json.load(e)
  except Exception: data={}
  e.close(); return e.code,(data if isinstance(data,dict) else {})
 except (urllib.error.URLError,socket.timeout,TimeoutError,ConnectionError,http.client.HTTPException) as e: raise hub.TransientError('network error: '+str(e)) from e
def hub_url_problem(hub,url,allow_http=False):
 """'' when this client may use url as its hub, else why not (aihub-1.35.0). HTTPS; plain HTTP to a hub on this computer; with allow_http
 (setup --allow-http) also plain HTTP to one on the local network (a private address or a .local, .lan or .home.arpa name). Never a user name or password."""
 import ipaddress
 u=urllib.parse.urlsplit(url); host=(u.hostname or '').lower()
 if u.username or u.password or u.scheme not in ('http','https') or not host: return 'The hub address must be https://host/path, with no user name or password'
 if u.scheme=='https' or host in ('localhost','127.0.0.1','::1'): return ''
 try: local=ipaddress.ip_address(host).is_private
 except ValueError: local=host.endswith(('.local','.lan','.home.arpa')) or '.' not in host
 if allow_http and local: return ''
 return ('HTTPS is required except for a hub on this computer (localhost)'+('' if allow_http else '; for a hub on your local network, add --allow-http')
         if local or not allow_http else 'Plain HTTP is only allowed to a hub on your local network; use HTTPS')
def device_signin(hub,url):
 """Device sign-in (hub 1.18): ask the hub for this computer's own key. Shows a short code to enter in the portal (Connect devices, Approve a
 new computer), waits for the approval and returns the hub's answer {access_token, device_id, label, mode}. The key comes already bound to this
 computer's signature. Returns None when the hub is older than device sign-in (the caller then asks for a key from the portal)."""
 if not hub.CONFIG.exists(): hub.save(hub.CONFIG,{'url':url})   # machine_id() keeps its fallback seed in this file, and the new key is bound to that seed
 fp=hub.fingerprint(); status,start=hub._signin_post(url,'code',{'info':hub.device_info(),'fingerprint':fp})
 if status in (401,404,405): return None
 if status!=200 or 'device_code' not in start: raise RuntimeError('Device sign-in failed: '+str(start.get('error_description') or start.get('error') or f'HTTP {status}'))
 print('To connect this computer, open the AI Hub portal at '+url.rstrip('/')+'/ and go to Connect devices, Approve a new computer.')
 print('On a hub for a team, sign in there with your own account and go to Your computers and apps, Add a computer.')   # aihub-1.106.0: a person's own page has no Connect devices
 print('Enter this code there:\n\n    '+str(start['user_code'])+'\n')
 print(f"The portal shows the computer asking. Approve only if it says {socket.gethostname()} ({'pc-'+fp[:12]}).")
 print('Waiting for approval (Ctrl+C to stop)...',flush=True)
 interval=max(1,int(start.get('interval',5))); deadline=time.time()+min(float(start.get('expires_in',600)),hub.SIGNIN_WAIT)
 while time.time()<deadline:
  time.sleep(interval)
  try: status,r=hub._signin_post(url,'token',{'device_code':start['device_code'],'fingerprint':fp})
  except hub.TransientError: continue
  if status==200 and str(r.get('access_token','')).startswith('aih_'): return r
  if r.get('error')=='authorization_pending': continue
  if r.get('error')=='slow_down': interval+=5; continue
  raise RuntimeError('Device sign-in stopped: '+str(r.get('error_description') or r.get('error') or f'HTTP {status}'))
 raise RuntimeError('The code expired before it was approved: run setup again')
def rotate_key(hub):
 """Replace this computer's own hub key (hub 1.51.0): the hub makes a new key with the same name and settings, this saves it in the config in
 place of the old one, and the first call with it lets the hub retire the old key ten minutes later. Called by the agent when the hub asks
 (device_register answers rotate: the owner asked, or the key nears the longest life set in Settings, Security, Key hygiene) and by
 `aihub.py rotate-key`. The new key is written before it is ever used; if that fails the old key keeps working and the hub drops the new one."""
 r=hub.api('key_rotate_own',_retries=False,_timeout=30)
 token=r.get('token') if isinstance(r,dict) else None
 if not isinstance(token,str) or not token: raise RuntimeError('The hub did not return a new key')
 cfg=hub.load(hub.CONFIG); cfg['token']=token; hub.save(hub.CONFIG,cfg)
 with contextlib.suppress(Exception): hub.api('device_register',_retries=False,_timeout=20,info=hub.device_info())   # first use of the new key
 return r.get('label') or 'this computer'
