"""What a person keeps while reading a change (hub 1.243.0): the tables of hubstore/review_guide.py (files marked as read) and
hubstore/review_notes.py (notes on a line). Made early, because deleting a project (hubstore/revisions.py) and the legal hold's copies
(hubstore/data_rules.py) name them.

- review_reads: one row per person, change and file, with the fingerprint of the file as it was read, so another version reads as changed.
- review_notes: a note on one or more lines of one file. draft until it is sent; both kinds keep the lines they were written on and the ones
  around them, to find the place again in a newer version.
account is the person's id, or ':hub' for the hub's own account (hubstore/accounts.py). Both go with their project, their person, and after a
while by themselves (review_tidy)."""
from hubstore.db import connect
from hubstore.holds import HELD_PROJECTS, HELD_USERS

RVW_READ_DAYS=90; RVW_SENT_DAYS=90; RVW_DRAFT_DAYS=365
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS review_reads(account TEXT NOT NULL,scope TEXT NOT NULL,path TEXT NOT NULL,sig TEXT NOT NULL,project TEXT NOT NULL DEFAULT '',
  at REAL NOT NULL,PRIMARY KEY(account,scope,path));
 CREATE TABLE IF NOT EXISTS review_notes(id TEXT PRIMARY KEY,account TEXT NOT NULL,scope TEXT NOT NULL,project TEXT NOT NULL DEFAULT '',path TEXT NOT NULL,
  side TEXT NOT NULL DEFAULT 'new',line INTEGER NOT NULL,lines INTEGER NOT NULL DEFAULT 1,quote TEXT NOT NULL DEFAULT '[]',above TEXT NOT NULL DEFAULT '[]',
  below TEXT NOT NULL DEFAULT '[]',note TEXT NOT NULL,version TEXT NOT NULL DEFAULT '',state TEXT NOT NULL DEFAULT 'draft',sent REAL NOT NULL DEFAULT 0,
  sent_to TEXT NOT NULL DEFAULT '',sent_version TEXT NOT NULL DEFAULT '',board_task TEXT NOT NULL DEFAULT '',created REAL NOT NULL,updated REAL NOT NULL);
 CREATE INDEX IF NOT EXISTS review_notes_who ON review_notes(account,project,scope);
 CREATE INDEX IF NOT EXISTS review_reads_project ON review_reads(project);
 ''')
def review_tidy(c,now):
 """Marks nobody renewed in 90 days, notes sent 90 days ago and drafts nobody touched in a year go (hubstore/data_rules.py runs it hourly); what
 a legal hold covers stays."""
 held=f'AND project NOT IN {HELD_PROJECTS} AND account NOT IN {HELD_USERS}'
 c.execute(f'DELETE FROM review_reads WHERE at<? {held}',(now-RVW_READ_DAYS*86400,))
 c.execute(f"DELETE FROM review_notes WHERE state<>'draft' AND sent<? {held}",(now-RVW_SENT_DAYS*86400,))
 c.execute(f"DELETE FROM review_notes WHERE state='draft' AND updated<? {held}",(now-RVW_DRAFT_DAYS*86400,))
