"""Full-text index of current project files (SQLite FTS5) and the search operations; also creates the 1.9 tables."""
import json
from hubstore.db import connect, PG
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
def _readable_projects(c,auth):
 if not auth or auth=='web': return None
 from hubstore.access import _readable
 return _readable(c,auth)
# On PostgreSQL search_files is a plain table with a text-search index (hubstore/pgsql.py): every word must appear, as FTS5's "a" AND "b" asks.
def _pg_parts(words):
 from hubstore.pgsql import fts_document, fts_split
 doc=f"to_tsvector('simple', {fts_document(['body'])})"
 q='(' + ' && '.join([f"phraseto_tsquery('simple', {fts_split('?')})"]*len(words)) + ')'
 snip=("ts_headline('simple', f.body, x.q, 'StartSel=\"\",StopSel=\"\",MaxWords=16,MinWords=8,ShortWord=0,"
  "FragmentDelimiter=\" … \",MaxFragments=1') AS snippet")
 head=f"SELECT f.project,f.path,h.revision,{snip} FROM search_files f JOIN search_heads h ON h.project=f.project CROSS JOIN (SELECT {q} AS q) x"
 return head, f"{doc} @@ x.q", f"ts_rank({doc}, x.q) DESC"
def search_files(query: str, project_id: str='', limit: int=50, auth: str=''):
 """Search current UTF-8 project files up to 512 KiB for all the given words. Returns paths and matching excerpts."""
 words=query.replace('\0',' ').split()[:32]
 if not words: return []
 expression=' AND '.join('"'+w.replace('"','""')+'"' for w in words)
 lim=max(1,min(int(limit),200))
 if PG:
  head,match,order=_pg_parts(words)
  def q(where,args,tail=' LIMIT ?',extra=()):
   return c.execute(f"{head} WHERE {match}{where} ORDER BY {order}{tail}",(*words,*args,*extra))
 with connect() as c:
  mine=_readable_projects(c,auth)
  if mine is not None:
   if not mine or (project_id and project_id not in mine): return []
   if not project_id:
    if len(mine)<=500:
     ps=sorted(mine); marks=','.join('?'*len(ps))
     if PG: return [dict(row) for row in q(f' AND f.project IN ({marks})',ps,extra=(lim,))]
     return [dict(row) for row in c.execute(f"""
      SELECT f.project,f.path,h.revision,snippet(search_files,3,'','',' … ',16) AS snippet
      FROM search_files f JOIN search_heads h ON h.project=f.project
      WHERE search_files MATCH ? AND f.project IN ({marks}) ORDER BY rank LIMIT ?""",
      (expression,*ps,lim))]
    out=[]
    for row in (q('',(),tail='') if PG else c.execute("""
     SELECT f.project,f.path,h.revision,snippet(search_files,3,'','',' … ',16) AS snippet
     FROM search_files f JOIN search_heads h ON h.project=f.project
     WHERE search_files MATCH ? ORDER BY rank""",(expression,))):
     if row['project'] in mine:
      out.append(dict(row))
      if len(out)>=lim: break
    return out
  if PG: return [dict(row) for row in q(" AND (?='' OR f.project=?)",(project_id,project_id),extra=(lim,))]
  return [dict(row) for row in c.execute("""
   SELECT f.project,f.path,h.revision,snippet(search_files,3,'','',' … ',16) AS snippet
   FROM search_files f JOIN search_heads h ON h.project=f.project
   WHERE search_files MATCH ? AND (?='' OR f.project=?) ORDER BY rank LIMIT ?""",
   (expression,project_id,project_id,lim))]
def search_context(query: str,project_id: str='',limit: int=50,auth: str=''):
 """Search the summary, prompt and handoff notes of saved checkpoints (the 2000 most recent, or of one project if project_id is given). Every word of
 the query must appear. Each hit has the project, revision, a one-line summary and a `snippet` of the matching text; open the revision with get_project for the rest."""
 words=[w for w in str(query).casefold().split() if w] if isinstance(query,str) else []
 if not words: return []
 limit=max(1,min(int(limit),200)); result=[]
 with connect() as c:
  mine=_readable_projects(c,auth)
  if mine is not None:
   if not mine or (project_id and project_id not in mine): return []
   if not project_id and len(mine)<=500:
    ps=sorted(mine); marks=','.join('?'*len(ps))
    rows=c.execute(f"SELECT project,revision,created,metadata FROM checkpoints WHERE project IN ({marks}) ORDER BY created DESC LIMIT 2000",ps)
   elif not project_id:
    rows=(r for r in c.execute("SELECT project,revision,created,metadata FROM checkpoints ORDER BY created DESC") if r['project'] in mine)
   else:
    rows=c.execute("SELECT project,revision,created,metadata FROM checkpoints WHERE project=? ORDER BY created DESC LIMIT 2000",(project_id,))
  else:
   rows=c.execute("SELECT project,revision,created,metadata FROM checkpoints WHERE (?='' OR project=?) ORDER BY created DESC LIMIT 2000",(project_id,project_id))
  for r in rows:
   meta=json.loads(r['metadata'])
   text='\n'.join(str(meta.get(k,'')) for k in ('summary','prompt','next_steps','model','device','auth')); folded=text.casefold()
   if not all(w in folded for w in words): continue
   at=max(0,folded.find(words[0])-80) if len(folded)==len(text) else 0  # casefolding can change length; then start at the top
   result.append(dict(project=r['project'],revision=r['revision'],created=r['created'],metadata=_brief(meta),snippet=('…' if at else '')+_cut(' '.join(text[at:at+260].split()),240)))
   if len(result)==limit: break
 return result
