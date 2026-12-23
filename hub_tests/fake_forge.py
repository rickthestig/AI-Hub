"""A fake GitHub and GitLab for the Git link's tests (hub 1.60.0): the REST calls hubstore/git_remote.py makes, kept in memory, with real Git
blob ids (so the hub's own blob ids match) and made-up 40-hex tree and commit ids. Tests swap it in for git_remote._git_http. It is not a
forge: just enough of each API to make commits, move branches, open, merge and close pull requests and report checks the way they do.
1.86.0: a signed commit gets its real Git id and GitHub's verification (the signature is checked against signing_keys, the account's signing
keys); GitLab's commit call takes force.
1.245.0 (hubstore/git_work.py): issues with labels, assignees and comments, comments and conflicts on pull requests, their files, the jobs of a failed
check with a log behind a redirect to another host, permissions a token lacks (lacks), a repository that was renamed (was) and pages of 100."""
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
  self.id=4711; self.was=[]; self.lacks=set(); self.issues={}; self.notes={}; self.logs={}; self.left=None; self.members={}; self.no_issues=False   # 1.245.0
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
  u=urlsplit(url)
  if u.hostname=='logs.example.com':   # GitHub's log store: a signed address, never the token
   assert 'Authorization' not in headers and 'PRIVATE-TOKEN' not in headers; self.calls.append((method,url)); return self._answer(200,None,raw=self.logs[int(u.path[1:])].encode())
  assert url.startswith(self.api),url
  path=unquote(u.path[len(urlsplit(self.api).path):]); q={k:v[0] for k,v in parse_qs(u.query).items()}
  self.calls.append((method,path))
  auth=headers.get('Authorization','')[7:] if self.provider=='github' else headers.get('PRIVATE-TOKEN','')
  if auth!=self.token: return self._answer(401,{'message':'Bad credentials'})
  fail=self.fail(method,path) if callable(self.fail) else self.fail
  if fail: return self._answer(fail[0],{'message':fail[1]})
  data=json.loads(body) if body else None
  if self.left is not None and self.left<=0: return self._answer(403,{'message':'API rate limit exceeded'},head={'x-ratelimit-remaining':'0','x-ratelimit-reset':str(int(self.reset))})
  old=next((r for r in self.was if path.startswith(('/repos/' if self.provider=='github' else '/projects/')+r)),None)
  if old: return self._answer(301,{'message':'Moved Permanently'},head={'location':self.api+(f'/repositories/{self.id}' if self.provider=='github' else f'/projects/{self.id}')})
  if path in (f'/repositories/{self.id}',f'/projects/{self.id}'): return self._answer(200,dict(id=self.id,full_name=self.repo,path_with_namespace=self.repo))
  try:
   got=self._work(method,path[len(('/repos/' if self.provider=='github' else '/projects/')+self.repo):],q,data)
   if got: return got if self.left is None else (got[0],dict(got[1],**{'x-ratelimit-remaining':str(self.left)}),got[2])
  except KeyError: return self._answer(404,{'message':'Not Found'})
  try: return (self._github if self.provider=='github' else self._gitlab)(method,path,q,data)
  except KeyError: return self._answer(404,{'message':'Not Found'})
 # ---- 1.245.0: issues, comments, jobs and logs ----
 def issue(self,title,body='',labels=(),author='dana',assignees=()):
  n=len(self.issues)+len(self.prs)+101; self.issues[n]=dict(title=title,body=body,labels=list(labels),author=author,assignees=list(assignees),state='open',updated=1,pr=False); return n
 def edit(self,n,**f): self.issues[n].update(f,updated=self.issues[n]['updated']+1)
 def say(self,where,text,who='dana',role='MEMBER',**f):
  """A comment: where is an issue's number, or ('line'|'review'|'talk', a pull request's number)."""
  self.n+=1; self.notes.setdefault(where,[]).append(dict(id=self.n,body=text,user=dict(login=who),author=dict(username=who,id=who.__hash__()%10**6),author_association=role,created_at=f'2026-12-22T00:00:{self.n%60:02d}Z',**f)); self.members[who.__hash__()%10**6]=30 if role!='NONE' else 0
  if where in self.issues: self.edit(where)
  return self.n
 def _page(self,rows,q):
  per=int(q.get('per_page','30')); at=(int(q.get('page','1'))-1)*per; return self._answer(200,rows[at:at+per])
 def _issue_row(self,n):
  i=self.issues[n]; when=f"2026-12-22T00:00:{i['updated']:02d}Z"
  if self.provider=='github': return dict(number=n,title=i['title'],body=i['body'],html_url=f'https://github.com/{self.repo}/issues/{n}',user=dict(login=i['author']),updated_at=when,state=i['state'],labels=[dict(name=l) for l in i['labels']],
   assignees=[dict(login=a) for a in i['assignees']],comments=len(self.notes.get(n,[])),**(dict(pull_request={}) if i['pr'] else {}))
  return dict(iid=n,title=i['title'],description=i['body'],web_url=f'https://gitlab.com/{self.repo}/-/issues/{n}',author=dict(username=i['author']),updated_at=when,state='opened' if i['state']=='open' else 'closed',labels=i['labels'],
   assignees=[dict(username=a) for a in i['assignees']],user_notes_count=len(self.notes.get(n,[])))
 def _work(self,method,rest,q,data):
  gh=self.provider=='github'; no=lambda need: self._answer(403,{'message':'Resource not accessible by personal access token'}) if need in self.lacks else None
  if rest=='' and method=='GET':
   perm=dict(permissions=dict(push=self.push_ok) if gh else dict(project_access=dict(access_level=40 if self.push_ok else 20)))
   return self._answer(200,dict(id=self.id,full_name=self.repo,path_with_namespace=self.repo,default_branch='main',html_url='https://github.com/'+self.repo,web_url='https://gitlab.com/'+self.repo,has_issues=not self.no_issues,issues_enabled=not self.no_issues,private=True,**perm))
  if rest.startswith('/issues'):
   assert method=='GET','the hub writes nothing to an issue'
   if (e:=no('Issues')): return e
   parts=rest.split('/')
   if len(parts)==2:
    want=q.get('labels'); who=q.get('assignee') or q.get('assignee_username')
    return self._page([self._issue_row(n) for n,i in sorted(self.issues.items()) if i['state']=='open' and (not want or want in i['labels']) and (not who or who in i['assignees'])],q)
   n=int(parts[2])
   if len(parts)==4: return self._page(self.notes.get(n,[])+self.notes.get(('talk',n),[]),q)
   return self._answer(200,self._issue_row(n))
  if rest.startswith('/members/all/'): return self._answer(200,dict(access_level=self.members[int(rest.split('/')[3])]))
  if gh and rest.startswith('/commits/') and rest.endswith('/check-runs'):
   if (e:=no('Checks')): return e
   sha=rest.split('/')[2]; self.jobs=getattr(self,'jobs',{})
   return self._answer(200,dict(check_runs=[dict(id=self._job(sha,k),name=k,status='completed' if v!='pending' else 'in_progress',conclusion=v if v!='pending' else None,html_url=f'https://github.com/{self.repo}/runs/{self._job(sha,k)}',app=dict(slug='github-actions'),output=dict(title=None,summary=None)) for k,v in self._checks(sha).items()]))
  if gh and rest.startswith('/commits/') and rest.endswith('/status'): return no('Commit statuses')
  if gh and rest=='/actions/runs':
   if (e:=no('Actions')): return e
   st=self._checks(q.get('head_sha',''))
   return self._answer(200,dict(workflow_runs=[dict(id=int(q['head_sha'][:8],16),name='CI',status='completed' if 'pending' not in st.values() else 'in_progress',conclusion='failure' if 'failure' in st.values() else 'success')] if st else []))
  if gh and rest.startswith('/actions/runs/'):
   sha=next(x for x in self.statuses if int(x[:8],16)==int(rest.split('/')[3]))
   return self._answer(200,dict(jobs=[dict(id=self._job(sha,k),name=k,status='completed',conclusion=v,html_url='') for k,v in self._checks(sha).items()]))
  if gh and rest.startswith('/actions/jobs/'): return no('Actions') or self._answer(302,None,head={'location':'https://logs.example.com/'+rest.split('/')[3]+'?sig=x'})
  if not gh and rest.startswith('/pipelines/') and rest.endswith('/jobs'):
   sha=self.asked; return self._page([dict(id=self._job(sha,k),name=k,web_url='',failure_reason='script_failure') for k,v in self._checks(sha).items() if v=='failure'],q)
  if not gh and rest=='/pipelines' and q.get('sha'): self.asked=q['sha']; return None
  if not gh and rest=='/pipelines': return self._answer(200,[])
  if not gh and rest.startswith('/jobs/'): return self._answer(200,None,raw=self.logs[int(rest.split('/')[2])].encode())
  if rest in ('/pulls','/merge_requests') and method=='GET' and 'head' not in q and 'source_branch' not in q:
   return no('Pull requests') or self._page([self._pr_row(n) for n,p in sorted(self.prs.items(),reverse=True) if p['state']=='open' or q.get('state')=='all'],q)
  if rest=='/pulls/comments': return no('Pull requests') or self._answer(200,[])
  parts=rest.split('/')
  if len(parts)>=3 and parts[1] in ('pulls','merge_requests') and method=='GET':
   n=int(parts[2]); self.prs[n]
   if len(parts)==3: return self._answer(200,self._pr_row(n))
   if parts[3]=='comments': return self._page(self.notes.get(('line',n),[]),q)
   if parts[3]=='reviews': return self._page(self.notes.get(('review',n),[]),q)
   if parts[3]=='notes': return self._page([x for k in ('line','review','talk') for x in self.notes.get((k,n),[])],q)
   if parts[3] in ('files','diffs'):
    p=self.prs[n]; a=self.trees[self.commits[p['base_sha']]['tree']]; b=self.trees[self.commits[self.branches[p['head']]]['tree']]; rows=[]
    for f in sorted(set(a)|set(b)):
     if a.get(f)!=b.get(f): t='@@\n'+'\n'.join('+'+l for l in (self.blobs[b[f][0]].decode() if f in b else '').split('\n')); rows.append(dict(filename=f,new_path=f,status='modified' if f in a else 'added',new_file=f not in a,patch=t,diff=t))
    return self._page(rows,q)
  return None
 def _job(self,sha,name): return int(hashlib.sha1((sha+name).encode()).hexdigest()[:7],16)
 def fail_check(self,sha,name,log): self.set_check(sha,'failure',name); self.logs[self._job(sha,name)]=log
 def _pr_row(self,n):
  p=self.prs[n]; sha=self.branches.get(p['head'],''); clash=bool(p.get('conflict')); st=p['state']
  return dict(number=n,iid=n,title=p['title'],body=p['body'],description=p['body'],state=st if self.provider=='github' and st=='open' else 'closed' if self.provider=='github' else {'open':'opened'}.get(st,st),merged=st=='merged',head=dict(sha=sha,ref=p['head']),base=dict(ref=p['base']),sha=sha,
   source_branch=p['head'],target_branch=p['base'],user=dict(login=p.get('author','dana')),author=dict(username=p.get('author','dana')),mergeable=not clash,mergeable_state='dirty' if clash else 'clean',has_conflicts=clash,
   html_url=f'https://github.com/{self.repo}/pull/{n}',web_url=f'https://gitlab.com/{self.repo}/-/merge_requests/{n}')
 def pull(self,title,changes,author='dana',body='',head=None):
  """Someone opens a pull request of their own."""
  head=head or 'feature-'+str(len(self.prs)+1); self.branches[head]=self.branches['main']; self.push(changes,title,branch=head); n=len(self.prs)+1
  self.prs[n]=dict(title=title,head=head,base='main',body=body,state='open',base_sha=self.branches['main'],author=author); return n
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
