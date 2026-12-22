"""The .gitignore files of a folder that git does not look after (client aihub-1.91.0). In a git repository git itself says what it ignores
(sync_rules.git_ignored); a folder without one used to send everything its .gitignore leaves out, databases and secrets too.

GitIgnore(root).ignored(name) answers as `git check-ignore --no-index` does (client/tests/test_gitignore.py compares the two): each folder's
.gitignore counts from that folder down, the deepest file and in it the last line that fits decides, `!` takes a name back, and nothing
below an ignored folder can be taken back. Only .gitignore files count, not a person's own global git settings. What to do with an ignored
name (a file already on the hub stays shared) is sync_rules' business."""
import os
import re
import sys

ANY_CASE=os.name=='nt' or sys.platform=='darwin'   # git ignores case there too (core.ignorecase)
POSIX={'alnum':'a-zA-Z0-9','alpha':'a-zA-Z','blank':r' \t','cntrl':r'\x00-\x1f\x7f','digit':'0-9','graph':r'\x21-\x7e','lower':'a-z','print':r'\x20-\x7e',
       'punct':r'!-/:-@\[-`{-~','space':r'\s','upper':'A-Z','xdigit':'a-fA-F0-9'}
class _Never(ValueError): pass
def _bytes(name): return name.encode('utf-8','surrogateescape').decode('latin-1')   # git compares bytes: ? is one byte, so it does not fit an é
def _bracket(pat,i):
 """The regular expression for the [...] that starts at pat[i], and where it ends."""
 i+=1; no=i<len(pat) and pat[i] in '!^'; i+=no; out=''; first=True
 def one(i):
  if pat[i]=='\\': i+=1
  if i>=len(pat): raise _Never
  return pat[i],i+1
 while True:
  if i>=len(pat): raise _Never   # never closed: git takes it for a line that fits nothing
  if pat[i]==']' and not first: break
  first=False
  if pat.startswith('[:',i):
   end=pat.find(']',i+2)
   if end<0: raise _Never
   if pat[end-1]==':' and end-1>=i+2:
    kind=POSIX.get(pat[i+2:end-1])
    if kind is None: raise _Never
    out+=kind; i=end+1; continue
   out+=re.escape('['); i+=1; continue
  low,i=one(i)
  if i+1<len(pat) and pat[i]=='-' and pat[i+1]!=']':
   high,i=one(i+1)
   out+=re.escape(low)+(re.escape(low)+'-'+re.escape(high) if low<=high else '')   # [z-a] is z alone
  else: out+=re.escape(low)
 if not out: return ('[^/]' if no else '(?!)'),i+1
 return ('(?!/)[^'+out+']' if no else '(?!/)['+out+']'),i+1
def _regex(pat):
 out=''; i=0; n=len(pat); plain=re.match(r'[^*?\[\\]*',pat).end()   # git compares the plain start apart, so ** right after it counts too
 while i<n:
  c=pat[i]
  if c=='*':
   j=i
   while j<n and pat[j]=='*': j+=1
   whole=j-i>1 and (i==plain or pat[i-1]=='/')   # ** (or more) as a folder of its own: any depth
   if whole and j<n and pat[j]=='/': out+='(?:.*/)?'; i=j+1; continue
   if whole and j==n: out+='.*'; i=j; continue
   out+='[^/]*'; i=j; continue
  if c=='?': out+='[^/]'; i+=1; continue
  if c=='[': one,i=_bracket(pat,i); out+=one; continue
  if c=='\\':
   i+=1
   if i>=n: raise _Never
  out+=re.escape(pat[i]); i+=1
 return re.compile(out+r'\Z',re.S|re.A|(re.I if ANY_CASE else 0))
def rules(text):
 """The lines of one .gitignore as (takes the name back?, folders only?, by name in any folder below?, regular expression)."""
 out=[]
 for line in text.removeprefix('\xef\xbb\xbf').split('\n'):
  line=line[:-1] if line.endswith('\r') else line
  if line.startswith('#'): continue
  end=len(line)
  while end and line[end-1]==' ' and (len(line[:end-1])-len(line[:end-1].rstrip('\\')))%2==0: end-=1   # a space after a backslash stays
  line=line[:end]; back=line.startswith('!'); line=line[back:]; folder=line.endswith('/'); line=line[:-1] if folder else line
  if not line: continue
  bare='/' not in line; line=line.removeprefix('/')
  try: out.append((back,folder,bare,_regex(line)))
  except (_Never,re.error): continue
 return out
class GitIgnore:
 """read(folder): the bytes of that folder's .gitignore ('' for the top, else 'a/b/'), or None. By default from the disk; a link is not
 followed, as in git. An unreadable one raises: without it nobody knows what must stay on this computer."""
 def __init__(self,root,read=None): self.root,self.read,self.lists,self.folders=root,read or self.from_disk,{},{}
 def from_disk(self,folder):
  p=os.path.join(self.root,folder,'.gitignore')
  if os.path.islink(p) or not os.path.isfile(p): return None
  try:
   with open(p,'rb') as f: return f.read()
  except PermissionError as e:
   raise RuntimeError(f'{folder}.gitignore cannot be read here, so it is not known which files must stay on this computer. Make it readable first; nothing was changed') from e
 def rules_of(self,folder):
  if folder not in self.lists: self.lists[folder]=rules((self.read(folder) or b'').decode('latin-1'))
  return self.lists[folder]
 def _says(self,name,is_folder):
  folder=name[:name.rfind('/')+1]; own=_bytes(name[len(folder):])
  while True:
   for back,only,bare,fits in reversed(self.rules_of(folder)):
    if (is_folder or not only) and fits.match(own if bare else _bytes(name[len(folder):])): return not back
   if not folder: return False
   folder=folder[:folder.rfind('/',0,-1)+1]
 def folder(self,name):
  """Whether the folder `name` ('a/b', no slash at the end) is ignored, or one above it."""
  if not name: return False
  if name not in self.folders: self.folders[name]=self.folder(name.rpartition('/')[0]) or self._says(name,True)
  return self.folders[name]
 def ignored(self,name): return self.folder(name.rpartition('/')[0]) or self._says(name,False)
