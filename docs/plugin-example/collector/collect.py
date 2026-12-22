#!/usr/bin/env python3
"""Activity collector: the sample data collector plugin's own program (docs/plugins.md, Data collectors). Standard library only.

It reads what the hub lets the plugin read, with the plugin's read key, and appends each read to JSON Lines files in a folder:
  agents.jsonl     who is working now (one line per read: the whole list)
  board.jsonl      board items and tasks that changed since the last read
  responses.jsonl  agents' and reviewers' answers that changed since the last read
  needs_you.jsonl  what waits on people now (one line per read)
  handoffs.jsonl   hand-offs made or answered since the last read
state.json keeps where it got to (the hub's "now"), so each read brings only what changed.

  AIHUB_URL=https://your-hub.example.com/ai AIHUB_PLUGIN_KEY=apd_... python3 collect.py --out activity --every 60

AIHUB_URL is the address you open the portal at; the program adds /remote/plugin-data. Keep the key like a password: put it in the
environment (or a file only you can read, --key-file), never in a project or a chat. --once reads once and stops."""
import argparse, json, os, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path

KINDS=('agents','board','responses','needs_you','handoffs')

def read(url,key,since,kinds,limit):
 q=urllib.parse.urlencode({'since':repr(since),'limit':str(limit),**({'kinds':','.join(kinds)} if kinds else {})})
 req=urllib.request.Request(url.rstrip('/')+'/remote/plugin-data?'+q,headers={'Authorization':'Bearer '+key,'Accept':'application/json','User-Agent':'aihub-activity-collector/1.0'})
 with urllib.request.urlopen(req,timeout=30) as r: return json.loads(r.read().decode('utf-8'))

def append(path,rows):
 with open(path,'a',encoding='utf-8') as f:
  for row in rows: f.write(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n')

def keep(out,got):
 at=got['now']; n=0
 if 'agents' in got: append(out/'agents.jsonl',[{'at':at,'agents':got['agents']}]); n+=len(got['agents'])
 if 'needs_you' in got: append(out/'needs_you.jsonl',[{'at':at,**got['needs_you']}]); n+=sum(len(v) for v in got['needs_you'].values())
 if got.get('board'): append(out/'board.jsonl',[{'at':at,**x} for x in got['board']]); n+=len(got['board'])
 if 'responses' in got:
  rows=[{'at':at,'of':'task',**x} for x in got['responses']['tasks']]+[{'at':at,'of':'agent',**x} for x in got['responses']['agents']]
  append(out/'responses.jsonl',rows); n+=len(rows)
 if 'handoffs' in got:
  rows=[{'at':at,'of':'project',**x} for x in got['handoffs']['projects']]+[{'at':at,'of':'quick',**x} for x in got['handoffs']['quick']]
  append(out/'handoffs.jsonl',rows); n+=len(rows)
 return n

def main(argv=None):
 a=argparse.ArgumentParser(description='Collect hub activity with a data collector plugin\'s read key.')
 a.add_argument('--url',default=os.environ.get('AIHUB_URL',''),help='the hub, as you open the portal (or AIHUB_URL)')
 a.add_argument('--key-file',help='a file holding the read key (else AIHUB_PLUGIN_KEY)')
 a.add_argument('--out',default='activity',help='the folder for the .jsonl files (default: activity)')
 a.add_argument('--kinds',default='',help='some of '+','.join(KINDS)+' (default: all the plugin may read)')
 a.add_argument('--every',type=int,default=60,help='seconds between reads (at least 10; default 60)')
 a.add_argument('--limit',type=int,default=200,help='rows per list in one read (1 to 500)')
 a.add_argument('--once',action='store_true',help='read once and stop')
 o=a.parse_args(argv)
 key=(Path(o.key_file).read_text(encoding='utf-8').strip() if o.key_file else os.environ.get('AIHUB_PLUGIN_KEY','').strip())
 if not o.url or not key: a.error('give the hub (--url or AIHUB_URL) and the read key (--key-file or AIHUB_PLUGIN_KEY)')
 if not o.url.startswith('https://') and not o.url.startswith('http://localhost') and not o.url.startswith('http://127.0.0.1'): a.error('the hub address starts with https://')
 kinds=[k.strip() for k in o.kinds.split(',') if k.strip()]
 out=Path(o.out); out.mkdir(parents=True,exist_ok=True); state=out/'state.json'
 since=0.0
 if state.exists():
  try: since=float(json.loads(state.read_text(encoding='utf-8')).get('since',0))
  except (ValueError,OSError): since=0.0
 while True:
  try:
   got=read(o.url,key,since,kinds,o.limit)
   n=keep(out,got); since=got['now']; state.write_text(json.dumps({'since':since}),encoding='utf-8')
   print(f"{time.strftime('%H:%M:%S')} {n} rows"+(f" ({got['note']})" if got.get('note') else ''),flush=True)
  except urllib.error.HTTPError as e:
   try: why=json.loads(e.read().decode('utf-8')).get('error','')
   except Exception: why=''
   print(f'The hub answered {e.code}: {why or e.reason}',file=sys.stderr,flush=True)
   if e.code in (400,401): return 1   # a wrong key or argument does not fix itself
  except (urllib.error.URLError,OSError,ValueError) as e:
   print(f'Could not read the hub: {e}',file=sys.stderr,flush=True)
  if o.once: return 0
  time.sleep(max(10,o.every))

if __name__=='__main__': sys.exit(main())
