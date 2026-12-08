"""A fake GitHub and GitLab for the Git link's tests (hub 1.60.0): the REST calls hubstore/git_remote.py makes, kept in memory, with real Git
blob ids (so the hub's own blob ids match) and made-up 40-hex tree and commit ids. Tests swap it in for git_remote._git_http. It is not a
forge: just enough of each API to make commits, move branches, open, merge and close pull requests and report checks the way they do.
1.86.0: a signed commit gets its real Git id and GitHub's verification (the signature is checked against signing_keys, the account's signing
keys); GitLab's commit call takes force."""
import base64, hashlib, json, struct
from urllib.parse import parse_qs, unquote, urlsplit
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
from hubstore.git_remote import git_blob_id
from hubstore.git_sign import commit_id, commit_object

def _read(b,i):
 n=struct.unpack('>I',b[i:i+4])[0]; return b[i+4:i+4+n],i+4+n
def ssh_verify(armored,message,public_lines):
 """GitHub's verdict on an SSH signature of message: valid, unknown_key (no signing key of the account made it) or invalid."""
 try:
  blob=base64.b64decode(''.join(armored.strip().split('\n')[1:-1]))
  assert blob[:6]==b'SSHSIG' and struct.unpack('>I',blob[6:10])[0]==1; i=10
  pk,i=_read(blob,i); ns,i=_read(blob,i); _,i=_read(blob,i); ha,i=_read(blob,i); sig,i=_read(blob,i)
  assert ns==b'git' and ha in (b'sha512',b'sha256')
 except (AssertionError,ValueError,struct.error): return 'invalid'
 line=next((l for l in public_lines if base64.b64decode(l.split()[1])==pk),None)
 if not line: return 'unknown_key'
 digest=(hashlib.sha512 if ha==b'sha512' else hashlib.sha256)(message).digest()
 signed=b'SSHSIG'+struct.pack('>I',3)+b'git'+struct.pack('>I',0)+struct.pack('>I',len(ha))+ha+struct.pack('>I',len(digest))+digest
 alg,j=_read(sig,0); raw,_=_read(sig,j); pub=serialization.load_ssh_public_key(line.encode())
 try:
  if alg==b'ssh-ed25519': pub.verify(raw,signed)
  elif alg in (b'rsa-sha2-512',b'rsa-sha2-256'): pub.verify(raw,signed,padding.PKCS1v15(),hashes.SHA512() if alg.endswith(b'512') else hashes.SHA256())
  else:
   r,k=_read(raw,0); s,_=_read(raw,k); h={b'ecdsa-sha2-nistp256':hashes.SHA256,b'ecdsa-sha2-nistp384':hashes.SHA384,b'ecdsa-sha2-nistp521':hashes.SHA512}[alg]
   pub.verify(encode_dss_signature(int.from_bytes(r,'big'),int.from_bytes(s,'big')),signed,ec.ECDSA(h()))
 except (InvalidSignature,KeyError): return 'invalid'
 return 'valid'

class FakeForge:
 def __init__(self,provider='github',repo='octo/app',branch='main',files=None,push=True,api=''):
  self.provider=provider; self.repo=repo; self.push_ok=push; self.n=0
  self.api=api or ('https://api.github.com' if provider=='github' else 'https://gitlab.com/api/v4')
  self.blobs={}; self.trees={}; self.commits={}; self.branches={}; self.prs={}; self.statuses={}; self.pipelines={}
  self.calls=[]; self.fail=None   # fail: (status, message) for the next calls, or a function(method, path) returning one or None
  self.signing_keys=[]            # the account's SSH signing keys (OpenSSH public key lines), for GitHub's verification
  self.token='tok-'+repo.replace('/','-')
  if files is not None: self.branches[branch]=self._commit(None,{p:(self._blob(d),'100644') for p,d in files.items()},'Initial commit','Repo Owner','owner@example.com')
 # ---- the repository ----
 def _blob(self,data):
  if isinstance(data,str): data=data.encode()
  b=git_blob_id(data); self.blobs[b]=data; return b
 def _id(self,*parts):
  self.n+=1; return hashlib.sha1(json.dumps([self.n,*parts],sort_keys=True,default=str).encode()).hexdigest()
 def _tree(self,files):
  t=self._id('tree',sorted(files.items())); self.trees[t]=dict(files); return t
 def _commit(self,parent,files,message,name,email):
  sha=self._id('commit',parent,message); self.commits[sha]=dict(tree=self._tree(files),parents=[parent] if parent else [],message=message,name=name,email=email)
  return sha
 def files(self,ref='main'):
  sha=self.branches.get(ref,ref)
  return {p:self.blobs[b].decode() for p,(b,m) in self.trees[self.commits[sha]['tree']].items()}
 def head(self,branch='main'): return self.branches.get(branch)
 def push(self,changes,message='Change in Git',branch='main',name='Dana Dev',email='dana@example.com'):
  """Someone pushes to the branch: changes {path: text, or None to delete}."""
  head=self.branches[branch]; files=dict(self.trees[self.commits[head]['tree']])
  for p,d in changes.items():
   if d is None: files.pop(p,None)
   else: files[p]=(self._blob(d),files.get(p,(None,'100644'))[1])
  self.branches[branch]=self._commit(head,files,message,name,email); return self.branches[branch]
 def set_check(self,sha,state,name='ci/test'):
  """A check run on a commit: success, failure or pending (GitHub check runs; a GitLab pipeline)."""
  self.statuses.setdefault(sha,{})[name]=state
 def log(self,branch='main'):
  out=[]; sha=self.branches[branch]
  while sha: c=self.commits[sha]; out.append(dict(sha=sha,**c)); sha=(c['parents'] or [None])[0]
  return out
 # ---- the network ----
 def http(self,method,url,headers,body,allow_local):
  u=urlsplit(url); assert url.startswith(self.api),url
  path=unquote(u.path[len(urlsplit(self.api).path):]); q={k:v[0] for k,v in parse_qs(u.query).items()}
  self.calls.append((method,path))
  auth=headers.get('Authorization','')[7:] if self.provider=='github' else headers.get('PRIVATE-TOKEN','')
  if auth!=self.token: return self._answer(401,{'message':'Bad credentials'})
  fail=self.fail(method,path) if callable(self.fail) else self.fail
  if fail: return self._answer(fail[0],{'message':fail[1]})
  data=json.loads(body) if body else None
  try: return (self._github if self.provider=='github' else self._gitlab)(method,path,q,data)
  except KeyError: return self._answer(404,{'message':'Not Found'})
 def _answer(self,status,data,head=None,raw=None):
  return status,dict(head or {}),raw if raw is not None else (json.dumps(data).encode() if data is not None else b'')
 def _apply(self,base_tree,entries):
  files=dict(self.trees[base_tree]) if base_tree else {}
  for e in entries:
   if e.get('sha') is None: files.pop(e['path'],None)
   else: files[e['path']]=(e['sha'],e.get('mode','100644'))
  return files
 def _merge_pr(self,pr,squash=False):
  """Merge a request onto its target: the files it changed since it started, put on the target's newest commit."""
  base=self.trees[self.commits[pr['base_sha']]['tree']]; mine=self.trees[self.commits[self.branches[pr['head']]]['tree']]
  target=self.branches[pr['base']]; files=dict(self.trees[self.commits[target]['tree']])
  for p in set(base)|set(mine):
   if base.get(p)!=mine.get(p):
    if p in mine: files[p]=mine[p]
    else: files.pop(p,None)
  self.branches[pr['base']]=self._commit(target,files,('Squashed: ' if squash else 'Merge pull request: ')+pr['title'],'Repo Owner','owner@example.com')
  pr['state']='merged'
 def _checks(self,sha): return self.statuses.get(sha,{})
 def _github(self,method,path,q,data):
  base='/repos/'+self.repo
  if path==base and method=='GET': return self._answer(200,dict(default_branch='main',permissions=dict(push=self.push_ok),html_url='https://github.com/'+self.repo))
  rest=path[len(base):]
  if rest.startswith('/git/ref/heads/') and method=='GET':
   return self._answer(200,dict(object=dict(sha=self.branches[rest[len('/git/ref/heads/'):]])))
  if rest.startswith('/git/commits/') and method=='GET':
   sha=rest[len('/git/commits/'):]; c=self.commits[sha]
   return self._answer(200,dict(sha=sha,tree=dict(sha=c['tree']),parents=[dict(sha=p) for p in c['parents']],message=c['message'],author=dict(name=c['name'],email=c['email'])))
  if rest.startswith('/git/trees/') and method=='GET':
   t=self.trees[rest[len('/git/trees/'):]]
   return self._answer(200,dict(truncated=False,tree=[dict(path=p,mode=m,type='blob',sha=b) for p,(b,m) in sorted(t.items())]))
  if rest.startswith('/git/blobs/') and method=='GET':
   return self._answer(200,dict(content=base64.b64encode(self.blobs[rest[len('/git/blobs/'):]]).decode(),encoding='base64'))
  if rest.startswith('/compare/'):
   a,b=rest[len('/compare/'):].split('...'); out=[]; sha=b
   while sha and sha!=a: c=self.commits[sha]; out.append(dict(sha=sha,commit=dict(message=c['message'],author=dict(name=c['name'],email=c['email'])))); sha=(c['parents'] or [None])[0]
   return self._answer(200,dict(commits=out[::-1]))
  if rest=='/git/blobs' and method=='POST': return self._answer(201,dict(sha=self._blob(base64.b64decode(data['content']))))
  if rest=='/git/trees' and method=='POST': return self._answer(201,dict(sha=self._tree(self._apply(data.get('base_tree'),data['tree']))))
  if rest=='/git/commits' and method=='POST':
   sig=data.get('signature'); answer={}
   if sig:   # GitHub writes the signature into the commit's gpgsig header: its id is the real Git id of that object
    payload=commit_object(data['tree'],data['parents'],data['author'],data['committer'],data['message'])
    sha=commit_id(commit_object(data['tree'],data['parents'],data['author'],data['committer'],data['message'],sig))
    reason=ssh_verify(sig,payload,self.signing_keys)
    answer['verification']=dict(verified=reason=='valid',reason=reason,signature=sig,payload=payload.decode())
   else: sha=self._id('commit',data)
   self.commits[sha]=dict(tree=data['tree'],parents=data['parents'],message=data['message'],name=data['author']['name'],email=data['author']['email'],author=data['author'],
                          committer=data.get('committer'),signature=sig)
   return self._answer(201,dict(sha=sha,**answer))
  if rest=='/git/refs' and method=='POST':
   name=data['ref'][len('refs/heads/'):]
   if name in self.branches: return self._answer(422,dict(message='Reference already exists'))
   self.branches[name]=data['sha']; return self._answer(201,dict(ref=data['ref']))
  if rest.startswith('/git/refs/heads/'):
   name=rest[len('/git/refs/heads/'):]
   if method=='DELETE':
    if name not in self.branches: return self._answer(422,dict(message='Reference does not exist'))
    del self.branches[name]; return self._answer(204,None)
   if method=='PATCH':
    new=data['sha']; old=self.branches[name]
    if not data.get('force') and old not in self._ancestors(new): return self._answer(422,dict(message='Update is not a fast forward'))
    self.branches[name]=new; return self._answer(200,dict(object=dict(sha=new)))
  if rest=='/pulls' and method=='GET':
   owner,_,head=q['head'].partition(':')
   return self._answer(200,[dict(number=n,html_url=f'https://github.com/{self.repo}/pull/{n}',head=dict(ref=p['head'])) for n,p in self.prs.items()
                            if p['state']=='open' and p['head']==head and p['base']==q['base'] and owner==self.repo.split('/')[0]])
  if rest=='/pulls' and method=='POST':
   if any(p['state']=='open' and p['head']==data['head'] and p['base']==data['base'] for p in self.prs.values()):
    return self._answer(422,dict(message=f"A pull request already exists for {data['head']}."))
   n=len(self.prs)+1; self.prs[n]=dict(title=data['title'],head=data['head'],base=data['base'],body=data['body'],state='open',base_sha=self.branches[data['base']])
   return self._answer(201,dict(number=n,html_url=f'https://github.com/{self.repo}/pull/{n}'))
  if rest.startswith('/pulls/'):
   parts=rest.split('/'); n=int(parts[2]); pr=self.prs[n]
   if len(parts)==4 and parts[3]=='merge' and method=='PUT':
    if pr['state']!='open': return self._answer(405,dict(message='Pull Request is not mergeable'))
    if data.get('sha') and data['sha']!=self.branches[pr['head']]: return self._answer(409,dict(message='Head branch was modified. Review and try the merge again.'))
    self._merge_pr(pr,data.get('merge_method')=='squash'); return self._answer(200,dict(merged=True))
   if method=='PATCH': pr['state']='closed' if data.get('state')=='closed' else pr['state']; return self._answer(200,{})
   return self._answer(200,dict(state='open' if pr['state']=='open' else 'closed',merged=pr['state']=='merged',head=dict(sha=self.branches.get(pr['head'],'')),html_url=f'https://github.com/{self.repo}/pull/{n}'))
  if rest.startswith('/commits/') and rest.endswith('/status'): return self._answer(200,dict(statuses=[]))
  if rest.startswith('/commits/') and rest.endswith('/check-runs'):
   sha=rest.split('/')[2]
   runs=[dict(name=k,status='completed' if v!='pending' else 'in_progress',conclusion=v if v!='pending' else None) for k,v in self._checks(sha).items()]
   return self._answer(200,dict(check_runs=runs))
  return self._answer(404,dict(message='Not Found'))
 def _ancestors(self,sha):
  out=set()
  while sha: out.add(sha); sha=(self.commits[sha]['parents'] or [None])[0]
  return out
 def _gitlab(self,method,path,q,data):
  base='/projects/'+self.repo
  if path==base and method=='GET': return self._answer(200,dict(default_branch='main',permissions=dict(project_access=dict(access_level=40 if self.push_ok else 20)),web_url='https://gitlab.com/'+self.repo))
  rest=path[len(base):]
  if rest.startswith('/repository/branches/'):
   name=rest[len('/repository/branches/'):]
   if method=='DELETE': self.branches.pop(name,None); return self._answer(204,None)
   return self._answer(200,dict(commit=dict(id=self.branches[name])))
  if rest.startswith('/repository/commits/') and rest.endswith('/statuses'): return self._answer(200,[])
  if rest.startswith('/repository/commits/') and method=='GET':
   sha=rest[len('/repository/commits/'):]; c=self.commits[sha]
   return self._answer(200,dict(id=sha,parent_ids=c['parents'],message=c['message'],author_name=c['name'],author_email=c['email']))
  if rest=='/repository/tree':
   t=sorted(self.trees[self.commits[q['ref']]['tree']].items()); page=int(q.get('page','1')); per=int(q.get('per_page','100'))
   rows=[dict(path=p,mode=m,type='blob',id=b) for p,(b,m) in t[(page-1)*per:page*per]]
   return self._answer(200,rows,head={'X-Next-Page':str(page+1) if page*per<len(t) else ''})
  if rest.startswith('/repository/blobs/') and rest.endswith('/raw'): return self._answer(200,None,raw=self.blobs[rest.split('/')[3]])
  if rest=='/repository/compare':
   out=[]; sha=q['to']
   while sha and sha!=q['from']: c=self.commits[sha]; out.append(dict(id=sha,message=c['message'],author_name=c['name'],author_email=c['email'])); sha=(c['parents'] or [None])[0]
   return self._answer(200,dict(commits=out[::-1]))
  if rest=='/repository/commits' and method=='POST':
   branch=data['branch']
   if data.get('start_sha'):
    if branch in self.branches and not data.get('force'): return self._answer(400,dict(message='A branch with this name already exists'))
    head=data['start_sha']
   else: head=self.branches[branch]
   files=dict(self.trees[self.commits[head]['tree']])
   for a in data['actions']:
    if a.get('last_commit_id') and a['last_commit_id']!=head:
     was=self.trees[self.commits[a['last_commit_id']]['tree']].get(a['file_path'])
     if was!=files.get(a['file_path']): return self._answer(400,dict(message=f"A file with this name has changed since {a['last_commit_id'][:8]}"))
    if a['action']=='delete': files.pop(a['file_path'],None)
    else: files[a['file_path']]=(self._blob(base64.b64decode(a['content'])),files.get(a['file_path'],(None,'100644'))[1])
   sha=self._commit(head,files,data['commit_message'],data['author_name'],data['author_email']); self.branches[branch]=sha
   return self._answer(201,dict(id=sha,parent_ids=[head]))
  if rest=='/merge_requests' and method=='GET':
   return self._answer(200,[dict(iid=n,web_url=f'https://gitlab.com/{self.repo}/-/merge_requests/{n}') for n,p in self.prs.items()
                            if p['state']=='open' and p['head']==q['source_branch'] and p['base']==q['target_branch']])
  if rest=='/merge_requests' and method=='POST':
   if any(p['state']=='open' and p['head']==data['source_branch'] and p['base']==data['target_branch'] for p in self.prs.values()):
    return self._answer(409,dict(message='Another open merge request already exists for this source branch'))
   n=len(self.prs)+1; self.prs[n]=dict(title=data['title'],head=data['source_branch'],base=data['target_branch'],body=data['description'],state='open',base_sha=self.branches[data['target_branch']])
   return self._answer(201,dict(iid=n,web_url=f'https://gitlab.com/{self.repo}/-/merge_requests/{n}'))
  if rest.startswith('/merge_requests/'):
   parts=rest.split('/'); n=int(parts[2]); pr=self.prs[n]
   if len(parts)==4 and parts[3]=='merge':
    if data.get('sha') and data['sha']!=self.branches[pr['head']]: return self._answer(409,dict(message='SHA does not match HEAD of source branch'))
    self._merge_pr(pr,data.get('squash')); self.branches.pop(pr['head'],None); return self._answer(200,{})
   if method=='PUT': pr['state']='closed' if data.get('state_event')=='close' else pr['state']; return self._answer(200,{})
   return self._answer(200,dict(state={'open':'opened'}.get(pr['state'],pr['state']),sha=self.branches.get(pr['head'],''),web_url=f'https://gitlab.com/{self.repo}/-/merge_requests/{n}'))
  if rest=='/pipelines':
   st=self._checks(q['sha'])
   if not st: return self._answer(200,[])
   v=list(st.values()); state='failed' if 'failure' in v else 'running' if 'pending' in v else 'success'
   return self._answer(200,[dict(id=7,status=state)])
  return self._answer(404,dict(message='404 Not Found'))
