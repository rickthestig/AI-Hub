"""The operations of Tools and permissions (hub 1.279.0; hubstore/tool_list.py, static/js/tool-list.js, docs/tools-and-permissions.md).

ADMIN: the portal's, owners only (deny by default for the narrower admin roles): the list decides which programs start on their computers once somebody says yes
there. DEVICE: a computer reads its part of the list and says how it stands; refused to an agent's own key (server.py COMPUTER_ONLY). No MCP tool."""
import store
from hubstore import tool_list as tl
from hubstore.admins import _owner_actor, admin_name

def _by(actor): _owner_actor(actor); return admin_name(actor) if actor else ''
def tool_list(_actor=None):
 """Admin (portal), owners: the list of tool servers and rules for the agents on the hub account's computers, its versions, where each computer stands and, for
 computers that say so, which servers and rules each agent has there."""
 _by(_actor); return tl.tool_list_view()
def tool_list_set(servers: list,rules: list,expect: int,_actor=None):
 """Admin (portal), owners: save the list as a new version. servers: [{name, agents, computers (none: all), command and args and keys (names), or url and token
 (a name)}]; rules: [{kind: command, text, do} or {kind: tool, server, tool ('' for all), do}], do: allow, ask or never. expect: the version you changed. No
 computer applies it by itself: each waits for a yes there."""
 return tl.tool_list_set_of(_by(_actor),servers,rules,expect)
def tool_list_back(version: int,_actor=None):
 """Admin (portal), owners: make an earlier version the newest again."""
 return tl.tool_list_back_of(_by(_actor),version)
ADMIN={f.__name__:f for f in (tool_list,tool_list_set,tool_list_back)}
DEVICE=dict(tool_list_get=store.tool_list_get,tool_list_report=store.tool_list_report)
UNAUDITED=('tool_list','tool_list_get','tool_list_report')
