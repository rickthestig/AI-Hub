"""MCP tools added in hub 1.29.0 (docs/design-teamwork.md, subtask 1): file_history, file_versions and changes_since, to pull only what changed,
and teamwork_settings. They are read tools with the same access rules as read_file (store.authorize with the calling key).
hubweb/mcp_tools.register adds them; read_file's start_line and line_count, and merge and session on patch_files, checkpoint, restore_revision and
upload_part, come with those tools."""
import store
from hubweb.mcp_tools import _guarded

def register(mcp):
 for fn in (store.file_history,store.file_versions,store.changes_since,store.teamwork_settings): mcp.tool()(_guarded(fn))
