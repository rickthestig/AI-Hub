"""Computers that update their client by themselves, one first and then the others (hub 1.265.0, client aihub-1.98.0; docs/updates-by-themselves.md).

- One switch, off as installed (client_follow, no row = off): the owner's for the hub's own computers (who ''), and each person's for their own (who: their id). Nobody
  else's switch reaches somebody's computers.
- A hub release that carries a newer client is a round (client_rounds, one per who and version). One computer is asked at a time, with the 'update' task that Update all
  computers queues (computers.update_request): the receiver there carries it out as it always did, and refuses it as it always could.
- The first is the one that was picked, or one that is on, Always on (computer_use.py) and has nothing running, never the one this hub is deployed from while there is another.
  The others wait until it said 'good': the new client ran for 10 minutes there, reached the hub and had no fault of its own (client/aihubclient/update_watch.py).
- A new client that does not start, that fails or that cannot reach the hub puts the version before it back by itself and says so (info.update). Then, or when no word comes for
  CR_SILENT seconds, the round stops: one alert (alerts.py), Try again or Leave it. The same version is never tried again by itself.
- Never a step back: only a client older than the hub's is asked, and what still waits is withdrawn when the hub carries another version.
- Computers that run Docker workers are in the round like the others while the switch is on (worker_deploy.py asks cr_covers), so nothing is asked twice."""
import json, re, time
from hubstore.client_signatures import CS_HOW, cs_forget_person, cs_signed, cs_waiting, cs_wants
from hubstore.computer_use import _cu_name, cu_ago, cu_pc, cu_since, cu_sleepers
from hubstore.db import connect
from hubstore.formats import _cut, _info
from hubstore.lookups import _key_person
from hubstore.settings import UPDATE_SEEN_DAYS
from hubstore.tasks import _queue

CR_BY='update-round'
CR_CAN=(1,98,0)     # the first client that watches over its own update and puts itself back
CR_ON=900           # a word from it this recent: it is on
CR_GOOD=600         # contact with the new version for this long, from a client that cannot say itself that all is well
CR_SILENT=1800      # no word for this long after it was asked: the update did not work there
CR_AFTER=900        # after its receiver is done with the task: it still answers, so its next check-in must have told the new version by now
CR_TRIAL=7200       # a trial that never ends (it lasts 10 minutes, a little more after a fault)
CR_WORDS=160
_CR_HELD={}         # {'' for the switch that stops every agent, or a key that is paused: when it was last seen so}: that long nobody could check in, so silence counts from then
with connect() as c:
 c.execute("CREATE TABLE IF NOT EXISTS client_follow(who TEXT PRIMARY KEY,follows INTEGER NOT NULL,first_pc TEXT NOT NULL DEFAULT '',by_name TEXT NOT NULL DEFAULT '',at REAL NOT NULL)")
 c.execute("""CREATE TABLE IF NOT EXISTS client_rounds(who TEXT NOT NULL,version TEXT NOT NULL,state TEXT NOT NULL,pc TEXT NOT NULL DEFAULT '',words TEXT NOT NULL DEFAULT '',
  note TEXT NOT NULL DEFAULT '',began REAL NOT NULL,moved REAL NOT NULL,by_name TEXT NOT NULL DEFAULT '',PRIMARY KEY(who,version))""")
 c.execute("""CREATE TABLE IF NOT EXISTS client_round_keys(who TEXT NOT NULL,version TEXT NOT NULL,device TEXT NOT NULL,state TEXT NOT NULL,task TEXT NOT NULL DEFAULT '',asked REAL NOT NULL,
  seen REAL,note TEXT NOT NULL DEFAULT '',dealt TEXT NOT NULL DEFAULT '',PRIMARY KEY(who,version,device))""")

def _cr_v(text): return tuple((*(int(x) for x in re.findall(r'\d+',str(text))[:3]),0,0,0)[:3])
def _cr_latest():
 from hubweb.clients import client_version   # hubweb imports store; here, not at the top
 return client_version()
def _cr_said(info):
 """What a client says about its last update by itself: {state: trying, good or back, version, was, why, raw}, or None (nothing, or a client before 1.98.0)."""
 raw=str(info.get('update') or ''); got=raw.split('|',4)
 if len(got)!=5 or got[0] not in ('trying','good','back'): return None
 return dict(state=got[0],version=got[1],was=got[2],why=got[4],raw=raw)
def _cr_follow(c,who):
 r=c.execute('SELECT * FROM client_follow WHERE who=?',(who,)).fetchone()
 return dict(r) if r else dict(who=who,follows=0,first_pc='',by_name='',at=0)
def _cr_hub_homes(c):
 """The computers that this hub is deployed from: homes of a project that holds the hub's own program."""
 return {r[0] for r in c.execute("SELECT DISTINCT h.device FROM homes h JOIN file_versions f ON f.project=h.project WHERE f.path='hubstore/db.py'").fetchall()}
def _cr_busy(c,device,now):
 from hubstore.worker_deploy import _stack_busy   # worker_deploy asks this module too (store.py MODULES)
 keys=[r[0] for r in c.execute('SELECT id FROM tokens WHERE id=? OR fingerprint=(SELECT fingerprint FROM tokens WHERE id=?)',(device,device)).fetchall()] or [device]
 return _stack_busy(c,device,now) or bool(c.execute(f"SELECT 1 FROM tasks WHERE target IN ({','.join('?'*len(keys))}) AND status='running' AND kind<>'update' LIMIT 1",keys).fetchone())
def _cr_worker(c,device,now):
 """A Docker worker computer whose owner lets those update by themselves: the one kind that is asked with a client before 1.98.0 too, as since hub 1.136.0."""
 from hubstore.worker_deploy import STACK_REPORT_DAYS, _stack_on
 if not _stack_on(c): return False
 r=c.execute('SELECT observed,report FROM worker_status WHERE device=?',(device,)).fetchone()
 try: return bool(r and now-r['observed']<=STACK_REPORT_DAYS*86400 and json.loads(r['report']).get('opencode_stack'))
 except (TypeError,ValueError): return False

def _cr_rows(c,who,latest,now):
 """Every client of this person's (or, '', the hub's own) computers and how it stands. state: done, trial, asked, back, left (alone, words say why), ready (it can be
 asked), waits."""
 kept={r['device']:dict(r) for r in c.execute('SELECT * FROM client_round_keys WHERE who=? AND version=?',(who,latest)).fetchall()}
 sleeps=cu_sleepers(c); homes=_cr_hub_homes(c); out=[]; groups={}; new=_cr_v(latest); rd=c.execute('SELECT state FROM client_rounds WHERE who=? AND version=?',(who,latest)).fetchone(); going=not rd or rd['state']=='going'
 for r in c.execute("""SELECT id,label,fingerprint,info,last_seen,restricted FROM tokens WHERE fingerprint IS NOT NULL AND enrolled IS NOT NULL AND last_seen>=? AND (expires IS NULL OR expires=0 OR expires>?)
   ORDER BY label,id""",(now-UPDATE_SEEN_DAYS*86400,now)).fetchall():
  if r['id'].startswith(('oc_','ps_')) or _key_person(c,r['id'])!=who: continue
  groups.setdefault(cu_pc(r),[]).append(r)
 for pc,rows in groups.items():
  name=_cu_name(pc,rows)
  for r in rows:
   info=_info(r['info']); mine=str(info.get('client') or ''); said=_cr_said(info); k=kept.get(r['id']); seen=r['last_seen'] or 0
   x=dict(device=r['id'],pc=pc,name=name+(f" ({r['label']})" if len(rows)>1 else ''),client=mine,said=said,kept=k,seen=seen,on=now-seen<=CR_ON,sleeps=pc in sleeps,home=r['id'] in homes,
    windows=str(info.get('platform') or '').startswith('Windows'),state='ready',words='')
   back=said and said['state']=='back' and said['version']==latest and not (k and k['dealt']==said['raw'])
   if back and _cr_v(mine)<new: x.update(state='back',words='went back to '+(said['was'] or mine))
   elif _cr_v(mine)>=new:
    ours=said if said and said['version']==latest else None
    x.update(state='trial',words='new version on trial'+(f", {cu_ago(now-k['seen'])} so far" if k and k['seen'] else '')) if ours and ours['state']=='trying' or not ours and k and k['state']=='asked' and going else x.update(state='done',words='done')
   elif r['restricted'] is not None: x.update(state='left',words='left alone: its key is limited to some projects')
   elif info.get('client_pin'): x.update(state='left',words=f"stays on {_cut(str(info['client_pin']),40)} (pinned there)")
   elif info.get('updates')=='off': x.update(state='left',words='left alone: updates from the hub are switched off there')
   elif cs_wants(info) and not (k and k['state']=='asked') and not cs_signed(c,who,cs_wants(info)): x.update(state='waits',words='waits for your signature',unsigned=True)   # 1.283.0: hubstore/client_signatures.py
   elif _cr_v(mine)<CR_CAN and not _cr_worker(c,r['id'],now): x.update(state='left',words='one last update by hand: aihub.py update',hand=True)
   elif k and k['state']=='asked': x.update(state='asked',words='updating now')
   elif k and k['state']=='left': x.update(state='left',words=k['note'])
   elif k and k['state']=='away': x.update(state='waits',words='went off while it was updating' if not x['on'] else 'back, its turn comes')
   elif not x['on']: x.update(state='waits',words=f'waits (off for {cu_ago(now-seen)})')
   elif said and said['state']=='trying': x.update(state='waits',words=f"waits (tries {said['version']})")
   elif c.execute("SELECT 1 FROM tasks WHERE target=? AND kind='update' AND status IN ('pending','running') LIMIT 1",(r['id'],)).fetchone(): x.update(state='waits',words='updating now (asked by hand)')
   elif _cr_busy(c,r['id'],now): x.update(state='waits',words='waits (work runs there)')
   out.append(x)
 return out
def _cr_proven(rows,latest): return any(x['kept'] and x['kept']['state']=='good' or x['state']=='done' and x['said'] and x['said']['state']=='good' and x['said']['version']==latest for x in rows)
def _cr_next(rows,follow,latest):
 """(whose turn it is, or None; why nobody's). Before one is good: the picked computer, else one that is on, Always on and not this hub's own, Windows last."""
 want=[x for x in rows if x['state'] in ('ready','waits')]; ready=[x for x in want if x['state']=='ready']
 if _cr_proven(rows,latest): return (ready[0] if ready else None),''
 if want and all(x.get('unsigned') for x in want): return None,f'It starts when the new client is signed: {CS_HOW}.'
 if follow['first_pc']:
  mine=[x for x in want if x['pc']==follow['first_pc']]
  if mine:
   got=next((x for x in mine if x['state']=='ready'),None)
   return got,'' if got else f"The others follow once it works on {mine[0]['name']}, which goes first."
 others=[x for x in want if not x['home'] and not x.get('unsigned')]
 if others: ready=[x for x in ready if not x['home']]
 if ready: return min(ready,key=lambda x:(x['sleeps'],x['windows'],x['client'] and _cr_v(x['client'])<CR_CAN,x['name'].casefold())),''
 return None,'It starts when a computer other than the one this hub runs from is on and has nothing running.' if others and any(x['home'] for x in want) else 'It starts when one of them is on and has nothing running.' if want else ''

def _cr_key(c,who,version,device,**f): c.execute(f"UPDATE client_round_keys SET {','.join(k+'=?' for k in f)} WHERE who=? AND version=? AND device=?",(*f.values(),who,version,device))
def _cr_drop(c,who,version,x):
 """Nothing was done there yet: it is asked again when it is on and free."""
 c.execute("DELETE FROM tasks WHERE id=? AND status='pending' AND created_by=?",(x['kept']['task'],CR_BY)); c.execute('DELETE FROM client_round_keys WHERE who=? AND version=? AND device=?',(who,version,x['device']))
def _cr_first_line(text): return _cut(next((l.strip() for l in str(text or '').splitlines() if l.strip()),''),CR_WORDS)
def _cr_last_line(text): return _cut(next((l.strip() for l in reversed(str(text or '').splitlines()) if l.strip()),''),CR_WORDS)
def _cr_judge(c,who,latest,x,now,since):
 """What became of the computer that was asked: 'wait', 'on' (somebody else's turn now) or the words of a stop: (headline, note)."""
 from hubstore.guardrails import key_own_pause   # guardrails comes later (store.py MODULES)
 if key_own_pause(c,x['device']): _CR_HELD[x['device']]=now; return 'wait'   # it cannot check in
 since=max(since,_CR_HELD.get('',0),_CR_HELD.get(x['device'],0)); k=x['kept']; quiet=now-max(x['seen'],since,k['asked'])
 if _cr_v(x['client'])>=_cr_v(latest):
  if not k['seen']: _cr_key(c,who,latest,x['device'],seen=now); k['seen']=now
  said=x['said'] if x['said'] and x['said']['version']==latest else None
  if said and said['state']=='good' or not said and now-k['seen']>=CR_GOOD and x['on']: _cr_key(c,who,latest,x['device'],state='good'); return 'on'
  if x['on'] and now-k['seen']>CR_TRIAL: return f"{x['name']} tries {latest} without an end",'It answers, but the new version did not run for 10 minutes in a row there.'
  if quiet<=CR_SILENT: return 'wait'
  if x['sleeps']: _cr_key(c,who,latest,x['device'],state='away'); return 'on'
  return f"no word from {x['name']} since it runs {latest}",'It started the new version and then went silent.'
 t=c.execute('SELECT status,claimed,finished,result FROM tasks WHERE id=?',(k['task'],)).fetchone()
 if not t: _cr_drop(c,who,latest,x); return 'on'
 if t['status'] in ('pending','held'):
  if not x['on']: _cr_drop(c,who,latest,x); return 'on'
  if now-max(k['asked'],since)<=CR_SILENT: return 'wait'
  _cr_drop(c,who,latest,x); _cr_new(c,who,latest,x['device'],'left','',now,'left alone: no AI Hub receiver answers there. Run aihub.py update there'); return 'on'
 said=str(t['result'] or '')
 if t['status']=='skipped': _cr_key(c,who,latest,x['device'],state='left',note='left alone: '+_cr_first_line(said)); return 'on'
 if 'stopped before changing anything' in said: _cr_key(c,who,latest,x['device'],state='left',note='left alone: changes made there touch the same lines. Run aihub.py update there'); return 'on'
 if now-max(t['finished'] or t['claimed'] or 0,since)<=(CR_AFTER if t['finished'] and x['on'] else CR_SILENT): return 'wait'
 if x['sleeps'] and not x['on']: _cr_key(c,who,latest,x['device'],state='away'); return 'on'
 if t['status']=='failed' and x['on']: return f"{x['name']} could not install {latest}",_cr_last_line(said)
 if t['status']=='done' and x['on']: _cr_key(c,who,latest,x['device'],state='left',note='left alone: '+(_cr_first_line(said) or 'it kept its version')); return 'on'
 return f"no word from {x['name']} since it was asked to install {latest}",_cr_last_line(said)
def _cr_new(c,who,version,device,state,task,now,note=''):
 c.execute("""INSERT INTO client_round_keys(who,version,device,state,task,asked,note) VALUES(?,?,?,?,?,?,?) ON CONFLICT(who,version,device) DO UPDATE SET state=excluded.state,task=excluded.task,
  asked=excluded.asked,seen=NULL,note=excluded.note""",(who,version,device,state,task,now,note))
def _cr_withdraw(c,who,latest):
 """What still waits for a version that the hub no longer carries (a newer release, or a hub put back) is not done any more."""
 c.execute("""DELETE FROM tasks WHERE kind='update' AND status='pending' AND created_by=? AND id IN (SELECT task FROM client_round_keys WHERE who=? AND version<>?)""",(CR_BY,who,latest))
def _cr_over(c,who,latest,rd,rows,now):
 """Whether a stop is over without anybody's word. One for silence: that computer is back and says that the new version works. Any: no computer has an older client any more
 (somebody updated them by hand), and the one it stopped for is there and does not say otherwise."""
 new=_cr_v(latest); there=[x for x in rows if x['pc']==rd['pc']]; fine=[]
 for x in there:
  if _cr_v(x['client'])<new or not x['on']: continue
  k=x['kept']; said=x['said'] if x['said'] and x['said']['version']==latest else None
  if k and k['state']=='asked' and not k['seen']: _cr_key(c,who,latest,x['device'],seen=now); k['seen']=now
  if said and said['state']=='good' or not said and (not k or k['state']!='asked' or now-k['seen']>=CR_GOOD): fine.append(x)
 if 'no word from' in rd['words'] and any(x['kept'] and x['kept']['state'] in ('asked','good') for x in fine): return True
 if any(_cr_v(x['client'])<new and x['state']!='left' for x in rows) or len(fine)<len([x for x in there if x['state']!='left']): return False
 for x in rows:
  if x['kept'] and x['kept']['state'] in ('asked','away') and _cr_v(x['client'])>=new: _cr_key(c,who,latest,x['device'],state='good')
 return True
def _cr_step(c,follow,latest,now):
 """One look at a round, inside the caller's transaction. Returns the words of a stop that is new, or None."""
 who=follow['who']; _cr_withdraw(c,who,latest)
 rows=_cr_rows(c,who,latest,now); rd=c.execute('SELECT * FROM client_rounds WHERE who=? AND version=?',(who,latest)).fetchone()
 if rd and rd['state']=='stopped' and _cr_over(c,who,latest,rd,rows,now): rd=dict(rd,state='going'); c.execute("UPDATE client_rounds SET state='going',pc='',words='',note='',moved=? WHERE who=? AND version=?",(now,who,latest)); rows=_cr_rows(c,who,latest,now)
 if rd and rd['state']=='stopped':   # it was silent and came back since: say what became of it (the alert stands already, so nothing is told again)
  x=next((x for x in rows if x['pc']==rd['pc'] and x['state']=='back'),None)
  if x and 'no word from' in rd['words']: c.execute('UPDATE client_rounds SET words=?,note=? WHERE who=? AND version=?',(_cut(f"Update stopped: {x['name']} {x['words']}",CR_WORDS*2),_cut(x['said']['why'],CR_WORDS*2),who,latest))
 if rd and rd['state']!='going' or not rd and not any(_cr_v(x['client'])<_cr_v(latest) for x in rows): return None
 if not rd: c.execute("INSERT INTO client_rounds(who,version,state,began,moved) VALUES(?,?,'going',?,?)",(who,latest,now,now))
 def stop(x,words,note):
  c.execute("UPDATE client_rounds SET state='stopped',pc=?,words=?,note=?,moved=? WHERE who=? AND version=?",(x['pc'],_cut('Update stopped: '+words,CR_WORDS*2),_cut(note,CR_WORDS*2),now,who,latest))
  c.execute("DELETE FROM tasks WHERE kind='update' AND status='pending' AND created_by=? AND id IN (SELECT task FROM client_round_keys WHERE who=? AND version=?)",(CR_BY,who,latest))
  return 'Update stopped: '+words,note
 for x in rows:
  if x['state']=='back': return stop(x,f"{x['name']} {x['words']}",x['said']['why'])
 since=cu_since(now); wait=False; here={x['device'] for x in rows}
 for k in c.execute("SELECT device FROM client_round_keys WHERE who=? AND version=? AND state='asked'",(who,latest)).fetchall():
  if k[0] not in here: c.execute('DELETE FROM client_round_keys WHERE who=? AND version=? AND device=?',(who,latest,k[0]))   # its key is gone, or somebody else's now
 for x in rows:
  if not x['kept'] or x['kept']['state'] not in ('asked','away'): continue
  if x['kept']['state']=='away':   # it went off in the middle: judged again when it is back
   if not x['on']: continue
   if _cr_v(x['client'])>=_cr_v(latest): _cr_key(c,who,latest,x['device'],state='asked',asked=now,seen=now); wait=True
   else: _cr_drop(c,who,latest,x)
   continue
  if x['state']=='left': _cr_drop(c,who,latest,x); continue   # pinned or limited since
  got=_cr_judge(c,who,latest,x,now,since)
  if got=='wait': wait=True
  elif got!='on': return stop(x,*got)
 if wait: return None
 rows=_cr_rows(c,who,latest,now); x,_=_cr_next(rows,follow,latest)
 if x:
  _queue(c,'',x['device'],'update','kit',None,CR_BY)
  t=c.execute("SELECT id FROM tasks WHERE project='' AND target=? AND kind='update' AND name='kit' AND status='pending'",(x['device'],)).fetchone()
  _cr_new(c,who,latest,x['device'],'asked',t[0],now); c.execute('UPDATE client_rounds SET moved=? WHERE who=? AND version=?',(now,who,latest))
 return None
def cr_tick(now=None):
 """Every few minutes and at each check-in (hubweb/maintenance.py, worker_deploy.py): one read while no switch is on."""
 with connect() as c: on=[dict(r) for r in c.execute('SELECT * FROM client_follow WHERE follows=1').fetchall()]
 if not on: return
 latest=_cr_latest(); now=now or time.time(); told=[]
 from hubstore.guardrails import stopped_now   # guardrails comes later (store.py MODULES)
 if stopped_now(): _CR_HELD['']=now; return   # every agent is stopped: no computer takes work, so nobody is asked and nobody is judged
 if not latest: return
 for f in on:
  with connect() as c:
   c.execute('BEGIN IMMEDIATE'); f=_cr_follow(c,f['who'])   # it may have been switched off since
   got=_cr_step(c,f,latest,now) if f['follows'] else None
   if got and f['who']: told.append((f['who'],*got))
 if told:   # a person's own computers: their own alert. The hub's own: the standing alert (cr_alerts)
  from hubstore.notify_send import notify_event
  for who,words,note in told: notify_event('updates',words,note,people=(who,),only_people=True,open='#me-client-updates')
def cr_after_checkin(device):
 """Never raises: a check-in must not fail because of this. True when a switch covers this computer."""
 try:
  with connect() as c:
   if not c.execute('SELECT 1 FROM client_follow WHERE follows=1 LIMIT 1').fetchone(): return False
   mine=cr_covers(c,device)
  if mine: cr_tick()
  return mine
 except Exception: return False
def cr_covers(c,device): return bool(c.execute('SELECT 1 FROM client_follow WHERE follows=1 AND who=?',(_key_person(c,device),)).fetchone())

# ---- what the page and the alert say -------------------------------------------------------------------------------------------------------------
def cr_alerts(c):
 """The standing alerts: [(id, level, text)], while a round of the hub's own computers is stopped, or computers of its own wait for the signature of a key they trust."""
 latest=_cr_latest(); names=cs_waiting(c,'',latest,_cr_v) if latest else []
 out=[]
 if names: out.append(('client-signature','warn',f"{latest} waits for your signature on {', '.join(names[:3])}"+(f' and {len(names)-3} more' if len(names)>3 else '')+f': {CS_HOW}'))   # 1.283.0
 r=c.execute("SELECT r.version,r.words,r.note FROM client_rounds r JOIN client_follow f ON f.who=r.who WHERE r.who='' AND f.follows=1 AND r.state='stopped' ORDER BY r.moved DESC LIMIT 1").fetchone()
 if not r or r['version']!=latest: return out
 return [('client-update','warn',r['words']+(f". {r['note']}" if r['note'] else ''))]+out
def client_updates_of(who):
 """How it stands: {on, latest, state (off, none, going, stopped, left, done), line, note, first, choices, computers, elsewhere}."""
 latest=_cr_latest(); now=time.time()
 with connect() as c:
  f=_cr_follow(c,who); rows=_cr_rows(c,who,latest,now) if latest else []; rd=c.execute('SELECT * FROM client_rounds WHERE who=? AND version=?',(who,latest)).fetchone()
  x,why=_cr_next(rows,f,latest); busy=next((r for r in rows if r['state'] in ('asked','trial') and r['kept'] and r['kept']['state']=='asked'),None); on=bool(f['follows'])
  unsigned=cs_waiting(c,who,latest,_cr_v) if latest else []
  elsewhere=0 if who else len({r['fingerprint'] for r in c.execute("SELECT t.fingerprint FROM tokens t JOIN token_users u ON u.token=t.id WHERE u.user<>'' AND t.fingerprint IS NOT NULL AND t.enrolled IS NOT NULL AND t.last_seen>=? AND substr(t.id,1,3)<>'ps_'",(now-UPDATE_SEEN_DAYS*86400,)).fetchall()})
 going=on and (not rd or rd['state']=='going'); out=[]
 for r in rows:
  words=r['words']
  if r['state']=='ready': words=('next' if going and r is x and not busy else 'waits for its turn' if going else 'older version')
  out.append(dict(pc=r['pc'],device=r['device'],name=r['name'],client=r['client'],state='next' if words=='next' else r['state'],words=words))
 older=[r for r in rows if r['state']!='done']
 state='off' if not on else 'stopped' if rd and rd['state']=='stopped' else 'left' if rd and rd['state']=='left' else 'going' if any(r['state']!='left' for r in older) else 'done'
 said=[f"{r['name']} {r['words']}" for r in out]
 return dict(on=on,latest=latest,state=state,line=f"{latest}: {', '.join(said[:12])}"+(f' and {len(said)-12} more' if len(said)>12 else '') if latest and said else '',
  words=rd['words'] if rd and state=='stopped' else '',note=(rd['note'] if rd and state=='stopped' else why if state=='going' and not busy and not x else ''),first=f['first_pc'],
  choices=[dict(pc=p,name=n) for p,n in {r['pc']:r['name'].split(' (')[0] if sum(q['pc']==r['pc'] for q in rows)>1 else r['name'] for r in rows}.items()],computers=out,elsewhere=elsewhere,now=now,unsigned=dict(computers=unsigned,how=CS_HOW) if unsigned else None)
def client_updates_set_of(who,on,first,by):
 if on is not None and not isinstance(on,bool): raise ValueError('on must be true or false')
 if first is not None and (not isinstance(first,str) or len(first)>80): raise ValueError('first is a computer, or empty for one that the hub picks')
 now=time.time(); latest=_cr_latest()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); f=_cr_follow(c,who)
  if first and not any(x['pc']==first for x in _cr_rows(c,who,latest,now)): raise ValueError('That computer is not among these any more')
  if on is not None: f['follows']=int(on)
  if first is not None: f['first_pc']=first
  c.execute('INSERT INTO client_follow(who,follows,first_pc,by_name,at) VALUES(?,?,?,?,?) ON CONFLICT(who) DO UPDATE SET follows=excluded.follows,first_pc=excluded.first_pc,by_name=excluded.by_name,at=excluded.at',
   (who,f['follows'],f['first_pc'],str(by or '')[:120],now))
  if not f['follows']:   # what nobody began yet is not begun; a computer in the middle of it goes on (it watches over itself)
   c.execute("DELETE FROM tasks WHERE kind='update' AND status='pending' AND created_by=? AND id IN (SELECT task FROM client_round_keys WHERE who=? AND state='asked')",(CR_BY,who))
   c.execute("DELETE FROM client_round_keys WHERE who=? AND state='asked' AND task NOT IN (SELECT id FROM tasks)",(who,))
 cr_tick(now); return client_updates_of(who)
def _cr_settle(who,state,by):
 latest=_cr_latest(); now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if c.execute("SELECT state FROM client_rounds WHERE who=? AND version=?",(who,latest)).fetchone() is None: raise ValueError('Nothing is stopped')
  if state=='going':
   for x in _cr_rows(c,who,latest,now):   # what a computer said before is dealt with; those that work stay as they are
    raw=x['said']['raw'] if x['said'] and x['said']['state']=='back' else ''
    if x['kept'] and x['kept']['state']!='good': c.execute('DELETE FROM client_round_keys WHERE who=? AND version=? AND device=?',(who,latest,x['device']))
    if raw: _cr_new(c,who,latest,x['device'],'again','',now); _cr_key(c,who,latest,x['device'],dealt=raw)
  c.execute("UPDATE client_rounds SET state=?,pc='',words='',note='',moved=?,by_name=? WHERE who=? AND version=?",(state,now,str(by or '')[:120],who,latest))
 cr_tick(now); return client_updates_of(who)
def client_updates_again_of(who,by=''): return _cr_settle(who,'going',by)
def client_updates_leave_of(who,by=''): return _cr_settle(who,'left',by)
def cr_forget_person(c,user):
 """Inside deleting a person's data: their switch and their rounds."""
 for t in ('client_follow','client_rounds','client_round_keys'): c.execute(f'DELETE FROM {t} WHERE who=?',(user,))
 cs_forget_person(c,user)
def cr_forget_key(c,key,fingerprint=''):
 """Inside revoking a key or taking it off its computer. A computer that was picked to go first and is gone is picked no more."""
 c.execute('DELETE FROM client_round_keys WHERE device=?',(key,))
 from hubstore.lookups import _pc_clients
 from hubstore.formats import _pc
 pc=_pc(fingerprint) if fingerprint else ''
 if pc and not _pc_clients(c,pc): c.execute("UPDATE client_follow SET first_pc='' WHERE first_pc=?",(pc,))
def cr_tidy(c,now):
 """Rounds of versions long gone (90 days). The round of the version that the hub carries stays: it says what is not to be tried again by itself."""
 old=(_cr_latest(),now-90*86400)
 c.execute('DELETE FROM client_round_keys WHERE EXISTS(SELECT 1 FROM client_rounds r WHERE r.who=client_round_keys.who AND r.version=client_round_keys.version AND r.version<>? AND r.moved<?)',old)
 c.execute('DELETE FROM client_rounds WHERE version<>? AND moved<?',old)
def cr_tidy_now():
 with connect() as c:
  if c.execute('SELECT 1 FROM client_rounds WHERE moved<? LIMIT 1',(time.time()-90*86400,)).fetchone(): cr_tidy(c,time.time())
