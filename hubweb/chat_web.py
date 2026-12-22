"""Chat actions over HTTP (hub 1.59.0; what they do: hubstore/chat_actions.py; setup: docs/chat-and-webhooks.md).

  POST /chat/slack   Slack's slash command (/aihub) and its interactivity (the buttons on the waiting list), both at this one address
  POST /chat/teams   a Teams outgoing webhook's messages

Behind the bundled proxy they are https://<your hub>/ai/chat/slack and /ai/chat/teams, which need the proxy's /ai/chat/ block (it must pass the
Authorization header that Teams signs with, and add no login of its own). A public path in the Guard (server.py): never the portal's web
token, a person's session or a computer's key. Each request is proven by its app's own signature over the exact body, checked here before
anything is read from it; one that fails is a 401 recorded as a refused sign-in (chat_signature, capped per address, like the OAuth pages), and
an app that is off answers 404. Bodies are at most BODY_MAX. Slack waits three seconds: a slash command is answered at once, and a button's
answer goes to Slack's response_url after the 200 (only to https://hooks.slack.com/actions/...)."""
import sqlite3
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse, Response
from starlette.routing import Route
import store
from hubweb import audit_web

PREFIX='/chat'
BODY_MAX=64*1024
def is_chat(path): return path==PREFIX or path.startswith(PREFIX+'/')

class _TooBig(Exception): pass
async def _raw(request):
 size=0; parts=[]
 async for chunk in request.stream():
  size+=len(chunk)
  if size>BODY_MAX: raise _TooBig()
  parts.append(chunk)
 return b''.join(parts)
def _plain(text,status): return Response(text,status_code=status,media_type='text/plain; charset=utf-8',headers={'Cache-Control':'no-store'})

async def _handle(request,app,verify,answer):
 call=audit_web.of(request.scope)
 try: raw=await _raw(request)
 except _TooBig: return _plain('Too large',413)
 try: req=await run_in_threadpool(verify,raw,request.headers)
 except store.ChatRefused as e:
  if e.status in (401,400):
   audit_web.note(request,'chat_signature',f'{app} request',kind='sign-in'); audit_web.refuse(request,e.why)
  return _plain('Refused' if e.status==401 else e.why,e.status)
 except sqlite3.OperationalError as e: status,why,_=store.db_answer(e,'a chat request','The hub is busy: retry shortly'); return _plain(why,status)
 if req is None: return _plain('Not found',404)   # the app is off: as if there were nothing here
 if call: call.throttle=False; call.handled=True   # a good signature: what it does is recorded by hubstore/chat_actions.py
 address=call.address if call else ''
 try: return await answer(req,address)
 except sqlite3.OperationalError as e: return JSONResponse(_busy(app,store.db_answer(e,'a chat request','The hub is busy: try again in a moment.')[1]),headers={'Cache-Control':'no-store'})
def _busy(app,why):
 return {'response_type':'ephemeral','text':why} if app=='slack' else {'type':'message','text':why}

def _slack_verify(raw,headers): return store.chat_slack_verify(raw,headers.get('x-slack-request-timestamp',''),headers.get('x-slack-signature',''))
async def _slack_answer(req,address):
 body,follow=await run_in_threadpool(store.chat_slack_answer,req,address)
 task=BackgroundTask(store.chat_slack_follow,*follow) if follow else None
 if body is None: return Response(status_code=200,headers={'Cache-Control':'no-store'},background=task)
 return JSONResponse(body,headers={'Cache-Control':'no-store'},background=task)
async def slack(request): return await _handle(request,'slack',_slack_verify,_slack_answer)

def _teams_verify(raw,headers): return store.chat_teams_verify(raw,headers.get('authorization',''))
async def _teams_answer(req,address):
 return JSONResponse(await run_in_threadpool(store.chat_teams_answer,req,address),headers={'Cache-Control':'no-store'})
async def teams(request): return await _handle(request,'teams',_teams_verify,_teams_answer)

ROUTES=[Route(PREFIX+'/slack',slack,methods=['POST']),Route(PREFIX+'/teams',teams,methods=['POST'])]
