"""MCP tools added in hub 1.310.0 (hubstore/plugin_calls.py, docs/plugin-api.md): what plugins keep in a project, for agents to search, read and, where
the plugin takes it, add to. Only plugins that are on, in the projects an owner picked for them, and only the collections their plugin.json opens to
agents. The key is the calling one (the hub sets it from the request, never the caller); its rights in the project are those of reading and saving."""
from mcp.server.fastmcp import Context

import store
from hubstore import plugin_calls as pc
from hubweb.mcp_tools import _caller

def plugin_data_search(project_id: str,query: str,plugin: str='',collection: str='',limit: int=10,ctx: Context=None):
 store.authorize(_caller(ctx),'plugin_data_search',{'project_id':project_id})
 return pc.plugin_data_search(project_id,query,plugin,collection,limit,_key=_caller(ctx))
plugin_data_search.__doc__=pc.plugin_data_search.__doc__
def plugin_data_get(project_id: str,plugin: str,collection: str,id: str='',prefix: str='',after: str='',limit: int=50,ctx: Context=None):
 store.authorize(_caller(ctx),'plugin_data_get',{'project_id':project_id})
 return pc.plugin_data_get(project_id,plugin,collection,id,prefix,after,limit,_key=_caller(ctx))
plugin_data_get.__doc__=pc.plugin_data_get.__doc__
def plugin_data_save(project_id: str,plugin: str,collection: str,id: str,value: dict,title: str='',text: str='',rev: int | None=None,ctx: Context=None):
 who=_caller(ctx); store.authorize(who,'plugin_item_save',{'project_id':project_id})
 return pc.plugin_item_save(project_id,plugin,collection,id,value,title,text,rev,_who=pc.pc_agent_name(who),_key=who)
plugin_data_save.__doc__=pc.plugin_item_save.__doc__
def register(mcp):
 for f in (plugin_data_search,plugin_data_get,plugin_data_save): mcp.tool()(f)
