"""MCP tools added in hub 1.21.0: patch_files (change part of a file), upload_part (a large file in pieces), deploy_status and deploy_log (did a
save go live, and the whole log), memory_find (memories ranked by words) and brief_me (the context for a task in one call); hub 1.229.0 adds
memory_history (what a memory said before).
hubweb/mcp_tools.register adds them; the access rules are the same as for the older tools (store.authorize with the calling key)."""
import anyio
from mcp.server.fastmcp import Context

import store
from hubweb.clients import _noticed
from hubweb.mcp_tools import _caller, _guarded, _run

WAIT_MAX=45; WAIT_STEP=3
def patch_files(project_id: str,base_revision: int,summary: str,edits: list[dict],prompt: str='',next_steps: str='',model: str='',device: str='',event_id: str='',dry_run: bool=False,merge: bool=False,session: str='',ctx: Context=None):
 who=_caller(ctx)
 store.authorize(who,'patch_files',{'project_id':project_id,'edits':edits})
 out=store.patch_files(project_id,base_revision,summary,edits,prompt,next_steps,model,device,event_id,dry_run,merge,session,auth=who)
 if out.get('revision') and not out.get('duplicate'): store.state_after_save(project_id,out['revision'])   # living project state: merges pending notes when set to "on_save"
 return _noticed(out,who)
patch_files.__doc__=store.patch_files.__doc__
def upload_part(hash: str,part: int,parts: int,content_base64: str,session: str='',ctx: Context=None):
 who=_caller(ctx)
 store.authorize(who,'upload_part',{})
 return store.upload_part(who,hash,part,parts,content_base64,session)
upload_part.__doc__=store.upload_part.__doc__
async def deploy_status(project_id: str,revision: int | None=None,wait_seconds: float=0,ctx: Context=None):
 who=_caller(ctx)
 await _run(store.authorize,who,'deploy_status',{'project_id':project_id,'revision':revision})
 if isinstance(wait_seconds,bool) or not isinstance(wait_seconds,(int,float)): raise ValueError('wait_seconds must be a number')
 deadline=anyio.current_time()+max(0,min(float(wait_seconds),WAIT_MAX))
 while True:
  d=await _run(store.deploy_status,project_id,revision)
  if d['state'] not in ('waiting','deploying') or anyio.current_time()>=deadline: return d
  await anyio.sleep(min(WAIT_STEP,max(0.05,deadline-anyio.current_time())))
deploy_status.__doc__=store.deploy_status.__doc__+'\n wait_seconds (0 to 45) keeps asking while it is waiting or deploying; call again to keep waiting (a deploy can take several minutes).'
def register(mcp):
 for fn in (patch_files,upload_part,deploy_status): mcp.tool()(fn)
 for fn in (store.deploy_log,store.memory_find,store.brief_me,store.memory_history): mcp.tool()(_guarded(fn))
