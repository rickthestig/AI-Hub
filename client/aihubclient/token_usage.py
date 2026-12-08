"""Token usage reports (client aihub-1.24.0+, hub 1.54.0+). After each turn of Claude Code or Codex in an enrolled folder, the completion hook sums
the tokens that the turn's new transcript lines record, per model and day, and sends them to the hub (usage_tokens_report), so Status, Usage and
cost can show them by person, agent, project and model. Agents with no transcript the client can read (OpenCode, the Claude app, other tools)
report through the hub's report_usage MCP tool instead.

Each report is a running total: one entry per transcript, model and day (Codex: per thread and day), worked out from the transcript itself,
and the hub replaces an entry it already has (the same event from the same key). So a report that failed is simply sent again later, and
reading a transcript again from its start sends the same totals, never double ones. .aihub/usage-offsets.json (never uploaded) remembers how far
each transcript was read and its totals so far, and which file first counted each Claude message: a resumed conversation that copies earlier
messages into a new transcript does not count them again.

Retroactive backfill (client aihub-1.26.0, `aihub.py usage backfill` or receiver task `usage_backfill`) scans local Claude Code and Codex
transcripts up to N days back (default 400), resolves each transcript's project from its recorded `cwd` (falling back to projects.json and
agent.json, validated against `list_projects`), pre-seeds Claude message owners from existing usage-offsets.json files, and reports using the
exact same deterministic event IDs so re-running backfill never double-counts.

Best effort for live hooks: one quick try, never prints (Claude adds a hook's output to the conversation), never fails the hook. A failed report
pauses reports for 10 minutes; a hub older than 1.54.0 answers Unknown operation, and reports then pause for a day.
"""
import argparse
import contextlib
import hashlib
import json
import os
import re
import time
from datetime import datetime
from pathlib import Path


def report_tokens(hub,root,client,payload,session):
 """Send the tokens this turn used (see the module note). Dispatches on hub.agent_of(payload, client): 'claude' reads the payload's
 transcript_path (falling back to CLAUDE_CONFIG_DIR/projects/*/<session>.jsonl) and the subagent transcripts beside it, 'codex' reads the
 payload's transcript_path or the thread's rollout under CODEX_HOME (default ~/.codex). Anything else reports nothing."""
 with contextlib.suppress(Exception):
  path=root/'.aihub'/'usage-offsets.json'
  try: seen=hub.load(path)
  except (OSError,ValueError): seen={}
  seen=seen if isinstance(seen,dict) else {}
  if float(seen.get('paused_until') or 0)>time.time(): return
  agent=hub.agent_of(payload,client)
  if agent=='claude': entries,marks=hub.claude_tokens(str(payload.get('transcript_path') or ''),session,seen)
  elif agent=='codex': entries,marks=hub.codex_tokens(str(payload.get('thread-id') or session or ''),seen,str(payload.get('transcript_path') or ''))
  else: return
  if not marks: return
  if entries:
   try: project=hub.load(root/'.aihub'/'state.json').get('project') or ''
   except (OSError,ValueError,AttributeError): project=''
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


def send_tokens(hub,entries,backfill=False,stats=None):
 """Send entries to the hub, 200 to a call. Returns '' when all arrived, 'old hub' when the hub does not know usage_tokens_report, else the error.
 A key that may not use a project still reports those entries without the project, without stripping valid projects in the same batch.
 With backfill=True, uses retries and a 30s timeout and passes backfill=True; if an older hub does not accept backfill, falls back to the 39-day window."""
 use_backfill=bool(backfill)
 age_limit=None
 retries=bool(backfill)
 timeout=30 if backfill else 5
 def note(key,delta):
  if isinstance(stats,dict) and delta: stats[key]=stats.get(key,0)+delta
 def call(batch):
  if use_backfill: return hub.api('usage_tokens_report',_retries=retries,_timeout=timeout,entries=batch,backfill=True)
  return hub.api('usage_tokens_report',_retries=retries,_timeout=timeout,entries=batch)
 def filter_age(batch,limit):
  cutoff=time.time()-limit
  kept=[x for x in batch if x.get('at') is None or float(x['at'])>=cutoff]
  note('skipped_old',len(batch)-len(kept))
  return kept
 def send_batch(batch,allow_split=True):
  nonlocal use_backfill,age_limit
  if age_limit is not None:
   batch=filter_age(batch,age_limit)
   if not batch: return ''
  stripped=False
  while batch:
   try:
    call(batch); note('entries_sent',len(batch)); return ''
   except RuntimeError as e:
    text=str(e)
    if 'Unknown operation' in text: return 'old hub'
    if use_backfill and 'backfill' in text.lower() and ('unexpected keyword' in text.lower() or 'unknown' in text.lower()):
     use_backfill=False; age_limit=39*86400
     batch=filter_age(batch,age_limit)
     continue
    m=re.search(r'in the last (\d+) days',text)
    if m and backfill:
     new_limit=max(1,int(m.group(1))*86400-60)
     if age_limit is None or new_limit<age_limit:
      age_limit=new_limit
      kept=filter_age(batch,age_limit)
      if len(kept)<len(batch):
       batch=kept; continue
    if not stripped and 'project' in text.lower() and any(x.get('project_id') for x in batch):
     pids={x.get('project_id') for x in batch if x.get('project_id')}
     if allow_split and len(pids)>1:
      groups={}
      for x in batch: groups.setdefault(x.get('project_id') or '',[]).append(x)
      for sub in groups.values():
       err=send_batch(sub,allow_split=False)
       if err: return err
      return ''
     batch=[dict(x,project_id='') for x in batch]; stripped=True; continue
    return text or 'failed'
  return ''
 for i in range(0,len(entries),200):
  err=send_batch(entries[i:i+200])
  if err: return err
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


def usage_entry(hub,model,sums,at,event,max_age_days=39):
 """One report for the hub, or None when nothing was used, the model name is not one the hub takes, or it is older than max_age_days (default 39)."""
 now=time.time()
 if not any(sums.values()) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:@/\[\]+-]{0,99}',model or 'x'): return None
 if at is None or at>now: at=now
 if max_age_days is not None and at<now-max_age_days*86400: return None
 return dict({k:min(int(v),10**12) for k,v in sums.items()},model=model,at=at,event=event)


def day_totals(hub,totals,keep=60):
 """totals ({'model|day': [input, output, cache_read, cache_write, at]}) without its oldest days beyond keep (keep=None keeps all)."""
 if keep is None or len(totals)<=keep: return totals
 order=sorted(totals,key=lambda k:k.rsplit('|',1)[-1])
 return {k:totals[k] for k in order[-keep:]}


def claude_tokens(hub,transcript,session,seen,max_age_days=39,keep_days=60,full_read=False,include_subagents=True,subagent_limit=50,stats=None):
 """(entries, marks) for a Claude Code turn. Reads the new lines of the session's transcript (falling back to
 CLAUDE_CONFIG_DIR/projects/*/<session>.jsonl when transcript is omitted) and of its subagent transcripts
 (<transcript name>/subagents/*.jsonl); counts each assistant message once (a message written in several lines by its last line, and a message
 another transcript counted first not at all); and sends the running total of each model and day it touched. marks: {'files': {path:
 {'offset', 'totals', 'tail'}}, 'messages': {message: file}} to remember once the entries have arrived."""
 main=None
 if transcript:
  cand=Path(transcript)
  with contextlib.suppress(OSError):
   if cand.suffix=='.jsonl' and not cand.is_symlink() and cand.is_file(): main=cand
 elif re.fullmatch(r'[\w.-]{8,128}',session or ''):
  base=Path(os.environ.get('CLAUDE_CONFIG_DIR') or Path.home()/'.claude')/'projects'
  best=None
  with contextlib.suppress(OSError):
   for cand in base.glob(f'*/{session}.jsonl'):
    try:
     if cand.is_symlink() or not cand.is_file(): continue
     mtime=cand.stat().st_mtime
    except OSError: continue
    if best is None or (mtime,str(cand))>best[0]: best=((mtime,str(cand)),cand)
  if best: main=best[1]
 if not main: return [],{}
 files=[main]
 if include_subagents:
  sub=main.with_suffix('')/'subagents'
  with contextlib.suppress(OSError):
   if not sub.is_symlink() and sub.is_dir():
    subs=sorted((p for p in sub.glob('*.jsonl') if not p.is_symlink() and p.is_file()),key=lambda p:p.stat().st_mtime)
    files+=subs if subagent_limit is None else subs[-subagent_limit:]
 known=seen.get('files') if isinstance(seen.get('files'),dict) else {}
 owners=seen.get('messages') if isinstance(seen.get('messages'),dict) else {}
 entries=[]; marks={}; owned={}
 for file in files:
  key=str(file); fid=hashlib.sha256(key.encode()).hexdigest()[:10]
  state=known.get(key) if isinstance(known.get(key),dict) else {}
  try: start=int(state.get('offset') or 0)
  except (TypeError,ValueError): start=0
  pos=start; read_any=False; failed=False
  totals=None; tail=None; touched=set()
  while True:
   try: data,begin,end=hub.read_new_lines(file,pos)
   except OSError: failed=not read_any; break
   if totals is None:
    if end==begin and begin: failed=True; break
    totals=dict(state['totals']) if begin and isinstance(state.get('totals'),dict) else {}   # read from the start: the totals start again
    tail=state.get('tail') if begin and isinstance(state.get('tail'),list) and len(state.get('tail'))==3 else None
   elif end==begin:
    break
   elif begin==0 and pos!=0:
    totals={}; tail=None; touched.clear()
   read_any=True; pos=end
   if data:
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
   if not full_read or end==begin: break
  if failed: continue
  totals=hub.day_totals(totals,keep=keep_days)
  for k in sorted(touched):
   if k not in totals: continue
   model=k.rsplit('|',1)[0]; t=totals[k]
   sums=dict(input=t[0],output=t[1],cache_read=t[2],cache_write=t[3])
   e=hub.usage_entry(model,sums,t[4],'claude:'+hashlib.sha256(f'{key}|{k}'.encode()).hexdigest()[:40],max_age_days=max_age_days)
   if e: entries.append(e)
   elif isinstance(stats,dict) and max_age_days is not None and any(sums.values()) and t[4] is not None and t[4]<time.time()-max_age_days*86400:
    stats['skipped_old']=stats.get('skipped_old',0)+1
  marks[key]={'offset':pos,'totals':totals,'tail':tail}
 if not marks: return [],{}
 return entries,{'files':marks,'messages':owned}


def codex_tokens(hub,thread,seen,transcript='',max_age_days=39,keep_days=60,full_read=False,stats=None):
 """(entries, marks) for a Codex turn. Codex logs the thread's running token total (token_count) in its rollout file; the tokens of a day are
 the day's last total minus the last total before it, sent as one entry per thread and day for the model of the day's last turn, so reading the
 rollout again from its start sends the same numbers. Codex counts cached input inside input_tokens; the hub gets them apart.
 Accepts an explicit transcript path when provided, otherwise searches CODEX_HOME/sessions/YYYY/MM/DD/rollout-*-<thread>.jsonl across
 range(-1, 31) days to cover UTC/local midnight boundaries. marks: {'codex': {thread: {'offset', 'model', 'days'}}}."""
 found=None
 if transcript:
  cand=Path(transcript)
  with contextlib.suppress(OSError):
   if cand.suffix=='.jsonl' and not cand.is_symlink() and cand.is_file(): found=cand
 valid_thread=bool(re.fullmatch(r'[\w.-]{8,128}',thread or ''))
 if not found:
  if not valid_thread: return [],{}
  home=Path(os.environ.get('CODEX_HOME') or Path.home()/'.codex')/'sessions'
  for back in range(-1,31):   # rollouts sit in sessions/YYYY/MM/DD/ by the day the thread started (-1 covers UTC/local midnight)
   day=time.localtime(time.time()-back*86400)
   folder=home/time.strftime('%Y',day)/time.strftime('%m',day)/time.strftime('%d',day)
   with contextlib.suppress(OSError):
    hits=sorted(p for p in folder.glob(f'rollout-*-{thread}.jsonl') if not p.is_symlink() and p.is_file())
    if hits: found=hits[-1]; break
 if not found: return [],{}
 if valid_thread:
  tid=thread
 else:
  m=re.fullmatch(r'rollout-\d{4}-\d{2}-\d{2}T\d{2}-\d{2}-\d{2}-([\w.-]{8,128})',found.stem)
  tid=m.group(1) if m else (found.stem if re.fullmatch(r'[\w.-]{8,128}',found.stem) else hashlib.sha256(str(found).encode()).hexdigest()[:24])
 known=seen.get('codex') if isinstance(seen.get('codex'),dict) else {}
 state=known.get(tid) if isinstance(known.get(tid),dict) else {}
 try: start=int(state.get('offset') or 0)
 except (TypeError,ValueError): start=0
 pos=start; read_any=False; failed=False
 days=None; model=''; touched=set()
 while True:
  try: data,begin,end=hub.read_new_lines(found,pos)
  except OSError: failed=not read_any; break
  if days is None:
   if end==begin and begin: failed=True; break
   days=dict(state['days']) if begin and isinstance(state.get('days'),dict) else {}
   model=str(state.get('model') or '') if days else ''
  elif end==begin:
   break
  elif begin==0 and pos!=0:
   days={}; model=''; touched.clear()
  read_any=True; pos=end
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
  if not full_read or end==begin: break
 if failed: return [],{}
 order=sorted(days)
 entries=[]
 for day in sorted(touched):
  now=days[day]; i=order.index(day); before=days[order[i-1]] if i else [0,0,0,0,'']
  grow=[max(0,now[j]-before[j]) for j in range(3)]
  cached=min(grow[1],grow[0])
  sums=dict(input=grow[0]-cached,output=grow[2],cache_read=cached,cache_write=0)
  mname=str(now[4] or '')
  e=hub.usage_entry(mname,sums,now[3],'codex:'+hashlib.sha256(f'{tid}|{day}'.encode()).hexdigest()[:40],max_age_days=max_age_days)
  if e: entries.append(e)
  elif isinstance(stats,dict) and max_age_days is not None and any(sums.values()) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:@/\[\]+-]{0,99}',mname or 'x') and now[3] is not None and now[3]<time.time()-max_age_days*86400:
   stats['skipped_old']=stats.get('skipped_old',0)+1
 keep_order=order if keep_days is None else order[-keep_days:]
 return entries,{'codex':{tid:{'offset':pos,'model':model,'days':{d:days[d] for d in keep_order}}}}


def backfill_tokens(hub,days=400,dry_run=False,enrolled_only=False):
 """Scan local Claude Code and Codex transcripts up to `days` back and report past token usage to the hub using the exact same deterministic
 event IDs as live hooks (100% idempotent). Returns {files_scanned, entries_found, entries_sent, projects_matched, skipped_old, errors}."""
 days=max(1,min(3650,int(days)))
 errors=[]
 stats={'skipped_old':0,'entries_sent':0}

 # 1. Fetch allowed projects once at start to validate resolved project_ids before batching.
 allowed=None
 try:
  listed=hub.api('list_projects',_retries=True,_timeout=30)
  if isinstance(listed,list):
   allowed={p['id'] for p in listed if isinstance(p,dict) and isinstance(p.get('id'),str) and p['id']}
 except (RuntimeError,OSError) as e:
  if not dry_run: errors.append('list_projects: '+str(e))

 # 2. Build reverse map of known project folders (projects.json + agent.json) and track folders to seed usage-offsets.json.
 prefix_map=[]   # list of (Path.parts tuple, project_id)
 seen_prefixes={}
 seed_roots=set()
 def add_folder(folder,pid):
  if not isinstance(folder,str) or not folder.strip() or not isinstance(pid,str) or not pid.strip(): return
  p=Path(folder).expanduser()
  seed_roots.add(p)
  cands=[Path(os.path.normpath(str(p)))]
  with contextlib.suppress(OSError):
   r=p.resolve()
   if r!=cands[0]: cands.append(r)
  for c in cands:
   parts=c.parts
   if parts and parts not in seen_prefixes:
    seen_prefixes[parts]=pid
    prefix_map.append((parts,pid))

 with contextlib.suppress(Exception):
  known_file=hub.CONFIG.with_name('projects.json')
  if known_file.exists():
   known=hub.load(known_file)
   if isinstance(known,dict):
    for pid,folder in known.items(): add_folder(folder,pid)
 with contextlib.suppress(Exception):
  conf=hub.agent_config()
  for pid,entry in (conf.get('projects') or {}).items():
   if isinstance(entry,dict): add_folder(entry.get('dir',''),pid)
 prefix_map.sort(key=lambda item:len(item[0]),reverse=True)

 # Helper: load usage-offsets.json message owners from an enrolled folder without mutating it.
 owners={}
 seeded_dirs=set()
 def seed_owners_from(folder):
  try: key=str(Path(folder).expanduser().resolve())
  except OSError: key=str(folder)
  if key in seeded_dirs: return
  seeded_dirs.add(key)
  path=Path(folder).expanduser()/'.aihub'/'usage-offsets.json'
  with contextlib.suppress(OSError,ValueError):
   if path.is_symlink() or not path.is_file(): return
   data=hub.load(path)
   msgs=data.get('messages') if isinstance(data,dict) else None
   if isinstance(msgs,dict):
    for mid,fid in msgs.items():
     if isinstance(mid,str) and isinstance(fid,str) and mid not in owners: owners[mid]=fid

 for root in list(seed_roots): seed_owners_from(root)

 # Helper: extract first cwd recorded in a transcript JSONL.
 def extract_cwd(file,kind):
  with contextlib.suppress(OSError):
   with open(file,'rb') as f:
    for raw in f:
     if b'"cwd"' not in raw: continue
     try: line=json.loads(raw)
     except ValueError: continue
     if not isinstance(line,dict): continue
     if kind=='claude':
      cwd=line.get('cwd')
      if isinstance(cwd,str) and cwd.strip(): return cwd.strip()
     else:
      payload=line.get('payload')
      if line.get('type') in ('session_meta','turn_context') and isinstance(payload,dict):
       cwd=payload.get('cwd')
       if isinstance(cwd,str) and cwd.strip(): return cwd.strip()
      cwd=line.get('cwd')
      if isinstance(cwd,str) and cwd.strip(): return cwd.strip()
  return ''

 # Helper: resolve cwd -> (validated project_id, enrolled_root_or_None).
 cwd_cache={}
 def resolve_project(cwd):
  if not cwd: return '',None
  if cwd in cwd_cache: return cwd_cache[cwd]
  pid=''; found_root=None
  p=Path(cwd).expanduser()
  is_dir=False
  with contextlib.suppress(OSError): is_dir=p.is_dir()
  if is_dir:
   with contextlib.suppress(OSError):
    rp=p.resolve()
    for d in (rp,*rp.parents):
     state=d/'.aihub'/'state.json'
     try:
      if state.is_symlink() or not state.is_file(): continue
      got=hub.load(state)
      if isinstance(got,dict) and isinstance(got.get('project'),str) and got['project']:
       pid=got['project']; found_root=d; break
     except (OSError,ValueError): continue
  if not pid and prefix_map:
   cand_parts=[Path(os.path.normpath(str(p))).parts]
   with contextlib.suppress(OSError):
    rp=p.resolve()
    if rp.parts!=cand_parts[0]: cand_parts.append(rp.parts)
   best_len=0
   for parts in cand_parts:
    for pref,mapped_pid in prefix_map:
     n=len(pref)
     if n>best_len and len(parts)>=n and parts[:n]==pref:
      pid=mapped_pid; best_len=n
      break
  if pid and allowed is not None and pid not in allowed: pid=''
  cwd_cache[cwd]=(pid,found_root)
  return pid,found_root

 # 3. Discover ALL Claude transcripts + subagents (skipping symlinks), oldest-first.
 claude_files=[]   # list of (mtime, str(path), Path, session_id, parent_path_or_None)
 claude_base=Path(os.environ.get('CLAUDE_CONFIG_DIR') or Path.home()/'.claude')/'projects'
 with contextlib.suppress(OSError):
  if not claude_base.is_symlink() and claude_base.is_dir():
   for proj_dir in claude_base.iterdir():
    try:
     if proj_dir.is_symlink() or not proj_dir.is_dir(): continue
    except OSError: continue
    with contextlib.suppress(OSError):
     for item in proj_dir.iterdir():
      try:
       if item.is_symlink(): continue
       if item.is_file() and item.suffix=='.jsonl':
        claude_files.append((item.stat().st_mtime,str(item),item,item.stem,None))
       elif item.is_dir():
        sub=item/'subagents'
        if sub.is_symlink() or not sub.is_dir(): continue
        parent_file=proj_dir/(item.name+'.jsonl')
        for sf in sub.glob('*.jsonl'):
         try:
          if sf.is_symlink() or not sf.is_file(): continue
          claude_files.append((sf.stat().st_mtime,str(sf),sf,item.name,parent_file))
         except OSError: continue
      except OSError: continue
 claude_files.sort(key=lambda t:(t[0],t[1]))

 # Pre-resolve cwds for Claude transcripts and seed usage-offsets.json from any discovered enrolled roots before scanning.
 claude_resolved=[]
 parent_cwd_cache={}
 for _mtime,_s,file,sess,parent_file in claude_files:
  cwd=extract_cwd(file,'claude')
  if not cwd and parent_file is not None:
   pkey=str(parent_file)
   if pkey not in parent_cwd_cache:
    with contextlib.suppress(OSError):
     parent_cwd_cache[pkey]=extract_cwd(parent_file,'claude') if (not parent_file.is_symlink() and parent_file.is_file()) else ''
   cwd=parent_cwd_cache.get(pkey,'')
  pid,found_root=resolve_project(cwd)
  if found_root is not None: seed_owners_from(found_root)
  claude_resolved.append((file,sess,pid))

 # 4. Scan Claude transcripts oldest-first using pre-seeded owners.
 all_entries=[]; files_scanned=0
 claude_seen={'messages':owners}
 for file,sess,pid in claude_resolved:
  files_scanned+=1
  if enrolled_only and not pid: continue
  entries,marks=hub.claude_tokens(str(file),sess,claude_seen,max_age_days=days,keep_days=None,full_read=True,include_subagents=False,stats=stats)
  if isinstance(marks,dict) and isinstance(marks.get('messages'),dict): owners.update(marks['messages'])
  safe_sess=sess if re.fullmatch(r'[\w.:-]{1,128}',sess or '') else ''
  for e in entries:
   e.update(project_id=pid,agent='claude',session=safe_sess)
   all_entries.append(e)

 # 5. Discover ALL Codex rollouts within days (back=-1..days, skipping symlinks), oldest-first.
 codex_files=[]
 seen_codex=set()
 codex_base=Path(os.environ.get('CODEX_HOME') or Path.home()/'.codex')/'sessions'
 with contextlib.suppress(OSError):
  if not codex_base.is_symlink() and codex_base.is_dir():
   now=time.time()
   for back in range(-1,days+1):
    day=time.localtime(now-back*86400)
    y_dir=codex_base/time.strftime('%Y',day)
    m_dir=y_dir/time.strftime('%m',day)
    d_dir=m_dir/time.strftime('%d',day)
    try:
     if y_dir.is_symlink() or m_dir.is_symlink() or d_dir.is_symlink() or not d_dir.is_dir(): continue
    except OSError: continue
    with contextlib.suppress(OSError):
     for cand in d_dir.glob('rollout-*.jsonl'):
      key=str(cand)
      if key in seen_codex: continue
      try:
       if cand.is_symlink() or not cand.is_file(): continue
       seen_codex.add(key)
       codex_files.append((cand.stat().st_mtime,key,cand))
      except OSError: continue
 codex_files.sort(key=lambda t:(t[0],t[1]))

 for _mtime,_s,file in codex_files:
  files_scanned+=1
  cwd=extract_cwd(file,'codex')
  pid,_root=resolve_project(cwd)
  if enrolled_only and not pid: continue
  entries,marks=hub.codex_tokens('',{},transcript=str(file),max_age_days=days,keep_days=None,full_read=True,stats=stats)
  tid=next(iter(marks.get('codex') or {}), '') if isinstance(marks,dict) else ''
  safe_sess=tid if re.fullmatch(r'[\w.:-]{1,128}',tid or '') else ''
  for e in entries:
   e.update(project_id=pid,agent='codex',session=safe_sess)
   all_entries.append(e)

 entries_found=len(all_entries)
 projects_matched=len({e['project_id'] for e in all_entries if e.get('project_id')})

 if all_entries and not dry_run:
  problem=hub.send_tokens(all_entries,backfill=True,stats=stats)
  if problem: errors.append(problem)

 return {
  'files_scanned':files_scanned,
  'entries_found':entries_found,
  'entries_sent':0 if dry_run else stats['entries_sent'],
  'projects_matched':projects_matched,
  'skipped_old':stats['skipped_old'],
  'errors':errors,
 }


def main(hub,argv):
 """CLI for `aihub.py usage ...` (currently `usage backfill`)."""
 p=argparse.ArgumentParser(prog='aihub.py usage',description='Token usage tools: backfill past Claude Code and Codex transcripts to the hub.')
 sub=p.add_subparsers(dest='cmd',required=True)
 bp=sub.add_parser('backfill',help='scan local Claude Code and Codex transcripts and send past token usage to the hub')
 bp.add_argument('--days',type=int,default=400,help='how many days back to include (default 400, 1..3650)')
 bp.add_argument('--dry-run',action='store_true',help='scan and count entries without sending anything to the hub')
 bp.add_argument('--enrolled-only',action='store_true',help='only include transcripts whose folder maps to a hub project')
 args=p.parse_args(argv)
 if args.cmd=='backfill':
  if not 1<=args.days<=3650: p.error('--days must be between 1 and 3650')
  res=hub.backfill_tokens(days=args.days,dry_run=args.dry_run,enrolled_only=args.enrolled_only)
  action='Dry run: would send' if args.dry_run else 'Backfilled'
  count=res['entries_found'] if args.dry_run else res['entries_sent']
  msg=f"{action} {count} token usage entries across {res['projects_matched']} project(s) from {res['files_scanned']} transcript file(s)"
  if res['skipped_old']: msg+=f" ({res['skipped_old']} older entries skipped)"
  print(msg)
  if res['errors']:
   for err in res['errors']: hub.log('AI Hub usage backfill:',err)
   raise RuntimeError('; '.join(res['errors']))
