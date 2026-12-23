"""The public, read-only page behind a share link (hub 1.116.0; what it may show: hubstore/share_links.py; docs/share-links.md).

  GET /remote/share/<token>              the project's top folder (README.md shown under the list)
      ?d=<folder>                        a folder
      ?f=<file>                          a file: text with line numbers, README-style Markdown formatted, a picture, or its name and size
      ?p=<picture>                       the picture itself (PNG, JPEG, GIF, WebP; never SVG), for <img> on these pages
      ?h=1                               the list of saves, when the link shows it

Behind every proxy the hub ships this is https://<your hub>/remote/share/<token> (the proxies send /remote/X to /api/X without their own
sign-in), so it needs no new proxy block. A path of its own in the Guard (server.py): only the link's token opens it, never the portal's web
token, a session or a key, and the token opens nothing else. The page is built here, on the hub: no script runs in it, it loads nothing from
the portal or another site (its CSP allows its own inline style by hash and pictures from this link), and it sends no Referer, so the link
does not leak through a page it links to. A wrong, ended or turned-off link gets the same 'not active' page and is recorded as a refused
sign-in (capped per address); a working one is counted on the link (hubstore/share_links.py), not written to the audit trail on every view."""
import base64, hashlib, html, posixpath, re, sqlite3, time
from urllib.parse import quote
from starlette.concurrency import run_in_threadpool
from starlette.responses import HTMLResponse, Response
from starlette.routing import Route
import store
from hubweb import audit_web

PATH='/api/share/{token}'
DIRECT='/remote/share/{token}'   # a hub with no proxy in front gets the proxies' path as is
def is_share(path): return path.startswith(('/api/share/','/remote/share/'))

CSS='''
:root{color-scheme:light dark;--bg:#fbfbfa;--fg:#1d1d1b;--muted:#64645f;--line:#e3e2de;--panel:#ffffff;--accent:#2f5fb3;--code:#f3f2ef}
@media (prefers-color-scheme:dark){:root{--bg:#161615;--fg:#ecebe7;--muted:#a3a29c;--line:#34332f;--panel:#1e1e1c;--accent:#86aef0;--code:#24241f}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:980px;margin:0 auto;padding:20px 16px 40px}
header{border-bottom:1px solid var(--line);padding-bottom:12px;margin-bottom:14px}
h1{font-size:1.45rem;margin:0 0 4px;overflow-wrap:anywhere}
.desc{margin:0 0 6px;color:var(--fg)}
.meta,.note,.crumbs,footer{color:var(--muted);font-size:.86rem}
.crumbs{margin:0 0 10px;overflow-wrap:anywhere}
a{color:var(--accent);text-decoration:none}a:hover{text-decoration:underline}
nav.tabs{margin:8px 0 0;font-size:.9rem}nav.tabs a,nav.tabs span{margin-right:14px}nav.tabs span{font-weight:600}
table.files{width:100%;border-collapse:collapse;background:var(--panel);border:1px solid var(--line);border-radius:8px;overflow:hidden}
table.files td{padding:7px 10px;border-top:1px solid var(--line);overflow-wrap:anywhere}
table.files tr:first-child td{border-top:0}
td.size{color:var(--muted);text-align:right;white-space:nowrap;width:1%}
section.doc,section.code,.pic{margin-top:16px;background:var(--panel);border:1px solid var(--line);border-radius:8px}
section.doc{padding:4px 18px 10px;overflow-wrap:anywhere}
section.doc img,.pic img{max-width:100%;height:auto}
.pic{padding:10px;text-align:center}
section.code{overflow:auto}
ol.lines{margin:0;padding:8px 0 8px 3.6em;font:12.5px/1.5 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;white-space:pre;color:var(--fg)}
ol.lines li{padding-right:12px}ol.lines li::marker{color:var(--muted)}
pre{background:var(--code);padding:10px;border-radius:6px;overflow:auto;font:12.5px/1.5 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
code{background:var(--code);padding:1px 4px;border-radius:4px;font-size:.9em}pre code{background:none;padding:0}
blockquote{margin:8px 0;padding:2px 12px;border-left:3px solid var(--line);color:var(--muted)}
table.md{border-collapse:collapse;display:block;overflow:auto}table.md td,table.md th{border:1px solid var(--line);padding:4px 8px}
ul.saves{list-style:none;padding:0;margin:0}ul.saves li{padding:8px 0;border-top:1px solid var(--line)}ul.saves li:first-child{border-top:0}
footer{margin-top:24px;border-top:1px solid var(--line);padding-top:10px}
@media (max-width:600px){main{padding:14px 10px 30px}h1{font-size:1.2rem}ol.lines{padding-left:3em;font-size:12px}section.doc{padding:2px 12px 8px}}
'''
def _csp(css,pictures="img-src 'self'; "):
 return f"default-src 'none'; style-src 'sha256-{base64.b64encode(hashlib.sha256(css.encode()).digest()).decode()}'; {pictures}base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
PAGE_CSP=_csp(CSS)
HEADERS={'Cache-Control':'no-store','Referrer-Policy':'no-referrer','X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY',
 'X-Robots-Tag':'noindex, nofollow, noarchive','Cross-Origin-Resource-Policy':'same-origin'}
PICTURES=('png','jpg','jpeg','gif','webp')   # as hubstore/share_links.py SL_PICTURES
NOT_ACTIVE=('This link is not active','It may have ended or been turned off. Ask the person who shared it for a new link.')
NOT_FOUND=('Not found','This link does not show that page.')

def _e(v): return html.escape(str(v),quote=True)
def _q(key,path): return '?'+key+'='+quote(path,safe='/')
def _date(ts): return time.strftime('%Y-%m-%d',time.gmtime(ts)) if ts else ''   # 1.217.0: an ISO date (UTC), which reads the same in every language
def _size(n):
 if n is None: return ''
 for unit in ('bytes','KB','MB','GB'):
  if n<1024 or unit=='GB': return f'{n} {unit}' if unit=='bytes' else f'{n:.1f} {unit}'
  n/=1024
def _page(title,body,status=200,css=None):   # css: a page with a style of its own and no picture (1.260.0, hubweb/progress_web.py)
 doc=('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
  '<meta name="robots" content="noindex,nofollow"><meta name="referrer" content="no-referrer">'
  f'<title>{_e(title)}</title><style>{css or CSS}</style></head><body><main>{body}</main></body></html>')
 return HTMLResponse(doc,status_code=status,headers=dict(HEADERS,**{'Content-Security-Policy':_csp(css,'') if css else PAGE_CSP}))
def _plain(status,words):
 return _page(words[0],f'<h1>{_e(words[0])}</h1><p class="note">{_e(words[1])}</p>',status)

# ---- a small Markdown renderer: everything escaped, only its own tags out --------------------------------------------------------------------
_INLINE=re.compile(r'`([^`]+)`|!\[([^\]]*)\]\(\s*<?([^)\s>]+)>?(?:\s+"[^"]*")?\s*\)|\[([^\]]+)\]\(\s*<?([^)\s>]+)>?(?:\s+"[^"]*")?\s*\)'
 r'|(<img\b[^>]*>)|(<[A-Za-z/!][^>]*>)|\*\*(.+?)\*\*|__(.+?)__|(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?!\w)|(https?://[^\s<>()\[\]]+)')
_SRC=re.compile(r'''\bsrc\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))''',re.I)
_ALT=re.compile(r'''\balt\s*=\s*(?:"([^"]*)"|'([^']*)')''',re.I)
def _resolve(base,target):
 """A relative target inside the project ('' when it is not one)."""
 t=target.split('#',1)[0].split('?',1)[0]
 if not t or re.match(r'^[a-z][a-z0-9+.-]*:',t,re.I) or t.startswith('//'): return ''
 p=posixpath.normpath(posixpath.join(base,t.lstrip('/')) if not t.startswith('/') else t.lstrip('/'))
 return '' if p in ('.','') or p.startswith('..') else p
def _href(base,target):
 if re.match(r'^https?://',target,re.I): return target,True
 if target.startswith('#'): return '',False
 p=_resolve(base,target)
 if not p: return '',False
 return (_q('d',p) if target.split('#',1)[0].split('?',1)[0].endswith('/') else _q('f',p)),False
def _img(base,src,alt):
 p=_resolve(base,src) if src and not re.match(r'^https?://',src,re.I) else ''
 if p and p.rsplit('.',1)[-1].lower() in PICTURES: return f'<img src="{_e(_q("p",p))}" alt="{_e(alt)}" loading="lazy">'
 if p: return _e(alt)   # SVG and other kinds are not served (an SVG can carry script)
 if re.match(r'^https?://',src or '',re.I): return f'<a href="{_e(src)}" rel="noopener noreferrer nofollow" target="_blank">{_e(alt or "picture")}</a>'
 return _e(alt)
def _inline(text,base,links=True):
 out=[]; at=0
 for m in _INLINE.finditer(text):
  out.append(_e(text[at:m.start()])); at=m.end()
  code,ialt,isrc,ltext,lurl,itag,tag,b1,b2,em,bare=m.groups()
  if code is not None: out.append(f'<code>{_e(code)}</code>')
  elif isrc is not None: out.append(_img(base,isrc,ialt))
  elif lurl is not None:
   href,outside=_href(base,lurl) if links else ('',False)
   inner=_inline(ltext,base,False)
   if href: out.append(f'<a href="{_e(href)}"'+(' rel="noopener noreferrer nofollow" target="_blank"' if outside else '')+f'>{inner}</a>')
   else: out.append(inner)
  elif itag is not None:
   s=_SRC.search(itag); a=_ALT.search(itag)
   out.append(_img(base,next((g for g in s.groups() if g is not None),'') if s else '',next((g for g in a.groups() if g is not None),'') if a else ''))
  elif tag is not None: out.append('<br>' if re.match(r'<br\s*/?>',tag,re.I) else '')
  elif b1 is not None or b2 is not None: out.append(f'<strong>{_inline(b1 if b1 is not None else b2,base,links)}</strong>')
  elif em is not None: out.append(f'<em>{_inline(em,base,links)}</em>')
  elif bare is not None and links: out.append(f'<a href="{_e(bare)}" rel="noopener noreferrer nofollow" target="_blank">{_e(bare)}</a>')
  else: out.append(_e(m.group(0)))
 out.append(_e(text[at:]))
 return ''.join(out)
def markdown(text,base=''):
 """README-style Markdown as safe HTML: headings, paragraphs, lists, quotes, code, tables, links and pictures from the project."""
 lines=text.replace('\r\n','\n').replace('\r','\n').split('\n')
 out=[]; i=0; para=[]
 def flush():
  if para: out.append('<p>'+_inline(' '.join(x.strip() for x in para),base)+'</p>'); para.clear()
 while i<len(lines):
  ln=lines[i]; s=ln.strip()
  fence=re.match(r'^\s*(```+|~~~+)',ln)
  if fence:
   flush(); mark=fence.group(1); body=[]; i+=1
   while i<len(lines) and not lines[i].strip().startswith(mark): body.append(lines[i]); i+=1
   out.append('<pre><code>'+_e('\n'.join(body))+'</code></pre>'); i+=1; continue
  if not s: flush(); i+=1; continue
  h=re.match(r'^(#{1,6})\s+(.*?)\s*#*\s*$',s)
  if h: flush(); n=len(h.group(1)); out.append(f'<h{n}>{_inline(h.group(2),base)}</h{n}>'); i+=1; continue
  if re.match(r'^(-{3,}|\*{3,}|_{3,})$',s.replace(' ','')): flush(); out.append('<hr>'); i+=1; continue
  if s.startswith('>'):
   flush(); body=[]
   while i<len(lines) and lines[i].strip().startswith('>'): body.append(lines[i].strip()[1:].lstrip()); i+=1
   out.append('<blockquote>'+markdown('\n'.join(body),base)+'</blockquote>'); continue
  if '|' in s and i+1<len(lines) and re.match(r'^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$',lines[i+1]):
   flush()
   def cells(row): return [x.strip() for x in row.strip().strip('|').split('|')]
   rows=['<tr>'+''.join(f'<th>{_inline(x,base)}</th>' for x in cells(s))+'</tr>']; i+=2
   while i<len(lines) and '|' in lines[i] and lines[i].strip(): rows.append('<tr>'+''.join(f'<td>{_inline(x,base)}</td>' for x in cells(lines[i]))+'</tr>'); i+=1
   out.append('<table class="md">'+''.join(rows)+'</table>'); continue
  lm=re.match(r'^(\s*)([-*+]|\d{1,9}[.)])\s+(.*)$',ln)
  if lm:
   flush(); ordered=lm.group(2)[0].isdigit(); items=[]
   while i<len(lines):
    m2=re.match(r'^(\s*)([-*+]|\d{1,9}[.)])\s+(.*)$',lines[i])
    if m2 and m2.group(2)[0].isdigit()==ordered: items.append(m2.group(3)); i+=1; continue
    if items and lines[i].strip() and lines[i].startswith(('  ','\t')): items[-1]+=' '+lines[i].strip(); i+=1; continue
    break
   tag='ol' if ordered else 'ul'
   out.append(f'<{tag}>'+''.join('<li>'+_inline(re.sub(r'^\[([ xX])\]\s+',lambda m:'☑ ' if m.group(1) in 'xX' else '☐ ',x),base)+'</li>' for x in items)+f'</{tag}>'); continue
  para.append(ln); i+=1
 flush()
 return '\n'.join(out)

# ---- the pages -------------------------------------------------------------------------------------------------------------------------------
def _head(v,here=''):
 meta=[f"Revision {v['revision']}" if v['revision'] else 'No files saved yet']
 if v.get('saved'): meta.append('saved '+_date(v['saved']))
 meta.append('read-only')
 tabs='<nav class="tabs">'+('<span>Files</span>' if here!='history' else '<a href="?">Files</a>')
 if v.get('history'): tabs+=('<span>Saves</span>' if here=='history' else '<a href="?h=1">Saves</a>')
 tabs+='</nav>'
 desc=f'<p class="desc">{_e(v["description"])}</p>' if v.get('description') else ''
 return f'<header><h1>{_e(v["name"])}</h1>{desc}<div class="meta">{_e(" · ".join(meta))}</div>{tabs}</header>'
def _foot(v):
 end=('This link works until '+_date(v['expires'])+'.') if v.get('expires') else 'This link has no end date.'
 return f'<footer>A read-only view shared from an AI Hub. Private files and files with secrets are never shown. {_e(end)}</footer>'
def _crumbs(path,is_file=False):
 parts=[p for p in path.split('/') if p]
 out=['<a href="?">Top</a>']
 for n,p in enumerate(parts):
  sub='/'.join(parts[:n+1])
  if n==len(parts)-1: out.append(_e(p))
  else: out.append(f'<a href="{_e(_q("d",sub))}">{_e(p)}</a>')
 return '<div class="crumbs">'+' / '.join(out)+'</div>'
def _folder(v):
 rows=[]
 for x in v['entries']:
  if x['dir']: rows.append(f'<tr><td><a class="dir" href="{_e(_q("d",x["path"]))}">{_e(x["name"])}/</a></td><td class="size"></td></tr>')
  else: rows.append(f'<tr><td><a class="file" href="{_e(_q("f",x["path"]))}">{_e(x["name"])}</a></td><td class="size">{_e(_size(x.get("size")))}</td></tr>')
 body=_head(v)+(_crumbs(v['folder']) if v['folder'] else '')
 body+=('<table class="files">'+''.join(rows)+'</table>') if rows else '<p class="note">No files to show here.</p>'
 if v.get('held'): body+=f'<p class="note">{v["held"]} file{"s" if v["held"]!=1 else ""} in this folder {"are" if v["held"]!=1 else "is"} not shown.</p>'
 if v.get('more'): body+='<p class="note">This folder has more entries than one page lists.</p>'
 r=v.get('readme')
 if r:
  base=posixpath.dirname(r['path'])
  inner=markdown(r['text'],base) if r['markdown'] else f'<pre>{_e(r["text"])}</pre>'
  body+=f'<section class="doc">{inner}</section>'
 return _page(v['name'],body+_foot(v))
def _file(v):
 path=v['path']; base=posixpath.dirname(path)
 body=_head(v)+_crumbs(path,True)
 body+=f'<div class="meta">{_e(_size(v.get("size")))}</div>'
 if v['shows']=='picture': body+=f'<div class="pic"><img src="{_e(_q("p",path))}" alt="{_e(posixpath.basename(path))}"></div>'
 elif v['shows']=='text':
  if path.lower().endswith(('.md','.markdown')): body+=f'<section class="doc">{markdown(v["text"],base)}</section>'
  else:
   lines=v['text'].split('\n')
   if lines and lines[-1]=='': lines.pop()
   body+='<section class="code"><ol class="lines">'+''.join(f'<li>{_e(x)}</li>' for x in lines)+'</ol></section>'
  if v.get('cut'): body+='<p class="note">Only the start of this file is shown.</p>'
 else: body+='<p class="note">This file is not text, so only its name and size are shown.</p>'
 return _page(posixpath.basename(path)+' · '+v['name'],body+_foot(v))
def _history(v):
 rows=''.join(f'<li><strong>Revision {x["revision"]}</strong> <span class="meta">{_e(_date(x["created"]))}</span><br>{_e(x["summary"] or "No summary")}</li>' for x in v['saves'])
 return _page('Saves · '+v['name'],_head(v,'history')+(f'<ul class="saves">{rows}</ul>' if rows else '<p class="note">No saves yet.</p>')+_foot(v))

async def page(request):
 call=audit_web.of(request.scope)
 token=request.path_params.get('token','')
 q=request.query_params
 d,f,p,h=q.get('d',''),q.get('f',''),q.get('p',''),q.get('h','')=='1'
 try: v=await run_in_threadpool(store.share_view,token,d,f,p,h)
 except sqlite3.OperationalError as e:
  status,why,_=store.db_answer(e,'a share link','The hub is busy. Try again in a moment.'); return _plain(status,('Busy' if status==503 else 'Not available',why if status==503 else 'The hub had a problem and could not show this. Try again later.'))
 except ValueError:
  if call: call.throttle=False; call.handled=True
  return _plain(404,NOT_FOUND)
 if v is None:
  audit_web.note(request,'share_link_open','Share link',kind='sign-in'); audit_web.refuse(request,'Unknown or ended share link' if token else 'No share link')
  return _plain(404,NOT_ACTIVE)
 if call: call.throttle=False; call.handled=True   # a working link: counted on the link, not recorded on every view
 if v['kind']=='picture':
  return Response(v['data'],media_type=v['type'],headers=dict(HEADERS,**{'Content-Security-Policy':"default-src 'none'; sandbox",
   'Content-Disposition':'inline; filename="'+re.sub(r'[^A-Za-z0-9._-]','_',posixpath.basename(v['path']))[:80]+'"'}))
 if v['kind']=='history': return _history(v)
 if v['kind']=='file': return _file(v)
 return _folder(v)

ROUTES=[Route(PATH,page,methods=['GET']),Route(DIRECT,page,methods=['GET'])]
