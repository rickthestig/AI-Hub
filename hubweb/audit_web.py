"""What the audit trail records (hub 1.40.0; the store is hubstore/audit_trail.py) and how each way into the hub feeds it.

The Guard (server.py) gives every request a Call: the network address it came from (X-Real-IP from the proxy in front, else the connection),
and after sign-in the key behind it ('web' for the portal). Then:
  /api/rpc        server._rpc_call reports each operation with done(): changes always, refusals always, reads by keys when reads are on
  /mcp            every tool is wrapped at registration (wrap_tools) and reports the same way, with the tool's own name
  sign-in pages   hubweb/oauth_web.py, setup_web.py and device_signin_web.py name what happened with note() and refuse()
  the Guard       a key it turns away (unknown, expired, paused, another computer's, another person's on a one-person hub), a request a
                  key may not make (refusal()), and any other 401 or 403 answered to a caller who presented a key
What is left out: routine check-ins (a computer or agent asking for work, reporting it is alive, syncing skills), reads from the portal, file
transfers (/api/blob: the save that uses them is recorded), and calls with no key at all (anyone on the internet can make those). Refused calls
from one address are capped at REFUSED_PER_MINUTE a minute; the rest are counted into one entry. A read repeated by the same key within
READ_REPEAT seconds is recorded once.

Never stored: keys, passwords, codes, file contents, memory text, prompts, replies, notes or webhook addresses. Arguments are reduced to a few
plain values (project, names, revision, counts and file names) by summary(). Recording never stops a request: a failure is counted and shown on
the portal's Audit trail panel.

Secret checks (hub 1.41.0, hubstore/secret_checks.py): an operation the checks warned about or refused gets one more entry, op secret_found
(outcome ok when warned, refused when refused), naming the area, how many, their kinds and where (file or field, and line), never a value.

Refusals and failures (hub 1.83.0): every refused or failed entry names why in detail.reason (store.audit_trail_reason: permission, guardrail,
locked, secret, stale_base, removal_guard, legal_hold, git_link, quota and so on; invalid or error when it failed) and keeps the hub's message
in detail.why (up to 500 characters, secrets removed). A failed read or check-in by a key is recorded too, once per READ_REPEAT seconds for
the same key, operation and target, so a client stuck in a loop cannot fill the trail. Background failures (deploys, handoffs, the board,
Git links, routines, backups) are recorded by the store itself (store.audit_trail_problem)."""
import inspect, threading, time

import anyio
from mcp.server.fastmcp import Context

import store
from hubstore.access import READ_OPS
from hubweb import plugin_ops
from hubweb.operations import UNAUDITED

# Polling and housekeeping by computers' clients and agents: recorded only when refused.
CHECKINS=frozenset({'client_signatures','device_register','agent_status_report','usage_report','tasks_claim','handoffs_pending','alerts_pending','prompt_handoffs_poll',
 'offsite_pending','skill_sync','client_files','client_latest','hub_status','blobs_missing','blob_parts','blob_signature','app_key_refreshed',
 'usage_tokens_report','report_usage','prompt_handoff_live','worker_stack_files','setup_found_report','deploy_found_report','cloud_agents_report','cloud_report','wake_report','wake_target',
 'undo_report','undo_request',   # 1.266.0 (hubstore/local_undo.py)
 'unsaved_report','unsaved_request',   # 1.277.0 (hubstore/unsaved.py)
 'app_errors_want','app_errors_report',   # 1.278.0 (hubstore/app_errors.py)
 'break_in_take','break_in_step','break_in_done',   # 1.325.0 (hubstore/break_in.py)
 'app_test_begin','app_test_step','app_test_fault','app_test_end',   # 1.322.0 (hubstore/app_tester.py)
 'tool_list_get','tool_list_report',   # 1.279.0 (hubstore/tool_list.py)
 'thinking_report',   # 1.268.0
 'agent_ask_open','agent_ask_look','agent_ask_close'})   # agent_ask_*: 1.251.0, a computer waiting for an answer; the answer itself is recorded
# In READ_OPS because a read-only key may do them, but they change something: recorded as changes.
_ACTS=frozenset({'device_enroll','tasks_report','handoff_claim','handoff_report','prompt_handoff_claim','prompt_handoff_report','prompt_handoff_reply',
 'skill_follow','skill_unfollow','skill_used','offsite_received','offsite_held','key_rotate_own','me_preview_open','me_preview_close'})   # key_rotate_own: hub 1.51.0, a computer replacing its own key
READS=frozenset((set(READ_OPS)-_ACTS-CHECKINS)|(set(UNAUDITED)-{'hub_mode_set'})|{'handoffs_waiting','handoffs_sent','handoff_result','skill_get',
 'skill_read_file','skill_search','prompt_handoff_get','prompt_handoffs_sent','audit_trail_list','audit_trail_settings','audit_trail_verify','audit_trail_problems','memory_stale'})
SIGN_IN=frozenset({'sign_in','sign_in_denied','portal_sign_out','app_register','app_connected','computer_key_asked','computer_key_issued','key_check','break_glass','chat_signature','admin_api_key','tracker_signature'})   # break_glass: hub 1.45.0; chat_signature: 1.59.0; admin_api_key: 1.65.0; tracker_signature: 1.66.0
REFUSED_PER_MINUTE=30
READ_REPEAT=600
# Argument names whose values are never kept (any name containing one of these words), and the arguments that become their own columns.
SECRET_WORDS=('password','secret','token','code','otp','body','content','prompt','reply','note','text','changelog','subscription','url','header',
 'signature','base64','credential','info','question','answer','fingerprint','webhook','auth','_session_fresh',
 'message','detail','result','signing_key','words')   # 1.61.0: board task details, fix messages and agents' results (hubstore/board.py, agent_status.py)
ASK_OPS=('agent_ask_answer','agent_ask_allow','me_agent_ask_answer','me_agent_ask_allow')   # 1.251.0
LINK_OPS=('approval_link_allow','approval_link_dismiss','me_approval_link_decide')   # 1.72.0 (hubstore/allow_links.py)
OWN_COLUMNS=('project_id','session','agent','device','created_by','by','author','model','event_id','next_steps')
FAILED=[0]   # entries that could not be written since the hub started

def kind_of(op,args=None):
 """'checkin', 'read', 'sign-in' or 'change'. A dry run changes nothing, so it is a read."""
 if op in CHECKINS: return 'checkin'
 if plugin_ops.changes(op,args): return 'change'   # 1.310.0: what a plugin's screen changed for its viewer; its other calls are reads
 if op in SIGN_IN: return 'sign-in'
 if op in READS or (isinstance(args,dict) and args.get('dry_run') is True): return 'read'
 return 'change'

class Call:
 """One request as the audit trail sees it. The Guard makes it; handlers add what happened; nothing here is read from the caller's body."""
 __slots__=('address','key','status','handled','op','target','project','kind','outcome','detail','key_label','throttle','agent','sig','body')
 def __init__(self,scope):
  headers=dict(scope.get('headers') or [])
  real=headers.get(b'x-real-ip',b'').decode('ascii','replace').strip()
  forwarded=headers.get(b'cf-connecting-ip',b'').decode('ascii','replace').strip()
  client=scope.get('client')
  peer=client[0] if client else ''
  resolved=store.key_request_ip(peer,real,forwarded)
  self.address=(resolved or peer or '')[:80]
  self.key=''; self.status=0; self.handled=False
  self.op=''; self.target=''; self.project=''; self.kind='change'; self.outcome=''; self.detail={}; self.key_label=''; self.throttle=False; self.agent=''   # 1.115.0: the agent an agent key names (server.py)
  self.sig=''; self.body=None   # 1.128.0: a signed request's X-AIHub-Signature and the SHA-256 of its body as received (server.py, hubstore/provenance.py)
def of(scope): return scope.get('aihub_call') if isinstance(scope,dict) else None
def note(request,op,target='',kind=None,key=None,**detail):
 """A handler says what this request did (a sign-in page, a download). The Guard records it when the answer goes out, as refused for a 401,
 403 or 429 and failed for another error, unless refuse() said so first."""
 call=of(getattr(request,'scope',request))
 if not call: return
 call.op=op; call.target=str(target)[:200]; call.kind=kind or kind_of(op)
 if key is not None: call.key=key
 call.detail.update({k:v for k,v in detail.items() if v not in (None,'')})
def refuse(request,why,reason='sign_in'):
 call=of(getattr(request,'scope',request))
 if call: call.outcome='refused'; call.detail['why']=store.audit_trail_why(why); call.detail['reason']=reason
def fail(request,why,reason='error'):
 call=of(getattr(request,'scope',request))
 if call: call.outcome='failed'; call.detail['why']=store.audit_trail_why(why); call.detail['reason']=reason
STATUS_REASONS={401:'sign_in',403:'permission',429:'rate_limited'}
def _status_reason(status,outcome): return STATUS_REASONS.get(status,'permission') if outcome=='refused' else 'error'

# ---- what an operation's arguments and result become -----------------------------------------------------------------------------------
def _plain(v):
 if isinstance(v,bool) or isinstance(v,(int,float)): return v
 if isinstance(v,str): return v if len(v)<=120 else v[:119]+'…'
 return None
def _paths(v):
 """File names from a files dict, a deleted list, patch edits or lock and scratchpad paths: the first ten and how many."""
 names=[]
 if isinstance(v,dict): names=[k for k in v if isinstance(k,str)]
 elif isinstance(v,list):
  for x in v:
   if isinstance(x,str): names.append(x)
   elif isinstance(x,dict) and isinstance(x.get('path'),str): names.append(x['path'])
 names=[n[:200] for n in names]
 return dict(count=len(names),first=names[:10]) if names else None
PATH_ARGS=('files','deleted','edits','paths')
PROGRESS_OPS=frozenset({'progress_make','progress_set','progress_note','progress_preview'})
class _Names(dict): """File names already taken from an argument by prepare()."""
def prepare(args):
 """The arguments as the trail needs them, taken before the operation runs: a save empties its files dict as it stores each file (to free the
 memory), so the file names and counts are read first. The large values themselves are not copied."""
 if not isinstance(args,dict): return {}
 out=dict(args)
 for k in PATH_ARGS:
  if k in out: out[k]=_Names(_paths(out[k]) or {})
 if isinstance(out.get('hashes'),(dict,list)): out['hashes']=len(out['hashes'])
 return out
def summary(op,args,result=None):
 """(target, project, session, agent, detail) for an operation: plain values only, never secrets or contents."""
 args=args if isinstance(args,dict) else {}
 detail={}
 for k,v in args.items():
  if not isinstance(k,str) or k in OWN_COLUMNS: continue
  if op in PROGRESS_OPS and k not in ('id','expires_days','on','names_ok'):   # 1.260.0: how long a note is and how many steps, never a word that people outside read
   if k in ('words','steps') and isinstance(v,(str,list)): detail['length' if k=='words' else k]=len(v)
   continue
  low=k.lower()
  if k in PATH_ARGS:
   p=dict(v) if isinstance(v,_Names) else _paths(v)
   if p: detail[k]=p
   continue
  if k=='hashes' and isinstance(v,(dict,list,int)) and not isinstance(v,bool): detail['hashes']=v if isinstance(v,int) else len(v); continue
  if any(w in low for w in SECRET_WORDS) or (op=='first_plan_make' and k=='goal') or (op=='suggest_keep' and k in ('name','why')) or (op=='plugin_data_save' and k=='title'): continue   # 1.253.0: a suggestion is its person's alone until they keep it
  if isinstance(v,list) and all(_plain(x) is not None for x in v) and v: detail[k]=[_plain(x) for x in v[:5]]+([f'and {len(v)-5} more'] if len(v)>5 else []); continue
  pv=_plain(v)
  if pv is not None and pv!='': detail[k]=pv
 if isinstance(result,dict):
  for k in ('revision','id','version','duplicate','merged','state','status','held','changed','decision','asked_by','revoked','cancelled','lost','restored','undo','was'):   # decision, asked_by: the approvals inbox (1.43.0); revoked, cancelled, lost: offboarding and groups (1.46.0)
   v=_plain(result.get(k))
   if v is None or v=='' or (isinstance(v,str) and len(v)>(120 if k=='was' else 80)): continue   # was: a renamed project's old name, whole (1.218.0)
   detail[('result_'+k) if k in detail else k]=v
 elif isinstance(result,list): detail['results']=len(result)
 target=next((str(args[k]) for k in ('project_id','id','name','device_id','to','path','handoff_id','task_id','user','kind') if isinstance(args.get(k),(str,int)) and not isinstance(args.get(k),bool) and str(args.get(k))),'')
 if not target and isinstance(result,dict) and isinstance(result.get('id'),str): target=result['id']
 project=args.get('project_id') if isinstance(args.get('project_id'),str) else ''
 if not project and op in ('approval_approve','approval_decline') and isinstance(result,dict) and isinstance(result.get('project'),str): project=result['project']   # the item's project
 if op in LINK_OPS and isinstance(result,dict):   # 1.72.0: an alert's Allow link names its item and project in the result, never in what was sent
  if isinstance(result.get('id'),str): target=result['id']
  if isinstance(result.get('project'),str): project=result['project']
 session=args.get('session') if isinstance(args.get('session'),str) else ''
 agent=args.get('agent') if isinstance(args.get('agent'),str) else ''
 if op in ASK_OPS and isinstance(result,dict):   # 1.251.0: whose agent was answered, on which computer (hubstore/agent_asks.py)
  project,session,agent=(str(result.get(k) or '') for k in ('project','session','agent')); detail['on']=str(result.get('computer') or '')[:120]; detail.pop('fp',None)
 return target[:200],project,session,agent,detail

# ---- caps: refused calls per address, and repeated reads ---------------------------------------------------------------------------------
_LOCK=threading.Lock()
_REFUSED={}   # address -> [minute window start, recorded in it, left out of it]
_SEEN={}      # (key, op, target) -> when a read was last recorded
_READS=[0.0,False]   # [until, reads on]
def _allow_refused(address,now=None):
 now=time.time() if now is None else now
 with _LOCK:
  w=_REFUSED.get(address)
  if not w or now-w[0]>=60:
   if w and w[2]: _PENDING.append((address,w[2],w[0]))
   w=_REFUSED[address]=[now,0,0]
  if w[1]<REFUSED_PER_MINUTE: w[1]+=1; return True
  w[2]+=1; return False
_PENDING=[]
def flush_left_out(now=None):
 """Record one entry for each address whose refused calls passed the cap in a minute that has ended. The background audit thread calls this."""
 now=time.time() if now is None else now
 with _LOCK:
  for address,w in list(_REFUSED.items()):
   if now-w[0]>=60:
    if w[2]: _PENDING.append((address,w[2],w[0]))
    del _REFUSED[address]
  pending=_PENDING[:]; _PENDING.clear()
 for address,count,start in pending:
  _write(dict(op='refused_calls_left_out',outcome='refused',kind='change',address=address,via='hub',detail=dict(count=count,minute_from=round(start),reason='many_refused',
   why=f'{count} more refused calls from this address in one minute, past the {REFUSED_PER_MINUTE} recorded one by one'),key_label='Many refused calls'))
def _repeat(key,op,target,now=None):
 now=time.time() if now is None else now
 with _LOCK:
  k=(key,op,target); last=_SEEN.get(k)
  if last and now-last<READ_REPEAT: return True
  if len(_SEEN)>20000: _SEEN.clear()
  _SEEN[k]=now; return False
def _reads_on():
 now=time.time()
 if now<_READS[0]: return _READS[1]
 on=store.audit_trail_reads_on(); _READS[0]=now+5; _READS[1]=on
 return on
def forget():
 """Drop the caps and the cached reads setting (after the owner changes the settings, and in tests)."""
 with _LOCK: _REFUSED.clear(); _SEEN.clear(); _PENDING.clear()
 _READS[0]=0.0
def _write(fields):
 try: store.audit_trail_record(**fields); return True
 except Exception: FAILED[0]+=1; return False

def _refusal(error):
 """Whether an operation's exception is a refusal (a rule, a lock, a check or a person stopped it) rather than a failure."""
 return store.audit_trail_reason(error)[0]=='refused'
def _found(result,error):
 """(findings, refused) when the secret checks (hubstore/secret_checks.py) warned about or refused this operation, else ([], False). A finding
 is a kind, a place (file or field) and a line: never a value."""
 if error is not None:
  d=getattr(error,'details',None)
  return (d.get('secrets') or [],True) if isinstance(d,dict) and isinstance(d.get('secrets'),list) else ([],False)
 if isinstance(result,dict) and isinstance(result.get('secrets'),list): return [f for f in result['secrets'] if isinstance(f,dict)],False
 return [],False
def _secret_entry(call,op,found,refused,error,target,project,session,agent,via):
 """One more entry, op secret_found, for possible secrets the checks warned about (ok) or refused: where they were and of what kind, so the
 owner can filter the trail for them. Then the owner's opt-in 'secrets' alert."""
 total=(getattr(error,'details',None) or {}).get('count') if error is not None else None
 areas=sorted({str(f.get('area','')) for f in found if f.get('area')})
 places=[str(f.get('path') or f.get('field') or '')[:120]+(f":{f['line']}" if isinstance(f.get('line'),int) else '') for f in found[:10]]
 detail=dict(during=op,area=areas[0] if len(areas)==1 else areas,count=total if isinstance(total,int) else len(found),
  kinds=sorted({str(f.get('kind',''))[:40] for f in found})[:5],places=places)
 if any(f.get('redacted') for f in found): detail['redacted']=True
 _write(dict(op='secret_found',outcome='refused' if refused else 'ok',kind='change',key=call.key,target=target,project=project,session=session,
  agent=agent,address=call.address,via=via,detail=detail))
 store.alert_secret_found(project,detail['count'],refused,call.key)
def done(call,op,args,result=None,error=None,via='rpc'):
 """Record one operation that ran through /api/rpc or /mcp, if it is one the trail keeps. Blocking (SQLite): call it from a thread."""
 if call is None: return
 call.handled=True
 try:
  kind=kind_of(op,args)
  outcome,reason=('ok','') if error is None else store.audit_trail_reason(error)
  if kind=='checkin' and outcome=='ok': return
  target,project,session,agent,detail=summary(op,*plugin_ops.said(op,args,result))
  if call.agent:   # 1.115.0: the agent's own key says which agent this is; what the call said is kept beside it when it differs
   if agent and agent!=call.agent: detail['agent_said']=agent[:60]
   agent=call.agent
  if kind=='read' and outcome=='ok':
   if call.key=='web' or not call.key or not _reads_on() or _repeat(call.key,op,target): return
  if outcome=='failed' and kind in ('read','checkin'):   # 1.83.0: a key's failed read or check-in, once per READ_REPEAT seconds
   if call.key=='web' or not call.key or _repeat(call.key,op,'failed:'+target): return
  if outcome=='refused' and not _allow_refused(call.address): return
  if error is not None:
   detail['reason']=reason; detail['why']=store.audit_trail_why(error)
   if outcome=='failed' and reason=='error': detail['error_type']=type(error).__name__[:60]
  if getattr(error,'guardrail',None): detail['guardrail']=error.guardrail   # 1.42.0: which guardrail refused it (stop, action, rate, paused)
  _write(dict(op=op,outcome=outcome,kind='read' if kind=='read' else 'change',key=call.key,target=target,project=project,session=session,agent=agent,
   address=call.address,via=via,detail=detail,key_label=call.key_label))   # key_label: a break-glass session (hub 1.45.0), else the key's own
  found,refused=_found(result,error)
  if found: _secret_entry(call,op,found,refused,error,target,project,session,agent,via)
 except Exception: FAILED[0]+=1

def key_refused(call,token,status,message,path):
 """The Guard turned a presented key away (unknown, expired, paused, another computer's, another person's on a one-person hub)."""
 if call is None: return
 call.handled=True
 if not _allow_refused(call.address): return
 try: key=store.audit_trail_key_of(token)
 except Exception: key=''
 _write(dict(op='key_check',outcome='refused',kind='sign-in',key=key,key_label='' if key else 'Unknown or expired key',target=path[:200],
  address=call.address,via='http',detail=dict(why=store.audit_trail_why(message),status=status,reason='guardrail' if _guardrail_of(message) else 'key',**_guardrail_of(message))))
def _guardrail_of(message):
 """A key turned away by the guardrails (hubstore/guardrails.key_turned_away): which one, for the trail's filters."""
 text=str(message)
 if not text.startswith('Guardrail:'): return {}
 return {'guardrail':'paused' if 'this key is paused' in text else 'stop'}
def request_refused(call,path,why,status=403):
 """A request this caller may not make (the Guard's refusal(), or a handler's 401 or 403)."""
 if call is None or call.handled: return
 call.handled=True
 if not _allow_refused(call.address): return
 _write(dict(op='request_refused',outcome='refused',kind='change',key=call.key,target=path[:200],address=call.address,via='http',detail=dict(why=store.audit_trail_why(why),status=status,reason=_status_reason(status,'refused'))))
def finish(call,path):
 """After the answer went out: record what a handler noted, or a 401 or 403 nobody else recorded for a caller who presented a key."""
 if call is None or call.handled: return
 try:
  if call.op:
   status=call.status
   outcome=call.outcome or ('ok' if status<400 else 'refused' if status in (401,403,429) else 'failed')
   if call.kind=='checkin' and outcome!='refused': return
   if (outcome=='refused' or call.throttle) and not _allow_refused(call.address): return
   if outcome!='ok' and 'status' not in call.detail: call.detail['status']=status
   if outcome!='ok' and 'reason' not in call.detail: call.detail['reason']=_status_reason(status,outcome)
   _write(dict(op=call.op,outcome=outcome,kind='sign-in' if call.op in SIGN_IN else call.kind if call.kind in ('read','change') else 'change',key=call.key,
    key_label=call.key_label,target=call.target,project=call.project,address=call.address,via='http',detail=call.detail))
  elif call.status in (401,403) and call.key:
   request_refused(call,path,f'answered {call.status}',call.status)
 except Exception: FAILED[0]+=1

# ---- MCP: every tool reports what it did --------------------------------------------------------------------------------------------------
def _scope_call(ctx):
 try: return of(ctx.request_context.request.scope)
 except AttributeError: return None
def audited(fn,name):
 """fn wrapped so each call is recorded under `name`. The tool keeps its own arguments; a tool without a ctx parameter gets one (FastMCP fills
 it in) so the wrapper can find the request, and the wrapper takes it back out before calling fn."""
 sig=inspect.signature(fn)
 has_ctx='ctx' in sig.parameters
 params=list(sig.parameters.values())
 if not has_ctx: params.append(inspect.Parameter('ctx',inspect.Parameter.KEYWORD_ONLY,default=None,annotation=Context))
 def bound(a,kw):
  try: b=sig.bind(*a,**kw); b.apply_defaults(); return {k:v for k,v in b.arguments.items() if k!='ctx'}
  except TypeError: return dict(kw)
 if inspect.iscoroutinefunction(fn):
  async def tool(*a,**kw):
   ctx=kw.get('ctx') if has_ctx else kw.pop('ctx',None)
   call=_scope_call(ctx); args=prepare(bound(a,kw)) if call else {}
   try:
    if call and call.key not in ('','web'): await anyio.to_thread.run_sync(store.count_call,call.key,name)   # 1.42.0: the key's rates (hubstore/guardrails.py)
    mark=store.PV_CALLER.set((call,'mcp') if call else None)   # 1.128.0: who a save's provenance record names (hubstore/provenance.py)
    try: out=await fn(*a,**kw)
    finally: store.PV_CALLER.reset(mark)
   except Exception as e:
    if call: await anyio.to_thread.run_sync(done,call,name,args,None,e,'mcp')
    raise
   if call: await anyio.to_thread.run_sync(done,call,name,args,out,None,'mcp')
   return out
 else:
  def tool(*a,**kw):
   ctx=kw.get('ctx') if has_ctx else kw.pop('ctx',None)
   call=_scope_call(ctx); args=prepare(bound(a,kw)) if call else {}
   try:
    if call and call.key not in ('','web'): store.count_call(call.key,name)   # 1.42.0: the key's rates (hubstore/guardrails.py)
    mark=store.PV_CALLER.set((call,'mcp') if call else None)   # 1.128.0: who a save's provenance record names (hubstore/provenance.py)
    try: out=fn(*a,**kw)
    finally: store.PV_CALLER.reset(mark)
   except Exception as e:
    if call: done(call,name,args,None,e,'mcp')
    raise
   if call: done(call,name,args,out,None,'mcp')
   return out
 tool.__name__=fn.__name__; tool.__qualname__=getattr(fn,'__qualname__',fn.__name__); tool.__doc__=fn.__doc__
 tool.__signature__=sig.replace(parameters=params)
 tool.__annotations__={**getattr(fn,'__annotations__',{}),'ctx':Context}
 return tool
def wrap_tools(mcp):
 """From now on every mcp.tool() registration records its calls (hubweb/mcp_tools.register calls this first)."""
 if getattr(mcp,'_aihub_audited',False): return
 original=mcp.tool
 def tool(*a,**kw):
  register=original(*a,**kw)
  def decorate(fn): return register(audited(fn,kw.get('name') or fn.__name__))
  return decorate
 mcp.tool=tool; mcp._aihub_audited=True
