"""Docs that tidy themselves (hub 1.326.0, docs/tidy-docs.md): what a project's merge setting "tidy" does.

A project where agents write down what they did only grows: a note for each change, a history that keeps every note word for word, finished
sections nobody takes out of the work page, one release page per version. With merge "tidy" the hub folds all of that, as one revision and only
when enough has piled up and the project is quiet:
- a pending note that nobody changed for a day becomes one line in the history, and so does a finished section ("State: done") of the work page;
- what the note says is still open (unticked boxes, TODO and Next lines, the points under headings such as "Risks" or "Not tried yet") goes to the
  project's open items page first, and a ticked box there goes out;
- a history over its limit has its oldest long entries cut to a line each, then its oldest lines left to the older revision;
- release pages (docs/releases/<version>.md) past the newest releases_keep become a line each in docs/releases/older.md;
- links in the project's Markdown pages to a page that went lead to where its line is.
The way back: the revision before is named "Before tidying (revision N)", so no pruning takes it (hubstore/revision_names.py), every line says which
revision holds the full text, and History restores one file or all. Nothing is folded when that name cannot be given, while someone holds a lock
on a page concerned, or in the middle of a save in parts. brief(), fold() and the other text functions keep no state and read no database."""
import json, posixpath, re, time
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.lookups import _manifest, project
from hubstore.revisions import _commit
from hubstore.revision_names import revision_name_put
from hubstore.save_hooks import register_check
from hubstore import project_state as ps

TD_DAY=86400
TD_NOTES=10            # finished notes and sections that wait before the hub tidies by itself
TD_OLD=7*TD_DAY        # or one that has waited this long
TD_SPARE=10            # release pages over releases_keep before the older ones are folded
TD_GIST=300            # characters of a note's opening kept in its line
TD_ITEM=300            # characters of one open item
TD_ITEMS=20            # open items taken from one note; more are named by number, with where to read them
TD_PAGES=3000          # Markdown pages looked through for links
TD_PAGE_MAX=1024*1024
RELEASES='docs/releases'; OLDER=RELEASES+'/older.md'
OPEN_MARK='<!-- aihub:open -->'      # new open items go right after this line
OLDER_MARK='<!-- aihub:older -->'
_VERSION=re.compile(r'v?(\d{1,5})\.(\d{1,5})(?:\.(\d{1,5}))?')
_FENCE=re.compile(r'^\s*(```|~~~)')
_HEAD=re.compile(r'^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$')
_BULLET=re.compile(r'^(\s*)(?:[-*+]|\d{1,3}[.)])\s+(.*)$')
_BOX=re.compile(r'^\s*[-*+]\s*\[([ xX])\]\s*(.*)$')
_OPEN_HEAD=re.compile(r"\b(?:still (?:open|to)|open|left|to ?do|next|risks?|untried|remain\w*|follow[- ]?ups?|blockers?|known (?:faults?|limits?|issues?|problems?)|waits?|waiting|found on the way|not (?:yet )?(?:\w+ ){0,2}(?:checked|tested|tried|verified|done|built|fixed|seen|covered))\b(?! (?:sourced?|source|in|to all)\b)",re.I)
_LABEL=re.compile(r'^\s*(?:[-*+]\s+)?(?:\*\*)?([A-Z][^.:|`]{1,60}?)(?:\*\*)?\s*:\s*(?:\*\*)?\s*(.*)$')
_NOTHING=re.compile(r'^\W*(?:none|nothing|no|n/a|-)\b[^,;]{0,40}$|^\W*$',re.I)
_DONE=re.compile(r'^\s*(?:[-*+]\s+)?(?:\*\*)?(?:state|status)(?:\*\*)?\s*:\s*(?:\*\*)?\s*(?:done|finished|complete[d]?|live|shipped|released|dropped|cancell?ed|replaced)\b',re.I|re.M)
_LINK=re.compile(r'(\]\(\s*<?)([^)\s>#]+)((?:#[^)\s>]*)?>?(?:\s+"[^"]*")?\s*\))')

def _flat(s): return ' '.join(s.replace(OPEN_MARK,'').split())
def _plain(s): return re.sub(r'<!--.*?-->','',s).strip()
def _short(s,n):
 """One line of at most n characters, cut at a sentence's end when one is near, else at a word."""
 s=_flat(s)
 if len(s)<=n: return s
 ends=[m.end() for m in re.finditer(r'[.!?](?=\s)',s[:n+1])]
 if ends and ends[-1]>=n//3: return s[:ends[-1]]
 i=s.rfind(' ',0,n-1); return s[:i if i>n//2 else n-1].rstrip(' ,;:')+'…'
def _items(lines):
 """The points in some lines: each bullet with the lines that go on with it, each paragraph as one."""
 out=[]; now=[]; box=None; fenced=False; first=None
 def end():
  nonlocal box
  t=re.sub(r'^(?:todo|next(?: steps?)?|open|blockers?)\s*:\s*','',_flat(' '.join(now)),flags=re.I); now.clear()
  if t and box!='x' and not _NOTHING.match(t): out.append(t)
  box=None
 for l in lines:
  if _FENCE.match(l): fenced=not fenced; continue
  if fenced: continue
  l=_plain(l) if '<!--' in l else l
  if not l.strip() or l.lstrip().startswith('|'): end(); continue
  b=_BOX.match(l); m=_BULLET.match(l)
  if b: end(); box=b.group(1).lower(); now.append(b.group(2))
  elif m and (first is None or len(m.group(1))<=first+1 or not now): end(); first=len(m.group(1)) if first is None else min(first,len(m.group(1))); now.append(m.group(2))
  elif m: now[-1]+='' if now[-1].endswith((':',';')) else ';'; now.append(m.group(2))
  else: now.append(l.strip())
 end(); return out
def open_points(text):
 """What a note says is still open, in its order: every unticked box, what follows a TODO, Blockers, Next or Open line, and each point under a
 heading or label such as "Risks", "Still open", "Not tried yet" or "Found on the way"."""
 lines=text.replace('\r\n','\n').split('\n'); out=[]; i=0; fenced=False
 def add(xs):
  for x in xs:
   if x not in out: out.append(x)
 while i<len(lines):
  l=lines[i]; i+=1
  if _FENCE.match(l): fenced=not fenced; continue
  if fenced: continue
  h=_HEAD.match(l)
  if h:
   if len(h.group(1))>1 and _OPEN_HEAD.search(h.group(2)):
    j=i; f=False
    while j<len(lines):
     if _FENCE.match(lines[j]): f=not f
     n=None if f else _HEAD.match(lines[j])
     if n and len(n.group(1))<=len(h.group(1)): break
     j+=1
    add(_items([x for x in lines[i:j] if not _HEAD.match(x)])); i=j
   continue
  b=_BOX.match(l)
  if b:
   if b.group(1)==' ':
    j=i
    while j<len(lines) and lines[j].strip() and lines[j][:1] in ' \t' and not _BULLET.match(lines[j]): j+=1
    add(_items([l]+lines[i:j])); i=j
   continue
  m=_LABEL.match(l)
  if m and _OPEN_HEAD.search(m.group(1)) and len(m.group(1).split())<=8:
   j=i; bullet=bool(_BULLET.match(l)); depth=len(l)-len(l.lstrip())
   while j<len(lines) and not _HEAD.match(lines[j]):
    n=_BULLET.match(lines[j])
    if not lines[j].strip():
     if m.group(2).strip() or j+1>=len(lines) or not _BULLET.match(lines[j+1]) or j>i: break
    elif n and (m.group(2).strip() or (bullet and len(n.group(1))<=depth)): break
    j+=1
   rest=([m.group(2)] if m.group(2).strip() else [])+lines[i:j]; add(_items(rest)); i=j
 return out
def gist(text):
 """A note's opening in one line: its first paragraph, or its first points when it has none."""
 body=[]; fenced=False
 for l in text.replace('\r\n','\n').split('\n'):
  if _FENCE.match(l): fenced=not fenced; continue
  if fenced or _HEAD.match(l) or _DONE.match(l): 
   if body: break
   continue
  l=_plain(l)
  if not l:
   if body: break
   continue
  if l.startswith('|'): continue
  if _BULLET.match(l) and body and not _BULLET.match(body[0]): break
  body.append(l)
 return _short(' '.join(re.sub(r'^\s*(?:[-*+]|\d{1,3}[.)])\s+(?:\[[ xX]\]\s*)?','',l) for l in body),TD_GIST)
def _name(title,where=''):
 """A note's title without its ending " - 2026-12-01 (who)" or "(2026-12-01, who)"."""
 t=re.sub(r'\s*(?:[-–—,]\s+\d{4}-\d{2}-\d{2}\b.*|\([^()]*\d{4}-\d{2}-\d{2}[^()]*\)?)$','',_flat(title)).rstrip(' .:,'); return t or where
def _day(ts): return time.strftime('%Y-%m-%d',time.gmtime(ts))
def line(day,title,text,where,revision):
 """A folded entry of the history: "- 2026-12-26: **Title.** Opening (`docs/pending/x.md`, revision 12)"."""
 title=_name(title,where)
 rest=gist(text); rest='' if rest.rstrip('.')==title else rest
 return f"- {day}: **{title}.** {rest+' ' if rest else ''}(`{where}`, revision {revision})"
def points(text,title,day,where,revision,folder='docs/pending/'):
 """The open items of a note as lines for the open items page."""
 found=open_points(text); said=f'`{where}`' if where.startswith(folder) else f'{_cut(_name(title,where),70)}, `{where}`'
 out=[f'- [ ] {_short(x,TD_ITEM)} ({said}, revision {revision})' for x in found[:TD_ITEMS]]
 if len(found)>TD_ITEMS: out.append(f'- [ ] {len(found)-TD_ITEMS} more open points of "{_cut(_name(title,where),70)}" ({day}): read `{where}` at revision {revision}')
 return out
def add_after(page,mark,lines,fresh):
 """`lines` right after the mark (a page without it gets it at its end); `fresh` is the page to begin with when there is none."""
 page=fresh if page is None else page
 if not lines: return page
 if mark not in page: page=page.rstrip('\n')+'\n\n'+mark+'\n'
 head,rest=page.split(mark,1); return head+mark+'\n'+'\n'.join(lines)+'\n'+rest.lstrip('\n')
def ticked_out(page):
 """The open items page without its ticked boxes (and the lines that go on with them)."""
 out=[]; skip=False; fenced=False
 for l in page.split('\n'):
  if _FENCE.match(l): fenced=not fenced
  b=None if fenced else _BOX.match(l)
  if b: skip=b.group(1)!=' '
  elif skip and (not l.strip() or l[:1] not in ' \t'): skip=False
  if not skip: out.append(l)
 return '\n'.join(out)
def done_sections(page):
 """(the page without its finished "## " sections, those sections as [(title, text)]). Finished: a line "State: done" (or live, shipped, dropped ...)."""
 parts=re.split(r'(?m)^(?=## )',page); keep=[]; gone=[]
 for p in parts:
  if p.startswith('## ') and _DONE.search(re.sub(r'(?ms)^\s*(```|~~~).*?^\s*\1','',p)): gone.append((p.split('\n',1)[0][3:].strip(),p))
  else: keep.append(p)
 return ''.join(keep),gone
def shrink(archive,limit,revision,where):
 """The history within its limit: from its end up, a long entry becomes a line; when only lines are left, the oldest go and one line says where."""
 size=lambda s: len(s.encode('utf-8'))
 if size(archive)<=limit: return archive
 goal=int(limit*0.8); mark=ps.HISTORY_MARK
 head,body=archive.split(mark,1) if mark in archive else ('',archive)
 entries=ps.archive_entries(body); long=[i for i,e in enumerate(entries) if not ps.ENTRY_LINE.match(e)]
 total=size(archive)
 for i in reversed(long):
  if total<=goal: break
  e=entries[i]; m=re.search(r'\d{4}-\d{2}-\d{2}',e); new=line(m.group(0) if m else 'earlier',ps._title(e,where),e,where,revision)
  total-=size(e)-size(new)+5; entries[i]=new
 last=''
 if total>goal:
  while len(entries)>1 and total>goal: total-=size(entries.pop())+1
  last=f'- Older entries: read `{where}` at revision {revision}.\n'
 return head+(mark+'\n\n' if mark in archive else '')+join_entries(entries)+'\n'+last
def join_entries(entries):
 """Entries as one text: lines stand together, a long entry stands between rules."""
 out=''
 for i,e in enumerate(entries):
  if i: out+='\n' if ps.ENTRY_LINE.match(e) and ps.ENTRY_LINE.match(entries[i-1]) else '\n\n---\n\n'
  out+=e
 return out
def relink(text,path,moved):
 """A Markdown page with its links to pages that went leading to where their lines are. moved: {old path: new path}."""
 here=posixpath.dirname(path)
 def one(m):
  u=m.group(2)
  if re.match(r'[a-z][a-z0-9+.-]*:|//',u,re.I): return m.group(0)
  to=moved.get(posixpath.normpath(posixpath.join(here,u)) if not u.startswith('/') else u.lstrip('/'))
  if not to: return m.group(0)
  rel=posixpath.relpath(to,here or '.'); return m.group(1)+rel+re.sub(r'^#[^)\s>]*','',m.group(3))
 return _LINK.sub(one,text)
def _key(path):
 m=_VERSION.fullmatch(posixpath.basename(path)[:-3]); return tuple(int(x or 0) for x in m.groups()) if m else None
def older_line(path,text):
 v=posixpath.basename(path)[:-3]; return f'- **{v}** {gist(text) or "No notes."}'

def _due(c,p,cfg,m,now):
 """What may be folded without being asked: paths and section titles that stood unchanged for a day, and whether it is time."""
 at=lambda t: c.execute('SELECT manifest FROM checkpoints WHERE project=? AND created<=? ORDER BY revision DESC LIMIT 1',(p['id'],t)).fetchone()
 def then(t): r=at(t); return json.loads(r[0]) if r else {}
 day=then(now-TD_DAY); week=then(now-TD_OLD); notes=[n for n in ps._notes(cfg,m) if day.get(n)==m[n]]
 work=cfg['work_file']; page=ps._text(c,m.get(work)) if work in m else None; old=ps._text(c,day.get(work)) if page and day.get(work) else None
 before={t for _,t in done_sections(old)[1]} if old else set()
 done=[t for _,t in done_sections(page)[1] if t in before] if page else []
 arch=ps._text(c,m.get(cfg['archive_file'])) if cfg['archive_file'] in m else None
 pages=[x for x in m if _release(x)]
 time_=len(notes)+len(done)>=TD_NOTES or any(week.get(n)==m[n] for n in notes) or bool(done and week.get(work)==m.get(work)) or \
  (arch is not None and len(arch.encode())>cfg['archive_limit']) or bool(cfg['releases_keep'] and len(pages)>cfg['releases_keep']+TD_SPARE)
 return notes,done,time_
def _release(path): return posixpath.dirname(path)==RELEASES and path.endswith('.md') and _key(path) is not None
def _fold(c,p,cfg,m,now,notes,done,revision):
 """The pages as they would be: ({path: text or None when it goes}, counts, titles). Reads only."""
 out={}; moved={}; lines=[]; opens=[]; titles=[]
 text=lambda f: out[f] if f in out else (ps._text(c,m[f]) if f in m else None)
 archive=cfg['archive_file']; openf=cfg['open_file']; work=cfg['work_file']
 added=ps._added(c,p['id'],notes,revision) if notes else {}
 for n in sorted(notes,key=lambda n:(-added[n],n)):
  t=ps._text(c,m[n])
  if t is None: continue
  out[n]=None; moved[n]=archive
  if not t.strip(): continue
  title=ps._title(t,n); d=_day(added[n]); titles.append(title); lines.append(line(d,title,t,n,revision)); opens+=points(t,title,d,n,revision,cfg['notes_dir'].rstrip('/')+'/')
 if done and text(work) is not None:
  left,gone=done_sections(text(work)); kept=[]
  for title,t in gone:
   if t not in done: kept.append(t); continue
   m2=re.search(r'\d{4}-\d{2}-\d{2}',t); d=m2.group(0) if m2 else _day(now); titles.append(title); lines.append(line(d,title,t.split('\n',1)[1] if '\n' in t else '',work,revision)); opens+=points(t,title,d,work,revision)
  out[work]=left if not kept else ''.join(x for x in re.split(r'(?m)^(?=## )',text(work)) if x not in done)
 page=text(openf)
 fresh=f"# Open items\n\nWhat is still open in {p['name']}: choices, things to try, known risks. Tick a box or delete its line once it is settled; ticked ones are taken out when the hub tidies (docs that tidy themselves). New ones come first.\n\n{OPEN_MARK}\n"
 if page is not None or opens:
  new=add_after(ticked_out(page) if page is not None else None,OPEN_MARK,opens,fresh)
  if new!=page: out[openf]=new
 arch=text(archive)
 if lines:
  arch=arch if arch is not None else ps._merged_archive(None,[],p['name'],cfg['state_file']).rstrip()+'\n'
  if ps.HISTORY_MARK in arch:
   head,rest=arch.split(ps.HISTORY_MARK,1); rest=rest.lstrip('\n')
   arch=head+ps.HISTORY_MARK+'\n\n'+'\n'.join(lines)+('' if not rest.strip() else '\n' if ps.ENTRY_LINE.match(rest) else '\n\n---\n\n')+(rest or '\n')
  else: arch='\n'.join(lines)+'\n\n---\n\n'+arch
 if arch is not None:
  arch=shrink(arch,cfg['archive_limit'],revision,archive)
  if arch!=text(archive): out[archive]=arch
 pages=sorted((x for x in m if _release(x)),key=_key,reverse=True); old=[]
 if cfg['releases_keep'] and len(pages)>cfg['releases_keep']:
  old=[x for x in pages[cfg['releases_keep']:] if ps._text(c,m[x]) is not None]
  if old:
   out[OLDER]=add_after(text(OLDER),OLDER_MARK,[older_line(x,ps._text(c,m[x])) for x in old],
    f'# Older versions\n\nOne line for each version whose notes are no longer kept as a page of their own, newest first.\n\n{OLDER_MARK}\n')
   for x in old: out[x]=None; moved[x]=OLDER
 st=cfg['state_file']; page=text(st)
 if page is not None and cfg['recent'] and lines:
  new=ps._with_recent(page,[f"{l.split(': ',1)[0]}: {ps._short(t)} (in {archive})" for l,t in zip(lines,titles)],cfg['recent'])
  if new!=page: out[st]=new
 if moved:
  for x in [x for x in m if x.lower().endswith('.md') and out.get(x,'')is not None][:TD_PAGES]:
   t=text(x)
   if t is None or len(t)>TD_PAGE_MAX or '](' not in t: continue
   new=relink(t,x,moved)
   if new!=t: out[x]=new
 return out,dict(notes=len([n for n in notes if n in out]),sections=len(done),open_items=len(opens),releases=len(old)),titles
def _held_by_someone(c,project_id,paths):
 from hubstore.start_page import _locked
 return next((x for x in paths if _locked(c,project_id,x)),None)
def tidy(c,project_id,by='',auto=False,now=None):
 """Inside a transaction: tidy the project's docs into a new revision on top of the newest. auto: only what stood unchanged for a day, only
 when enough waits, at most once a day. Returns what project_notes_merge returns, with counts."""
 now=now or time.time(); p=project(c,project_id); cfg=ps._settings(c,project_id); rev=p['revision']; no=lambda why: dict(merged=[],revision=None,skipped=why)
 if not rev: return no('the project has no files yet')
 m=_manifest(c,project_id,rev)
 if auto:
  if ps._mid_save(c,project_id,rev): return no('a save in several parts is under way')
  last=c.execute("SELECT max(created) FROM checkpoints WHERE project=? AND metadata LIKE '%\"docs-tidy-%'",(project_id,)).fetchone()[0]
  if last and now-last<TD_DAY: return no('it was tidied within the last day')
  notes,done,due=_due(c,p,cfg,m,now)
  if not due: return no('not enough waits yet')
 else:
  notes=ps._notes(cfg,m); page=ps._text(c,m.get(cfg['work_file'])) if cfg['work_file'] in m else None; done=[t for _,t in done_sections(page)[1]] if page else []
 out,counts,titles=_fold(c,p,cfg,m,now,notes,done,rev)
 if not out: return dict(merged=[],revision=None)
 held=_held_by_someone(c,project_id,out)
 if held: return no(f'someone holds a lock on {held}')
 name=c.execute('SELECT name FROM revision_names WHERE project=? AND revision=?',(project_id,rev)).fetchone()
 if any(v is None for v in out.values()) or cfg['archive_file'] in out:
  try: name or revision_name_put(c,project_id,rev,f'Before tidying (revision {rev})','AI Hub')
  except ValueError as e: return no(str(e))
 new=dict(m)
 for f,t in out.items():
  if t is None: new.pop(f)
  else: new[f]=ps._put(c,t)
 said=[f'{n} {w if n!=1 else w[:-1]}' for n,w in ((counts['notes'],'notes'),(counts['sections'],'finished sections'),(counts['releases'],'older release pages')) if n]
 said='Tidied the docs: '+(', '.join(said)+' folded' if said else 'the pages brought within their limits')+(f"; {counts['open_items']} open items kept in {cfg['open_file']}" if counts['open_items'] else '')+f'. The full text is in revision {rev}'
 meta=dict(summary=_cut(said,1000),prompt='',next_steps='',model='',device='AI Hub',event_id=f'docs-tidy-{rev}')
 _commit(c,project_id,rev+1,meta,new,by)
 return dict(merged=[n for n in notes if n in out],revision=rev+1,archive=cfg['archive_file'],open_file=cfg['open_file'],titles=titles,kept=[],before=rev,**counts)
def docs_tidy_preview(c,project_id):
 """What pressing Merge would fold now, for project_context_tidy: counts, bytes before and after. Changes nothing."""
 p=project(c,project_id); cfg=ps._settings(c,project_id); m=_manifest(c,project_id,p['revision']) if p['revision'] else {}
 page=ps._text(c,m.get(cfg['work_file'])) if cfg['work_file'] in m else None
 out,counts,_=_fold(c,p,cfg,m,time.time(),ps._notes(cfg,m),[t for _,t in done_sections(page)[1]] if page else [],p['revision'])
 size=lambda t: len(t.encode('utf-8'))
 return dict(counts,files_gone=sum(v is None for v in out.values()),bytes_before=sum(size(ps._text(c,m[f]) or '') for f in out if f in m),bytes_after=sum(size(v) for v in out.values() if v is not None))
def docs_tidy_tick(now=None):
 """Background (hubweb/maintenance._routines): tidy each project set to it once it has been quiet for start_quiet minutes. Returns the projects tidied."""
 now=now or time.time(); done=[]
 with connect() as c:
  if not c.execute("SELECT 1 FROM project_state_settings WHERE settings LIKE '%\"tidy\"%' LIMIT 1").fetchone(): return done
  rows=c.execute('SELECT p.id,k.created FROM projects p JOIN checkpoints k ON k.project=p.id AND k.revision=p.revision LEFT JOIN project_flags f ON f.project=p.id WHERE f.archived IS NULL').fetchall()
 for r in rows:
  key=(r['id'],r['created'])
  if now-_LOOKED.get(key,0)<3600: continue   # nothing was due at the last look and nothing was saved since: once an hour is enough
  try:
   with connect() as c:
    cfg=ps._settings(c,r['id'])
    if cfg['merge']!='tidy' or now-r['created']<cfg['start_quiet']*60: continue
    c.execute('BEGIN IMMEDIATE')
    if tidy(c,r['id'],auto=True,now=now).get('revision'): done.append(r['id'])
   if len(_LOOKED)>5000: _LOOKED.clear()
   _LOOKED[key]=now
  except Exception: continue
 return done
_LOOKED={}
def _page_limits(c,project_id,base,new,holder,settings):
 """Save check, for projects that tidy themselves: say so when a save makes the start page or the work page longer than it should be. Never refuses."""
 cfg=ps._settings(c,project_id)
 if cfg['merge']!='tidy': return None
 out=[]
 for f,limit,do in ((cfg['state_file'],cfg['state_limit'],f"keep what is true now, and move what is open to {cfg['open_file']}"),(cfg['work_file'],max(16000,cfg['state_limit']),'take out the sections of finished work, or give each a line "State: done"')):
  if new.get(f) and new.get(f)!=base.get(f):
   t=ps._text(c,new[f]) or ''; b=ps._text(c,base.get(f)) or '' if base.get(f) else ''
   if len(t.encode())>limit and len(t)>len(b): out.append(f'{f} is {len(t.encode()):,} bytes, over the {limit:,} this project keeps it to: {do}.')
 return out
register_check(_page_limits)
