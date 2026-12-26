"""Condensing a README (hub 1.306.4, docs/readme-refresh.md, "Condensing"): what hubstore/readme_refresh.py asks for once a set number of versions
has passed without one, and the check of what came back.

A README that is refreshed on every version only grows: each version adds its own text and each feature its own row. A condense trims those two and
keeps the README's skeleton. This module holds no state and reads no database: steps() counts versions, detail() is the text for the agent, and
missing() compares the README before and after, so that what a reader needs (sections, install commands, links, pictures, the licence, the text
between the keep marks, the notes of a version) is either still there or in the archive page, and a reviewer hears what is not."""
import re

CONDENSE_MIN=20*1024          # a README shorter than this has nothing worth trimming: it is left alone until it has grown
ARCHIVE='docs/readme-archive.md'   # where text goes that stands nowhere else
KEEP='<!-- readme:keep -->'; KEEP_END='<!-- /readme:keep -->'
LONG=900                      # a paragraph, list item or table row longer than this (as read, without addresses) has grown into a list nobody reads
NAMED=6                       # how many missing things one finding names
VERSION=re.compile(r'(?<![\w.])v?(\d{1,6}\.\d{1,6}(?:\.\d{1,6})?)(?![\w]|\.\d)')
HEADING=re.compile(r'^(#{1,6})[ \t]+(\S.*)$')
FENCE=re.compile(r'^[ \t]{0,3}(`{3,}|~{3,})')
CHANGES=re.compile(r"what'?s new|what has changed|change ?log|release (?:notes|history)|version history|^(?:releases|changes|history|news|updates)$",re.I)
NEEDED=re.compile(r'install|set.?up|quick ?start|get(?:ting)? started|requirement|licen[cs]e|security|contribut|contact|credit',re.I)
PICTURES=(re.compile(r'!\[[^\]\n]{0,1000}\]\([ \t]*<?([^)\s>]+)'),re.compile(r'<(?:img|source|video)\b[^<>]{0,2000}?\b(?:src|srcset)=["\']([^"\'\s]+)',re.I))
LINKS=(re.compile(r'\]\([ \t]*<?([^)\s>]+)'),re.compile(r'<a\b[^<>]{0,2000}?\bhref=["\']([^"\'\s]+)',re.I),   # bounded: a README is text from outside
 re.compile(r'^[ \t]{0,3}\[[^\]\n]{1,200}\]:[ \t]*<?([^\s>]+)',re.M),re.compile(r'(?<![("\'<\w])(https?://[^\s)>\]"\'`|]+)'),re.compile(r'(?<![\w.+-])([\w.+-]{1,64}@[\w-]{1,64}\.[\w.-]{0,80}\w)'))
GUIDE=re.compile(r'(?!https?:|mailto:|#|/)[^\s]+\.(?:md|rst|txt|html)(?:#|$)',re.I)   # a page of the project, by its own path
ITEM=re.compile(r'[ \t]*(?:\||[-*+][ \t]|\d{1,9}[.)][ \t])')   # a line that starts a list item or a table row
LABEL=re.compile(r'^[ \t]*(?:\|[ \t]*|[-*+][ \t]+|\d+[.)][ \t]+)\*\*(.+?)\*\*')

def _nums(v): return tuple(int(x) for x in v.split('.'))
def steps(old,new,trigger='minor'):
 """How many versions lie between two x.y.z versions, counted the way the refresh is triggered: minor versions for minor, every number for patch,
 the first number for major. Versions saved together count one by one; a version that did not rise counts nothing."""
 try: a,b=(_nums(old)+(0,0))[:3],(_nums(new)+(0,0))[:3]
 except (ValueError,AttributeError): return 0
 if b<=a: return 0
 big=b[0]-a[0]
 if trigger=='major': return big
 minor=big+b[1] if big else b[1]-a[1]
 if trigger=='minor': return minor
 return minor+b[2] if minor else b[2]-a[2]

# ---- reading a README --------------------------------------------------------------------------------------------------------------------------
def _words(s): return re.findall(r"[\w'.-]*\w",re.sub(r'[`*_]','',s).lower())
def _bare(s): return ' '.join(re.sub(r'<[^<>]{1,2000}>|\]\([^()\n]*\)|[`*_\[\]]',' ',s).split())
def _plain(s): return ' '.join(_words(_bare(s)))
def _blocks(lines):
 """The paragraphs, list items and table rows in these lines, each as one plain text; what stands between the keep marks is left out."""
 out=[]; now=[]; keep=False
 def end():
  t=_bare(' '.join(now)); now.clear()
  if t: out.append(t)
 for l in lines:
  if KEEP in l or keep: keep=KEEP_END not in l; end(); continue
  if not l.strip() or ITEM.match(l): end()
  if l.strip(): now.append(l)
 end(); return out
def read(text):
 """The parts of a README the check looks at: headings (of the first two levels, versions left out), commands (fenced blocks), pictures, links,
 labels (the bold name a list item or table row opens with), kept (blocks between the keep marks), rest (the text outside the changelog), needed ({heading: words} of sections such as
 Install and License) versions (the label of each version that has a text of its own) guides (pages of the project that a version's text links) and
 prose (the paragraphs, list items and table rows outside the changelog, needed sections and keep marks)."""
 text=(text or '').replace('\r\n','\n')
 heads=[]; commands=[]; versions=[]; needed={}; outside=[]; prose=[]
 guides=set(); fence=None; block=[]; level=0; in_changes=0; in_needed=(0,'')
 lines=text.split('\n')
 for line in lines:
  m=FENCE.match(line)
  if fence:
   if m and m.group(1)[0]==fence[0] and len(m.group(1))>=len(fence) and not line.strip().strip(fence[0]):
    if not in_changes: commands.append('\n'.join(l.rstrip() for l in block).strip('\n'))
    fence=None; block=[]
   else: block.append(line)
   if in_needed[0]: needed[in_needed[1]]+=len(_words(line))
   continue
  if m: fence=m.group(1); block=[]; prose.append(''); continue
  h=HEADING.match(line)
  if h:
   prose.append(''); level,title=len(h.group(1)),h.group(2).rstrip(' \t#'); v=VERSION.search(title); name=_plain(title)
   if in_changes and level<=in_changes: in_changes=0
   if in_needed[0] and level<=in_needed[0]: in_needed=(0,'')
   if v and re.match(r'\W*(?:version|release|hub)?\W*v?\d',title,re.I): versions.append(title); in_changes=in_changes or level
   elif not in_changes:
    if CHANGES.search(title.strip(' *_`:')): in_changes=level
    if NEEDED.search(title) and not in_needed[0]: in_needed=(level,name); needed.setdefault(name,0)
   if level<=2 and not v and name: heads.append(name)
   continue
  if in_changes:
   guides|={u.split('#')[0] for u in LINKS[0].findall(line) if GUIDE.match(u) and not VERSION.search(u)}
   s=line.partition('<summary>')[2].partition('</summary>')[0]
   label=re.sub(r'<[^<>]*>','',s).split(':')[0] if s else (LABEL.match(line) or [None,''])[1]
   if label and VERSION.search(label): versions.append(label.strip(' :.'))
   continue
  outside.append(line)
  if in_needed[0]: needed[in_needed[1]]+=len(_words(line))
  else: prose.append(line)
 rest='\n'.join(outside)
 pictures={p for rx in PICTURES for p in rx.findall(text)}
 links={u.rstrip('.,;:') for rx in LINKS for u in rx.findall(rest)}-pictures
 kept=re.findall(re.escape(KEEP)+r'(.*?)'+re.escape(KEEP_END),text,re.S)
 labels=[m.group(1).strip(' :.') for m in map(LABEL.match,outside) if m]
 return dict(heads=heads,commands=[x for x in commands if x.strip()],pictures=pictures,links={u for u in links if not u.startswith('#')},labels=labels,kept=kept,
  needed=needed,versions=versions,rest=rest,guides=guides-pictures,prose=_blocks(prose))

# ---- the check -----------------------------------------------------------------------------------------------------------------------------------
def _some(xs):
 xs=list(dict.fromkeys(xs)); one=lambda x: ' '.join(x.split())[:90]
 return '; '.join(one(x) for x in xs[:NAMED])+(f' and {len(xs)-NAMED} more' if len(xs)>NAMED else '')
def _covered(label,after,archive,noted):
 """A version's own text may go when its release notes are there, or its text is in the archive. A range such as 1.140.0 to 1.152.0 needs both ends."""
 found=[m.group(1) for m in VERSION.finditer(label)]
 if all(noted(v) for v in found) and len(found)==1: return True
 return all(re.search(r'(?<![\d.])'+re.escape(v)+r'(?!\d|\.\d)',archive) for v in found)
def missing(before,after,archive='',noted=lambda v: False):
 """What the README before had that the one after lacks, as a list of sentences ([] when nothing a reader needs is gone). archive: the text of the
 archive page. noted(version): whether release notes for that version exist."""
 a,b=read(before),read(after); out=[]
 have=(after or '').replace('\r\n','\n'); both=have+'\n'+(archive or '').replace('\r\n','\n'); said=_bare(b['rest']+'\n'+(archive or '')); flat=lambda s: ' '.join(s.split())
 gone=[h for h in a['heads'] if h not in b['heads']]
 if gone: out.append('Sections that are gone: '+_some(gone))
 gone=[k for k in a['kept'] if k not in b['kept']]
 if gone: out.append('Text between the keep marks was changed or removed: '+_some(gone))
 both_flat=flat(both); gone=[x.strip().split('\n')[0] for x in a['commands'] if flat(x) not in both_flat]
 if gone: out.append('Commands or examples that are in neither the README nor the archive: '+_some(gone))
 gone=sorted(p for p in a['pictures'] if p not in have)
 if gone: out.append('Pictures that are gone from the README: '+_some(gone))
 gone=sorted(u for u in a['links'] if u not in both and u.split('#')[0] not in both)
 if gone: out.append('Links that are in neither the README nor the archive: '+_some(gone))
 now=both+' '.join(b['links']); gone=sorted(u for u in a['guides']-a['links'] if u not in now and u.rsplit('/',1)[-1] not in now)   # 1.306.5: found by the first real condense
 if gone: out.append("Pages that only a version's text linked and nothing links now: "+_some(gone))
 gone=[x for x in dict.fromkeys(map(_bare,a['labels'])) if x and not re.search(r'(?<!\w)'+re.escape(x)+r'(?!\w)',said)]
 if gone: out.append('Named in the README before and nowhere now: '+_some(gone))
 gone=[k for k,n in a['needed'].items() if n>=12 and k in b['needed'] and b['needed'][k]<n*0.75]
 if gone: out.append('Sections a reader needs whole lost more than a quarter of their words: '+_some(gone))
 still={x for v in b['versions'] for x in (m.group(1) for m in VERSION.finditer(v))}
 gone=[v for v in a['versions'] if not all(m.group(1) in still for m in VERSION.finditer(v)) and not _covered(v,after,archive or '',noted)]
 if gone: out.append('Versions whose text went with no release notes and nothing in the archive: '+_some(gone))
 return out
def swollen(after):
 """What a condense left as a wall of text: a sentence naming the paragraphs, list items and rows longer than LONG ([] when there are none)."""
 xs=[f'"{t[:60].strip()}..." ({len(t):,} characters)' for t in read(after)['prose'] if len(t)>LONG]
 return [f'Paragraphs, list items or rows still longer than {LONG} characters: '+_some(xs)] if xs else []
def grown(before,after):
 """What an ordinary refresh added to a wall of text: the ones over LONG that open as they did before and are longer now."""
 key=lambda t: ' '.join(t.split()[:4]); old={}
 for t in read(before)['prose']: old[key(t)]=max(len(t),old.get(key(t),0))
 xs=[f'"{t[:60].strip()}..." ({old[key(t)]:,} to {len(t):,} characters)' for t in read(after)['prose'] if len(t)>LONG and old.get(key(t),len(t))<len(t)]
 return ['Added to text that was a long list already, where a row or section of its own belongs: '+_some(xs)] if xs else []

# ---- the text for the agent ------------------------------------------------------------------------------------------------------------------------
def detail(notes,versions):
 """The condense part of a README task. notes: the release notes setting (a path that may hold {version}, or ''). versions: how many passed since
 the last condense (0: asked for by hand)."""
 where=f'the release notes ({notes})' if notes else f'{ARCHIVE}'
 return '\n'.join([
  'Condense the README too'+(f': {versions} versions have passed without it' if versions else ', as the owner asked')+'. It stays the same README, only shorter.',
  '- Keep the skeleton: every main section, its order and its heading, the pictures and animations, what the opening says in short, and the README\'s voice.',
  '- Per-version texts (What\'s new, a changelog): keep the newest 5 versions at one or two sentences each, then one link to '+where+' for the rest. '
  'A page that only an old version\'s text links gets its link in that feature\'s row, or in one line of further guides.',
  '- Feature lists and tables: keep every feature by name with its link, in one or two sentences on what it does for the reader. Put near-identical '
  'rows together. Leave settings, limits and button by button steps to the page it links.',
  '- Long paragraphs and list items, in the opening too: one that has grown into a list of features becomes a few main points (three to five, in one or '
  'two sentences), and the rest is left to the feature table; a feature that has no row there gets one. One that explains something is split into '
  f'short paragraphs or a list. Nothing stays longer than {LONG} characters; the hub names what does.',
  '- Leave whole: install, setup and update steps, commands, requirements, license, security contact, credits, and text between '
  f'{KEEP} and {KEEP_END}. Text that a person wrote by hand (file_history says who saved it) you may shorten only where it is a list of versions or features.',
  '- Lose nothing without a trace. Before a text goes, see that its facts stand in the docs page or release notes it links. A text that stands nowhere '
  f'else, such as a version with no release notes, moves word for word to {ARCHIVE} (add to it, newest first, with links that work from there; move with a '
  'script, do not retype), and the README links that page once.',
  '- Do the same in the other copies of the README. The hub compares each README before and after, and names any section, command, link, picture or '
  'version that went missing.',
  '- Say in your answer how long each README was and is.'])
