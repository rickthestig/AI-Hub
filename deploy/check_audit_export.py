#!/usr/bin/env python3
"""Check a copy of the hub's audit trail away from the hub (hub 1.284.0; docs/signed-audit-trail.md).

  python deploy/check_audit_export.py audit-trail-….json [--key SHA256:…]

The file is what Export JSON in Settings, Security, Audit trail gives, or lines of JSON as the webhook or the syslog server kept them. Each entry's hash is
worked out again, consecutive entries must follow each other, and each signature must fit. --key: the fingerprint you wrote down from the panel; without
it the script says which key signed, and you compare. With it, an entry without a signature after signing began is wrong too. Copies without keys in them (webhook, syslog) need --public with the key's public half from an
export. Needs Python 3.9 and its cryptography package; it reads the file and changes nothing. Answers 0 when all is well, 1 when not."""
import argparse, base64, hashlib, json, sys
from pathlib import Path

FIELDS=('id','at','kind','outcome','op','target','project','key','key_label','person','user','session','agent','computer','address','via')
def payload(e):
 d=e.get('detail'); text=json.dumps(d,sort_keys=True,ensure_ascii=False) if d else ''
 return json.dumps([*(e[k] for k in FIELDS),text],separators=(',',':'),ensure_ascii=False)
def fingerprint(public): return 'SHA256:'+base64.b64encode(hashlib.sha256(base64.b64decode(public)).digest()).decode('ascii').rstrip('=')
def read(path):
 """(entries, {key id: public}, the entry after which signing began or None) of an export, a webhook's body, or lines with one JSON object each (a syslog line's text before it is skipped)."""
 text=Path(path).read_text(encoding='utf-8'); keys={}; out=[]; since=None
 try: parts=[json.loads(text)]
 except ValueError: parts=[json.loads(line[line.index('{'):]) for line in text.splitlines() if '{' in line]
 for d in parts:
  if 'entries' in d: out+=d['entries']; keys.update({k['id']:k['public'] for k in d.get('keys',[])}); since=(d.get('signing') or {}).get('id',since)
  else: out.append(d)
 return sorted(out,key=lambda e:e['id']),keys,since
def check(entries,keys,want='',since=None):
 """(what is wrong, in words; {fingerprint: how many entries it signed}; how many have no signature)."""
 from cryptography.exceptions import InvalidSignature
 from cryptography.hazmat.primitives.asymmetric import ed25519
 wrong=[]; signed={}; without=0; last=None; begun=False
 for e in entries:
  n=e['id']
  if hashlib.sha256((e['prev']+'\n'+payload(e)).encode('utf-8')).hexdigest()!=e['hash']: wrong.append(f'entry {n}: its fields do not match its hash')
  if last and n==last['id']+1 and e['prev']!=last['hash']: wrong.append(f'entry {n}: it does not follow entry {last["id"]}')
  last=e; kid,_,sig=str(e.get('sig') or '').partition(':')
  if not sig:
   without+=1
   if want and (begun or (since is not None and n>since)): wrong.append(f'entry {n}: it has no signature, and signing had begun')
   continue
  begun=True
  if kid not in keys: wrong.append(f'entry {n}: the key {kid} is not in this copy'); continue
  try: ed25519.Ed25519PublicKey.from_public_bytes(base64.b64decode(keys[kid])).verify(base64.b64decode(sig),f'aihub-audit-entry-v1\n{n}\n{e["hash"]}\n'.encode('utf-8'))
  except (InvalidSignature,ValueError): wrong.append(f'entry {n}: its signature does not fit'); continue
  fp=fingerprint(keys[kid]); signed[fp]=signed.get(fp,0)+1
  if want and fp!=want: wrong.append(f'entry {n}: signed with another key, {fp}')
 if want and entries and not signed.get(want): wrong.append('no entry here is signed with the key you named')
 return wrong,signed,without
def main(argv=None):
 ap=argparse.ArgumentParser(description='Check a copy of the audit trail: hashes, order and signatures.')
 ap.add_argument('file'); ap.add_argument('--key',default='',help='the fingerprint you wrote down (SHA256:…)'); ap.add_argument('--public',action='append',default=[],metavar='ID=KEY',help='a key id and its public half, for a copy that has none')
 a=ap.parse_args(argv); entries,keys,since=read(a.file); keys.update(dict(x.split('=',1) for x in a.public))
 wrong,signed,without=check(entries,keys,a.key,since)
 gaps=sum(b['id']!=x['id']+1 for x,b in zip(entries,entries[1:]))
 print(f'{len(entries)} entries'+(f', {entries[0]["id"]} to {entries[-1]["id"]}' if entries else '')+(f', with {gaps} places where entries are not in this copy (a filtered export looks like this)' if gaps else ''))
 for fp,n in signed.items(): print(f'{n} signed with {fp}'+('' if a.key else ': compare it with the one you wrote down'))
 if without: print(f'{without} without a signature (recorded before signing began, or while the hub could not sign)')
 for w in wrong[:50]: print('WRONG: '+w)
 if len(wrong)>50: print(f'and {len(wrong)-50} more')
 print('Something does not fit.' if wrong else 'All of it fits.'); return 1 if wrong else 0
if __name__=='__main__': sys.exit(main())
