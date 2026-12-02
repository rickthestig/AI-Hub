"""Strip secrets from text the hub keeps and shows (device task output, deploy logs) before it is stored. Pure functions, no database.
Patterns, not certainty: it removes the usual shapes (private keys, bearer tokens, known key prefixes, KEY=value settings, passwords in URLs);
logs remain something to read with care."""
import re

MARK='[redacted]'
_PATTERNS=(
 (re.compile(r'-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|\Z)',re.S),'[redacted private key]'),
 (re.compile(r'(?i)\b(authorization|proxy-authorization)(\s*[:=]\s*)(?:(bearer|basic|token|digest)\s+)?[^\s,;\'"]+'),lambda m:m.group(1)+m.group(2)+(m.group(3)+' ' if m.group(3) else '')+MARK),
 (re.compile(r'(?i)\b(bearer)\s+[A-Za-z0-9._~+/=-]{8,}'),lambda m:m.group(1)+' '+MARK),
 (re.compile(r'\b(?:aih_[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|glpat-[A-Za-z0-9_-]{20,}|sk-[A-Za-z0-9_-]{20,}'
  r'|xox[abposr]-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{35}|npm_[A-Za-z0-9]{36})'),MARK),
 (re.compile(r'\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}'),MARK),   # JSON web tokens
 (re.compile(r'(?i)\b([a-z][a-z0-9+.-]*://)[^/\s:@]+:[^/\s@]+@'),lambda m:m.group(1)+MARK+'@'),   # user:password@host
 (re.compile(r'(?i)(\b[A-Za-z0-9_.-]*(?:password|passwd|passphrase|secret|token|api[_-]?key|access[_-]?key|private[_-]?key|client[_-]?secret|credentials?)[A-Za-z0-9_.-]*)'
  r'(\s*[:=]\s*)(["\']?)(?!\[redacted)([^\s"\',;)}\]]{4,})'),lambda m:m.group(1)+m.group(2)+m.group(3)+MARK),
)
def redact(text):
 """`text` with secret-looking values replaced by [redacted]."""
 if not isinstance(text,str) or not text: return text if isinstance(text,str) else ''
 for pattern,repl in _PATTERNS: text=pattern.sub(repl,text)
 return text
