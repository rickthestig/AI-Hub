"""Search across everything: one query over projects, current files, checkpoint notes, memories (project and hub-wide), skills and handoffs
(projects handed between computers, and quick tasks with their replies). The portal's Projects search ("Everything") and Jump to use it.

It reads what the other areas already keep and adds no table. Every word of the query must appear (case does not matter) in a hit, except in
files, which use the full-text index (hubstore/search.py) and so match whole words. Each group is capped, newest or best first, and says how many
it left out, so a common word cannot flood the answer. Bodies are cut to a snippet around the first match: open the item for the rest.

1.91.0: `ranked` puts the best hits of every group in one list, best first (_rank: words in the title count most, then the whole query as a
phrase, how often the words appear, how recent it is, and a small weight per kind), and history=True also searches the older versions of files
(group old_files): every file version kept in the newest checkpoints that is no longer the current one, read within a byte budget."""
import json, math, time
from hubstore.db import connect
from hubstore.formats import _brief, _cut
from hubstore.lookups import _label
from hubstore.search import search_files
from hubstore.skills import skill_search

SEARCH_KINDS=('projects','files','notes','memories','skills','handoffs')
HISTORY_KIND='old_files'   # older versions of files: searched only when asked (history=True, or named in kinds)
ALL_KINDS=SEARCH_KINDS+(HISTORY_KIND,)
SEARCH_SCAN=2000          # newest checkpoints, quick tasks and handoffs looked at per search
SEARCH_SNIPPET=220
SEARCH_TOP=20             # default length of the ranked list (at most 100)
HISTORY_VERSIONS=5000     # older file versions read per search, at most
HISTORY_BYTES=64*1024*1024   # and at most this many bytes of them
KIND_WEIGHT={'projects':1.15,'files':1.0,'memories':1.0,'skills':1.0,'notes':0.85,'handoffs':0.75,HISTORY_KIND:0.6}
RECENT_DAYS=30            # a hit this old gets half the recency bonus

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
def _rank(kind,words,title,body='',updated=None,now=None,extra=0.0):
 """One score for any hit, so hits of every kind can share one list. Words in the title count most (a title that is the query, or holds it as a
 phrase, more), then the query as a phrase in the body, then how often the words appear (log scale), then how recent it is (half the bonus
 every RECENT_DAYS days), times the kind's weight."""
 t=' '.join(str(title or '').casefold().split()); b=' '.join(str(body or '').casefold().split()); phrase=' '.join(words)
 score=3.0*sum(w in t for w in words)/len(words)
 if t==phrase or t.replace('-',' ').replace('_',' ')==phrase: score+=2.0
 elif len(words)>1 and phrase in t: score+=1.5
 elif len(words)>1 and phrase in b: score+=0.75
 score+=math.log1p(sum(min(b.count(w),20) for w in words))/2
 if updated: score+=0.5**(max(0.0,(now or time.time())-float(updated))/86400/RECENT_DAYS)
 return round((score+extra)*KIND_WEIGHT[kind],4)
# Each _find_* returns (how many matched, [(hit, score)] in the group's own order): the group shows the first `limit`, the ranked list takes from all.
def _find_projects(c,words,now):
 rows=c.execute('SELECT p.id,p.name,p.description,p.revision,p.updated,f.archived AS flag FROM projects p LEFT JOIN project_flags f ON f.project=p.id ORDER BY p.updated DESC').fetchall()
 hits=[r for r in rows if _find_all(r['id']+'\n'+r['name']+'\n'+r['description'],words)]
 hits.sort(key=lambda r:(not all(w in r['name'].casefold() for w in words),bool(r['flag']),-r['updated']))
 return len(hits),[(dict(project=r['id'],name=r['name'],revision=r['revision'],updated=r['updated'],archived=bool(r['flag']),
  snippet=_find_snippet(r['description'],words) if r['description'] else ''),
  _rank('projects',words,r['name'],r['id']+' '+r['description'],r['updated'],now)*(0.7 if r['flag'] else 1)) for r in hits]
def _find_names(c):
 return {r['id']:r['name'] for r in c.execute('SELECT id,name FROM projects')}
def _find_updated(c):
 return {r['id']:r['updated'] for r in c.execute('SELECT id,updated FROM projects')}
def _find_notes(c,words,names,now):
 out=[]
 for r in c.execute('SELECT project,revision,created,metadata FROM checkpoints ORDER BY created DESC LIMIT ?',(SEARCH_SCAN,)):
  meta=json.loads(r['metadata'])
  text='\n'.join(str(meta.get(k,'')) for k in ('summary','prompt','next_steps'))
  if not _find_all(text,words): continue
  summary=_brief(meta,160)['summary']
  out.append((dict(project=r['project'],name=names.get(r['project'],r['project']),revision=r['revision'],created=r['created'],
   summary=summary,snippet=_find_snippet(text,words)),_rank('notes',words,meta.get('summary',''),text,r['created'],now)))
 return len(out),out
def _find_memories(c,words,names,now):
 rows=[dict(name=r['name'],body=r['body'],updated=r['updated'],hub_wide=True,project_id='',project_name='Hub-wide') for r in c.execute('SELECT name,body,updated FROM hub_memories')]
 rows+=[dict(name=r['name'],body=r['body'],updated=r['updated'],hub_wide=False,project_id=r['project'],project_name=names.get(r['project'],r['project']))
  for r in c.execute('SELECT project,name,body,updated FROM memories')]
 hits=[r for r in rows if _find_all(r['name']+'\n'+r['body'],words)]
 hits.sort(key=lambda r:(-sum(w in r['name'].casefold() for w in words),-(r['updated'] or 0)))
 return len(hits),[(dict(name=r['name'],hub_wide=r['hub_wide'],project_id=r['project_id'],project_name=r['project_name'],updated=r['updated'],
  snippet=_find_snippet(r['body'],words)),_rank('memories',words,r['name'],r['body'],r['updated'],now)) for r in hits]
def _find_handoffs(c,words,names,now):
 hits=[]
 for r in c.execute('SELECT id,from_device,to_device,prompt,reply,detail,status,created,claimed_by FROM prompt_handoffs ORDER BY created DESC LIMIT ?',(SEARCH_SCAN,)):
  text=(r['prompt'] or '')+'\n'+(r['reply'] or '')+'\n'+(r['detail'] or '')
  if _find_all(text,words): hits.append(('prompt',r['created'],r,text))
 for r in c.execute('SELECT id,project,revision,from_device,to_device,note,agent,status,created,claimed_by FROM handoffs ORDER BY created DESC LIMIT ?',(SEARCH_SCAN,)):
  text=(r['note'] or '')+'\n'+names.get(r['project'],r['project'])+'\n'+(r['agent'] or '')
  if _find_all(text,words): hits.append(('project',r['created'],r,text))
 hits.sort(key=lambda h:-h[1])
 out=[]; who=lambda d:'Web portal' if d=='web' else (_label(c,d) if d else '')
 for kind,created,r,text in hits:
  item=dict(kind=kind,id=r['id'],status=r['status'],created=created,from_label=who(r['from_device']),snippet=_find_snippet(text,words))
  if kind=='prompt': item.update(prompt=_cut(' '.join((r['prompt'] or '').split()),160),answered=bool(r['reply']),taken_by=who(r['claimed_by']))
  else: item.update(project=r['project'],name=names.get(r['project'],r['project']),revision=r['revision'],taken_by=who(r['claimed_by']))
  out.append((item,_rank('handoffs',words,r['prompt'] if kind=='prompt' else r['note'],text,created,now)))
 return len(out),out
def _find_old_files(c,words,names,now):
 """Older versions of files: each (project, path, version) kept in the newest SEARCH_SCAN checkpoints that is not that path's current version,
 named by the newest revision that still holds it (open that revision to see it). Text files up to SEARCH_FILE_BYTES only; stops after
 HISTORY_VERSIONS versions or HISTORY_BYTES bytes, and says so in `partial`."""
 from hubstore.settings import SEARCH_FILE_BYTES
 current={}
 for r in c.execute('SELECT p.id,k.manifest FROM projects p JOIN checkpoints k ON k.project=p.id AND k.revision=p.revision'):
  current[r['id']]=json.loads(r['manifest'] or '{}')
 wanted=[]; seen=set(); revisions=0; partial=False
 for r in c.execute('SELECT project,revision,created,manifest FROM checkpoints ORDER BY created DESC LIMIT ?',(SEARCH_SCAN,)):
  revisions+=1
  try: manifest=json.loads(r['manifest'] or '{}')
  except ValueError: continue
  now_files=current.get(r['project'],{})
  for path,digest in manifest.items():
   if not isinstance(digest,str) or now_files.get(path)==digest or (r['project'],path,digest) in seen: continue
   seen.add((r['project'],path,digest))   # newest revision first, so the first one seen is the newest that holds this version
   if len(wanted)>=HISTORY_VERSIONS: partial=True; continue
   wanted.append((r['project'],path,digest,r['revision'],r['created']))
 bodies={}; used=0; hashes=list(dict.fromkeys(w[2] for w in wanted))
 for at in range(0,len(hashes),200):
  if used>=HISTORY_BYTES: partial=True; break
  part=hashes[at:at+200]
  for row in c.execute(f"SELECT hash,data FROM blobs WHERE hash IN ({','.join('?'*len(part))}) AND length(data)<=?",(*part,SEARCH_FILE_BYTES)):
   data=bytes(row[1])
   if used+len(data)>HISTORY_BYTES: partial=True; continue
   used+=len(data)
   if b'\x00' in data: continue
   try: text=data.decode('utf-8')
   except UnicodeDecodeError: continue
   bodies[row[0]]=text if _find_all(text,words) else None
 out=[]
 for project,path,digest,revision,created in wanted:
  text=bodies.get(digest)
  if text is None: continue
  out.append((dict(project=project,name=names.get(project,project),path=path,revision=revision,created=created,snippet=_find_snippet(text,words)),
   _rank(HISTORY_KIND,words,path,text,created,now)))
 return len(out),out,dict(revisions=revisions,versions=len(wanted),bytes=used,partial=partial)
def search_everything(query: str,limit: int=6,kinds: list | None=None,top: int=SEARCH_TOP,history: bool=False):
 """Admin (portal): search projects, current files, checkpoint notes, memories, skills and handoffs at once. Every word of the query must
 appear in a hit (files match whole words through the full-text index). `kinds` limits it to some of: projects, files, notes, memories, skills,
 handoffs, old_files. Each group holds at most `limit` hits (1 to 25, default 6); `counts` says how many each group found (files and skills stop
 counting at 50). `ranked` is one list of the best `top` hits (1 to 100, default 20) from every group, best first: each {kind, score, hit}.
 history=True also searches older versions of files (group old_files, with `history` saying how much was read and whether it stopped early).
 Returns {query, ranked, groups: {kind: [hit]}, counts: {kind: n}} (and history)."""
 words=_find_words(query)
 limit=max(1,min(int(limit),25))
 if isinstance(top,bool) or not isinstance(top,int): raise ValueError('top must be a whole number')
 top=max(1,min(top,100))
 if not isinstance(history,bool): raise ValueError('history must be true or false')
 if kinds is None: kinds=list(SEARCH_KINDS)+([HISTORY_KIND] if history else [])
 if not isinstance(kinds,list) or not kinds or any(k not in ALL_KINDS for k in kinds): raise ValueError('kinds must be a list of: '+', '.join(ALL_KINDS))
 found={}; counts={}; scanned=None; now=time.time()
 with connect() as c:
  names=_find_names(c)
  if 'projects' in kinds: counts['projects'],found['projects']=_find_projects(c,words,now)
  if 'notes' in kinds: counts['notes'],found['notes']=_find_notes(c,words,names,now)
  if 'memories' in kinds: counts['memories'],found['memories']=_find_memories(c,words,names,now)
  if 'handoffs' in kinds: counts['handoffs'],found['handoffs']=_find_handoffs(c,words,names,now)
  if HISTORY_KIND in kinds: counts[HISTORY_KIND],found[HISTORY_KIND],scanned=_find_old_files(c,words,names,now)
  updated=_find_updated(c) if 'files' in kinds else {}
 if 'files' in kinds:
  rows=search_files(' '.join(query.split()[:16]),'',50)
  counts['files']=len(rows)   # full-text order is the best match first: keep it, and give the first few a little more
  found['files']=[(dict(r,name=names.get(r['project'],r['project'])),_rank('files',words,r['path'],r.get('snippet',''),updated.get(r['project']),now,extra=1.0/(1+i)))
   for i,r in enumerate(rows)]
 if 'skills' in kinds:
  plain=' '.join(w for w in query.split() if not w.casefold().startswith('tag:'))[:400]
  try: rows=skill_search(' '.join(query.split()[:16])[:400],50) if plain else []   # tag: words narrow it; tags alone would list the newest skills
  except ValueError: rows=[]   # an unknown tag: no skills, and the other groups still answer
  counts['skills']=len(rows)
  found['skills']=[(dict(name=r['name'],description=_cut(r['description'],200),version=r['version'],tags=r['tags'],uses=r['uses']),
   _rank('skills',words,r['name'],r['description'],r.get('updated'),now,extra=0.25*math.log1p(r['uses'] or 0)/math.log(101))) for r in rows]
 pool=[(score,ALL_KINDS.index(k),n,k,hit) for k in found for n,(hit,score) in enumerate(found[k])]
 pool.sort(key=lambda x:(-x[0],x[1],x[2]))   # best first; a tie keeps the group order and each group's own order
 out=dict(query=' '.join(query.split()),ranked=[dict(kind=k,score=score,hit=hit) for score,_,_,k,hit in pool[:top]],
  groups={k:[h for h,_ in found[k][:limit]] for k in ALL_KINDS if k in found},counts={k:counts[k] for k in ALL_KINDS if k in counts})
 if scanned is not None: out['history']=scanned
 return out
