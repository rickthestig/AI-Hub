"""A storage bucket as a place for off-disk backup copies (hubstore/offsite.py): the S3 API that AWS S3, Cloudflare R2, Backblaze B2,
Wasabi and MinIO all speak, with AWS Signature Version 4, in the standard library only.

Only four calls: put one object from a file, get one into a file, delete one, and a small check that the bucket answers. Each upload names
the object's SHA-256 in the signed request, so the bucket refuses a copy that changed on the way. Addresses must be https, except loopback
(a MinIO on the same machine). AWS endpoints (*.amazonaws.com) use the bucket's own host name; every other endpoint uses bucket-in-path, which
the others all accept. The secret key never leaves this module: errors carry the bucket's own error code and message, never a request header.
"""
import datetime, hashlib, hmac, http.client, re, ssl, urllib.parse

EMPTY=hashlib.sha256(b'').hexdigest()
BUCKET_RE=re.compile(r'[A-Za-z0-9][A-Za-z0-9.\-_]{1,61}[A-Za-z0-9]')
REGION_RE=re.compile(r'[a-z0-9\-]{1,32}')
PREFIX_RE=re.compile(r'[A-Za-z0-9._\-/]{0,100}')
LOOPBACK=('localhost','127.0.0.1','::1')
TIMEOUT=600

def check_endpoint(url):
    """The endpoint as saved: scheme and host (and port) only. Raises ValueError for anything else."""
    parts=urllib.parse.urlsplit(str(url).strip())
    if parts.scheme not in ('https','http') or not parts.hostname or parts.username or parts.password or parts.query or parts.fragment or parts.path not in ('','/'):
        raise ValueError('The bucket endpoint must be an address like https://s3.example.com (no path, no user name)')
    if parts.scheme=='http' and parts.hostname not in LOOPBACK: raise ValueError('The bucket endpoint must use https (plain http only for this machine)')
    try: parts.port
    except ValueError: raise ValueError('The bucket endpoint has an invalid port') from None
    return parts.scheme+'://'+parts.netloc.lower()
def check_prefix(prefix):
    prefix=str(prefix or '').strip().strip('/')
    if not PREFIX_RE.fullmatch(prefix) or '..' in prefix or '//' in prefix: raise ValueError('The folder in the bucket may hold letters, digits, . _ - and /')
    return prefix+'/' if prefix else ''

def _hmac(key,text): return hmac.new(key,text.encode(),hashlib.sha256).digest()
def signing_key(secret,day,region,service='s3'):
    return _hmac(_hmac(_hmac(_hmac(('AWS4'+secret).encode(),day),region),service),'aws4_request')
def sign(method,host,path,query,headers,payload_hash,access_key,secret,region,when):
    """AWS Signature Version 4: the Authorization header for one request. headers must hold host, x-amz-date and x-amz-content-sha256."""
    stamp=when.strftime('%Y%m%dT%H%M%SZ'); day=stamp[:8]
    names=sorted(k.lower() for k in headers)
    lower={k.lower():' '.join(str(v).split()) for k,v in headers.items()}
    canonical_query='&'.join(f'{urllib.parse.quote(k,safe="-_.~")}={urllib.parse.quote(v,safe="-_.~")}' for k,v in sorted(query))
    request='\n'.join([method,path,canonical_query,''.join(f'{n}:{lower[n]}\n' for n in names),';'.join(names),payload_hash])
    scope=f'{day}/{region}/s3/aws4_request'
    text='\n'.join(['AWS4-HMAC-SHA256',stamp,scope,hashlib.sha256(request.encode()).hexdigest()])
    signature=hmac.new(signing_key(secret,day,region),text.encode(),hashlib.sha256).hexdigest()
    return f'AWS4-HMAC-SHA256 Credential={access_key}/{scope}, SignedHeaders={";".join(names)}, Signature={signature}'

def _send(scheme,host,method,path,headers,body=None,out=None):
    """One HTTP request. Returns (status, error text). A 2xx GET body streams into `out`."""
    conn=(http.client.HTTPSConnection(host,timeout=TIMEOUT,context=ssl.create_default_context()) if scheme=='https' else http.client.HTTPConnection(host,timeout=TIMEOUT))
    try:
        conn.request(method,path,body=body,headers=headers); r=conn.getresponse()
        if 200<=r.status<300 and out is not None:
            for block in iter(lambda:r.read(1<<20),b''): out.write(block)
            return r.status,''
        return r.status,r.read(4096).decode('utf-8','replace')
    finally: conn.close()
SEND=_send   # tests swap this for a fake bucket

def _error(status,text):
    code=re.search(r'<Code>([^<]{1,80})</Code>',text); message=re.search(r'<Message>([^<]{1,200})</Message>',text)
    detail=': '.join(m.group(1) for m in (code,message) if m)
    return f'the bucket answered {status}'+(f' ({detail})' if detail else '')

class Bucket:
    def __init__(self,endpoint,bucket,region,access_key,secret,prefix=''):
        self.scheme,_,self.host=check_endpoint(endpoint).partition('://')
        if not BUCKET_RE.fullmatch(bucket or ''): raise ValueError('That is not a bucket name')
        if not REGION_RE.fullmatch(region or ''): raise ValueError('The region is letters, digits and - (for example us-east-1, or auto for Cloudflare R2)')
        if not access_key or not secret: raise ValueError('The bucket needs an access key and its secret')
        self.bucket,self.region,self.access_key,self.secret,self.prefix=bucket,region,access_key,secret,check_prefix(prefix)
        self.virtual=self.host.split(':')[0].endswith('.amazonaws.com') and '.' not in bucket
    def _where(self,name):
        key=urllib.parse.quote(self.prefix+name,safe='/-_.~')
        return (self.bucket+'.'+self.host,'/'+key) if self.virtual else (self.host,'/'+urllib.parse.quote(self.bucket,safe='-_.~')+'/'+key)
    def _call(self,method,name,payload=EMPTY,body=None,out=None,length=None):
        host,path=self._where(name); when=datetime.datetime.now(datetime.timezone.utc)
        headers={'host':host,'x-amz-date':when.strftime('%Y%m%dT%H%M%SZ'),'x-amz-content-sha256':payload}
        if length is not None: headers['content-length']=str(length)
        headers['Authorization']=sign(method,host,path,[],{k:v for k,v in headers.items()},payload,self.access_key,self.secret,self.region,when)
        try: return SEND(self.scheme,host,method,path,headers,body,out)
        except (OSError,http.client.HTTPException) as e: raise ValueError('the bucket could not be reached: '+(str(e) or type(e).__name__)[:200]) from None
    def put_file(self,name,path,sha256,size):
        with open(path,'rb') as f: status,text=self._call('PUT',name,sha256,body=f,length=size)
        if not 200<=status<300: raise ValueError(_error(status,text))
    def get_file(self,name,path):
        with open(path,'wb') as f: status,text=self._call('GET',name,out=f)
        if not 200<=status<300: raise ValueError(_error(status,text))
    def delete(self,name):
        status,text=self._call('DELETE',name)
        if not (200<=status<300 or status==404): raise ValueError(_error(status,text))
    def label(self): return f'bucket {self.bucket} at {self.host}'
