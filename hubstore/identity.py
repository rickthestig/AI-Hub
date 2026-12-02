"""The hub's name, public address and sidebar links, each kept in one place.

Address: configuration, read once when the hub starts, because it is the OAuth issuer and the passkey RP ID. PUBLIC_ORIGIN sets it (scheme and
  host, no path); without it the hub uses DEFAULT_ORIGIN below. server.py, device_bundle.py, hubweb/oauth_store.py and hubweb/login_creds.py
  all read ORIGIN from here, and release/build_package.py rewrites the DEFAULT_ORIGIN line for downloaded copies, so a new address is one line.
Name: an owner setting (portal Settings, then Name and links; ops hub_identity and hub_identity_set). It is the portal's tab title and sidebar
  name, the name on the sign-in, consent and setup pages, and the label passkeys and authenticator apps show for new sign-ins. AI_HUB_NAME
  sets the name a hub starts with (DEFAULT_NAME without it); the MCP server keeps that starting name, because it is fixed at start.
Sidebar links: an owner setting too, up to MAX_LINKS label and address pairs the portal lists under its sections. A new hub starts with none.
  A hub that already had projects when this setting arrived starts with LEGACY_LINKS (the Server monitor link its portal pages used to carry);
  release/build_package.py empties LEGACY_LINKS, so a downloaded copy never gets it.
Stored in the meta table (keys hub_name and sidebar_links); no new table."""
import json, os, re, urllib.parse
from hubstore.db import connect

DEFAULT_ORIGIN='http://localhost:8080'
ORIGIN=os.environ.get('PUBLIC_ORIGIN',DEFAULT_ORIGIN)
MAX_NAME,MAX_LABEL,MAX_URL,MAX_LINKS=40,40,500,8
_CONTROL=re.compile(r'[\x00-\x1f\x7f-\x9f\u2028\u2029]')
LEGACY_LINKS=[]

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
  max_label=MAX_LABEL,origin=ORIGIN)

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
