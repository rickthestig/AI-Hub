"""A person's own alerts (hub 1.49.0), on their own page (/me: static/js/me-alerts.js, the me_alert_* calls in hubweb/sso_ops.py), on a
multi-user hub. Each person adds their own phones and computers (and, when the owner allows it, their own Discord, Slack or Teams channel)
and picks which of their own events they get (notify.NT_PERSON_EVENTS): handoffs and quick tasks they sent, their agents waiting, deploys
failing in projects they work in, what waits for their yes, their new keys and their keys used from a new network. Never another person's
alerts and never the hub's own (disk, backups, admins, people).

The owner decides whether any of it is sent: the hub's alerts must be on, and the people setting (Alerts and notifications) is off, push (the
default: phones and computers only) or all (also chat channels, which take project names out to a place the owner does not run). A disabled
person gets nothing; offboarding removes their destinations (hubstore/offboard.py). Destinations live in notify_person_targets (notify.py)."""
import json
from hubstore.db import connect
from hubstore.lookups import _key_person
from hubstore.notify import (NT_DEVICE_KINDS, NT_KIND_NAMES, NT_PERSON_EVENTS, _nt_add, _nt_conf, _nt_events, _nt_forget, _nt_hook_url, _nt_name, _nt_presets,
                             _nt_push_endpoint, _nt_quiet, _nt_vapid, _nt_view, _nt_with_seen)
from hubstore.identity import hub_name
from hubstore.notify_retry import nr_again, nr_forget
from hubstore.notify_send import _nt_message, _nt_room, notify_deliver
from hubstore.policy import Forbidden
from hubstore.teamwork import hub_mode

def _np_user(c,key):
 """The person behind this key (their portal key on their own page), who must be on the hub and not disabled."""
 user=_key_person(c,key) if isinstance(key,str) and key and key!='web' else ''
 if not user: raise Forbidden('Your own alerts are for people signed in on their own page')
 r=c.execute('SELECT disabled FROM users WHERE id=?',(user,)).fetchone()
 if not r or r['disabled']: raise Forbidden('Your account is turned off on this hub')
 return user
def _np_state(c):
 """(what people may get now: '' none, 'push' or 'all'; why not, for the page)."""
 conf=_nt_conf(c)
 if hub_mode(c)!='multi': return '','Alerts of your own are for a hub with several people.'
 if conf['people']=='off': return '','The hub\'s owner has turned off people\'s own alerts.'
 return conf['people'],'' if conf['enabled'] else 'The hub\'s alerts are off for now: its owner turns them on. You can still add places here.'
def _np_mine(c,user,id):
 r=c.execute('SELECT * FROM notify_person_targets WHERE id=? AND user=?',(id,user)).fetchone() if isinstance(id,str) else None
 if not r: raise ValueError('No such alert destination of yours')
 return r
def notify_mine(key):
 """A person's own alert settings: whether they may have alerts (allowed, why), whether the hub's alerts are on, whether chat channels are
 allowed and which apps, the events they may choose, the hub's public push key and their destinations."""
 with connect() as c:
  user=_np_user(c,key); people,why=_np_state(c); conf=_nt_conf(c); push=_nt_vapid(c)['public']
  rows=c.execute('SELECT * FROM notify_person_targets WHERE user=? ORDER BY created',(user,)).fetchall()
 return dict(allowed=bool(people),why=why,enabled=conf['enabled'],chat=people=='all',kinds=NT_KIND_NAMES if people=='all' else {},
  events=[{'id':k,'label':v} for k,v in NT_PERSON_EVENTS.items()],presets=_nt_presets(person=True),push_key=push,targets=_nt_with_seen([_nt_view(r) for r in rows]))
def _np_may(c,key,kind):
 user=_np_user(c,key); people,why=_np_state(c)
 if not people: raise Forbidden(why)
 if kind not in NT_DEVICE_KINDS and people!='all': raise Forbidden('The hub\'s owner allows your alerts on your phones and computers only, not in chat channels.')
 return user
def notify_mine_push_add(key,subscription,name='',events=None):
 """Get your own alerts on this phone or computer (its browser's push subscription). The same one again updates it."""
 endpoint,keys=_nt_push_endpoint(subscription); events=_nt_events(events,person=True)
 with connect() as c: user=_np_may(c,key,'push')
 return _nt_add('push',_nt_name(name,'This device'),endpoint,keys,events,user=user)
def notify_mine_webhook_add(key,kind,url,name='',events=None):
 """Get your own alerts in your own Discord, Slack or Teams channel, when the owner allows chat channels. The address works like a password
 for that channel: only its last four characters are shown after this."""
 url=_nt_hook_url(kind,url); events=_nt_events(events,person=True)
 with connect() as c: user=_np_may(c,key,kind)
 return _nt_add(kind,_nt_name(name,NT_KIND_NAMES[kind]),url,{},events,user=user)
def notify_mine_set(key,id,name=None,events=None,enabled=None,quiet=None):
 """Rename one of your alert destinations, choose its events, pause it or turn it back on (which clears its failures). quiet (hub 1.109.0,
 a phone or computer): HH:MM-HH:MM in that device's own time, when its alerts arrive silently; empty for none."""
 if enabled is not None and not isinstance(enabled,bool): raise ValueError('enabled must be true or false')
 if quiet is not None: quiet=_nt_quiet(quiet)
 chosen=_nt_events(events,person=True) if events is not None else None
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); user=_np_user(c,key); r=_np_mine(c,user,id)
  if name is not None: c.execute('UPDATE notify_person_targets SET name=? WHERE id=?',(_nt_name(name,r['name']),id))
  if chosen is not None: c.execute('UPDATE notify_person_targets SET events=? WHERE id=?',(json.dumps(chosen),id))
  if quiet is not None:
   if quiet and r['kind'] not in NT_DEVICE_KINDS: raise ValueError('Quiet hours are for a phone or computer; a chat channel has its own')
   c.execute('UPDATE notify_person_targets SET quiet=? WHERE id=?',(quiet,id))
  if enabled is True: c.execute("UPDATE notify_person_targets SET enabled=1,failures=0,last_error='' WHERE id=?",(id,)); nr_again(c,id)   # 1.238.0
  if enabled is False: c.execute('UPDATE notify_person_targets SET enabled=0,failures=0 WHERE id=?',(id,)); nr_forget(c,id)
  r=_np_mine(c,user,id)
 _nt_forget()
 return _nt_view(r)
def notify_mine_remove(key,id):
 """Remove one of your alert destinations."""
 with connect() as c:
  user=_np_user(c,key); _np_mine(c,user,id)
  c.execute('DELETE FROM notify_person_targets WHERE id=? AND user=?',(id,user)); nr_forget(c,id)
 _nt_forget()
 from hubstore.notify_desktop import nd_forget
 nd_forget(id)   # 1.111.0: a desktop app's kept alerts
 return {'removed':id}
def notify_mine_test(key,id):
 """Send a test alert to one of your destinations now (the hub's alerts must be on)."""
 with connect() as c:
  user=_np_user(c,key); r=_np_mine(c,user,id); people,why=_np_state(c); conf=_nt_conf(c)
 if not people: raise Forbidden(why)
 if not conf['enabled']: raise Forbidden('The hub\'s alerts are off for now: its owner turns them on.')
 if r['kind'] not in NT_DEVICE_KINDS and people!='all': raise Forbidden('The hub\'s owner allows your alerts on your phones and computers only, not in chat channels.')
 if not _nt_room(id): raise ValueError('Too many alerts went to this place lately: try again in a few minutes')
 return {'results':notify_deliver(_nt_message('test',hub_name()+' test alert','Your alerts from this hub reach you here.'),only=id,force=True,person=True)}
