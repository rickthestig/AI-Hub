"""Reading Claude Code transcripts for token usage: which transcript a session wrote, its subagent transcripts, and the assistant messages
with their token counts in some of its lines. Part of token_usage.claude_tokens until client aihub-1.57.0."""
import contextlib
import hashlib
import json
import os
import re
from pathlib import Path


def claude_transcript(transcript,session):
 """The session's transcript: the one named, or the newest CLAUDE_CONFIG_DIR/projects/*/<session>.jsonl; None when there is none."""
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
 return main


def with_subagents(main,include_subagents,subagent_limit):
 """The transcript and, when asked, its subagent transcripts (<name>/subagents/*.jsonl, oldest first, the newest subagent_limit)."""
 files=[main]
 if include_subagents:
  sub=main.with_suffix('')/'subagents'
  with contextlib.suppress(OSError):
   if not sub.is_symlink() and sub.is_dir():
    subs=sorted((p for p in sub.glob('*.jsonl') if not p.is_symlink() and p.is_file()),key=lambda p:p.stat().st_mtime)
    files+=subs if subagent_limit is None else subs[-subagent_limit:]
 return files


def usage_messages(hub,data):
 """{message name: (model, time, [input, output, cache read, cache write])} for the assistant messages in these transcript lines, and the
 name of the last one."""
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
 return messages,last

