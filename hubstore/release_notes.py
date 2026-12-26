"""What's new after an update (hub 1.224.0; feature idea 13 in docs/audits/qol-2026-12-21/usability.md): the hub's own release notes, read for the
portal's card (static/js/whats-new.js). The notes are the files docs/releases/<version>.md this hub was installed with. release_notes(after)
answers the notes of the versions after `after`, up to the version running, newest first, with a few lines picked from them (highlights).
A read: it changes nothing. It never opens a path made from what the caller sent: it lists that one folder and takes only regular files
whose whole name is a version and '.md'. An install without the folder (a package built by release/build_package.py) answers no notes."""
import os, re
from pathlib import Path

REL_DIR=Path(__file__).resolve().parents[1]/'docs'/'releases'
REL_VERSION=re.compile(r'(\d{1,5})\.(\d{1,5})\.(\d{1,5})')
REL_MAX_VERSIONS=12      # notes answered at most, the newest
REL_NOTE_MAX=12000       # characters of one note; a longer one is cut at a line end and marked cut
REL_TOTAL_MAX=60000      # characters of all notes together
REL_HIGHLIGHTS=4         # lines picked for the card
REL_LINE_MAX=220         # characters of one picked line
_REL_SECTIONS=('new','added','changed','improved','fixed')   # the order lines are picked in

def _rel_key(version):
 m=REL_VERSION.fullmatch(version) if isinstance(version,str) else None
 return tuple(int(x) for x in m.groups()) if m else None
def _rel_current():
 """The version this hub runs: the same place /healthz reads it from (server.py's VERSION line), without importing server."""
 v=os.environ.get('AI_HUB_VERSION') or ''
 if not v:
  try: m=re.search(r"^VERSION='([^']+)'",(Path(__file__).resolve().parents[1]/'server.py').read_text(encoding='utf-8'),re.M)
  except OSError: m=None
  v=m.group(1) if m else ''
 return v if _rel_key(v) else ''
def _rel_files():
 """{(1, 220, 0): path} for the notes in the folder. Anything else there (a folder, a link, another name) is not a note."""
 out={}
 try: names=os.listdir(REL_DIR)
 except OSError: return out
 for name in names:
  if not name.endswith('.md'): continue
  key=_rel_key(name[:-3])
  if key is None or '.'.join(map(str,key))+'.md'!=name: continue   # the whole name, written the plain way (no 01.2.3)
  p=REL_DIR/name
  if p.is_symlink() or not p.is_file(): continue
  out[key]=p
 return out
def _rel_read(path):
 try:
  with open(path,encoding='utf-8',errors='replace') as f: text=f.read(REL_NOTE_MAX*4+1)
 except OSError: return None,False
 text=text.replace('\r\n','\n').replace('\r','\n').replace('\x00','')
 if len(text)<=REL_NOTE_MAX: return text,False
 cut=text.rfind('\n',0,REL_NOTE_MAX)
 return text[:cut if cut>REL_NOTE_MAX//2 else REL_NOTE_MAX].rstrip()+'\n',True
def _rel_title(text,version):
 for line in text.split('\n'):
  m=re.match(r'^#\s+(.+?)\s*#*\s*$',line)
  if m: return m.group(1)[:120]
  if line.strip(): break
 return 'Version '+version
def _rel_short(line):
 """One bullet as one short line: its bold lead and first sentence."""
 line=' '.join(line.split())
 if len(line)<=REL_LINE_MAX: return line
 lead=re.match(r'^(\*\*[^*]{1,80}\*\*)\s*',line)
 start=lead.end() if lead else 0
 m=re.search(r'[.!?](?=\s)',line[start:])   # the end of the first sentence after the lead
 if m and start+m.end()<=REL_LINE_MAX: return line[:start+m.end()]
 cut=line.rfind(' ',0,REL_LINE_MAX-1)
 return line[:cut if cut>REL_LINE_MAX//2 else REL_LINE_MAX-1].rstrip(' ,;:')+'…'
def _rel_lines(text):
 """The lines worth showing from one note, best first: the top-level bullets under New, Added, Changed, Improved, then Fixed; a note with none
 gives its opening paragraph."""
 found={s:[] for s in _REL_SECTIONS}; section=None; item=None; fenced=False; intro=[]; seen_h2=False; intro_over=False
 def close():
  nonlocal item
  if item is not None and section=='fixed': item=re.sub(r'^\*\*[^*]{1,80}[.]\*\*\s+(?=\S)','',item)   # 1.312.6: a fix is named by what changed, not by its area ("Projects and files.")
  if item is not None and section in found and item.strip(): found[section].append(_rel_short(item))
  item=None
 for line in text.split('\n'):
  if re.match(r'^ {0,3}(```|~~~)',line): fenced=not fenced; close(); continue
  if fenced: continue
  h=re.match(r'^(#{1,6})\s+(.*?)\s*#*\s*$',line)
  if h:
   close()
   if len(h.group(1))==2: section=h.group(2).strip().lower(); seen_h2=True
   elif len(h.group(1))==1: section=None
   continue
  b=re.match(r'^[-*+]\s+(.*)$',line)
  if b: close(); item=b.group(1); continue
  if item is not None:
   if line.strip() and line[:1] in ' \t' and not re.match(r'^\s+[-*+]\s',line): item+=' '+line.strip(); continue   # the bullet goes on
   close()
  if seen_h2 or intro_over: continue
  if line.strip(): intro.append(line.strip())      # the paragraph under the title
  elif intro: intro_over=True
 close()
 out=[l for s in _REL_SECTIONS for l in found[s]]
 if out: return out
 return [_rel_short(' '.join(intro))] if intro else []
def _rel_pick(per_version,n=REL_HIGHLIGHTS):
 """n lines across the versions, newest first: every version's best line before any version's second."""
 out=[]; depth=0
 while len(out)<n and any(len(lines)>depth for _,lines in per_version):
  for version,lines in per_version:
   if len(lines)>depth and len(out)<n: out.append(dict(version=version,text=lines[depth]))
  depth+=1
 return out
def release_notes(after: str='',limit: int=REL_MAX_VERSIONS):
 """Admin (portal): what changed since a version. after: the version this person last saw, such as '1.220.0'. Answers version (the one running
 now), notes ([{version, title, text (Markdown), cut}], newest first: the versions after `after` up to the running one, at most `limit`, 12 at
 most), highlights ([{version, text}], up to four lines picked from them for the portal's card) and more (how many older ones were left out).
 With no `after` (someone new) there are no notes: a new account starts at the running version. available is false when this install has no
 release notes folder."""
 if after not in ('',None) and _rel_key(after) is None: raise ValueError('after is a version such as 1.220.0')
 if isinstance(limit,bool) or not isinstance(limit,int): raise ValueError('limit is a whole number')
 limit=max(1,min(REL_MAX_VERSIONS,limit))
 current=_rel_current(); files=_rel_files(); since=_rel_key(after) if after else None; now=_rel_key(current) if current else None
 out=dict(version=current,after=after or '',notes=[],highlights=[],more=0,available=bool(files))
 if since is None or not files: return out
 keys=sorted((k for k in files if k>since and (now is None or k<=now)),reverse=True)
 notes=[]; per=[]; total=0
 for key in keys[:limit]:
  text,cut=_rel_read(files[key])
  if text is None: continue
  if total+len(text)>REL_TOTAL_MAX: break
  total+=len(text); version='.'.join(map(str,key))
  notes.append(dict(version=version,title=_rel_title(text,version),text=text,cut=cut)); per.append((version,_rel_lines(text)))
 out.update(notes=notes,highlights=_rel_pick(per),more=max(0,len(keys)-len(notes)))
 return out
