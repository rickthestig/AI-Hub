"""Waking a sleeping computer when work waits for it (hub 1.258.0, client aihub-1.97.0; docs/other-computers.md).

- Nothing here works until a person ran `aihub.py wake on` on their computers: only then does a computer report the hardware address of its network card
  (wake_report), and that it may wake others. The hub can switch neither on. A computer that switches it off is forgotten at its next check-in, whichever
  of its AI Hub clients said it: a key it had before, or a second client there, does not keep it on.
- The hub never sends a signal itself: it often runs where it cannot. It asks another computer of the same person, on the same network, that is on now and may
  send (a `wake` task), and that computer sends to its own network alone (client/aihubclient/wake.py). The task names a try, never an address: the sender
  asks for that (wake_target), for ten minutes.
- By itself, only where the person chose that for this computer: when a quick task, a scheduled test, an action or a deploy step waits for it two minutes or
  more, that came after it was last awake (what it had a chance to take and left does not get it out of bed again) and that it takes with nobody there:
  a key's own limits count, and so does whose quick tasks it runs without asking. Not for file syncs, client updates or board work. Outside its quiet hours, not while the stop switch or the project's pause is on, three signals
  five minutes apart, then not again before it was awake or somebody pressed, and six tries a day at most.
- The hub cannot see whether a signal arrived, only that the computer asks for work again.
Tables: wake_cards (one row a key, while it is on there; {} once another client of that computer switched it off), wake_rules (a computer's own choice), wake_tries (30 days)."""
import datetime, ipaddress, json, re, secrets, time
from hubstore.db import connect
from hubstore.formats import _cut, _info, _pc
from hubstore.lookups import _key_person, _label, _multi_user, _pc_clients, _pc_name
from hubstore.policy import Forbidden, _paused, _policy
from hubstore.tasks import REPORTED, _queue

WU_AWAKE=120        # seconds since a computer's last request in which it counts as on
WU_TAKE=120         # seconds the sender has to take the request
WU_ANSWER=180       # seconds after the signal in which the computer should be back
WU_WAIT=120         # seconds that work has waited before the hub wakes by itself
WU_AGAIN=300        # seconds between two signals the hub sends by itself
WU_TRIES=3; WU_DAY=6
WU_HAD=60           # work that came this shortly before a computer's last request may not have been offered to it: its receiver looks every 30 seconds
WU_STALE=3*86400    # a card is repeated once a day while its client runs: one that was not, for this long on a computer that was on, counts no more
WU_GONE=86400       # and is deleted after another day of that
WU_CLIENT=(1,97)    # the first client that sends signals
WU_KEEP=30*86400
WU_LOOK=20          # seconds between two looks for work that waits
WU_QUIET=('22:00','07:00')   # offered when somebody lets the hub wake a computer by itself
WU_KINDS=('run','check','maint_test','deploy_setup','deploy_teardown','deploy_rollback')
WU_MAC=re.compile(r'(?:[0-9a-f]{2}:){5}[0-9a-f]{2}'); WU_HOUR=re.compile(r'(?:[01]\d|2[0-3]):[0-5]\d')
WU_REASONS=('It works over a cable. Few computers wake over Wi-Fi.','Wake on LAN has to be on in its BIOS or UEFI, and in the settings of its network card.',
 'It has to be asleep. From switched off it works only where the BIOS allows it, and not on an empty battery.','The AI Hub receiver has to start there again by itself: the hub sees a computer only when it asks for work.')
_WU_LOOKED=[0.0]

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS wake_cards(device TEXT PRIMARY KEY,pc TEXT NOT NULL,data TEXT NOT NULL,at REAL NOT NULL,stale REAL);
 CREATE TABLE IF NOT EXISTS wake_rules(pc TEXT PRIMARY KEY,by_itself INTEGER NOT NULL DEFAULT 0,quiet_from TEXT NOT NULL DEFAULT '',quiet_to TEXT NOT NULL DEFAULT '',
  tz TEXT NOT NULL DEFAULT '',by_name TEXT NOT NULL DEFAULT '',at REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS wake_tries(id TEXT PRIMARY KEY,pc TEXT NOT NULL,via TEXT NOT NULL,task TEXT NOT NULL,by_itself INTEGER NOT NULL,by_name TEXT NOT NULL DEFAULT '',
  at REAL NOT NULL,sent_at REAL,woke_at REAL,state TEXT NOT NULL,note TEXT NOT NULL DEFAULT '');
 CREATE INDEX IF NOT EXISTS wake_tries_pc ON wake_tries(pc,at);
 ''')

# ---- what a computer says (its own client, only while it is on there) -------------------------------------------------------------------------
def _wu_clean(data):
 """A report as it is kept, or {} when it allows nothing. Raises for anything that is no report."""
 if not isinstance(data,dict): raise ValueError('data is an object')
 if data.get('send') is not True and data.get('be_woken') is not True: return {}
 try: net=ipaddress.IPv4Network(data.get('net'))
 except (ValueError,TypeError): raise ValueError('net is a network such as 192.168.1.0/24') from None
 if not 8<=net.prefixlen<=30 or net.is_loopback or net.is_multicast: raise ValueError('net is a network such as 192.168.1.0/24')
 link=data.get('link'); out=dict(send=data.get('send') is True,be_woken=data.get('be_woken') is True,net=str(net),card=_cut(re.sub(r'[^\w .:()#/-]','',str(data.get('card') or '')),40),link=link if link in ('cable','wifi','virtual') else '')
 if out['be_woken']:
  mac=data.get('mac')
  if not isinstance(mac,str) or not WU_MAC.fullmatch(mac) or mac=='00:00:00:00:00:00' or int(mac[:2],16)&1: raise ValueError('mac is the hardware address of one network card')
  takes=data.get('takes') if isinstance(data.get('takes'),list) else []
  out.update(mac=mac,armed=data['armed'] if data.get('armed') in ('yes','no') else '',takes=[_cut(x.casefold(),120) for x in takes if isinstance(x,str) and x][:50])
 return out
def wake_report(device_id,data: dict):
 """Device (client aihub-1.97.0): what this computer's owner allowed there with `aihub.py wake on`: whether it may be woken ({mac, armed}), whether it may
 wake others, and the network of its card; whose quick tasks it runs without a question (takes: names, '*' for anyone's). {}: nothing any more, and the hub
 forgets what it had for the whole computer. asked: a person just ran it there, which counts over what another client of that computer said before; without
 it the answer to a client that another one switched off is {off: true}."""
 if not device_id or device_id=='web': raise Forbidden('wake_report is for a computer key')
 got=_wu_clean(data)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=c.execute('SELECT fingerprint FROM tokens WHERE id=?',(device_id,)).fetchone()
  if not r: raise ValueError('Device not found')
  if not r['fingerprint']: raise ValueError('This computer is not enrolled yet')
  pc=_pc(r['fingerprint']); mine=_key_person(c,device_id) if _multi_user(c) else ''; asked=data.get('asked') is True
  others=[(x['device'],json.loads(x['data'])) for x in c.execute('SELECT device,data FROM wake_cards WHERE pc=? AND device<>?',(pc,device_id)).fetchall() if not _multi_user(c) or _key_person(c,x['device'])==mine]
  was=c.execute('SELECT data FROM wake_cards WHERE device=? AND pc=?',(device_id,pc)).fetchone()
  if got and not asked and was and was['data']=='{}': return dict(kept=False,off=True)
  if got: c.execute('INSERT INTO wake_cards(device,pc,data,at,stale) VALUES(?,?,?,?,NULL) ON CONFLICT(device) DO UPDATE SET pc=excluded.pc,data=excluded.data,at=excluded.at,stale=NULL',(device_id,pc,json.dumps(got),time.time()))
  else: c.execute('DELETE FROM wake_cards WHERE device=?',(device_id,))
  if asked or not got:   # a person's word at this computer: what another key of theirs there still allows beyond it ends too
   for d,x in others:
    if any(x.get(k) and not got.get(k) for k in ('send','be_woken')): c.execute("UPDATE wake_cards SET data='{}',at=?,stale=NULL WHERE device=?",(time.time(),d))
  if not got.get('be_woken') and not any(x['data'].get('be_woken') for x in _wu_cards(c) if x['pc']==pc and x['person']==mine): _wu_forget(c,pc)
 return dict(kept=bool(got))
def _wu_forget(c,pc): c.execute('DELETE FROM wake_rules WHERE pc=?',(pc,)); c.execute('DELETE FROM wake_tries WHERE pc=?',(pc,))
def _wu_forget_pc(c,pc):
 """Nothing of this computer is left that may be woken: its rule and its tries go as well."""
 if pc and not any(x['data'].get('be_woken') for x in _wu_cards(c,True) if x['pc']==pc): _wu_forget(c,pc)
def wu_forget_key(c,key):
 """Inside revoking a key, or taking it off its computer (hubstore/tokens.py)."""
 r=c.execute('SELECT pc FROM wake_cards WHERE device=?',(key,)).fetchone()
 if r: c.execute('DELETE FROM wake_cards WHERE device=?',(key,)); _wu_forget_pc(c,r['pc'])
def wake_target(device_id,id: str):
 """Device: the hardware address and the network for a `wake` task this computer holds now, for ten minutes and for that computer alone."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  t=c.execute("SELECT w.* FROM wake_tries w JOIN tasks k ON k.id=w.task WHERE w.id=? AND w.via=? AND w.state='asked' AND k.status='running' AND k.target=? AND w.at>?",(id if isinstance(id,str) else '',device_id,device_id,time.time()-600)).fetchone()
  x=_wu_target(c,t['pc']) if t else None
  if not x or not _wu_may_send(c,device_id,x): raise ValueError('There is no such wake request for this computer')
  return dict(mac=x['data']['mac'],net=x['data']['net'])

# ---- who can wake whom -----------------------------------------------------------------------------------------------------------------------------
def _wu_cards(c,old=False):
 """Every report whose key still belongs to that computer: [{device, pc, person, seen, client, data}]. One its client stopped repeating while the computer was
 on counts no more (old: it does)."""
 multi=_multi_user(c); out=[]   # on a hub for one person every computer is theirs
 rows=c.execute('SELECT w.device,w.pc,w.data,w.at,t.fingerprint,t.last_seen,t.expires,t.info FROM wake_cards w JOIN tokens t ON t.id=w.device').fetchall()
 on={_pc(r[0]):r[1] or 0 for r in c.execute('SELECT fingerprint,max(last_seen) FROM tokens WHERE fingerprint IS NOT NULL GROUP BY fingerprint').fetchall()} if rows else {}
 for r in rows:
  if r['data']=='{}' or not r['fingerprint'] or _pc(r['fingerprint'])!=r['pc'] or (r['expires'] and r['expires']<=time.time()) or (not old and on[r['pc']]-r['at']>WU_STALE): continue
  out.append(dict(device=r['device'],pc=r['pc'],person=_key_person(c,r['device']) if multi else '',seen=r['last_seen'] or 0,client=str(_info(r['info']).get('client') or ''),data=json.loads(r['data'])))
 return out
def _wu_tidy(c,now):
 """Forget the cards nobody repeats any more (a client that was put away, or put back to one from before), and those of a key that is on another computer now."""
 for r in c.execute("SELECT w.device,w.pc,w.at,w.stale,t.fingerprint FROM wake_cards w LEFT JOIN tokens t ON t.id=w.device WHERE w.data<>'{}'").fetchall():
  seen=_wu_seen(c,r['pc']) if now-r['at']>WU_STALE else 0
  if not r['fingerprint'] or _pc(r['fingerprint'])!=r['pc'] or (r['stale'] and seen-r['stale']>WU_GONE): wu_forget_key(c,r['device'])
  elif not r['stale'] and seen-r['at']>WU_STALE: c.execute('UPDATE wake_cards SET stale=? WHERE device=?',(now,r['device']))   # deleted only when it was on for another day: it may have woken a minute ago, and be about to say it again
def _wu_old_client(x):
 from hubstore.prompt_handoffs import _client_version
 v=_client_version(x['client']); return bool(v and v<WU_CLIENT)   # its receiver runs an older program than the one that switched it on
def _wu_target(c,pc,cards=None): return max((x for x in (cards if cards is not None else _wu_cards(c)) if x['pc']==pc and x['data'].get('be_woken')),key=lambda x:x['seen'],default=None)
def _wu_seen(c,pc): return max((r['last_seen'] or 0 for r in _pc_clients(c,pc)),default=0)
def _wu_fits(x,target): return x['data'].get('send') and x['pc']!=target['pc'] and x['person']==target['person'] and x['data']['net']==target['data']['net']
def _wu_may_send(c,device,target): return any(x['device']==device and _wu_fits(x,target) for x in _wu_cards(c))
def _wu_senders(c,target,now,cards=None):
 """The computers that can wake this one now, the best first: the one that did it last, then those that did not just fail, then the last seen."""
 from hubstore.guardrails import key_turned_away
 fit=[x for x in (cards if cards is not None else _wu_cards(c)) if _wu_fits(x,target) and now-x['seen']<=WU_AWAKE and not _wu_old_client(x) and not key_turned_away(c,x['device'])]
 did={}; bad=set()
 for r in c.execute('SELECT via,state,at FROM wake_tries WHERE pc=? ORDER BY at',(target['pc'],)).fetchall():
  if r['state']=='awake': did[r['via']]=r['at']; bad.discard(r['via'])
  elif r['state'] in ('no_answer','failed') and now-r['at']<3600: bad.add(r['via'])
 return sorted(fit,key=lambda x:(x['device'] in bad,-did.get(x['device'],0),-x['seen'],x['device']))
def _wu_ask(c,target,sender,by,by_itself,now):
 id='wk_'+secrets.token_hex(8); task=_queue(c,'',sender['device'],'wake',id,None,'web')
 c.execute('INSERT INTO wake_tries(id,pc,via,task,by_itself,by_name,at,state) VALUES(?,?,?,?,?,?,?,?)',(id,target['pc'],sender['device'],task,int(by_itself),str(by or '')[:120],now,'asked'))
 return id

# ---- what became of a try --------------------------------------------------------------------------------------------------------------------------
def _wu_reported(c,row,status,output):
 """The sender answered (tasks.tasks_report)."""
 if row['kind']!='wake': return
 if status=='done': c.execute("UPDATE wake_tries SET state='sent',sent_at=? WHERE task=? AND state='asked'",(time.time(),row['id']))
 else:
  if status=='skipped' and re.search('no local folder|Unknown task kind',output or ''): output=f"{_cut(_wu_name(c,row['target']),60)} still runs an older AI Hub client: start its receiver again, or sign out and in there"   # what a client before aihub-1.97.0 answers
  c.execute("UPDATE wake_tries SET state='failed',note=? WHERE task=? AND state='asked'",(_cut(output or 'It did not send the signal',300),row['id']))
REPORTED.append(_wu_reported)
def _wu_settle(c,now):
 """Move tries on: awake (the computer asked the hub for something since), not taken, no answer. A request nobody took is withdrawn, so no signal goes out late."""
 for t in c.execute("SELECT * FROM wake_tries WHERE state IN ('asked','sent')").fetchall():
  seen=_wu_seen(c,t['pc'])
  if seen>(t['sent_at'] or t['at']): c.execute("UPDATE wake_tries SET state='awake',woke_at=? WHERE id=?",(min(seen,now),t['id']))
  elif t['state']=='sent':
   if now-t['sent_at']>WU_ANSWER: c.execute("UPDATE wake_tries SET state='no_answer' WHERE id=?",(t['id'],))
  elif now-t['at']>WU_TAKE and not c.execute("SELECT 1 FROM tasks WHERE id=? AND status='running' AND claimed>?",(t['task'],now-WU_TAKE)).fetchone():
   c.execute("UPDATE wake_tries SET state='failed',note=? WHERE id=?",(f"{_cut(_wu_name(c,t['via']),60)} did not take the request",t['id']))
  if seen>(t['sent_at'] or t['at']) or now-t['at']>WU_TAKE: c.execute("DELETE FROM tasks WHERE id=? AND status='pending'",(t['task'],))
def _wu_name(c,key):
 r=c.execute('SELECT fingerprint FROM tokens WHERE id=?',(key,)).fetchone(); pc=_pc(r['fingerprint']) if r and r['fingerprint'] else ''
 return _pc_name(_pc_clients(c,pc),pc) if pc else _label(c,key) if r else 'A computer that is gone'
def _wu_try(c,t):
 return dict(id=t['id'],state=t['state'],via=_wu_name(c,t['via']),by_itself=bool(t['by_itself']),by=t['by_name'],at=t['at'],sent_at=t['sent_at'],woke_at=t['woke_at'],
  took=max(0,round(t['woke_at']-(t['sent_at'] or t['at']))) if t['woke_at'] else None,note=t['note'])

# ---- a person's side: `who` are the people whose computers these may be ('' is the hub's own account) ------------------------------------------------
def _wu_rule(r): return dict(by_itself=bool(r and r['by_itself']),quiet_from=r['quiet_from'] if r else WU_QUIET[0],quiet_to=r['quiet_to'] if r else WU_QUIET[1],tz=r['tz'] if r else '')
def computer_wakes_of(who):
 """The computers of these people that may be woken or may wake others, how each is, and what became of the last try."""
 now=time.time(); out=[]
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _wu_settle(c,now); cards=_wu_cards(c); done=set()
  for x in sorted(cards,key=lambda x:(not x['data'].get('be_woken'),x['device'])):
   if x['person'] not in who or x['pc'] in done: continue
   pc=x['pc']; done.add(pc); target=_wu_target(c,pc,cards); seen=_wu_seen(c,pc); awake=now-seen<=WU_AWAKE
   line=dict(pc=pc,name=_pc_name(_pc_clients(c,pc),pc),awake=awake,last_seen=seen or None,can_be_woken=bool(target),sends=any(y['pc']==pc and y['data'].get('send') for y in cards))
   if target:
    d=target['data']; via=_wu_senders(c,target,now,cards); t=c.execute('SELECT * FROM wake_tries WHERE pc=? ORDER BY at DESC,id LIMIT 1',(pc,)).fetchone()
    line.update(card=dict(name=d['card'],link=d['link'],armed=d.get('armed',''),ends=d['mac'][-5:]),asks=not any(y['data'].get('takes') for y in cards if y['pc']==pc),via=[_wu_name(c,y['device']) for y in via],why='' if awake or via else _wu_nobody(c,target,cards,now),
     rule=_wu_rule(c.execute('SELECT * FROM wake_rules WHERE pc=?',(pc,)).fetchone()),last=_wu_try(c,t) if t else None)
   out.append(line)
 return dict(now=now,computers=sorted(out,key=lambda x:(x['name'].casefold(),x['pc'])),reasons=list(WU_REASONS),quiet=list(WU_QUIET))
def _wu_nobody(c,target,cards,now):
 """Why nothing can wake this computer now, and what to do."""
 same=[x for x in cards if _wu_fits(x,target)]
 old=sorted({_wu_name(c,x['device']) for x in same if now-x['seen']<=WU_AWAKE and _wu_old_client(x)})
 if old: return ', '.join(old)+(' still runs' if len(old)==1 else ' still run')+' an older AI Hub client: start its receiver again, or sign out and in there.'
 if same: return 'None of the computers that may wake it is on now: '+', '.join(sorted({_wu_name(c,x['device']) for x in same}))+'.'
 return 'No other computer of yours on its network may wake it. Run aihub.py wake on, on one that is on all the time.'
def _wu_mine(c,who,pc):
 x=_wu_target(c,pc) if isinstance(pc,str) else None
 if not x or x['person'] not in who: raise ValueError('That computer cannot be woken: on it, run aihub.py wake on')
 return x
def computer_wake_of(who,pc,by):
 """Press Wake it. A press while a try is under way answers with that one."""
 from hubstore.guardrails import _stop
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _wu_settle(c,now); x=_wu_mine(c,who,pc); name=_pc_name(_pc_clients(c,pc),pc)
  t=c.execute("SELECT * FROM wake_tries WHERE pc=? AND state IN ('asked','sent') ORDER BY at DESC LIMIT 1",(pc,)).fetchone()
  if not t:
   if now-_wu_seen(c,pc)<=WU_AWAKE: raise ValueError(f'{name} is awake: it asked the hub for work less than two minutes ago')
   if _stop(c): raise ValueError('The stop switch is on: no computer takes a request now')
   via=_wu_senders(c,x,now)
   if not via: raise ValueError(_wu_nobody(c,x,_wu_cards(c),now))
   id=_wu_ask(c,x,via[0],by,False,now); t=c.execute('SELECT * FROM wake_tries WHERE id=?',(id,)).fetchone()
  return dict(_wu_try(c,t),name=name)
def computer_wake_set_of(who,pc,by_itself,quiet_from,quiet_to,tz,by):
 """When work waits for this computer: the hub wakes it by itself, but not in the quiet hours, or only when somebody presses (which needs no hours: without
 both of them the ones it had stay)."""
 from hubstore.routines import TZ_RE
 if not isinstance(by_itself,bool): raise ValueError('by_itself must be true or false')
 for v in (quiet_from,quiet_to):
  if not isinstance(v,str) or (v and not WU_HOUR.fullmatch(v)): raise ValueError('A quiet hour is written like 22:00')
 if by_itself and bool(quiet_from)!=bool(quiet_to): raise ValueError('Give both quiet hours, or neither')
 if not isinstance(tz,str) or (tz and not TZ_RE.fullmatch(tz)): raise ValueError('tz is a time zone name such as Europe/Berlin')
 _wu_zone(tz,True)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _wu_mine(c,who,pc)
  if not by_itself and not (quiet_from and quiet_to): was=_wu_rule(c.execute('SELECT * FROM wake_rules WHERE pc=?',(pc,)).fetchone()); quiet_from,quiet_to,tz=was['quiet_from'],was['quiet_to'],was['tz']
  c.execute('''INSERT INTO wake_rules(pc,by_itself,quiet_from,quiet_to,tz,by_name,at) VALUES(?,?,?,?,?,?,?) ON CONFLICT(pc) DO UPDATE SET by_itself=excluded.by_itself,
   quiet_from=excluded.quiet_from,quiet_to=excluded.quiet_to,tz=excluded.tz,by_name=excluded.by_name,at=excluded.at''',(pc,int(by_itself),quiet_from,quiet_to,tz,str(by or '')[:120],time.time()))
  return _wu_rule(c.execute('SELECT * FROM wake_rules WHERE pc=?',(pc,)).fetchone())

# ---- by itself -------------------------------------------------------------------------------------------------------------------------------------
def _wu_zone(tz,strict=False):
 from zoneinfo import ZoneInfo
 try: return ZoneInfo(tz) if tz else datetime.timezone.utc
 except Exception:
  if strict: raise ValueError(f'This hub does not know the time zone {tz}') from None
  return datetime.timezone.utc
def wu_quiet(rule,now):
 """Whether now is in the quiet hours, on the clock of the rule's own zone (from 22:00 to 07:00 goes over midnight; the same hour twice is none)."""
 a,b=rule['quiet_from'],rule['quiet_to']
 if not a or a==b: return False
 at=datetime.datetime.fromtimestamp(now,_wu_zone(rule['tz'])).strftime('%H:%M')
 return a<=at<b if a<b else at>=a or at<b
def _wu_refused(c,r,now):
 """Whether the hub turns this key away now (tokens.token_auth): then its computer takes nothing, awake or not."""
 from hubstore.guardrails import key_turned_away
 from hubstore.key_life import _life_refusal
 from hubstore.users import _key_turned_away
 return bool((r['expires'] and r['expires']<=now) or _paused(_policy(c),r,now) or _life_refusal(c,r,now) or _key_turned_away(c,r['id']) or key_turned_away(c,r['id']))
def _wu_waits(c,pc,now,cards=None):
 """Since when work has waited that is worth waking this computer for, or None: actions, checks, tests and deploy steps, and quick tasks sent to it by name.
 Only what came after it was last awake, and what it takes with nobody there: the work a receiver asks for (tasks_claim, prompt_handoffs_poll), less the
 quick tasks it would show a question about."""
 from hubstore.automation_control import _row
 from hubstore.inbox import _inbox_allows
 from hubstore.prompt_handoffs import HANDOFF_DAYS, _needs_newer
 keys=[r for r in c.execute("SELECT id,restricted,expires,last_seen,created FROM tokens WHERE fingerprint IS NOT NULL AND 'pc-'||substr(fingerprint,1,12)=?",(pc,)).fetchall() if not _wu_refused(c,r,now)]; paused={}
 new,old=_wu_seen(c,pc)-WU_HAD,now-WU_WAIT; kinds=','.join('?'*len(WU_KINDS))
 def held(p):
  if p not in paused: row=_row(c,p) if p else None; paused[p]=bool(row and row['state']=='paused')
  return paused[p]
 found=[]
 for k in keys:
  found+=[r['created'] for r in c.execute(f"SELECT project,created FROM tasks WHERE status='pending' AND target=? AND kind IN ({kinds}) AND created<? AND created>? AND (?=0 OR project IN (SELECT project FROM grants WHERE device=?))",(k['id'],*WU_KINDS,old,new,int(bool(k['restricted'])),k['id'])).fetchall() if not held(r['project'])]
 takes={x['device']:set(x['data'].get('takes') or ()) for x in (_wu_cards(c) if cards is None else cards) if x['pc']==pc}
 for k in keys:
  names=takes.get(k['id'])
  if not names: continue
  for r in c.execute("SELECT id,project,from_device,from_pc,created FROM prompt_handoffs WHERE status='pending' AND background=0 AND to_device IN (?,?) AND from_device<>? AND created<? AND created>? AND id NOT IN (SELECT handoff FROM board_tasks WHERE handoff IS NOT NULL)",(k['id'],pc,k['id'],old,max(new,now-HANDOFF_DAYS*86400))).fetchall():
   who={str(v).casefold() for v in (r['from_device'],r['from_pc'],'Web portal' if r['from_device']=='web' else _label(c,r['from_device'])) if v}   # as the client compares them (aihubclient/task_claims.py trusted)
   if ('*' in names or who&names) and not held(r['project']) and _inbox_allows(c,k['id'],r['from_device']) and not _needs_newer(c,r['id'],k['id']): found.append(r['created'])
 return min(found,default=None)
def _wu_able(c,rule,now,cards):
 """(the computer's card, who can wake it now) when the hub may wake this sleeping computer by itself now, or None. Not whether anything waits."""
 pc=rule['pc']; x=_wu_target(c,pc,cards); seen=_wu_seen(c,pc)
 if not x or now-seen<=WU_AWAKE or wu_quiet(rule,now): return None
 tries=c.execute('SELECT * FROM wake_tries WHERE pc=? ORDER BY at DESC',(pc,)).fetchall(); own=[t for t in tries if t['by_itself']]
 since=max([seen]+[t['at'] for t in tries if not t['by_itself']])
 if sum(t['at']>now-86400 for t in own)>=WU_DAY or sum(t['at']>since and t['sent_at'] is not None for t in own)>=WU_TRIES: return None   # a request that sent nothing is not one of the three
 via=_wu_senders(c,x,now,cards); return (x,via) if via else None
def wake_can(c,key,now):
 """For a scheduled test when no computer of it is on (hubstore/maint_tests.py): whether the hub would wake this key's computer by itself for it."""
 from hubstore.guardrails import _stop
 t=c.execute('SELECT id,fingerprint,expires,last_seen,created FROM tokens WHERE id=?',(key,)).fetchone()
 rule=c.execute('SELECT * FROM wake_rules WHERE pc=? AND by_itself=1',(_pc(t['fingerprint']),)).fetchone() if t and t['fingerprint'] else None
 return bool(rule and not _stop(c) and not _wu_refused(c,t,now) and _wu_able(c,rule,now,_wu_cards(c)))
def wake_up_sweep(now=None):
 """Background (hubweb/maintenance.py): settle the tries under way, and wake the computers whose owner lets the hub, when work waits for them."""
 real=now is None; now=time.time() if real else now
 if real and 0<=now-_WU_LOOKED[0]<WU_LOOK: return []
 _WU_LOOKED[0]=now; asked=[]
 from hubstore.guardrails import _stop
 with connect() as c:
  if not c.execute("SELECT 1 FROM wake_tries WHERE state IN ('asked','sent') OR at<? LIMIT 1",(now-WU_KEEP,)).fetchone() and not c.execute("SELECT 1 FROM wake_rules WHERE by_itself=1 UNION SELECT 1 FROM wake_cards WHERE at<? AND data<>'{}' LIMIT 1",(now-WU_STALE,)).fetchone(): return []
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _wu_settle(c,now); c.execute('DELETE FROM wake_tries WHERE at<?',(now-WU_KEEP,)); _wu_tidy(c,now)
  rules=[dict(r) for r in c.execute('SELECT * FROM wake_rules WHERE by_itself=1 ORDER BY pc').fetchall()]
  if not rules or _stop(c): return []
  cards=_wu_cards(c)
  for rule in rules:
   pc=rule['pc']; got=_wu_able(c,rule,now,cards); last=c.execute('SELECT state,at FROM wake_tries WHERE pc=? ORDER BY at DESC LIMIT 1',(pc,)).fetchone()
   if not got or (last and (last['state'] in ('asked','sent') or now-last['at']<WU_AGAIN)) or _wu_waits(c,pc,now,cards) is None: continue
   asked.append(_wu_ask(c,got[0],got[1][0],'',True,now))
 return asked
def wake_failed(c,now,keys=None):
 """What is wrong (hubstore/hub_health.py): a computer the hub tried to wake by itself without an answer since it was last awake, three signals or a day's
 tries that sent none, while the work still waits."""
 out=[]
 for r in c.execute('SELECT pc FROM wake_rules WHERE by_itself=1').fetchall():
  pc=r['pc']; own=c.execute('SELECT * FROM wake_tries WHERE pc=? AND by_itself=1 AND at>? ORDER BY at',(pc,_wu_seen(c,pc))).fetchall()
  if (sum(t['sent_at'] is not None for t in own)>=WU_TRIES or len(own)>=WU_DAY) and own[-1]['state'] in ('no_answer','failed') and (keys is None or any(k['id'] in keys for k in _pc_clients(c,pc))) and _wu_waits(c,pc,now) is not None: out.append((pc,own))
 return out
