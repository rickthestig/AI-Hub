"""Where progress pages are kept (hub 1.260.0; hubstore/progress_pages.py makes and shows them, docs/progress-page.md). Loaded early, since the triggers that
keep a copy of what a legal hold covers (hubstore/data_rules.py) name the tables, and a project's deletion (hubstore/revisions.py) cleans them.

Not a kind of share link on purpose: a hub put back to an older version would open such a row as a share link and show every file of the project.
- progress_pages: a row per page. hash finds it, sealed gives an owner the address again. title and about are for the visitor, label is for the owners. off:
  turned off. updated: when a word or a state on the page last changed. picked: when an owner last chose the steps. version: goes up when an owner
  changes the title, the steps or what else the form holds, so two of them do not write over each other.
- progress_steps: what the visitor reads (words, written or approved by an owner), and whose state it follows: kind board (ref: a board item or task), person
  (ref: a task for a person) or hand (an owner sets the state). state: the last one shown. waits: '', you (the visitor) or other.
- progress_notes: what an owner wrote on where it stands.
No retention: they stay until an owner removes them or their project goes. New tables only; plain SQL (SQLite and PostgreSQL). An older hub opens none of it."""
from hubstore.db import connect

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS progress_pages(id TEXT PRIMARY KEY,project TEXT NOT NULL,hash TEXT NOT NULL UNIQUE,sealed TEXT NOT NULL DEFAULT '',title TEXT NOT NULL,
  about TEXT NOT NULL DEFAULT '',label TEXT NOT NULL DEFAULT '',made REAL NOT NULL,by TEXT NOT NULL DEFAULT '',expires REAL,off REAL,off_by TEXT NOT NULL DEFAULT '',
  views INTEGER NOT NULL DEFAULT 0,last_view REAL,updated REAL NOT NULL,picked REAL NOT NULL,version INTEGER NOT NULL DEFAULT 1);
 CREATE INDEX IF NOT EXISTS progress_pages_project ON progress_pages(project);
 CREATE TABLE IF NOT EXISTS progress_steps(id TEXT PRIMARY KEY,page TEXT NOT NULL,project TEXT NOT NULL,n INTEGER NOT NULL,words TEXT NOT NULL,kind TEXT NOT NULL,
  ref TEXT NOT NULL DEFAULT '',state TEXT NOT NULL DEFAULT 'todo',done_at REAL,waits TEXT NOT NULL DEFAULT '');
 CREATE INDEX IF NOT EXISTS progress_steps_page ON progress_steps(page,n);
 CREATE TABLE IF NOT EXISTS progress_notes(id TEXT PRIMARY KEY,page TEXT NOT NULL,project TEXT NOT NULL,at REAL NOT NULL,words TEXT NOT NULL);
 CREATE INDEX IF NOT EXISTS progress_notes_page ON progress_notes(page,at);
 ''')

def pp_forget(c,where,args):
 """Delete these pages with their steps and notes. What opens one goes first, so a copy kept for a legal hold never holds it."""
 c.execute(f"UPDATE progress_pages SET hash='gone:'||id,sealed='' WHERE {where}",args)
 for t in ('progress_steps','progress_notes'): c.execute(f'DELETE FROM {t} WHERE page IN (SELECT id FROM progress_pages WHERE {where})',args)
 return c.execute(f'DELETE FROM progress_pages WHERE {where}',args).rowcount
