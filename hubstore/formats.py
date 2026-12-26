"""Pure value helpers shared across areas: path validation, text trimming, checkpoint briefs, client info."""
import json, re

# Windows reads a name with trailing dots or spaces as the name without them (".git." is .git) and answers to 8.3 short names (GIT~1 is .git,
# AIHUB~1 is .aihub), so a path checked only by its long name could still write into a private folder on a Windows computer.
SHORT_NAME=re.compile(r'([^~.]{1,6})~[0-9]{1,6}(?:\.[^.]{0,3})?')
SHORT_STEMS=('git','aihub','ssh','node_m','env','creden','id_ed2')   # the start of the 8.3 name of each excluded name below
def _as_windows(x):
 """The name Windows would use for a path component: trailing dots and spaces dropped, in lower case."""
 return x.rstrip('. ').lower()
def _short_alias(x):
 m=SHORT_NAME.fullmatch(x)
 return bool(m) and m.group(1).lower().startswith(SHORT_STEMS)
def clean_path(p):
 if not isinstance(p,str) or len(p)>500 or not p or '\\' in p or ':' in p or '\x00' in p or p.startswith('/') or any(x in ('','.', '..') or not _as_windows(x) for x in p.split('/')):
  raise ValueError('Invalid relative file path')
 if any(_as_windows(x) in ('.git','.aihub','.ssh','node_modules') or _short_alias(x) for x in p.split('/')): raise ValueError('Private or generated directory excluded')
 if any(_as_windows(x).startswith('.env') or _as_windows(x) in ('id_rsa','id_ed25519','credentials.json') or _as_windows(x).endswith(('.pem','.key')) for x in p.split('/')): raise ValueError('Credential-like file excluded')
 return p
def _cut(text,limit):
 text=text if isinstance(text,str) else ''
 return text if len(text)<=limit else text[:limit].rstrip()+'…'
_COLOURS=re.compile(r'\x1b(?:\[[0-9;:?]*[ -/]*[@-~]|\][^\x07\x1b]{0,300}(?:\x07|\x1b\\)?|[@-Z\\-_])?')
def no_colours(text):
 """1.323.0: text from a program without a terminal's colour and cursor codes, which show as rubbish on a page ("[0m")."""
 return _COLOURS.sub('',text) if isinstance(text,str) and chr(27) in text else text
def _brief(meta,limit=300):
 """The short form of a checkpoint's metadata used in lists: who, what, and the ids clients match on. Never the full prompt or notes."""
 out=dict(summary=_cut(meta.get('summary',''),limit),model=meta.get('model',''),device=meta.get('device',''),event_id=meta.get('event_id',''))
 for k in ('auth','restored_from','restored_files'):   # restored_files: a per-file restore (1.68.0)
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
