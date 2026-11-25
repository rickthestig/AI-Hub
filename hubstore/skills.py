"""The shared skill store: publish, search, fetch, delete."""
import json, re, time
from hubstore.db import connect
from hubstore.formats import clean_path
from hubstore.lookups import _label
from hubstore.settings import MAX_SKILL_BYTES, MAX_SKILL_FILE, MAX_SKILL_FILES, NAME_RE

def _frontmatter(text):
 """Name and description from a SKILL.md header (--- key: value ---). Tolerates quotes and folded/indented descriptions; no YAML dependency."""
 lines=text.replace('\r\n','\n').lstrip('﻿').split('\n')
 if not lines or lines[0].strip()!='---': raise ValueError('SKILL.md must start with a --- frontmatter block containing name and description')
 try: end=lines.index('---',1)
 except ValueError: raise ValueError('SKILL.md frontmatter is not closed with ---') from None
 found={}; key=None
 for line in lines[1:end]:
  m=re.match(r'^([A-Za-z_-]+):\s*(.*)$',line)
  if m and not line.startswith((' ','\t')): key=m.group(1); v=m.group(2).strip(); found[key]='' if v in ('>','|','>-','|-') else v
  elif key in ('name','description') and line.startswith((' ','\t')): found[key]=(found[key]+' '+line.strip()).strip()
  elif line.strip() and not line.startswith((' ','\t')): key=None
 for k in ('name','description'):
  v=found.get(k,'')
  if len(v)>=2 and v[0]==v[-1] and v[0] in '"\'': found[k]=v[1:-1]
 if not found.get('name') or not found.get('description'): raise ValueError('SKILL.md frontmatter needs name and description')
 return found['name'],found['description']
def _skill_name(name):
 if not isinstance(name,str) or not NAME_RE.fullmatch(name) or name.startswith('.'): raise ValueError('Skill name must be 1-64 letters, digits, dot, dash or underscore')
 return name
def _skill_files(files):
 if not isinstance(files,dict) or not files: raise ValueError('files must map relative paths to text content')
 if len(files)>MAX_SKILL_FILES: raise ValueError(f'Limit: {MAX_SKILL_FILES} files per skill')
 total=0; seen=set()
 for path,text in files.items():
  clean_path(path)
  if not isinstance(text,str) or '\x00' in text: raise ValueError(f'{path}: skill files must be text')
  size=len(text.encode()); total+=size
  if size>MAX_SKILL_FILE: raise ValueError(f'{path}: limit {MAX_SKILL_FILE>>10} KiB per file')
  if path.casefold() in seen: raise ValueError('Case-colliding file paths are not supported')
  seen.add(path.casefold())
 if total>MAX_SKILL_BYTES: raise ValueError(f'Limit: {MAX_SKILL_BYTES>>20} MiB per skill')
 if 'SKILL.md' not in files: raise ValueError('A skill needs a SKILL.md at its top level')
 return files
def skill_publish(name: str,files: dict[str,str],changelog: str='',author: str=''):
 """Publish a skill (or a new version of one). Validates SKILL.md, stores the files, returns the new version. Identical content is not stored twice."""
 _skill_name(name); _skill_files(files)
 fm_name,description=_frontmatter(files['SKILL.md'])
 if fm_name!=name: raise ValueError(f"SKILL.md frontmatter name '{fm_name}' must equal the skill name '{name}'")
 if len(description)>1024 or not isinstance(changelog,str) or len(changelog)>2000: raise ValueError('Description is limited to 1024 characters and the changelog to 2000')
 if not isinstance(author,str) or not author: raise ValueError('Cannot determine who is publishing')
 blob=json.dumps(files,sort_keys=True)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); cur=c.execute('SELECT latest FROM skills WHERE name=?',(name,)).fetchone(); version=1
  if cur:
   last=c.execute('SELECT files FROM skill_versions WHERE name=? AND version=?',(name,cur[0])).fetchone()
   if last and last[0]==blob: return {'name':name,'version':cur[0],'unchanged':True}
   version=cur[0]+1
  now=time.time()
  c.execute('INSERT INTO skill_versions VALUES(?,?,?,?,?,?,?)',(name,version,now,author,changelog,description,blob))
  c.execute('INSERT INTO skills VALUES(?,?,?,?) ON CONFLICT(name) DO UPDATE SET description=excluded.description,latest=excluded.latest,updated=excluded.updated',(name,description,version,now))
 return {'name':name,'version':version,'files':len(files)}
def skill_search(query: str='',limit: int=20):
 """Find skills. Every word in `query` must appear in the skill's name, description or SKILL.md; name and description matches rank first. An empty query lists the newest skills."""
 words=[w for w in str(query).casefold().split() if w]; limit=max(1,min(int(limit),100)); hits=[]
 with connect() as c:
  for r in c.execute('SELECT s.name,s.description,s.latest,s.updated,v.author,v.files FROM skills s JOIN skill_versions v ON v.name=s.name AND v.version=s.latest ORDER BY s.updated DESC'):
   head=(r['name']+' '+r['description']).casefold(); files=json.loads(r['files']); body=files.get('SKILL.md','').casefold()
   if not all(w in head or w in body for w in words): continue
   score=sum((2 if w in r['name'].casefold() else 0)+(1 if w in head else 0) for w in words)
   hits.append((score,r['updated'],dict(name=r['name'],description=r['description'],version=r['latest'],author=_label(c,r['author']),updated=r['updated'],files=len(files))))
 hits.sort(key=lambda h:(-h[0],-h[1]))
 return [h[2] for h in hits[:limit]]
def skill_catalog():
 """Every skill, newest version first by name, without loading file contents. Feeds the web Skills tab."""
 with connect() as c:
  return [dict(name=r['name'],description=r['description'],version=r['latest'],author=_label(c,r['author']),updated=r['updated'],bytes=r['size'])
   for r in c.execute('SELECT s.name,s.description,s.latest,s.updated,v.author,length(v.files) AS size FROM skills s JOIN skill_versions v ON v.name=s.name AND v.version=s.latest ORDER BY s.name COLLATE NOCASE')]
def _skill_row(c,name,version):
 _skill_name(name)
 if version is None:
  s=c.execute('SELECT latest FROM skills WHERE name=?',(name,)).fetchone()
  if not s: raise ValueError('Skill not found')
  version=s[0]
 r=c.execute('SELECT * FROM skill_versions WHERE name=? AND version=?',(name,version)).fetchone()
 if not r: raise ValueError('Skill version not found')
 return r
def skill_get(name: str,version: int | None=None,include_files: bool=False):
 """Load a skill: its SKILL.md text, file list, author and version history. include_files=True also returns every file's text, so the skill can be used or installed in one call."""
 with connect() as c:
  r=_skill_row(c,name,version); files=json.loads(r['files'])
  out=dict(name=name,version=r['version'],author=_label(c,r['author']),created=r['created'],description=r['description'],changelog=r['changelog'],skill_md=files['SKILL.md'],
   files=[{'path':p,'bytes':len(t.encode())} for p,t in sorted(files.items())],
   versions=[{'version':v['version'],'author':_label(c,v['author']),'created':v['created'],'changelog':v['changelog']} for v in c.execute('SELECT version,author,created,changelog FROM skill_versions WHERE name=? ORDER BY version DESC LIMIT 50',(name,))])
  if include_files: out['contents']=files
  return out
def skill_read_file(name: str,path: str,version: int | None=None):
 """Read one file of a skill (a script or reference named in SKILL.md)."""
 with connect() as c: files=json.loads(_skill_row(c,name,version)['files'])
 if path not in files: raise ValueError('File not in this skill')
 return dict(name=name,path=path,text=files[path])
def skill_delete(name: str):
 """Admin: remove a skill and all its versions."""
 _skill_name(name)
 with connect() as c:
  if c.execute('DELETE FROM skills WHERE name=?',(name,)).rowcount!=1: raise ValueError('Skill not found')
  c.execute('DELETE FROM skill_versions WHERE name=?',(name,))
 return {'deleted':True}
