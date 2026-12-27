"""AI Hub server: the Starlette app (uvicorn server:app). Read top-down: settings, MCP, /api/rpc, small routes, app wiring, the Guard.

The pieces live in hubweb/ (map: hubweb/__init__.py) and the storage in hubstore/ (through store.py).
The hub's public address and starting name come from hubstore/identity.py (PUBLIC_ORIGIN, AI_HUB_NAME); release/build_package.py rewrites the
'ai-hub:8790' host in the MCP allowlist below by exact text: keep it as it is.
"""
import contextlib, gzip, hashlib, json, os, re, secrets, shutil, sqlite3, threading, time
import urllib.parse
from pathlib import Path
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.middleware.gzip import GZipMiddleware
from starlette.responses import JSONResponse, FileResponse, Response
from starlette.routing import Route, Mount
from starlette.staticfiles import StaticFiles
from hubstore import ha   # 1.67.0: with a standby (AI_FAILOVER=1, docs/postgres-and-standby.md) wait here, before the database is touched
ha.start()                # or the port is open, until this instance is the active hub; without one this returns at once
from hubstore import demo   # 1.125.0: the try-it demo hub (AI_DEMO=1, docs/demo-hub.md): its own folder only, the nightly reset, no connections out
demo.prepare_at_start()
from hubstore import start_from   # 1.106.0: a new hub whose owner chose a saved backup in setup takes it as its database here, before it is opened
start_from.apply_at_start()
import store
from hubweb import admin_api_web, audit_web, break_glass_web, calendar_web, chat_web, desktop_web, device_signin_web, extra_hosts, find_web, first_run, invite_web, market_web, mcp_tools, oauth_store, oauth_web, offsite_web, online_ops, online_site, outside_web, plugin_data_web, plugin_web, preview_web, progress_ops, progress_web, portal_login, portal_look, scim_web, setup_guide, setup_web, share_web, sso_web, tracker_web
from hubweb import transport   # 1.102.0: encryption in transit (plain HTTP, HSTS)
from hubweb import http_metrics   # 1.65.0: request counts and times for the metrics endpoint
from starlette.responses import HTMLResponse
from hubweb.archive import project_zip
from hubweb.bodies import BodyTooLarge, budget_from_env, busy_bodies, read_body, too_large
from hubweb import health_ops   # 1.248.0: a fix on What is wrong follows the rules, and has the name, of the operation behind it
from hubweb.clients import _latest, _noticed, _version, client_version  # noqa: F401  (_version: used by the tests)
__all__=['app','OPS','VERSION','WEB_TOKEN','MAX_BODY','client_version','_version']  # what other code and the tests use
from hubweb.maintenance import _alert_send, _audit, _board, _deps, _git, _integrations, _live_checks, _maintenance, _meaning, _new_packages, _routines, _trackers
from hubweb.maintenance import _peers   # 1.101.0: projects shared between two hubs
from hubweb.operations import ADMIN, DEVICE, OPS, UNAUDITED
from hubweb.sso_ops import PERSON, PERSON_STEPUP
from hubweb.uploads import blob_get, blob_put, blob_ranges
from hubweb.app_icons import BADGES, ICONS, app_icon, own_asset
store.notify_origin(oauth_store.ISSUER)   # the contact push services see when the owner set none (hubstore/notify_send.py)

VERSION='1.337.0'  # shown by /healthz?full=1 and hub_status; bump with each release
WEB_TOKEN=Path(os.environ.get('WEB_TOKEN_FILE','/run/secrets/web_token')).read_text().strip()
if not WEB_TOKEN: raise RuntimeError('The web token file is empty: refusing to start, because an empty token would make every request without a key an administrator')
ORIGIN=store.ORIGIN   # the public address: PUBLIC_ORIGIN, or the default in hubstore/identity.py
# Largest request body accepted: a full checkpoint (base64 inflates 50 MiB by a third) plus metadata. Keep nginx client_max_body_size at or above this.
MAX_BODY=int(os.environ.get('AI_MAX_BODY_BYTES',72*1024*1024))
BODIES=budget_from_env(os.environ)   # how many bytes of large bodies are held in memory at once (hubweb/bodies.py; the container has 512 MiB)
mcp=FastMCP(store.DEFAULT_NAME,instructions=mcp_tools.INSTRUCTIONS,stateless_http=True,json_response=True,transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=True,allowed_hosts=[urllib.parse.urlsplit(ORIGIN).netloc,'localhost:*','127.0.0.1:*','ai-hub:8790']+extra_hosts.allowed(),allowed_origins=[ORIGIN]))
mcp_tools.register(mcp)

def hub_status(include_storage: bool=True):
 """State of the hub: version, database size, free disk space, counts, device and task activity, warnings."""
 if not isinstance(include_storage,bool): raise ValueError('include_storage must be true or false')
 out=dict(version=VERSION,client=client_version(),**store.hub_status(include_storage=include_storage))
 if first_run.is_open(): out['warnings']=list(out.get('warnings',[]))+[f'First-run setup is open: create your sign-in at {oauth_store.ISSUER}/oauth/setup.']
 elif not portal_login.required(): out['warnings']=list(out.get('warnings',[]))+['Portal sign-in is off: the portal is protected only by the proxy login. Turn it on under Connect devices.']
 return out
OPS['hub_status']=hub_status
OPS['demo_info']=demo.demo_info   # 1.125.0: whether this is the demo hub and when it next resets (the portal's banner)

COMPUTER_ONLY=frozenset({'agent_key_issue','key_rotate_own','device_enroll','agent_keys_mine','signing_key_set','opencode_worker_config','opencode_key_fetch','worker_stack_files','plan_signin_fetch','plan_signin_return','plan_signin_failed','plan_signin_login_report','setup_found_report','wake_report','wake_target','undo_report','undo_request','tool_list_get','tool_list_report'})   # 1.115.0: refused to an agent's own key (rpc below); 1.128.0: registering signing keys (hubstore/provenance.py)
COMPUTER_ONLY|=frozenset({'client_signature_put'})   # 1.283.0 (hubstore/client_signatures.py)
COMPUTER_ONLY|=frozenset({'unsaved_report','unsaved_request'})   # 1.277.0 (hubstore/unsaved.py)
COMPUTER_ONLY|=frozenset({'app_errors_want','app_errors_report'})   # 1.278.0 (hubstore/app_errors.py)
COMPUTER_ONLY|=frozenset({'break_in_take','break_in_step','break_in_done'})   # 1.325.0 (hubstore/break_in.py)
COMPUTER_ONLY|=frozenset({'app_test_begin','app_test_step','app_test_fault','app_test_end'})   # 1.322.0 (hubstore/app_tester.py)
COMPUTER_ONLY|=frozenset({'conversation_key_set','handoff_conversation_keys','handoff_conversation_put','handoff_conversation_get'})   # conversation carrying: only the computer's own key holds the sealing keys (docs/conversation-carry.md)
SERVER_ARGS=frozenset({'_actor','_break_glass','_session_fresh','_by_hand','_step_up'})   # arguments only the hub sets (rpc below), dropped from what a caller sends
# 1.228.0: always a 503 when the database is at fault, since a client older than this hub gives up on any code it does not try again: it stops the
# agent it runs, and drops its work, when a renewal of its claim is refused; and it loses a finished deploy's result (tasks_report), a worker's
# staged or saved change (propose_change, patch_files) or a renewed plan sign-in (plan_signin_return). Not checkpoint: a push keeps its files.
KEEPS_WORK=frozenset({'prompt_handoff_report','prompt_handoff_reply','tasks_report','propose_change','patch_files','plan_signin_return'})
def _rpc_args(op,args,device):
 """The arguments a call really runs with: the hub, not the caller, names the acting device and the writer."""
 if op in DEVICE or op in PERSON or op in ('blob_parts','project_activity_summary'): args=dict(args,device_id=device)   # PERSON: a person's own page (team sign-in, hubweb/sso_ops.py); blob_parts/project_activity_summary: scoped to caller's key
 if op=='task_create': args=dict(args,created_by=device or 'web')
 if op in ('create_project','checkpoint','patch_files','restore_revision','lock_files','unlock_files','locks_list','scratchpad_post','scratchpad_read','check_interference','project_members','project_member_set','lock_break','search_files','search_context','tasks_list','handoffs_list','git_propose','git_link_status','propose_change','proposals_mine','proposal_withdraw','clashes_mine','clash_withdraw','impact_map','impact_check','impact_use_set','impact_use_remove','impact_flag_set','impact_flag_board','file_edit_access','graph_view','graph_trace','graph_compare','contracts_check','decision_add','decision_withdraw','decisions_list','decision_packet','memory_history','project_rules'): args=dict(args,auth=device or 'web')  # the writer (or lock holder, or scratchpad author, or scoped reader) is the authenticated key, whatever the caller sent
 if op in ('project_rename','project_look_set'): args=dict(args,auth=device or 'web')   # 1.218.0: who renames a project is the authenticated key, as for project_member_set
 if op in ('memory_save','memory_delete'): args=dict(args,author=device or 'web')   # 1.52.0: a delete too, for the memory review rule
 if op in ('project_state_configure','project_notes_merge','start_page_write'): args=dict(args,by=device or 'web')
 return args
def _rpc_call(op,args,device,admin,choices,call=None,actor=None,by=''):
 """Run one operation (blocking SQLite work, so it runs in a thread) and apply the after-effects: audit log, webhook, notices. `call` is the
 request's audit trail record (hubweb/audit_web.py): the operation is reported to it, done or refused or failed. actor: the hub admin making
 a portal call (hubstore/admins.py), by: who to name for it ('' for the hub's own account)."""
 said,seen=health_ops.audited(op,args)   # 1.248.0: the name and arguments the audit trail keeps
 seen=audit_web.prepare(seen) if call else None   # file names before a save empties its files dict
 watch=admin and op in store.ADMIN_WATCH   # 1.45.0: may change who is a hub admin or who can sign in: recorded and alerted below
 before=store.admins_snapshot() if watch else None
 try:
  if device and not admin: store.count_call(device,op)   # 1.42.0: the key's calls per minute and hour (hubstore/guardrails.py)
  mark=store.PV_CALLER.set((call,'portal' if admin else 'rpc') if call else None)   # 1.128.0: who a save's provenance record names (hubstore/provenance.py)
  try: result=_rpc_run(op,args,device,admin,choices,actor,by)
  finally: store.PV_CALLER.reset(mark)
 except Exception as e:
  audit_web.done(call,said,seen,None,e); raise
 audit_web.done(call,said,seen,result)
 if watch:
  try: store.admins_changed(before,by,call.key if call else 'web',call.address if call else '',label=call.key_label if call else '')
  except Exception: pass   # recording never stops a call (the audit trail counts its own failures)
 return result
def _rpc_run(op,args,device,admin,choices,actor=None,by=''):
 if actor and op in ADMIN: store.admin_preflight(actor,op,args)   # a narrower hub admin never acts on an admin or the hub account's keys
 store.authorize(device,op,args)  # protected projects and restricted keys; the portal is not limited
 result=store.scoped(device,op,choices[op](**args))
 if admin and op in ('login_passkey_remove','login_totp_remove','login_password_set'): portal_login.revoke_all()   # a changed or removed factor must not leave sessions behind
 if admin and op in ADMIN and op not in UNAUDITED:
  if op=='removal_guard_set_many' and isinstance(result,dict):   # 1.75.0: one line for each project it changed, as removal_guard_set would
   for pid in result.get('changed',()): store.audit_record(op,pid,by or 'web')
  else:
   said,args=health_ops.audited(op,args)
   target=args.get('project_id') or args.get('id') or args.get('name') or args.get('device_id')
   store.audit_record(said,target or (result.get('id','') if isinstance(result,dict) else ''),by or 'web')
 if op=='handoff_report' and args.get('state') in ('opened','done','failed'):
  _alert_send(f"Handoff {args['handoff_id']} {args['state']}")
 if op=='prompt_handoff_reply': _alert_send(f"Prompt handoff {args['handoff_id']} {'failed' if args.get('failed') else 'answered'}")
 if device and op=='blobs_missing':
  have=store.allowed_hashes(device,set(args['hashes'])-set(result['missing']))
  result={'missing':[h for h in args['hashes'] if h not in have]}
 # Living project state (hubstore/project_state.py): a project set to merge its pending notes "on_save" or "on_deploy" does it now.
 if op in ('checkpoint','patch_files') and isinstance(result,dict) and result.get('revision') and not result.get('duplicate'): store.state_after_save(args['project_id'],result['revision'])
 if op=='tasks_report' and args.get('status')=='done': store.state_after_sync(device,args['task_id'])
 if device and op in ('checkpoint','patch_files','get_project'): result=_noticed(result,device)
 if op in ('device_register','device_enroll'): result=_latest(result,args.get('info'))
 if op=='device_register' and isinstance(result,dict): result['hub']=VERSION   # 1.265.0: a computer tells a hub that changed anew what it can do (client/aihubclient/agent_catalog.py)
 if op=='device_register' and device: store.worker_after_checkin(device,args.get('info'))   # 1.136.0: a Docker worker gets the newer client by itself (hubstore/worker_deploy.py)
 return result
async def rpc(request):
 try:
  raw=await read_body(request,MAX_BODY)
  if raw is None: return too_large(MAX_BODY)
  size=len(raw); data=json.loads(raw); del raw; op=data.get('op'); args=data.get('args',{})
  device=request.scope.get('device_id'); admin=request.scope.get('web_admin'); person=request.scope.get('person')
  if request.scope.get('demo_visitor'):   # 1.125.0: a visitor to the demo hub: only its list of calls, writes capped (hubstore/demo.py)
   call=audit_web.of(request.scope)
   why=await run_in_threadpool(demo.visitor_refusal,op,size,call.address if call else '') if isinstance(op,str) else demo.REFUSED
   if why:
    await run_in_threadpool(audit_web.done,call,op if isinstance(op,str) else '',args if isinstance(args,dict) else {},None,PermissionError(why))
    return JSONResponse({'error':why},status_code=429 if why.startswith(('Too many','The demo hub has taken')) else 403)
   if op=='portal_whoami': return JSONResponse(await run_in_threadpool(demo.visitor_whoami),headers={'Cache-Control':'no-store'})
  if person and (op in PERSON_STEPUP or op in portal_login.STEPUP):   # 1.332.0: asked again now that the whole call is here: it may have been held back since before the browser was signed out
   person=await run_in_threadpool(sso_web.person_auth,dict(request.scope['headers']))
   if not person or person.get('refused'): return JSONResponse({'error':'Your session ended. Sign in again.'},status_code=401)
  role=(person or {}).get('admin') or ''   # 1.45.0: a hub admin signed in with team sign-in (hubstore/admins.py)
  choices=OPS | (ADMIN if admin or role else {}) | (DEVICE if device and not person else {}) | (PERSON if person else {})   # a person's browser: their own page's calls, never a computer's
  if op not in choices: return JSONResponse({'error':'Unknown operation'},status_code=400)
  if request.scope.get('agent_key') and op in COMPUTER_ONLY:   # 1.115.0: an agent's own key never makes or replaces keys, nor enrolls its computer
   why=f"{op} needs the computer's own key, not an agent's key"
   await run_in_threadpool(audit_web.done,audit_web.of(request.scope),op,args if isinstance(args,dict) else {},None,PermissionError(why))
   return JSONResponse({'error':why},status_code=403)
  if isinstance(args,dict): args={k:v for k,v in args.items() if k not in SERVER_ARGS}   # the hub decides these, never the caller
  actor=None; by='the break-glass account' if admin and request.scope.get('break_glass') else ''
  if role and op not in PERSON:   # what a hub admin's portal call runs as
   why=store.admin_refusal(role,op) if op in ADMIN else ''
   if (op in ADMIN and not why) or (role=='owner' and op in OPS):   # a co-owner: everything as the portal; a narrower admin: their role's operations
    actor=store.admin_actor(person); by=store.admin_name(actor); device,admin=None,True
   elif op in OPS: choices=OPS   # anything else they may do as a person, through their own key (the member check, their roles, the guardrails)
   else:
    await run_in_threadpool(audit_web.done,audit_web.of(request.scope),op,args,None,PermissionError(why or 'Not allowed for your admin role'))
    return JSONResponse({'error':why or 'Not allowed for your admin role'},status_code=403)
  rules=progress_ops.opens(op,args) or online_ops.opens(op,args) or health_ops.behind(op,args)   # 1.260.0: what of a change to a progress page opens something; 1.248.0: whose fresh sign-in counts: the operation behind a fix, else the call itself
  if person and ((op in PERSON_STEPUP and op in PERSON) or (actor and rules in portal_login.STEPUP)) and not person['fresh']:   # team sign-in's step-up: sign in with the provider again first
   await run_in_threadpool(audit_web.done,audit_web.of(request.scope),*health_ops.audited(op,args),None,PermissionError('Needs a fresh sign-in first'))
   url=f"{oauth_store.ISSUER}/oauth/sso-start?p={urllib.parse.quote(person['provider'],safe='')}&stepup=1"
   return JSONResponse({'error':'Confirm it is you again: sign in with your provider, then retry','stepup':True,'url':url},status_code=403)
  if admin and rules in portal_login.STEPUP and request.scope.get('web_session') and not request.scope.get('web_fresh'):   # a signed-in browser must re-verify before admitting a client or changing how it signs in
   await run_in_threadpool(audit_web.done,audit_web.of(request.scope),*health_ops.audited(op,args),None,PermissionError('Needs a fresh sign-in first'))
   return JSONResponse({'error':f'Confirm it is you again: open {oauth_store.ISSUER}/oauth/portal?stepup=1 (a new tab), sign in, then retry','stepup':True},status_code=403)
  if op=='login_portal_set': args=dict(args,_session_fresh=bool(request.scope.get('web_session') and request.scope.get('web_fresh')))   # decided here, never by the caller
  if op=='agent_ask_allow': args=dict(args,_session_fresh=bool((request.scope.get('web_session') and request.scope.get('web_fresh')) or (person and person['fresh'])))   # 1.251.0: a browser someone just signed in to, never a script's web token (hubweb/ask_ops.py)
  if admin and op in store.ADMIN_ACTOR_OPS: args=dict(args,_actor=actor)   # which admin decides (None: the hub's own account)
  if op in ('decision_request_changes','review_notes_send','find_start','session_list','session_get','talk_send'):   # 1.263.0: a person at a signed-in page wrote it, never a script with the web token or an admin API key; where the hub's own sign-in is off nobody can tell, and it counts
   args=dict(args,_by_hand=bool(request.scope.get('web_session') or person or not await run_in_threadpool(portal_login.required)))
  if op in online_ops.BY_HAND: args=dict(args,_by_hand=bool((request.scope.get('web_session') and request.scope.get('web_fresh')) or (person and person['fresh'])))   # 1.333.0: what anybody outside can read takes a browser somebody just signed in to, also on a hub whose own sign-in is off
  if op=='portal_whoami' and admin:
   args=dict(args,_break_glass=bool(request.scope.get('break_glass')))
   # 1.307.0: whether a yes needs a fresh sign-in first (the two checks above decide it, this only tells the page), so that it asks for that before its question and not after
   if actor and not person['fresh']: args['_step_up']=dict(url=f"{oauth_store.ISSUER}/oauth/sso-start?p={urllib.parse.quote(person['provider'],safe='')}&stepup=1")
   elif not actor and request.scope.get('web_session') and not request.scope.get('web_fresh'): args['_step_up']=dict(url='')
  # Store calls are blocking SQLite work: keep them off the event loop so one big checkpoint does not stall every other request.
  return JSONResponse(await run_in_threadpool(_rpc_call,op,_rpc_args(op,args,device),device,admin,choices,audit_web.of(request.scope),actor,by),headers={'Cache-Control':'no-store'})
 except store.RateLimited as e: return JSONResponse({'error':str(e)},status_code=429,headers={'Retry-After':str(e.retry_after)})   # the AI Hub client retries a 429
 except store.Forbidden as e: return JSONResponse({'error':str(e)},status_code=403)
 except (ValueError,TypeError,KeyError,AttributeError) as e: return JSONResponse({'error':str(e),**({'details':e.details} if getattr(e,'details',None) else {})},status_code=409 if str(e).startswith(('Conflict:','Locked:')) else 400)   # details: a merge's conflicts or the locks in the way (hubstore/save_hooks.Refused)
 except sqlite3.IntegrityError as e:   # 1.55.0: a trigger (hubstore/data_rules.py) kept what a legal hold covers; any other is a real fault
  if 'legal hold' not in str(e): raise
  return JSONResponse({'error':str(e)+'. Settings, Data shows the hold; ending it is an owner\'s call'},status_code=400)
 except (OverflowError,sqlite3.DataError): return JSONResponse({'error':'A value in this call does not fit: a number too large, or text where a number goes'},status_code=400)   # 1.329.0: more than either database can hold; it was a bare 500
 except sqlite3.ProgrammingError as e:   # 1.329.0: a list or an object where one value goes
  if 'Error binding parameter' not in str(e): raise
  return JSONResponse({'error':'A value in this call is a list or an object where one word or number goes'},status_code=400)
 except sqlite3.OperationalError as e:   # 1.228.0: busy, a full disk (507) and a real fault (500) are told apart (hubstore/faults.py)
  status,why,headers=store.db_answer(e,'the call '+str(op)[:60])
  return JSONResponse({'error':why},status_code=503 if op in KEEPS_WORK else status,headers=headers)

async def plugin(request): return FileResponse('client/opencode-plugin.js')
# Unversioned portal pages and scripts revalidate (no-cache + ETag -> 304) so a deploy shows at once; versioned (?v=<hash>) static assets
# and in-memory JS/CSS bundles use immutable long-lived caching. Proxies in front keep no-store on HTML and /api/*.
REVALIDATE={'Cache-Control':'no-cache'}
IMMUTABLE={'Cache-Control':'public, max-age=31536000, immutable'}
PORTAL_CSP="default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
PORTAL_HEADERS={**REVALIDATE,'Content-Security-Policy':PORTAL_CSP,'X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY','Referrer-Policy':'no-referrer'}

_ROOT=Path(__file__).resolve().parent
_STATIC=_ROOT/'static'
STYLE_BUNDLE_FILES=('style.css','palettes.css','settings-menu.css')
CORE_WAVE2_3_FILES=('js/locks.js','js/scratchpad.js','js/people.js','js/state.js','js/start-page.js','js/task-inbox.js','js/routines.js','js/offsite.js','js/sso.js','js/invites.js','js/admins.js','js/groups.js','js/scim.js')
UI_CSS_BUNDLE_FILES=('ui/ui.css','ui/extras.css')
UI_JS_BUNDLE_FILES=tuple('ui/'+n+'.js' for n in ('core','spark-cards','file-map','change-bars','computer-strip','storage-chart','glance','checks','newest-skills','handoff-target','save-facts','memory-scopes','prune-preview','bursts','command-palette','project-order','skill-groups','client-versions','start'))
_EXTRA_HASH_FILES=('index.html','me.html','js/theme-boot.js','js/look.js','me.css','js/me.js','js/me-alerts.js','js/me-chat.js','js/me-usage.js','js/me-conversations.js','js/me-allow.js','js/alert-place.js','js/computer-use.js','js/client-updates.js','js/me-flight.js','js/me-provenance.js','js/me-previews.js','js/me-event-rules.js','js/me-git-work.js','js/me-health.js','js/idle-use.js','js/again.js','js/me-people-tasks.js','js/plugin-host.js','js/plugin-previews.js','js/me-plugins.js','js/person-passkey.js','js/me-passkeys.js','js/me-memories.js')
_DEFER_SCRIPT_RE=re.compile(r'<script src="static/([^"]+)" defer></script>')
_ASSET_LOCK=threading.Lock()
_ASSET_STATE=None
_ASSET_CHECK_AT=0.0

def invalidate_asset_cache():
 """Drop cached static bundles and versioned HTML so the next request rebuilds from disk."""
 global _ASSET_STATE,_ASSET_CHECK_AT
 with _ASSET_LOCK:
  _ASSET_STATE=None; _ASSET_CHECK_AT=0.0

_PAGE_REF=re.compile(r'(src|href)="([^"#?:]+\.(?:js|css))"')
def _own_pages():
 """1.312.6: every page served as an html file of its own ({name: [the scripts and styles it names, as paths under static/]}), found by looking, so that a new one cannot be
 forgotten: a proxy in front of the hub may keep an address without a version for hours, and a new hub would then run with yesterday's scripts. me.html is served from the hub's
 root (static/x), the others from static/ (x); index.html is made into bundles by _build_assets."""
 out={}
 for p in sorted(_STATIC.glob('*.html')):
  if p.name=='index.html': continue
  refs=[r[7:] if p.name=='me.html' and r.startswith('static/') else r for _,r in _PAGE_REF.findall(p.read_text(encoding='utf-8'))]
  out[p.name]=[r for r in dict.fromkeys(refs) if not r.startswith(('/','.')) and (_STATIC/r).is_file()]
 return out

def _core_js_files(index_text):
 wave1=[m for m in _DEFER_SCRIPT_RE.findall(index_text) if m!='js/look.js']
 out=[]
 for rel in wave1:
  if rel=='app.js':
   for extra in CORE_WAVE2_3_FILES:
    if extra not in out and (_STATIC/extra).is_file(): out.append(extra)
  if rel not in out: out.append(rel)
 for extra in CORE_WAVE2_3_FILES:
  if extra not in out and (_STATIC/extra).is_file(): out.append(extra)
 return tuple(out)

def _files_sig(rels):
 sig=[]
 for rel in rels:
  try:
   st=(_STATIC/rel).stat()
   sig.append((rel,st.st_mtime_ns,st.st_size))
  except OSError:
   sig.append((rel,0,0))
 return tuple(sig)

def _build_assets():
 index_text=(_STATIC/'index.html').read_text(encoding='utf-8')
 me_text=(_STATIC/'me.html').read_text(encoding='utf-8')
 core_files=_core_js_files(index_text); own=_own_pages()
 tracked=tuple(dict.fromkeys((*STYLE_BUNDLE_FILES,*core_files,*UI_CSS_BUNDLE_FILES,*UI_JS_BUNDLE_FILES,*_EXTRA_HASH_FILES,*(x for name,refs in own.items() for x in (name,*refs)))))
 h=hashlib.sha256()
 contents={}
 for rel in tracked:
  p=_STATIC/rel
  raw=p.read_bytes() if p.is_file() else b''
  contents[rel]=raw
  h.update(rel.encode('utf-8')); h.update(b'\0'); h.update(raw); h.update(b'\0')
 asset_hash=h.hexdigest()[:12]

 def _concat_css(files):
  parts=[f'/* === {rel} === */\n'+contents[rel].decode('utf-8') for rel in files if contents.get(rel)]
  raw='\n'.join(parts).encode('utf-8')
  return raw,gzip.compress(raw,compresslevel=6),'text/css; charset=utf-8',f'"{hashlib.sha256(raw).hexdigest()[:16]}"'

 def _concat_js(files,preamble=''):
  parts=[preamble] if preamble else []
  for rel in files:
   if contents.get(rel): parts.append(f'// === {rel} ===\n'+contents[rel].decode('utf-8')+'\n;')
  raw='\n'.join(parts).encode('utf-8')
  return raw,gzip.compress(raw,compresslevel=6),'application/javascript; charset=utf-8',f'"{hashlib.sha256(raw).hexdigest()[:16]}"'

 bundles={
  'bundle-style.css':_concat_css(STYLE_BUNDLE_FILES),
  'bundle-core.js':_concat_js(core_files,f'window.__AIHUB_ASSET_V="{asset_hash}";window.__AIHUB_BUNDLED=1;'),
  'bundle-ui.css':_concat_css(UI_CSS_BUNDLE_FILES),
  'bundle-ui.js':_concat_js(UI_JS_BUNDLE_FILES),
 }

 def _rewrite_index(html_text):
  style_tags=''.join(f'<link rel="stylesheet" href="static/{f}">' for f in STYLE_BUNDLE_FILES)
  out=html_text.replace(style_tags,f'<link rel="stylesheet" href="static/bundle-style.css?v={asset_hash}">',1)
  out=out.replace('<script src="static/js/theme-boot.js"></script>',f'<script src="static/js/theme-boot.js?v={asset_hash}"></script>',1)
  injected=[False]
  def _sub_defer(match):
   rel=match.group(1)
   if rel=='js/look.js': return f'<script src="static/js/look.js?v={asset_hash}" defer></script>'
   if not injected[0]:
    injected[0]=True
    return f'<script src="static/bundle-core.js?v={asset_hash}" defer></script>'
   return ''
  out=_DEFER_SCRIPT_RE.sub(_sub_defer,out)
  return out.encode('utf-8')

 index_bundled=_rewrite_index(index_text)
 classic_bundled=_rewrite_index(portal_look.classic_page(index_text))
 me_bundled=re.sub(r'(src|href)="static/([^"#?]+)"',rf'\1="static/\2?v={asset_hash}"',me_text).encode('utf-8')
 pages={name:_PAGE_REF.sub(lambda m,refs=refs: f'{m[1]}="{m[2]}?v={asset_hash}"' if m[2] in refs else m[0],contents[name].decode('utf-8')).encode('utf-8') for name,refs in own.items() if name!='me.html'}
 pages={name:(raw,f'"{hashlib.sha256(raw).hexdigest()[:16]}"') for name,raw in pages.items()}
 return dict(hash=asset_hash,pages=pages,sig=_files_sig(tracked),tracked=tracked,bundles=bundles,index_html=index_bundled,classic_html=classic_bundled,me_html=me_bundled)

def _asset_state():
 global _ASSET_STATE,_ASSET_CHECK_AT
 now=time.monotonic()
 st=_ASSET_STATE
 if st is not None and now-_ASSET_CHECK_AT<1.0: return st
 with _ASSET_LOCK:
  st=_ASSET_STATE
  if st is not None and now-_ASSET_CHECK_AT<1.0: return st
  if st is not None and _files_sig(st['tracked'])==st['sig']:
   _ASSET_CHECK_AT=now
   return st
  _ASSET_STATE=_build_assets()
  _ASSET_CHECK_AT=now
  return _ASSET_STATE

def asset_hash():
 """Current content hash for versioned static assets and in-memory JS/CSS bundles."""
 return _asset_state()['hash']

def _wants_html(request): return 'text/html' in request.headers.get('accept','').lower()
async def home(request):
 if _wants_html(request): return Response(_asset_state()['index_html'],media_type='text/html; charset=utf-8',headers={**PORTAL_HEADERS,'Vary':'Accept'})
 return FileResponse('static/index.html',headers={**PORTAL_HEADERS,'Vary':'Accept'})
async def me_page(request):
 if _wants_html(request): return Response(_asset_state()['me_html'],media_type='text/html; charset=utf-8',headers={**PORTAL_HEADERS,'Vary':'Accept'})
 return FileResponse('static/me.html',headers={**PORTAL_HEADERS,'Vary':'Accept'})   # a person's own page (team sign-in, 1.44.0)
async def service_worker(request):
 """The portal's service worker (alerts and the installable app): served from the portal's own folder so it may act for every portal page."""
 return FileResponse('static/sw.js',media_type='application/javascript',headers={**REVALIDATE,'X-Content-Type-Options':'nosniff'})
# 1.292.0: the phone's share sheet, for the installed app (docs/quick-notes.md). static/sw.js answers this POST on the device; the Guard below says what happens without it.
SHARE_TARGET=dict(action='./share-note',method='POST',enctype='multipart/form-data',params=dict(title='title',text='text',url='url',files=[dict(name='files',accept=['*/*'])]))
async def app_manifest(request):
 """The installable app's manifest (Install app, Add to Home Screen): the hub's own name (Settings, then Name and links), so a renamed hub installs
 under its name. Its addresses are relative to the portal, so it works under any path. With the owner's own icon (1.50.0) it lists only the
 plain ones, with the icon's version so an installed app fetches the new one; their square is not drawn to survive a maskable crop."""
 name,brand=await run_in_threadpool(lambda:(store.hub_name(),store.hub_branding()))
 icons=[dict(src='app-icon/'+f+(f'?v={brand["version"]}' if brand['icon'] else ''),sizes=f'{s}x{s}',type='image/png',purpose='maskable' if m else 'any')
        for f,(s,m) in ICONS.items() if not (m and brand['icon'])]
 return JSONResponse(dict(name=name,short_name=name,description='Projects, handoffs, agents and alerts.',start_url='./',scope='./',display='standalone',
  background_color='#0f2a1c',theme_color='#1e7a4c',icons=icons,share_target=SHARE_TARGET),media_type='application/manifest+json',headers={**REVALIDATE,'X-Content-Type-Options':'nosniff'})
async def app_icon_png(request):
 """One of the installable app's icons: the owner's own when they set one (1.50.0), else the hub's, drawn the first time it is asked for
 (hubweb/app_icons.py). Hub 1.109.0: also the alerts' status bar badge (BADGES), always the hub's own."""
 name=request.path_params['name']
 if name not in ICONS and name not in BADGES: return JSONResponse({'error':'No such icon'},status_code=404)
 own=await run_in_threadpool(own_asset,name)
 if own: return Response(own[0],media_type=own[1],headers={**REVALIDATE,'ETag':f'"{own[2]}"','X-Content-Type-Options':'nosniff'})
 return Response(await run_in_threadpool(app_icon,name),media_type='image/png',headers={**REVALIDATE,'X-Content-Type-Options':'nosniff'})
_CLASSIC=[None,b'']   # (mtime of static/index.html, the classic page made from it)
async def classic(request):
 """The classic view: the main page without the look layers (hubweb/portal_look.classic_page), made again whenever static/index.html changes."""
 if _wants_html(request): return Response(_asset_state()['classic_html'],media_type='text/html; charset=utf-8',headers={**PORTAL_HEADERS,'Vary':'Accept'})
 at=os.stat('static/index.html').st_mtime_ns
 if _CLASSIC[0]!=at:
  with open('static/index.html',encoding='utf-8') as f: _CLASSIC[1]=portal_look.classic_page(f.read()).encode('utf-8')
  _CLASSIC[0]=at
 return Response(_CLASSIC[1],media_type='text/html; charset=utf-8',headers={**PORTAL_HEADERS,'Vary':'Accept'})
class Revalidated(StaticFiles):
 """StaticFiles with immutable long-lived caching when `?v=` matches the boot asset hash (and in-memory JS/CSS bundles on /static),
 falling back to `no-cache` + ETag revalidation otherwise."""
 def __init__(self,*a,bundles: bool=False,**kw):
  super().__init__(*a,**kw)
  self._bundles=bundles
 async def get_response(self,path,scope):
  state=_asset_state() if self._bundles else None
  q=urllib.parse.parse_qs(scope.get('query_string',b'').decode('ascii','replace'))
  v=q.get('v',[''])[0]
  immutable=bool(state and v and v==state['hash'])
  cache_ctl=IMMUTABLE['Cache-Control'] if immutable else REVALIDATE['Cache-Control']
  if self._bundles and path in state['bundles']:
   raw,gz,media_type,etag=state['bundles'][path]
   req_hdrs=dict(scope.get('headers') or ())
   inm=req_hdrs.get(b'if-none-match',b'').decode('latin-1')
   base_hdrs={'Cache-Control':cache_ctl,'ETag':etag,'X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer','Vary':'Accept-Encoding'}
   if inm and (inm==etag or etag in [x.strip() for x in inm.split(',')]):
    return Response(status_code=304,headers=base_hdrs)
   use_gz='gzip' in req_hdrs.get(b'accept-encoding',b'').decode('latin-1').lower()
   body=gz if use_gz else raw
   if use_gz: base_hdrs['Content-Encoding']='gzip'
   if scope.get('method')=='HEAD':
    base_hdrs['Content-Length']=str(len(body))
    return Response(b'',media_type=media_type,headers=base_hdrs)
   return Response(body,media_type=media_type,headers=base_hdrs)
  if self._bundles and path in state['pages'] and scope.get('method') in ('GET','HEAD') and b'text/html' in dict(scope.get('headers') or ()).get(b'accept',b'').lower():   # 1.312.6: a browser gets it with the version in the addresses of its scripts and styles, others the file as it is (as home() does)
   raw,etag=state['pages'][path]; seen=dict(scope.get('headers') or ()).get(b'if-none-match',b'').decode('latin-1'); hdrs={'Cache-Control':REVALIDATE['Cache-Control'],'ETag':etag,'Vary':'Accept'}
   response=Response(status_code=304,headers=hdrs) if etag in [x.strip().removeprefix('W/') for x in seen.split(',')] else Response(raw,media_type='text/html; charset=utf-8',headers=hdrs)
  else:
   response=await super().get_response(path,scope)
   if response.status_code in (200,304): response.headers['cache-control']=cache_ctl
   else: response.headers.setdefault('cache-control',REVALIDATE['Cache-Control'])
  response.headers.setdefault('x-content-type-options','nosniff')
  response.headers.setdefault('referrer-policy','no-referrer')
  if path.lower().endswith('.html'):
   response.headers.setdefault('content-security-policy',PORTAL_CSP)
   response.headers.setdefault('x-frame-options','DENY')
  return response
class ClientFiles(Revalidated):
 """/client/: the portal's download links (the client ZIP, SETUP.md) and each client file. The files that name the default hub address name this hub's own instead
 (device_bundle.pointed_here, hub 1.85.0), as a device ZIP and `aihub.py update` do."""
 async def get_response(self,path,scope):
  import device_bundle, mimetypes
  whole=path==device_bundle.CLIENT_ZIP   # the whole client with no key in it, made on each request: aihub.py alone cannot run setup
  if not (whole or path in device_bundle.POINTED) or scope.get('method') not in ('GET','HEAD'): return await super().get_response(path,scope)
  try: data=await run_in_threadpool(device_bundle.client_zip if whole else lambda: device_bundle.pointed_here((Path(self.directory)/path).read_bytes()))
  except OSError: return await super().get_response(path,scope)
  etag='"'+hashlib.sha256(data).hexdigest()[:32]+'"'
  hdrs={'Cache-Control':REVALIDATE['Cache-Control'],'ETag':etag,'X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer'}
  inm=dict(scope.get('headers') or ()).get(b'if-none-match',b'').decode('latin-1')
  if inm and etag in [x.strip() for x in inm.split(',')]: return Response(status_code=304,headers=hdrs)
  media=mimetypes.guess_type(path)[0] or 'text/plain'
  if scope.get('method')=='HEAD': return Response(b'',media_type=media,headers={**hdrs,'Content-Length':str(len(data))})
  return Response(data,media_type=media,headers=hdrs)
async def health(request):
 """Unauthenticated liveness probe. The plain form answers exactly {"ok": true} while the database responds (deploy checks compare that body) and 503 otherwise.
 ?full=1 adds the version, uptime and a low-disk flag; nothing here names projects, devices or paths. Details need a key: the hub_status operation."""
 try: ok=await run_in_threadpool(store.health)
 except Exception: ok=False
 if not ok: return JSONResponse({'ok':False,'error':'database unavailable'},status_code=503)
 if request.query_params.get('full')!='1': return JSONResponse({'ok':True})
 try: low=shutil.disk_usage(store.DATA).free<store.LOW_DISK
 except OSError: low=None
 return JSONResponse({'ok':True,'version':VERSION,'uptime':round(time.time()-store.STARTED),'database':True,'disk_low':low})

@contextlib.asynccontextmanager
async def lifespan(app):
 import threading
 stop=threading.Event()
 for stale in store.DATA.glob('upload-*'):  # spooled uploads orphaned by a crash or restart
  with contextlib.suppress(OSError): stale.unlink()
 for line in await run_in_threadpool(first_run.on_start): print(line,flush=True)   # first-run setup notice, or a sign-in that must now be required
 if demo.on(): await run_in_threadpool(demo.seed_if_needed)   # 1.125.0: a fresh demo hub gets its sample projects
 with contextlib.suppress(Exception): await run_in_threadpool(setup_guide.start)   # 1.94.0: a fresh hub offers the setup guide, one already in use does not (hubweb/setup_guide.py)
 if demo.on():   # the demo's visitors never see the setup guide, and the jobs that reach outside or hand work out do not run
  with contextlib.suppress(Exception): await run_in_threadpool(setup_guide.setup_guide_finish,'done')
 outside=not demo.on()
 if os.environ.get('AI_BACKGROUND','1')!='0': threading.Thread(target=_maintenance,args=(stop,),daemon=True,name='aihub-maintenance').start()
 if outside and os.environ.get('AI_BACKGROUND','1')!='0': threading.Thread(target=_routines,args=(stop,),daemon=True,name='aihub-routines').start()   # the owner's scheduled routines
 if os.environ.get('AI_BACKGROUND','1')!='0': threading.Thread(target=_audit,args=(stop,),daemon=True,name='aihub-audit').start()   # audit trail: forwarding, retention (hubweb/audit_web.py)
 if outside and os.environ.get('AI_BACKGROUND','1')!='0': threading.Thread(target=_integrations,args=(stop,),daemon=True,name='aihub-integrations').start()   # 1.59.0: event webhooks and the daily digest
 if outside and os.environ.get('AI_BACKGROUND','1')!='0': threading.Thread(target=_git,args=(stop,),daemon=True,name='aihub-git').start()   # 1.60.0: the two-way Git links
 if outside and os.environ.get('AI_BACKGROUND','1')!='0': threading.Thread(target=_board,args=(stop,),daemon=True,name='aihub-board').start()   # 1.61.0: the agent board
 if outside and os.environ.get('AI_BACKGROUND','1')!='0': threading.Thread(target=_trackers,args=(stop,),daemon=True,name='aihub-trackers').start()   # 1.66.0: the issue tracker links
 if outside and os.environ.get('AI_BACKGROUND','1')!='0': threading.Thread(target=_deps,args=(stop,),daemon=True,name='aihub-deps').start()   # 1.90.0: the dependency trackers
 if outside and os.environ.get('AI_BACKGROUND','1')!='0': threading.Thread(target=_new_packages,args=(stop,),daemon=True,name='aihub-new-packages').start()   # 1.272.0: packages a change adds
 if outside and os.environ.get('AI_BACKGROUND','1')!='0': threading.Thread(target=_live_checks,args=(stop,),daemon=True,name='aihub-live-checks').start()   # 1.95.0: checks before a save goes live
 if outside and os.environ.get('AI_BACKGROUND','1')!='0': threading.Thread(target=_peers,args=(stop,),daemon=True,name='aihub-peers').start()   # 1.101.0: projects shared between two hubs
 if os.environ.get('AI_BACKGROUND','1')!='0': threading.Thread(target=_meaning,args=(stop,),daemon=True,name='aihub-meaning').start()   # 1.132.0: vectors for search by meaning
 if demo.on() and os.environ.get('AI_BACKGROUND','1')!='0': threading.Thread(target=demo.reset_loop,args=(stop,),daemon=True,name='aihub-demo-reset').start()   # 1.125.0: the nightly reset
 try:
  preview_web.relay.on_stop()   # 1.246.0: a stop ends the computers' waiting calls at once
  async with mcp.session_manager.run(): yield
 finally:
  stop.set()
  with contextlib.suppress(Exception): await run_in_threadpool(store.audit_mark_tick)   # 1.284.0: how far the audit trail has come (hubstore/audit_sign.py)
  await run_in_threadpool(ha.release)   # 1.329.0: a standby takes over at its next look (without one, nothing happens)
inner=Starlette(routes=[Route('/healthz',health),Route('/',home),Route(sso_web.ME,me_page),Route('/classic',classic),Route('/sw.js',service_worker),Route('/manifest.webmanifest',app_manifest),Route('/app-icon/{name}',app_icon_png),Route('/api/rpc',rpc,methods=['POST']),Route('/api/blob/{hash}',blob_put,methods=['PUT']),Route('/api/blob/{hash}',blob_get,methods=['GET']),Route('/api/blob/{hash}/ranges',blob_ranges,methods=['POST']),Route('/api/project/{project}/{revision:int}/zip',project_zip),Route('/api/client-plugin',plugin),*oauth_web.ROUTES,*sso_web.ROUTES,*invite_web.ROUTES,*break_glass_web.ROUTES,*setup_web.ROUTES,*device_signin_web.ROUTES,*offsite_web.ROUTES,*scim_web.ROUTES,*chat_web.ROUTES,*admin_api_web.ROUTES,*tracker_web.ROUTES,*desktop_web.ROUTES,*plugin_data_web.ROUTES,*plugin_web.ROUTES,*market_web.ROUTES,*share_web.ROUTES,*calendar_web.ROUTES,*outside_web.ROUTES,*progress_web.ROUTES,*preview_web.ROUTES,*find_web.ROUTES,Mount('/static',Revalidated(directory='static',bundles=True)),Mount('/client',ClientFiles(directory='client')),Mount('/',mcp.streamable_http_app())],lifespan=lifespan)

_NO_GZIP_PREFIXES=('/api/blob/','/api/project/','/api/offsite/','/app-icon/','/client/aihub-client.zip')
class _SelectiveGZip:
 """Apply GZipMiddleware(minimum_size=500) to text/JS/CSS/HTML/JSON routes while leaving binary blobs, ZIPs, offsite copies, icons, SSE (/mcp), and Range responses untouched."""
 def __init__(self,app):
  self.raw=app
  self.gzip=GZipMiddleware(app,minimum_size=500,compresslevel=6)
 async def __call__(self,scope,receive,send):
  if scope['type']!='http': return await self.raw(scope,receive,send)
  path=scope['path']
  if path=='/mcp' or path.startswith(_NO_GZIP_PREFIXES) or any(k==b'range' for k,_ in scope.get('headers') or ()):
   return await self.raw(scope,receive,send)
  return await self.gzip(scope,receive,send)

PORTAL_PAGES=('/','/classic','/sw.js')   # the portal's own pages, for a hub admin's browser (1.45.0)
ME_CLIENT=('/client/aihub-client.zip','/client/SETUP.md')   # 1.335.0: what everybody who signs in may download from their own page: the client without a key, and its guide
DOWNLOADS=('/api/blob/','/api/project/','/client/')   # a file, a project ZIP, the client: the portal's downloads, for a co-owner too
class Guard:
 """Every request passes here first: who is calling (portal token or client key), whether it may use this path and method, and the body cap."""
 def __init__(self,app): self.app=app
 async def __call__(self,scope,receive,send):
  if scope['type'] in ('http','websocket') and (label:=preview_web.own_host(scope)) is not None: return await preview_web.own_app(scope,receive,send,label)   # 1.246.0: the host an owner gave to opened previews alone: nothing of the hub answers there
  if scope['type'] in ('http','websocket') and (label:=online_site.own_name(scope)) is not None: return await online_site.site_app(scope,receive,send,label)   # 1.333.0: the host for pages that are online: they answer there, and nothing of the hub
  if scope['type']!='http' or scope['path']=='/healthz': return await self.app(scope,receive,send)
  headers=dict(scope['headers']); path=scope['path']
  if demo.on() and not demo_path(path): return await JSONResponse({'error':demo.REFUSED},status_code=404)(scope,receive,send)   # 1.125.0: the demo hub has no sign-in, setup, connector, chat, webhook or share pages
  if path=='/share-note' and scope['method'] in ('GET','POST'):   # 1.292.0: something shared to the installed app before its service worker was there: say so on the page. Nothing of it is read or kept
   return await Response(status_code=303,headers={'Location':'./#notes/missed','Cache-Control':'no-store'})(scope,receive,send)
  call=scope['aihub_call']=audit_web.Call(scope)   # the audit trail's view of this request (hubweb/audit_web.py)
  wire=store.transport_cached() or await run_in_threadpool(store.transport_settings)   # 1.102.0: plain HTTP and HSTS (hubweb/transport.py)
  hsts=wire[1] and transport.is_https(scope,headers)
  async def sent(message):
   if message['type']=='http.response.start':
    call.status=message['status']
    if hsts: message=transport.with_hsts(message)
   await send(message)
  if preview_web.is_preview(path):   # 1.246.0: an opened preview's page, proven by the address one person's press made (hubstore/preview_open.py), never by the portal's token, a session or a key
   scope['web_admin']=False; scope['device_id']=None; scope['person']=None; call.throttle=True   # wrong addresses are capped per address; a working one lifts it
   await self.app(scope,receive,sent)
   if call.op and not call.handled: await run_in_threadpool(audit_web.finish,call,path)
   return
  if plugin_web.is_plugin(path):   # 1.310.0: a file of a plugin's screen, proven by the day's address of that plugin (hubstore/plugin_app.py), never by the portal's token, a session or a key
   scope['web_admin']=False; scope['device_id']=None; scope['person']=None; call.throttle=True   # wrong addresses are capped per address; a working one lifts it
   await self.app(scope,receive,sent)
   if call.op and not call.handled: await run_in_threadpool(audit_web.finish,call,plugin_web.AT)   # never the path: it holds the token
   return
  if oauth_web.is_public(path):  # OAuth discovery, registration, sign-in and token endpoints: public, each protected by its own sign-in or PKCE, never by the portal's web token
   scope['web_admin']=False; scope['device_id']=None; call.throttle=True   # anyone can call these: what they record is capped per address
   await self.app(scope,receive,sent)
   if call.op: await run_in_threadpool(audit_web.finish,call,path)
   return
  if chat_web.is_chat(path):   # 1.59.0: Slack's and Teams' requests, each proven by its app's own signature (hubstore/chat_actions.py), never by the portal's token, a session or a key
   scope['web_admin']=False; scope['device_id']=None; scope['person']=None; call.throttle=True   # refused calls are capped per address; a good signature lifts it
   await self.app(scope,receive,sent)
   if call.op and not call.handled: await run_in_threadpool(audit_web.finish,call,path)
   return
  if scim_web.is_scim(path):   # 1.46.0: the identity provider's provisioning (SCIM), protected by its own provisioning token, never by the portal's or a computer's
   scope['web_admin']=False; scope['device_id']=None; scope['person']=None; call.throttle=True   # refused calls are capped per address; a good token lifts it
   await self.app(scope,receive,sent)
   if call.op and not call.handled: await run_in_threadpool(audit_web.finish,call,path)
   return
  if tracker_web.is_tracker(path):   # 1.66.0: Jira's and Linear's webhooks, each proven by the link's signing secret (hubstore/trackers.py), never by the portal's token, a session or a key
   scope['web_admin']=False; scope['device_id']=None; scope['person']=None; call.throttle=True   # refused calls are capped per address; a good signature lifts it
   await self.app(scope,receive,sent)
   if call.op and not call.handled: await run_in_threadpool(audit_web.finish,call,path)
   return
  if desktop_web.is_desktop(path):   # 1.111.0: the desktop app fetching its alerts, proven by its own alert token (hubstore/notify_desktop.py), never by the portal's token, a session or a computer's key
   scope['web_admin']=False; scope['device_id']=None; scope['person']=None; call.throttle=True   # refused calls are capped per address; a good token lifts it
   await self.app(scope,receive,sent)
   if call.op and not call.handled: await run_in_threadpool(audit_web.finish,call,path)
   return
  if plugin_data_web.is_plugin_data(path):   # 1.113.0: a data collector plugin reading, proven by its plugin's read key (hubstore/plugin_data.py), never by the portal's token, a session or a computer's key
   scope['web_admin']=False; scope['device_id']=None; scope['person']=None; call.throttle=True   # refused calls are capped per address; a good key lifts it
   await self.app(scope,receive,sent)
   if call.op and not call.handled: await run_in_threadpool(audit_web.finish,call,path)
   return
  if market_web.is_market(path):   # 1.138.0: another hub reading this hub's marketplace or sending it a review, proven by a feed key (hubstore/marketplace.py), never by the portal's token, a session or a computer's key
   scope['web_admin']=False; scope['device_id']=None; scope['person']=None; call.throttle=True   # refused calls are capped per address; a good key lifts it
   await self.app(scope,receive,sent)
   if call.op and not call.handled: await run_in_threadpool(audit_web.finish,call,path)
   return
  if share_web.is_share(path):   # 1.116.0: a read-only share link's page, proven by the link's own token (hubstore/share_links.py), never by the portal's token, a session or a computer's key
   scope['web_admin']=False; scope['device_id']=None; scope['person']=None; call.throttle=True   # wrong links are capped per address; a working one lifts it
   await self.app(scope,receive,sent)
   if call.op and not call.handled: await run_in_threadpool(audit_web.finish,call,path)
   return
  if calendar_web.is_calendar(path):   # 1.255.0: a calendar app reading an owner's calendar feed, proven by the feed's own token (hubstore/calendar_feed.py), never by the portal's token, a session or a computer's key
   scope['web_admin']=False; scope['device_id']=None; scope['person']=None; call.throttle=True   # wrong addresses are capped per address; a working one lifts it
   await self.app(scope,receive,sent)
   if call.op and not call.handled: await run_in_threadpool(audit_web.finish,call,'/remote/calendar/')   # never the path: it holds the token
   return
  if progress_web.is_progress(path):   # 1.260.0: a progress page for someone without an account, proven by the page's own token (hubstore/progress_pages.py), never by the portal's token, a session or a computer's key
   scope['web_admin']=False; scope['device_id']=None; scope['person']=None; call.throttle=True   # wrong addresses are capped per address; a working one lifts it
   await self.app(scope,receive,sent)
   if call.op and not call.handled: await run_in_threadpool(audit_web.finish,call,'/remote/progress/')   # never the path: it holds the token
   return
  if outside_web.is_outside(path):   # 1.261.0: a script or a service that starts work an owner prepared, proven by the address's own token or signature (hubstore/outside.py), never by the portal's token, a session or a computer's key
   scope['web_admin']=False; scope['device_id']=None; scope['person']=None; call.throttle=True   # wrong addresses are capped per address; a working one lifts it
   await self.app(scope,receive,sent)
   if call.op and not call.handled: await run_in_threadpool(audit_web.finish,call,'/remote/in/')   # never the path: it holds the token
   return
  if admin_api_web.is_admin_api(path):   # 1.65.0: the admin API and metrics, protected by an admin API key (aia_...), never by the portal's token, a session or a computer's key
   scope['web_admin']=False; scope['device_id']=None; scope['person']=None; call.throttle=True   # refused calls are capped per address; a good key lifts it
   await self.app(scope,receive,sent)
   if call.op and not call.handled: await run_in_threadpool(audit_web.finish,call,path)
   return
  is_static=scope['method'] in ('GET','HEAD') and (path.startswith(('/static/','/app-icon/')) or path in ('/manifest.webmanifest','/sw.js'))
  auth=headers.get(b'authorization',b'').decode('utf-8','replace')
  token=auth[7:] if auth[:7].lower()=='bearer ' else ''   # another scheme (SWAG's Basic) is no key at all
  token_is_web=secrets.compare_digest(token.encode(),WEB_TOKEN.encode())  # bytes: compare_digest rejects non-ASCII text
  web=fresh=by_session=False
  if token_is_web or not token:
   cached=portal_login.web_auth_cached(headers,token_is_web)
   web,fresh,by_session=cached if cached is not None else await run_in_threadpool(portal_login.web_auth,headers,token_is_web)
  glass=(not is_static) and by_session and await run_in_threadpool(store.break_glass_session,portal_login.cookie_value(headers))   # 1.45.0: signed in with the break-glass code
  if glass: call.key_label='Break-glass account'
  person=await run_in_threadpool(sso_web.person_auth,headers) if not web and (token_is_web or not token) else None   # 1.44.0: a person signed in with team sign-in (behind the proxy, which adds the web token it no longer honours)
  visitor=demo.on() and not web and not token and not person   # 1.125.0: anyone who opens the demo hub without a key: the portal with the demo's list of calls (hubstore/demo.py)
  if visitor: call.key_label='Demo visitor'
  if person and path=='/' and scope['method']=='GET' and not person.get('admin'):   # their page, not the owner's portal (a hub admin's is the portal, 1.45.0)
   return await Response(status_code=302,headers={'Location':oauth_store.ISSUER+sso_web.ME,'Cache-Control':'no-store'})(scope,receive,send)
  device=None
  target=await run_in_threadpool(first_run.entry) if not web and not token and not person and not visitor and path in ('/',sso_web.ME,'/static/preview.html','/static/plugin.html') and scope['method']=='GET' else None   # first-run setup, or the sign-in page
  if target:
   # 1.72.0: a small script goes to the sign-in page and keeps the place after the # (an alert's Allow link), which never reaches the hub; without scripts the refresh does
   return await HTMLResponse(f'<!doctype html><meta charset="utf-8"><noscript><meta http-equiv="refresh" content="0;url={target}"></noscript><title>Sign in</title><a id="sign-in" href="{target}">Sign in</a><script src="{oauth_store.PREFIX}/oauth/assets/keep-place.js"></script>',status_code=401,headers={'Cache-Control':'no-store','Content-Security-Policy':"default-src 'none'; script-src 'self'; frame-ancestors 'none'; base-uri 'none'",'X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY','Referrer-Policy':'no-referrer'})(scope,receive,send)
  if person:
   device=person['key']
   if person['refused'] and (path=='/api/rpc' or path.startswith(DOWNLOADS)):   # the stop switch, or the owner paused this person's portal key
    call.key=device; await run_in_threadpool(audit_web.request_refused,call,path,person['refused'])
    return await JSONResponse({'error':person['refused']},status_code=403)(scope,receive,send)
  elif not web and not visitor:
   device,status,message,agent_key=await run_in_threadpool(store.token_auth_full,token,headers.get(b'x-aihub-fingerprint',b'').decode('ascii','replace').strip().lower())
   call.agent=agent_key or ''   # 1.115.0: an agent's own key names the agent (hubstore/agent_keys.py)
   if device is None:
    if token and not token_is_web: await run_in_threadpool(audit_web.key_refused,call,token,status,message,path)   # a key was presented and turned away
    challenge={'WWW-Authenticate':f'Bearer resource_metadata="{oauth_store.ISSUER}/.well-known/oauth-protected-resource"'} if path=='/mcp' and status==401 else {}
    return await JSONResponse({'error':message},status_code=status,headers=challenge)(scope,receive,send)
  call.key=device or ('web' if web else 'demo-visitor' if visitor else '')
  if device and not person and not web and wire[0]!='allow' and transport.is_plain(scope,headers):   # 1.102.0: a key that crossed the network unencrypted
   if wire[0]=='refuse':
    await run_in_threadpool(audit_web.request_refused,call,path,transport.REFUSED)
    return await JSONResponse({'error':transport.REFUSED},status_code=403)(scope,receive,sent)
   await run_in_threadpool(store.transport_record,device,call.address)
  if device and not person and not web:   # 1.49.0: a key used from a network it had not used before raises the networks alert (hubstore/key_networks.py)
   net,shown=store.key_network_of(call.address,headers.get(b'cf-connecting-ip',b'').decode('ascii','replace'))
   if net and not store.key_network_known(device,net): await run_in_threadpool(store.key_network_seen,device,net,shown,call.address)
   client=scope.get('client'); ip=store.key_request_ip(client[0] if client else '',headers.get(b'x-real-ip',b'').decode('ascii','replace').strip(),headers.get(b'cf-connecting-ip',b'').decode('ascii','replace').strip())
   limited=store.key_nets_on()   # 1.51.0: where a key may be used from (hubstore/key_hygiene.py); None when its short cache is stale
   if limited is None: limited=await run_in_threadpool(store.key_nets_load)
   if limited:
    why=await run_in_threadpool(store.key_net_refusal,device,ip)
    if why:
     await run_in_threadpool(audit_web.request_refused,call,path,why)
     return await JSONResponse({'error':why},status_code=403)(scope,receive,send)
   if store.key_use_due(device,ip): await run_in_threadpool(store.key_use_seen,device,ip)   # 1.51.0: each key's last use, at most once a minute per key and address
  refused=self.refusal(scope,headers,path,web,device,person,visitor)
  if refused:
   await run_in_threadpool(audit_web.request_refused,call,path,_why(refused))
   return await refused(scope,receive,send)
  if person and person.get('admin')=='owner' and path.startswith(DOWNLOADS): device=None   # a co-owner downloads as the portal does (1.45.0)
  scope['agent_key']=call.agent if device and not person and not web else ''
  signed=headers.get(b'x-aihub-signature',b'')   # 1.128.0: a computer's signature on its request; its body is hashed as it is read (hubstore/provenance.py)
  if signed and device and not person and not web and scope['method']=='POST':
   call.sig=signed.decode('ascii','replace')[:store.PV_HEADER_MAX+1]; call.body=hashlib.sha256()
  scope['web_admin']=web or visitor; scope['demo_visitor']=visitor; scope['device_id']=device; scope['web_session']=by_session; scope['web_fresh']=fresh; scope['person']=person; scope['break_glass']=bool(glass)
  declared=headers.get(b'content-length',b'')
  cap=await self.body_cap(scope,path,declared)
  if visitor: cap=min(cap if cap is not None else MAX_BODY,demo.VISITOR_BODY)
  scope['body_cap']=cap
  if cap is not None and declared.isdigit() and int(declared)>cap: return await too_large(cap)(scope,receive,send)  # refuse before reading a byte
  size=0
  async def bounded_receive():
   nonlocal size
   msg=await receive(); size+=len(msg.get('body',b''))
   if call.body is not None: call.body.update(msg.get('body',b''))
   if cap is not None and size>cap: raise BodyTooLarge()  # backstop for chunked bodies that do not declare a length; the handlers turn it into a 413
   return msg
  held=BODIES.size(declared.decode('ascii','replace'),cap,b'chunked' in headers.get(b'transfer-encoding',b'').lower()) if scope['method'] in ('POST','PUT','PATCH') else 0
  if not await BODIES.acquire(held): return await busy_bodies(BODIES.wait)(scope,receive,send)   # before reading a byte of it
  try: await self.app(scope,bounded_receive,sent)
  finally: BODIES.release(held)
  if not call.handled and (call.op or call.status in (401,403)): await run_in_threadpool(audit_web.finish,call,path)
 @staticmethod
 def refusal(scope,headers,path,web,device=None,person=None,visitor=False):
  """The 403 answer for a request this caller may not make, or None. person: a person's browser session (team sign-in, hubweb/sso_web.py).
  visitor: someone with no key on the demo hub (1.125.0): the portal's pages and downloads, and /api/rpc, whose calls rpc checks."""
  if (web or person or visitor) and scope['method'] not in ('GET','HEAD','OPTIONS'):  # every state-changing method, not only POST
   if headers.get(b'x-ai-request')!=b'1' or headers.get(b'origin',b'').decode()!=ORIGIN:
    return JSONResponse({'error':'Invalid web request origin'},status_code=403)
  if visitor:
   if scope['method'] in ('GET','HEAD') and (path in PORTAL_PAGES or path=='/manifest.webmanifest' or path.startswith(('/static/','/app-icon/','/api/blob/','/api/project/','/client/'))): return None
   if path=='/api/rpc' and scope['method']=='POST': return None
   return JSONResponse({'error':demo.REFUSED},status_code=403)
  if person:   # their own page, its files, and /api/rpc: never the owner's portal, /mcp, blobs or downloads
   if (scope['method'] in ('GET','HEAD') and (path in (sso_web.ME,'/manifest.webmanifest','/sw.js',*ME_CLIENT) or path.startswith(('/static/','/app-icon/')))) or (path=='/api/rpc' and scope['method']=='POST'): return None   # /sw.js: their own alerts (1.49.0)
   # 1.45.0: a hub admin also gets the portal's pages (its calls are checked against their role in rpc), and downloads of projects/blobs
   # they may read (checked per key in project_zip and blob_get); a co-owner gets all portal downloads and blob uploads
   if person.get('admin'):
    if scope['method'] in ('GET','HEAD') and (path in PORTAL_PAGES or path.startswith(('/api/blob/','/api/project/')) or (person['admin']=='owner' and path.startswith('/client/'))): return None
    if person['admin']=='owner' and scope['method']=='PUT' and path.startswith('/api/blob/'): return None
   return JSONResponse({'error':'Not available with team sign-in: use your page'},status_code=403)
  if oauth_store.is_connector(device) and path!='/mcp': return JSONResponse({'error':'This key is a connector key and may only use /mcp'},status_code=403)
  if not web and path not in ('/mcp','/api/rpc','/api/client-plugin') and not path.startswith(('/api/blob/','/api/offsite/','/api/preview-line/','/api/find-line/')):
   return Response(status_code=403)
  return None
 @staticmethod
 async def body_cap(scope,path,declared):
  """MAX_BODY, or None (no cap) for a blob staged for a project the portal exempted from the file-size limits: the blob handler applies that project's own rule."""
  if scope['method']=='PUT' and path.startswith('/api/blob/') and (not declared.isdigit() or int(declared)>MAX_BODY):
   project=urllib.parse.parse_qs(scope.get('query_string',b'').decode('ascii','replace')).get('project',[''])[0]
   if project and await run_in_threadpool(store.upload_limit,project) is None: return None
  return MAX_BODY
DEMO_PREFIXES=('/static/','/app-icon/','/api/blob/','/api/project/','/client/','/mcp/')
def demo_path(path):
 """A path the demo hub serves (1.125.0): the portal and its files and downloads, /api/rpc, and /mcp for a key the operator made."""
 return path in PORTAL_PAGES or path in ('/manifest.webmanifest','/api/rpc','/api/client-plugin','/mcp') or path.startswith(DEMO_PREFIXES)
def _why(response):
 """The reason a refusal gives (its JSON error), for the audit trail."""
 try: return json.loads(response.body).get('error') or 'Not allowed'
 except (ValueError,AttributeError): return 'Not allowed on this path'
admin_api_web.VERSION[0]=VERSION
app=http_metrics.Counted(Guard(_SelectiveGZip(inner)))   # 1.65.0: Counted times every answer for the metrics endpoint
