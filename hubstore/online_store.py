"""Where pages that were put online are kept (hub 1.333.0; hubstore/online_pages.py puts them there, hubweb/online_site.py answers, docs/put-it-online.md). Loaded early,
since the triggers that keep a copy of what a legal hold covers (hubstore/data_rules.py) name the table, and a project's deletion (hubstore/revisions.py) cleans it.

- online_pages: a row per page. name: its address is https://<name>.<the hub's host for pages>. files: {path as the address has it: {hash, size, type}}, start among
  them. hosts: the other sites it may load from. off: taken down. put: when these files went online; first: when the page was made. version: goes up with every change.
- online_files: the bytes, a copy of the page's own, so a page stays as it was put online while the project moves on, is pruned or changes a file. gz: the same, packed.
New tables only; plain SQL (SQLite and PostgreSQL). An older hub answers none of it."""
import time
from hubstore.db import connect

_KEPT={}   # name -> (looked at, row or None): what the answering side remembers for a moment (hubstore/online_pages.on_find); every change here empties it
_HOLD=[0.0]   # until then nothing is remembered: a change is often said before its transaction ends, and a row read in between is the old one
_TURN=[0]    # counts those changes, so that a row read just before one is not remembered after it
def on_forget_kept(): _HOLD[0]=time.monotonic()+5; _TURN[0]+=1; _KEPT.clear()

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS online_pages(id TEXT PRIMARY KEY,project TEXT NOT NULL,name TEXT NOT NULL UNIQUE,start TEXT NOT NULL,root TEXT NOT NULL DEFAULT '',revision INTEGER NOT NULL,
  files TEXT NOT NULL,hosts TEXT NOT NULL DEFAULT '[]',size INTEGER NOT NULL DEFAULT 0,first REAL NOT NULL,put REAL NOT NULL,by TEXT NOT NULL DEFAULT '',expires REAL,off REAL,off_by TEXT NOT NULL DEFAULT '',
  views INTEGER NOT NULL DEFAULT 0,last_view REAL,day TEXT NOT NULL DEFAULT '',day_bytes INTEGER NOT NULL DEFAULT 0,version INTEGER NOT NULL DEFAULT 1);
 CREATE INDEX IF NOT EXISTS online_pages_project ON online_pages(project);
 CREATE TABLE IF NOT EXISTS online_files(page TEXT NOT NULL,hash TEXT NOT NULL,data BLOB NOT NULL,gz BLOB,PRIMARY KEY(page,hash));
 ''')

def on_forget(c,where,args):
 """Delete these pages with their files: their addresses answer nothing any more."""
 c.execute(f'DELETE FROM online_files WHERE page IN (SELECT id FROM online_pages WHERE {where})',args)
 n=c.execute(f'DELETE FROM online_pages WHERE {where}',args).rowcount; on_forget_kept(); return n
