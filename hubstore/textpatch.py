"""Text edits to one file: exact replacements and unified diffs. Pure functions, no database; patch_files (hubstore/patches.py) uses them.
Lines keep their own endings: untouched lines are never rewritten, and added lines take the file's usual ending (CRLF or LF).
merge3 merges two changes made to the same text line by line (patch_files and checkpoint with merge=true)."""
import difflib, re

HUNK=re.compile(r'^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@')
class PatchError(ValueError): pass

def newline(text):
 """The line ending most of the file uses."""
 crlf=text.count('\r\n')
 return '\r\n' if crlf and crlf>=text.count('\n')-crlf else '\n'
def _where(text,old):
 """A hint for an `old` that was not found: the lines where its first line appears."""
 first=next((l.strip() for l in old.splitlines() if l.strip()),'')
 if not first: return ''
 hits=[str(i) for i,line in enumerate(text.splitlines(),1) if first in line][:5]
 return f' Its first line appears at line {", ".join(hits)}: check the lines after it.' if hits else ' Not even its first line is in the file: read the current file first.'
def replace(text,old,new,every=False):
 """Replace the exact text `old` with `new`. `old` must occur once, or pass every=True to replace each one. Returns (text, count).
 An `old` written with LF line breaks also matches the same lines in a CRLF file (and `new` then gets CRLF too)."""
 if not isinstance(old,str) or not old: raise PatchError('`old` must be the exact text to replace (not empty)')
 if not isinstance(new,str): raise PatchError('`new` must be text')
 if not isinstance(every,bool): raise PatchError('`all` must be true or false')
 n=text.count(old)
 if not n and '\n' in old and '\r\n' not in old and '\r\n' in text:
  crlf=old.replace('\n','\r\n'); n=text.count(crlf)
  if n: old,new=crlf,new.replace('\r\n','\n').replace('\n','\r\n')
 if not n: raise PatchError('`old` was not found: it must match the file exactly, spaces and line breaks included.'+_where(text,old))
 if n>1 and not every: raise PatchError(f'`old` occurs {n} times: add surrounding lines so it is unique, or pass all=true to replace every one')
 return (text.replace(old,new) if every else text.replace(old,new,1)),(n if every else 1)
def _split(text):
 """[(content, ending)] for each line; the last line's ending is '' when the file does not end with a line break."""
 out=[]
 for line in text.splitlines(keepends=True):
  body=line.rstrip('\r\n'); out.append((body,line[len(body):]))
 return out
def _hunks(diff):
 """Parse a unified diff of one file into hunks: (old_start, [(op, text)], old_no_eol, new_no_eol). File headers are skipped."""
 if not isinstance(diff,str) or '@@' not in diff: raise PatchError('`diff` must be a unified diff with @@ hunk headers (as made by diff -u or git diff)')
 hunks=[]; cur=None; seen_hunk=False
 for line in diff.replace('\r\n','\n').rstrip('\n').split('\n'):
  m=HUNK.match(line)
  if m:
   cur=[int(m.group(1)),[],False,False]; hunks.append(cur); seen_hunk=True; continue
  if cur is None:
   if line.startswith(('diff ','index ','--- ','+++ ','new file','deleted file','similarity','rename ','old mode','new mode')) or not line.strip(): continue
   raise PatchError('Text before the first @@ hunk header is not a diff header: '+line[:80])
  if seen_hunk and line.startswith(('+++ ','diff --git')): raise PatchError('A diff edit changes one file: give each file its own edit')
  if line.startswith('\\'):
   if not cur[1]: raise PatchError('"\\ No newline at end of file" must follow a line')
   op=cur[1][-1][0]
   if op in '- ': cur[2]=True
   if op in '+ ': cur[3]=True
   continue
  op,text=(line[0],line[1:]) if line else (' ','')   # an empty line is blank context whose leading space was trimmed
  if op not in ' -+': raise PatchError('Each hunk line must start with a space, - or +: '+line[:80])
  cur[1].append((op,text))
 if not hunks: raise PatchError('No hunks in the diff')
 return hunks
def _matches(lines,at,before,loose):
 if at<0 or at+len(before)>len(lines): return False
 if loose: return all(lines[at+i][0].rstrip()==b.rstrip() for i,b in enumerate(before))
 return all(lines[at+i][0]==b for i,b in enumerate(before))
def _locate(lines,before,want,cursor):
 """Where the hunk's old lines are: at the line the header names when they match there, else the nearest exact match after the previous hunk,
 else the nearest match ignoring trailing spaces. None when they are nowhere."""
 if not before: return max(cursor,min(want,len(lines)))
 for loose in (False,True):
  if _matches(lines,want,before,loose) and want>=cursor: return want
  found=[i for i in range(cursor,len(lines)-len(before)+1) if _matches(lines,i,before,loose)]
  if found: return min(found,key=lambda i:abs(i-want))
 return None
def apply_diff(text,diff):
 """Apply a unified diff to `text`. Each hunk's context and removed lines must be in the file (a hunk that moved a few lines is still found);
 the header's line counts are not trusted, only its start line, to place the hunk. Returns (text, hunks applied)."""
 lines=_split(text); nl=newline(text); cursor=0; offset=0; tail=None
 last_end=lines[-1][1] if lines else nl   # with no end-of-file markers, the file keeps the ending it had
 for n,(start,ops,old_eol,new_eol) in enumerate(_hunks(diff),1):
  before=[t for op,t in ops if op!='+']
  want=max(0,start-1 if before else start)+offset
  at=_locate(lines,before,want,cursor)
  if at is None:
   first=next((t for op,t in ops if op!='+' and t.strip()),'')
   near=[i+1 for i,(body,_) in enumerate(lines) if first and body.strip()==first.strip()][:3]
   raise PatchError(f'Hunk {n} (@@ -{start}) does not match the current file: its context and - lines must be exactly as they are now'+(f' (its first line is at line {", ".join(map(str,near))})' if near else '')+'. Read the file and make the diff again.')
  old=lines[at:at+len(before)]; k=0; after=[]
  for op,t in ops:
   if op==' ': after.append(old[k]); k+=1
   elif op=='-': k+=1
   else: after.append((t,nl))
  lines[at:at+len(before)]=after
  if at+len(after)==len(lines): tail=(old_eol,new_eol)
  offset=at-(start-1 if before else start)+len(after)-len(before); cursor=at+len(after)
 lines=[(body,end or nl) for body,end in lines[:-1]]+lines[-1:]   # a line that is no longer last needs its line break
 if lines and tail:
  body,end=lines[-1]
  if tail[1]: lines[-1]=(body,'')
  elif tail[0]: lines[-1]=(body,end or nl)
  else: lines[-1]=(body,last_end)
 return ''.join(b+e for b,e in lines),n
def _line_key(line): return line.rstrip('\r\n')
def _hunks3(base,other):
 """The changes that turn `base` into `other` (lists of lines with their endings): [(start, end, lines)] over base line indexes. Lines that
 differ only in their ending count as equal."""
 sm=difflib.SequenceMatcher(None,[_line_key(l) for l in base],[_line_key(l) for l in other],autojunk=False)
 return [(i1,i2,other[j1:j2]) for tag,i1,i2,j1,j2 in sm.get_opcodes() if tag!='equal']
def _touches(a,b):
 """True when two changes touch the same base lines: their ranges overlap, an insertion falls strictly inside the other's range, or both insert
 at the same place. Changes to neighbouring lines do not touch."""
 (s1,e1),(s2,e2)=a[:2],b[:2]
 if s1==e1 and s2==e2: return s1==s2
 if s1==e1: return s2<s1<e2
 if s2==e2: return s1<s2<e1
 return s1<e2 and s2<e1
def _same_change(a,b): return a[:2]==b[:2] and [_line_key(l) for l in a[2]]==[_line_key(l) for l in b[2]]
def _ending(lines,want,have):
 """Lines with their endings changed to `want` when their text used `have` (the last line keeps having none)."""
 if want==have: return list(lines)
 return [_line_key(l)+want if l!=_line_key(l) else l for l in lines]
def merge3(base,ours,theirs):
 """Merge two edits of the same text, line by line. `ours` and `theirs` each started from `base`. Returns (text, []) when the changes touch
 different lines (both kept), or (None, conflicts) with each conflict as (first, last) base line numbers (1-based; last=first-1 for an insertion
 after line first-1). Changes made the same way on both sides are not conflicts. Lines that differ only in their ending count as equal; the
 result keeps `ours`' line ending style."""
 if ours==theirs: return ours,[]
 if base==ours: return theirs,[]
 if base==theirs: return ours,[]
 b=base.splitlines(keepends=True); o=ours.splitlines(keepends=True); t=theirs.splitlines(keepends=True)
 nb,no,nt=newline(base),newline(ours),newline(theirs)
 mine=[(s,e,l,'o') for s,e,l in _hunks3(b,o)]; other=[(s,e,l,'t') for s,e,l in _hunks3(b,t)]
 conflicts=[]; keep=[]
 for h in other:
  clash=[m for m in mine if _touches(h,m)]
  if not clash: keep.append(h); continue
  if len(clash)==1 and _same_change(h,clash[0]): continue   # the same change on both sides
  first=min([h[0]]+[m[0] for m in clash]); last=max([h[1]]+[m[1] for m in clash])
  conflicts.append((first+1,last))
 if conflicts: return None,sorted(set(conflicts))
 out=[]; pos=0
 for s,e,lines,side in sorted(mine+keep,key=lambda h:(h[0],h[1])):
  out+=_ending(b[pos:s],no,nb); out+=lines if side=='o' else _ending(lines,no,nt); pos=max(pos,e)
 out+=_ending(b[pos:],no,nb)
 out=[l if l!=_line_key(l) or i==len(out)-1 else l+no for i,l in enumerate(out)]   # a line that is no longer last needs its line break
 return ''.join(out),[]
