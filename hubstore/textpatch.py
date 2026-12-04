"""Text edits to one file: exact replacements and unified diffs. Pure functions, no database; patch_files (hubstore/patches.py) uses them.
Lines keep their own endings: untouched lines are never rewritten, and added lines take the file's usual ending (CRLF or LF).
merge3 merges two changes made to the same text line by line (patch_files and checkpoint with merge=true)."""
import difflib, re
from collections import Counter

HUNK=re.compile(r'^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@')
class PatchError(ValueError): pass
# A line diff without difflib's popular-line heuristic is exact, but on text that repeats the same lines it slows down sharply (2,000 identical
# lines took 86 seconds), and saves run it under the hub's write lock. Past EXACT_PAIRS pairs of equal lines it uses the heuristic, which still
# gives a correct diff; past HEURISTIC_PAIRS (about two seconds' work) it gives up and the caller treats the file as too repetitive to compare.
EXACT_PAIRS,HEURISTIC_PAIRS=150_000,500_000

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
def replace(text,old,new,every=False,limit=None):
 """Replace the exact text `old` with `new`. `old` must occur once, or pass every=True to replace each one. Returns (text, count).
 An `old` written with LF line breaks also matches the same lines in a CRLF file (and `new` then gets CRLF too). `limit`: the longest result
 allowed (characters), checked before the text is built, so a short `old` replaced everywhere by a long `new` cannot fill the hub's memory."""
 if not isinstance(old,str) or not old: raise PatchError('`old` must be the exact text to replace (not empty)')
 if not isinstance(new,str): raise PatchError('`new` must be text')
 if not isinstance(every,bool): raise PatchError('`all` must be true or false')
 n=text.count(old)
 if not n and '\n' in old and '\r\n' not in old and '\r\n' in text:
  crlf=old.replace('\n','\r\n'); n=text.count(crlf)
  if n: old,new=crlf,new.replace('\r\n','\n').replace('\n','\r\n')
 if not n: raise PatchError('`old` was not found: it must match the file exactly, spaces and line breaks included.'+_where(text,old))
 if n>1 and not every: raise PatchError(f'`old` occurs {n} times: add surrounding lines so it is unique, or pass all=true to replace every one')
 size=len(text)+(n if every else 1)*(len(new)-len(old))
 if limit is not None and size>limit: raise PatchError(f'the result would be {size} characters, more than one save may add ({limit} for this file): replace fewer at a time')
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
def _line_pairs(a,b,popular_out=False):
 """How many (line of a, line of b) pairs are equal: the work an exact line diff can take. popular_out leaves out the lines difflib's
 heuristic ignores (those making up more than 1% of b, once b has 200 lines)."""
 counts=Counter(b)
 if popular_out and len(b)>=200: counts={k:v for k,v in counts.items() if v<=len(b)//100+1}
 return sum(counts.get(x,0) for x in a)
def line_opcodes(a,b):
 """difflib opcodes that turn the list `a` into the list `b`: exact for ordinary text, difflib's popular-line heuristic for very repetitive
 text, and None when even that would take too long (the caller then treats the file as too repetitive to compare). Lines both lists start
 and end with are matched first, so one edit in a repetitive file is still found exactly."""
 n=min(len(a),len(b)); p=0
 while p<n and a[p]==b[p]: p+=1
 s=0
 while s<n-p and a[-1-s]==b[-1-s]: s+=1
 ma,mb=a[p:len(a)-s],b[p:len(b)-s]
 if _line_pairs(ma,mb)<=EXACT_PAIRS: ops=difflib.SequenceMatcher(None,ma,mb,autojunk=False).get_opcodes()
 elif _line_pairs(ma,mb,popular_out=True)<=HEURISTIC_PAIRS: ops=difflib.SequenceMatcher(None,ma,mb,autojunk=True).get_opcodes()
 else: return None
 out=[('equal',0,p,0,p)] if p else []
 out+=[(tag,i1+p,i2+p,j1+p,j2+p) for tag,i1,i2,j1,j2 in ops]
 if s: out.append(('equal',len(a)-s,len(a),len(b)-s,len(b)))
 return out
def _span(start,count): return f'{start+1 if count else start},{count}' if count!=1 else str(start+1)
def unified_lines(a,b,fromfile='',tofile='',n=3,lineterm='\n'):
 """difflib.unified_diff, except that text too repetitive to compare in time (see line_opcodes) comes out as one hunk that removes every old
 line and adds every new one, so a file built to be slow to compare cannot hold up a diff view or a dry run."""
 if _line_pairs(a,b,popular_out=True)<=HEURISTIC_PAIRS: yield from difflib.unified_diff(a,b,fromfile,tofile,n=n,lineterm=lineterm); return
 if a==b: return
 yield f'--- {fromfile}{lineterm}'; yield f'+++ {tofile}{lineterm}'; yield f'@@ -{_span(0,len(a))} +{_span(0,len(b))} @@{lineterm}'
 yield from ('-'+line for line in a); yield from ('+'+line for line in b)
def _hunks3(base,other):
 """The changes that turn `base` into `other` (lists of lines with their endings): [(start, end, lines)] over base line indexes, or None when
 the text is too repetitive to compare in time. Lines that differ only in their ending count as equal."""
 ops=line_opcodes([_line_key(l) for l in base],[_line_key(l) for l in other])
 return None if ops is None else [(i1,i2,other[j1:j2]) for tag,i1,i2,j1,j2 in ops if tag!='equal']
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
 ho,ht=_hunks3(b,o),_hunks3(b,t)
 if ho is None or ht is None: return None,[(1,len(b))]   # too repetitive to merge line by line in time: the whole file is one conflict
 mine=[(s,e,l,'o') for s,e,l in ho]; other=[(s,e,l,'t') for s,e,l in ht]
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
