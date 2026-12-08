"""The hub's name, public address and sidebar links, each kept in one place.

Address: configuration, read once when the hub starts, because it is the OAuth issuer and the passkey RP ID. PUBLIC_ORIGIN sets it (scheme and
  host, no path); without it the hub uses DEFAULT_ORIGIN below, a hub on this computer. server.py, device_bundle.py, hubweb/oauth_store.py and
  hubweb/login_creds.py all read ORIGIN from here. The source names no real installation (hub 1.85.0): a hub on its own domain sets PUBLIC_ORIGIN,
  as compose.yaml and deploy/home-deploy.py do for the original one, so the source and a downloaded copy start the same way.
Name: an owner setting (portal Settings, then Name and links; ops hub_identity and hub_identity_set). It is the portal's tab title and sidebar
  name, the name on the sign-in, consent and setup pages, and the label passkeys and authenticator apps show for new sign-ins. AI_HUB_NAME
  sets the name a hub starts with (DEFAULT_NAME without it); the MCP server keeps that starting name, because it is fixed at start.
Sidebar links: an owner setting too, up to MAX_LINKS label and address pairs the portal lists under its sections. A new hub starts with none.
  A hub that already had projects when this setting arrived starts with LEGACY_LINKS (the Server monitor link its portal pages used to carry);
  release/build_package.py empties LEGACY_LINKS, so a downloaded copy never gets it.
Logo and tab icon (hub 1.50.0): an owner setting too (Settings, then Name, logo and links; op hub_branding_set). By default the hub shows its own
  mark (static/favicon.svg, the same hub-and-spoke shape the sidebar draws). An owner may give their own logo, shown in the sidebar, on people's
  own page and on the sign-in pages, and their own square icon, shown in browser tabs, on home screens, for the installed app and on alerts.
  The portal turns the file the owner picks into PNGs (the logo at most LOGO_SIDE pixels high, the icon in every size of ICON_SIZES); the hub
  takes PNGs only and checks each one (hubstore/images.py). Served to anyone, because the sign-in pages need them: /oauth/assets/ (hubweb/app_icons.py).
Stored in the meta table (keys hub_name, sidebar_links, branding_show_name) and, for the images, the hub_branding table."""
import hashlib, json, os, re, time, urllib.parse
from hubstore.db import connect
from hubstore.images import clean_png, decode_base64

DEFAULT_ORIGIN='http://localhost:8080'
ORIGIN=os.environ.get('PUBLIC_ORIGIN',DEFAULT_ORIGIN)
MAX_NAME,MAX_LABEL,MAX_URL,MAX_LINKS=40,40,500,8
_CONTROL=re.compile(r'[\x00-\x1f\x7f-\x9f\u2028\u2029]')
LEGACY_LINKS=[{'label':'Server monitor','url':'/fleet/'}]

def _line(value,limit,what):
 """One line of display text: spaces collapsed, no control characters, at most `limit` characters."""
 if not isinstance(value,str): raise ValueError(f'{what} must be text')
 if _CONTROL.search(value): raise ValueError(f'{what} cannot hold control characters or line breaks')
 value=' '.join(value.split())
 if len(value)>limit: raise ValueError(f'{what} is longer than {limit} characters')
 return value

DEFAULT_NAME=_line(os.environ.get('AI_HUB_NAME',''),MAX_NAME,'AI_HUB_NAME') or 'AI Hub'

def _link_address(url):
 """A link the portal may show: a path on this site (/monitor/) or a full http or https address, nothing else (no javascript:, no //host)."""
 if not isinstance(url,str) or not url.strip(): raise ValueError('Each link needs an address')
 url=url.strip()
 if len(url)>MAX_URL: raise ValueError(f'A link address is longer than {MAX_URL} characters')
 if _CONTROL.search(url) or any(ch in url for ch in ' \\<>"\''): raise ValueError('A link address cannot hold spaces, quotes, angle brackets or backslashes')
 if url.startswith('/'):
  if url.startswith('//'): raise ValueError('Start a link on this site with one slash (/monitor/), or give the full address with https://')
  return url
 parts=urllib.parse.urlsplit(url)
 if parts.scheme.lower() not in ('http','https') or not parts.hostname: raise ValueError('A link must be a full http:// or https:// address, or a path on this site starting with /')
 if parts.username or parts.password: raise ValueError('A link address cannot carry a user name or password')
 return url

def _link_list(links):
 if not isinstance(links,list): raise ValueError('Links must be a list of {label, url}')
 if len(links)>MAX_LINKS: raise ValueError(f'At most {MAX_LINKS} sidebar links')
 out=[]
 for item in links:
  if not isinstance(item,dict): raise ValueError('Each link is {label, url}')
  label=_line(item.get('label',''),MAX_LABEL,'A link label')
  if not label: raise ValueError('Each link needs a label')
  out.append({'label':label,'url':_link_address(item.get('url'))})
 return out

def _meta_read(c,key):
 row=c.execute('SELECT value FROM meta WHERE key=?',(key,)).fetchone()
 return row[0] if row else None
def _meta_write(c,key,value): c.execute('INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(key,value))

def seed_sidebar_links(c):
 """Give the hub its first sidebar links, once: none for a new hub, LEGACY_LINKS for one that already has projects. Runs when the store loads."""
 had=c.execute('SELECT 1 FROM projects LIMIT 1').fetchone() is not None
 c.execute('INSERT OR IGNORE INTO meta(key,value) VALUES(?,?)',('sidebar_links',json.dumps(LEGACY_LINKS if had else [])))
with connect() as _c: seed_sidebar_links(_c)

def _saved_link_list(c):
 try: links=json.loads(_meta_read(c,'sidebar_links') or '[]')
 except ValueError: return []
 try: return _link_list(links)
 except ValueError: return []   # a value edited by hand that no longer passes is shown as no links, never as a broken one

def hub_name():
 """The name pages show: the owner's choice, or DEFAULT_NAME."""
 with connect() as c: return _meta_read(c,'hub_name') or DEFAULT_NAME

def hub_identity():
 """The hub's name, its sidebar links and its public address (the address is set with PUBLIC_ORIGIN when the hub starts, not here)."""
 with connect() as c: name,links=_meta_read(c,'hub_name') or '',_saved_link_list(c)
 return dict(name=name or DEFAULT_NAME,custom_name=bool(name),default_name=DEFAULT_NAME,links=links,max_links=MAX_LINKS,max_name=MAX_NAME,
  max_label=MAX_LABEL,origin=ORIGIN,branding=hub_branding())

def hub_identity_set(name=None,links=None):
 """Admin: rename the hub (name; empty goes back to the default) and/or replace its sidebar links (links: a list of {label, url}, [] for none).
 A link is a path on this site starting with / or a full http(s) address. What is left out stays as it is."""
 if name is None and links is None: raise ValueError('Give a name, links or both')
 new_name=None if name is None else _line(name,MAX_NAME,'The name')
 new_links=None if links is None else _link_list(links)
 with connect() as c:
  if new_name is not None: _meta_write(c,'hub_name','' if new_name==DEFAULT_NAME else new_name)
  if new_links is not None: _meta_write(c,'sidebar_links',json.dumps(new_links))
 return hub_identity()

# ---- the owner's own logo and tab icon (hub 1.50.0) ----------------------------------------------------------------------------------------
ICON_SIZES=(32,180,192,512)   # tab (favicon-32.png), home screen (apple-touch-icon.png), installed app and alerts (icon-192.png, icon-512.png)
ICON_MAX_BYTES={32:32*1024,180:160*1024,192:160*1024,512:512*1024}
LOGO_MAX_BYTES,LOGO_SIDE,LOGO_RATIO=256*1024,1024,8   # the logo: at most 1024 pixels on a side and 8 times wider than tall (or taller than wide)
with connect() as _c: _c.execute('CREATE TABLE IF NOT EXISTS hub_branding(name TEXT PRIMARY KEY,data BLOB NOT NULL,sha256 TEXT NOT NULL,width INTEGER NOT NULL,height INTEGER NOT NULL,at REAL NOT NULL)')

def hub_branding():
 """Whether the hub shows the owner's own logo and icon, and the version the pages add to their addresses so browsers fetch a new one."""
 with connect() as c:
  rows={r['name']:r for r in c.execute('SELECT name,sha256,width,height,at FROM hub_branding')}
  hide=_meta_read(c,'branding_show_name')=='0'
 icon=all(f'icon-{n}' in rows for n in ICON_SIZES); logo=rows.get('logo')
 version=hashlib.sha256(''.join(sorted(r['sha256'] for r in rows.values())).encode()).hexdigest()[:12] if rows else 'default'
 return dict(logo=bool(logo),icon=icon,show_name=not hide or not (logo or icon),hide_name=hide,version=version,
  logo_size=[logo['width'],logo['height']] if logo else None,icon_sizes=list(ICON_SIZES),logo_max_bytes=LOGO_MAX_BYTES,logo_side=LOGO_SIDE,
  logo_ratio=LOGO_RATIO,icon_max_bytes={str(k):v for k,v in ICON_MAX_BYTES.items()})

def branding_image(name):
 """(PNG bytes, SHA-256) of one of the owner's images ('logo' or 'icon-32' and so on), or None when the hub uses its own."""
 with connect() as c: row=c.execute('SELECT data,sha256 FROM hub_branding WHERE name=?',(name,)).fetchone()
 return (bytes(row['data']),row['sha256']) if row else None

def _icon_set(icons):
 if not isinstance(icons,dict): raise ValueError('icons_base64 is {size: PNG as base64} for every size of '+', '.join(map(str,ICON_SIZES))+', or {} for the hub\'s own icon')
 if not icons: return {}
 sizes={}
 for k,v in icons.items():
  try: n=int(k)
  except (TypeError,ValueError): n=None
  if n not in ICON_SIZES: raise ValueError(f'Icon sizes are {", ".join(map(str,ICON_SIZES))} (got {str(k)[:20]})')
  sizes[n]=v
 missing=[n for n in ICON_SIZES if n not in sizes]
 if missing: raise ValueError('Send the icon in every size at once; missing '+', '.join(map(str,missing)))
 out={}
 for n in ICON_SIZES:
  what=f'The {n} pixel icon'
  png,w,h=clean_png(decode_base64(sizes[n],ICON_MAX_BYTES[n],what),what,ICON_MAX_BYTES[n],min_side=n,max_side=n)
  out[f'icon-{n}']=(png,w,h)
 return out

def hub_branding_set(logo_base64=None,icons_base64=None,show_name=None):
 """Owner: the hub's own logo and tab icon. logo_base64: a PNG (base64) shown in the sidebar and on the sign-in pages, '' to go back to the hub's
 own mark. icons_base64: {size: PNG as base64} for every size in ICON_SIZES (square, exactly that many pixels), {} to go back to the hub's own
 icon. show_name: whether the hub's name still shows beside the owner's logo. What is left out stays as it is."""
 if logo_base64 is None and icons_base64 is None and show_name is None: raise ValueError('Give a logo, icons, show_name or more than one')
 if show_name is not None and not isinstance(show_name,bool): raise ValueError('show_name is true or false')
 logo=None
 if logo_base64:
  png,w,h=clean_png(decode_base64(logo_base64,LOGO_MAX_BYTES,'The logo'),'The logo',LOGO_MAX_BYTES,max_side=LOGO_SIDE)
  if max(w,h)>LOGO_RATIO*min(w,h): raise ValueError(f'The logo is more than {LOGO_RATIO} times as wide as it is tall (or tall as it is wide)')
  logo=(png,w,h)
 elif logo_base64 is not None and logo_base64!='': raise ValueError("logo_base64 is a PNG as base64, or '' for the hub's own mark")
 icons=None if icons_base64 is None else _icon_set(icons_base64)
 changed=[]; now=time.time()
 with connect() as c:
  if logo_base64 is not None:
   c.execute("DELETE FROM hub_branding WHERE name='logo'")
   if logo: c.execute('INSERT INTO hub_branding(name,data,sha256,width,height,at) VALUES(?,?,?,?,?,?)',('logo',logo[0],hashlib.sha256(logo[0]).hexdigest(),logo[1],logo[2],now))
   changed.append('logo' if logo else 'logo back to the default')
  if icons is not None:
   c.execute("DELETE FROM hub_branding WHERE name LIKE 'icon-%'")
   for name,(png,w,h) in icons.items(): c.execute('INSERT INTO hub_branding(name,data,sha256,width,height,at) VALUES(?,?,?,?,?,?)',(name,png,hashlib.sha256(png).hexdigest(),w,h,now))
   changed.append('tab icon' if icons else 'tab icon back to the default')
  if show_name is not None:
   _meta_write(c,'branding_show_name','1' if show_name else '0'); changed.append('name shown' if show_name else 'name hidden')
 out=hub_branding()
 return dict(out,changed=', '.join(changed),state='custom' if out['logo'] or out['icon'] else 'default')
