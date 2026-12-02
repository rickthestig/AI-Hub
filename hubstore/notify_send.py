"""Delivers alerts in the background: a short queue and one worker thread, so a slow push service or chat app never holds up a
handoff, a deploy report or an agent's status. A destination gets at most NT_RATE messages in NT_WINDOW seconds; a push subscription its service
says is gone (404 or 410) is removed; one that fails NT_FAIL_LIMIT times in a row is paused until the owner turns it back on in the portal.
Requests go only to the address a destination was saved with (hubstore/notify.py checks it), and redirects are not followed."""
import json, queue, threading, time, urllib.error, urllib.request
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.identity import hub_name
from hubstore.notify import NT_EVENTS, _nt_conf, _nt_forget, _nt_vapid, notify_wanted
from hubstore.redact import redact
from hubstore.webpush import vapid_auth, wp_encrypt

NT_QUEUE=queue.Queue(maxsize=200); NT_TIMEOUT=10; NT_TTL=24*3600; NT_FAIL_LIMIT=5; NT_RATE=30; NT_WINDOW=600; NT_TITLE_MAX=80; NT_BODY_MAX=300
_NT_WORKER=[]; _LOCK=threading.Lock(); _NT_SENT={}; _NT_ORIGIN=['']
def notify_origin(url):
 """The hub's public https address: the contact push services may use when the owner set none (server.py sets it at start)."""
 _NT_ORIGIN[0]=url if isinstance(url,str) and url.startswith('https://') else ''
def _nt_sender():
 """The name alerts come from: the hub's own (Settings, then Name and links). Discord refuses a sender name with discord or clyde in it."""
 name=hub_name()
 return 'Hub alerts' if any(w in name.casefold() for w in ('discord','clyde')) else name
def _nt_text(text,limit):
 text=redact(' '.join(str(text or '').split()))
 return text if len(text)<=limit else _cut(text,limit-1)   # the cut adds an ellipsis, so the line still fits
def _nt_message(event,title,body=''): return {'event':event,'title':_nt_text(title,NT_TITLE_MAX),'body':_nt_text(body,NT_BODY_MAX)}
def notify_event(event,title,body=''):
 """Queue one alert for the destinations that want this event. Never raises and never waits: an alert must not break what it reports."""
 try:
  if event not in NT_EVENTS or not notify_wanted(event): return False
  _nt_start(); NT_QUEUE.put_nowait(_nt_message(event,title,body)); return True
 except Exception: return False   # a full queue drops the alert
def _nt_start():
 with _LOCK:
  if not (_NT_WORKER and _NT_WORKER[0].is_alive()):
   _NT_WORKER[:]=[threading.Thread(target=_nt_work,daemon=True,name='aihub-alerts')]; _NT_WORKER[0].start()
def _nt_work():
 while True:
  msg=NT_QUEUE.get()
  try: notify_deliver(msg)
  except Exception as e: print('Alert not sent:',type(e).__name__,flush=True)
  finally: NT_QUEUE.task_done()
def notify_flush(timeout=5.0):
 """Wait until queued alerts are sent; True when none is left (the tests use this)."""
 end=time.monotonic()+timeout
 while NT_QUEUE.unfinished_tasks and time.monotonic()<end: time.sleep(0.01)
 return not NT_QUEUE.unfinished_tasks
def _nt_room(tid):
 now=time.monotonic(); recent=[t for t in _NT_SENT.get(tid,[]) if t>now-NT_WINDOW]; room=len(recent)<NT_RATE
 _NT_SENT[tid]=recent+[now] if room else recent
 return room
def notify_deliver(msg,only=None,force=False):
 """Send one message now to each destination that should get it: [{id, name, ok, error}]. force (a test): even while alerts are off, to every
 destination that is on (or to `only`, on or not), whatever its events."""
 with connect() as c:
  conf=_nt_conf(c)
  if not (conf['enabled'] or force): return []
  rows=c.execute('SELECT * FROM notify_targets WHERE id=?',(only,)).fetchall() if only else c.execute('SELECT * FROM notify_targets WHERE enabled=1 ORDER BY created').fetchall()
  vapid=_nt_vapid(c) if any(r['kind']=='push' for r in rows) else None
 out=[]
 for r in rows:
  if not force and (msg['event'] not in json.loads(r['events']) or not _nt_room(r['id'])): continue
  ok,status,error=_nt_send(r,msg,vapid,conf['contact'])
  _nt_result(r,ok,status,error); out.append({'id':r['id'],'name':r['name'],'ok':ok,'error':error})
 return out
class _NtNoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*args,**kwargs): return None   # a redirect is an error, never a second address
_NT_OPENER=urllib.request.build_opener(_NtNoRedirect)   # keeps the proxy settings from the environment
def _nt_post(url,data,headers):
 """POST and return the HTTP status (the tests replace this)."""
 request=urllib.request.Request(url,data=data,headers={**headers,'User-Agent':'AI-Hub-alerts'},method='POST')
 try:
  with _NT_OPENER.open(request,timeout=NT_TIMEOUT) as response: return response.status
 except urllib.error.HTTPError as e: return e.code
def _nt_hook_body(kind,msg):
 text=msg['title']+('\n'+msg['body'] if msg['body'] else '')
 if kind=='discord': return {'content':_cut(text,1900),'username':_nt_sender(),'allowed_mentions':{'parse':[]}}   # no @everyone, no pings
 return {'text':text.replace('&','&amp;').replace('<','&lt;').replace('>','&gt;')}   # Slack: no <!channel> or links from names
def _nt_send_push(r,msg,vapid,contact):
 keys=json.loads(r['keys'])
 body=wp_encrypt(json.dumps({'title':msg['title'],'body':msg['body'],'event':msg['event']}).encode(),keys['p256dh'],keys['auth'])
 subject=contact or _NT_ORIGIN[0] or 'mailto:owner@ai-hub.invalid'
 return _nt_post(r['endpoint'],body,{'Content-Encoding':'aes128gcm','Content-Type':'application/octet-stream','TTL':str(NT_TTL),
  'Urgency':'high' if msg['event']=='asking' else 'normal','Authorization':vapid_auth(r['endpoint'],vapid['secret'],subject)})
def _nt_send(r,msg,vapid,contact):
 try:
  if r['kind']=='push': status=_nt_send_push(r,msg,vapid,contact)
  else: status=_nt_post(r['endpoint'],json.dumps(_nt_hook_body(r['kind'],msg)).encode(),{'Content-Type':'application/json'})
 except urllib.error.URLError as e: return False,0,_cut('Could not connect: '+str(e.reason),200)
 except Exception as e: return False,0,_cut(str(e) if isinstance(e,ValueError) else type(e).__name__,200)
 return (True,status,'') if 200<=status<300 else (False,status,f'HTTP {status}')
def _nt_result(r,ok,status,error):
 with connect() as c:
  if ok: c.execute("UPDATE notify_targets SET last_ok=?,last_error='',failures=0 WHERE id=?",(time.time(),r['id']))
  elif r['kind']=='push' and status in (404,410): c.execute('DELETE FROM notify_targets WHERE id=?',(r['id'],))   # the browser unsubscribed
  else: c.execute('UPDATE notify_targets SET last_error=?,failures=failures+1,enabled=CASE WHEN failures+1>=? THEN 0 ELSE enabled END WHERE id=?',(error,NT_FAIL_LIMIT,r['id']))
 if not ok: _nt_forget()
def notify_test(id=''):
 """Admin (portal): send a test alert now, to one destination (id) or to every one that is on, even while alerts are off; says how each send went."""
 if not isinstance(id,str): raise ValueError('id must be text')
 results=notify_deliver(_nt_message('test',hub_name()+' test alert','Alerts from this hub reach you here.'),only=id or None,force=True)
 if id and not results: raise ValueError('No such alert destination')
 return {'results':results}
