"""The agents on this computer: completion hooks that report and back up work (`aihub.py hook`), the MCP bridge, and `aihub.py install
codex|claude|opencode`.

Moved out of aihub.py when the client was split (client aihub-1.17.0). Every function takes `hub`, the running aihub
program, and reads its settings and helpers through it (hub.CONFIG, hub.api, ...): those are the live values, so tests can
patch them on aihub. aihub.py keeps a function under each of these names that loads this module and passes itself.
"""
import contextlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
def report_status(hub,root,agent,state,session='',task='',changed_only=False,result=''):
 """Tell the hub what an agent in this enrolled folder is doing: working, asking or stopped, and the task (first 200 characters of the prompt).
 Best effort: one quick try, never prints (Claude adds a UserPromptSubmit hook's output to the conversation), never fails the hook.
 changed_only: only correct an earlier report of this session, and only when the state differs (PostToolUse fires on every tool call).
 result: with stopped, what the agent last did (its final answer, first 4000 characters): hub 1.61.0 shows it on Agents now and the Board, and
 the owner can send a fix back (client aihub-1.27.0; an older hub is sent the report without it)."""
 with contextlib.suppress(Exception):
  session=session if re.fullmatch(r'[\w.:-]{1,128}',session or '') else ''
  seen_path=root/'.aihub'/'agent-status.json'; key=agent+':'+session
  try: seen=hub.load(seen_path)
  except (OSError,ValueError): seen={}
  if changed_only and seen.get(key,state)==state: return   # same state, or a session that never reported a prompt: nothing to correct
  result=str(result or '').strip()[:4000] if state=='stopped' else ''
  turns=hub.client_part('session_excerpt').turns(hub,root,agent,session,state,task)   # aihub-1.96.0: how long the session was, for Worth keeping?
  hub.api_opt('agent_status_report',{**({'result':result} if result else {}),**({'turns':turns} if turns else {})},_retries=False,_timeout=3,agent=agent,state=state,session=session,
   project_id=hub.load(root/'.aihub'/'state.json')['project'],folder=root.name,task=' '.join(str(task).split())[:200])
  seen.pop(key,None); seen[key]=state; hub.save(seen_path,dict(list(seen.items())[-50:]))
def agent_of(hub,payload,default):
 """The agent a hook speaks for: `agent` in the payload (the Agent Kit plugin runs the claude hooks for Codex too), else the hook's own."""
 a=payload.get('agent')
 return a if isinstance(a,str) and re.fullmatch(r'[A-Za-z0-9._-]{1,64}',a) else default
def status_hook(hub,client,root,payload,session):
 if client=='claude-notify':
  kind=payload.get('notification_type') or ('permission_prompt' if 'permission' in str(payload.get('message','')).lower() else '')
  if kind in hub.ASKING: hub.report_status(root,hub.agent_of(payload,'claude'),'asking',session)
  if kind=='idle_prompt': answers_part(hub,'idle',root,hub.agent_of(payload,'claude'),session)   # aihub-1.96.0: a turn that ended with a question (aihubclient/answers.py)
 elif client=='claude-tool':
  hub.undo_keep(root,hub.agent_of(payload,'claude'),'tool')   # aihub-1.98.0: at most once in two minutes
  hub.report_status(root,hub.agent_of(payload,'claude'),'working',session,changed_only=True)   # back to work after an approval
  tool_input=payload.get('tool_input') if isinstance(payload.get('tool_input'),dict) else {}
  answers_part(hub,'went_on',root,session,str(payload.get('tool_name') or ''),tool_input,str(payload.get('tool_use_id') or ''))   # aihub-1.96.0: answered here
  if payload.get('tool_name')=='Skill' and isinstance(tool_input.get('skill'),str) and hub.skills_module(): hub.skills_module().used(hub,tool_input['skill'])   # only skills the hub sync installed
 elif payload.get('state') in ('working','asking','stopped'):
  if payload['state']=='working' and payload.get('prompt'): hub.undo_keep(root,'opencode')   # aihub-1.98.0
  hub.report_status(root,'opencode',payload['state'],session,payload.get('prompt',''),changed_only=not payload.get('prompt'))
def answers_part(hub,name,root,*args):
 """aihub-1.96.0: a function of aihubclient/answers.py, for a computer that sends its agents' questions to the hub. Nothing at all where it never was
 switched on (no .aihub/asks and no "answers" in agent.json), and never in a hook's way."""
 with contextlib.suppress(Exception):
  if not (root/'.aihub'/'asks').is_dir() and not hub.agent_config().get('answers'): return
  getattr(hub.client_part('answers'),name)(hub,root,*args)
def remember_conversation(hub,root,agent,session,cwd='',transcript='',prompt=''):
 """Note this computer's latest conversation of `agent` in the project folder (.aihub/conversations.json, which is never uploaded), so a handoff
 picked up here later carries on in it (modelswitch pickup). Leaves out unattended runs (AIHUB_UNATTENDED is set for them), ids an agent
 could not reopen and conversations the portal's Start fresh forgot (aihub-1.31.0), writes at most once a minute for the same conversation
 and never fails the hook. prompt: the turn's prompt, whose first line titles a new conversation (aihubclient/conversations.py); when the
 conversation changes, the hub hears of it at once (one quick try)."""
 if os.environ.get('AIHUB_UNATTENDED') or not re.fullmatch(r'[\w.:-]{1,128}',session or '') or session.startswith('handoff-'): return
 with contextlib.suppress(Exception):
  if hub.conversation_dropped(root,session): return
  path=root/'.aihub'/'conversations.json'
  try: known=hub.load(path)
  except (OSError,ValueError): known={}
  known=known if isinstance(known,dict) else {}
  old=known.get(agent) if isinstance(known.get(agent),dict) else {}
  same=old.get('session')==session
  title=str(old.get('title') or '') if same else ''
  if not title:
   with contextlib.suppress(Exception): title=hub.conversation_title(prompt)
  if same and time.time()-float(old.get('at') or 0)<60 and title==str(old.get('title') or ''): return
  where=Path(cwd).resolve() if cwd else root
  known[agent]={'session':session,'at':time.time(),'cwd':str(where),'transcript':str(transcript or ''),'title':title}
  hub.save(path,known)
  if not same:
   with contextlib.suppress(Exception): hub.report_conversations(quick=True)
def hook(hub,client,payload):
 if client in ('claude-ask','opencode-ask'):   # aihub-1.96.0: a question that may be answered on the hub: this waits (aihubclient/answers.py)
  part=hub.client_part('answers'); (part.claude if client=='claude-ask' else part.opencode)(hub,payload); return
 try: root=hub.root_at(payload.get('cwd') or payload.get('directory'))
 except RuntimeError: return
 hub.remember_folder(root)
 session=str(payload.get('session_id') or payload.get('thread-id') or payload.get('session') or '')
 if client!='claude-tool':
  first=payload.get('prompt') if isinstance(payload.get('prompt'),str) else '\n'.join(m for m in payload.get('input-messages') or [] if isinstance(m,str)) if isinstance(payload.get('input-messages'),list) else ''
  hub.remember_conversation(root,hub.agent_of(payload,client.split('-')[0]),session,payload.get('cwd') or payload.get('directory') or '',payload.get('transcript_path') or '',first)
 if client in hub.STATUS_HOOKS: hub.status_hook(client,root,payload,session); return
 if client=='claude-prompt':
  hub.undo_keep(root,hub.agent_of(payload,'claude'))   # aihub-1.98.0: before anything else, the agent has not begun
  prompt=payload.get('prompt','')
  hub.save(root/'.aihub'/'prompt.json',{'prompt':prompt})
  answers_part(hub,'went_on',root,session)   # aihub-1.96.0
  # Claude Code also sends its own notices (<task-notification>, <system-reminder>, ...) as prompts: still working, but keep the last real task.
  hub.report_status(root,hub.agent_of(payload,'claude'),'working',session,'' if re.match(r'\s*<[a-z][\w-]*>',prompt) else prompt); return
 prompt=payload.get('prompt','')
 if client=='codex':
  prompt='\n'.join(payload.get('input-messages',[])); summary=payload.get('last-assistant-message','')
 else:
  summary=payload.get('last_assistant_message','')
  if not prompt and (root/'.aihub'/'prompt.json').exists(): prompt=hub.load(root/'.aihub'/'prompt.json').get('prompt','')
 hub.report_status(root,hub.agent_of(payload,client),'stopped',session,prompt if client=='codex' else '',changed_only=client=='opencode',result=summary)   # before the push: a slow push must not hide it
 if client=='claude': answers_part(hub,'went_on',root,session); answers_part(hub,'turn_ended',root,hub.agent_of(payload,client),session,summary,str(payload.get('cwd') or ''))   # aihub-1.96.0
 if client in ('claude','codex'): hub.report_tokens(root,client,payload,session)   # tokens this turn used (client aihub-1.24.0); never fails the hook
 if not summary: summary='Agent finished; inspect project files for changes.'
 next_steps=''
 context=root/'AI_CONTEXT.md'
 with contextlib.suppress(OSError):   # aihub-1.90.0: one unreadable note does not stop the save
  if context.exists() and not context.is_symlink(): next_steps=context.read_text(encoding='utf-8',errors='replace')[:100000]
 # push_merging (client aihub-1.25.0): when someone else saved during the turn, their work is merged into this folder and the turn still saves.
 # aihub-1.90.0: a save that fails is said on Agents now, kept in .aihub/save-problem.json and tried again by the receiver (save_problems.py).
 agent=hub.agent_of(payload,client)
 try: hub.client_part('save_problems').save_turn(hub,root,client,agent,session,(summary[:200000],prompt[:200000],next_steps,payload.get('model') or agent,str(payload.get('turn-id') or payload.get('event_id') or '')))
 finally:
  if client=='codex': hub.undo_keep(root,agent,'turn')   # aihub-1.98.0: Codex without the kit has no hook before a turn: the end of one is the start of the next
def bridge_task_id(hub,env=None,cwd=None):
 """The board or quick task this bridge serves, or ''. The client sets AIHUB_TASK_ID on every task run (aihub-1.53.1); an agent that hands
 MCP servers only some of its environment (Codex) still starts them in the task's folder, <config>/tasks/<id>."""
 env=os.environ if env is None else env
 tid=env.get('AIHUB_TASK_ID','')
 if not tid:
  try:
   here=Path(cwd or os.getcwd()).resolve()
   if here.parent==hub.CONFIG.with_name('tasks').resolve(): tid=here.name
  except (OSError,ValueError):
   return ''
 return tid if re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,127}',tid or '') and '..' not in tid else ''
def tag_task_save(hub,message,task_id):
 """aihub-1.53.1: tag a save that a task's worker makes itself as worker-<task>/<n>, so the hub refuses it once the task's time limit or
 lease is gone, the same as the client's own save. Only patch_files and checkpoint save with an event_id. A retry of one save keeps its tag (n comes from the agent's own event_id when it gave one)."""
 if not task_id or not isinstance(message,dict) or message.get('method')!='tools/call': return message
 params=message.get('params')
 if not isinstance(params,dict) or params.get('name') not in ('patch_files','checkpoint'): return message
 args=params.get('arguments') if isinstance(params.get('arguments'),dict) else {}
 own=str(args.get('event_id') or '')
 if own.startswith('worker-'+task_id+'/'): return message
 import hashlib, secrets
 n=hashlib.sha256(own.encode()).hexdigest()[:16] if own else secrets.token_hex(8)
 return dict(message,params=dict(params,arguments=dict(args,event_id=f'worker-{task_id}/{n}')))
def mcp_wants_signature(hub,message):
 """hub 1.128.0: whether an MCP message is a tools/call of a save tool (checkpoint, patch_files, restore_revision), which the bridge signs."""
 return (isinstance(message,dict) and message.get('method')=='tools/call' and isinstance(message.get('params'),dict)
         and message['params'].get('name') in ('checkpoint','patch_files','restore_revision'))
def relay_answer(hub,raw,ctype):
 """Print the hub's answer to the agent, one JSON-RPC message a line: each data event of a text/event-stream answer, or the JSON body.
 (Part of mcp_bridge until client aihub-1.57.0.)"""
 if not ('text/event-stream' in ctype or raw.lstrip().startswith((b'event:',b'data:',b':'))):
  print(json.dumps(json.loads(raw)),flush=True); return
 data_lines=[]
 for sse_line in raw.decode('utf-8',errors='replace').splitlines()+['']:
  if sse_line.startswith('data:'): data_lines.append(sse_line[5:].lstrip(' ')); continue
  if sse_line.strip() or not data_lines: continue
  payload='\n'.join(data_lines); data_lines=[]
  if payload.strip(): print(json.dumps(json.loads(payload)),flush=True)
def mcp_bridge(hub):
 protocol='2025-11-25'
 task=bridge_task_id(hub)
 for line in sys.stdin:
  message=None
  if not line.strip(): continue
  try:
   message=json.loads(line)
   if message.get('method')=='initialize': protocol=message.get('params',{}).get('protocolVersion',protocol)
   message=tag_task_save(hub,message,task)
   cfg=hub.load(hub.CONFIG)  # re-read each request: a re-paired key or new URL applies without restarting the bridge
   body=json.dumps(message).encode(); signed={}
   if mcp_wants_signature(hub,message):   # hub 1.128.0: a save tool's call is signed by this agent's own key (aihubclient/signing.py)
    try: signed=hub.client_part('signing').signature_header(hub,body)
    except Exception: signed={}
   req=urllib.request.Request(cfg['url'].rstrip('/')+'/mcp',data=body,headers={'Content-Type':'application/json','Accept':'application/json, text/event-stream','MCP-Protocol-Version':protocol,**hub.auth_headers(cfg),**signed})
   with urllib.request.urlopen(req,timeout=300) as r:
    raw=r.read()
    if raw: relay_answer(hub,raw,(r.headers.get('Content-Type','') if getattr(r,'headers',None) else '').lower())
  except Exception as e:
   why=str(e)
   if isinstance(e,urllib.error.HTTPError) and e.code==421: why=hub.client_part('cli').mcp_refused(cfg['url'],421)   # the hub refuses the address this computer uses: say so and what to do
   print('AI Workspace MCP: '+why,file=sys.stderr)
   if isinstance(message,dict) and 'id' in message:
    print(json.dumps({'jsonrpc':'2.0','id':message['id'],'error':{'code':-32603,'message':why}}),flush=True)
def own_codex_notify(hub,notify):
 """aihub-1.57.0: whether Codex's notify is this client's own hook from an earlier install (another aihub.py path or Python), which an
 install may replace; anything else is someone else's command and is left alone."""
 return (isinstance(notify,list) and len(notify)>=4 and all(isinstance(x,str) for x in notify) and notify[-2:]==['hook','codex']
         and Path(notify[-3]).name=='aihub.py')
def codex_notify_set(hub,raw,command):
 """config.toml with its top-level notify set to command: an earlier one of ours is taken out, the new line goes first (before any table)."""
 import re, tomllib
 line=re.compile(r'^notify[ \t]*=[ \t]*\[[^\]]*\][ \t]*(?:#[^\n]*)?\n?',re.M)
 head=raw.split('\n[',1)[0] if not raw.startswith('[') else ''
 found=line.search(head)
 rest=raw[:found.start()]+raw[found.end():] if found else raw
 text='notify = '+json.dumps(command)+'\n'+rest
 if tomllib.loads(text).get('notify')!=command: raise RuntimeError('Could not update the notify line in '+str(Path.home()/'.codex'/'config.toml')+'; set it by hand to '+json.dumps(command))
 return text
def codex_mcp_add(hub,argv):
 """aihub-1.57.0: add the ai-workspace MCP server to Codex, replacing one an earlier install added (so `--agent codex` takes effect)."""
 add=['codex','mcp','add','ai-workspace','--',*argv]
 r=subprocess.run(add,capture_output=True,text=True)
 if r.returncode==0: return
 subprocess.run(['codex','mcp','remove','ai-workspace'],capture_output=True,text=True)
 r=subprocess.run(add,capture_output=True,text=True)
 if r.returncode: raise RuntimeError('codex mcp add failed: '+(r.stderr or r.stdout).strip())
def hook_command(hub,mode):
 """The command line of a hook, for an agent's settings."""
 import shlex
 parts=[sys.executable,str(Path(hub.__file__).resolve()),'hook',mode]
 return ' '.join('"'+p.replace('\\','/').replace('"','\\"')+'"' for p in parts) if os.name=='nt' else shlex.join(parts)
def opencode_plugin_put(hub,asks=None):
 """Write the plugin OpenCode loads. asks (aihub-1.96.0): whether it sends OpenCode's questions to the hub; None keeps what agent.json says. Where the
 plugin installed here knows of that already, only its line is changed; else the hub's plugin is fetched, as install does."""
 import shutil
 plugin=Path.home()/'.config'/'opencode'/'plugins'/'ai-workspace.js'; line_of=re.compile(r'^const ASK_HUB = .*;$',re.M)
 line='const ASK_HUB = '+('true' if (asks if asks is not None else 'opencode' in hub.client_part('answers').settings(hub)['for']) else 'false')+';'
 old=plugin.read_text(encoding='utf-8') if plugin.exists() else ''
 if asks is not None and line_of.search(old): source=line_of.sub(line,old)
 elif asks is False: return   # an older plugin sends none
 else:
  with urllib.request.urlopen(urllib.request.Request(hub.load(hub.CONFIG)['url'].rstrip('/')+'/remote/client-plugin',headers=hub.auth_headers(hub.load(hub.CONFIG))),timeout=30) as r: source=r.read().decode()
  source=source.replace("process.env.AIHUB_CLIENT",json.dumps(str(Path(hub.__file__).resolve()))).replace("process.env.AIHUB_PYTHON || 'python3'",json.dumps(sys.executable))
  if asks and not line_of.search(source): raise RuntimeError('This hub is older than answers from the hub for OpenCode: update it first')
  source=line_of.sub(line,source)
 if source==old: return
 if old: shutil.copy2(plugin,plugin.with_name(plugin.name+'.aihub-backup-'+str(time.time_ns())))
 plugin.parent.mkdir(parents=True,exist_ok=True); plugin.write_text(source,encoding='utf-8')
def install(hub,which):
 import shutil, shlex
 script=str(Path(hub.__file__).resolve()); python=sys.executable
 def backup(path):
  if path.exists(): shutil.copy2(path,path.with_name(path.name+'.aihub-backup-'+str(time.time_ns())))
 def quoted_command(parts):
  # Claude's command hooks run in a shell; forward slashes work on Windows too.
  if os.name=='nt': return ' '.join('"'+p.replace('\\','/').replace('"','\\"')+'"' for p in parts)
  return shlex.join(parts)
 if which=='claude':
  path=Path.home()/'.claude'/'settings.json'; cfg=hub.load(path) if path.exists() else {}; backup(path)
  # Prompt and Stop also push (long timeout); Notification (asking) and PostToolUse (working again after an approval) only report status.
  for event,mode,timeout in [('UserPromptSubmit','claude-prompt',hub.HOOK_TIMEOUT),('Stop','claude',hub.HOOK_TIMEOUT),('Notification','claude-notify',30),('PostToolUse','claude-tool',30)]:
   command=quoted_command([python,script,'hook',mode]); entries=cfg.setdefault('hooks',{}).setdefault(event,[])
   if not any(command==h.get('command') for entry in entries for h in entry.get('hooks',[])):
    entries.append({'hooks':[{'type':'command','command':command,'timeout':timeout}]})
  hub.save(path,cfg)
  r=subprocess.run(['claude','mcp','add','--transport','stdio','--scope','user','ai-workspace','--',python,script,'mcp','--agent','claude'],capture_output=True,text=True)   # aihub-1.56.0: --agent: Claude's own hub key
  if r.returncode and 'already exists' not in (r.stdout+r.stderr): raise RuntimeError('claude mcp add failed: '+(r.stderr or r.stdout).strip())  # re-running install is safe
 elif which=='codex':
  path=Path.home()/'.codex'/'config.toml'; raw=path.read_text() if path.exists() else ''
  import tomllib
  cfg=tomllib.loads(raw)
  command=[python,script,'hook','codex']
  if cfg.get('notify') and cfg['notify']!=command and not own_codex_notify(hub,cfg['notify']): raise RuntimeError('Existing Codex notify command found; preserve it and chain the AI Workspace hook manually. No changes made.')
  backup(path)
  if cfg.get('notify')!=command:
   path.parent.mkdir(parents=True,exist_ok=True); path.write_text(codex_notify_set(hub,raw,command),encoding='utf-8')
  codex_mcp_add(hub,[python,script,'mcp','--agent','codex'])
 elif which=='opencode':
  path=Path.home()/'.config'/'opencode'/'opencode.json'
  if path.with_suffix('.jsonc').exists() and not path.exists():
   # JSONC may hold comments; never create a second config or rewrite it. The plugin below does not need the MCP entry.
   print('Found opencode.jsonc: not editing it. To add the MCP tools, add under "mcp": "ai-workspace": {"type":"local","command":'+json.dumps([python,script,'mcp','--agent','opencode'])+',"enabled":true}')
  else:
   cfg=hub.load(path) if path.exists() else {}; backup(path)
   cfg.setdefault('mcp',{})['ai-workspace']={'type':'local','command':[python,script,'mcp','--agent','opencode'],'enabled':True}; hub.save(path,cfg)
  opencode_plugin_put(hub)
 elif which=='agy':
  r=subprocess.run(['agy','mcp','add','ai-workspace','--',python,script,'mcp','--agent','agy'],capture_output=True,text=True)
  if r.returncode: raise RuntimeError('agy mcp add failed: '+(r.stderr or r.stdout).strip())
 print('Installed integration for',which,'— restart the app. Only enrolled projects will sync.')
 try: hub.enroll(which)  # record on the hub that this agent runs on this computer through this client
 except Exception as e: hub.log('Not enrolled on the hub yet ('+str(e)+'); run: aihub.py enroll --agent '+which)
