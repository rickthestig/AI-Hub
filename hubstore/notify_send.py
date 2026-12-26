"""Delivers alerts in the background: a short queue and one worker thread, so a slow push service or chat app never holds up a
handoff, a deploy report or an agent's status. A destination gets at most NT_RATE messages in NT_WINDOW seconds; a push subscription its service
says is gone (404 or 410) is removed. Hub 1.238.0: an alert that could not be sent waits in the database and goes again (hubstore/notify_retry.py);
only a destination that fails for days, or refuses for good, is paused until the owner turns it back on in the portal.
Requests go only to the address a destination was saved with (hubstore/notify.py checks it), and redirects are not followed.
Hub 1.49.0: an alert may name the people it is about (people=): their own destinations get it too, when the owner allows people's alerts.
Hub 1.72.0: an alert may carry an Allow button (allow=, the token of a one-time link from hubstore/allow_links.py): a button on a phone's or
computer's push alert (static/sw.js opens #allow/<token> on the portal, or me#allow/<token> on a person's own page for a person's own
destination), and a link in a Slack, Teams or Discord alert to the same page at the hub's public address. The link only opens that page.
Hub 1.109.0 (phone alerts): a push alert tapped opens the portal at its page (open=, or NT_ROUTES by event: the board, Approvals, a project);
alerts with the same event and title replace each other on the phone (tag) instead of piling up; what needs you is sent as urgent; and a
phone's quiet hours travel with each alert, for static/sw.js to show it silently in those hours.
Hub 1.111.0: a desktop app destination gets the same alert as a phone, kept for it to fetch (hubstore/notify_desktop.py), not posted."""
import hashlib, json, queue, re, threading, time, urllib.error, urllib.request
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.identity import hub_name
from hubstore.notify import NT_ALWAYS, NT_EVENTS, _nt_conf, _nt_forget, _nt_open, _nt_people_on, _nt_person_rows, _nt_vapid, _nt_vapid_secret, notify_wanted, notify_wanted_people, nt_private_to
from hubstore.notify_retry import nr_failed, nr_held, nr_keep, nr_ok, nr_tested, notify_retry
from hubstore.redact import redact
from hubstore.fips import enforced
from hubstore.webpush import WP_REFUSED, vapid_auth, wp_encrypt

NT_QUEUE=queue.Queue(maxsize=200); NT_TIMEOUT=10; NT_TTL=24*3600; NT_FAIL_LIMIT=5; NT_RATE=30; NT_WINDOW=600; NT_TITLE_MAX=80; NT_BODY_MAX=300
_NT_WORKER=[]; _LOCK=threading.Lock(); _NT_SENT={}; _NT_ORIGIN=['']; _NT_RETRY=[False]
NT_ALLOW_RE=re.compile(r'[A-Za-z0-9_-]{16,64}')   # an Allow link's token (hub 1.72.0)
# Hub 1.109.0: where a tapped push alert opens on the portal (static/js/route.js addresses). An alert may name its own (open=, such as a
# project); otherwise its event's page here; otherwise the portal's home.
NT_ROUTES={'board':'#board','board_done':'#board','person_tasks':'#board','approvals':'#approvals','removal_asked':'#approvals','alerts':'#status',
 'usage':'#settings/usage','budgets':'#status/usage','storage':'#status/usage','memories':'#settings/skills','weekly':'#status/digest','updates':'#settings/updates','keys':'#connections','networks':'#connections',
 'lessons':'#board/lessons','impact':'#projects','detections':'#settings/security/detect',
 'deploys':'#projects','handoffs':'#connections/tasks','asking':'#connections','planted':'#settings/security/agents','secrets':'#settings/security','admins':'#settings/people/admins','people':'#settings/people',
 'mode':'#settings/teamwork','data':'#settings/data','git':'#projects','peers':'#projects','dependencies':'#projects','rules':'#projects','again':'#status/again','lock_refused':'#projects','lock_broken':'#projects'}   # 1.262.0: every event has a page
# Hub 1.262.0: a person's own destination opens the panel of their own page (static/me.html) that their kind of alert is about.
NT_PERSON_ROUTES={'person_tasks':'#me-people-panel','updates':'#me-client-updates','approvals':'#me-approvals-panel','removal_asked':'#me-approvals-panel','asking':'#me-asks-panel','usage':'#me-usage-panel','budgets':'#me-usage-panel',
 'memories':'#me-mc-panel','handoffs':'#me-talk-panel','rules':'#me-rules-panel','keys':'#me-account-panel','networks':'#me-account-panel'}
NT_OPEN_RE=re.compile(r"#[A-Za-z0-9_./%-]{1,160}")   # also checked again in static/sw.js
NT_URGENT=('asking','approvals','removal_asked','board','admins','networks','detections')   # hub 1.109.0: what needs you, sent as urgent (wakes a sleeping phone)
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
def _nt_message(event,title,body='',also=(),people=(),only_people=False,allow='',open='',private=None,only_for=None,unless=()):
 msg={'event':event,'title':_nt_text(title,NT_TITLE_MAX),'body':_nt_text(body,NT_BODY_MAX)}
 if isinstance(open,str) and NT_OPEN_RE.fullmatch(open) and '..' not in open: msg['open']=open   # 1.109.0: the page a tapped push alert opens
 if isinstance(allow,str) and NT_ALLOW_RE.fullmatch(allow): msg['allow']=allow   # 1.72.0: the alert's Allow button
 if also: msg['also']=[e for e in also if e in NT_EVENTS]
 if people: msg['people']=sorted({p for p in people if isinstance(p,str) and p})
 if only_people: msg['only_people']=True
 if only_for is not None: msg['only_for']=only_for   # 1.259.0
 if unless: msg['unless']=[e for e in unless if e in NT_EVENTS]   # 1.262.0
 if private: msg['private']=dict({k:v for k,v in _nt_message(event,private['title'],private['body'],open=private.get('open','')).items() if k in ('title','body','open')},user=private.get('user',''))   # 1.251.0
 return msg
def notify_event(event,title,body='',also=(),people=(),only_people=False,allow='',open='',private=None,only_for=None,unless=()):
 """Queue one alert for the destinations that want this event. `also` names older events that mean the same (the approvals alert is also
 the removal_asked one): a destination that chose any of them gets the alert once. people (hub 1.49.0): the people (user ids) it is about,
 whose own destinations get it too when they chose the event. only_people (1.71.0: a person's own usage alert): their destinations alone,
 never the owner's. allow (1.72.0): the token of an Allow link (hubstore/allow_links.py), shown as a button or a link. open (1.109.0): the
 portal page a tapped push alert opens (#project/<id> and the like); by default its event's (NT_ROUTES). private (1.251.0): {user, title, body, open}, other words for the phones, computers and desktop
 apps of one person alone (user '': the hub's own account), those known to be theirs (notify.nt_private_to); every other destination, a co-owner's
 phone and chat channels above all, gets title and body. only_for (1.259.0): the one person whose places among the hub's own destinations get it (a co-owner's id: what they
 added; '' the hub's own account: also places nobody knows whose they are; anybody else has none there). unless (1.262.0):
 events whose destinations heard of this already in an alert of their own: they do not get it again. Never raises and never waits: an
 alert must not break what it reports."""
 try:
  if only_people and not people: return False
  wanted=notify_wanted_people if only_people else notify_wanted
  if event not in NT_EVENTS or not any(wanted(e) for e in (event,*also) if e in NT_EVENTS): return False
  _nt_start(); NT_QUEUE.put_nowait(_nt_message(event,title,body,also,people,only_people,allow,open,private,only_for,unless)); return True
 except Exception: return False   # a full queue drops the alert
def nt_queue_retry():
 """Have the worker send what waits (hubstore/notify_retry.py), once however often this is asked: one thread sends, so no alert goes twice."""
 if _NT_RETRY[0]: return False
 try: _nt_start(); _NT_RETRY[0]=True; NT_QUEUE.put_nowait(None); return True
 except queue.Full: _NT_RETRY[0]=False; return False
def _nt_start():
 with _LOCK:
  if not (_NT_WORKER and _NT_WORKER[0].is_alive()):
   _NT_WORKER[:]=[threading.Thread(target=_nt_work,daemon=True,name='aihub-alerts')]; _NT_WORKER[0].start()
def _nt_work():
 while True:
  msg=NT_QUEUE.get()
  try:
   if msg is None: _NT_RETRY[0]=False; notify_retry()   # 1.238.0
   else: notify_deliver(msg)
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
def notify_deliver(msg,only=None,force=False,person=False):
 """Send one message now to each destination that should get it: [{id, name, ok, error}]. force (a test): even while alerts are off, to every
 destination that is on (or to `only`, on or not), whatever its events. Hub 1.49.0: the people the message names (msg['people']) get it on
 their own destinations too, while the owner allows it; person=True with only: a test of that person's destination."""
 with connect() as c:
  conf=_nt_conf(c)
  if not (conf['enabled'] or force): return []
  if person: rows,theirs=[],c.execute('SELECT * FROM notify_person_targets WHERE id=?',(only,)).fetchall()
  else:
   rows=c.execute('SELECT * FROM notify_targets WHERE id=?',(only,)).fetchall() if only else c.execute('SELECT * FROM notify_targets WHERE enabled=1 ORDER BY created').fetchall()
   if msg.get('only_people') and not (only or force): rows=[]   # 1.71.0: a person's own alert never reaches the owner's destinations
   if 'only_for' in msg and not (only or force): rows=[r for r in rows if (nt_private_to(r) or '')==msg['only_for']]   # 1.259.0
   people=msg.get('people') or []
   theirs=_nt_person_rows(c,_nt_people_on(c,conf),f" AND t.user IN ({','.join('?'*len(people))})",people) if people and not force else []
  vapid=_nt_vapid(c) if any(r['kind']=='push' for r in (*rows,*theirs)) else None; held=set() if force else nr_held(c)
 out=[]; now=time.time(); msg=dict(msg); msg.pop('only_for',None); private=msg.pop('private',None); unless=msg.pop('unless',())   # 1.251.0: not kept for later either: an alert sent late says that it asked
 for table,group in (('notify_targets',rows),('notify_person_targets',theirs)):
  for r in group:
   chosen=json.loads(r['events'])
   always=msg['event'] in NT_ALWAYS and table=='notify_targets'   # an admin change or the break-glass account (hub 1.45.0): every destination of the owner's, never rate-limited away
   if not force and not always and (not any(e in chosen for e in (msg['event'],*msg.get('also',()))) or any(e in chosen for e in unless) or not _nt_room(r['id'])): continue
   if r['kind']=='push' and enforced():   # 1.281.0: said, not counted as a failure, so nothing is paused when the hub leaves FIPS mode
    out.append({'id':r['id'],'name':r['name'],'ok':False,'error':WP_REFUSED+' while the hub runs in FIPS mode'}); continue
   if r['id'] in held:   # 1.238.0: it cannot be reached just now: the alert joins those that wait, instead of one more try each
    with connect() as c: nr_keep(c,r['id'],msg,now)
    out.append({'id':r['id'],'name':r['name'],'ok':False,'error':'Waits: this place cannot be reached just now'}); continue
   mine=dict(msg,**{k:v for k,v in private.items() if k!='user'}) if private and r['kind'] in ('push','desktop') and private['user']==nt_private_to(r) else msg
   ok,status,error=_nt_send(r,mine,vapid,conf['contact'],table)
   _nt_result(r,ok,status,error,table,None if force else msg,test=force); out.append({'id':r['id'],'name':r['name'],'ok':ok,'error':error})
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
def _nt_teams_text(text): return text.replace('](','] (')   # a name never becomes a Markdown link in a card
NT_HINTS=[]   # hub 1.59.0: functions (kind, msg) giving one line to add to a Slack or Teams alert (hubstore/chat_actions.py: how to answer from chat)
def _nt_hint(kind,msg):
 for fn in NT_HINTS:
  try:
   line=fn(kind,msg)
   if line: return _nt_text(line,120)
  except Exception: pass   # a hint never stops an alert
 return ''
def _nt_allow_path(msg,table='notify_targets'):
 """Where an alert's Allow button opens, under the hub's address (1.72.0): the portal's #allow/<token>, or a person's own page for their own
 destination. '' when the alert has none."""
 token=msg.get('allow')
 if not (isinstance(token,str) and NT_ALLOW_RE.fullmatch(token)): return ''
 return ('me' if table=='notify_person_targets' else '')+'#allow/'+token
def _nt_allow_url(msg,table='notify_targets'):
 """The Allow link for a chat alert: the hub's public https address and the page (1.72.0); '' without either, or when the address holds a
 character that could break out of a Slack or Markdown link."""
 path,origin=_nt_allow_path(msg,table),_NT_ORIGIN[0]
 if not path or not origin.startswith('https://') or any(ch in origin for ch in '<>|()[] "\'\\`') or not origin.isprintable(): return ''
 return origin.rstrip('/')+'/'+path
def _nt_open_url(msg,table='notify_targets'):
 """The address of the page an alert is about, for a chat alert that names its own place (1.262.0): under the hub's public https address, '' without one."""
 path,origin=_nt_open_path(msg,table) if msg.get('open') else '',_NT_ORIGIN[0]
 if not path or not origin.startswith('https://') or any(ch in origin for ch in '<>|()[] "\'\\`') or not origin.isprintable(): return ''
 return origin.rstrip('/')+'/'+('me' if table=='notify_person_targets' else '')+path
def _nt_hook_body(kind,msg,table='notify_targets'):
 hint=_nt_hint(kind,msg) if kind in ('slack','teams') else ''
 text=msg['title']+('\n'+msg['body'] if msg['body'] else '')+('\n'+hint if hint else '')
 link=_nt_allow_url(msg,table)   # 1.72.0: the Allow button, as a link that opens the hub's page at the ask
 page=_nt_open_url(msg,table) if not link else ''   # 1.262.0: where it opens; an Allow link opens the ask itself
 if kind=='discord': return {'content':_cut(text,1700 if link or page else 1900)+(f'\n[Allow](<{link}>)' if link else f'\n[Open it](<{page}>)' if page else ''),'username':_nt_sender(),'allowed_mentions':{'parse':[]}}   # no @everyone, no pings
 if kind=='teams':   # hub 1.49.0: an Adaptive Card, which a Teams Workflows webhook posts in its channel (as the workflow's sender, so the hub names itself)
  body=[{'type':'TextBlock','text':_nt_teams_text(msg['title']),'weight':'Bolder','wrap':True}]
  if msg['body']: body.append({'type':'TextBlock','text':_nt_teams_text(msg['body']),'wrap':True})
  if hint: body.append({'type':'TextBlock','text':_nt_teams_text(hint),'wrap':True})
  body.append({'type':'TextBlock','text':_nt_teams_text(_nt_sender()),'isSubtle':True,'size':'Small','wrap':True})
  card={'$schema':'http://adaptivecards.io/schemas/adaptive-card.json','type':'AdaptiveCard','version':'1.4','body':body}
  if link or page: card['actions']=[{'type':'Action.OpenUrl','title':'Allow' if link else 'Open it','url':link or page}]
  return {'type':'message','attachments':[{'contentType':'application/vnd.microsoft.card.adaptive','contentUrl':None,'content':card}]}
 return {'text':text.replace('&','&amp;').replace('<','&lt;').replace('>','&gt;')+(f'\n<{link}|Allow>' if link else f'\n<{page}|Open it>' if page else '')}   # Slack: no <!channel> or links from names; the Allow link is the hub's own
def _nt_open_path(msg,table='notify_targets'):
 """The portal page a tapped push alert opens (1.109.0): the alert's own, or its event's; '' for the home page. On a person's own
 destination the panel of their own page (1.262.0)."""
 if table!='notify_targets': return NT_PERSON_ROUTES.get(msg.get('event'),'')
 path=msg.get('open') or NT_ROUTES.get(msg.get('event'),'')
 return path if isinstance(path,str) and NT_OPEN_RE.fullmatch(path) and '..' not in path else ''
def _nt_tag(msg):
 """Alerts with the same event and title replace each other on a phone (1.109.0), so a task that needs you twice shows once, newest."""
 return str(msg.get('event',''))[:24]+':'+hashlib.sha256(msg.get('title','').encode()).hexdigest()[:12]
def _nt_device_data(r,msg,table='notify_targets'):
 """What a phone, a computer's browser or the desktop app gets (1.111.0: the same for each): title, body, event, tag, and the Allow and
 open pages, quiet hours and loud when there are any."""
 data={'title':msg['title'],'body':msg['body'],'event':msg['event'],'tag':_nt_tag(msg)}
 allow=_nt_allow_path(msg,table)
 if allow: data['allow']=allow   # 1.72.0: static/sw.js shows an Allow button that opens this page (end-to-end encrypted, like the rest)
 page=_nt_open_path(msg,table)
 if page: data['open']=page   # 1.109.0
 quiet=(r['quiet'] if 'quiet' in r.keys() else '') or ''
 if quiet: data['quiet']=quiet   # 1.109.0: the phone's quiet hours, checked on the phone in its own time
 if msg['event'] in NT_ALWAYS: data['loud']=True   # an admin alert sounds even in quiet hours
 return data
def _nt_send_push(r,msg,vapid,contact,table='notify_targets'):
 keys=json.loads(r['keys']); data=_nt_device_data(r,msg,table)
 body=wp_encrypt(json.dumps(data).encode(),keys['p256dh'],keys['auth'])
 subject=contact or _NT_ORIGIN[0] or 'mailto:owner@ai-hub.invalid'
 return _nt_post(r['endpoint'],body,{'Content-Encoding':'aes128gcm','Content-Type':'application/octet-stream','TTL':str(NT_TTL),
  'Urgency':'high' if msg['event'] in NT_URGENT else 'normal','Authorization':vapid_auth(r['endpoint'],_nt_vapid_secret(vapid),subject)})
def _nt_send(r,msg,vapid,contact,table='notify_targets'):
 try:
  if r['kind']=='push': status=_nt_send_push(r,msg,vapid,contact,table)
  elif r['kind']=='desktop':   # 1.111.0: kept for the app to fetch (it has no push service); always 'sent' here
   from hubstore.notify_desktop import nd_keep
   status=nd_keep(r,table,_nt_device_data(r,msg,table))
  else:
   url=_nt_open(r)   # 1.99.0: sealed in the database
   if not url: return False,-1,'The hub can no longer open this address (its web token was replaced): enter it again'
   status=_nt_post(url,json.dumps(_nt_hook_body(r['kind'],msg,table)).encode(),{'Content-Type':'application/json'})
 except urllib.error.URLError as e: return False,0,_cut('Could not connect: '+str(e.reason),200)
 except ValueError as e: return False,-1,_cut(str(e),200)   # its keys do not open: no retry helps (1.238.0)
 except Exception as e: return False,0,type(e).__name__
 return (True,status,'') if 200<=status<300 else (False,status,f'HTTP {status}')
def _nt_result(r,ok,status,error,table='notify_targets',msg=None,test=False,now=None):
 """Write down how a send went. msg: the alert, kept for later when waiting can help (hub 1.238.0, notify_retry.nr_failed). A test only
 leaves its error: it never counts towards a pause, and one that arrives at a place that is off does not take back why the hub paused it."""
 if table not in ('notify_targets','notify_person_targets'): raise ValueError('table')
 with connect() as c:
  now=time.time() if now is None else now
  if ok and test and not r['enabled']: nr_tested(c,table,r,now)
  elif ok: c.execute(f"UPDATE {table} SET last_ok=?,last_error='',failures=0 WHERE id=?",(now,r['id'])); nr_ok(c,r['id'],now)
  elif r['kind']=='push' and status in (404,410): c.execute(f'DELETE FROM {table} WHERE id=?',(r['id'],))   # the browser unsubscribed
  elif test: c.execute(f'UPDATE {table} SET last_error=? WHERE id=?',(error,r['id']))
  else: nr_failed(c,table,r['id'],status,error,now,msg)
 if not ok: _nt_forget()
def notify_test(id=''):
 """Admin (portal): send a test alert now, to one destination (id) or to every one that is on, even while alerts are off; says how each send went."""
 if not isinstance(id,str): raise ValueError('id must be text')
 results=notify_deliver(_nt_message('test',hub_name()+' test alert','Alerts from this hub reach you here.'),only=id or None,force=True)
 if id and not results: raise ValueError('No such alert destination')
 return {'results':results}
