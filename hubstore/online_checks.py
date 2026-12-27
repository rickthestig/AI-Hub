"""What is looked at before a page goes online (hub 1.333.0; docs/put-it-online.md): which files a page needs, which other sites it asks for, and what must not go out.
Pure: text and bytes in, findings out. Nothing here reads the database.

A page is written by an agent, so it may hold anything. Two kinds of finding: a stop (a field for a password, card or one-time code, a sign-in for a well-known
name, a jump to another site) keeps the page off; an ask is told to the owner, who says that it is fine. These read the files and run nothing. A page that is made
to hide what it does can get past them, so the address of its own and the headers of hubweb/online_site.py have to hold without them."""
import html, posixpath, re
from html.parser import HTMLParser
from urllib.parse import unquote, urlsplit

# What may go online, by ending: the type it is sent as. Anything else stays off.
OC_TYPES={'html':'text/html; charset=utf-8','htm':'text/html; charset=utf-8','css':'text/css; charset=utf-8','js':'text/javascript; charset=utf-8','mjs':'text/javascript; charset=utf-8',
 'json':'application/json; charset=utf-8','geojson':'application/json; charset=utf-8','webmanifest':'application/manifest+json; charset=utf-8','txt':'text/plain; charset=utf-8','md':'text/plain; charset=utf-8','csv':'text/csv; charset=utf-8','vtt':'text/vtt; charset=utf-8',
 'svg':'image/svg+xml; charset=utf-8','png':'image/png','jpg':'image/jpeg','jpeg':'image/jpeg','gif':'image/gif','webp':'image/webp','avif':'image/avif','ico':'image/x-icon',
 'woff':'font/woff','woff2':'font/woff2','ttf':'font/ttf','otf':'font/otf','mp4':'video/mp4','webm':'video/webm','mp3':'audio/mpeg','ogg':'audio/ogg','wav':'audio/wav','m4a':'audio/mp4','pdf':'application/pdf','wasm':'application/wasm'}
OC_TEXT=frozenset({'html','htm','css','js','mjs','json','geojson','webmanifest','txt','md','csv','vtt','svg'})
OC_PAGE=('html','htm')
OC_READ=2<<20            # text of one file; a longer one is not looked through, so it stays off
# Everything below reads text that may have been written to be slow to read: no pattern here may run further than a fixed length from where it starts.
def oc_ending(path):
 base=path.rsplit('/',1)[-1]; return base.rsplit('.',1)[-1].lower() if '.' in base else ''

# ---- which files a page names ---------------------------------------------------------------------------------------------------------------------------------
_TOKENS=re.compile(r'''"([^"\n<>]{1,400})"|'([^'\n<>]{1,400})'|`([^`\n<>]{1,400})`|url\(\s{0,9}([^"')\s][^)\s]{0,400})\s{0,9}\)|(?:src|href|poster|data)\s{0,9}=\s{0,9}([^"'\s>][^\s>]{0,400})''',re.I)
_SITE=re.compile(r'(?:https?|wss?):\\?/\\?/([A-Za-z0-9](?:[A-Za-z0-9.-]{0,250}[A-Za-z0-9])?)(?::\d{1,5})?|["\'(=\s]//([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)',re.I)
def _tokens(text):
 for m in _TOKENS.finditer(text):
  v=next((g for g in m.groups() if g is not None),'')
  for part in (v.split(',') if ',' in v and ' ' in v else (v,)):   # a srcset
   part=part.strip().split(' ')[0]
   if part: yield html.unescape(part)
def oc_named(path,text,base=''):
 """The paths of the project that this text names, from where it lies and from the page's own folder. Text that is no path gives paths that are not there."""
 out=set(); here=posixpath.dirname(path)
 for t in _tokens(text):
  t=re.split(r'[?#]',t,maxsplit=1)[0]
  if not t or '://' in t or t.startswith(('//','data:','blob:','mailto:','tel:','javascript:')) or '\\' in t or '\x00' in t: continue
  try: t=unquote(t)
  except Exception: continue
  for at in ({base} if t.startswith('/') else {here,base}):
   p=posixpath.normpath(posixpath.join(at,t.lstrip('/')))
   if not p.startswith('..') and p!='.': out.add(p+'/index.html' if t.endswith('/') else p)
 return out
def oc_missing(path,text,have,base=''):
 """Files that a page's own tags name (src, href, url) and that will not be there: what somebody would see as a gap."""
 out={}   # in order, each once
 for m in re.finditer(r'''(?:\ssrc|\shref|\sposter)\s{0,9}=\s{0,9}["']([^"'<>{}$]{1,300})["']|url\(\s{0,9}["']?([^"')\s{}$]{1,300})["']?\s{0,9}\)''',text,re.I):
  t=html.unescape(m[1] or m[2]); s=re.split(r'[?#]',t,maxsplit=1)[0].strip()
  if not s or ':' in s or s.startswith('//'): continue
  try: s=unquote(s)
  except Exception: continue
  p=posixpath.normpath(posixpath.join(base if s.startswith('/') else posixpath.dirname(path),s.lstrip('/')))
  if p in ('.',base or '.') or p in have or p+'/index.html' in have or p+'.html' in have: continue
  out[t[:200]]=1
  if len(out)>=200: break
 return list(out)
def oc_sites(text,kind):
 """The other sites a file may load something from: every host in a style, a script or data; in a page and a drawing only those of tags that load, and of what its own scripts and styles name."""
 if kind in ('html','htm','svg'):
  found=set()
  for m in re.finditer(r'<(?:script|link|img|iframe|video|audio|source|embed|object|image|use|input|track)\b[^>]{0,4000}|\sstyle\s{0,9}=\s{0,9}["\'][^<>]{0,4000}',text,re.I): found|=set(_hosts(m[0]))
  low=text.lower()   # what stands between <script> and </script>, or <style> and </style>
  for tag in ('script','style'):
   at=0
   while (a:=low.find('<'+tag,at))>=0:
    b=low.find('</'+tag,a); b=len(text) if b<0 else b; found|=set(_hosts(text[a:b])); at=b+1
  return found
 return set(_hosts(text)) if kind in ('css','js','mjs') else set()
_NAMES_ONLY=frozenset({'www.w3.org','w3.org','schema.org','localhost','127.0.0.1','example.com','www.example.com'})   # written as a name, never loaded
def _hosts(text):
 for m in _SITE.finditer(text):
  h=(m[1] or m[2] or '').lower().strip('.')
  if '.' in h and h not in _NAMES_ONLY and oc_host(h): yield h
def oc_host(h): return bool(isinstance(h,str) and len(h)<=200 and re.fullmatch(r'(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{0,61}[a-z0-9]',h))   # a name, never a number: an address inside somebody's own network is none
_HOME=re.compile(r'https?://(localhost|127\.\d+\.\d+\.\d+|10\.\d+\.\d+\.\d+|192\.168\.\d+\.\d+|172\.(?:1[6-9]|2\d|3[01])\.\d+\.\d+|[a-z0-9-]+\.(?:local|lan|home|internal))(?![\w.])',re.I)
def oc_home(text): return sorted({m[1].lower() for m in _HOME.finditer(text)})

# ---- what a page must not be ------------------------------------------------------------------------------------------------------------------------------------
# These read a text whose runs of white space were made one space first (_plain), so " ?" stands for any of it.
_PASSWORD=re.compile(r'''\btype["'\]]{0,3} ?[=:,] ?\\?["'`{( ]{0,4}password\b|\btype\b[^;<>]{0,80}\\?["'`]password\\?["'`]|text-security|navigator ?\. ?credentials|PasswordCredential''',re.I)
_AUTO=re.compile(r'''\bauto-?complete["'\]]{0,3} ?[=:,] ?\\?["'`{( ]{0,4}(?:[\w-]{1,40} ){0,6}(current-password|new-password|one-time-code|cc-(?:number|csc|exp(?:-month|-year)?))''',re.I)
_PRIVATE=re.compile(r'''\b(pass\s?word|passwort|contrase(?:n|ñ)a|mot de passe|pass\s?code|pin (?:code|number)|(?:recovery|seed|secret) phrase|private key|(?:credit|debit) card|card number|cvv|cvc|security code|one[- ]time code|verification code|social security|ssn|routing number|iban)\b''',re.I)
_SIGNIN=re.compile(r'''\b(sign[ -]?in|log[ -]?in|verify (?:your|my) (?:identity|account|e-?mail)|confirm (?:your|my) (?:identity|account)|unlock (?:your|my) account|account (?:is |was |has been )?(?:suspended|limited|locked))\b''',re.I)
# Names that sign-in pages are most often made up for. Words that mean something else as well (apple, chase, discover) count only with a word that says which.
_BRANDS=re.compile(r'''\b(microsoft|office ?365|outlook|onedrive|sharepoint|google|gmail|facebook|instagram|whatsapp|linkedin|netflix|paypal|amazon|icloud|apple (?:id|account|pay)|dhl|fedex|usps|ups|docusign|dropbox|adobe|github|gitlab|okta|coinbase|binance|metamask|ledger live|trezor|wells fargo|bank of america|chase (?:bank|online)|citibank|capital one|hsbc|barclays|santander|american express|mastercard|steam|roblox|discord|telegram|irs|social security administration|cloudflare|stripe|venmo|cash ?app|zelle|robinhood|spotify|ebay|walmart|t-mobile|verizon|at&t|comcast|xfinity)\b''',re.I)
_HIDES=re.compile(r'''eval ?\( ?(?:atob|unescape|String\.fromCharCode|decodeURIComponent|function ?\( ?p ?, ?a ?, ?c ?, ?k)|new Function ?\( ?atob|document\.write ?\( ?(?:atob|unescape)|\b_0x[0-9a-f]{4,6}\b.{0,300}\b_0x[0-9a-f]{4,6}\b''',re.I)
_JUMP=re.compile(r'(?:https?:)?//[^\s"\']{1,300}',re.I)   # in the content of <meta http-equiv="refresh">
_JS_JUMP=re.compile(r'''\blocation["'\]]{0,2} ?(?:(?:\.|\[ ?["'])(?:href|replace|assign)["'\]]{0,2} ?)?(?:=(?!=)|\() ?["'`]((?:https?:)?//[^"'`\s]{1,300})''',re.I)
_CODES=re.compile(r'\\u\{?([0-9a-fA-F]{2,6})\}?|\\x([0-9a-fA-F]{2})')
def _plain(text):
 """The text with letters that were written as codes put back, since "\\x70assword" says password to a browser, and with each run of white space made one space."""
 def one(m):
  try: return chr(int(m[1] or m[2],16))
  except (ValueError,OverflowError): return m[0]
 return ' '.join((_CODES.sub(one,html.unescape(text)) if '\\' in text or '&' in text else text).split())
_BUILT=re.compile(r'<(/?)(input|textarea|select|form|button|h1|h2|title|label|legend|meta)\b([^<>]{0,500})>([^<>]{0,300})',re.I)
def _built(text):
 """The tags of a form that stand in a script or a drawing, as a page of their own to look at."""
 return '\n'.join(f'<{m[1]}{m[2]}{m[3]}>{m[4]}' for _i,m in zip(range(5000),_BUILT.finditer(text)))
class _Page(HTMLParser):
 """The title, the headings, the fields with what they are called, and the buttons of a page."""
 def __init__(self):
  super().__init__(convert_charrefs=True); self.title=[]; self.heads=[]; self.fields=[]; self.labels=[]; self.buttons=[]; self.away=[]; self.at=[]; self.jumps=[]; self.scripts=[]; self.code=False
 def handle_starttag(self,tag,attrs):
  a={k:(v or '') for k,v in attrs}
  self.code=tag=='script'
  if tag in ('title','h1','h2','label','button','legend') and len(self.at)<40: self.at.append(tag)
  if tag in ('input','textarea','select') and a.get('type','').lower() not in ('hidden','submit','button','reset','checkbox','radio','range','color','file','image'):
   self.fields.append(' '.join(a.get(k,'') for k in ('type','name','id','placeholder','aria-label','title')))
  if tag=='input' and a.get('type','').lower() in ('submit','button'): self.buttons.append(a.get('value',''))
  if tag in ('form','button','input') and re.match(r'\s*(?:https?:)?//|\s*mailto:',a.get('action') or a.get('formaction') or '',re.I): self.away.append((a.get('action') or a.get('formaction')).strip()[:200])
  if tag=='meta' and a.get('http-equiv','').strip().lower()=='refresh' and (m:=_JUMP.search(a.get('content',''))): self.jumps.append(m[0])
  if tag=='meta' and a.get('property',a.get('name','')).lower() in ('og:site_name','og:title','application-name'): self.title.append(a.get('content',''))
 def handle_startendtag(self,tag,attrs):
  self.handle_starttag(tag,attrs)
  if self.at and self.at[-1]==tag: self.at.pop()
 def handle_endtag(self,tag):
  self.code=False
  if tag in self.at:
   while self.at and self.at.pop()!=tag: pass
 def handle_data(self,data):
  if self.code: self.scripts.append(data); return
  t=self.at[-1] if self.at else ''
  if t=='title': self.title.append(data)
  elif t in ('h1','h2'): self.heads.append(data)
  elif t in ('label','legend'): self.labels.append(data)
  elif t=='button': self.buttons.append(data)
def oc_look(path,text,name=''):
 """(stops, asks) of one text file: [(key, sentence)]. name: the address the page would have."""
 kind=oc_ending(path); stops=[]; asks=[]
 if kind not in ('html','htm','svg','js','mjs','css'): return stops,asks
 plain=_plain(text)
 if 'text-security' in plain.lower() if kind=='css' else _PASSWORD.search(plain) or _AUTO.search(plain): stops.append(('password',f'{path} has a field for a password, a card or a one-time code. Pages online cannot take those.'))
 if kind in ('html','htm','js','mjs') and (m:=_JS_JUMP.search(plain)): asks.append(('jump:'+path,f'{path} can send whoever opens it to {_short(m[1])}.'))
 if _HIDES.search(plain): asks.append(('hides:'+path,f'{path} holds packed code that the hub cannot read.'))
 if kind in ('html','htm'):
  p=_Page()
  try: p.feed(plain); p.close()
  except Exception: asks.append(('odd:'+path,f'The hub could not read all of {path}.'))
  if p.jumps: stops.append(('jump',f'{path} sends whoever opens it to another site at once.'))
  st,ak=_form(path,p,name,re.sub(r'<[^<>]{1,2000}>',' ',plain)); asks+=ak; stops+=[x for x in st if x[0]!='private' or not stops]
  inner=_built(' '.join(p.scripts))
 else: inner=_built(plain) if kind!='css' else ''
 if inner:   # a form that a script builds, or that stands in a drawing: a question, since a large script holds many words that are none
  p=_Page()
  try: p.feed(inner); p.close()
  except Exception: pass
  st,ak=_form(path,p,'',''); have={s for _k,s in stops}
  for key,said in st:
   if said not in have: asks.append((f'built:{key}:{path}',f"With a script or in a drawing, {said.split('. ')[0].rstrip('.')}. That must not go online, so look closely."))
  asks+=[x for x in ak if x not in asks]
  if p.jumps and kind=='svg': asks.append(('built:jump:'+path,f'{path} can send whoever opens it to another site.'))
 return stops,asks
def _form(path,p,name,words):
 """(stops, asks) of what a page or a built form says and asks for. words: all the text of the page."""
 stops=[]; asks=[]; said=' '.join(p.title+p.heads+[name.replace('-',' ')]); near=' | '.join(p.fields+p.labels); buttons=' | '.join(p.buttons); flat=near.replace('_',' ').replace('-',' ')
 if p.fields and (m:=_PRIVATE.search(flat)): stops.append(('private',f'{path} asks for something private ({m[0].lower()}). Pages online cannot take those.'))
 signs=bool(p.fields and (_SIGNIN.search(' '.join(p.title+p.heads)) or _SIGNIN.search(buttons))); brand=_BRANDS.search(said)
 if brand and p.fields and (signs or _SIGNIN.search(words) or re.search(r'e-?mail|user ?name|phone',near,re.I)): stops.append(('poses',f'{path} calls itself {brand[0]} and asks for details. A page online cannot pass for somebody else\'s site.'))
 elif signs: stops.append(('signin',f'{path} looks like a sign-in. Nothing here can sign anybody in, and visitors would type what they should not.'))
 elif brand: asks.append(('brand:'+path,f'{path} has the name {brand[0]} in its title or address. It must not look like their site.'))
 for a in p.away[:1]: asks.append(('form:'+path,f'A form in {path} would send to {_short(a)}. That is blocked, so the form does nothing.'))
 return stops,asks
def _short(url):
 try: return urlsplit(url if '://' in url else 'https:'+url).hostname or url[:80]
 except ValueError: return url[:80]

# ---- where a picture was taken ------------------------------------------------------------------------------------------------------------------------------------
def oc_place(data):
 """Whether a picture says where it was taken (GPS in its EXIF), as a phone's does."""
 try:
  if data[:2]==b'\xff\xd8':
   at=2
   while at+4<=len(data) and data[at]==0xff and data[at+1] not in (0xda,0xd9):
    size=int.from_bytes(data[at+2:at+4],'big')
    if data[at+1]==0xe1:
     if data[at+4:at+10]==b'Exif\0\0' and _gps(data[at+10:at+2+size]): return True
     if b'GPSLatitude' in data[at+4:at+2+size]: return True
    at+=2+max(size,2)
   return False
  if data[:4]==b'\x89PNG': at=data.find(b'eXIf'); return at>0 and _gps(data[at+4:at+4+65536]) or b'GPSLatitude' in data
  if data[:4]==b'RIFF' and data[8:12]==b'WEBP': at=data.find(b'EXIF'); return at>0 and (_gps(data[at+8:at+8+65536]) or _gps(data[at+14:at+14+65536])) or b'GPSLatitude' in data
  if data[4:12] in (b'ftypavif',b'ftypmp42',b'ftypisom',b'ftypqt  '): return b'\xa9xyz' in data or b'GPSLatitude' in data or b'com.apple.quicktime.location' in data
 except Exception: return False
 return False
def _gps(t):
 order={b'II':'little',b'MM':'big'}.get(bytes(t[:2]))
 if not order: return False
 n=lambda a,k: int.from_bytes(t[a:a+k],order)
 at=n(4,4); return any(n(at+2+12*i,2)==0x8825 for i in range(min(n(at,2),200)))
