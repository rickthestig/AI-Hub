"""The operations of Find anything, replace everywhere (hub 1.300.0; hubstore/find_files.py, docs/find-and-replace.md).

ADMIN: reads for the portal, none for a key and no MCP tool; reading is not audited. file_names, text_find, text_replace_plan and recent_check are for every hub admin role, each for the
projects they may read (server.py passes _actor); search_narrow is the owners', as search_everything. A replacement is saved by patch_files or propose_change, which have their own rules.
A visitor to the try-it demo hub may read too."""
import store
from hubstore import demo as _demo

ADMIN={f.__name__:f for f in (store.file_names,store.text_find,store.text_replace_plan,store.recent_check,store.search_narrow)}
UNAUDITED=tuple(ADMIN)
_demo.VISITOR_READS=_demo.VISITOR_READS|frozenset(ADMIN); _demo.VISITOR_OPS=_demo.VISITOR_OPS|frozenset(ADMIN)
