"""MCP tools added in hub 1.54.0 (hubstore/usage_cost.py): report_usage, so an agent the AI Hub client does not watch can report the tokens it
used, and usage_mine, its key's own tokens, cost and budgets this month. The key is the calling one (the hub sets it from the request, never the
caller). The view, prices, budgets and quotas are the owner's, in the portal, so they are not tools."""
from mcp.server.fastmcp import Context

import store
from hubweb.mcp_tools import _caller

def _key(ctx,op,args=None):
 who=_caller(ctx)
 if not who or who=='web': raise ValueError(f'{op} is for a client or connector key')
 store.authorize(who,op,args or {})
 return who
def report_usage(input_tokens: int,output_tokens: int,model: str='',cache_read_tokens: int=0,cache_write_tokens: int=0,cost_usd: float | None=None,
                 project_id: str='',agent: str='',session: str='',event_id: str='',handoff: str='',seq: int=0,final: bool=False,ctx: Context=None):
 """Report the tokens your model calls used, for the hub's Usage and cost view and its budgets: input and output tokens, cache reads and
 writes, the model's name, and cost_usd when you know what it cost (otherwise the hub prices it from its price list). Call only when your
 runtime or harness provides exact token counts — never estimate. project_id: the project the work was for, when there is one. event_id: send
 the same id again to replace an earlier report (a running total) instead of adding to it. Agents the AI Hub client watches (Claude Code,
 Codex) are reported by the client already: do not report them twice. handoff: the board hand-off this work was for, so the cost ledger can
 settle that attempt; seq: higher for a correction of the same event_id; final: true on the last report for that hand-off."""
 who=_key(ctx,'usage_tokens_report',{'project_id':project_id} if project_id else {})
 return store.usage_report_one(who,input_tokens,output_tokens,model,cache_read_tokens,cache_write_tokens,cost_usd,project_id,agent,session,event_id,handoff,seq,final)
def usage_mine(month: str='',ctx: Context=None):
 who=_key(ctx,'usage_mine')
 return store.usage_mine(who,month)
usage_mine.__doc__=store.usage_mine.__doc__
def register(mcp):
 mcp.tool()(report_usage); mcp.tool()(usage_mine)
