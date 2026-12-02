"""Pure value helpers shared across areas: path validation, text trimming, checkpoint briefs, client info."""
import json

def clean_path(p):
 if not isinstance(p,str) or len(p)>500 or not p or '\\' in p or ':' in p or '\x00' in p or p.startswith('/') or any(x in ('','.', '..') for x in p.split('/')):
  raise ValueError('Invalid relative file path')
 if any(x.lower() in ('.git','.aihub','.ssh','node_modules') for x in p.split('/')): raise ValueError('Private or generated directory excluded')
 if any(x.lower().startswith('.env') or x.lower() in ('id_rsa','id_ed25519','credentials.json') or x.lower().endswith(('.pem','.key')) for x in p.split('/')): raise ValueError('Credential-like file excluded')
 return p
def _cut(text,limit):
 text=text if isinstance(text,str) else ''
 return text if len(text)<=limit else text[:limit].rstrip()+'…'
def _brief(meta,limit=300):
 """The short form of a checkpoint's metadata used in lists: who, what, and the ids clients match on. Never the full prompt or notes."""
 out=dict(summary=_cut(meta.get('summary',''),limit),model=meta.get('model',''),device=meta.get('device',''),event_id=meta.get('event_id',''))
 for k in ('auth','restored_from'):
  if meta.get(k): out[k]=meta[k]
 return out
def _info(raw):
 try: return json.loads(raw) if raw else {}
 except ValueError: return {}
def _pc(fingerprint): return 'pc-'+fingerprint[:12] if fingerprint else ''
def file_size(path):
 """Bytes of a file that may vanish at any moment: SQLite deletes the -wal file when the last connection closes, so a check-then-stat raced
 with other requests and answered 500 in hub_status (the cause of the intermittent portal layout-gate failures, e.g. r124)."""
 try: return path.stat().st_size
 except FileNotFoundError: return 0
