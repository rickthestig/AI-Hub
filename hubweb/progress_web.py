"""The page that shows someone without an account how work stands (hub 1.260.0; what is on it: hubstore/progress_pages.py, docs/progress-page.md).

  GET /remote/progress/<token>      the page (HEAD answers too; anything else gets 405)

Behind every proxy the hub ships, /remote/X goes to /api/X without the proxy's own sign-in, as for a share link. A path of its own in the Guard (server.py): only
the page's token opens it, never the portal's web token, a session or a key, and the token opens nothing else. No cookie is read or set. This module gets one dict,
from progress_view, and nothing else of the hub. The page is built here with share_web's helpers: no script, no picture, nothing loaded, nothing to press but the
fold of earlier notes. A wrong, replaced, ended or turned-off address gets the same "not active" page as a share link and is recorded as refused (capped per
address, never with the token); a visit is counted on the page and written nowhere else."""
import datetime, sqlite3
from starlette.concurrency import run_in_threadpool
from starlette.responses import Response
from starlette.routing import Route
import store
from hubweb import audit_web, share_web

PATH='/api/progress/{token:path}'
DIRECT='/remote/progress/{token:path}'   # a hub with no proxy in front gets the proxies' path as is
def is_progress(path): return path.startswith(('/api/progress/','/remote/progress/'))

CSS=share_web.CSS+'''
h2{font-size:1.1rem;margin:24px 0 8px}
.about{margin:0 0 6px;white-space:pre-line;overflow-wrap:anywhere}
.said{white-space:pre-line;overflow-wrap:anywhere;margin:0 0 4px}
.said+.meta{margin:0 0 14px}
summary{cursor:pointer;color:var(--accent);padding:6px 0}
progress{display:block;width:100%;height:10px;margin:0 0 6px;accent-color:var(--accent)}
ol.steps{list-style:none;padding:0;margin:0}
ol.steps li{display:flex;gap:10px;padding:10px 0;border-top:1px solid var(--line)}
ol.steps li:first-child{border-top:0}
.mark{flex:none;width:1.3em;text-align:center;font-weight:600;color:var(--muted)}
.done .mark,.you .mark{color:var(--accent)}
.step{min-width:0;overflow-wrap:anywhere}
.step .meta{display:block}
.you .meta{color:var(--fg);font-weight:600}
main{max-width:720px}
@media print{:root{--bg:#fff;--fg:#000;--muted:#444;--line:#bbb;--panel:#fff;--accent:#000}body{background:#fff}ol.steps li{break-inside:avoid}}
'''
_MONTHS=('January','February','March','April','May','June','July','August','September','October','November','December')
_SAYS=dict(todo=(chr(0x25CB),'Not started'),doing=(chr(0x25D0),'In progress'),done=(chr(0x2713),'Done'),you=('!','Waits for you'),other=(chr(0x2026),'Waits for somebody else'))
_e=share_web._e
def _day(iso,near=''):
 """A day in words, for a page in English: 8 January 2027, and without the year when `near` (another day) is less than ten months away."""
 d=datetime.date.fromisoformat(iso); short=near and abs((d-datetime.date.fromisoformat(near)).days)<300
 return f'<time datetime="{iso}">{d.day} {_MONTHS[d.month-1]}{"" if short else f" {d.year}"}</time>'
def _step(s,today):
 mark,says=_SAYS[s['state']]; more=f', {_day(s["day"],today)}' if s['day'] else f', by {_day(s["by"],today)}' if s['by'] else ''
 return f'<li class="{s["state"]}"><span class="mark" aria-hidden="true">{mark}</span><span class="step"><span dir="auto">{_e(s["words"])}</span><span class="meta">{says}{more}</span></span></li>'
def _note(n,today): return f'<p class="said" dir="auto">{_e(n["words"])}</p><p class="meta">{_day(n["day"],today)}</p>'
def render(v):
 """The page of one progress_view, for the visitor and for the owner's Look at it alike."""
 today=datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d')
 out=[f'<header><h1 dir="auto">{_e(v["title"])}</h1>',f'<p class="about" dir="auto">{_e(v["about"])}</p>' if v['about'] else '',f'<div class="meta">Updated {_day(v["updated"])}</div></header>']
 if v['note']:
  out+=['<section><h2>Where it stands</h2>',_note(v['note'],today)]
  if v['notes']: out+=['<details><summary>Earlier notes</summary>',*(_note(n,today) for n in v['notes']),'</details>']
  out.append('</section>')
 if v['total']:
  out+=[f'<section><h2>{v["done"]} of {v["total"]} step{"" if v["total"]==1 else "s"} done</h2><progress max="{v["total"]}" value="{v["done"]}" aria-hidden="true"></progress>',
   '<ol class="steps" role="list">',*(_step(s,today) for s in v['steps']),'</ol></section>']
 if not v['total'] and not v['note']: out.append('<p class="note">Nothing to show yet.</p>')
 out.append('<footer>A read-only page shared from an AI Hub. '+(f'This link works until {_day(v["expires"])}.' if v['expires'] else 'This link has no end date.')+'</footer>')
 return share_web._page(v['title'],''.join(out),css=CSS)

async def page(request):
 call=audit_web.of(request.scope)
 if request.method not in ('GET','HEAD'):
  if call: call.throttle=False; call.handled=True
  return Response('This page can only be read.\n',status_code=405,media_type='text/plain',headers=dict(share_web.HEADERS,Allow='GET, HEAD'))
 try: v=await run_in_threadpool(store.progress_view,request.path_params.get('token',''),request.method=='GET')
 except sqlite3.OperationalError as e:
  status,why,_=store.db_answer(e,'a progress page','The hub is busy. Try again in a moment.')
  return share_web._plain(status,('Busy',why) if status==503 else ('Not available','The hub had a problem and could not show this. Try again later.'))
 if v is None:
  audit_web.note(request,'progress_page_open','Progress page',kind='sign-in'); audit_web.refuse(request,'Unknown, replaced or ended address of a progress page')
  return share_web._plain(404,share_web.NOT_ACTIVE)
 if call: call.throttle=False; call.handled=True   # a visit: counted on the page, not recorded
 return render(v)

_ANY=['GET','HEAD','POST','PUT','PATCH','DELETE','OPTIONS']
ROUTES=[Route(PATH,page,methods=_ANY),Route(DIRECT,page,methods=_ANY)]
