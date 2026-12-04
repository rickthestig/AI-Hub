"""Token usage reports (client aihub-1.24.0, hub 1.54.0). After each turn of Claude Code or Codex in an enrolled folder, the completion hook sums
the tokens that the turn's new transcript lines record, per model and day, and sends them to the hub (usage_tokens_report), so Status, Usage and
cost can show them by person, agent, project and model. Agents with no transcript the client can read (OpenCode, the Claude app, other tools)
report through the hub's report_usage MCP tool instead.

Each report is a running total: one entry per transcript, model and day (Codex: per thread and day), worked out from the transcript itself,
and the hub replaces an entry it already has (the same event from the same key). So a report that failed is simply sent again later, and
reading a transcript again from its start sends the same totals, never double ones. .aihub/usage-offsets.json (never uploaded) remembers how far
each transcript was read and its totals so far, and which file first counted each Claude message: a resumed conversation that copies earlier
messages into a new transcript does not count them again.

Best effort: one quick try, never prints (Claude adds a hook's output to the conversation), never fails the hook. A failed report pauses
reports for 10 minutes; a hub older than 1.54.0 answers Unknown operation, and reports then pause for a day.
"""
import contextlib
import hashlib
import json
import os
import re
import time
from datetime import datetime
from pathlib import Path


def report_tokens(hub,root,client,payload,session):
 """Send the tokens this turn used (see the module note). client is the hook's: 'claude' reads the payload's transcript_path and the subagent
 transcripts beside it, 'codex' the thread's rollout under CODEX_HOME (default ~/.codex). Anything else reports nothing."""
 with contextlib.suppress(Exception):
  path=root/'.aihub'/'usage-offsets.json'
  try: seen=hub.load(path)
  except (OSError,ValueError): seen={}
  seen=seen if isinstance(seen,dict) else {}
  if float(seen.get('paused_until') or 0)>time.time(): return
  if client=='claude': entries,marks=hub.claude_tokens(str(payload.get('transcript_path') or ''),session,seen)
  elif client=='codex': entries,marks=hub.codex_tokens(str(payload.get('thread-id') or session or ''),seen)
  else: return
  if not marks: return
  if entries:
   try: project=hub.load(root/'.aihub'/'state.json').get('project') or ''
   except (OSError,ValueError,AttributeError): project=''
   agent=hub.agent_of(payload,client)
   for e in entries: e.update(project_id=project,agent=agent,session=session if re.fullmatch(r'[\w.:-]{1,128}',session or '') else '')
   problem=hub.send_tokens(entries)
   if problem:
    seen['paused_until']=time.time()+(86400 if problem=='old hub' else 600)
    hub.save(path,seen); return
  seen.pop('paused_until',None)
  for kind,values in marks.items():
   kept=seen.get(kind) if isinstance(seen.get(kind),dict) else {}
   for k,v in values.items(): kept.pop(k,None); kept[k]=v
   seen[kind]=dict(list(kept.items())[-(20000 if kind=='messages' else 200):])   # the newest last; a forgotten transcript is read again from its start
  hub.save(path,seen)


def send_tokens(hub,entries):
 """Send entries to the hub, 200 to a call. Returns '' when all arrived, 'old hub' when the hub does not know usage_tokens_report, else the error.
 A key that may not use the folder's project still reports, without the project."""
 for i in range(0,len(entries),200):
  batch=entries[i:i+200]
  for attempt in (0,1):
   try:
    hub.api('usage_tokens_report',_retries=False,_timeout=5,entries=batch); break
   except RuntimeError as e:
    text=str(e)
    if 'Unknown operation' in text: return 'old hub'
    if attempt==0 and 'project' in text.lower() and any(x.get('project_id') for x in batch):
     batch=[dict(x,project_id='') for x in batch]; continue
    return text or 'failed'
 return ''


def read_new_lines(hub,file,start,limit=64*1024*1024):
 """(bytes, where they start, next offset) of the whole lines of file from offset start: at most limit bytes, the rest left for the next turn.
 A file shorter than start was replaced, so it is read from its beginning (where they start is then 0)."""
 size=file.stat().st_size
 if size<start: start=0
 if size==start: return b'',start,start
 with open(file,'rb') as f:
  f.seek(start); data=f.read(min(size-start,limit))
 end=data.rfind(b'\n')
 if end<0: return b'',start,start   # a line still being written
 return data[:end+1],start,start+end+1


def iso_time(hub,text):
 """Seconds since 1970 of an ISO time such as 2026-12-03T22:01:02.123Z, or None."""
 try: return datetime.fromisoformat(str(text).replace('Z','+00:00')).timestamp()
 except (TypeError,ValueError): return None


def usage_entry(hub,model,sums,at,event):
 """One report for the hub, or None when nothing was used, the model name is not one the hub takes, or it is older than the hub keeps (40 days)."""
 now=time.time()
 if not any(sums.values()) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:@/\[\]+-]{0,99}',model or 'x'): return None
 if at is None or at>now: at=now
 if at<now-39*86400: return None
 return dict({k:min(int(v),10**12) for k,v in sums.items()},model=model,at=at,event=event)


def day_totals(hub,totals,keep=60):
 """totals ({'model|day': [input, output, cache_read, cache_write, at]}) without its oldest days beyond keep, the one being added kept."""
 if len(totals)<=keep: return totals
 order=sorted(totals,key=lambda k:k.rsplit('|',1)[-1])
 return {k:totals[k] for k in order[-keep:]}


def claude_tokens(hub,transcript,session,seen):
 """(entries, marks) for a Claude Code turn. Reads the new lines of the session's transcript and of its subagent transcripts
 (<transcript name>/subagents/*.jsonl); counts each assistant message once (a message written in several lines by its last line, and a message
 another transcript counted first not at all); and sends the running total of each model and day it touched. marks: {'files': {path:
 {'offset', 'totals', 'tail'}}, 'messages': {message: file}} to remember once the entries have arrived."""
 if not transcript: return [],{}
 main=Path(transcript)
 if main.suffix!='.jsonl' or not main.is_file(): return [],{}
 files=[main]
 sub=main.with_suffix('')/'subagents'
 with contextlib.suppress(OSError):
  if sub.is_dir(): files+=sorted(sub.glob('*.jsonl'),key=lambda p:p.stat().st_mtime)[-50:]
 known=seen.get('files') if isinstance(seen.get('files'),dict) else {}
 owners=seen.get('messages') if isinstance(seen.get('messages'),dict) else {}
 entries=[]; marks={}; owned={}
 for file in files:
  key=str(file); fid=hashlib.sha256(key.encode()).hexdigest()[:10]
  state=known.get(key) if isinstance(known.get(key),dict) else {}
  try: start=int(state.get('offset') or 0)
  except (TypeError,ValueError): start=0
  try: data,begin,end=hub.read_new_lines(file,start)
  except OSError: continue
  if end==begin and begin: continue
  totals=dict(state['totals']) if begin and isinstance(state.get('totals'),dict) else {}   # read from the start: the totals start again
  tail=state.get('tail') if begin and isinstance(state.get('tail'),list) and len(state.get('tail'))==3 else None
  messages={}; last=''
  for raw in data.split(b'\n'):
   if b'"usage"' not in raw: continue
   try: line=json.loads(raw)
   except ValueError: continue
   message=line.get('message') if isinstance(line,dict) and line.get('type')=='assistant' else None
   usage=message.get('usage') if isinstance(message,dict) else None
   if not isinstance(usage,dict): continue
   number=lambda k:usage.get(k) if isinstance(usage.get(k),int) and not isinstance(usage.get(k),bool) and usage.get(k)>0 else 0
   ident=str(message.get('id') or '')+':'+str(line.get('requestId') or '')
   name=hashlib.sha256((ident if ident!=':' else raw.decode('utf-8','replace')).encode()).hexdigest()[:12]
   messages[name]=(str(message.get('model') or ''),hub.iso_time(line.get('timestamp')),
    [number('input_tokens'),number('output_tokens'),number('cache_read_input_tokens'),number('cache_creation_input_tokens')])
   last=name
  touched=set()
  if tail and tail[0] in messages and isinstance(totals.get(tail[1]),list):   # the last message of the read before went on in these lines
   t=totals[tail[1]]
   totals[tail[1]]=[max(0,t[j]-int(tail[2][j])) for j in range(4)]+[t[4]]; touched.add(tail[1])
  tail=None
  for name,(model,at,counts) in messages.items():
   if owners.get(name,fid)!=fid or owned.get(name,fid)!=fid: continue   # counted in another transcript first (a resumed conversation)
   owned[name]=fid
   if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:@/\[\]+-]{0,99}',model) or not any(counts): continue
   at=at if at is not None else time.time()
   k=model+'|'+time.strftime('%Y-%m-%d',time.gmtime(at))
   t=totals.get(k) if isinstance(totals.get(k),list) and len(totals.get(k))==5 else [0,0,0,0,0]
   totals[k]=[t[0]+counts[0],t[1]+counts[1],t[2]+counts[2],t[3]+counts[3],max(float(t[4] or 0),at)]
   touched.add(k)
   if name==last: tail=[name,k,counts]
  totals=hub.day_totals(totals)
  for k in sorted(touched):
   if k not in totals: continue
   model=k.rsplit('|',1)[0]; t=totals[k]
   e=hub.usage_entry(model,dict(input=t[0],output=t[1],cache_read=t[2],cache_write=t[3]),t[4],'claude:'+hashlib.sha256(f'{key}|{k}'.encode()).hexdigest()[:40])
   if e: entries.append(e)
  marks[key]={'offset':end,'totals':totals,'tail':tail}
 if not marks: return [],{}
 return entries,{'files':marks,'messages':owned}


def codex_tokens(hub,thread,seen):
 """(entries, marks) for a Codex turn. Codex logs the thread's running token total (token_count) in its rollout file; the tokens of a day are
 the day's last total minus the last total before it, sent as one entry per thread and day for the model of the day's last turn, so reading the
 rollout again from its start sends the same numbers. Codex counts cached input inside input_tokens; the hub gets them apart.
 marks: {'codex': {thread: {'offset', 'model', 'days'}}}. Untried against a real Codex install."""
 if not re.fullmatch(r'[\w.-]{8,128}',thread or ''): return [],{}
 home=Path(os.environ.get('CODEX_HOME') or Path.home()/'.codex')/'sessions'
 found=None
 for back in range(0,31):   # rollouts sit in sessions/YYYY/MM/DD/ by the day the thread started
  day=time.localtime(time.time()-back*86400)
  folder=home/time.strftime('%Y',day)/time.strftime('%m',day)/time.strftime('%d',day)
  with contextlib.suppress(OSError):
   hits=sorted(folder.glob(f'rollout-*-{thread}.jsonl'))
   if hits: found=hits[-1]; break
 if not found: return [],{}
 known=seen.get('codex') if isinstance(seen.get('codex'),dict) else {}
 state=known.get(thread) if isinstance(known.get(thread),dict) else {}
 try: start=int(state.get('offset') or 0)
 except (TypeError,ValueError): start=0
 data,begin,end=hub.read_new_lines(found,start)
 if end==begin and begin: return [],{}
 days=dict(state['days']) if begin and isinstance(state.get('days'),dict) else {}
 model=str(state.get('model') or '') if days else ''
 touched=set()
 for raw in data.split(b'\n'):
  if b'token_count' not in raw and b'turn_context' not in raw: continue
  try: line=json.loads(raw)
  except ValueError: continue
  payload=line.get('payload') if isinstance(line,dict) else None
  if not isinstance(payload,dict): continue
  if line.get('type')=='turn_context' and isinstance(payload.get('model'),str): model=payload['model']; continue
  info=payload.get('info') if payload.get('type')=='token_count' else None
  usage=info.get('total_token_usage') if isinstance(info,dict) else None
  if not isinstance(usage,dict): continue
  at=hub.iso_time(line.get('timestamp')) or time.time()
  day=time.strftime('%Y-%m-%d',time.gmtime(at))
  days[day]=[int(usage.get('input_tokens') or 0),int(usage.get('cached_input_tokens') or 0),int(usage.get('output_tokens') or 0),at,model]
  touched.add(day)
 order=sorted(days)
 entries=[]
 for day in sorted(touched):
  now=days[day]; i=order.index(day); before=days[order[i-1]] if i else [0,0,0,0,'']
  grow=[max(0,now[j]-before[j]) for j in range(3)]
  cached=min(grow[1],grow[0])
  e=hub.usage_entry(str(now[4] or ''),dict(input=grow[0]-cached,output=grow[2],cache_read=cached,cache_write=0),now[3],
   'codex:'+hashlib.sha256(f'{thread}|{day}'.encode()).hexdigest()[:40])
  if e: entries.append(e)
 return entries,{'codex':{thread:{'offset':end,'model':model,'days':{d:days[d] for d in order[-60:]}}}}
