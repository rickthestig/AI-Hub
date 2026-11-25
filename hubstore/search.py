"""Full-text index of current project files (SQLite FTS5) and the search operations; also creates the 1.9 tables."""
import json
from hubstore.db import connect
from hubstore.formats import _brief, _cut
from hubstore.settings import SEARCH_FILE_BYTES

def _index_files(c, project_id, revision, manifest):
 previous = dict(c.execute('SELECT path,hash FROM search_files WHERE project=?', (project_id,)))
 for path, old_hash in previous.items():
  if manifest.get(path) != old_hash:
   c.execute('DELETE FROM search_files WHERE project=? AND path=?', (project_id, path))
 for path, digest in manifest.items():
  if previous.get(path) == digest: continue
  row = c.execute('SELECT data FROM blobs WHERE hash=? AND length(data)<=?', (digest, SEARCH_FILE_BYTES)).fetchone()
  if row is None or b'\x00' in row[0]: continue
  try: body = row[0].decode('utf-8')
  except UnicodeDecodeError: continue
  c.execute('INSERT INTO search_files(project,path,hash,body) VALUES(?,?,?,?)', (project_id,path,digest,body))
 c.execute('INSERT OR REPLACE INTO search_heads VALUES(?,?)', (project_id,revision))
with connect() as c:
 c.executescript("""
 CREATE VIRTUAL TABLE IF NOT EXISTS search_files USING fts5(project UNINDEXED,path UNINDEXED,hash UNINDEXED,body);
 CREATE TABLE IF NOT EXISTS memories(project TEXT REFERENCES projects(id) ON DELETE CASCADE,name TEXT,body TEXT,updated REAL,PRIMARY KEY(project,name));
 CREATE TABLE IF NOT EXISTS retention(project TEXT PRIMARY KEY REFERENCES projects(id) ON DELETE CASCADE);
 CREATE TABLE IF NOT EXISTS usage_reports(device TEXT REFERENCES tokens(id) ON DELETE CASCADE,agent TEXT,observed REAL,resets REAL,PRIMARY KEY(device,agent));
 CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY,at REAL,actor TEXT,operation TEXT,target TEXT);
 CREATE TABLE IF NOT EXISTS search_heads(project TEXT PRIMARY KEY, revision INTEGER NOT NULL);
 """)
 c.execute('BEGIN IMMEDIATE')
 # Catch up after installation or a rollback to a version that did not maintain the index.
 c.execute('DELETE FROM search_files WHERE project NOT IN (SELECT id FROM projects)')
 c.execute('DELETE FROM search_heads WHERE project NOT IN (SELECT id FROM projects)')
 for row in c.execute("""SELECT p.id,p.revision,k.manifest FROM projects p JOIN checkpoints k
 ON k.project=p.id AND k.revision=p.revision LEFT JOIN search_heads h ON h.project=p.id
 WHERE h.revision IS NULL OR h.revision<>p.revision"""):
  _index_files(c,row[0],row[1],json.loads(row[2]))
def search_files(query: str, project_id: str='', limit: int=50):
 """Search current UTF-8 project files up to 512 KiB for all the given words. Returns paths and matching excerpts."""
 words=query.split()[:32]
 if not words: return []
 expression=' AND '.join('"'+w.replace('"','""')+'"' for w in words)
 with connect() as c:
  return [dict(row) for row in c.execute("""
   SELECT f.project,f.path,h.revision,snippet(search_files,3,'','',' … ',16) AS snippet
   FROM search_files f JOIN search_heads h ON h.project=f.project
   WHERE search_files MATCH ? AND (?='' OR f.project=?) ORDER BY rank LIMIT ?""",
   (expression,project_id,project_id,max(1,min(int(limit),200))))]
def search_context(query: str,project_id: str='',limit: int=50):
 """Search the summary, prompt and handoff notes of saved checkpoints (the 2000 most recent, or of one project if project_id is given). Every word of
 the query must appear. Each hit has the project, revision, a one-line summary and a `snippet` of the matching text; open the revision with get_project for the rest."""
 words=[w for w in str(query).casefold().split() if w] if isinstance(query,str) else []
 if not words: return []
 limit=max(1,min(int(limit),200)); result=[]
 with connect() as c:
  for r in c.execute("SELECT project,revision,created,metadata FROM checkpoints WHERE (?='' OR project=?) ORDER BY created DESC LIMIT 2000",(project_id,project_id)):
   meta=json.loads(r['metadata'])
   text='\n'.join(str(meta.get(k,'')) for k in ('summary','prompt','next_steps','model','device','auth')); folded=text.casefold()
   if not all(w in folded for w in words): continue
   at=max(0,folded.find(words[0])-80) if len(folded)==len(text) else 0  # casefolding can change length; then start at the top
   result.append(dict(project=r['project'],revision=r['revision'],created=r['created'],metadata=_brief(meta),snippet=('…' if at else '')+_cut(' '.join(text[at:at+260].split()),240)))
   if len(result)==limit: break
 return result
