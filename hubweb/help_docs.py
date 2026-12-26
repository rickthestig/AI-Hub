"""The hub's own guides, read inside the portal (hub 1.225.0; static/js/help.js, docs/help-and-glossary.md).

Two portal reads, neither written to the audit trail: help_docs_list names the Markdown guides this copy of the hub ships that are written
for people, and help_doc_read returns one of them as text. The portal draws it with its own Markdown renderer (static/js/markdown.js), which
takes no HTML from the file. Nothing here writes, and nothing here reads the database.

What counts as a guide is an allow-list by pattern, checked on the path as it was sent, before the disk is touched:
- docs/<name>.md, lower-case letters, digits and hyphens, except the pages kept for the people and agents building the hub (HELP_INTERNAL:
  work in progress, work items, plans and the roadmap, the change history, the design notes);
- docs/releases/<version>.md, the release notes, and docs/releases/older.md, a line for each older version (hub 1.326.0);
- the few guides that live elsewhere (HELP_ELSEWHERE: the client's setup guide and the updating guide).
So docs/pending, docs/audits, docs/images, source files and anything with "..", a backslash, an absolute path or another ending are refused
without looking. A file must also be a regular file inside the hub's own folder once links are followed, and at most HELP_MAX bytes.
A packaged hub ships only some of the guides (release/build_package.py): the list holds what is there, and reading one that is not says so.

Every hub admin role may read them (the role tables of hubstore/admins.py get both names below, as hubstore/peer_hubs.py does for its reads);
on a hub for one person the portal is the owner's alone. A visitor to the try-it demo hub (hubstore/demo.py) may read them as well: they are
the same pages the hub publishes with its source, and hold nothing of the hub they are read on."""
import re
from pathlib import Path
from hubstore import admins as _admins, demo as _demo

ROOT=Path(__file__).resolve().parent.parent
HELP_MAX=400_000   # bytes; the portal's renderer shows the source instead of rendering beyond 400,000 characters
HELP_PATH_MAX=120
HELP_INTERNAL=frozenset({'open-items','known-limits','in-progress','work-items','plan-archive','orchestration-roadmap','generalization-plan','history','ui-redesign','design','design-teamwork','design-skills-and-state'})
HELP_ELSEWHERE={'client/SETUP.md':'Setting up a computer: the client guide','UPDATING.md':''}   # path: the title to show ('' for the file's own first heading)
HELP_SETUP=frozenset({'client/SETUP.md','UPDATING.md','docs/setup-guide.md'})   # listed under "Setting up and updating"
_GUIDE=re.compile(r'docs/([a-z0-9][a-z0-9-]{0,80})\.md')
_RELEASE=re.compile(r'docs/releases/(\d{1,4})\.(\d{1,4})\.(\d{1,4})\.md')
HELP_OLDER='docs/releases/older.md'
_TITLE=re.compile(r'^#\s+(.+?)\s*#*\s*$',re.M)
_VERSION_NOTE=re.compile(r'\s*\((?:(?:hub|client)\s+)?(?:aihub-)?\d+\.\d+[^)]*\)\s*$',re.I)
_TITLES={}   # path -> (mtime_ns, size, title): the list reads each file's first lines once

def help_group(path):
 """Which list a path belongs to ('guide', 'setup' or 'release'), or '' when it is not one of the guides. Looks only at the text sent."""
 if not isinstance(path,str) or not path or len(path)>HELP_PATH_MAX: return ''
 if path in HELP_ELSEWHERE: return 'setup'
 m=_GUIDE.fullmatch(path)
 if m: return '' if m.group(1) in HELP_INTERNAL or m.group(1).startswith('design-') else ('setup' if path in HELP_SETUP else 'guide')
 return 'release' if path==HELP_OLDER or _RELEASE.fullmatch(path) else ''
def _help_file(path):
 """The file of an allowed path, or None when this copy does not hold it as a regular file of its own of a size the portal shows."""
 try:
  root=ROOT.resolve(); f=(root/path).resolve()
  if not f.is_relative_to(root) or not f.is_file(): return None
  return f if f.stat().st_size<=HELP_MAX else None
 except (OSError,ValueError): return None
def _help_title(path,f):
 """The guide's name for the list: its first heading without a trailing version note, else its file name."""
 st=f.stat(); kept=_TITLES.get(path)
 if kept and kept[:2]==(st.st_mtime_ns,st.st_size): return kept[2]
 title=HELP_ELSEWHERE.get(path) or ''
 if not title:
  with open(f,'rb') as h: head=h.read(4096).decode('utf-8','replace')
  m=_TITLE.search(head)
  title=_VERSION_NOTE.sub('',m.group(1)).strip() if m else ''
  title=re.sub(r'[`*_]','',title)[:120] or f.stem.replace('-',' ').capitalize()
 m=_RELEASE.fullmatch(path)
 if m: title='Release '+'.'.join(m.groups())
 _TITLES[path]=(st.st_mtime_ns,st.st_size,title)
 return title
def _help_paths():
 docs=ROOT/'docs'
 try: names=sorted(p.name for p in docs.iterdir())
 except OSError: names=[]
 for n in names: yield 'docs/'+n
 try: notes=sorted(p.name for p in (docs/'releases').iterdir())
 except OSError: notes=[]
 for n in notes: yield 'docs/releases/'+n
 yield from HELP_ELSEWHERE
def help_docs_list():
 """Admin (portal): the guides this hub ships, as {guides: [{path, title, group, bytes}], max_bytes}. group is 'setup', 'guide' or
 'release'; setup guides come first, then the guides by title, then the release notes, newest first. Changes nothing."""
 found=[]
 for path in _help_paths():
  group=help_group(path)
  f=_help_file(path) if group else None
  if f is None: continue
  try: found.append(dict(path=path,title=_help_title(path,f),group=group,bytes=f.stat().st_size))
  except OSError: continue
 def order(g):
  if g['path']==HELP_OLDER: return (3,(),'')
  if g['group']=='release': return (2,tuple(-int(x) for x in _RELEASE.fullmatch(g['path']).groups()),'')
  return (0 if g['group']=='setup' else 1,(),g['title'].casefold())
 return dict(guides=sorted(found,key=order),max_bytes=HELP_MAX)
def help_doc_read(path):
 """Admin (portal): one guide's Markdown text, as {path, title, group, bytes, text}. path must be one help_docs_list names. Changes nothing."""
 group=help_group(path)
 if not group: raise ValueError('That is not one of the guides shown here')
 f=_help_file(path)
 if f is None:
  try: big=(ROOT/path).is_file() and (ROOT/path).resolve().is_relative_to(ROOT.resolve())
  except (OSError,ValueError): big=False
  raise ValueError('That guide is too long to show here' if big else 'This hub does not ship that guide')
 with open(f,'rb') as h: raw=h.read(HELP_MAX+1)
 if len(raw)>HELP_MAX: raise ValueError('That guide is too long to show here')
 return dict(path=path,title=_help_title(path,f),group=group,bytes=len(raw),text=raw.decode('utf-8','replace'))
OPS={'help_docs_list':help_docs_list,'help_doc_read':help_doc_read}
for _role in list(_admins.ROLE_OPS): _admins.ROLE_OPS[_role]=_admins.ROLE_OPS[_role]|frozenset(OPS)   # reading the guides is every admin role's
_demo.VISITOR_READS=_demo.VISITOR_READS|frozenset(OPS); _demo.VISITOR_OPS=_demo.VISITOR_OPS|frozenset(OPS)   # a visitor to the try-it demo hub may read them too: they are the hub's published guides
