"""Search across everything: one query over projects, current files, checkpoint notes, memories (project and hub-wide), skills and handoffs
(projects handed between computers, and quick tasks with their replies). The portal's Projects search ("Everything") and Jump to use it.

It reads what the other areas already keep and adds no table. Every word of the query must appear (case does not matter) in a hit, except in
files, which use the full-text index (hubstore/search.py) and so match whole words. Each group is capped, newest or best first, and says how many
it left out, so a common word cannot flood the answer. Bodies are cut to a snippet around the first match: open the item for the rest."""
import json
from hubstore.db import connect
from hubstore.formats import _brief, _cut
from hubstore.lookups import _label
from hubstore.search import search_files
from hubstore.skills import skill_search

SEARCH_KINDS=('projects','files','notes','memories','skills','handoffs')
SEARCH_SCAN=2000          # newest checkpoints, quick tasks and handoffs looked at per search
SEARCH_SNIPPET=220

def _find_words(query):
 if not isinstance(query,str): raise ValueError('query must be text')
 words=[w for w in query.casefold().split() if w][:16]
 if not words or len(''.join(words))<2: raise ValueError('Type at least two letters to search')
 return words
def _find_all(text,words):
 folded=text.casefold()
 return all(w in folded for w in words)
def _find_snippet(text,words,width=SEARCH_SNIPPET):
 """A short piece of `text` around the first word found, on one line."""
 flat=' '.join(str(text or '').split())
 at=flat.casefold().find(words[0]) if len(flat.casefold())==len(flat) else -1   # casefolding can change length; then start at the top
 start=max(0,at-width//3) if at>=0 else 0
 return ('…' if start else '')+_cut(flat[start:start+width],width)
def _find_projects(c,words,limit):
 rows=c.execute('SELECT p.id,p.name,p.description,p.revision,p.updated,f.archived AS flag FROM projects p LEFT JOIN project_flags f ON f.project=p.id ORDER BY p.updated DESC').fetchall()
 hits=[r for r in rows if _find_all(r['id']+'\n'+r['name']+'\n'+r['description'],words)]
 hits.sort(key=lambda r:(not all(w in r['name'].casefold() for w in words),bool(r['flag']),-r['updated']))
 return len(hits),[dict(project=r['id'],name=r['name'],revision=r['revision'],updated=r['updated'],archived=bool(r['flag']),
  snippet=_find_snippet(r['description'],words) if r['description'] else '') for r in hits[:limit]]
def _find_names(c):
 return {r['id']:r['name'] for r in c.execute('SELECT id,name FROM projects')}
def _find_notes(c,words,limit,names):
 found=0; out=[]
 for r in c.execute('SELECT project,revision,created,metadata FROM checkpoints ORDER BY created DESC LIMIT ?',(SEARCH_SCAN,)):
  meta=json.loads(r['metadata'])
  text='\n'.join(str(meta.get(k,'')) for k in ('summary','prompt','next_steps'))
  if not _find_all(text,words): continue
  found+=1
  if len(out)<limit: out.append(dict(project=r['project'],name=names.get(r['project'],r['project']),revision=r['revision'],created=r['created'],
   summary=_brief(meta,160)['summary'],snippet=_find_snippet(text,words)))
 return found,out
def _find_memories(c,words,limit,names):
 rows=[dict(name=r['name'],body=r['body'],updated=r['updated'],hub_wide=True,project_id='',project_name='Hub-wide') for r in c.execute('SELECT name,body,updated FROM hub_memories')]
 rows+=[dict(name=r['name'],body=r['body'],updated=r['updated'],hub_wide=False,project_id=r['project'],project_name=names.get(r['project'],r['project']))
  for r in c.execute('SELECT project,name,body,updated FROM memories')]
 hits=[r for r in rows if _find_all(r['name']+'\n'+r['body'],words)]
 hits.sort(key=lambda r:(-sum(w in r['name'].casefold() for w in words),-(r['updated'] or 0)))
 return len(hits),[dict(name=r['name'],hub_wide=r['hub_wide'],project_id=r['project_id'],project_name=r['project_name'],updated=r['updated'],
  snippet=_find_snippet(r['body'],words)) for r in hits[:limit]]
def _find_handoffs(c,words,limit,names):
 hits=[]
 for r in c.execute('SELECT id,from_device,to_device,prompt,reply,detail,status,created,claimed_by FROM prompt_handoffs ORDER BY created DESC LIMIT ?',(SEARCH_SCAN,)):
  text=(r['prompt'] or '')+'\n'+(r['reply'] or '')+'\n'+(r['detail'] or '')
  if _find_all(text,words): hits.append(('prompt',r['created'],r,text))
 for r in c.execute('SELECT id,project,revision,from_device,to_device,note,agent,status,created,claimed_by FROM handoffs ORDER BY created DESC LIMIT ?',(SEARCH_SCAN,)):
  text=(r['note'] or '')+'\n'+names.get(r['project'],r['project'])+'\n'+(r['agent'] or '')
  if _find_all(text,words): hits.append(('project',r['created'],r,text))
 hits.sort(key=lambda h:-h[1])
 out=[]
 for kind,created,r,text in hits[:limit]:
  who=lambda d:'Web portal' if d=='web' else (_label(c,d) if d else '')
  item=dict(kind=kind,id=r['id'],status=r['status'],created=created,from_label=who(r['from_device']),snippet=_find_snippet(text,words))
  if kind=='prompt': item.update(prompt=_cut(' '.join((r['prompt'] or '').split()),160),answered=bool(r['reply']),taken_by=who(r['claimed_by']))
  else: item.update(project=r['project'],name=names.get(r['project'],r['project']),revision=r['revision'],taken_by=who(r['claimed_by']))
  out.append(item)
 return len(hits),out
def search_everything(query: str,limit: int=6,kinds: list | None=None):
 """Admin (portal): search projects, current files, checkpoint notes, memories, skills and handoffs at once. Every word of the query must
 appear in a hit (files match whole words through the full-text index). `kinds` limits it to some of: projects, files, notes, memories, skills,
 handoffs. Each group holds at most `limit` hits (1 to 25, default 6); `counts` says how many each group found (files and skills stop counting
 at 50). Returns {query, groups: {kind: [hit]}, counts: {kind: n}}."""
 words=_find_words(query)
 limit=max(1,min(int(limit),25))
 if kinds is None: kinds=list(SEARCH_KINDS)
 if not isinstance(kinds,list) or not kinds or any(k not in SEARCH_KINDS for k in kinds): raise ValueError('kinds must be a list of: '+', '.join(SEARCH_KINDS))
 groups={}; counts={}
 with connect() as c:
  names=_find_names(c)
  if 'projects' in kinds: counts['projects'],groups['projects']=_find_projects(c,words,limit)
  if 'notes' in kinds: counts['notes'],groups['notes']=_find_notes(c,words,limit,names)
  if 'memories' in kinds: counts['memories'],groups['memories']=_find_memories(c,words,limit,names)
  if 'handoffs' in kinds: counts['handoffs'],groups['handoffs']=_find_handoffs(c,words,limit,names)
 if 'files' in kinds:
  rows=search_files(' '.join(query.split()[:16]),'',50)
  counts['files']=len(rows); groups['files']=[dict(r,name=names.get(r['project'],r['project'])) for r in rows[:limit]]
 if 'skills' in kinds:
  plain=' '.join(w for w in query.split() if not w.casefold().startswith('tag:'))[:400]
  try: rows=skill_search(' '.join(query.split()[:16])[:400],50) if plain else []   # tag: words narrow it; tags alone would list the newest skills
  except ValueError: rows=[]   # an unknown tag: no skills, and the other groups still answer
  counts['skills']=len(rows); groups['skills']=[dict(name=r['name'],description=_cut(r['description'],200),version=r['version'],tags=r['tags'],uses=r['uses']) for r in rows[:limit]]
 return dict(query=' '.join(query.split()),groups={k:groups[k] for k in SEARCH_KINDS if k in groups},counts={k:counts[k] for k in SEARCH_KINDS if k in counts})
